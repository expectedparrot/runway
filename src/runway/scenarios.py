"""Binding a survey to a scenario, the way the live page binds one.

A humanized survey can be attached to a scenario list, and each respondent is
assigned one scenario for the whole of their response. Every page they are then
served is rendered with that scenario's values substituted into the question --
so a scenario is not decoration on a survey, it is *which* survey a given
respondent sees. A preview that ignored it would be showing a page nobody is
served.

**The piping is delegated, not transcribed.** Everywhere else in this package a
divergence is caught by comparing against a recording of the reference's output.
Piping has no markup to record -- it transforms the question *before* any
template sees it -- so the equivalent discipline is to call the same edsl
entry points the live page calls, in the same order, with the same replacement
dictionary and the same sandboxed environment. A second implementation of the
replacement rules here would be exactly the unchecked copy the goldens exist to
prevent.

The sandbox is not optional. A survey's question text is researcher-authored
Jinja, and this renders it on whoever's machine typed the command.

**One deferred name is not deferred.** An ``image_generation`` question answers
with a picture and with nothing else, so a later question piping
``{{ img.answer }}`` is piping an image -- knowable from the type alone, with no
model called and no respondent to call one for. Those resolve to a file marker
like a scenario file does, and draw as the placeholder in
:mod:`runway.blocks`. Every other deferred name still previews as itself, for
the reason :class:`Unresolved` gives.

``edsl`` is imported inside the functions, as ``survey.load`` does: a render
without ``--scenarios`` never reaches this module, and one that does should pay
for edsl no earlier than it must.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

from .survey import NON_QUESTION_CLASSES, SurveyLoadError

# Above this, a preview is not what anybody meant -- a scenario list is
# routinely thousands of rows. Refused rather than truncated: a silently
# shortened preview is one that lies about which scenarios were checked.
MAX_SCENARIOS = 25

# How much of a scenario is summarized into its dropdown entry. Long enough to
# tell two apart, short enough to leave the question select room. Values are
# clipped first and the whole line second, so one long key cannot crowd out the
# rest before they are seen.
LABEL_WIDTH = 60
VALUE_WIDTH = 24

# A Jinja reference, down to one attribute: `{{ city }}`, `{{ scenario.city }}`,
# `{{ q1.answer[0] }}` -> `city`, `scenario.city`, `q1.answer`. One level is
# enough to report with -- `scenario.city` says which key, where a bare
# `scenario` says only that the namespace was used. Used only for reporting,
# never for rendering: what resolves a template is edsl.
_REFERENCE = re.compile(
    r"\{\{-?\s*([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)"
)

# The namespace a question's own answer is *not* in. Kept alongside the survey's
# question names, since both are deferred for the same reason.
AGENT = "agent"


class Unresolved:
    """A name with nothing to resolve it to, which renders back into itself.

    ``QuestionBase.render`` renders a question's text as one template, and an
    *attribute read off an undefined name* discards the entire render -- it does
    not raise, it warns and hands the template back untouched. Every reference
    this class stands in for is that shape: ``{{ agent.name }}``,
    ``{{ q1.answer }}``. So on any survey that also names an agent trait or a
    prior answer, which is most surveys worth binding a scenario to, piping
    would silently do nothing at all -- the page would look exactly like an
    unpiped preview, with the only signal a warning on stderr.

    (A *bare* undefined name is the quieter half of the same story:
    ``{{ typo }}`` renders as nothing and the rest of the question pipes around
    it. Nothing can be done about that from here -- it is Jinja's undefined
    printing as empty, and the live page does the same -- but ``check`` reports
    it, since text that silently disappears is worth being told about.)

    Every attribute of one of these is another one, so ``{{ agent.name }}`` and
    ``{{ q1.answer }}`` survive a render as themselves rather than taking the
    question text down with them. That is also what this package's docs promise
    for them -- there is no later pass here to resolve them in, and no data to
    resolve them from.

    The same trick the live page uses to carry a file token through its own
    render, turned to the opposite purpose: that one defers resolution to a
    later pass, this one stands in for a pass that does not exist.

    Nesting terminates. ``render`` repeats until the text stops changing, and one
    of these maps to itself, so the second pass is already a fixed point.

    **Deliberately not a ``str`` subclass**, which is the version of this that
    does not work. A survey in this repository's own examples asks for
    ``{{ pet.answer | length }}``; against a string standing in for the answer,
    ``length`` is the length *of the placeholder text* -- 16 -- and the preview
    shows a plausible wrong number with nothing to notice it by. Against this,
    ``len()`` raises, edsl gives up on the question, and it previews unpiped,
    which is what it did before scenarios existed. **A question that filters a
    deferred name does not pipe at all**, and that is the intended trade: a
    scenario left unsubstituted is visible, a fabricated number is not.
    """

    __slots__ = ("_name",)

    def __init__(self, name: str) -> None:
        self._name = name

    def __str__(self) -> str:
        return f"{{{{ {self._name} }}}}"

    __repr__ = __str__

    def __getattr__(self, item: str) -> Unresolved:
        # Underscored names are refused rather than answered. `_name` itself is
        # one, so answering them would recurse on an instance that lost it, and
        # a `hasattr(x, "__html__")`-style probe would get a value where it
        # tested for a capability. Jinja's sandbox blocks underscored attributes
        # anyway, so nothing legitimate asks.
        if item.startswith("_"):
            raise AttributeError(item)
        return Unresolved(f"{self._name}.{item}")

    def __getitem__(self, item: object) -> Unresolved:
        return Unresolved(f"{self._name}[{item!r}]")


class GeneratedImage(Unresolved):
    """A deferred name whose ``.answer`` is known to be a picture.

    ``QuestionImageGeneration`` answers with an image and with nothing else, so
    a later question writing ``{{ img.answer }}`` is writing a picture into
    itself -- and that is knowable from the *type*, without a model, an answer
    or a respondent. It is the one deferred name this package can say anything
    about, and so the one that does not have to preview as its own template
    text.

    ``.answer`` therefore resolves to the same ``<see file key>`` marker a
    file-valued scenario key resolves to, which is what puts a placeholder image
    where the generated one will be -- see :data:`blocks.IMAGE_PLACEHOLDER`. Only
    that one attribute: ``{{ img.width }}`` is still an :class:`Unresolved` and
    still previews as written, because nothing here knows what it would be.

    The marker is a plain ``str``, which is exactly what the base class refuses
    to hand back for every other deferred name -- taken deliberately here,
    because a marker is also what stands in that spot once the image really has
    been generated. So ``{{ img.answer | length }}`` pipes, to the length of the
    marker, and reading an attribute off it (``{{ img.answer.width }}``) is a
    string attribute and vanishes the way any undefined name does. Both are what
    the same expression does to a file-valued scenario key, which is the point:
    this is the file case early, not a new one.
    """

    __slots__ = ()

    @property
    def answer(self) -> str:
        return f"<see file {self._name}>"


def load(path: Path) -> list[dict]:
    """The scenarios in a scenario list file, in order.

    ``ScenarioList.load()`` opens the same three formats ``Survey.load()`` does
    -- ``.ep``, ``.json.gz`` and ``.json`` -- so this is that function's twin,
    down to raising :class:`SurveyLoadError` with a message already fit to
    print.

    CSV is not among them: the pinned edsl has no ``ScenarioList.from_csv``, and
    guessing at one here would be a second reader for a format edsl does not
    claim.
    """
    try:
        from edsl.scenarios import ScenarioList
    except ImportError as exc:  # pragma: no cover - a declared dependency
        raise SurveyLoadError(
            f"{path} needs edsl to open, and it is not installed: {exc}"
        ) from exc
    try:
        scenario_list = ScenarioList.load(str(path))
    except Exception as exc:
        raise SurveyLoadError(
            f"{path} could not be opened by edsl as a scenario list "
            f"({type(exc).__name__}: {exc}). Save one with ScenarioList.save()."
        ) from exc
    scenarios = [
        {key: _as_live_page_value(value) for key, value in dict(scenario).items()}
        for scenario in scenario_list
    ]
    if not scenarios:
        raise SurveyLoadError(f"{path} is a scenario list with no scenarios in it")
    return scenarios


def _as_live_page_value(value: object) -> object:
    """A scenario value as plain data, which is how everything here reads one.

    ``ScenarioList.load()`` rebuilds a file key as a **live ``FileStore``**,
    which is not a ``dict`` -- not even a ``Mapping``; it answers ``keys()`` and
    little else. A scenario that arrived as parsed JSON holds a plain dict in
    the same place. Normalizing the two here, once, beats teaching every
    predicate downstream to accept both: each of those is a rule about *what a
    scenario means*, and none of them should also have to know how it was
    loaded.

    Anything that is not a file is returned untouched, so a scenario of ordinary
    strings and lists is not put through a serializer at all.
    """
    if isinstance(value, dict) or not hasattr(value, "to_dict"):
        return value
    try:
        serialized = value.to_dict()
    except Exception:  # pragma: no cover - a value edsl cannot serialize
        return value
    return serialized if _is_file_value(serialized) else value


def parse_indices(spec: str, total: int) -> list[int]:
    """The scenarios ``--scenario-index`` names, in the order it named them.

    Accepts single indices and ``a-b`` ranges, comma-separated: ``0``,
    ``0,3,7``, ``0-9``, ``0-2,17``. Repeats collapse to the first mention, so a
    list that says something twice renders it once -- the same reading
    :func:`survey.output_paths`' caller gives a survey named twice.

    Raises :class:`ValueError` with a message fit to print.
    """
    chosen: list[int] = []
    seen: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part.lstrip("-"):
            start_text, _, end_text = part.partition("-")
            bounds = (start_text.strip(), end_text.strip())
        else:
            bounds = (part, part)
        try:
            start, end = int(bounds[0]), int(bounds[1])
        except ValueError:
            raise ValueError(
                f"{part!r} is not a scenario index or range (try 0, 0-9, or 0,3,7)"
            ) from None
        if start > end:
            raise ValueError(f"{part!r} counts backwards")
        for index in range(start, end + 1):
            if index < 0 or index >= total:
                raise ValueError(
                    f"there is no scenario {index}: the list has {total} "
                    f"(0-{total - 1})"
                )
            if index not in seen:
                seen.add(index)
                chosen.append(index)
    if not chosen:
        raise ValueError("no scenarios selected")
    return chosen


# What a *raw* FileStore carries: where it came from, what kind of file it is,
# and its bytes. A file that has been resolved for display is flagged instead --
# see :func:`_is_file_value` for why both are worth recognizing.
_RAW_FILE_FIELDS = ("path", "suffix", "base64_string")


def _is_file_value(value: object) -> bool:
    """Whether a scenario value is a file, in either shape one reaches here in.

    A file key has a *different shape* before and after the live survey resolves
    its media, and this package sits on the side where it has not been resolved:

    * A file that **has** been resolved -- fetched, and turned into something a
      respondent can actually see -- is marked as one, and ``is_file_store`` is
      the mark.
    * Resolving media takes a fetch this package does not make, so that mark is
      never applied here. What a saved scenario list holds is the **raw**
      FileStore the researcher put in it, carrying no flag at all: only its
      path, its suffix and its encoded bytes.

    Testing for the flag alone is therefore a faithful copy of the wrong half --
    it describes a value that exists only after a step nothing here runs, so it
    matches nothing a preview is ever given. The miss is not quiet: an
    undetected file goes into the render dictionary whole, and prints a few
    hundred characters of base64 into the question a respondent reads.

    Both shapes are accepted, so a file reaches the same marker either way.
    """
    if not isinstance(value, dict):
        return False
    if value.get("is_file_store") is True:
        return True
    return all(field in value for field in _RAW_FILE_FIELDS)


def _clip(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def _summarize(value: object) -> str:
    """One scenario value, short enough to sit beside the others.

    A list is written out rather than repr'd: a piped option list is a perfectly
    ordinary scenario value, and ``['The T', 'Commuter rail']`` spends a third of
    the label on quotes and brackets. Clipped per value, not only at the end, so
    one long key cannot crowd out the ones that actually tell two scenarios
    apart. A file-valued key is named without its contents, which are a
    serialized file.
    """
    if _is_file_value(value):
        return "<file>"
    if isinstance(value, (list, tuple)):
        return "[" + _clip(", ".join(str(item) for item in value), VALUE_WIDTH) + "]"
    if isinstance(value, dict):
        return "{…}"
    return _clip(str(value), VALUE_WIDTH)


def label(index: int, scenario: dict) -> str:
    """A scenario's entry in the dropdown: its index, then enough to tell it apart.

    The index comes first because it *is* the identity -- it is how the live
    survey names a scenario, so it is the number worth carrying back to a bug
    report -- and a summary follows because nobody can pick a scenario from a
    bare integer.
    """
    summary = ", ".join(
        f"{key}={_summarize(value)}" for key, value in scenario.items()
    )
    return f"{index} — {_clip(summary, LABEL_WIDTH)}" if summary else str(index)


def replacements(
    scenario: dict,
    question_names: list[str],
    generated_images: Iterable[str] = (),
) -> dict:
    """The dictionary a question is rendered against.

    Reproduces the live page's construction, whose two load-bearing details are
    easy to get wrong:

    **Every non-file key is exposed twice** -- bare (``{{ city }}``) and
    namespaced (``{{ scenario.city }}``). Both spellings are in real surveys and
    both have to work.

    **A file-store key is exposed bare only**, as the marker ``<see file key>``,
    and is deliberately absent from the ``scenario`` namespace -- so
    ``{{ scenario.photo }}`` is an undefined name on the live page too. This
    package resolves no media, so the marker is what lands on the page: the text
    form the live page held before its own media pass.

    Everything the survey could otherwise reference -- the agent namespace, and
    every question's answer -- is seeded with an :class:`Unresolved`, so those
    references survive as written instead of discarding the render. A scenario
    key wins a collision with a question name: the live page would resolve that
    to the answer, which there is nothing here to supply, so the scenario value
    is the only reading that resolves to anything at all.

    ``generated_images`` names the questions whose answers are pictures --
    ``image_generation``, and nothing else. Those are seeded with a
    :class:`GeneratedImage` instead, so ``{{ img.answer }}`` resolves to a file
    marker and draws as a placeholder rather than as its own template text.
    """
    file_keys = [key for key, value in scenario.items() if _is_file_value(value)]
    plain = {key: value for key, value in scenario.items() if key not in file_keys}
    generated = set(generated_images)
    deferred = {
        name: (GeneratedImage if name in generated else Unresolved)(name)
        for name in (AGENT, *question_names)
    }
    return {
        **deferred,
        **{key: f"<see file {key}>" for key in file_keys},
        **plain,
        "scenario": plain,
    }


def root_of(reference: str) -> str:
    """The name a reference resolves against: ``scenario.city`` -> ``scenario``."""
    return reference.split(".", 1)[0]


def references(question: dict) -> list[str]:
    """What a question's templates refer to, in first-seen order.

    Read off the source with a regex rather than from a parse, and used only for
    reporting -- ``check`` says which questions pipe and which name something
    nothing can resolve. Nothing rendered is decided here.
    """
    sources: list[str] = []
    for key in ("question_text", "question_options", "question_items"):
        value = question.get(key)
        if isinstance(value, str):
            sources.append(value)
        elif isinstance(value, list):
            sources.extend(item for item in value if isinstance(item, str))
        elif isinstance(value, dict):
            sources.extend(str(item) for item in value.values())
    found: list[str] = []
    for source in sources:
        for reference in _REFERENCE.findall(source):
            if reference not in found:
                found.append(reference)
    return found


def unresolved(question: dict, scenario: dict, question_names: list[str]) -> list[str]:
    """Referenced names that nothing can resolve, in either of the two ways.

    Not the same as a deferred name. ``{{ agent.x }}`` and ``{{ q1.answer }}``
    have somewhere to go -- they render back as themselves. A name that is
    neither those nor a scenario key is undefined, and undefined fails twice
    over, both times without a mark on the page:

    * ``{{ typo }}`` renders as **nothing**. The words vanish and the rest of
      the question pipes around the hole.
    * ``{{ typo.attr }}`` discards the **whole question's** render, so every
      other scenario key in it stays as written too.

    Both are what the live page does with the same survey, so neither is worth
    working around -- but neither is visible in the result either, which is why
    ``check`` says them out loud.
    """
    known = set(scenario) | {"scenario", AGENT} | set(question_names)
    missing = []
    for reference in references(question):
        root, _, field = reference.partition(".")
        # The namespace itself exists, but an absent key inside it still
        # renders undefined, just like its unqualified spelling.
        if root not in known or (root == "scenario" and field and field not in scenario):
            missing.append(reference)
    return missing


def _piped_fields(data: dict, scenario: dict) -> dict:
    """Resolve templated ``question_options`` / ``question_items`` in place.

    These are the two fields a template can stand in for *whole*, rather than
    appear inside: ``question_options`` may be the string ``"{{ brands }}"``
    naming a list. ``render`` cannot do it -- it would substitute the list's
    text form into a string field -- so the live page runs edsl's option
    processor first, and so does this.

    Gated on the field actually being a template, not on the question's type.
    The live page's gate also names four question classes, because there a
    resolved list is about to be shuffled by ``draw()`` and the shuffle takes a
    string apart character by character. Nothing here draws, so the narrower
    gate would only mean leaving a top-k's options unresolved for a reason that
    does not apply.
    """
    from edsl.invigilators.question_instructions_prompt_builder import (
        QuestionInstructionPromptBuilder,
    )
    from edsl.scenarios import Scenario

    templated = isinstance(data.get("question_options"), str) or isinstance(
        data.get("question_items"), (str, dict)
    )
    if not templated:
        return data
    return QuestionInstructionPromptBuilder._process_question_options(
        data, Scenario(scenario), {}
    )


def pipe_question(question: dict, scenario: dict, render_dict: dict) -> dict:
    """One question, bound to one scenario.

    Anything that goes wrong leaves the question exactly as it arrived. A
    preview that died on question 14 of 20 would be worse than one showing
    question 14 as written, and a question whose options stay a template already
    has a rendering -- the explanatory line the live page shows for one -- so the
    fallback is this package's existing behaviour rather than a new one.
    """
    from edsl.questions import QuestionBase

    try:
        data = _piped_fields(dict(question), scenario)
        rendered = QuestionBase.from_dict(data).render(
            render_dict, jinja_env=_sandbox()
        )
        return rendered.to_dict()
    except Exception:
        return question


def _sandbox():
    from jinja2.sandbox import SandboxedEnvironment

    return SandboxedEnvironment()


def generated_image_names(questions: list[dict]) -> list[str]:
    """The questions whose answers are pictures, in survey order.

    ``image_generation`` and only that: the answer's *kind* has to follow from
    the question type alone, since there is no answer here to look at. A
    ``file_upload`` question is deliberately not one of these -- its answer is a
    file, but nothing says which kind, and a picture placeholder standing in for
    a PDF would be a preview inventing a detail rather than deferring one.

    Asked of the whole item list rather than of the questions that get drawn: an
    image question is never shown to anybody, so every use of its answer is in
    some *other* question, and the list it has to be found in is the one that
    still holds it.
    """
    from .question_types import background

    return [
        question["question_name"]
        for question in questions
        if question.get("question_name")
        and background.kind_of(question) == "image_generation"
    ]


def pipe(questions: list[dict], scenario: dict) -> list[dict]:
    """A survey's items, bound to one scenario.

    Instructions are passed through untouched: they are not questions, edsl does
    not render them through ``QuestionBase``, and this package does not preview
    them either -- but they hold their place in the list, because position is
    counted over every item.
    """
    from .blocks import file_entries, pending_image_entries

    names = [
        question["question_name"]
        for question in questions
        if question.get("question_name")
    ]
    generated = generated_image_names(questions)
    render_dict = replacements(scenario, names, generated)
    # Scenario files second, so a scenario key that shares a name with an image
    # question resolves to the file it actually has rather than to a stand-in
    # for one it does not.
    files = {**pending_image_entries(generated), **file_entries(scenario)}
    return [
        question
        if question.get("edsl_class_name") in NON_QUESTION_CLASSES
        else _with_blocks(pipe_question(question, scenario, render_dict), files)
        for question in questions
    ]


def _with_blocks(question: dict, files: dict[str, dict]) -> dict:
    """A piped question, carrying its text split into blocks if it names a file.

    Attached only when the text actually holds a marker, so a survey that
    references no file is handed on exactly as it was -- the same question dict,
    not a copy with an empty key in it. That is what keeps every question type's
    markup unchanged for the surveys that make up nearly all of them: no blocks,
    no second code path.

    The split is done here, after piping, because a marker is *produced* by
    piping -- it is what a file-valued scenario key renders to. There is nothing
    to split before that.
    """
    from .blocks import options_to_blocks, text_to_blocks

    grown = {}
    blocks = text_to_blocks(question.get("question_text") or "", files)
    if blocks:
        grown["question_text_blocks"] = blocks
    # `None` rather than an empty list is what says "no option references a
    # file", which is every survey that does not use image options -- those draw
    # the option strings they already have rather than a second copy of each.
    for source, key in (
        ("question_options", "question_options_blocks"),
        ("question_items", "question_items_blocks"),
    ):
        per_option = options_to_blocks(question.get(source), files)
        if per_option is not None:
            grown[key] = per_option
    return {**question, **grown} if grown else question


def load_selection(
    path: Path, index_spec: str | None
) -> list[tuple[int, dict]]:
    """The scenarios to render, as ``(index, scenario)`` pairs.

    The indices are the scenario list's own, and they stay so through the
    dropdown: ``--scenario-index 0,17,204`` shows entries reading 0, 17 and 204,
    not 0, 1 and 2. That is the number the live survey identifies a scenario by,
    so renumbering them would be inventing a second naming for the one thing a
    preview and a live response have in common.

    Raises :class:`SurveyLoadError` for a file that will not open, a selection
    that names nothing, or a list long enough that rendering all of it was not
    what anyone meant.
    """
    scenarios = load(path)
    if index_spec is None:
        if len(scenarios) > MAX_SCENARIOS:
            raise SurveyLoadError(
                f"{path} has {len(scenarios):,} scenarios, and a preview renders "
                f"every one of them. Pick some with --scenario-index "
                f"(e.g. --scenario-index 0-9, or 0,17,204)."
            )
        indices = list(range(len(scenarios)))
    else:
        try:
            indices = parse_indices(index_spec, len(scenarios))
        except ValueError as exc:
            raise SurveyLoadError(f"--scenario-index {index_spec}: {exc}") from exc
    return [(index, scenarios[index]) for index in indices]


def _main() -> int:  # pragma: no cover - developer convenience
    """Print what one scenario does to a survey, for a quick look."""
    import sys

    if len(sys.argv) != 3:
        print("usage: python -m runway.scenarios SURVEY SCENARIOS", file=sys.stderr)
        return 2
    from .survey import load as load_survey

    questions = load_survey(Path(sys.argv[1]))
    scenarios = load(Path(sys.argv[2]))
    piped = pipe(questions, scenarios[0])
    print(json.dumps([q.get("question_text") for q in piped], indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_main())
