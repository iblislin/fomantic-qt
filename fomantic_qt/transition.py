# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 transition.variables, transition.css (whose
# keyframes are adapted from Animate.css, MIT, and Glide, MIT) and the transition module's
# behaviour; see NOTICE.
"""Fomantic's transition module as a Qt helper: ``Transition(widget).animate("fade up in")``.

Other components animate with this the way Fomantic's modules call
``$(el).transition('fade')``. The helper keeps the module's bookkeeping (the classes it
puts on the element, its queue, ``stop`` / ``stop all``, what happens when an animation
ends) and plays the preset's keyframes on any ``QWidget`` through a graphics effect that
applies the animated opacity and transform, so the widget needs no code of its own.

Presets (``PRESETS``): ``fade`` (+ ``up`` ``down`` ``left`` ``right``), ``scale``,
``zoom``, ``drop``, ``slide`` (= ``slide down``, ``up``, ``left``, ``right``) and ``fly``
(+ ``up`` ``down`` ``left`` ``right``), each with an ``in`` and an ``out`` direction.

* ``transition.css``: ``.transition`` animates for ``@transitionDefaultDuration``
  (300 ms) with ``@transitionDefaultEasing`` (``ease``), ``fill-mode: both``. ``drop`` runs
  400 ms with ``cubic-bezier(0.34, 1.61, 0.7, 1)``, ``fly`` 600 ms (its
  ``transition-timing-function`` is not an ``animation-timing-function``, so it eases with
  ``ease``). A CSS animation eases between its keyframes, per property: a property that
  only some keyframes name is interpolated between the keyframes that do (the element's
  own value, opacity 1 and no transform, stands in at 0 % and 100 %).
* The module (transition.js): an element is ``visible`` or ``hidden`` (``display: none``);
  ``animate`` adds ``animating transition [in|out] <animation>`` and, when the animation
  ends, removes them and leaves ``transition hidden`` (after an ``out``) or
  ``transition visible`` (after an ``in``). With no direction given the module picks the
  one that undoes the element's state (a visible element goes out). A second animation
  asked while one runs is queued behind it, unless it is the same animation with an
  explicit direction. ``hide`` cancels a running animation, ``stop`` ends it at once,
  ``stop_all`` also drops the queue.

``glow`` (``STATIC``) is the one static animation: the ground lights up once and fades, and the
element stays as visible as it was. On one row of a table it is ``Table.glow_row``.

Not ported: ``browse``, ``flip``, ``swing`` (3D rotations), the other static emphasis animations
(``flash``, ``shake``, ``bounce``, ``tada``, ``pulse``, ``jiggle``, ``pulsating``), ``looping``, ``disabled``, ``loading``, the group ``interval`` and
``displayType``. An animation name the table does not know raises ``ValueError`` (the
module logs an error and does nothing).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGraphicsEffect, QWidget

from fomantic_qt import _alive
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._timing import EASINGS, CubicBezier, bezier, ms, timing    # noqa: F401

__all__ = ["Transition", "TransitionBox", "TOKENS", "PRESETS", "STATIC", "Xform", "Keyframe",
           "Variant", "Animation", "sample", "css_matrix", "parse_animation", "glow_light", "glow_tint"]

# transition.variables (site.variables first), resolved.
TOKENS: dict[str, str] = {
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "transitionDefaultEasing": "ease",
    "transitionDefaultDuration": "300ms",
}

CLASS_ANIMATING = "animating"


# -- keyframe data ---------------------------------------------------------------------

@dataclass(frozen=True)
class Xform:
    """``scale(sx, sy)`` and ``translate(tx px + tx_pct %, ty px + ty_pct %)`` in one
    value: the only transform functions the ported presets use (a percentage is of the
    element's own box). The identity is ``none``."""
    sx: float = 1.0
    sy: float = 1.0
    tx: float = 0.0
    ty: float = 0.0
    tx_pct: float = 0.0
    ty_pct: float = 0.0

    def lerp(self, other: "Xform", t: float) -> "Xform":
        def mix(a, b):
            return a + (b - a) * t
        return Xform(mix(self.sx, other.sx), mix(self.sy, other.sy), mix(self.tx, other.tx),
                     mix(self.ty, other.ty), mix(self.tx_pct, other.tx_pct),
                     mix(self.ty_pct, other.ty_pct))

    def matrix(self, width: float, height: float) -> tuple[float, float, float, float]:
        """(a, d, e, f) of ``matrix(a, 0, 0, d, e, f)`` for a box of ``width`` x ``height``."""
        return (self.sx, self.sy, self.tx + self.tx_pct * width / 100.0,
                self.ty + self.ty_pct * height / 100.0)


IDENTITY = Xform()


@dataclass(frozen=True)
class Keyframe:
    """One ``@keyframes`` step; a property left ``None`` is not named by it."""
    offset: float
    opacity: float | None = None
    xform: Xform | None = None
    light: float | None = None      # `background-color`: 0 the ground, 1 the light of `glow`


@dataclass(frozen=True)
class Variant:
    """One direction of an animation: the ``@keyframes`` name and its steps."""
    name: str
    keyframes: tuple[Keyframe, ...]


@dataclass(frozen=True)
class Animation:
    """A preset: both directions share the duration, easing and ``transform-origin``.

    ``duration`` (ms) and ``easing`` (a CSS keyword or `cubic-bezier(...)`) default to
    the module's ``@transitionDefaultDuration`` / ``@transitionDefaultEasing``.
    ``origin`` is ``transform-origin`` as fractions of the box (x, y)."""
    inward: Variant
    outward: Variant
    duration: float | None = None
    easing: str | None = None
    origin: tuple[float, float] = (0.5, 0.5)

    def variant(self, direction: str) -> Variant:
        return self.inward if direction == "in" else self.outward

    def duration_ms(self) -> float:
        return ms(TOKENS["transitionDefaultDuration"]) if self.duration is None \
            else self.duration

    def easing_spec(self):
        return TOKENS["transitionDefaultEasing"] if self.easing is None else self.easing


def _s(s: float) -> Xform:
    return Xform(sx=s, sy=s)


def _fade(tag: str, ix: Xform | None, ox: Xform | None) -> Animation:
    """fadeIn<tag> / fadeOut<tag>: opacity and a translation, from `ix` to rest and back
    out to `ox` (None: the plain fade names no transform)."""
    rest = None if ix is None else IDENTITY
    return Animation(
        Variant(f"fadeIn{tag}", (Keyframe(0.0, 0.0, ix), Keyframe(1.0, 1.0, rest))),
        Variant(f"fadeOut{tag}", (Keyframe(0.0, 1.0, rest), Keyframe(1.0, 0.0, ox))))


def _slide(axis: str, origin: tuple[float, float]) -> Animation:
    zero = Xform(sx=0.0) if axis == "X" else Xform(sy=0.0)
    return Animation(
        Variant(f"slideIn{axis}", (Keyframe(0.0, 0.0, zero), Keyframe(1.0, 1.0, IDENTITY))),
        Variant(f"slideOut{axis}", (Keyframe(0.0, 1.0, IDENTITY), Keyframe(1.0, 0.0, zero))),
        origin=origin)


def _tx(px: float) -> Xform:
    return Xform(tx=px)


def _ty(px: float) -> Xform:
    return Xform(ty=px)


def _fly_in(first: Xform, a: Xform, b: Xform, c: Xform, name: str) -> Variant:
    """The four flyIn<Dir> steps: from `first` (opacity 0), overshoot `a` at 60 % (opacity
    1), then `b` and `c`, and rest."""
    return Variant(name, (Keyframe(0.0, 0.0, first), Keyframe(0.6, 1.0, a),
                          Keyframe(0.75, None, b), Keyframe(0.9, None, c),
                          Keyframe(1.0, None, IDENTITY)))


PRESETS: dict[str, Animation] = {
    "fade": _fade("", None, None),
    "fade up": _fade("Up", Xform(ty_pct=10.0), Xform(ty_pct=5.0)),
    "fade down": _fade("Down", Xform(ty_pct=-10.0), Xform(ty_pct=-5.0)),
    "fade left": _fade("Left", Xform(tx_pct=10.0), Xform(tx_pct=5.0)),
    "fade right": _fade("Right", Xform(tx_pct=-10.0), Xform(tx_pct=-5.0)),
    "scale": Animation(
        Variant("scaleIn", (Keyframe(0.0, 0.0, _s(0.8)), Keyframe(1.0, 1.0, _s(1.0)))),
        Variant("scaleOut", (Keyframe(0.0, 1.0, _s(1.0)), Keyframe(1.0, 0.0, _s(0.9))))),
    "zoom": Animation(
        Variant("zoomIn", (Keyframe(0.0, 1.0, _s(0.0)), Keyframe(1.0, 1.0, _s(1.0)))),
        Variant("zoomOut", (Keyframe(0.0, 1.0, _s(1.0)), Keyframe(1.0, 1.0, _s(0.0))))),
    "drop": Animation(
        Variant("dropIn", (Keyframe(0.0, 0.0, _s(0.0)), Keyframe(1.0, 1.0, _s(1.0)))),
        Variant("dropOut", (Keyframe(0.0, 1.0, _s(1.0)), Keyframe(1.0, 0.0, _s(0.0)))),
        duration=400.0, easing="cubic-bezier(0.34, 1.61, 0.7, 1)", origin=(0.5, 0.0)),
    "slide": _slide("Y", (0.5, 0.0)),
    "slide down": _slide("Y", (0.5, 0.0)),
    "slide up": _slide("Y", (0.5, 1.0)),
    "slide left": _slide("X", (1.0, 0.5)),
    "slide right": _slide("X", (0.0, 0.5)),
    "fly": Animation(
        Variant("flyIn", (Keyframe(0.0, 0.0, _s(0.3)), Keyframe(0.2, None, _s(1.1)),
                          Keyframe(0.4, None, _s(0.9)), Keyframe(0.6, 1.0, _s(1.03)),
                          Keyframe(0.8, None, _s(0.97)), Keyframe(1.0, 1.0, _s(1.0)))),
        Variant("flyOut", (Keyframe(0.2, None, _s(0.9)), Keyframe(0.5, 1.0, _s(1.1)),
                           Keyframe(0.55, 1.0, _s(1.1)), Keyframe(1.0, 0.0, _s(0.3)))),
        duration=600.0),
    "fly up": Animation(
        _fly_in(_ty(1500), _ty(-20), _ty(10), _ty(-5), "flyInUp"),
        Variant("flyOutUp", (Keyframe(0.2, None, _ty(10)), Keyframe(0.4, 1.0, _ty(-20)),
                             Keyframe(0.45, 1.0, _ty(-20)), Keyframe(1.0, 0.0, _ty(2000)))),
        duration=600.0),
    "fly down": Animation(
        _fly_in(_ty(-1500), _ty(25), _ty(-10), _ty(5), "flyInDown"),
        Variant("flyOutDown", (Keyframe(0.2, None, _ty(-10)), Keyframe(0.4, 1.0, _ty(20)),
                               Keyframe(0.45, 1.0, _ty(20)), Keyframe(1.0, 0.0, _ty(-2000)))),
        duration=600.0),
    "fly left": Animation(
        _fly_in(_tx(1500), _tx(-25), _tx(10), _tx(-5), "flyInLeft"),
        Variant("flyOutLeft", (Keyframe(0.2, 1.0, _tx(-20)), Keyframe(1.0, 0.0, _tx(2000)))),
        duration=600.0),
    "fly right": Animation(
        _fly_in(_tx(-1500), _tx(25), _tx(-10), _tx(5), "flyInRight"),
        Variant("flyOutRight", (Keyframe(0.2, 1.0, _tx(20)), Keyframe(1.0, 0.0, _tx(-2000)))),
        duration=600.0),
}


# -- glow ----------------------------------------------------------------------------------
# transition.css: `.transition.glow` runs `@keyframes glow` for 2000 ms. Its `background-color`
# goes from #fcfcfd to #fff6cd at 30 % and back. Here 0 is the ground that is really there, so that
# no step shows on another ground (docs/api.md).

GLOW_COLOUR = "#fff6cd"
GLOW_DARK_PEAK = 0.2        # on a dark ground the full light would blind
_GLOW_STEPS = (Keyframe(0.0, light=0.0), Keyframe(0.3, light=1.0), Keyframe(1.0, light=0.0))

# The static animations: no direction, and the element stays as visible as it was.
STATIC: dict[str, Animation] = {
    "glow": Animation(Variant("glow", _GLOW_STEPS), Variant("glow", _GLOW_STEPS),
                      duration=2000.0, easing="cubic-bezier(0.19, 1, 0.22, 1)"),
}


def parse_animation(animation: str) -> tuple[str, str | None]:
    """``"fade up in"`` -> (``"fade up"``, ``"in"``); a name without a direction gives None.
    Raises ``ValueError`` for a name that is not a preset, and for a static one with a direction."""
    words = animation.split()
    direction = next((w for w in words if w in ("in", "out")), None)
    key = " ".join(w for w in words if w not in ("in", "out"))
    if key not in PRESETS and (key not in STATIC or direction is not None):
        raise ValueError(f"unknown transition {animation!r}; known: {sorted({*PRESETS, *STATIC})}")
    return key, direction


# -- evaluating keyframes -----------------------------------------------------------------

def _curve(spec) -> CubicBezier:
    """The curve of a CSS easing or of four cubic-bezier numbers."""
    return CubicBezier(*(bezier(spec) if isinstance(spec, str) else spec))


def _property_value(points: list[tuple[float, object]], progress: float, curve: CubicBezier,
                    rest, mix: Callable):
    """One property at ``progress``: interpolated, with the CSS timing function applied
    between the keyframes that name it (``rest`` stands in at 0 and 100 % when none does)."""
    pts = list(points)
    if not pts or pts[0][0] > 0.0:
        pts.insert(0, (0.0, rest))
    if pts[-1][0] < 1.0:
        pts.append((1.0, rest))
    for (o0, v0), (o1, v1) in zip(pts, pts[1:]):
        if progress < o1:
            t = (progress - o0) / (o1 - o0) if o1 > o0 else 1.0
            return mix(v0, v1, curve(t))
    return pts[-1][1]


def sample(variant: Variant, progress: float, easing) -> tuple[float, Xform]:
    """(opacity, transform) of ``variant`` at ``progress`` (0..1) of its animation. The
    opacity is clamped to 0..1 as CSS does (``drop``'s easing overshoots)."""
    curve = easing if isinstance(easing, CubicBezier) else _curve(easing)
    opacity = _property_value([(k.offset, k.opacity) for k in variant.keyframes
                               if k.opacity is not None], progress, curve, 1.0,
                              lambda a, b, t: a + (b - a) * t)
    xform = _property_value([(k.offset, k.xform) for k in variant.keyframes
                             if k.xform is not None], progress, curve, IDENTITY,
                            lambda a, b, t: a.lerp(b, t))
    return min(max(opacity, 0.0), 1.0), xform


def glow_light(progress: float, easing) -> float:
    """How far the ground is lit (0..1) at ``progress`` (0..1) of ``glow``."""
    curve = easing if isinstance(easing, CubicBezier) else _curve(easing)
    return _property_value([(k.offset, k.light) for k in _GLOW_STEPS], progress, curve, 0.0,
                           lambda a, b, t: a + (b - a) * t)


def glow_tint(light: float, ground: QColor) -> QColor:
    """What to fill over ``ground`` for a ``glow_light``: nothing at 0, so the ground is itself."""
    tint = QColor(GLOW_COLOUR)
    tint.setAlphaF(min(max(light, 0.0), 1.0) * (1.0 if ground.lightnessF() >= 0.5 else GLOW_DARK_PEAK))
    return tint


def _num(v: float) -> str:
    return f"{round(v, 6):g}"


def css_matrix(xform: Xform, width: float, height: float) -> str:
    """What ``getComputedStyle().transform`` reads for ``xform`` on a box: ``none`` for the
    identity, else ``matrix(a, 0, 0, d, e, f)``."""
    a, d, e, f = xform.matrix(width, height)
    if (a, d, e, f) == (1.0, 1.0, 0.0, 0.0):
        return "none"
    return f"matrix({_num(a)}, 0, 0, {_num(d)}, {_num(e)}, {_num(f)})"


# -- painting ------------------------------------------------------------------------------

class _Effect(QGraphicsEffect):
    """Draws its widget with an opacity and ``transform-origin`` + ``matrix(a 0 0 d e f)``."""

    def __init__(self) -> None:
        super().__init__()
        self._opacity = 1.0
        self._a = self._d = 1.0
        self._e = self._f = 0.0
        self._origin = QPointF(0.0, 0.0)
        self._tint: QColor | None = None

    def set_tint(self, tint: QColor) -> None:
        """A light behind the widget: the ``background-color`` of a static animation."""
        self._tint = tint
        self.update()

    def set_state(self, opacity: float, matrix: tuple[float, float, float, float],
                  origin: QPointF) -> None:
        self._opacity = opacity
        self._a, self._d, self._e, self._f = matrix
        self._origin = origin
        self.updateBoundingRect()
        self.update()

    def mapped(self, rect: QRectF) -> QRectF:
        o = self._origin
        x0 = o.x() + (rect.left() - o.x()) * self._a + self._e
        x1 = o.x() + (rect.right() - o.x()) * self._a + self._e
        y0 = o.y() + (rect.top() - o.y()) * self._d + self._f
        y1 = o.y() + (rect.bottom() - o.y()) * self._d + self._f
        return QRectF(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))

    def boundingRectFor(self, rect: QRectF) -> QRectF:  # noqa: N802
        return rect.united(self.mapped(rect)).adjusted(-1.0, -1.0, 1.0, 1.0)

    def draw(self, painter: QPainter) -> None:
        if self._tint is not None:
            painter.fillRect(self.sourceBoundingRect(Qt.CoordinateSystem.LogicalCoordinates), self._tint)
            self.drawSource(painter)
            return
        if self._opacity <= 0.0:
            return
        pixmap = self.sourcePixmap(Qt.CoordinateSystem.LogicalCoordinates, QPoint(),
                                   QGraphicsEffect.PixmapPadMode.NoPad)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setOpacity(painter.opacity() * self._opacity)
        painter.translate(self._origin.x() + self._e, self._origin.y() + self._f)
        painter.scale(self._a, self._d)
        painter.translate(-self._origin.x(), -self._origin.y())
        painter.drawPixmap(0, 0, pixmap)
        painter.restore()


@dataclass
class _Run:
    """One animation being played."""
    animation: str
    key: str
    direction: str
    variant: Variant
    preset: Animation
    curve: CubicBezier
    anim: QVariantAnimation
    duration: float | None
    on_complete: Callable[[], None] | None
    done: bool = False
    cache: list[str] = field(default_factory=list)   # the classes the module added


class Transition(QObject):
    """The transition module on one widget (``$(el).transition(...)``).

    ``classes`` are the element's initial Fomantic classes: ``visible`` shows the widget,
    ``hidden`` hides it (``display: none``); the classes the module manages are tracked in
    ``classes()`` exactly as it manages ``class``. ``animations()`` are the running
    ``QVariantAnimation`` (0 -> 1, linear: the keyframes' own easing is applied in
    ``values()``), which a test may seek.
    """

    started = Signal(str)
    completed = Signal()

    def __init__(self, widget: QWidget, classes: str = "", timing_name: str | None = None) -> None:
        super().__init__(widget)
        self._w = widget
        self._timing_name = timing_name     # of a component that gives its own ``duration``
        self._classes: set[str] = set(classes.split())
        self._run: _Run | None = None
        self._queue: list[tuple[str, float | None, Callable[[], None] | None]] = []
        self._effect: _Effect | None = None
        self._opacity = 1.0
        self._xform = IDENTITY
        self._light = 0.0
        # A component whose CSS sets its own `transform-origin` (in px of the widget) can
        # name it here: a callable returning (x, y).
        self._origin_override: Callable[[], tuple[float, float]] | None = None
        if "hidden" in self._classes:
            widget.hide()

    # -- state ---------------------------------------------------------------------------
    def classes(self) -> list[str]:
        """The element's classes, sorted (``[...el.classList].sort()``)."""
        return sorted(self._classes)

    def is_animating(self) -> bool:
        return CLASS_ANIMATING in self._classes

    def is_visible(self) -> bool:
        """``$el.is(':visible')``: not ``display: none``."""
        return not self._w.isHidden()

    def is_hidden(self) -> bool:
        """``$el.css('visibility') === 'hidden'``: what ``.hidden.transition`` sets."""
        return "hidden" in self._classes

    def animation(self) -> str | None:
        """The animation being played, as it was asked for (``"fade up in"``)."""
        return self._run.animation if self._run else None

    def animation_name(self) -> str:
        """The CSS ``animation-name`` while one plays, else ``none``."""
        return self._run.variant.name if self._run else "none"

    def phase(self) -> str:
        if self._run:
            return f"animating-{self._run.direction}"
        return "visible" if self.is_visible() else "hidden"

    def animations(self) -> list[QVariantAnimation]:
        return [self._run.anim] if self._run else []

    def queued(self) -> int:
        return len(self._queue)

    # -- the module's API ------------------------------------------------------------------
    def animate(self, animation: str = "fade", duration: float | None = None,
                on_complete: Callable[[], None] | None = None) -> bool:
        """``$(el).transition(animation, duration, onComplete)``. True when it started now;
        False when it was queued behind a running animation or ignored (the same animation
        with an explicit direction is already occurring)."""
        key, direction = parse_animation(animation)
        if self._run is not None and key in STATIC and self._run.key == key:
            self._run.anim.stop()       # again from the start: the newest news is the one to see
            self._run.anim.start()
            self._apply(self._run, 0.0)
            return True
        if self.is_animating():
            if direction is not None and self._occurring(animation):
                return False
            self._queue.append((animation, duration, on_complete))
            return False
        if key in STATIC:
            direction = "static"
        direction = direction or ("in" if (self.is_hidden() or not self.is_visible())
                                  else "out")
        self._start(animation, key, direction, duration, on_complete)
        return True

    def show(self) -> None:
        """``transition('show')``: `.visible`, `display` restored."""
        self._force_visible()
        self._classes.discard("hidden")
        self._classes |= {"transition", "visible"}

    def hide(self) -> None:
        """``transition('hide')``: a running animation is cancelled, then `.hidden`."""
        if self.is_animating():
            self._reset()
        self._classes.discard("visible")
        self._classes |= {"transition", "hidden"}
        self._force_hidden()

    def toggle(self) -> None:
        self.hide() if self.is_visible() else self.show()

    def stop(self) -> None:
        """``transition('stop')``: the running animation ends at once (and the queue goes
        on)."""
        if self._run is not None:
            self._finish(self._run)

    def stop_all(self) -> None:
        """``transition('stop all')``: the queue is dropped, then ``stop``."""
        self._queue.clear()
        self.stop()

    def clear_queue(self) -> None:
        self._queue.clear()

    # -- internals ---------------------------------------------------------------------------
    def _occurring(self, animation: str) -> bool:
        """``$el.filter('.' + animation.replace(' ', '.'))``: only the first space becomes a
        class separator, so an animation of three words never matches."""
        selector = animation.replace(" ", ".", 1)
        return " " not in selector and all(c in self._classes for c in selector.split("."))

    def _start(self, animation: str, key: str, direction: str, duration: float | None,
               on_complete) -> None:
        static = key in STATIC
        preset = STATIC[key] if static else PRESETS[key]
        words = animation.split()
        has_direction = static or "in" in words or "out" in words
        added = [CLASS_ANIMATING, "transition", *([] if has_direction else [direction]),
                 *words]
        a = _alive.animation(self)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        name = self._timing_name or {"drop": "transition.drop", "fly": "transition.fly",
                                     "glow": "transition.glow"}.get(key.split()[0], "transition.presets")
        t = timing(name, preset.duration_ms() if duration is None else duration,
                   preset.easing_spec(),
                   given=duration is not None and self._timing_name is None)
        t.clock(a)                          # (``values()`` applies the curve)
        run = _Run(animation, key, direction, preset.variant(direction), preset,
                   t.solver(), a, duration, on_complete, cache=added)
        a.valueChanged.connect(_alive.guard(self, self._tick, run, sender=a))
        if not static:      # a static animation shows and hides nothing
            self._force_visible()
            self._classes -= {"hidden", "in", "out"}
        self._classes |= set(added)
        self._run = run
        self._apply(run, 0.0)
        a.start()
        self.started.emit(animation)

    def _tick(self, run: _Run, progress: float) -> None:
        if run is not self._run or run.done:
            return
        self._apply(run, progress)
        if progress >= 1.0:
            self._finish(run)

    def _apply(self, run: _Run, progress: float) -> None:
        if self._effect is None:
            self._effect = _Effect()
            self._w.setGraphicsEffect(self._effect)
        if run.direction == "static":
            self._light = glow_light(progress, run.curve)
            self._effect.set_tint(glow_tint(self._light, self._w.palette().window().color()))
            return
        self._opacity, self._xform = sample(run.variant, progress, run.curve)
        w, h = float(self._w.width()), float(self._w.height())
        if self._origin_override is not None:
            origin = QPointF(*self._origin_override())
        else:
            origin = QPointF(run.preset.origin[0] * w, run.preset.origin[1] * h)
        self._effect.set_state(self._opacity, self._xform.matrix(w, h), origin)

    def _drop_effect(self) -> None:
        if self._effect is not None:
            self._w.setGraphicsEffect(None)
            self._effect = None
        self._opacity, self._xform, self._light = 1.0, IDENTITY, 0.0

    def _finish(self, run: _Run) -> None:
        """`animationend`: the module completes, then each queued call runs."""
        run.done = True
        if run.anim.state() != QVariantAnimation.State.Stopped:
            run.anim.stop()
        run.anim.deleteLater()
        self._run = None
        self._drop_effect()
        outward = "out" in self._classes
        inward = "in" in self._classes
        self._classes -= set(run.cache)
        if outward:
            self._classes.discard("visible")
            self._classes |= {"transition", "hidden"}
            self._force_hidden()
        elif inward:
            self._force_visible()
            self._classes.discard("hidden")
            self._classes |= {"transition", "visible"}
        callback = run.on_complete
        queued, self._queue = self._queue, []
        if callback is not None:
            callback()
        self.completed.emit()
        for animation, duration, on_complete in queued:
            self.animate(animation, duration, on_complete)

    def _reset(self) -> None:
        """``module.reset``: forget the running animation and its classes."""
        self._queue.clear()
        run, self._run = self._run, None
        if run is not None:
            run.done = True
            run.anim.stop()
            run.anim.deleteLater()
            self._classes -= set(run.cache)
        self._classes.discard(CLASS_ANIMATING)
        self._drop_effect()

    def _force_visible(self) -> None:
        self._w.show()

    def _force_hidden(self) -> None:
        self._w.hide()

    # -- what a test reads -----------------------------------------------------------------
    def values(self) -> tuple[float, Xform]:
        """(opacity, transform) now."""
        return self._opacity, self._xform

    def light(self) -> float:
        """How far ``glow`` lights the ground now, 0..1."""
        return self._light

    def origin(self) -> tuple[float, float]:
        """``transform-origin`` in px of the widget's own box."""
        if self._origin_override is not None:
            return self._origin_override()
        fx, fy = self._run.preset.origin if self._run else (0.5, 0.5)
        return fx * self._w.width(), fy * self._w.height()

    def css_transform(self) -> str:
        return css_matrix(self._xform, float(self._w.width()), float(self._w.height()))

    def mapped_rect(self) -> QRectF:
        """The widget's border box in its parent's coordinates, as
        ``getBoundingClientRect`` reports it under the transform."""
        g = self._w.geometry()
        ox, oy = self.origin()
        a, d, e, f = self._xform.matrix(float(g.width()), float(g.height()))
        x0 = g.x() + ox + (0.0 - ox) * a + e
        x1 = g.x() + ox + (g.width() - ox) * a + e
        y0 = g.y() + oy + (0.0 - oy) * d + f
        y1 = g.y() + oy + (g.height() - oy) * d + f
        return QRectF(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))


class TransitionBox(QWidget):
    """A flat coloured block with a ``Transition`` on it (``self.transition``): what the
    acceptance harness animates, and the smallest example of using the helper."""

    def __init__(self, width: int, height: int, colour: QColor | str = "#2185d0",
                 classes: str = "transition visible", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._colour = QColor(colour)
        self.setFixedSize(width, height)
        self.transition = Transition(self, classes)

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = open_painter(self)
        painter.fillRect(self.rect(), self._colour)
        painter.end()
