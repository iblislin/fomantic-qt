# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""How long each animation of the library runs, and on which curve.

``NAMES`` has every animation: ``<component>.<animation>`` -> its kind. A component asks
``timing(name, duration, easing)`` with Fomantic's own values, read from its tables, and gets a
``Timing`` with what ``configure()`` made of them. The first of these that has an answer wins:

1. ``animations={"modal.box": ...}``: this animation;
2. ``animations={"modal": ...}``: its component;
3. ``variables={"menu.defaultEasing": ...}``: a theme variable that the application set (``Chosen``);
4. ``easing=...``: the default curve of the application;
5. Fomantic's value. With nothing configured this is always the answer.

Steps 2 and 4 are only for the kind ``MOTION``. An ``ENDLESS`` one is linear in Fomantic: another
curve would make a turn that never ends stop and start once in each round. An ``OWN`` one has a curve
that is the effect itself (a ``drop`` that overshoots). Both change only when named themselves.

No other module makes or sets a curve or a duration: ``Timing.apply`` and ``Timing.clock`` do.
tests/test_timing_scan.py finds one that does, and an animation that has no name here.
"""

from __future__ import annotations

import re
from functools import lru_cache

from PySide6.QtCore import QEasingCurve, QPointF, QVariantAnimation

from fomantic_qt import config

MOTION, ENDLESS, OWN = "motion", "endless", "own"

_MOTIONS = {
    "accordion": ("slide", "fade", "chevron", "color", "background"),
    "button": ("background-color", "color", "box-shadow", "opacity"),
    "card": ("lift", "header"),
    "checkbox": ("color", "border", "toggle"),
    "comment": ("actions",),
    "dimmer": ("fade",),
    "dropdown": ("box-shadow", "caret", "clear", "menu"),
    "feed": ("like",),
    "flyout": ("panel",),
    "form": ("color", "border-color", "prompt"),
    "icon": ("opacity",),
    "input": ("border-color", "box-shadow", "color", "icon", "seam"),
    "item": ("header",),
    "label": ("background",),
    "list": ("color", "padding-left", "background-color"),
    "menu": ("background", "color", "glide", "mark"),
    "message": ("opacity", "color", "background", "box-shadow", "close", "fade"),
    "modal": ("dimmer", "box"),
    "nag": ("slide", "close"),
    "popup": ("scale",),
    "progress": ("width", "background-color", "sheen", "runner"),
    "rating": ("icon",),
    "reveal": ("content",),
    "search": ("border-color", "icon", "results"),
    "shape": ("flip",),
    "sidebar": ("panel",),
    "slider": ("thumb",),
    "step": ("background-color", "color", "opacity", "box-shadow"),
    "table": ("header-background", "header-color", "row-background", "row-color", "slide", "fade",
              "chevron"),
    "toast": ("in", "out", "collapse", "close"),
    "transition": ("presets", "fly"),
    "underline_link": ("line",),
}
NAMES: dict[str, str] = {
    **{f"{component}.{name}": MOTION for component, names in _MOTIONS.items() for name in names},
    **dict.fromkeys(("button.loading", "emoji.loading", "form_ui.loading", "icon.loading",
                     "loader.turn", "placeholder.shimmer", "search.loading",
                     "striped_progress.stripes"), ENDLESS),
    **dict.fromkeys(("reveal.move", "table.glow", "transition.drop", "transition.glow"), OWN),
}
# Times in which nothing moves. They are no animations for ``configure()``.
WAITS = ("toast.wait",)

# CSS easing keywords -> cubic-bezier control points (CSS Easing Level 1).
EASINGS = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
}
# Curves with no exact cubic-bezier: jQuery's, and the straight line itself (the bezier of `linear`
# is up to 1.3e-04 off it). Only for the tables of this library, not for ``configure()``.
QT_CURVES = {
    "easeOutQuad": QEasingCurve.Type.OutQuad,
    "easeOutCubic": QEasingCurve.Type.OutCubic,
    "straight": QEasingCurve.Type.Linear,
}
_NUMBER = r"\s*[+-]?(?:\d+\.?\d*|\.\d+)\s*"
_BEZIER = re.compile(rf"cubic-bezier\(({_NUMBER}),({_NUMBER}),({_NUMBER}),({_NUMBER})\)")
_DURATION = re.compile(r"((?:\d+\.?\d*|\.\d+))(ms|s)")


class Chosen(str):
    """An easing or a duration that the application set with ``configure(variables=...)``: its
    default curve does not replace it."""


def ms(value: str) -> float:
    """'<n>ms' or '<n>s' -> milliseconds."""
    v = value.strip()
    return float(v[:-2]) if v.endswith("ms") else float(v[:-1]) * 1000.0


def is_duration(value: str) -> bool:
    return bool(_DURATION.fullmatch(value))


def is_easing(value: str) -> bool:
    """Whether ``value`` is a CSS easing that this library has: a keyword of ``EASINGS`` or a
    `cubic-bezier(x1, y1, x2, y2)` with x1 and x2 in 0..1."""
    if value in EASINGS:
        return True
    found = _BEZIER.fullmatch(value)
    return bool(found) and all(0.0 <= float(found[i]) <= 1.0 for i in (1, 3))


@lru_cache(maxsize=256)
def bezier(easing: str) -> tuple[float, float, float, float]:
    """The control points of a CSS easing."""
    if easing in EASINGS:
        return EASINGS[easing]
    if not is_easing(easing):
        raise ValueError(f"not a CSS easing: {easing!r}")
    return tuple(float(n) for n in _BEZIER.fullmatch(easing).groups())


def easing_curve(easing: str) -> QEasingCurve:
    """The curve of a CSS easing, with its exact control points, or one of ``QT_CURVES``."""
    if easing in QT_CURVES:
        return QEasingCurve(QT_CURVES[easing])
    x1, y1, x2, y2 = bezier(easing)
    curve = QEasingCurve(QEasingCurve.Type.BezierSpline)
    curve.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1.0, 1.0))
    return curve


def bezier_of(curve: QEasingCurve) -> tuple[float, float, float, float] | None:
    pts = curve.toCubicSpline()
    return (pts[0].x(), pts[0].y(), pts[1].x(), pts[1].y()) if len(pts) >= 2 else None


class CubicBezier:
    """CSS ``cubic-bezier(x1, y1, x2, y2)``, solved to double precision.

    QEasingCurve's BezierSpline is not used for the keyframe animations: measured against a
    bisection solver, its value is off by 1.8e-05 for ``ease`` and 1.2e-03 for the
    overshooting ``drop`` curve, and a ``fly`` keyframe spans 1500 px."""

    def __init__(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2

    @staticmethod
    def _at(t: float, p1: float, p2: float) -> float:
        u = 1.0 - t
        return 3.0 * u * u * t * p1 + 3.0 * u * t * t * p2 + t * t * t

    def _slope(self, t: float) -> float:
        u = 1.0 - t
        return (3.0 * u * u * self.x1 + 6.0 * u * t * (self.x2 - self.x1)
                + 3.0 * t * t * (1.0 - self.x2))

    def __call__(self, x: float) -> float:
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        t = x
        for _ in range(8):                       # Newton
            err = self._at(t, self.x1, self.x2) - x
            if abs(err) < 1e-12:
                return self._at(t, self.y1, self.y2)
            slope = self._slope(t)
            if abs(slope) < 1e-9:
                break
            t -= err / slope
        lo, hi = 0.0, 1.0                        # bisection (x(t) is monotonic for CSS)
        t = x
        for _ in range(80):
            if self._at(t, self.x1, self.x2) < x:
                lo = t
            else:
                hi = t
            t = (lo + hi) / 2.0
        return self._at(t, self.y1, self.y2)


class Timing:
    """The duration (``ms``) and the easing of one animation. Do not change one: it is shared."""

    def __init__(self, name: str, duration: float, easing: str):
        self.name, self.ms, self.easing = name, duration, easing
        self.curve = easing_curve(easing)       # (to read: Qt copies it into an animation)

    def __eq__(self, other) -> bool:
        return isinstance(other, Timing) and (self.name, self.ms, self.easing) == (
            other.name, other.ms, other.easing)

    def __hash__(self) -> int:
        return hash((self.name, self.ms, self.easing))

    def solver(self) -> CubicBezier:
        """The curve to double precision, for a step function that applies it itself."""
        return CubicBezier(*bezier(self.easing))

    def apply(self, animation: QVariantAnimation) -> None:
        """Give ``animation`` the duration and the curve."""
        animation.setDuration(round(self.ms))
        animation.setEasingCurve(self.curve)

    def clock(self, animation: QVariantAnimation, share: float | None = None) -> None:
        """Give ``animation`` the duration only, and a straight line: its step function applies the
        curve, which must not come in twice. ``share`` is the part of the duration that a reversed
        transition has left (1 ms at least)."""
        animation.setDuration(round(self.ms) if share is None else max(1, round(self.ms * share)))
        animation.setEasingCurve(easing_curve("straight"))


def timing(name: str, duration: float, easing: str, given: bool = False) -> Timing:
    """The timing of the animation ``name``, whose own values are ``duration`` (ms) and ``easing``.
    ``given``: the caller of the widget asked for this duration, so ``configure()`` does not
    change it."""
    config.freeze()
    if name not in WAITS:
        motion, animations = NAMES[name] == MOTION, config.animations()
        for key in (name, name.partition(".")[0]) if animations and motion else (name,):
            own_duration, own_easing = animations.get(key, (None, None))
            if own_duration is not None and not given:
                duration, given = own_duration, True
            if own_easing is not None and type(easing) is not _Named:
                easing = _Named(own_easing)
        if motion and config.easing() is not None and not isinstance(easing, (Chosen, _Named)):
            easing = config.easing()
    return _timing(name, duration, str(easing))


class _Named(str):
    """An easing that ``configure(animations=...)`` gives: nothing replaces it."""


# (The configuration is no part of an answer that is kept: an application's tests can put it back.)
@lru_cache(maxsize=1024)
def _timing(name: str, duration: float, easing: str) -> Timing:
    return Timing(name, duration, easing)


def parse_animation(name: str, value: str) -> tuple[float | None, str | None]:
    """An entry of ``configure(animations=...)``: '300ms', 'ease' or '300ms ease' -> (ms, easing).

    A duration under 1 ms is refused. An animation of 0 ms has one value only, its end, so a track
    that starts again would not get its new value; and an endless one has no round."""
    if name not in NAMES:
        if "." in name or not any(n.startswith(f"{name}.") for n in NAMES):
            raise ValueError(f"unknown animation {name!r}")
        if name not in _MOTIONS:
            names = [n for n in NAMES if n.startswith(f"{name}.")]
            raise ValueError(f"name the animation of {name!r} itself: {', '.join(names)}")
    if not isinstance(value, str):
        raise TypeError(f"the value of {name!r} must be a string, got {value!r}")
    duration = easing = None
    for part in re.findall(r"[^\s(]+(?:\([^)]*\))?", value):
        if duration is None and is_duration(part):
            duration = ms(part)
        elif easing is None and is_easing(part):
            easing = part
        else:
            duration = easing = None
            break
    if duration is None and easing is None:
        raise ValueError(f"the value of {name!r} must be a duration, an easing or both, like "
                         f"'300ms ease', got {value!r}")
    if duration is not None and duration < 1.0:
        raise ValueError(f"the duration of {name!r} must be 1ms or more, got {value!r}")
    return duration, easing
