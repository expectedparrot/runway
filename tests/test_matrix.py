"""Parity tests for the matrix renderer.

A matrix is the first type here that is not a list of options, and the first
whose reference implementation renders *two* layouts at once: a table above the
``md`` breakpoint and a stacked list of one-question-per-row below it. Both are
mounted and CSS picks one, so both are transcribed -- a preview that emitted
only the table would be a different page from the one served, and would lose the
property that turning a phone mid-question keeps the answer.

The markup to match is recorded from the reference component, not written here.
See ``test_choice.py`` and SPEC.md under "The goldens".

A humanize schema can ask for a third layout instead of that pair: the
**carousel**, one row at a time. It replaces the two rather than joining them,
so the tests below check what is *absent* from it as much as what is present --
a carousel still emitting a table would be two layouts for one answer.

Runs under pytest, or directly: python tests/test_matrix.py
"""

from __future__ import annotations

import re

import goldens
from runway import inspection, render_bundle, render_question
from runway import renderer as runway_renderer
from runway.question_types import RENDERERS, matrix

CASES = goldens.load_cases()
GOLDENS = goldens.load_goldens()

CAROUSEL = {"format": {"type": "carousel"}}


def question_case(name: str) -> str:
    case = CASES[name]
    return render_question(case["question"], case["humanize_schema"])


def a_matrix(**overrides) -> dict:
    question = {
        "question_name": "visit",
        "question_type": "matrix",
        "question_text": "Rate each part of your visit.",
        "question_items": ["The food", "Value for money"],
        "question_options": ["Poor", "Good"],
    }
    question.update(overrides)
    return question


# --------------------------------------------------------------------------
# Parity
# --------------------------------------------------------------------------


def test_matrix_grid_matches_react():
    assert question_case("matrix_grid") == GOLDENS["matrix_grid"]


def test_matrix_labelled_matches_react():
    assert question_case("matrix_labelled") == GOLDENS["matrix_labelled"]


def test_matrix_is_registered_as_drawn():
    """The registry is what ``types`` and ``check`` read."""
    assert RENDERERS["matrix"] is matrix.render


# --------------------------------------------------------------------------
# Both views, and why they are held apart
# --------------------------------------------------------------------------


def test_both_views_are_emitted():
    """The reference mounts both and lets the breakpoint choose.

    Emitting one would be a smaller page and the wrong one: it is not the
    server that decides which layout a respondent gets.
    """
    html = render_question(a_matrix())
    assert 'class="edsl-matrix-stack-view md:hidden"' in html
    assert 'class="edsl-matrix-table-view hidden md:block"' in html


def test_the_two_views_never_share_a_radio_name():
    """The property the ``_stack`` scoping exists for.

    One name is one radio group. If both views named a row's group the same,
    the hidden view's radio would uncheck the visible one, and a respondent
    would lose an answer by rotating their phone.
    """
    html = render_question(a_matrix())
    names = set(re.findall(r'<input [^>]*name="([^"]+)"', html))
    stacked = {name for name in names if "_stack_" in name}
    assert stacked and stacked != names
    # Strip the scope and the two views ask for the same rows -- they answer the
    # same question, so anything else would mean they had drifted apart.
    assert {name.replace("_stack", "") for name in stacked} == names - stacked


def test_ids_are_built_from_indices_not_from_row_text():
    """A row piped from a file reads ``<see file dog>``, and an id may not
    contain whitespace -- so neither half of the grid may be spelled into one."""
    html = render_question(
        a_matrix(question_items=["The staff's attention", "Value for money"])
    )
    for identifier in re.findall(r'id="([^"]+)"', html):
        assert " " not in identifier and "'" not in identifier
    assert 'id="visit_0_0"' in html
    assert 'id="visit_stack_0_label"' in html


def test_an_apostrophe_is_escaped_the_way_react_escapes_it():
    """``&#x27;``, not MarkupSafe's ``&#39;`` -- on both axes."""
    html = render_question(
        a_matrix(
            question_items=["The staff's attention"],
            question_options=["Couldn't say"],
        )
    )
    assert "&#39;" not in html
    assert html.count("&#x27;") >= 2


# --------------------------------------------------------------------------
# Option labels: the two views spend them differently
# --------------------------------------------------------------------------


def test_a_label_is_stacked_in_the_grid_and_folded_into_the_list():
    """The one place the two views deliberately differ.

    A column heading has no width to spare, so the grid stacks the author's word
    above the number; a full-width row has nothing to save, so the stacked list
    writes ``1 - Strongly disagree`` the way a linear scale does.
    """
    html = render_question(
        a_matrix(
            question_options=[1, 5],
            option_labels={"1": "Strongly disagree", "5": "Strongly agree"},
        )
    )
    stack, table = html.split('<div class="edsl-matrix-table-view')
    assert "<span>1 - Strongly disagree</span>" in stack
    assert '<span class="break-words text-center">Strongly disagree</span>' in table
    # Each spelling belongs to one view. A heading that folded the label in, or
    # a list row that stacked it, would mean the two had stopped differing on
    # purpose and started differing by accident.
    assert "1 - Strongly disagree" not in table
    assert "break-words" not in stack


def test_an_unlabelled_column_shows_its_own_text_in_both_views():
    html = render_question(
        a_matrix(question_options=[1, 5], option_labels={"1": "Strongly disagree"})
    )
    assert "break-words" in html  # the labelled one
    assert html.count(">5<") >= 2  # the unlabelled one, in each view


def test_labels_are_found_however_their_keys_arrived():
    """Integer keys from a live question, string keys from JSON: the reference
    looks both up as property names, so both must resolve here."""
    integer_keys = render_question(a_matrix(question_options=[1], option_labels={1: "Low"}))
    string_keys = render_question(a_matrix(question_options=[1], option_labels={"1": "Low"}))
    assert integer_keys == string_keys
    assert "1 - Low" in integer_keys


def test_whole_numbers_written_as_floats_keep_javascripts_spelling():
    """``1.0`` reads as ``1`` over there, because JavaScript has one number
    type. Spelling it ``1.0`` would put every value and label off by a suffix."""
    html = render_question(a_matrix(question_options=[1.0, 2.0]))
    assert 'value="1"' in html and 'value="1.0"' not in html


# --------------------------------------------------------------------------
# Row, column and cell labels
# --------------------------------------------------------------------------

LABELLED = {
    "question_items": ["speed", "care"],
    "question_options": [1, 2],
    "item_labels": {"speed": "How **fast**?", "care": "How careful?"},
    "column_labels": {"1": "Poor", "2": "Good"},
    "cell_labels": {"speed": {"1": "Slow", "2": "Quick"}, "care": {"1": "", "2": "Kind"}},
}


def test_labels_replace_the_rows_and_columns_in_every_layout():
    for schema in (None, CAROUSEL):
        html = render_question(a_matrix(**LABELLED), schema)
        assert "How **fast**?" in html, "a label is plain text, not markdown"
        assert "How careful?" in html and "Poor" in html
        assert ">speed<" not in html and ">care<" not in html


def test_the_value_stays_the_column_and_not_its_label():
    html = render_question(a_matrix(**LABELLED))
    assert 'value="1"' in html and 'value="Poor"' not in html


def test_an_empty_cell_label_draws_nothing():
    html = render_question(a_matrix(**LABELLED))
    # Three labelled cells, once in each of the two views.
    assert html.count("edsl-matrix-cell-label") == 6


def test_a_parked_carousel_row_carries_its_own_cells():
    parked = matrix.carousel_option_groups(a_matrix(**LABELLED))
    assert len(parked) == 1
    assert "Kind" in parked[0]
    assert "Quick" not in parked[0] and "Slow" not in parked[0]


def test_scenarios_differing_only_on_a_later_carousel_row_get_their_own_panels():
    """The page body holds the first row's cells alone, so the rows parked behind
    it have to count when panels are deduplicated."""

    def bundle(*later_cells: str) -> str:
        variants = [
            [
                a_matrix(
                    **{
                        **LABELLED,
                        "cell_labels": {"speed": {"1": "Slow"}, "care": {"1": cell}},
                    }
                )
            ]
            for cell in later_cells
        ]
        return render_bundle(
            variants[0], {"questions": {"visit": CAROUSEL}}, variants=variants
        )

    html = bundle("Like the bakery", "Like the florist")
    assert html.count('<template class="preview-matrix-carousel-options"') == 2
    assert html.count("Like the bakery") == html.count("Like the florist") == 1
    # Nothing differs, so there is still one panel serving both.
    same = bundle("Like the bakery", "Like the bakery")
    assert same.count('<template class="preview-matrix-carousel-options"') == 1


def test_an_option_label_wins_over_a_column_label_in_a_full_width_row():
    """The reference folds the option label in first, then looks for a column
    label under the folded text and finds none. The heading shows both."""
    html = render_question(a_matrix(**{**LABELLED, "option_labels": {"1": "Low"}}))
    stack, table = html.split('<div class="edsl-matrix-table-view')
    assert "1 - Low" in stack and "Poor" not in stack
    assert "Low" in table and "Poor" in table


def test_a_label_is_escaped():
    labels = {"speed": "<b>Fast</b>", "care": "The staff's care"}
    html = render_question(a_matrix(**{**LABELLED, "item_labels": labels}))
    assert "&lt;b&gt;Fast&lt;/b&gt;" in html and "staff&#x27;s care" in html


# --------------------------------------------------------------------------
# The table's own shape
# --------------------------------------------------------------------------


def test_the_option_count_is_handed_to_the_table():
    """The one part of the grid a stylesheet cannot know.

    Both column widths come off this property, so custom CSS rebalances a grid
    by setting it and nothing else.
    """
    html = render_question(a_matrix(question_options=["a", "b", "c"]))
    assert "--edsl-matrix-option-count:3" in html


def test_a_column_is_declared_for_the_labels_and_one_per_option():
    html = render_question(a_matrix(question_options=["a", "b", "c"]))
    colgroup = html[html.index("<colgroup>") : html.index("</colgroup>")]
    # On the class, not on bare text: the option columns name the label column
    # too, since their width is what is left after it.
    assert colgroup.count('class="edsl-matrix-item-column') == 1
    assert colgroup.count('class="edsl-matrix-option-column') == 3


def test_the_label_column_has_no_heading():
    """Empty in the reference too: the space is what lets the option headings
    sit over their own columns."""
    html = render_question(a_matrix())
    header = html[html.index("edsl-matrix-header-row") :]
    assert 'dark:bg-gray-900"></th>' in header


# --------------------------------------------------------------------------
# The carousel
# --------------------------------------------------------------------------


def test_matrix_carousel_matches_react():
    assert question_case("matrix_carousel") == GOLDENS["matrix_carousel"]


def test_matrix_carousel_labelled_matches_react():
    assert question_case("matrix_carousel_labelled") == GOLDENS["matrix_carousel_labelled"]


def test_matrix_carousel_single_item_matches_react():
    """Both arrows disabled, and "1 of 1"."""
    assert (
        question_case("matrix_carousel_single_item")
        == GOLDENS["matrix_carousel_single_item"]
    )


def test_matrix_carousel_no_items_matches_react():
    """Recorded rather than reasoned out.

    The reference does not special-case an empty matrix: the status reads
    "Item 1 of 0", the label reads "0 items", and the option group is dropped
    entirely because there is no row for it to answer. Every one of those is a
    thing a transcription would have guessed wrong.
    """
    assert question_case("matrix_carousel_no_items") == GOLDENS["matrix_carousel_no_items"]


def test_a_carousel_is_recognized_from_the_schema_and_nothing_else():
    assert matrix.is_carousel(CAROUSEL)
    assert not matrix.is_carousel(None)
    assert not matrix.is_carousel({})
    assert not matrix.is_carousel({"format": None})
    assert not matrix.is_carousel({"format": {"type": "dropdown"}})


def test_the_carousel_replaces_the_default_views_rather_than_joining_them():
    """One question, one layout. A carousel that still emitted a table would be
    two sets of radios answering the same rows, and the hidden set would uncheck
    the visible one."""
    html = render_question(a_matrix(), CAROUSEL)
    assert "edsl-matrix-carousel" in html
    assert "edsl-matrix-table" not in html
    assert "edsl-matrix-stack" not in html


def test_a_carousel_is_drawn_by_both_halves():
    """``check`` and the renderer have to agree, whichever way the answer goes.

    This was the property that held the *declined* carousel honest; it is worth
    just as much now that the answer is "drawn", since a classifier still
    promising a note would send someone looking for one.
    """
    question = a_matrix()
    assert "edsl-preview-note" not in render_question(question, CAROUSEL)
    assert inspection.classify(question, CAROUSEL) == "drawn"
    assert "reason" not in inspection.describe(question, 1, CAROUSEL)


def test_only_the_row_on_screen_carries_options():
    """The reference's own shape: the option list sits outside the carousel and
    is re-rendered for whichever row is showing, so the server emits one."""
    html = render_question(
        a_matrix(question_items=["The food", "The staff", "Value"]), CAROUSEL
    )
    assert html.count('role="radiogroup"') == 1
    assert 'aria-labelledby="visit_item_0"' in html
    # Every row is still a slide, because that is what there is to scroll to.
    assert html.count("edsl-matrix-carousel-slide") == 3


def test_only_the_row_on_screen_is_left_out_of_aria_hidden():
    html = render_question(
        a_matrix(question_items=["The food", "The staff", "Value"]), CAROUSEL
    )
    # On the slides, not on the page: the two nav arrows are decorative and
    # carry aria-hidden of their own, so an unscoped count reads four.
    slides = re.findall(r'<div class="edsl-matrix-carousel-slide[^>]*>', html)
    assert len(slides) == 3
    assert sum('aria-hidden="false"' in slide for slide in slides) == 1
    assert sum('aria-hidden="true"' in slide for slide in slides) == 2


def test_the_carousel_uses_the_tables_id_scheme_not_the_stacked_lists():
    """The stacked list scopes its names under ``_stack`` because it shares a
    page with the table. The carousel replaces both, so there is nothing to
    collide with and the reference leaves its ids unscoped."""
    html = render_question(a_matrix(), CAROUSEL)
    assert 'id="visit_0_0"' in html and 'name="visit_0"' in html
    assert "_stack" not in html


def test_carousel_ids_are_built_from_indices_not_from_row_text():
    html = render_question(
        a_matrix(question_items=["The staff's attention"]), CAROUSEL
    )
    for identifier in re.findall(r'id="([^"]+)"', html):
        assert " " not in identifier and "'" not in identifier


def test_a_parked_option_group_is_the_same_markup_as_the_recorded_one():
    """What lets the page script swap rows without writing markup.

    Row 0's group is compared against the reference by the parity test above.
    Every other row is the same include with a different index, so holding the
    two to each other holds all of them to the recording.
    """
    question = CASES["matrix_carousel"]["question"]
    recorded = GOLDENS["matrix_carousel"]
    row_zero = matrix.render_carousel_options(question, 0)
    assert row_zero in recorded

    row_two = matrix.render_carousel_options(question, 2)
    assert row_two == row_zero.replace("visit_item_0", "visit_item_2").replace(
        "visit_0_", "visit_2_"
    ).replace('name="visit_0"', 'name="visit_2"')


# --------------------------------------------------------------------------
# What the page gives the carousel script
# --------------------------------------------------------------------------
#
# The arrows and the auto-advance are behaviour, not markup, so there is no
# recording to hold them to and they are reimplemented -- the second and last
# place here that does. What *can* be checked from Python is the arrangement
# that keeps the script from writing markup: every row's options are rendered
# by this package and parked, and the script only moves them.


def test_a_carousel_page_carries_the_parked_rows_and_the_script():
    page = runway_renderer.render_page(a_matrix(), CAROUSEL)
    assert 'class="preview-matrix-carousel-options"' in page
    assert "ADVANCE_DELAY_MS" in page


def test_an_ordinary_matrix_page_carries_neither():
    """A survey with no carousel pays for none of it."""
    page = runway_renderer.render_page(a_matrix())
    assert "preview-matrix-carousel-options" not in page
    assert "ADVANCE_DELAY_MS" not in page


def test_the_parked_rows_are_the_ones_the_page_did_not_open_with():
    """Row 0 is on the page already -- it is the one the reference renders and
    the one a golden covers -- so parking it again would be a second copy of the
    only group anything checks."""
    question = a_matrix(question_items=["A", "B", "C"])
    page = runway_renderer.render_page(question, CAROUSEL)
    parked = re.search(
        r'<template class="preview-matrix-carousel-options"[^>]*>(.*?)</template>',
        page,
        re.S,
    ).group(1)
    assert parked.count('role="radiogroup"') == 2
    assert re.findall(r'aria-labelledby="(visit_item_\d+)"', parked) == [
        "visit_item_1",
        "visit_item_2",
    ]


def test_every_row_keeps_a_radio_group_name_of_its_own():
    """One name is one group. Rows sharing a name would uncheck each other as
    the respondent moved between them, which is the whole reason the reference
    names a matrix's groups per row rather than per question."""
    page = runway_renderer.render_page(
        a_matrix(question_items=["A", "B", "C"]), CAROUSEL
    )
    names = re.findall(r'<input [^>]*name="(visit_\d+)"', page)
    assert set(names) == {"visit_0", "visit_1", "visit_2"}


def test_the_advance_setting_reaches_the_page():
    """Absent means on, which is the reference's reading of the same field."""
    on = runway_renderer.render_page(a_matrix(), CAROUSEL)
    off = runway_renderer.render_page(
        a_matrix(), {"format": {"type": "carousel", "advance_on_select": False}}
    )
    assert 'data-advance="true"' in on
    assert 'data-advance="false"' in off


def test_a_bundle_parks_one_template_per_carousel_and_ships_one_script():
    questions = [
        a_matrix(question_name="first"),
        a_matrix(question_name="second"),
        a_matrix(question_name="plain"),
    ]
    page = runway_renderer.render_bundle(
        questions,
        {
            "questions": {
                "first": CAROUSEL,
                "second": CAROUSEL,
            }
        },
    )
    assert page.count('class="preview-matrix-carousel-options"') == 2
    assert page.count("var ADVANCE_DELAY_MS") == 1
    # The one that asked for no carousel still gets its grid.
    assert "edsl-matrix-table" in page


def test_a_single_row_carousel_parks_nothing():
    """Nothing to move to, so nothing to park -- and the reference disables both
    arrows, which the recorded case holds."""
    page = runway_renderer.render_page(a_matrix(question_items=["Only"]), CAROUSEL)
    parked = re.search(
        r'<template class="preview-matrix-carousel-options"[^>]*>(.*?)</template>',
        page,
        re.S,
    ).group(1)
    assert parked == ""


# --------------------------------------------------------------------------
# Piping
# --------------------------------------------------------------------------


def test_a_piped_axis_gets_an_explanatory_row():
    """Rows and columns can both be piped, and neither can be enumerated
    outside a live run. The reference is handed a resolved grid by the server
    and would not survive being handed the template instead."""
    for key in ("question_items", "question_options"):
        html = render_question(a_matrix(**{key: "{{ scenario.rows }}"}))
        # The unresolved text is shown rather than hidden: it says what will be
        # there, and it points at the reference that has yet to resolve.
        assert "{{ scenario.rows }}" in html
        assert "In a live survey" in html
        assert "edsl-matrix-table" in html


def test_a_matrix_with_no_rows_still_renders_a_page():
    """Not a question, but a shape the server can send, and it must not take
    the page down with it."""
    html = render_question(a_matrix(question_items=[]))
    assert "edsl-matrix-table" in html
    assert "<tbody></tbody>" in html


def _main() -> int:
    failures = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc or '(assertion failed)'}")
        else:
            print(f"ok   {name}")
    print("\n" + ("all passed" if not failures else f"{failures} failure(s)"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_main())
