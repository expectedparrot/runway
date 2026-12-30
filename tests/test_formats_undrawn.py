"""A format this package does not draw gets a note, never the default control.

The survey app gains formats before they are transcribed here. Falling back to
the type's default would show a control the respondent is never served.

Runs under pytest, or directly: python tests/test_formats_undrawn.py
"""

from __future__ import annotations

from runway import inspection, render_question

SCALE = {"question_options": [1, 2, 3, 4, 5], "option_labels": None}
GRID = {"question_items": ["The food", "The staff"], "question_options": ["Poor", "Good"]}

# type, its own fields, formats drawn, formats not drawn
TYPES = [
    ("linear_scale", SCALE, ["radio", "dropdown"], ["stars"]),
    ("numerical", {}, ["input"], ["slider", "thermometer", "gauge"]),
    ("matrix", GRID, ["table", "carousel"], ["drag_and_drop", "bipolar"]),
    ("multiple_choice", {"question_options": ["Yes", "No"]}, ["radio", "dropdown"], []),
]


def _question(question_type: str, fields: dict) -> dict:
    return {
        "question_name": "q",
        "question_type": question_type,
        "question_text": "How was it?",
        **fields,
    }


def test_an_undrawn_format_gets_a_note_naming_it():
    for question_type, fields, _, undrawn in TYPES:
        question = _question(question_type, fields)
        # The last is one nobody has heard of: a format added later.
        for name in [*undrawn, "hologram"]:
            schema = {"format": {"type": name}}
            html = render_question(question, schema)
            assert "How was it?" in html
            assert "<input" not in html and "<select" not in html, (question_type, name)
            assert (
                f"No preview is available for <code>{question_type}</code> questions "
                f"in the <code>{name}</code> format yet."
            ) in html
            assert inspection.classify(question, schema) == "note"
            assert name in inspection.describe(question, 1, schema)["reason"]


def test_a_drawn_format_and_no_format_keep_their_control():
    for question_type, fields, drawn, _ in TYPES:
        question = _question(question_type, fields)
        schemas = [{"format": {"type": name}} for name in drawn]
        for schema in [None, {}, {"format": None}, *schemas]:
            assert "edsl-preview-note" not in render_question(question, schema)
            assert inspection.classify(question, schema) == "drawn"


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
