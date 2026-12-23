# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.divider`: plain, hidden, section, horizontal (with text) and
vertical (inside a box that is its positioning context).

Every visual value comes from ``TOKENS`` (the divider's LESS scope:
site.variables then divider.variables). Fomantic declares no transition or
animation for a divider, so there is no transition table.

- plain / hidden / section: an empty block of height 0 whose top and bottom
  borders are the rule (a hidden one keeps the space and paints nothing).
- horizontal: a table of three cells, `::before`, the text, `::after`. The
  two outer cells share what the text leaves and each draws Fomantic's own
  1440 x 2 line image (``assets/images/fomantic/divider-horizontal.png``, decoded
  unmodified from the data URI in divider.css), right- / left-aligned 1em
  from the text.
- vertical: absolutely positioned at the centre of its box, `::before` and
  `::after` are two 2 px wide lines above and below the text.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import (Box, BoxWidget, baseline, draw_text, font, lengths_of, paint_box,
                              text_width)
from fomantic_qt._css import colour, px, mark_px
from fomantic_qt._textflow import lu_round

__all__ = ["Divider", "TOKENS", "VARIANTS", "resolve", "layout", "LINE_IMAGE"]

VARIANTS = ("plain", "hidden", "section", "horizontal", "vertical")
LINE_IMAGE = Path(__file__).resolve().parent / "assets" / "images" / "fomantic" / \
    "divider-horizontal.png"
MARGIN = "1rem"      # `@margin: 1rem 0` is a two-value shorthand, not a token tier 1 can read

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "medium": "14px",                      # 1rem, the divider's font size
    "textColor": "rgba(0, 0, 0, 0.87)",
    "color": "rgba(0, 0, 0, 0.85)",
    "fontWeight": "bold",
    "letterSpacing": "0.05em",
    "shadowColor": "rgba(34, 36, 38, 0.15)",
    "shadowWidth": "1px",
    "highlightColor": "rgba(255, 255, 255, 0.1)",
    "highlightWidth": "1px",
    "horizontalDividerMargin": "14px",     # 1em
    "verticalDividerMargin": "14px",       # 1rem
    "sectionMargin": "28px",               # 2rem
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "highlightWidth", "shadowWidth")

_WEIGHTS = {"bold": 700, "normal": 400}
TEXT_TRANSFORM = "uppercase"   # a literal in divider.less, not a variable


@dataclass
class DividerStyle:
    box: Box                       # the element (the wrapper box, for a vertical one)
    font_px: float
    letter_spacing: float
    margin_top: float
    margin_bottom: float
    line_height: float             # `line-height: 1` (0 for a vertical divider)
    display: str
    text_weight: int               # the divider's own weight, also on a vertical one's text
    text_color: QColor             # the divider's own colour (`.85`), also on a vertical one
    shadow: QColor
    highlight: QColor
    text_margin: float             # 1em between a horizontal divider's line and its text
    vertical_margin: float


def resolve(variant: str = "plain") -> DividerStyle:
    """divider.css's cascade for one variant, flattened."""
    T = TOKENS
    if variant not in VARIANTS:
        raise ValueError(f"unknown divider variant {variant!r}")
    em = px(T["emSize"])
    fs = px(T["medium"])
    ls = float(T["letterSpacing"][:-2]) * fs
    text = colour(T["color"])
    shadow, highlight = colour(T["shadowColor"]), colour(T["highlightColor"])
    margin = float(MARGIN[:-3]) * em
    box = Box(background=QColor(0, 0, 0, 0), color=text, font_px=fs,
              font_weight=_WEIGHTS[T["fontWeight"]], border_color=QColor(text))
    display, line, mt = "block", fs, margin
    if variant in ("plain", "hidden", "section"):
        box.border_width = (px(T["shadowWidth"]), 0.0, px(T["highlightWidth"]), 0.0)
        box.side_colors = (shadow, QColor(text), highlight, QColor(text))
        if variant == "hidden":   # `border-color: transparent !important`
            clear = QColor(0, 0, 0, 0)
            box.side_colors = (clear, QColor(clear), QColor(clear), QColor(clear))
        if variant == "section":
            mt = px(T["sectionMargin"])
    elif variant == "horizontal":
        display = "table"
    else:   # vertical: the wrapper is a plain block, the divider is positioned in it
        box = Box(background=QColor(0, 0, 0, 0), color=colour(T["textColor"]), font_px=em,
                  font_weight=400, border_color=colour(T["textColor"]))
        display, line, mt = "block", 0.0, 0.0
    return DividerStyle(box, fs, ls, mt, mt if variant != "vertical" else 0.0, line, display,
                        _WEIGHTS[T["fontWeight"]], text, shadow, highlight, px(T["horizontalDividerMargin"]),
                        px(T["verticalDividerMargin"]))


@dataclass
class Layout:
    """A divider's boxes in CSS px from the element's (or wrapper's) top-left."""
    width: float
    height: float
    text_width: float = 0.0
    before: QRectF | None = None      # `::before` (a cell, or a vertical line)
    after: QRectF | None = None
    text: QRectF | None = None        # the text cell (horizontal) / the divider (vertical)


def _text_width(style: DividerStyle, text: str) -> float:
    shown = text.upper()
    return lu_round(text_width(shown, style.font_px, style.text_weight)
                    + len(shown) * style.letter_spacing)


def layout(style: DividerStyle, variant: str, width: float, height: float,
           text: str) -> Layout:
    """The boxes of one divider; ``height`` is a vertical divider's box height."""
    b = style.box
    if variant in ("plain", "hidden", "section"):
        return Layout(width, b.border_width[0] + b.border_width[2])
    tw = _text_width(style, text)
    if variant == "horizontal":
        side = (width - tw) / 2
        h = style.line_height
        return Layout(width, h, tw, QRectF(0, 0, side, h), QRectF(side + tw, 0, side, h),
                      QRectF(side, 0, tw, h))
    # vertical: `top: 50%; left: 50%; height: 50%; transform: translateX(-50%)`;
    # `::before` / `::after` are `left: 50%` of the divider, 2 px wide (two 1 px borders),
    # `height: calc(100% - 1rem)` of it, above and below the divider's top / bottom.
    top, div_h = height / 2, height / 2
    line_h = div_h - style.vertical_margin
    x = width / 2 - tw / 2       # the divider, after its translateX(-50%)
    # The translated divider is a layer rasterised on its own pixel grid: its
    # pseudo-elements' `left: 50%` (tw / 2, fractional) lands on a whole pixel
    # of that grid, and the layer is then shifted by the fractional x. Measured:
    # the line's dark column is 0.7 on one page pixel and 0.3 on the next.
    line_x = x + int(tw / 2 + 0.5)
    return Layout(width, height, tw,
                  QRectF(line_x, top - div_h, 2.0, line_h),
                  QRectF(line_x, top + div_h - line_h, 2.0, line_h),
                  QRectF(x, top, tw, div_h))


_IMAGE: QImage | None = None


def line_image() -> QImage:
    global _IMAGE
    if _IMAGE is None:
        _IMAGE = QImage(str(LINE_IMAGE))
    return _IMAGE


def line_image_css() -> str:
    """The computed `background-image` text of a horizontal divider's cells."""
    return f'url("data:image/png;base64,{base64.b64encode(LINE_IMAGE.read_bytes()).decode()}")'


class Divider(BoxWidget):
    """`.ui.divider`; ``text`` is a horizontal or vertical divider's label."""

    def __init__(self, text: str = "", variant: str = "plain", width: float = 368.0,
                 height: float = 60.0, parent: QWidget | None = None):
        super().__init__(parent)
        self._text, self.variant = text, variant
        self._width, self._height = width, height
        resolve(variant)  # validate early

    def text(self) -> str:
        return self._text

    def state(self) -> str:
        return "default"

    def style_now(self) -> DividerStyle:
        return resolve(self.variant)

    def layout_now(self) -> Layout:
        # (lengths only: a layout asks for it many times and needs no colour)
        return layout(lengths_of(self, Divider, resolve, (TOKENS,), self.variant), self.variant,
                      self._width, self._height, self._text)

    def box_dict(self) -> dict:
        lay = self.layout_now()
        return {"x": 0.0, "y": 0.0, "width": lay.width, "height": lay.height}

    def sizeHint(self) -> QSize:
        lay = self.layout_now()
        return QSize(round(lay.width), round(lay.height))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        lay = self.layout_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        if self.variant in ("plain", "hidden", "section"):
            paint_box(p, QRectF(0, 0, lay.width, lay.height), s.box)
        elif self.variant == "horizontal":
            self._paint_line(p, lay.before, s, right=True)
            self._paint_line(p, lay.after, s, right=False)
            self._paint_text(p, s, lay.text.x(), lay.text.y())
        else:
            # border-left `shadow`, border-right `highlight`, each 1 px
            line = Box(background=QColor(0, 0, 0, 0), color=s.text_color,
                       border_width=(0.0, 1.0, 0.0, 1.0),
                       side_colors=(s.shadow, s.highlight, s.shadow, s.shadow))
            for r in (lay.before, lay.after):
                paint_box(p, r, line)
            self._paint_text(p, s, lay.text.x(), lay.text.y())
        p.end()

    def _paint_line(self, p: QPainter, cell: QRectF, s: DividerStyle, right: bool) -> None:
        """Fomantic's line image, no-repeat, `right 1em top 50%` (before) or
        `left 1em top 50%` (after) inside the cell, clipped to it."""
        img = line_image()
        y = cell.y() + (cell.height() - img.height()) * 0.5
        x = (cell.right() - s.text_margin - img.width()) if right else cell.x() + s.text_margin
        p.save()
        p.setClipRect(cell)
        p.drawImage(QPointF(x, y), img)
        p.restore()

    def _paint_text(self, p: QPainter, s: DividerStyle, x: float, top: float) -> None:
        f = font(s.font_px, s.text_weight)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, s.letter_spacing)
        p.setFont(f)
        p.setPen(s.text_color)
        draw_text(p, QPointF(x, baseline(top, s.line_height, s.font_px, s.text_weight)),
                     self._text.upper())
