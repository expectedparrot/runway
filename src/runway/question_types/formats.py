"""Which of a type's formats this package draws.

A humanize schema can ask for a question to be drawn another way -- stars for a
linear scale, a gauge for a number -- and the survey app gains formats before
this package transcribes them. Each renderer that reads ``format`` names the
ones it draws, and anything else is declined. Drawing the default instead would
show a control the respondent is never served, with nothing to say so.
"""

from __future__ import annotations

from collections.abc import Collection


def format_type(humanize_schema: dict | None) -> str | None:
    """The format the schema asks for, or None when it says nothing."""
    return ((humanize_schema or {}).get("format") or {}).get("type")


def declines(humanize_schema: dict | None, drawn: Collection[str]) -> str | None:
    """Why this format gets no control, or None if it is one of ``drawn``."""
    asked = format_type(humanize_schema)
    if asked is None or asked in drawn:
        return None
    return f"the {asked} format is not transcribed"
