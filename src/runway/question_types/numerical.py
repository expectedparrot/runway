"""Renderer for ``numerical``: a number a respondent types in.

This draws one of the type's formats. ``input`` is a single number field, and it
is what the reference renders when the humanize schema says nothing about format
-- so it is what nearly every numerical question previews as.

The others -- ``slider``, ``thermometer`` and ``gauge`` -- carry their own
minimum, maximum and step. They are not transcribed, and not guessed at either:
a question configured for one takes the stand-in through :func:`declines`,
because drawing the number field there would show a control the respondent is
never served.

The markup lives in ``templates/questions/numerical.html`` and is verified
byte-for-byte against the reference component's server-rendered output.
"""

from __future__ import annotations

from markupsafe import Markup

from ..blocks import prepared
from ..markdown import render_question_text
from ..templating import render as render_template
from . import formats

TEMPLATE = "questions/numerical.html"


DRAWN_FORMATS = ("input",)


def declines(question: dict, humanize_schema: dict | None = None) -> str | None:
    """Why this question gets no control, or None if it gets one."""
    return formats.declines(humanize_schema, DRAWN_FORMATS)


def render(question: dict, humanize_schema: dict | None = None) -> str:
    """Render a numerical question as static HTML.

    ``humanize_schema`` selects the format, and only ``input`` reaches here --
    :func:`declines` sends the rest to the stand-in one level up. Nothing else in the
    schema changes this markup: the field carries no bounds, since the reference
    puts none on it either.
    """
    return render_template(
        TEMPLATE,
        question_text_html=Markup(
            render_question_text(question.get("question_text", ""))
        ),
        question_text_blocks=prepared(question.get("question_text_blocks")),
    )
