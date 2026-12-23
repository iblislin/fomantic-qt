# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `span.ui.text`: the text colours (and their `inverted` forms), the
`error` / `info` / `success` / `warning` emphasis colours, `disabled` and the
sizes mini to massive.

Every visual value comes from ``TOKENS`` (the text's LESS scope: site.variables
then text.variables). Fomantic declares no transition or animation for
`.ui.text`, so there is no transition table.

A `span.ui.text` is an inline element: its box is the inline box of its text
(the advance of the text wide, the font's rounded ascent plus rounded descent
tall, whatever `line-height: 1` makes of the line around it). ``Text`` is that
box. Sizes are `em` of the surrounding text, ``context_px`` (the page's 14 px
by default).
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QSize
from PySide6.QtGui import QColor, QPainter, QRawFont
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import BoxWidget, Memo, draw_text, font, font_key, lengths_of, text_width
from fomantic_qt._css import colour
from fomantic_qt.config import root_px
from fomantic_qt._textflow import lu_round

__all__ = ["Text", "TOKENS", "COLOURS", "STATES", "SIZES", "resolve", "layout", "inline_box"]

COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal",
           "blue", "violet", "purple", "pink", "brown", "grey", "black")
STATES = ("error", "info", "success", "warning")
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")

TOKENS: dict[str, str] = {
    "textColor": "rgba(0, 0, 0, 0.87)",    # the page's colour a plain `.ui.text` inherits
    "lineHeight": "1",
    "disabledOpacity": "0.45",
    "mini": "0.4em", "tiny": "0.5em", "small": "0.75em", "medium": "1em",
    "large": "1.5em", "big": "2em", "huge": "4em", "massive": "8em",
    "primaryColor": "#2185d0", "secondaryColor": "#1b1c1d",
    "red": "#db2828", "orange": "#f2711c", "yellow": "#fbbd08", "olive": "#b5cc18",
    "green": "#21ba45", "teal": "#00b5ad", "blue": "#2185d0", "violet": "#6435c9",
    "purple": "#a333c8", "pink": "#e03997", "brown": "#a5673f", "grey": "#767676",
    "black": "#1b1c1d",
    "lightPrimaryColor": "#54c8ff", "lightSecondaryColor": "#545454",
    "lightRed": "#ff695e", "lightOrange": "#ff851b", "lightYellow": "#ffe21f",
    "lightOlive": "#d9e778", "lightGreen": "#2ecc40", "lightTeal": "#6dffff",
    "lightBlue": "#54c8ff", "lightViolet": "#a291fb", "lightPurple": "#dc73ff",
    "lightPink": "#ff8edf", "lightBrown": "#d67c1c", "lightGrey": "#dcddde",
    "lightBlack": "#545454",
    "negativeColor": "#db2828", "infoColor": "#31ccec", "positiveColor": "#21ba45",
    "warningColor": "#f2c037",
}

_STATE_TOKEN = {"error": "negativeColor", "info": "infoColor", "success": "positiveColor",
                "warning": "warningColor"}


def colour_token(name: str, inverted: bool = False) -> str:
    """The token a `ui [inverted] <name> text` colour comes from."""
    if name not in COLOURS:
        raise ValueError(f"unknown text colour {name!r}")
    if not inverted:
        return {"primary": "primaryColor", "secondary": "secondaryColor"}.get(name, name)
    return {"primary": "lightPrimaryColor", "secondary": "lightSecondaryColor"}.get(
        name, "light" + name.capitalize())


@dataclass
class TextStyle:
    font_px: float
    line_height: float        # `line-height: 1`, as the computed value reports it (px)
    color: QColor
    opacity: float
    font_weight: int = 400    # inherited from the page


def _em(value: str, context_px: float) -> float:
    if not value.endswith("em"):
        raise ValueError(f"not an em length: {value!r}")
    return round(float(value[:-2]) * context_px, 6)   # 0.4 * 14 is 5.6000000000000005


def resolve(colour_name: str | None = None, inverted: bool = False, state: str | None = None,
            size: str | None = None, disabled: bool = False,
            context_px: float | None = None) -> TextStyle:
    """text.css's cascade for one class set, flattened.

    ``state`` (error / info / success / warning) is declared after the colours in
    text.css, so it wins over a colour; ``inverted`` only changes a colour.
    """
    T = TOKENS
    context_px = root_px() if context_px is None else context_px
    if size is not None and size not in SIZES:
        raise ValueError(f"unknown text size {size!r}")
    if state is not None and state not in STATES:
        raise ValueError(f"unknown text state {state!r}")
    fs = _em(T[size], context_px) if size else context_px
    if state:
        col = colour(T[_STATE_TOKEN[state]])
    elif colour_name:
        col = colour(T[colour_token(colour_name, inverted)])
    else:
        col = colour(T["textColor"])
    return TextStyle(fs, fs * float(T["lineHeight"]), col,
                     float(T["disabledOpacity"]) if disabled else 1.0)


def inline_box(font_px: float, weight: int = 400) -> tuple[int, int]:
    """(ascent, descent) in whole px that Chromium sizes an inline box with: the font's
    hhea ascender and descender scaled to ``font_px`` and each rounded. Qt's own metrics
    are not used: at a fractional size (10.5 px) its ascent is 0.35 px larger and rounds
    a pixel taller than Chromium's."""
    return _inline_boxes.get(font_key(font_px, weight), lambda: _inline_box(font_px, weight))


_inline_boxes = Memo(256)


def _inline_box(font_px: float, weight: int) -> tuple[int, int]:
    raw = QRawFont.fromFont(font(font_px, weight))
    upem = struct.unpack(">H", bytes(raw.fontTable("head"))[18:20])[0]
    ascender, descender = struct.unpack(">hh", bytes(raw.fontTable("hhea"))[4:8])
    return round(ascender * font_px / upem), round(-descender * font_px / upem)


@dataclass
class Layout:
    """The inline box of the text, from its own top-left."""
    width: float
    height: float
    ascent: int


def layout(style: TextStyle, text: str) -> Layout:
    asc, desc = inline_box(style.font_px, style.font_weight)
    return Layout(lu_round(text_width(text, style.font_px, style.font_weight)),
                  float(asc + desc), asc)


class Text(BoxWidget):
    """`span.ui.text`: ``text`` in a colour, a state colour, a size, `disabled`."""

    def __init__(self, text: str = "", colour_name: str | None = None, inverted: bool = False,
                 state: str | None = None, size: str | None = None, disabled: bool = False,
                 context_px: float | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self.variant = dict(colour_name=colour_name, inverted=inverted, state=state, size=size,
                            disabled=disabled, context_px=context_px)
        resolve(**self.variant)  # validate early

    def text(self) -> str:
        return self._text

    def state(self) -> str:
        return "disabled" if self.variant["disabled"] else "default"

    def style_now(self) -> TextStyle:
        return resolve(**self.variant)

    def layout_now(self) -> Layout:
        # (lengths only: a layout asks for it many times and needs no colour)
        return layout(lengths_of(self, Text, resolve, (TOKENS,), **self.variant), self._text)

    def box_dict(self) -> dict:
        lay = self.layout_now()
        return {"x": 0.0, "y": 0.0, "width": lay.width, "height": lay.height}

    def sizeHint(self) -> QSize:
        lay = self.layout_now()
        return QSize(math.ceil(lay.width), round(lay.height))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        lay = self.layout_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(s.opacity)
        p.setFont(font(s.font_px, s.font_weight))
        p.setPen(s.color)
        draw_text(p, QPointF(0.0, lay.ascent), self._text)   # a fractional size exactly
        p.end()
