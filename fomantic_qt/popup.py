# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and the popup module's
# default settings (MIT); see NOTICE.
"""Fomantic `.ui.popup` shown on hover over a target: the tooltip use.

``Popup(target, text, header, position, size, inverted)`` is a child widget of
``parent`` (default: the target's window), anchored to ``target`` the way the
popup module anchors its element: eight positions, a pointing arrow, the
flip to another position when the popup would leave the window (module
default ``prefer: 'opposite'``), a 50 ms show delay and a 70 ms hide delay on
hover, and the module's default ``scale`` transition (200 ms, `ease`).

The text breaks lines at spaces and between CJK characters (kinsoku applied: no closing
mark starts a line, no opening one ends it), and a newline is a line break, as under CSS
``white-space: pre-line`` (popup.css itself leaves ``white-space`` alone, so Fomantic's own
popup folds a newline; its multi-line tooltip uses ``pre-line``). ``max-width: 250px`` scales
with ``configure(em_px=...)``.

Every visual value comes from ``TOKENS`` (the popup's LESS scope: site.variables
then popup.variables); the module's own JS defaults (delays, transition) are
``SETTINGS``. Not ported: click / focus triggers, ``hoverable``, ``wide`` /
``fixed`` / ``fluid`` / ``basic`` / coloured popups, the loading state, and
Fomantic's CSS-only ``data-tooltip``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._box import Box, BoxWidget, Shadow, baseline, draw_text, font, paint_box
from fomantic_qt._css import easing_curve, fmt_px, px, mark_px
from fomantic_qt._css import colour as css
from fomantic_qt._textflow import lu_floor, lu_round, max_content, wrap
from fomantic_qt.config import css_px
from fomantic_qt.segment import shadows as parse_shadows

__all__ = ["Popup", "TOKENS", "SETTINGS", "POSITIONS", "SIZES", "resolve", "place", "layout",
           "next_position", "find_position", "arrow_metrics", "snap", "declared_transitions"]

POSITIONS = ("top left", "top center", "top right", "bottom left", "bottom center",
             "bottom right", "left center", "right center")
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")

# Lengths are px at the medium size (14px); em-based variables scale with the
# popup's own font size.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "background": "#ffffff",
    "maxWidth": "250px",
    "borderColor": "#d4d4d5",
    "borderWidth": "1px",
    "boxShadow": "0px 2px 4px 0px rgba(34, 36, 38, 0.12), "
                 "0px 2px 10px 0px rgba(34, 36, 38, 0.15)",
    "color": "rgba(0, 0, 0, 0.87)",
    "verticalPadding": "11.662px",      # 0.833em
    "horizontalPadding": "14px",        # 1em
    "fontWeight": "normal",
    "borderRadius": "4px",              # 0.28571429rem
    "lineHeight": "19.999px",           # 1.4285em
    "popupDistanceAway": "10px",        # 0.71428571em
    "arrowSize": "10px",                # 0.71428571em
    "arrowOffset": "-4.3px",            # -0.30714286em
    "arrowDistanceFromEdge": "14px",    # 1em
    "arrowColor": "#bababc",
    "arrowBoxShadow": "1px 1px 0px 0px #bababc",
    "leftArrowBoxShadow": "1px -1px 0px 0px #bababc",
    "rightArrowBoxShadow": "-1px 1px 0px 0px #bababc",
    "bottomArrowBoxShadow": "-1px -1px 0px 0px #bababc",
    "headerFontWeight": "bold",
    "headerFontSize": "16px",           # 1.14285714em
    "headerDistance": "7px",            # 0.5em
    "headerLineHeight": "1.2",
    "invertedBackground": "#1b1c1d",
    "invertedColor": "#ffffff",
    "invertedBoxShadow": "none",
    "invertedArrowColor": "#1b1c1d",
    "mini": "11px", "tiny": "12px", "small": "13px", "medium": "14px", "large": "16px",
    "big": "18px", "huge": "20px", "massive": "24px",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "arrowBoxShadow", "borderWidth", "bottomArrowBoxShadow", "boxShadow",
        "leftArrowBoxShadow", "maxWidth", "rightArrowBoxShadow")

# The popup module's defaults (popup.js `$.fn.popup.settings`): `delay`, the
# `scale` transition and its `duration`, the boundary `jitter` and the
# `prefer: 'opposite'` search. The scale keyframes are transition.css's
# scaleIn (0.8 -> 1) and scaleOut (1 -> 0.9), both with opacity and `ease`.
SETTINGS: dict = {
    "delay": {"show": 50, "hide": 70},
    "duration": 200,
    "easing": "ease",
    "scale_in": 0.8,
    "scale_out": 0.9,
    "jitter": 2,
    "max_search_depth": 15,
    "arrow_pixels_from_edge": 20,
}

PAINT_OUTSET = 18  # px: the 10 px blurred shadow reaches ~17 px past the border box

# `transform-origin` per position (popup.css), as fractions of the border box.
_ORIGINS = {"top left": (0.0, 1.0), "top center": (0.5, 1.0), "top right": (1.0, 1.0),
            "bottom left": (0.0, 0.0), "bottom center": (0.5, 0.0), "bottom right": (1.0, 0.0),
            "left center": (1.0, 0.5), "right center": (0.0, 0.5)}
# The `box-shadow` of the arrow per position (token names).
_ARROW_SHADOWS = {"top": "arrowBoxShadow", "bottom": "bottomArrowBoxShadow",
                  "left": "leftArrowBoxShadow", "right": "rightArrowBoxShadow"}
_BACKUP = {"top left": "top center", "top center": "top right", "top right": "right center",
           "right center": "bottom right", "bottom right": "bottom center",
           "bottom center": "bottom left", "bottom left": "left center",
           "left center": "top left"}
_OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
_WEIGHTS = {"bold": 700, "normal": 400}


def _shadow(value: str) -> Shadow:
    """'x y blur spread <colour>' (px lengths, hex or rgb() colour) -> Shadow."""
    *lengths, col = value.split(" ", 4) if "(" not in value else \
        (value[:value.index("rgb")].split() + [value[value.index("rgb"):]])
    x, y, blur, spread = (px(v if v.endswith("px") else v + "px") for v in lengths)
    return Shadow(x, y, blur, spread, css(col))


@dataclass
class Arrow:
    """The pointing ::before: a square rotated 45 deg about its own centre."""
    size: float
    offset: float          # the `top`/`bottom`/`left`/`right` -0.3071em of the centred arrows
    from_edge: float       # `left: 1em` / `right: 1em` of the left / right positions
    background: QColor
    shadow: Shadow | None


@dataclass
class PopupStyle:
    box: Box
    em: float                  # font size / medium
    line_height: float         # of the content (and of plain text)
    header_px: float
    header_line_height: float
    header_weight: int
    header_gap: float          # content padding-top when a header precedes it
    max_width: float
    distance: float            # margin between the popup and its target
    arrow: Arrow


def resolve(position: str = "top center", size: str = "medium",
            inverted: bool = False) -> PopupStyle:
    """popup.css's cascade for one position x size x inverted, flattened."""
    T = TOKENS
    if position not in POSITIONS:
        raise ValueError(f"unknown popup position {position!r}")
    if size not in SIZES:
        raise ValueError(f"unknown popup size {size!r}")
    font_px = px(T[size])
    em = font_px / px(T["medium"])
    vp, hp = px(T["verticalPadding"]) * em, px(T["horizontalPadding"]) * em
    bw = 0.0 if inverted else px(T["borderWidth"])
    box = Box(background=css(T["invertedBackground" if inverted else "background"]),
              color=css(T["invertedColor" if inverted else "color"]),
              padding=(vp, hp, vp, hp), border_width=(bw,) * 4,
              border_color=css(T["borderColor"]) if not inverted else QColor(0, 0, 0, 0),
              radius=px(T["borderRadius"]),  # rem-based: the same at every size
              shadows=[] if inverted else parse_shadows(T["boxShadow"]),
              font_px=font_px, font_weight=_WEIGHTS[T["fontWeight"]])
    side = position.split()[0]  # 'top' / 'bottom' / 'left' / 'right'
    shadow = None
    if not inverted:
        shadow = _shadow(T[_ARROW_SHADOWS[side]])
    arrow = Arrow(size=px(T["arrowSize"]) * em, offset=px(T["arrowOffset"]) * em,
                  from_edge=px(T["arrowDistanceFromEdge"]) * em,
                  background=css(T["invertedArrowColor" if inverted else "background"]),
                  shadow=shadow)
    return PopupStyle(box=box, em=em, line_height=px(T["lineHeight"]) * em,
                      header_px=px(T["headerFontSize"]) * em,
                      header_line_height=float(T["headerLineHeight"]) * px(T["headerFontSize"]) * em,
                      header_weight=_WEIGHTS[T["headerFontWeight"]],
                      header_gap=px(T["headerDistance"]) * em,
                      # `max-width: 250px` is a length in the 14 px design that follows the
                      # root em (the one px length of this table that does: it is a width of
                      # running text, which grows with the text), so the popup keeps the same
                      # number of characters per line at any root size.
                      max_width=css_px(float(T["maxWidth"].removesuffix("px"))),
                      distance=px(T["popupDistanceAway"]) * em,
                      arrow=arrow)


@dataclass
class Layout:
    width: float
    height: float
    header_lines: list[str]
    content_lines: list[str]


def layout(style: PopupStyle, text: str, header: str = "") -> Layout:
    """Shrink-to-fit width (max-content, at most ``max-width``) and the wrapped lines.

    Text breaks at spaces and between CJK characters (kinsoku applied), and a newline is
    a line break: the lines are those of ``white-space: pre-line`` (``_textflow.wrap``)."""
    b = style.box
    t, r, bo, left = b.padding
    bw = b.border_width
    chrome_w = bw[3] + left + r + bw[1]
    c_px, c_w = b.font_px, b.font_weight
    widest = max(max_content(text, c_px, c_w, hard_breaks=True),
                 max_content(header, style.header_px, style.header_weight, hard_breaks=True))
    inner = min(widest, style.max_width - chrome_w)
    h_lines = wrap(header, inner, style.header_px, style.header_weight, hard_breaks=True)
    c_lines = wrap(text, inner, c_px, c_w, hard_breaks=True)
    # Chromium stores lengths in 1/64 px units: em paddings and the product of
    # a number line-height truncate, a fixed (px) line-height rounds.
    height = bw[0] + lu_floor(t) + lu_floor(bo) + bw[2]
    height += len(h_lines) * lu_floor(style.header_line_height)
    height += len(c_lines) * lu_round(style.line_height)
    if h_lines and c_lines:
        height += lu_floor(style.header_gap)
    return Layout(inner + chrome_w, height, h_lines, c_lines)


def arrow_centre(style: PopupStyle, rect: QRectF, position: str) -> QPointF:
    """Centre of the arrow square, in the coordinates of the popup's border box ``rect``.

    popup.css positions the 0.714em square against the popup's padding box:
    `bottom: -0.307em; left: 50%; margin-left: -0.307em` for the top centre,
    and so on for each position.
    """
    bw = style.box.border_width[0]
    pb = rect.adjusted(bw, bw, -bw, -bw)
    a = style.arrow
    s, off = a.size, a.offset
    side, align = position.split()
    if side in ("top", "bottom"):
        cy = pb.bottom() - off - s / 2 if side == "top" else pb.top() + off + s / 2
        if align == "center":
            cx = pb.left() + pb.width() / 2 + off + s / 2
        elif align == "left":
            cx = pb.left() + a.from_edge + s / 2
        else:
            cx = pb.right() - a.from_edge - s / 2
    else:
        cy = pb.top() + pb.height() / 2 + off + s / 2
        cx = pb.right() - off - s / 2 if side == "left" else pb.left() + off + s / 2
    return QPointF(cx, cy)


def paint_arrow(p: QPainter, style: PopupStyle, rect: QRectF, position: str) -> None:
    a = style.arrow
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.translate(arrow_centre(style, rect, position))
    p.rotate(45.0)
    s = a.size
    if a.shadow is not None:  # box-shadow of the square, in its own (rotated) frame
        sh = a.shadow
        p.fillRect(QRectF(-s / 2 + sh.x - sh.spread, -s / 2 + sh.y - sh.spread,
                          s + 2 * sh.spread, s + 2 * sh.spread), sh.colour)
    p.fillRect(QRectF(-s / 2, -s / 2, s, s), a.background)
    p.restore()


# -- placement (popup.js `set.position`) --------------------------------------------

def place(position: str, target: QRectF, width: float, height: float, distance: float,
          offset: float = 0.0, arrow_pixels_from_edge: float | None = None) -> QRectF:
    """The popup's border box for ``position`` around ``target`` (same coordinates).

    popup.js: `top center` sets `bottom: parent.height - target.top + distanceAway`
    and `left: target.left + target.width / 2 - popup.width / 2 + offset`; the
    popup's own margin (``distance``) then keeps it that far from the target.

    ``offset`` moves the popup along its aligned axis the way popup.js's does: to the
    right for a positive value at every alignment (`left: target.left + offset`,
    `right: parent.width - target.right - offset`, which puts the popup's right edge at
    ``target.right + offset``). For a target narrower than twice
    ``arrow_pixels_from_edge`` popup.js adds ``target.width / 2 - arrowPixelsFromEdge``
    to the offset of `left` positions and subtracts it for `right` ones, so the arrow
    ends up over the target's centre.
    """
    if arrow_pixels_from_edge is None:
        arrow_pixels_from_edge = SETTINGS["arrow_pixels_from_edge"]
    if target.width() <= arrow_pixels_from_edge * 2:  # should.centerArrow
        if position in ("top left", "bottom left"):
            offset += target.width() / 2 - arrow_pixels_from_edge
        if position in ("top right", "bottom right"):
            offset -= target.width() / 2 - arrow_pixels_from_edge
    side, align = position.split()
    if side in ("top", "bottom"):
        y = target.top() - distance - height if side == "top" else target.bottom() + distance
        x = {"left": target.left() + offset,
             "center": target.left() + target.width() / 2 - width / 2 + offset,
             "right": target.right() - width + offset}[align]
    else:
        y = target.top() + target.height() / 2 - height / 2 + offset
        x = target.left() - distance - width if side == "left" else target.right() + distance
    return QRectF(x, y, width, height)


def offstage(box: QRectF, boundary: QRectF, jitter: float | None = None) -> bool:
    """popup.js `is.offstage`: any side more than ``jitter`` px past the boundary."""
    jitter = SETTINGS["jitter"] if jitter is None else jitter
    return (box.top() - boundary.top() < -jitter or box.left() - boundary.left() < -jitter
            or boundary.right() - box.right() < -jitter
            or boundary.bottom() - box.bottom() < -jitter)


def next_position(position: str, tried: set[str]) -> str:
    """popup.js `get.nextPosition` for ``prefer: 'opposite'``."""
    tried.add(position)
    side, align = position.split()
    nxt = f"{_OPPOSITE[side]} {align}"
    if nxt in tried:
        nxt = _BACKUP[position]
    return nxt


def snap(v: float) -> int:
    """Chromium's pixel snapping of a layout coordinate: round half up."""
    return math.floor(v + 0.5)


def find_position(target: QRectF, boundary: QRectF, position: str, size: str, inverted: bool,
                  text: str, header: str = "") -> tuple[str, QRectF] | None:
    """popup.js `set.position`: the requested position if the popup fits inside
    ``boundary``, else the module's search (opposite side first, then the backup
    chain); None when no position fits (the popup is then not shown)."""
    tried: set[str] = set()
    for _ in range(SETTINGS["max_search_depth"] + 1):
        style = resolve(position, size, inverted)
        lay = layout(style, text, header)
        box = place(position, target, lay.width, lay.height, style.distance)
        if not offstage(box, boundary):
            return position, box
        position = next_position(position, tried)
    return None


def arrow_metrics(style: PopupStyle, rect: QRectF, position: str) -> dict[str, str]:
    """The arrow's computed layout (what getComputedStyle reports for the popup's
    ::before): used `top` / `right` / `bottom` / `left` against the popup's padding
    box, the centring margins, and its width and height."""
    bw = style.box.border_width[0]
    pb = rect.adjusted(bw, bw, -bw, -bw)
    c, s, off = arrow_centre(style, rect, position), style.arrow.size, style.arrow.offset
    side, align = position.split()
    ml = off if side in ("top", "bottom") and align == "center" else 0.0
    mt = off if side in ("left", "right") else 0.0
    left, top = c.x() - s / 2 - pb.left(), c.y() - s / 2 - pb.top()
    return {"top": fmt_px(top - mt), "left": fmt_px(left - ml),
            "right": fmt_px(pb.width() - (left + s)), "bottom": fmt_px(pb.height() - (top + s)),
            "marginLeft": fmt_px(ml), "marginTop": fmt_px(mt),
            "width": fmt_px(s), "height": fmt_px(s)}


class Popup(BoxWidget):
    """`.ui.popup` anchored to ``target`` and shown while the pointer is over it."""

    phaseChanged = Signal(str)

    def __init__(self, target: QWidget, text: str = "", header: str = "",
                 position: str = "top center", size: str = "medium", inverted: bool = False,
                 parent: QWidget | None = None, hover: bool = True):
        super().__init__(parent if parent is not None else target.window())
        resolve(position, size, inverted)  # validate early
        self._target, self._text, self._header = target, text, header
        self._requested, self._position = position, position
        self._size, self._inverted = size, inverted
        self._phase = "hidden"
        self._scale, self._opacity = 1.0, 1.0
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(round(SETTINGS["duration"]))
        self._anim.setEasingCurve(easing_curve(SETTINGS["easing"]))
        self._anim.valueChanged.connect(self._step)
        self._anim.finished.connect(self._finished)
        self._show_timer, self._hide_timer = QTimer(self), QTimer(self)
        for timer, fn in ((self._show_timer, self.show_popup), (self._hide_timer, self.hide_popup)):
            timer.setSingleShot(True)
            timer.timeout.connect(fn)
        self._hover = hover
        if hover:
            target.installEventFilter(self)

    # -- state --------------------------------------------------------------------
    def phase(self) -> str:
        """'hidden', 'in' (animating in), 'shown' or 'out' (animating out)."""
        return self._phase

    def state(self) -> str:
        return "visible" if self._phase in ("in", "shown") else "hidden"

    def position(self) -> str:
        """The position in use (after any flip), else the one requested."""
        return self._position

    def style_now(self) -> PopupStyle:
        return resolve(self._position, self._size, self._inverted)

    def layout(self) -> Layout:
        return layout(self.style_now(), self._text, self._header)

    def animations(self) -> list[QVariantAnimation]:
        return [self._anim]

    def frame_values(self) -> dict[str, str]:
        """Interpolated opacity and transform, as the browser's computed values."""
        return {"opacity": f"{self._opacity:.6g}",
                "transform": f"matrix({self._scale:.6g}, 0, 0, {self._scale:.6g}, 0, 0)"}

    # -- show / hide ----------------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:
        if obj is self._target and self._hover:
            if event.type() == QEvent.Type.Enter:
                self._start()
            elif event.type() == QEvent.Type.Leave:
                self._end()
        return False

    def _start(self) -> None:  # popup.js event.start
        self._hide_timer.stop()
        self._show_timer.start(round(SETTINGS["delay"]["show"]))

    def _end(self) -> None:  # popup.js event.end
        self._show_timer.stop()
        self._hide_timer.start(round(SETTINGS["delay"]["hide"]))

    def target_rect(self) -> QRectF:
        """The target's border box in this widget's parent's coordinates."""
        parent = self.parentWidget()
        r = self._target.rect()
        return QRectF(self._target.mapTo(parent, r.topLeft()), r.size())

    def _boundary(self) -> QRectF:
        """The window, in the parent's coordinates (popup.js `boundary: window`)."""
        parent, win = self.parentWidget(), self.window()
        origin = parent.mapTo(win, parent.rect().topLeft())  # the parent's corner in the window
        return QRectF(-origin.x(), -origin.y(), win.width(), win.height())

    def _find_position(self) -> tuple[str, QRectF] | None:
        return find_position(self.target_rect(), self._boundary(), self._requested,
                             self._size, self._inverted, self._text, self._header)

    def show_popup(self) -> bool:
        """popup('show'): place, then animate in. False when nothing fits."""
        if self._phase != "hidden":  # popup.js `is.hidden()` gate
            return self._phase in ("in", "shown")
        found = self._find_position()
        if found is None:
            return False
        self._position, box = found
        self._set_geometry(box)
        self.raise_()
        self.show()
        self._begin("in")
        return True

    def hide_popup(self) -> None:
        """popup('hide'): animate out (an animation in flight completes first)."""
        if self._phase == "in":
            self._anim.stop()
            self._set_progress(1.0)
            self._phase = "shown"
        if self._phase == "shown":
            self._begin("out")

    def _set_geometry(self, box: QRectF) -> None:
        # Chromium snaps a box's edges to whole pixels (halves up): each edge
        # is rounded, so the width can differ from the layout's.
        left, top = snap(box.left()), snap(box.top())
        right, bottom = snap(box.right()), snap(box.bottom())
        o = PAINT_OUTSET
        self.setGeometry(left - o, top - o, right - left + 2 * o, bottom - top + 2 * o)

    def _begin(self, phase: str) -> None:
        self._phase = phase
        self._set_progress(0.0)
        self._anim.stop()
        self._anim.setCurrentTime(0)
        self._anim.start()
        self.phaseChanged.emit(phase)

    def _set_progress(self, p: float) -> None:
        if self._phase == "in":
            self._scale = SETTINGS["scale_in"] + (1.0 - SETTINGS["scale_in"]) * p
            self._opacity = p
        elif self._phase == "out":
            self._scale = 1.0 + (SETTINGS["scale_out"] - 1.0) * p
            self._opacity = 1.0 - p
        else:
            self._scale = self._opacity = 1.0
        self.update()

    def _step(self, value) -> None:
        self._set_progress(float(value))

    def _finished(self) -> None:
        if self._phase == "in":
            self._phase = "shown"
            self._scale = self._opacity = 1.0
        elif self._phase == "out":
            self._phase = "hidden"
            self.hide()
        self.update()
        self.phaseChanged.emit(self._phase)

    # -- painting ---------------------------------------------------------------------
    def paintEvent(self, event) -> None:
        if self._phase == "hidden":
            return
        p = QPainter(self)
        if self._scale == 1.0 and self._opacity == 1.0:
            self._paint_popup(p)
            p.end()
            return
        # In flight the popup is one layer, as the browser composites it: its
        # box, text and arrow are drawn at full strength first, and the layer
        # is then scaled about the transform origin and blended with the
        # opacity (per-shape opacity would show the arrow through the box).
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = QPainter(layer)
        self._paint_popup(lp)
        lp.end()
        rect = self.box_rect()
        ox, oy = _ORIGINS[self._position]
        origin = QPointF(rect.x() + rect.width() * ox, rect.y() + rect.height() * oy)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setOpacity(self._opacity)
        p.translate(origin)
        p.scale(self._scale, self._scale)
        p.translate(-origin)
        p.drawImage(0, 0, layer)
        p.end()

    def _paint_popup(self, p: QPainter) -> None:
        s = self.style_now()
        lay = self.layout()
        b = s.box
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        paint_box(p, rect, b)
        t, _, _, left = b.padding
        bw = b.border_width
        x = rect.x() + bw[3] + left
        y = rect.y() + bw[0] + t
        p.setPen(b.color)
        if lay.header_lines:
            p.setFont(font(s.header_px, s.header_weight))
            for line in lay.header_lines:
                draw_text(p, QPointF(x, baseline(y, s.header_line_height, s.header_px,
                                                 s.header_weight)), line)
                y += s.header_line_height
            y += s.header_gap
        p.setFont(font(b.font_px, b.font_weight))
        for line in lay.content_lines:
            draw_text(p, QPointF(x, baseline(y, s.line_height, b.font_px, b.font_weight)), line)
            y += s.line_height
        paint_arrow(p, s, rect, self._position)


def declared_transitions(widget: Popup) -> list[dict]:
    """Popup.css declares no CSS transition (the in / out motion is the transition
    module's keyframe animation), so the declared-timing list is empty."""
    return []

