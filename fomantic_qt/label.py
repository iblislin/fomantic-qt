# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.label`: colours, basic, sizes, pointing, link hover.

Every visual value comes from ``TOKENS`` (the label's LESS scope:
site.variables then label.variables) and the one transition from
``TRANSITIONS``; ``resolve`` flattens label.css's cascade for a variant.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._box import Box, BoxWidget, baseline, draw_text, font, paint_box, text_width
from fomantic_qt._css import Track, bezier_of, colour, ms, px, mark_px

__all__ = ["Label", "TOKENS", "TRANSITIONS", "COLOURS", "SIZES", "resolve", "colour"]

COLOURS = ("red", "orange", "yellow", "olive", "green", "teal", "blue", "violet",
           "purple", "pink", "brown", "grey", "black")
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")
DIRECTIONS = ("above", "below", "left", "right")

# Lengths are px at the label's medium size (@medium, 12px): em-based
# variables scale with the label's font size.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "labelTransitionDuration": "100ms",
    "labelTransitionEasing": "ease",
    "mini": "9px", "tiny": "10px", "small": "11px", "medium": "12px", "large": "14px",
    "big": "18px", "huge": "20px", "massive": "24px",
    "backgroundColor": "#e8e8e8",
    "color": "rgba(0, 0, 0, 0.6)",
    "verticalPadding": "6.9996px",     # 0.5833em
    "horizontalPadding": "9.996px",    # 0.833em
    "borderRadius": "4px",             # 0.28571429rem
    "fontWeight": "bold",
    "labelHoverBackgroundColor": "#e0e0e0",
    "labelHoverTextColor": "rgba(0, 0, 0, 0.8)",
    "basicBorderWidth": "1px",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "white": "#ffffff",
    "pointingTriangleSize": "7.9992px",     # 0.6666em
    "pointingVerticalDistance": "12px",     # 1em
    "pointingBorderWidth": "1px",
    "red": "#db2828", "orange": "#f2711c", "yellow": "#fbbd08", "olive": "#b5cc18",
    "green": "#21ba45", "teal": "#00b5ad", "blue": "#2185d0", "violet": "#6435c9",
    "purple": "#a333c8", "pink": "#e03997", "brown": "#a5673f", "grey": "#767676",
    "black": "#1b1c1d",
    **{f"{c}TextColor": "#ffffff" for c in COLOURS},
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "basicBorderWidth", "pointingBorderWidth")

# Machine-readable animation table (tier 3): `.ui.label { transition:
# background @labelTransitionDuration @labelTransitionEasing }`.
TRANSITIONS: list[dict] = [
    {"property": "background", "duration": "labelTransitionDuration",
     "easing": "labelTransitionEasing", "delay_ms": 0.0},
]

_WEIGHTS = {"bold": 700, "normal": 400}
# Border widths (top, right, bottom, left) of the arrow per direction.
_ARROW_BORDERS = {"above": (1, 0, 0, 1), "below": (0, 1, 1, 0), "left": (0, 0, 1, 1),
                  "right": (1, 1, 0, 0)}


@dataclass
class Arrow:
    """The pointing triangle: a square rotated 45 deg, centred on an edge."""
    direction: str
    size: float
    background: QColor
    border_width: tuple[float, float, float, float]
    border_color: QColor


@dataclass
class LabelStyle:
    box: Box
    margins: tuple[float, float, float, float]  # CSS margins, t r b l
    arrow: Arrow | None


def resolve(colour: str | None = None, basic: bool = False, size: str = "medium",
            pointing: str | None = None, link: bool = False,
            state: str = "default") -> LabelStyle:
    """label.css's cascade for one variant x state, flattened."""
    T = TOKENS
    if size not in SIZES:
        raise ValueError(f"unknown size {size!r}")
    if colour is not None and colour not in COLOURS:
        raise ValueError(f"unknown colour {colour!r}")
    if pointing is not None and pointing not in DIRECTIONS:
        raise ValueError(f"unknown pointing {pointing!r}")
    if link and (colour or basic):
        raise ValueError("coloured / basic link hover is not ported")
    font_px = px(T[size])
    em = font_px / px(T["medium"])
    vp, hp = px(T["verticalPadding"]) * em, px(T["horizontalPadding"]) * em
    bg, fg = _c(T["backgroundColor"]), _c(T["color"])
    border, bw = QColor(0, 0, 0, 0), 0.0
    if link and state == "hover":  # a.ui.label:hover sets border-color too
        bg, fg = _c(T["labelHoverBackgroundColor"]), _c(T["labelHoverTextColor"])
        border = QColor(bg)
    if colour:
        bg, border, fg = _c(T[colour]), _c(T[colour]), _c(T[f"{colour}TextColor"])
    if basic:
        bw = px(T["basicBorderWidth"])
        bg = _c(T["white"])
        border, fg = ((_c(T[colour]), _c(T[colour])) if colour
                      else (_c(T["borderColor"]), _c(T["textColor"])))
    box = Box(background=bg, color=fg, padding=(vp - bw, hp - bw, vp - bw, hp - bw),
              border_width=(bw, bw, bw, bw), border_color=border,
              radius=px(T["borderRadius"]), font_px=font_px,
              font_weight=_WEIGHTS[T["fontWeight"]])
    margins = (0.0, 0.0, 0.0, 0.0)
    arrow = None
    if pointing:
        tri = px(T["pointingTriangleSize"]) * em
        dist = px(T["pointingVerticalDistance"]) * em
        margins = {"above": (dist, 0.0, 0.0, 0.0), "below": (0.0, 0.0, dist, 0.0),
                   "left": (0.0, 0.0, 0.0, tri), "right": (0.0, tri, 0.0, 0.0)}[pointing]
        w = px(T["pointingBorderWidth"])
        arrow = Arrow(pointing, tri, QColor(bg),
                      tuple(w * k for k in _ARROW_BORDERS[pointing]), QColor(border))
    return LabelStyle(box, margins, arrow)


def _c(value: str) -> QColor:
    return colour(value)


class Label(BoxWidget):
    """`.ui.label`; ``link=True`` is `a.ui.label` (hover style + transition)."""

    def __init__(self, text: str = "", colour: str | None = None, basic: bool = False,
                 size: str = "medium", pointing: str | None = None, link: bool = False,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self.variant = dict(colour=colour, basic=basic, size=size, pointing=pointing,
                            link=link)
        self._hovered = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, link)
        s = self.style_now()
        self.margins = tuple(float(round(m)) for m in s.margins)
        spec = TRANSITIONS[0]
        self._bg = Track(self, spec["property"], s.box.background, ms(TOKENS[spec["duration"]]),
                         TOKENS[spec["easing"]], self.update)

    def text(self) -> str:
        return self._text

    # -- state ------------------------------------------------------------
    def state(self) -> str:
        return "hover" if self.variant["link"] and self._hovered else "default"

    def style_now(self) -> LabelStyle:
        return resolve(**self.variant, state=self.state())

    def tracks(self) -> list[Track]:
        return [self._bg]

    def _restyle(self) -> None:
        self._bg.retarget(self.style_now().box.background)
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._restyle()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._restyle()
        super().leaveEvent(event)

    # -- geometry ---------------------------------------------------------
    def box_size(self) -> tuple[float, float]:
        b = self.style_now().box
        t, r, bo, left = b.padding
        bw = b.border_width
        w = bw[3] + left + text_width(self._text, b.font_px, b.font_weight) + r + bw[1]
        h = bw[0] + t + b.font_px + bo + bw[2]  # line-height: 1
        return w, h

    def sizeHint(self) -> QSize:
        w, h = self.box_size()
        t, r, b, left = self.margins
        return QSize(round(left + w + r), round(t + h + b))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- painting ---------------------------------------------------------
    def paintEvent(self, event) -> None:
        s = self.style_now()
        b = s.box
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        bg = self._bg.value
        paint_box(p, rect, b, background=bg)
        if s.arrow:
            paint_arrow(p, rect, s.arrow, bg)
        t, r, bo, left = b.padding
        bw = b.border_width
        y = baseline(rect.y() + bw[0] + t, b.font_px, b.font_px, b.font_weight)
        p.setFont(font(b.font_px, b.font_weight))
        p.setPen(b.color)
        draw_text(p, QPointF(rect.x() + bw[3] + left, y), self._text)
        p.end()


def arrow_centre(rect: QRectF, direction: str) -> QPointF:
    """The arrow is centred on the midpoint of the edge it points from."""
    return {"above": QPointF(rect.center().x(), rect.top()),
            "below": QPointF(rect.center().x(), rect.bottom()),
            "left": QPointF(rect.left(), rect.center().y()),
            "right": QPointF(rect.right(), rect.center().y())}[direction]


def paint_arrow(p: QPainter, rect: QRectF, arrow: Arrow, background: QColor) -> None:
    """A border-box square of ``arrow.size``, rotated 45 deg about its centre."""
    s = arrow.size
    p.save()
    p.translate(arrow_centre(rect, arrow.direction))
    p.rotate(45.0)
    sq = QRectF(-s / 2, -s / 2, s, s)
    p.fillRect(sq, background)
    if arrow.border_color.alpha() > 0:
        t, r, b, left = arrow.border_width
        for band in (QRectF(sq.left(), sq.top(), s, t), QRectF(sq.right() - r, sq.top(), r, s),
                     QRectF(sq.left(), sq.bottom() - b, s, b), QRectF(sq.left(), sq.top(), left, s)):
            if band.width() > 0 and band.height() > 0:
                p.fillRect(band, arrow.border_color)
    p.restore()


def declared_transitions(widget: Label) -> list[dict]:
    """Read the timing back from the live QVariantAnimation (tier 3)."""
    out = []
    for spec, track in zip(TRANSITIONS, widget.tracks(), strict=True):
        curve = track.anim.easingCurve()
        out.append({"property": spec["property"], "duration_ms": float(track.anim.duration()),
                    "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                    "bezier": bezier_of(curve)})
    return out
