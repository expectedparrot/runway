"""A question drawn once per scenario keeps each copy's controls to itself.

The copies share a document. If they shared ids too, clicking a label in one
would select the control in another, which may be hidden.

Runs under pytest, or directly: python tests/test_scenario_ids.py
"""

from __future__ import annotations

import re
from collections import Counter

from runway import render_bundle

GRID = {"question_items": ["speed", "care"], "question_options": ["1", "2"]}
COLUMNS = [
    {"key": "often", "label": "How often?", "kind": "radio", "options": ["Never", "Daily"]},
    {"key": "why", "label": "Why?", "kind": "checkbox", "options": ["Fun", "Health"]},
    {"key": "where", "label": "Where?", "kind": "dropdown", "options": ["Park", "Home"]},
    {"key": "note", "label": "Note", "kind": "text", "fields": [{"key": "a", "label": "A"}]},
]

# question type, its own fields, humanize schema
CASES = [
    ("matrix", GRID, None),
    ("matrix", GRID, {"format": {"type": "carousel"}}),
    ("checkbox_matrix", GRID, None),
    ("side_by_side", {"question_items": ["a", "b"], "question_columns": COLUMNS}, None),
    ("checkbox", {"question_options": ["1", "2"]}, None),
    ("checkbox_with_other", {"question_options": ["1", "2"]}, None),
    ("multiple_choice", {"question_options": ["1", "2"]}, None),
    ("multiple_choice_with_other", {"question_options": ["1", "2"]}, None),
    ("numerical_range", {}, None),
    ("free_text", {}, {"comment": {"label": "Anything else?"}}),
]


def _bundle(question_type: str, fields: dict, schema: dict | None, shops: list[str]) -> str:
    variants = [
        [
            {
                "question_name": "visit",
                "question_type": question_type,
                "question_text": f"Rate {shop}",
                **fields,
            }
        ]
        for shop in shops
    ]
    return render_bundle(variants[0], {"questions": {"visit": schema}}, variants=variants)


def _copies(html: str) -> list[str]:
    """Each panel's markup, with the carousel rows parked for it."""
    panels = re.split(r'(?=<div class="preview-panel)', html)[1:]
    panels[-1] = re.split(r"<template|<script", panels[-1])[0]
    parked = re.findall(
        r'<template class="preview-matrix-carousel-options".*?</template>', html, re.S
    )
    return [
        panel + (parked[index] if parked else "") for index, panel in enumerate(panels)
    ]


def test_no_two_copies_share_an_id_or_a_radio_group():
    for case in CASES:
        copies = _copies(_bundle(*case, ["Nico", "Ana", "Bo"]))
        assert len(copies) == 3, case
        for copy in copies:
            assert re.search(r"<(input|select|textarea|button)\b[^>]*\s(id|name)=", copy), (
                f"{case[0]} drew no control, so this case checks nothing"
            )
        for attribute in ("id", "name"):
            seen = [set(re.findall(rf'\s{attribute}="([^"]+)"', copy)) for copy in copies]
            repeated = [n for n, count in Counter(n for s in seen for n in s).items() if count > 1]
            assert not repeated, (case[0], attribute, repeated)


def test_everything_that_points_at_an_id_finds_it_in_its_own_copy():
    for case in CASES:
        for copy in _copies(_bundle(*case, ["Nico", "Ana"])):
            ids = set(re.findall(r'\sid="([^"]+)"', copy))
            for value in re.findall(r'\s(?:for|aria-labelledby|aria-describedby)="([^"]+)"', copy):
                missing = set(value.split(" ")) - ids
                assert not missing, (case[0], missing)


def test_the_parked_rows_are_filed_under_the_name_the_script_reads():
    html = _bundle("matrix", GRID, {"format": {"type": "carousel"}}, ["Nico", "Ana"])
    names = re.findall(r'data-question-name="([^"]+)" data-scenario-indices', html)
    labels = re.findall(r'id="([^"]+)_item_0"', html)
    assert [name for name in names if name in labels] == labels


def test_a_page_drawn_once_keeps_the_recorded_ids():
    html = _bundle("matrix", GRID, None, ["Nico", "Nico"])
    assert 'id="visit_0_0"' in html and "copy2-" not in html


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
