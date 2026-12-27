# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, shape.css and the shape module (MIT);
# see NOTICE.
"""Fomantic `.ui.shape`: a box of sides (a `cube` of cards, or `text`) of which one shows, and
that turns to the next side in 3D.

Looks follow shape.css: the `cube` side (a 15 em box with 2 em of padding, a grey background and
a faint shadow, its content centred at 2 em), the `text` side (the text, left aligned, on one
line). Every visual value comes from ``TOKENS`` (the shape's LESS scope: site.variables then
shape.variables) and the animation from ``TRANSITIONS``; the harness reads both.

Behaviour follows Fomantic's shape module as measured against the pinned build
(tests/test_shape.py and scenarios/shape pin it):

- ``flip(direction)``, direction `up` / `down` / `left` / `right` / `over` / `back`, turns the
  active side away and brings the next one (the one after it, or the one named by
  ``set_next_side``; the last is followed by the first) in, in 600 ms `ease-in-out`. While it
  runs the shape is `animating`, keeps the size it had, and every side is the size of the
  shape. The `.sides` element rotates in 3D (`perspective: 2000px` on the shape, about the
  centre of the shape): `up` and `down` about the x axis, `left` and `right` about the y axis
  (a quarter turn, the next side on the face that comes round), `over` and `back` a half turn
  about y. The side that leaves fades to 0.6 over the same time. Faces turned away from the
  viewer are not drawn (`backface-visibility: hidden`);
- when the animation ends the next side becomes `active` (``changed``) and the shape takes the
  size of that side (a `text` shape is as wide as its text);
- a flip asked while one runs waits for it and then runs (one queued per call); a flip with
  nothing to turn to (one side, nothing named) does nothing.

Not ported: ``allowRepeats``, the `width` / `height` / `jitter` / `duration` settings, `loading`,
nested `shape`s, and the `onBeforeChange` target element (``before_change`` carries its index).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import (QPointF, QRectF, QSize, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import animation, guard, holds_window
from fomantic_qt._painting import clear_image, device_ratio, open_painter, paints
from fomantic_qt._box import (Box, BoxWidget, Shadow, baseline, draw_text, font, paint_box,
                              plain_part, text_width)
from fomantic_qt._css import bezier_of, colour, easing_curve, fmt_px, ms, mark_px, px_unit
from fomantic_qt._timing import timing
from fomantic_qt.config import css_px, root_px
from fomantic_qt._snap import snap

__all__ = ["Shape", "TOKENS", "TRANSITIONS", "DIRECTIONS", "flip_matrices", "project"]

DIRECTIONS = ("up", "down", "left", "right", "over", "back")

# Fomantic LESS variables in the shape scope (site.variables, then shape.variables), as LESS
# writes them.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "display": "inline-block",
    "perspective": "2000px",
    "duration": "0.6s",
    "easing": "ease-in-out",
    "hiddenSideOpacity": "0.6",
    "animatingZIndex": "100",
    "transition": "transform 0.6s ease-in-out, left 0.6s ease-in-out, width 0.6s ease-in-out, "
                  "height 0.6s ease-in-out",
    "sideTransition": "opacity 0.6s ease-in-out",
    "backfaceVisibility": "hidden",
    "sideMargin": "0",
    "cubeSize": "15em",
    "cubeBackground": "#e6e6e6",
    "cubePadding": "2em",
    "cubeTextColor": "rgba(0, 0, 0, 0.87)",
    "cubeBoxShadow": "0 0 2px rgba(0, 0, 0, 0.3)",
    "cubeTextAlign": "center",
    "cubeFontSize": "2em",
    "textColor": "rgba(0, 0, 0, 0.87)",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "cubeBoxShadow", "perspective")
T = TOKENS

LINE_HEIGHT = 20.0   # `line-height: 1.4285em` is 19.999 px on body and lays out as 20
SHADOW_ROOM = 8      # px of a side's own box-shadow kept around its picture

# `.ui.shape { transition: transform, left, width, height 0.6s ease-in-out }` is what the shape
# computes at rest; while it is animating the same list applies to `.sides` and `opacity`
# (`@sideTransition`) to each `.side`, all of the same 0.6 s ease-in-out, which are what the
# flip's frames show.
TRANSITIONS: dict[str, list[dict]] = {
    "root": [{"property": p, "duration": "duration", "easing": "easing", "delay_ms": 0.0}
             for p in ("transform", "left", "width", "height")],
}


def length(value: str, font_px: float | None = None) -> float:
    base = root_px()
    fpx = base if font_px is None else font_px
    v = value.strip()
    if v == "0":
        return 0.0
    for unit, factor in (("rem", base), ("em", fpx), ("px", px_unit(value))):
        if v.endswith(unit):
            return round(float(v[:-len(unit)]) * factor, 4)
    raise ValueError(f"not a length: {value!r}")


def _c(name: str) -> QColor:
    return colour(T[name])


# -- 3D ---------------------------------------------------------------------------------------

def _t(x: float = 0.0, y: float = 0.0, z: float = 0.0) -> np.ndarray:
    m = np.eye(4)
    m[0, 3], m[1, 3], m[2, 3] = x, y, z
    return m


def _rx(deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1.0]])


def _ry(deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1.0]])


def about(origin: tuple[float, float], m: np.ndarray) -> np.ndarray:
    """``m`` with `transform-origin` at ``origin`` (x, y, 0)."""
    return _t(origin[0], origin[1]) @ m @ _t(-origin[0], -origin[1])


def flip_matrices(direction: str, w: float, h: float, p: float) -> tuple[np.ndarray, np.ndarray]:
    """(the `.sides` transform at progress ``p`` 0..1, the next side's own transform) for a
    shape of ``w`` x ``h`` whose sides are all that size, as the module's `stage` and `get.transform`
    set them. The sides' transform runs from `none`, so each function goes from its identity."""
    if direction == "up":
        z = h / 2
        sides = _t(0, p * (h - z), 0) @ _t(0, 0, -p * z) @ _rx(-90 * p)
        nxt = _rx(90) @ _t(0, 0, z) @ _t(0, -z, 0)
    elif direction == "down":
        z = h / 2
        sides = _t(0, -p * z, 0) @ _t(0, 0, -p * z) @ _rx(90 * p)
        nxt = _rx(-90) @ _t(0, 0, z) @ _t(0, z, 0)
    elif direction == "left":
        z = w / 2
        sides = _t(p * (w - z), 0, 0) @ _t(0, 0, -p * z) @ _ry(90 * p)
        nxt = _ry(-90) @ _t(0, 0, z) @ _t(-z, 0, 0)
    elif direction == "right":
        z = w / 2
        sides = _t(-p * z, 0, 0) @ _t(0, 0, -p * z) @ _ry(-90 * p)
        nxt = _ry(90) @ _t(0, 0, z) @ _t(z, 0, 0)
    elif direction == "over":
        sides = _t(0, 0, 0) @ _ry(180 * p)
        nxt = _ry(-180)
    elif direction == "back":
        sides = _ry(-180 * p)
        nxt = _ry(-180)
    else:
        raise ValueError(f"unknown direction {direction!r}")
    return sides, nxt


def project(m: np.ndarray, point: tuple[float, float], centre: tuple[float, float],
            perspective: float) -> tuple[float, float, float]:
    """The 2D position and depth of the face-plane point ``point`` under ``m`` (all in the shape's
    coordinates) seen with CSS ``perspective`` about ``centre``."""
    x, y, z, _ = m @ np.array([point[0], point[1], 0.0, 1.0])
    k = perspective / (perspective - z)
    return centre[0] + (x - centre[0]) * k, centre[1] + (y - centre[1]) * k, z


def _quad_area(pts: list[tuple[float, float]]) -> float:
    a = 0.0
    for i in range(4):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % 4]
        a += x0 * y1 - x1 * y0
    return a / 2.0


@dataclass
class Face:
    index: int
    quad: list[tuple[float, float]]    # the face's (room-padded) corners projected
    depth: float
    opacity: float
    visible: bool


# -- the widget --------------------------------------------------------------------------------

class Shape(BoxWidget):
    """`.ui.cube.shape` / `.ui.text.shape` of ``sides`` (texts)."""

    changed = Signal(int)          # onChange: the index of the side now active
    before_change = Signal(int)    # onBeforeChange: the index of the side coming
    clicked = Signal()             # a click on the shape

    def __init__(self, sides, kind: str = "cube", active: int = 0, parent: QWidget | None = None):
        super().__init__(parent)
        if kind not in ("cube", "text"):
            raise ValueError(f"unknown shape type {kind!r}")
        if not sides:
            raise ValueError("a shape needs at least one side")
        self._sides = [str(s) for s in sides]
        self._kind = kind
        self._active = active
        self._next = self._default_next()
        self._animating = False
        self._direction = "up"
        self._p = 0.0                 # eased progress of the running flip
        self._queue: list[str] = []
        self._cache: dict = {}
        self._shadows = True          # False: sides painted without their box-shadow
        o = float(self.outset())
        self.margins = (o, o, o, o)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._anim = animation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        spec = TRANSITIONS["root"][0]
        timing("shape.flip", ms(T[spec["duration"]]), T[spec["easing"]]).apply(self._anim)
        self._anim.valueChanged.connect(guard(self, self._tick, sender=self._anim))
        self._anim.finished.connect(guard(self, self._ended, sender=self._anim))
        self.resize(self.sizeHint())

    # -- module API ------------------------------------------------------------------------------
    @staticmethod
    def outset() -> int:
        return 30

    def active_index(self) -> int:
        return self._active

    def next_index(self) -> int:
        return self._next

    def side_count(self) -> int:
        return len(self._sides)

    def is_animating(self) -> bool:
        return self._animating

    def queued(self) -> int:
        return len(self._queue)

    def _default_next(self) -> int:
        return self._active + 1 if self._active + 1 < len(self._sides) else 0

    def set_next_side(self, index: int) -> None:
        """`set next side`: the side the next flip brings (a missing side: the default one)."""
        self._next = index if 0 <= index < len(self._sides) else self._default_next()

    def flip(self, direction: str) -> None:
        """`flip <direction>`: start it, or queue it behind the running one."""
        if direction not in DIRECTIONS:
            raise ValueError(f"unknown direction {direction!r}")
        if self._active == self._next and not self._animating:
            return    # `is.complete()`: the next side is the active one
        if self._animating:
            self._queue.append(direction)
            return
        self._direction = direction
        self._animating, self._p = True, 0.0
        self.before_change.emit(self._next)
        self.update()
        self._anim.stop()
        self._anim.setCurrentTime(0)
        self._anim.start()

    def _tick(self, p) -> None:
        self._p = float(p)
        self.update()

    def _ended(self) -> None:
        if not self._animating:
            return
        self._animating, self._p = False, 0.0
        self._active = self._next
        self._next = self._default_next()
        self._cache.clear()
        self.resize(self.sizeHint())
        self.update()
        self.changed.emit(self._active)
        if self._queue:
            nxt = self._queue.pop(0)
            QTimer.singleShot(0, guard(self, self.flip, nxt))

    def set_side_shadows(self, on: bool) -> None:
        """Paint the sides with (default) or without their `box-shadow`. The acceptance harness
        turns it off for a turn's frames: Chromium paints a white band across the seam of two
        shadowed faces in a 3D context (measured: it goes with the shadow), which is not CSS."""
        self._shadows = on
        self._cache.clear()
        self.update()

    def tracks(self) -> list:
        return [self._anim]

    # -- geometry -------------------------------------------------------------------------------------
    def font_px(self) -> float:
        return length(T["emSize"])

    def side_size(self, index: int) -> tuple[float, float]:
        """The border box of side ``index`` when it is the one shown."""
        if self._kind == "cube":
            f = self.font_px()
            size = length(T["cubeSize"], f)
            pad = length(T["cubePadding"], f)
            tw = text_width(self._sides[index], length(T["cubeFontSize"], f), 400)
            return max(size, tw + 2 * pad), size
        return text_width(self._sides[index], self.font_px(), 400), css_px(LINE_HEIGHT)

    def shape_size(self) -> tuple[float, float]:
        """The shape's box: the active side's, and fixed at that while it animates."""
        return self.side_size(self._active)

    def box_rect(self) -> QRectF:
        w, h = self.shape_size()
        m = self.margins
        return QRectF(m[3], m[0], w, h)

    def sizeHint(self) -> QSize:  # noqa: N802
        w, h = self.shape_size()
        m = self.margins
        return QSize(round(w + m[1] + m[3]), round(h + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def text_rect(self, index: int | None = None) -> QRectF:
        """The line of text of a side (cube: centred in the content box; text: at the origin), in
        the shape's own coordinates (its border box at the origin)."""
        i = self._active if index is None else index
        w, h = self.shape_size() if index is None else self.side_size(i)
        f = self.font_px()
        if self._kind == "text":
            return QRectF(0, 0, text_width(self._sides[i], f, 400), css_px(LINE_HEIGHT))
        pad = length(T["cubePadding"], f)
        fs = length(T["cubeFontSize"], f)
        tw = text_width(self._sides[i], fs, 400)
        line = css_px(LINE_HEIGHT)
        return QRectF(pad + (w - 2 * pad - tw) / 2, pad + (h - 2 * pad - line) / 2, tw, line)

    def content_rect(self) -> QRectF:
        """A cube side's `.content > div`: a table cell filling the padded box."""
        w, h = self.shape_size()
        pad = length(T["cubePadding"], self.font_px())
        return QRectF(pad, pad, w - 2 * pad, h - 2 * pad)

    # -- the faces in flight --------------------------------------------------------------------------
    def faces(self, p: float | None = None, direction: str | None = None) -> list[Face]:
        """The two faces of a running flip at (eased) progress ``p``, projected into the shape's
        coordinates: the leaving side (fading to 0.6) and the coming one."""
        p = self._p if p is None else p
        d = self._direction if direction is None else direction
        w, h = self.shape_size()
        centre = (w / 2, h / 2)
        persp = length(T["perspective"])
        sides_m, next_m = flip_matrices(d, w, h, p)
        a_sides = about(centre, sides_m)
        a_active = a_sides                       # rotateX(0deg): the identity
        a_next = a_sides @ about(centre, next_m)
        room = float(SHADOW_ROOM)
        corners = [(-room, -room), (w + room, -room), (w + room, h + room), (-room, h + room)]
        out = []
        for index, m, opacity in ((self._active, a_active,
                                   1.0 - (1.0 - float(T["hiddenSideOpacity"])) * p),
                                  (self._next, a_next, 1.0)):
            pts = [project(m, c, centre, persp) for c in corners]
            quad = [(x, y) for x, y, _ in pts]
            depth = sum(z for _, _, z in pts) / 4
            # `backface-visibility: hidden`: a face seen from behind (mirrored on screen) is not drawn
            out.append(Face(index, quad, depth, opacity, _quad_area(quad) > 0))
        return out

    # -- painting ---------------------------------------------------------------------------------------
    def _side_image(self, index: int, w: float, h: float, ratio: float) -> QImage:
        """Side ``index`` at ``w`` x ``h`` on a clear image with ``SHADOW_ROOM`` px around it, with the
        device pixel ratio ``ratio``."""
        key = (index, round(w, 3), round(h, 3), self._shadows, ratio)
        if key in self._cache:
            return self._cache[key]
        room = SHADOW_ROOM
        img = clear_image(QSize(round(w) + 2 * room, round(h) + 2 * room), ratio)
        p = open_painter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self._paint_side(p, index, QPointF(room, room), w, h)
        p.end()
        self._cache[key] = img
        return img

    def _paint_side(self, p: QPainter, index: int, origin: QPointF, w: float, h: float) -> None:
        f = self.font_px()
        if self._kind == "cube":
            x, sh = length(T["cubeBoxShadow"].split()[0]), length(T["cubeBoxShadow"].split()[2])
            shadow = Shadow(x, length(T["cubeBoxShadow"].split()[1]), sh, 0.0,
                            colour(T["cubeBoxShadow"][T["cubeBoxShadow"].index("rgb"):]))
            box = Box(background=_c("cubeBackground"), color=_c("cubeTextColor"),
                      padding=(length(T["cubePadding"], f),) * 4,
                      shadows=[shadow] if self._shadows else [],
                      font_px=length(T["cubeFontSize"], f))
            rect = QRectF(origin.x(), origin.y(), w, h)
            paint_box(p, snap(rect), box)
            fs = length(T["cubeFontSize"], f)
            cr = self.text_rect(index)
            p.setFont(font(fs, 400))
            p.setPen(_c("cubeTextColor"))
            y = baseline(origin.y() + cr.y(), css_px(LINE_HEIGHT), fs, 400)
            draw_text(p, QPointF(origin.x() + cr.x(), y), self._sides[index])
        else:
            p.setFont(font(f, 400))
            p.setPen(_c("textColor"))
            draw_text(p, QPointF(origin.x(), baseline(origin.y(), css_px(LINE_HEIGHT), f, 400)),
                         self._sides[index])

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        b = self.box_rect()
        w, h = self.shape_size()
        ratio = device_ratio(p)
        if not self._animating:
            img = self._side_image(self._active, w, h, ratio)
            # at rest it is drawn pixel for pixel, also where it begins between two of the screen's
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, ratio == 1.0)
            p.drawImage(QPointF(b.x() - SHADOW_ROOM, b.y() - SHADOW_ROOM), img)
            p.end()
            return
        room = float(SHADOW_ROOM)
        for face in sorted(self.faces(), key=lambda f: f.depth):
            if not face.visible:
                continue
            quad = QPolygonF([QPointF(b.x() + x, b.y() + y) for x, y in face.quad])
            src = QPolygonF([QPointF(0, 0), QPointF(w + 2 * room, 0),
                             QPointF(w + 2 * room, h + 2 * room), QPointF(0, h + 2 * room)])
            t = QTransform.quadToQuad(src, quad)
            if t is None:    # edge on: a face seen along its plane has no area to draw
                continue
            p.save()
            p.setOpacity(face.opacity)
            p.setTransform(t)
            p.drawImage(0, 0, self._side_image(face.index, w, h, ratio))
            p.restore()
        p.end()

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.box_rect().contains(
                QPointF(event.position())):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def state(self) -> str:
        return f"flip-{self._direction}" if self._animating else "default"


# -- what the harness reads ---------------------------------------------------------------------------

def declared_transitions(widget: Shape) -> list[dict]:
    """The shape's own list; `transform` is read back from the live animation."""
    out = []
    for spec in TRANSITIONS["root"]:
        if spec["property"] == "transform":
            curve, duration = widget._anim.easingCurve(), float(widget._anim.duration())
        else:
            curve = easing_curve(T.get(spec["easing"], spec["easing"]))
            duration = float(round(ms(T.get(spec["duration"], spec["duration"]))))
        out.append({"property": spec["property"], "duration_ms": duration,
                    "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                    "bezier": bezier_of(curve)})
    return out


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Shape) -> dict:
    """Root style, `.sides`, the active side and its content while the shape is at rest; the
    leaving side's opacity while it flips."""
    b = widget.box_rect()
    w, h = widget.shape_size()
    f = widget.font_px()
    root = {"backgroundColor": "rgba(0, 0, 0, 0)", "color": css_rgba(_c("textColor")),
            "boxShadow": "none", "borderTopLeftRadius": "0px", "paddingTop": "0px",
            "paddingRight": "0px", "paddingBottom": "0px", "paddingLeft": "0px",
            "fontSize": fmt_px(f), "fontWeight": "400", "opacity": "1"}
    parts = {}
    if not widget.is_animating():
        parts["sides"] = {"rect": _rect(QRectF(b.x(), b.y(), w, h)),
                          "style": plain_part({"color": css_rgba(_c("textColor"))})}
        if widget._kind == "cube":
            pad = length(T["cubePadding"], f)
            parts["active"] = {"rect": _rect(QRectF(b.x(), b.y(), w, h)), "style": plain_part({
                "color": css_rgba(_c("cubeTextColor")),
                "backgroundColor": css_rgba(_c("cubeBackground")),
                "boxShadow": _shadow_css(),
                "paddingTop": fmt_px(pad), "paddingRight": fmt_px(pad),
                "paddingBottom": fmt_px(pad), "paddingLeft": fmt_px(pad)})}
        else:
            parts["active"] = {"rect": _rect(QRectF(b.x(), b.y(), w, h)), "style": plain_part({
                "color": css_rgba(_c("textColor")), "paddingTop": "0px", "paddingRight": "0px",
                "paddingBottom": "0px", "paddingLeft": "0px"})}
        if widget._kind == "cube":   # the text shape's text is a bare text node: no element
            cr = widget.content_rect()
            parts["content"] = {"rect": _rect(cr.translated(b.topLeft())), "style": plain_part({
                "color": css_rgba(_c("cubeTextColor")),
                "fontSize": fmt_px(length(T["cubeFontSize"], f))})}
    else:
        opacity = 1.0 - (1.0 - float(T["hiddenSideOpacity"])) * widget._p
        parts["hidden"] = {"rect": _rect(QRectF(b.x(), b.y(), w, h)), "style": plain_part({
            "color": css_rgba(_c("cubeTextColor" if widget._kind == "cube" else "textColor")),
            "opacity": f"{opacity:.4f}"})}
    return {"style": root, "parts": parts, "box": _rect(b)}


def css_rgba(c: QColor) -> str:
    from fomantic_qt._css import css_colour
    return css_colour(c)


def _shadow_css() -> str:
    parts = T["cubeBoxShadow"].split()
    sh = Shadow(length(parts[0]), length(parts[1]), length(parts[2]), 0.0,
                colour(T["cubeBoxShadow"][T["cubeBoxShadow"].index("rgb"):]))
    return sh.css()
