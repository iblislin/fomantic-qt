# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.container`: the responsive widths, `text container`, `fluid`,
`wide` and the `left` / `center` / `right aligned` and `justified` variants,
around one paragraph of text.

Every visual value comes from ``TOKENS`` (the container's LESS scope:
site.variables then container.variables). Fomantic declares no transition or
animation for a container, so there is no transition table.

A container is a block with no box of its own (no background, border or
padding): what a reader sees is its width, its centring margins and the text
inside. Its width is a function of the *viewport* width (four media queries,
``breakpoint``), not of the widget's parent, so ``Container`` takes both the
width of its containing block (``available_width``) and ``viewport_width``.
The paragraph inside is laid out the way a browser lays out a `<p>` of Latin
text: greedy breaks at spaces (``_textflow.wrap``), and for `justified` the
extra space of every line but the last shared equally among its spaces.

The harness compares the large-monitor layout (a 1401 px viewport); the other
three breakpoints are ported from the same tokens and pinned against the pinned
CSS by tests/test_container.py, but no pixel or geometry comparison covers them
(a harness page has one viewport width).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import BoxWidget, Exposed, draw_text, font, lengths_of, text_width
from fomantic_qt._css import colour, px, mark_px
from fomantic_qt._textflow import kept_lines, lu_floor, lu_round
from fomantic_qt.text import inline_box

__all__ = ["Container", "TOKENS", "ALIGNS", "breakpoint", "resolve", "layout"]

ALIGNS = ("left", "center", "right", "justified")
MARKER_WORD = 2   # the word the harness wraps in a `<span>` (its rect shows the alignment)

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "lineHeight": "1.4285em",              # the page's, which a plain container inherits
    "wideRatio": "1.2",
    "mobileGutter": "1em",
    "tabletBreakpoint": "768px",
    "computerBreakpoint": "992px",
    "largeMonitorBreakpoint": "1200px",
    "largestMobileScreen": "767.98px",
    "largestTabletScreen": "991.98px",
    "largestSmallMonitor": "1199.98px",
    "scrollbarWidth": "17px",
    "tabletMinimumGutter": "14px",
    "tabletWidth": "723px",
    "tabletWideWidth": "867.6px",
    "computerMinimumGutter": "21px",
    "computerWidth": "933px",
    "computerWideWidth": "1119.6px",
    "largeMonitorMinimumGutter": "28px",
    "largeMonitorWidth": "1127px",
    "largeMonitorWideWidth": "1352.4px",
    "textWidth": "700px",
    "textLineHeight": "1.5",
    "textSize": "1.14285714rem",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "computerBreakpoint", "computerMinimumGutter", "computerWideWidth",
        "computerWidth", "largeMonitorBreakpoint", "largeMonitorMinimumGutter",
        "largeMonitorWideWidth", "largeMonitorWidth", "largestMobileScreen",
        "largestSmallMonitor", "largestTabletScreen", "scrollbarWidth", "tabletBreakpoint",
        "tabletMinimumGutter", "tabletWideWidth", "tabletWidth", "textWidth")


def breakpoint(viewport_width: float) -> str:
    """Which of container.css's four media queries a viewport width falls in."""
    T = TOKENS
    if viewport_width <= px(T["largestMobileScreen"]):
        return "mobile"
    if viewport_width <= px(T["largestTabletScreen"]):
        return "tablet"
    if viewport_width <= px(T["largestSmallMonitor"]):
        return "computer"
    return "largeMonitor"


@dataclass
class ContainerStyle:
    width: float                 # the used width of the border box
    margin_left: float
    margin_right: float
    max_width: str               # as computed: `100%` or `700px`
    font_px: float
    line_height: float           # of the container itself, as the computed value reports it
    p_line_height: float         # of the `<p>` in it (site.css: 1.4285em of the paragraph's font)
    text_align: str              # computed: `start` unless an aligned variant
    hyphens: str
    color: object


def resolve(fluid: bool = False, text_container: bool = False, wide: bool = False,
            align: str | None = None, available_width: float = 1369.0,
            viewport_width: float = 1401.0) -> ContainerStyle:
    """container.css's cascade for one class set, flattened.

    ``available_width``: the width of the containing block (a gallery cell).
    """
    T = TOKENS
    if align is not None and align not in ALIGNS:
        raise ValueError(f"unknown container alignment {align!r}")
    em = px(T["emSize"])
    fs = round(float(T["textSize"][:-3]) * em, 4) if text_container else em   # `@large`, in rem
    max_px = px(T["textWidth"]) if text_container else available_width
    bp = breakpoint(viewport_width)
    if fluid:
        width, ml, mr = available_width, 0.0, 0.0       # `width: 100%`, no centring margins
    elif bp == "mobile":
        gutter = float(T["mobileGutter"][:-2]) * fs     # `1em` of the container's own font
        width, ml, mr = available_width - 2 * gutter, gutter, gutter
    else:
        key = bp + ("WideWidth" if wide else "Width")
        width, ml, mr = px(T[key]), None, None
    width = lu_floor(min(width, max_px))                # `max-width` wins; a length is 1/64 px
    if ml is None:                                      # `margin: auto`: the left share is
        ml = lu_floor((available_width - width) / 2)    # floored to 1/64, the right gets the rest
        mr = available_width - width - ml
    page_lh = float(T["lineHeight"][:-2])               # `@lineHeight: 1.4285em`, site.css's `p`
    lh = float(T["textLineHeight"]) * fs if text_container else page_lh * em
    plh = page_lh * fs
    return ContainerStyle(
        width=width, margin_left=ml, margin_right=mr,
        max_width=f"{max_px:g}px" if text_container else "100%", font_px=fs,
        line_height=round(lh, 4), p_line_height=round(plh, 4),
        text_align={"left": "left", "center": "center", "right": "right",
                    "justified": "justify"}.get(align, "start"),
        hyphens="auto" if align == "justified" else "manual", color=colour(T["textColor"]))


@dataclass
class Layout:
    """A container's boxes, in CSS px from the widget's (containing block's) top-left."""
    box: QRectF                          # the container's border box
    paragraph: QRectF                    # the `<p>` (the box, for a container this simple)
    lines: list[str]
    line_x: list[float]                  # the left of every line's text
    line_gap: list[float]                # extra width added to each space (justified)
    line_height: float
    word: QRectF                         # the marker word's inline box (first line), or empty


def _line_layout(style: ContainerStyle, text: str, align: str | None):
    lines = kept_lines(text, style.width, style.font_px, 400)
    xs, gaps = [], []
    for i, line in enumerate(lines):
        w = text_width(line, style.font_px, 400)
        gap = 0.0
        if align == "center":
            x = lu_floor((style.width - w) / 2)
        elif align == "right":
            x = style.width - w
        else:
            x = 0.0
            spaces = line.count(" ")
            if align == "justified" and i < len(lines) - 1 and spaces:
                gap = (style.width - w) / spaces
        xs.append(x)
        gaps.append(gap)
    return lines, xs, gaps


def layout(style: ContainerStyle, text: str, align: str | None = None) -> Layout:
    lines, xs, gaps = _line_layout(style, text, align)
    lh = lu_round(style.p_line_height)
    height = lh * len(lines)
    box = QRectF(style.margin_left, 0.0, style.width, height)
    asc, desc = inline_box(style.font_px)
    first = lines[0].split(" ") if lines else []
    if len(first) <= MARKER_WORD:           # a text this short has no marker word
        return Layout(box, QRectF(box), lines, xs, gaps, lh, QRectF())
    prefix = " ".join(first[:MARKER_WORD]) + " "
    word = first[MARKER_WORD]
    wx = xs[0] + text_width(prefix, style.font_px, 400) + gaps[0] * prefix.count(" ")
    wy = math.floor((lh - (asc + desc)) / 2)
    return Layout(box, QRectF(box), lines, xs, gaps, lh,
                  QRectF(style.margin_left + wx, wy, text_width(word, style.font_px, 400),
                         asc + desc))


class Container(BoxWidget):
    """`.ui.container` around one paragraph, as wide as its containing block."""

    def __init__(self, text: str, fluid: bool = False, text_container: bool = False,
                 wide: bool = False, align: str | None = None, available_width: float = 1369.0,
                 viewport_width: float = 1401.0, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self.variant = dict(fluid=fluid, text_container=text_container, wide=wide, align=align,
                            available_width=available_width, viewport_width=viewport_width)
        self.align = align
        resolve(**self.variant)  # validate early

    def text(self) -> str:
        return self._text

    def state(self) -> str:
        return "default"

    def style_now(self) -> ContainerStyle:
        return resolve(**self.variant)

    def layout_now(self) -> Layout:
        # (lengths only: a layout asks for it many times and needs no colour)
        return layout(lengths_of(self, Container, resolve, (TOKENS,), **self.variant), self._text,
                      self.align)

    def box_dict(self) -> dict:
        b = self.layout_now().box
        return {"x": b.x(), "y": b.y(), "width": b.width(), "height": b.height()}

    def sizeHint(self) -> QSize:
        lay = self.layout_now()
        return QSize(math.ceil(self.variant["available_width"]), math.ceil(lay.box.height()))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        lay = self.layout_now()
        asc, desc = inline_box(s.font_px)
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setFont(font(s.font_px, 400))
        p.setPen(s.color)
        base = math.floor((lay.line_height - (asc + desc)) / 2) + asc
        exposed = Exposed(event.region())
        for i, line in enumerate(lay.lines):
            if not exposed.meets(QRectF(0.0, lay.box.y() + i * lay.line_height, self.width(),
                                        lay.line_height), s.font_px):
                continue
            x = lay.box.x() + lay.line_x[i]
            y = lay.box.y() + i * lay.line_height + base
            if lay.line_gap[i]:
                words = line.split(" ")
                for k, w in enumerate(words):   # the same positions `layout` gives the marker
                    before = text_width(" ".join(words[:k]) + " ", s.font_px, 400) if k else 0.0
                    draw_text(p, QPointF(x + before + k * lay.line_gap[i], y), w)
            else:
                draw_text(p, QPointF(x, y), line)
        p.end()
