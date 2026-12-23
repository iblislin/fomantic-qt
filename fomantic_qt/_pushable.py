# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 sidebar.css / flyout.css and the sidebar and
# flyout modules' behaviour (MIT); see NOTICE.
"""The `.pushable` context that Fomantic's sidebar and flyout modules share.

A context holds a `.pusher` (the page) and one sliding panel (`.ui.sidebar` or
`.ui.flyout`). Showing the panel adds `visible` and `animating` to it, `dimmed` to the pusher
(whose `::after` is the dimmer) and, for the transitions that push the page, moves the
pusher: every one of those is a CSS transition of 500 ms with `ease`, started in the same
frame, so a single eased progress ``q`` (0 hidden, 1 shown) drives the panel's offset, the
pusher's transform and the dimmer's opacity.

``Context`` implements that bookkeeping and the clickaway rule (a click on the pusher or on
the context itself hides the panel); the panel supplies its own look (``Panel``). The
transitions (sidebar.css) are:

* ``overlay``, ``push``, ``scale down``: the panel starts one extent outside its side
  (z-index 102, above the page);
* ``uncover``: the panel stays put under the page (z-index 1) and the page slides off it;
* ``slide along`` / ``slide out``: the panel starts half an extent outside / inside its side,
  under the page, and moves with it;
* ``overlay`` leaves the page where it is, ``scale down`` shrinks it to 0.75 about a point
  near the panel, the others move it by the panel's extent.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt._alive import animation, guard
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import Box, Shadow, paint_box
from fomantic_qt._css import EASINGS
from fomantic_qt.transition import CubicBezier

__all__ = ["Context", "Panel", "DIRECTIONS", "TRANSITIONS", "OUTSET", "SCALE_DOWN",
           "hidden_fraction", "pusher_end", "panel_above_page", "transform_css", "snap_px",
           "panel_rect", "pusher_rect", "parse_shadow", "blur"]

DIRECTIONS = ("left", "right", "top", "bottom")
TRANSITIONS = ("overlay", "push", "uncover", "slide along", "slide out", "scale down")
OUTSET = 32            # px of shadow room around a panel (20 px blur: 3 sigma = 30)
SCALE_DOWN = 0.75      # `.ui.visible.scale.down.sidebar ~ .pusher { transform: scale(0.75) }`

# The panel's unit direction towards the side it hides in.
_UNIT = {"left": (-1.0, 0.0), "right": (1.0, 0.0), "top": (0.0, -1.0), "bottom": (0.0, 1.0)}
# Initial offset of the hidden panel, in panel extents towards its side (sidebar.css).
_HIDDEN = {"overlay": 1.0, "push": 1.0, "scale down": 1.0, "uncover": 0.0,
           "slide along": 0.5, "slide out": -0.5}
# `transform-origin` of the pusher when it scales down, in fractions of its size.
_ORIGIN = {"left": (0.75, 0.5), "right": (0.25, 0.5), "top": (0.5, 0.75), "bottom": (0.5, 0.25)}


def hidden_fraction(transition: str) -> float:
    return _HIDDEN[transition]


def panel_above_page(transition: str) -> bool:
    """z-index 102 (above the pusher) for overlay / push / scale down, 1 (under it) for the rest."""
    return transition in ("overlay", "push", "scale down")


def pusher_end(direction: str, transition: str, extent: float) -> tuple[str, float, float]:
    """What the pusher ends at while the panel is visible: ('none', 0, 0), ('translate', dx, dy)
    or ('scale', 0.75, 0)."""
    if transition == "overlay":
        return ("none", 0.0, 0.0)
    if transition == "scale down":
        return ("scale", SCALE_DOWN, 0.0)
    ux, uy = _UNIT[direction]
    return ("translate", -ux * extent, -uy * extent)


def _num(v: float) -> str:
    v = round(v, 6)
    return f"{(0.0 if v == 0 else v):g}"


def transform_css(kind: str, a: float, b: float, q: float, settled: bool) -> str:
    """The computed `transform` of the pusher at progress ``q``: `none` when nothing is
    applied (hidden at rest, or `overlay`), else the matrix."""
    if kind == "none" or (q == 0.0 and settled):
        return "none"
    if kind == "translate":
        return f"matrix(1, 0, 0, 1, {_num(a * q)}, {_num(b * q)})"
    s = 1.0 + (a - 1.0) * q
    return f"matrix({_num(s)}, 0, 0, {_num(s)}, 0, 0)"


def parse_shadow(value: str) -> Shadow:
    """One outer `box-shadow` as lessc writes it (`0 0 20px rgba(...)`: x y [blur [spread]]
    lengths, `0` or px, then a colour)."""
    from fomantic_qt._css import colour
    i = value.index("rgb")
    lengths = [float(v.removesuffix("px")) for v in value[:i].split()]
    lengths += [0.0] * (4 - len(lengths))
    return Shadow(*lengths[:4], colour(value[i:].strip()))


def snap_px(v: float) -> int:
    import math
    return math.floor(v + 0.5)


def panel_rect(direction: str, transition: str, ctx_w: float, ctx_h: float, pw: float,
               ph: float, q: float) -> QRectF:
    """The panel's border box in the context, with its transform applied at progress ``q``."""
    x = ctx_w - pw if direction == "right" else 0.0
    y = ctx_h - ph if direction == "bottom" else 0.0
    ext = pw if direction in ("left", "right") else ph
    ux, uy = _UNIT[direction]
    f = _HIDDEN[transition] * ext * (1.0 - q)
    return QRectF(x + ux * f, y + uy * f, pw, ph)


def pusher_rect(direction: str, transition: str, ctx_w: float, ctx_h: float, extent: float,
                q: float) -> QRectF:
    """The pusher's bounding box in the context at progress ``q`` (what getBoundingClientRect
    reads: a scale about `transform-origin` shows in it)."""
    kind, a, b = pusher_end(direction, transition, extent)
    if kind == "translate":
        return QRectF(a * q, b * q, ctx_w, ctx_h)
    if kind == "scale":
        s = 1.0 + (a - 1.0) * q
        ox, oy = _ORIGIN[direction]
        ox, oy = ox * ctx_w, oy * ctx_h
        return QRectF(ox + (0 - ox) * s, oy + (0 - oy) * s, ctx_w * s, ctx_h * s)
    return QRectF(0, 0, ctx_w, ctx_h)


def blur() -> None:
    """A browser blurs the focused element when a non-focusable one is pressed."""
    w = QApplication.focusWidget()
    if w is not None:
        w.clearFocus()


class Panel(QWidget):
    """A sliding panel: a box that is ``OUTSET`` px smaller than the widget on every side
    (room for its shadow). The context places it; a subclass paints and sizes itself."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._chrome = False
        self.hide()

    def box_size(self, ctx_w: float, ctx_h: float, direction: str) -> tuple[float, float]:
        raise NotImplementedError

    def extent(self, ctx_w: float, ctx_h: float, direction: str) -> float:
        """The panel's size along the axis it slides on (its own width or height)."""
        w, h = self.box_size(ctx_w, ctx_h, direction)
        return w if direction in ("left", "right") else h

    def set_visible_class(self, on: bool) -> None:
        """The `visible` class: the shadow shows while it is set (and not otherwise)."""
        self._chrome = on
        self.update()

    def visible_class(self) -> bool:
        return self._chrome

    def box_rect(self) -> QRectF:
        return QRectF(OUTSET, OUTSET, self.width() - 2 * OUTSET, self.height() - 2 * OUTSET)

    def relayout(self) -> None:
        """Called after the context resized the panel (a subclass lays its children out)."""

    def shadow(self) -> Shadow | None:
        return None

    def mousePressEvent(self, event) -> None:  # a click on the panel is not a click on the page
        blur()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        event.accept()


class _Pusher(QWidget):
    def __init__(self, ctx: "Context"):
        super().__init__(ctx)
        self._bg = ctx.background
        self.setAutoFillBackground(False)

    @paints
    def paintEvent(self, event) -> None:
        p = open_painter(self)
        p.fillRect(self.rect(), self._bg)
        p.end()


class _Dimmer(QWidget):
    """`.pusher::after`: covers the pusher in `dimmerColor` at the dimmer's opacity, and a click
    on it is a click on the pusher."""

    def __init__(self, ctx: "Context", pusher: QWidget):
        super().__init__(pusher)
        self._ctx = ctx
        self.opacity = 0.0
        self.hide()

    @paints
    def paintEvent(self, event) -> None:
        if self.opacity <= 0.0:
            return
        p = open_painter(self)
        p.setOpacity(self.opacity)
        p.fillRect(self.rect(), self._ctx.dim_colour)
        p.end()

    def mousePressEvent(self, event) -> None:
        self._ctx._down_on_page = True
        blur()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        down, self._ctx._down_on_page = self._ctx._down_on_page, False
        if down:
            self._ctx._clickaway()
        event.accept()


class Context(QWidget):
    """The `.pushable` context: the pusher, the dimmer and one panel."""

    phaseChanged = Signal(str)

    def __init__(self, parent: QWidget | None, direction: str, transition: str, panel: Panel,
                 settings: dict, background: QColor, dim_colour: QColor):
        super().__init__(parent)
        if direction not in DIRECTIONS:
            raise ValueError(f"unknown direction {direction!r}; known: {DIRECTIONS}")
        if transition not in TRANSITIONS:
            raise ValueError(f"unknown transition {transition!r}; known: {TRANSITIONS}")
        self.direction, self.transition = direction, transition
        self.settings = settings
        self.background, self.dim_colour = background, dim_colour
        self._down_on_page = False
        self._down_on_context = False
        # progress q (0 hidden, 1 shown) and the CSS classes it implies
        self._q = 0.0
        self._from = self._to = 0.0
        self._ease = CubicBezier(*EASINGS["ease"])
        self._visible = False
        self._animating = False
        self._dimmed = False
        self._closing = False
        self.pusher = _Pusher(self)
        self._dim = _Dimmer(self, self.pusher)
        self.panel = panel
        panel.setParent(self)
        self._anim = animation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(round(settings["duration"]))
        self._anim.valueChanged.connect(guard(self, self._step, sender=self._anim))
        self._anim.finished.connect(guard(self, self._finished, sender=self._anim))
        self.panel.hide()
        self._apply()

    # -- state ------------------------------------------------------------------
    def phase(self) -> str:
        """'hidden', 'in' (visible and animating), 'shown' or 'out' (animating, not visible)."""
        if self._animating:
            return "in" if self._visible else "out"
        return "shown" if self._visible else "hidden"

    def state(self) -> str:
        return "visible" if self._visible else "hidden"

    def is_visible(self) -> bool:
        return self._visible

    def is_dimmed(self) -> bool:
        return self._dimmed

    def is_closing(self) -> bool:
        return self._closing

    def animations(self) -> list[QVariantAnimation]:
        return [self._anim]

    def progress(self) -> float:
        return self._q

    def scaled(self) -> bool:
        return self.transition == "scale down"

    # -- geometry ------------------------------------------------------------------
    def _ctx_size(self) -> tuple[float, float]:
        return float(self.width()), float(self.height())

    def _transition_class(self) -> str:
        """The transition the panel carries: the module adds the class when it shows and takes
        it off when a hide has finished, so a hidden panel sits at its direction's base
        position (`translate3d(-100%, 0, 0)` for left), whatever the transition is."""
        return self.transition if (self._visible or self._animating) else "overlay"

    def panel_box(self) -> QRectF:
        """The panel's border box in context coordinates, with its transform applied."""
        w, h = self._ctx_size()
        pw, ph = self.panel.box_size(w, h, self.direction)
        return panel_rect(self.direction, self._transition_class(), w, h, pw, ph, self._q)

    def pusher_end(self) -> tuple[str, float, float]:
        w, h = self._ctx_size()
        return pusher_end(self.direction, self.transition,
                          self.panel.extent(w, h, self.direction))

    def pusher_box(self) -> QRectF:
        """The pusher's border box with its transform applied (what getBoundingClientRect reads)."""
        w, h = self._ctx_size()
        return pusher_rect(self.direction, self.transition, w, h,
                           self.panel.extent(w, h, self.direction), self._q)

    def pusher_transform(self) -> str:
        kind, a, b = self.pusher_end()
        return transform_css(kind, a, b, self._q, settled=not self._animating)

    def panel_transform(self) -> str:
        """The panel's computed `transform` (a matrix; the identity is `matrix(1, 0, 0, 1, 0, 0)`)."""
        w, h = self._ctx_size()
        pw, ph = self.panel.box_size(w, h, self.direction)
        ext = pw if self.direction in ("left", "right") else ph
        ux, uy = _UNIT[self.direction]
        f = _HIDDEN[self._transition_class()] * ext * (1.0 - self._q)
        return f"matrix(1, 0, 0, 1, {_num(ux * f)}, {_num(uy * f)})"

    def dimmer_opacity(self) -> float:
        """The dimmer's opacity: it fades with the panel while `dimmed`."""
        return self._q if self._dimmed else 0.0

    def dimmer_size(self) -> tuple[float, float]:
        """`width` / `height` of `.pusher::after`: 100% while `dimmed`, else auto (0)."""
        return self._ctx_size() if self._dimmed else (0.0, 0.0)

    # -- show / hide (the sidebar / flyout module) ----------------------------------------
    def show_panel(self) -> None:
        """`show`: nothing unless the panel is hidden (not `visible`)."""
        if self._visible:
            return
        self._visible, self._animating = True, True
        self._dimmed, self._closing = True, False
        self._start(1.0)
        self.phaseChanged.emit(self.phase())

    def hide_panel(self) -> None:
        """`hide`: nothing unless the panel is `visible`."""
        if not self._visible:
            return
        self._visible, self._animating = False, True
        self._closing = True
        self._start(0.0)
        self.phaseChanged.emit(self.phase())

    def toggle_panel(self) -> None:
        (self.hide_panel if self._visible else self.show_panel)()

    def _start(self, target: float) -> None:
        d = float(self.settings["duration"])
        # A transition reversed in flight is shortened in proportion to the distance left.
        dist = abs(target - self._q)
        self._from, self._to = self._q, target
        self._ease = CubicBezier(*EASINGS[self.settings["easing"]])
        self._anim.stop()
        self._anim.setDuration(max(1, round(d * dist)) if dist else 1)
        self._anim.setCurrentTime(0)
        self.panel.set_visible_class(self._visible)
        self._apply()
        self._anim.start()

    def _step(self, t) -> None:
        self._q = self._from + (self._to - self._from) * self._ease(float(t))
        self._apply()

    def _finished(self) -> None:
        self._q = self._to
        self._animating = False
        if self._to == 0.0:
            self._dimmed = self._closing = False
        self._apply()
        self.phaseChanged.emit(self.phase())

    # -- placing the layers --------------------------------------------------------
    def relayout(self) -> None:
        self._apply()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply()

    def _apply(self) -> None:
        """Place the panel and the pusher for the current progress."""
        w, h = self._ctx_size()
        if w <= 0 or h <= 0:
            return
        pb = self.panel_box()
        self.panel.setGeometry(snap_px(pb.x()) - OUTSET, snap_px(pb.y()) - OUTSET,
                               round(pb.width()) + 2 * OUTSET, round(pb.height()) + 2 * OUTSET)
        self.panel.relayout()
        shown = self._visible or self._animating
        self.panel.setVisible(shown)
        kind, a, b = self.pusher_end()
        size = QSize(round(w), round(h))
        if kind == "scale":
            # The page is drawn scaled from a snapshot by paintEvent; the widget itself only
            # stays visible (and clickable) while nothing scales it.
            self.pusher.setGeometry(0, 0, size.width(), size.height())
            self.pusher.setVisible(self._q == 0.0 and not self._animating)
        else:
            dx, dy = (a * self._q, b * self._q) if kind == "translate" else (0.0, 0.0)
            self.pusher.setGeometry(snap_px(dx), snap_px(dy), size.width(), size.height())
            self.pusher.show()
        self._dim.setGeometry(0, 0, size.width(), size.height())
        self._dim.opacity = self.dimmer_opacity()
        self._dim.setVisible(self._dimmed)
        self._dim.raise_()
        if panel_above_page(self.transition):
            self.panel.raise_()
        else:
            self.panel.stackUnder(self.pusher)
        self.update()

    @paints
    def paintEvent(self, event) -> None:
        p = open_painter(self)
        p.fillRect(self.rect(), self.background)
        if self.scaled() and not self.pusher.isVisible():
            img = QImage(self.pusher.size(), QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            self.pusher.render(img, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            r = self.pusher_box()
            s = r.width() / self.width()
            ox, oy = _ORIGIN[self.direction]
            origin = QPointF(ox * self.width(), oy * self.height())
            p.translate(origin)
            p.scale(s, s)
            p.translate(-origin)
            p.drawImage(0, 0, img)
        p.end()

    # -- clicks (the module's clickaway) ----------------------------------------------
    def _clickaway(self) -> None:
        """`closable`: a click on the pusher or on the context hides the panel (bound once
        the panel is animating in, unbound when it starts to go)."""
        if self.settings["closable"] and self._visible:
            self.hide_panel()

    def mousePressEvent(self, event) -> None:
        self._down_on_context = True
        blur()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        down, self._down_on_context = self._down_on_context, False
        if down:
            self._clickaway()
        event.accept()


def box_of(background: QColor, shadow: Shadow | None) -> Box:
    return Box(background=background, color=QColor(0, 0, 0, 222),
               shadows=[shadow] if shadow is not None else [])


def paint_panel(p: QPainter, rect: QRectF, background: QColor, shadow: Shadow | None) -> None:
    paint_box(p, rect, box_of(background, shadow))
