# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.rail`: a column beside (or, `internal`, inside) a `ui segment`, absolutely
positioned against the segment's padding box, a `300px` wide, `100%` high box with a `2rem`
gap (`dividing`: a `1px` rule and a `2.5rem` gap; `close` and `very close`: `1em` and `0.5em`
wider and nearer; `attached`: no gap) and the sizes mini to massive (which scale the em gaps).

Every value comes from ``TOKENS`` (the rail's LESS scope: site.variables then rail.variables);
``resolve`` flattens rail.css's cascade, in the order the rules are written, for one rail.
Fomantic declares no transition or animation for a rail, so there is no transition table.

A rail is `position: absolute` and its content overflows it, and a Qt child widget is clipped
to its parent, so a rail is not a widget of its own: ``RailScene`` is the containing block (a
segment) with its rails, laid out by ``layout`` and painted in one pass. The rails' content here
is a `ui segment` with a line of text (what Fomantic's examples put in a rail), painted with the
segment's own style. The border box is `border-box` (reset.css): a rail's `width` includes its
padding and its dividing rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt import segment as _segment
from fomantic_qt._box import baseline, draw_text, exposed_now, font, paint_box, shadow_pad
from fomantic_qt._css import colour, mark_px
from fomantic_qt._len import computed, length
from fomantic_qt._snap import snap

__all__ = ["RailScene", "RailSpec", "RailStyle", "RailLayout", "TOKENS", "SIZES", "resolve",
           "layout"]

SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "width": "300px",
    "height": "100%",
    "distance": "4rem",
    "splitDistance": "2rem",
    "closeDistance": "2em",
    "veryCloseDistance": "1em",
    "splitCloseDistance": "1em",
    "splitVeryCloseDistance": "0.5em",
    "closeWidth": "calc(300px + 1em)",
    "veryCloseWidth": "calc(300px + 0.5em)",
    "dividingBorder": "1px solid rgba(34, 36, 38, 0.15)",
    "dividingDistance": "5rem",
    "splitDividingDistance": "2.5rem",
    "dividingWidth": "302.5px",
    "mini": "0.78571429rem",
    "tiny": "0.85714286rem",
    "small": "0.92857143rem",
    "medium": "1rem",
    "large": "1.14285714rem",
    "big": "1.28571429rem",
    "huge": "1.42857143rem",
    "massive": "1.71428571rem",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "dividingBorder", "dividingWidth", "width")


@dataclass(frozen=True)
class RailSpec:
    """One `.ui.rail`: its ``side``, the modifier classes and ``text`` (the line a `ui segment`
    inside it holds)."""
    side: str
    text: str = ""
    internal: bool = False
    dividing: bool = False
    close: bool = False
    very_close: bool = False
    attached: bool = False
    size: str | None = None

    def __post_init__(self):
        if self.side not in ("left", "right"):
            raise ValueError(f"a rail is `left` or `right`, not {self.side!r}")
        if self.size is not None and self.size not in SIZES:
            raise ValueError(f"unknown rail size {self.size!r}")
        if self.very_close and not self.close:
            raise ValueError("`very close` is two classes: set close too")


@dataclass
class RailStyle:
    """A rail's resolved box (lengths in px)."""
    font_px: float
    width: float                 # the border box's width (`border-box`)
    padding: tuple[float, float]  # left, right
    margin: tuple[float, float]   # left, right
    border: tuple[float, float]   # left, right (the dividing rule)
    inside: bool                 # `left: 0` / `right: 0`, not `right: 100%` / `left: 100%`
    side: str


_CALC = re.compile(r"calc\(\s*([\d.]+)px\s*\+\s*([\d.]+)em\s*\)")


def _calc_width(text: str, em: float) -> float:
    """A `calc(300px + 1em)` token as a LayoutUnit sum."""
    m = _CALC.fullmatch(text.strip())
    if m is None:
        raise ValueError(f"not a calc(<px> + <em>): {text!r}")
    return length(f"{m.group(1)}px") + length(f"{m.group(2)}em", em)


def resolve(spec: RailSpec) -> RailStyle:
    """rail.css's cascade for one rail, the rules applied in the order they are written."""
    T = TOKENS
    em = computed(T[spec.size or "medium"])
    left = spec.side == "left"
    width = length(T["width"])
    gap = length(T["splitDistance"], em)

    def pair(v: float) -> tuple[float, float]:        # the gap on the side away from the segment
        return (0.0, v) if left else (v, 0.0)

    padding = margin = pair(gap)                       # .ui.left.rail / .ui.right.rail
    border = (0.0, 0.0)
    inside = False
    if spec.internal:                                  # .ui.left.internal.rail
        inside = True
        padding = margin = (gap, 0.0) if left else (0.0, gap)   # the gap on the inner side
    if spec.dividing:                                  # .ui.dividing.rail and its sides
        width = length(T["dividingWidth"])
        d = length(T["splitDividingDistance"], em)
        padding = margin = pair(d)
        rule = length(T["dividingBorder"].split()[0])
        border = (0.0, rule) if left else (rule, 0.0)
    if spec.close:                                     # .ui.close.rail
        width = _calc_width(T["closeWidth"], em)
        padding = margin = pair(length(T["splitCloseDistance"], em))
    if spec.very_close:                                # .ui.very.close.rail
        width = _calc_width(T["veryCloseWidth"], em)
        padding = margin = pair(length(T["splitVeryCloseDistance"], em))
    if spec.attached:                                  # .ui.attached.left.rail
        padding = margin = (0.0, 0.0)
    return RailStyle(em, width, padding, margin, border, inside, spec.side)


@dataclass
class RailLayout:
    """A rail's rects, in the scene's coordinates."""
    rect: QRectF                 # the border box
    content: QRectF              # inside the padding and the rule: where the segment sits
    segment: QRectF              # the `ui segment` in the rail


def segment_height() -> float:
    """A `ui segment` holding one line: border, padding, the 20 px line, padding, border."""
    b = _segment.resolve("default").box
    return (b.border_width[0] + b.padding[0] + round(float(_segment.TOKENS["lineHeight"][:-2]))
            + b.padding[2] + b.border_width[2])


def layout(specs: list[RailSpec], container: QRectF) -> list[RailLayout]:
    """Every rail's boxes against ``container``, the segment's PADDING box (a rail is
    positioned against it): `top: 0`, `height: 100%`, `right: 100%` or `left: 100%` (outside)
    or `left: 0` / `right: 0` (internal), the margin pushing it off that edge."""
    out = []
    for spec in specs:
        s = resolve(spec)
        if s.inside:
            x = container.left() + s.margin[0] if s.side == "left" \
                else container.right() - s.margin[1] - s.width
        else:
            x = container.left() - s.margin[1] - s.width if s.side == "left" \
                else container.right() + s.margin[0]
        rect = QRectF(x, container.top(), s.width, container.height())
        cx = x + s.border[0] + s.padding[0]
        cw = s.width - s.border[0] - s.border[1] - s.padding[0] - s.padding[1]
        content = QRectF(cx, rect.top(), cw, rect.height())
        out.append(RailLayout(rect, content, QRectF(cx, rect.top(), cw, segment_height())))
    return out


# -- the scene ------------------------------------------------------------------------------

class RailScene(QWidget):
    """A `ui segment` holding one line of ``text`` with ``rails`` positioned against it, in a
    block whose padding (``pad``: top, right, bottom, left) leaves room for them. The segment is
    a block: as wide as the scene's width less the horizontal padding."""

    def __init__(self, specs: list[RailSpec], text: str = "Segment", width: float = 920.0,
                 pad: tuple[float, float, float, float] = (8.0, 332.0, 8.0, 332.0),
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.specs, self._text, self.pad = list(specs), text, pad
        for s in self.specs:
            resolve(s)
        seg = _segment.resolve("default").box
        self.segment_style = seg
        h = segment_height()
        self.segment_rect = QRectF(pad[3], pad[0], width - pad[1] - pad[3], h)
        bw = seg.border_width
        self.padding_box = self.segment_rect.adjusted(bw[3], bw[0], -bw[1], -bw[2])
        self.layouts = layout(self.specs, self.padding_box)
        self.resize(round(width), round(pad[0] + h + pad[2]))

    def text(self) -> str:
        return self._text

    def state(self) -> str:
        return "default"

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        paint_segment(p, self.segment_rect, self._text)
        rule = colour(TOKENS["borderColor"])
        for spec, lay in zip(self.specs, self.layouts, strict=True):
            s = resolve(spec)
            for r in rule_rects(s, snap(lay.rect)):
                p.fillRect(r, rule)
            paint_segment(p, lay.segment, spec.text)
        p.end()


def rule_rects(s: RailStyle, rect: QRectF) -> list[QRectF]:
    """The dividing rule's pixels: a left rail's is its right edge, a right rail's its left
    (``rect`` is the rail's snapped border box)."""
    out = []
    if s.border[1]:
        out.append(QRectF(rect.right() - s.border[1], rect.top(), s.border[1], rect.height()))
    if s.border[0]:
        out.append(QRectF(rect.left(), rect.top(), s.border[0], rect.height()))
    return out


def paint_segment(p: QPainter, rect: QRectF, text: str) -> None:
    """A `ui segment` of one line of text in ``rect`` (its layout rect: edges snap to pixels)."""
    b = _segment.resolve("default").box
    exposed = exposed_now()
    if exposed.meets(snap(rect), max(map(shadow_pad, b.shadows), default=1)):
        paint_box(p, snap(rect), b, exposed=exposed)
    line = round(float(_segment.TOKENS["lineHeight"][:-2]))
    y = baseline(rect.y() + b.border_width[0] + b.padding[0], line, b.font_px, b.font_weight)
    x = rect.x() + b.border_width[3] + b.padding[3]
    if exposed.meets_text(x, y, text, b.font_px, b.font_weight):
        p.setFont(font(b.font_px, b.font_weight))
        p.setPen(QColor(b.color))
        draw_text(p, QPointF(x, y), text)
