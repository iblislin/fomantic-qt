# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.segment`: default, basic, raised, stacked, padded, vertical, and the
`top attached` / `bottom attached` default segment.

Fomantic declares no transition or animation for these variants (only the
unported `.loading` state animates), so there is no transition table.

A segment is a block: its width is the container's. ``Segment(width=...)``
sets the border-box width; its height follows the text (one line) and the
padding. The widget is larger than the border box by ``PAINT_OUTSET`` on
every side so the outer shadows and the stacked page can paint there.

A segment holds one line of text (``text``) or a layout: ``content_layout`` is a vertical
layout inside the segment's borders and padding, for any child widgets. An attached segment
(`ui top attached segment`, `ui bottom attached segment`) overhangs its container by a border
on each side (`margin: 0 -1px; width: calc(100% + 2px)`): its widget is 2 px narrower than a
plain segment's, so a container that gives both the same cell width gets the overhang.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QVBoxLayout, QWidget

from fomantic_qt._box import (Box, BoxWidget, LayoutWidth, Shadow, baseline, draw_text, font,
                              paint_box, text_width)
from fomantic_qt._css import colour, px, mark_px

__all__ = ["Segment", "TOKENS", "VARIANTS", "resolve", "PAINT_OUTSET"]

VARIANTS = ("default", "basic", "raised", "stacked", "padded", "vertical")
ATTACHED = (None, "top", "bottom")
PAINT_OUTSET = 18  # px: raised's 10px blur (3 sigma = 15) + 2px offset, rounded up

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "fontSize": "14px",
    "lineHeight": "19.999px",          # 1.4285em
    "textColor": "rgba(0, 0, 0, 0.87)",
    "background": "#ffffff",
    "borderWidth": "1px",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "boxShadow": "0px 1px 2px 0px rgba(34, 36, 38, 0.15)",
    "verticalPadding": "14px",         # 1em
    "horizontalPadding": "14px",       # 1em
    "borderRadius": "4px",             # 0.28571429rem
    "raisedBoxShadow": "0px 2px 4px 0px rgba(34, 36, 38, 0.12), "
                       "0px 2px 10px 0px rgba(34, 36, 38, 0.15)",
    "stackedHeight": "6px",
    "stackedPageBackground": "rgba(0, 0, 0, 0.03)",
    "stackedPadding": "19.6px",        # 1em + 0.4em
    "stackedBorderColor": "rgba(34, 36, 38, 0.15)",
    "paddedSegmentPadding": "21px",    # 1.5em
    "solidBorderColor": "#d4d4d5",     # the border of an attached segment
    "attachedBottomBoxShadow": "0px 2px 1px -1px rgba(34, 36, 38, 0.15)",   # @bottomShadow
    "attachedHorizontalOffset": "-1px",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "borderWidth", "boxShadow", "raisedBoxShadow", "stackedHeight",
        "attachedBottomBoxShadow", "attachedHorizontalOffset")

_STACKED_OFFSET = 3.0  # `bottom: -3px`, a literal in segment.less: CSS px, not scaled


@dataclass
class Page:
    """The stacked variant's ::after: a strip hanging below the bottom edge."""
    height: float
    offset: float  # how far its bottom edge sits below the padding box
    background: QColor
    border_width: float
    border_color: QColor


@dataclass
class SegmentStyle:
    box: Box
    page: Page | None
    overhang: float = 0.0   # px the border box sticks out of the container on each side


def shadows(value: str) -> list[Shadow]:
    """'x y blur spread rgba(...), ...' (px lengths, no inset) -> [Shadow]."""
    out = []
    for part in value.split("),"):
        part = part.strip()
        if not part:
            continue
        if not part.endswith(")"):
            part += ")"
        lengths, col = part[:part.index("rgb")].split(), part[part.index("rgb"):]
        x, y, blur, spread = (px(v) for v in lengths)
        out.append(Shadow(x, y, blur, spread, colour(col)))
    return out


def resolve(variant: str = "default", first: bool = True, attached: str | None = None,
            follows_attached: bool = False) -> SegmentStyle:
    """segment.css's cascade for one variant, flattened.

    ``first``: the segment is its parent's first child (`.ui.vertical.segment
    :first-child` drops the top border; a widget cannot see its siblings).

    ``attached``: ``"top"`` or ``"bottom"`` (the default segment only). ``follows_attached``:
    the previous sibling is an attached element (`.ui.attached + .ui.attached.segment:not(.top)
    { border-top: none }`; only a non-top segment is affected).
    """
    T = TOKENS
    if variant not in VARIANTS:
        raise ValueError(f"unknown segment variant {variant!r}")
    if attached not in ATTACHED:
        raise ValueError(f"unknown attached position {attached!r}")
    if attached and variant != "default":
        raise ValueError(f"only the default segment can be attached, not {variant!r}")
    text = colour(T["textColor"])
    bw = px(T["borderWidth"])
    border = colour(T["borderColor"])
    vp, hp = px(T["verticalPadding"]), px(T["horizontalPadding"])
    box = Box(background=colour(T["background"]), color=text, padding=(vp, hp, vp, hp),
              border_width=(bw, bw, bw, bw), border_color=border,
              radius=px(T["borderRadius"]), shadows=shadows(T["boxShadow"]),
              font_px=px(T["fontSize"]), font_weight=400)
    page = None
    overhang = 0.0
    if attached:
        # `.ui.attached.segment`: radius 0, border 1px solid @solidBorderColor, no shadow,
        # `margin: 0 @attachedHorizontalOffset`; the top / bottom rules give back the radius on
        # the outer end and (bottom) the @bottomShadow.
        r = box.radius
        box.border_color = colour(T["solidBorderColor"])
        box.radius = (r, r, 0.0, 0.0) if attached == "top" else (0.0, 0.0, r, r)
        box.shadows = shadows(T["attachedBottomBoxShadow"]) if attached == "bottom" else []
        if follows_attached and attached != "top":
            box.border_width = (0.0, bw, bw, bw)
        overhang = -px(T["attachedHorizontalOffset"])
    elif variant == "raised":
        box.shadows = shadows(T["raisedBoxShadow"])
    elif variant == "stacked":
        box.padding = (vp, hp, px(T["stackedPadding"]), hp)
        page = Page(px(T["stackedHeight"]), _STACKED_OFFSET,
                    colour(T["stackedPageBackground"]), bw, colour(T["stackedBorderColor"]))
    elif variant == "padded":
        p = px(T["paddedSegmentPadding"])
        box.padding = (p, p, p, p)
    elif variant in ("basic", "vertical"):
        # `background: none transparent; box-shadow: none; border: none` (the
        # colour falls back to currentColor); basic also drops the radius,
        # vertical the horizontal padding and radius.
        box.background = QColor(0, 0, 0, 0)
        box.shadows = []
        box.radius = 0.0
        box.border_width = (0.0, 0.0, 0.0, 0.0)
        box.border_color = QColor(text)
        if variant == "vertical":
            box.padding = (vp, 0.0, vp, 0.0)
            if not first:
                box.border_width = (bw, 0.0, 0.0, 0.0)
                box.side_colors = (border, QColor(text), QColor(text), QColor(text))
    return SegmentStyle(box, page, overhang)


class Segment(BoxWidget):
    """`.ui.segment` holding one line of text, or the widgets added to ``content_layout``.

    ``attached``: ``"top"`` / ``"bottom"`` for `ui top attached segment` / `ui bottom attached
    segment`; ``follows_attached``: the element above it is attached too (it then shares its
    edge, so the top border is dropped; see ``resolve``).

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``)."""

    _width = LayoutWidth()

    def __init__(self, text: str = "", variant: str = "default", width: float | None = 300.0,
                 first: bool = True, parent: QWidget | None = None, attached: str | None = None,
                 follows_attached: bool = False):
        super().__init__(parent)
        self._text, self.variant, self.first = text, variant, first
        self.attached, self.follows_attached = attached, follows_attached
        self._width = width
        s = resolve(variant, first, attached, follows_attached)  # validates
        o = float(PAINT_OUTSET)
        h = o - s.overhang      # the border box sticks out of the container by the overhang
        self.margins = (o, h, o, h)
        # The layout sits inside the border box's borders and padding.
        b = s.box
        t, r, bo, left = (self.margins[i] + b.border_width[i] + b.padding[i] for i in range(4))
        self.content_layout = QVBoxLayout(self)
        self.content_layout.setSpacing(0)
        self.content_layout.setContentsMargins(round(left), round(t), round(r), round(bo))

    def text(self) -> str:
        return self._text

    def state(self) -> str:
        return "default"

    def style_now(self) -> SegmentStyle:
        return resolve(self.variant, self.first, self.attached, self.follows_attached)

    def has_content(self) -> bool:
        """Whether widgets sit in ``content_layout`` (they, not the text line, set the size)."""
        return self.content_layout.count() > 0

    def box_height(self) -> float:
        b = self.style_now().box
        t, _, bo, _ = b.padding
        return (b.border_width[0] + t + round(px(TOKENS["lineHeight"])) + bo
                + b.border_width[2])

    def _margin_w(self) -> float:
        return self.margins[1] + self.margins[3]

    def natural_width(self) -> float:
        """Shrink-to-fit: the text's line, or the child layout, inside the padding and borders."""
        b = self.style_now().box
        if self.has_content():
            return float(self.content_layout.sizeHint().width()) - self._margin_w()
        text = text_width(self._text, b.font_px, b.font_weight)
        return b.border_width[3] + b.padding[3] + text + b.padding[1] + b.border_width[1]

    def sizeHint(self) -> QSize:
        if self.has_content():
            return QSize(round(self.width_hint() + self._margin_w()),
                         self.content_layout.sizeHint().height())
        o = 2 * PAINT_OUTSET
        return QSize(round(self.width_hint() + self._margin_w()), round(self.box_height()) + o)

    def minimumSizeHint(self) -> QSize:
        if self.has_content():
            m = self.content_layout.minimumSize()
            return QSize(round(self.width_hint() + self._margin_w()) if not self.follows_layout()
                         else m.width(), m.height())
        return self.sizeHint()

    def page_rect(self) -> QRectF | None:
        s = self.style_now()
        if s.page is None:
            return None
        r, bw = self.box_rect(), s.box.border_width
        bottom = r.bottom() - bw[2] + s.page.offset
        return QRectF(r.left() + bw[3], bottom - s.page.height,
                      r.width() - bw[3] - bw[1], s.page.height)

    def paintEvent(self, event) -> None:
        s = self.style_now()
        b = s.box
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        paint_box(p, rect, b)
        t, _, _, left = b.padding
        bw = b.border_width
        if self._text:
            line = round(px(TOKENS["lineHeight"]))
            y = baseline(rect.y() + bw[0] + t, line, b.font_px, b.font_weight)
            p.setFont(font(b.font_px, b.font_weight))
            p.setPen(b.color)
            draw_text(p, QPointF(rect.x() + bw[3] + left, y), self._text)
        pr = self.page_rect()
        if pr is not None:  # positioned ::after paints over the content
            p.fillRect(pr, s.page.background)
            p.fillRect(QRectF(pr.left(), pr.top(), pr.width(), s.page.border_width),
                       s.page.border_color)
        p.end()
