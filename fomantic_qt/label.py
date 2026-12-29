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

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import holds_window
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, baseline, draw_text, font, paint_box, shared_style,
                              text_width)
from fomantic_qt._css import Track, bezier_of, colour, ms, px, mark_px
from fomantic_qt._timing import easing_curve, timing

__all__ = ["Label", "DeleteLayout", "delete_layout", "TOKENS", "TRANSITIONS", "COLOURS", "SIZES", "resolve", "colour"]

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

# label.css `.ui.label > .delete.icon` and icon.css `i.icon`.
DELETE_ICON_EM = 0.92857143    # font-size, in em of the label
# `.ui.label > .icon { width: auto }` beats icon.css's 1.18em: the icon is as wide as its glyph's
# advance, which Chromium rounds to a whole pixel. The Font Awesome `times` (`\f00d`) is 0.6875 em
# (the label's icon is 8 px at 11.14 px, 6 / 6 / 7 / 9 / 11 / 13 / 15 px at the other sizes).
ICON_ADVANCE_EM = 0.6875
# The `icons` font's metrics (ascent 0.875 em, descent 0.125 em): they place the glyph's line
# inside the inline-block, whose baseline is that line's, and so where the icon sits on the
# label's text baseline (measured in the pinned reference at the eight label sizes).
ICON_ASCENT_EM = 0.875
ICON_DESCENT_EM = 0.125
DELETE_GAP_EM = 0.5            # `.ui.label:not(.icon) > .delete.icon { margin: 0 0 0 0.5em }`
DELETE_OPACITY = 0.5
DELETE_HOVER_OPACITY = 1.0

# `.ui.label > .delete.icon { transition: background @labelTransitionDuration ... }`
DELETE_TRANSITION: dict = {"part": "icon", "property": "background",
                           "duration": "labelTransitionDuration",
                           "easing": "labelTransitionEasing", "delay_ms": 0.0}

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
            state: str = "default", font_size: str | None = None) -> LabelStyle:
    """label.css's cascade for one variant x state, flattened. ``font_size`` (a token's value) replaces
    that of ``size``: a label in a button has the font size of the button."""
    T = TOKENS
    if size not in SIZES:
        raise ValueError(f"unknown size {size!r}")
    if colour is not None and colour not in COLOURS:
        raise ValueError(f"unknown colour {colour!r}")
    if pointing is not None and pointing not in DIRECTIONS:
        raise ValueError(f"unknown pointing {pointing!r}")
    if link and (colour or basic):
        raise ValueError("coloured / basic link hover is not ported")
    font_px = px(font_size or T[size])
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


@dataclass
class DeleteLayout:
    """A removable label's single line: the text, then the `.delete.icon` inline-block.

    The icon is ``width: auto`` (its glyph's advance, a whole number of px) and ``1em`` tall, in
    its own font size (``0.92857143em`` of the label's), with ``margin-left: 0.5em`` of that
    size. It is an inline-block with a line of its own (the glyph), so it sits on the text's
    baseline by that line's baseline, ``icon_baseline`` below its top: the line box takes the
    larger ascent and the larger descent of the strut and the icon, ``above`` and ``below``
    (the text's baseline is ``above`` below the line's top).
    """
    icon_em: float       # the icon's font size and height
    icon_width: float
    icon_gap: float      # margin-left
    icon_baseline: float # the icon's top to its baseline
    above: float         # line box top to the baseline
    below: float         # baseline to the line box bottom

    @property
    def line(self) -> float:
        return self.above + self.below

    @property
    def icon_top(self) -> float:
        """The icon's top, from the line box's top."""
        return self.above - self.icon_baseline


def _half_up(v: float) -> int:
    return math.floor(v + 0.5)


def delete_layout(font_px: float, font_weight: int) -> DeleteLayout:
    em = font_px * DELETE_ICON_EM
    # the icon's own line (line-height: 1 = its font size): integer ascent and descent, the
    # half-leading floored, as the label's text line is placed (see _box.baseline)
    a, d = _half_up(ICON_ASCENT_EM * em), _half_up(ICON_DESCENT_EM * em)
    icon_baseline = math.floor((em - (a + d)) / 2) + a
    strut_above = baseline(0.0, font_px, font_px, font_weight)     # line-height: 1
    above = max(strut_above, icon_baseline)
    below = max(font_px - strut_above, em - icon_baseline)
    return DeleteLayout(em, float(_half_up(ICON_ADVANCE_EM * em)), DELETE_GAP_EM * em,
                        float(icon_baseline), above, below)


class Label(BoxWidget):
    """`.ui.label`; ``link=True`` is `a.ui.label` (hover style + transition).

    ``delete=True`` adds label.css's removable `.delete.icon` after the text: half opaque, fully
    opaque while the pointer is over it, and a click on it emits ``deleteClicked`` (Fomantic
    leaves what removing does to the page's own handler)."""

    deleteClicked = Signal()

    def __init__(self, text: str = "", colour: str | None = None, basic: bool = False,
                 size: str = "medium", pointing: str | None = None, link: bool = False,
                 delete: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self._delete = bool(delete)
        self._delete_hovered = False
        self._delete_pressed = False
        # Rounded corners (top-left, top-right, bottom-right, bottom-left): a label joined to a
        # button (`.ui.labeled.button > .label`) squares its inner side.
        self.corners: tuple[bool, bool, bool, bool] = (True, True, True, True)
        self._centred = False
        self.variant = dict(colour=colour, basic=basic, size=size, pointing=pointing,
                            link=link)
        self._hovered = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, link)
        self.setMouseTracking(self._delete)
        s = self.style_now()
        self.margins = tuple(float(round(m)) for m in s.margins)
        spec = TRANSITIONS[0]
        self._bg = Track(self, spec["property"], s.box.background,
                         timing("label.background", ms(TOKENS[spec["duration"]]),
                                TOKENS[spec["easing"]]), self.update)

    def text(self) -> str:
        return self._text

    def set_text(self, text: str) -> None:
        if text == self._text:
            return
        self._text = text
        self.updateGeometry()
        self.update()

    def set_colour(self, colour: str | None) -> None:
        """Change the colour (``None``: the usual one). The size stays. The background fades, as it does
        when a page changes the class."""
        if colour == self.variant["colour"]:
            return
        new = {**self.variant, "colour": colour}
        resolve(**new, state=self.state())      # (a wrong colour changes nothing)
        self.variant = new
        self._restyle()

    def _set_font_size(self, value: str) -> None:
        """Take the font size of a button that the label is joined to (`font-size: 1em`), as the value of
        a token. Not each of them is a size of a label."""
        self.variant = {**self.variant, "font_size": value}
        self.updateGeometry()
        self.update()

    # -- state ------------------------------------------------------------
    def state(self) -> str:
        return "hover" if self.variant["link"] and self._hovered else "default"

    def style_now(self) -> LabelStyle:
        return resolve(**self.variant, state=self.state())

    def _geometry_style(self) -> LabelStyle:
        """``style_now()`` to read lengths and fonts from (``_box.shared_style``)."""
        return shared_style(resolve, (TOKENS,), **self.variant, state=self.state())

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
        self._set_delete_hovered(False)
        self._restyle()
        super().leaveEvent(event)

    # -- geometry ---------------------------------------------------------
    def set_corners(self, corners: tuple[bool, bool, bool, bool]) -> None:
        self.corners = tuple(bool(c) for c in corners)
        self.update()

    def set_text_centred(self, on: bool) -> None:
        """`display: flex; align-items: center` (what `.ui.labeled.button > .label` does): the
        text's line is centred in a label taller than its own content."""
        self._centred = bool(on)
        self.update()

    def text_centred(self) -> bool:
        return self._centred

    def _delete_layout(self, b: Box) -> DeleteLayout | None:
        return delete_layout(b.font_px, b.font_weight) if self._delete else None

    def box_size(self) -> tuple[float, float]:
        b = self._geometry_style().box
        t, r, bo, left = b.padding
        bw = b.border_width
        content = text_width(self._text, b.font_px, b.font_weight)
        line = b.font_px  # line-height: 1
        d = self._delete_layout(b)
        if d is not None:
            content += d.icon_gap + d.icon_width
            line = d.line
        return bw[3] + left + content + r + bw[1], bw[0] + t + line + bo + bw[2]

    # -- the delete icon ----------------------------------------------------
    def delete_rect(self) -> QRectF | None:
        """The ``.delete.icon``'s box in widget coordinates, or None without ``delete``."""
        b = self._geometry_style().box
        d = self._delete_layout(b)
        if d is None:
            return None
        rect = self.box_rect()
        t, r, bo, left = b.padding
        bw = b.border_width
        x = (rect.x() + bw[3] + left + text_width(self._text, b.font_px, b.font_weight)
             + d.icon_gap)
        y = rect.y() + bw[0] + t + d.icon_top
        return QRectF(x, y, d.icon_width, d.icon_em)

    def delete_opacity(self) -> float:
        return DELETE_HOVER_OPACITY if self._delete_hovered else DELETE_OPACITY

    def _over_delete(self, pos) -> bool:
        r = self.delete_rect()
        return r is not None and r.contains(QPointF(pos))

    def _set_delete_hovered(self, on: bool) -> None:
        if on != self._delete_hovered:
            self._delete_hovered = on
            self.setCursor(Qt.CursorShape.PointingHandCursor if on
                           else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._set_delete_hovered(self._over_delete(event.position()))
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._delete_pressed = (event.button() == Qt.MouseButton.LeftButton
                                and self._over_delete(event.position()))
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        pressed, self._delete_pressed = self._delete_pressed, False
        if (pressed and event.button() == Qt.MouseButton.LeftButton
                and self._over_delete(event.position())):
            self.deleteClicked.emit()
        super().mouseReleaseEvent(event)

    def sizeHint(self) -> QSize:
        w, h = self.box_size()
        t, r, b, left = self.margins
        return QSize(round(left + w + r), round(t + h + b))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def baseline(self) -> float:
        """The distance from the top of the label's box to its text's baseline: what inline
        content aligns on (a label in a form field's label row)."""
        b = self._geometry_style().box
        bw, t = b.border_width, b.padding[0]
        d = self._delete_layout(b)
        top = bw[0] + t
        if self._centred and d is None:
            return baseline((self.box_rect().height() - b.font_px) / 2, b.font_px, b.font_px,
                            b.font_weight)
        if d is None:
            return baseline(top, b.font_px, b.font_px, b.font_weight)
        return top + d.above

    # -- painting ---------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        b = s.box
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        bg = self._bg.value
        if not all(self.corners):
            b.radius = tuple(b.radius if c else 0.0 for c in self.corners)
        paint_box(p, rect, b, background=bg)
        if s.arrow:
            paint_arrow(p, rect, s.arrow, bg)
        t, r, bo, left = b.padding
        bw = b.border_width
        d = self._delete_layout(b)
        top = rect.y() + bw[0] + t
        if self._centred and d is None:
            y = baseline(rect.y() + (rect.height() - b.font_px) / 2, b.font_px, b.font_px,
                         b.font_weight)
        elif d is None:
            y = baseline(top, b.font_px, b.font_px, b.font_weight)
        else:
            y = top + d.above      # the icon reaches above the strut: the baseline moves down
        p.setFont(font(b.font_px, b.font_weight))
        p.setPen(b.color)
        draw_text(p, QPointF(rect.x() + bw[3] + left, y), self._text)
        if d is not None:
            size = round(d.icon_em)
            r_icon = self.delete_rect()
            p.setOpacity(self.delete_opacity())
            _icon.draw(p, QPointF(round(r_icon.center().x() - size / 2),
                                  round(r_icon.center().y() - size / 2)), "delete", size, b.color)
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
    """Read the timing back from the live QVariantAnimation (tier 3); a removable label also
    declares its icon's (a transition on a property that never changes: no animation to read)."""
    out = []
    for spec, track in zip(TRANSITIONS, widget.tracks(), strict=True):
        curve = track.anim.easingCurve()
        out.append({"property": spec["property"], "duration_ms": float(track.anim.duration()),
                    "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                    "bezier": bezier_of(curve)})
    if widget._delete:
        spec = DELETE_TRANSITION
        curve = easing_curve(TOKENS[spec["easing"]])
        out.append({"part": spec["part"], "property": spec["property"],
                    "duration_ms": float(round(ms(TOKENS[spec["duration"]]))),
                    "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                    "bezier": bezier_of(curve)})
    return out
