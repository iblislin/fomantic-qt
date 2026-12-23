# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""CSS value helpers shared by the components (not the button spike, which
keeps its own copies): colour parsing and printing, lengths, durations,
easings and the transition track that animates one value."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QEasingCurve, QObject, QPointF
from PySide6.QtGui import QColor

from fomantic_qt._alive import animation, guard
from fomantic_qt.config import css_px

# CSS easing keywords -> cubic-bezier control points (CSS Easing Level 1).
EASINGS = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
}

TRANSPARENT = "rgba(0, 0, 0, 0)"


def colour(value: str) -> QColor:
    """'#rgb', '#rrggbb', 'rgb(...)' or 'rgba(...)' -> QColor (a new one: the caller may change
    it)."""
    return QColor(_parsed_colour(value))


@lru_cache(maxsize=1024)
def _parsed_colour(value: str) -> QColor:
    """The parsed value, remembered: the text alone decides it. Never handed out itself."""
    s = value.strip()
    if s.startswith("rgb"):
        parts = [p.strip() for p in s[s.index("(") + 1:-1].split(",")]
        c = QColor(int(parts[0]), int(parts[1]), int(parts[2]))
        if len(parts) > 3:
            c.setAlphaF(float(parts[3]))
        return c
    c = QColor(s)
    if not c.isValid():
        raise ValueError(f"not a colour: {value!r}")
    return c


def css_colour(c: QColor) -> str:
    """QColor -> 'rgba(r, g, b, a)' (what the harness compares)."""
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {round(c.alphaF(), 4):g})"


class CssPx(str):
    """A token value Fomantic writes in CSS ``px``: a 1 px border, a box-shadow's offsets, a
    fixed width or breakpoint.

    A browser does not change such a length with the root font size, so ``px`` (and every
    module's own length parser, through ``px_unit``) returns it unscaled. Every other
    ``<n>px`` token value is an em or rem length resolved at the 14-px design and follows the
    configured root. Which tokens are px is what lessc reports for the Fomantic variable
    (tests/test_px_lengths.py holds each table to it); ``mark_px`` applies it.

    Stripping, slicing and splitting keep the mark, so a parser that takes a compound value
    (a box-shadow list, a border shorthand) apart still sees it on every piece.
    """

    def strip(self, *a):
        return CssPx(str.strip(self, *a))

    def lstrip(self, *a):
        return CssPx(str.lstrip(self, *a))

    def rstrip(self, *a):
        return CssPx(str.rstrip(self, *a))

    def removesuffix(self, s):
        return CssPx(str.removesuffix(self, s))

    def removeprefix(self, s):
        return CssPx(str.removeprefix(self, s))

    def replace(self, *a):
        return CssPx(str.replace(self, *a))

    def lower(self):
        return CssPx(str.lower(self))

    def __getitem__(self, key):
        return CssPx(str.__getitem__(self, key))

    def __add__(self, other):
        return CssPx(str.__add__(self, other))

    def __radd__(self, other):
        return CssPx(str.__add__(other, self))

    def split(self, *a, **k):
        return [CssPx(s) for s in str.split(self, *a, **k)]

    def rsplit(self, *a, **k):
        return [CssPx(s) for s in str.rsplit(self, *a, **k)]

    def partition(self, sep):
        return tuple(CssPx(s) for s in str.partition(self, sep))

    def rpartition(self, sep):
        return tuple(CssPx(s) for s in str.rpartition(self, sep))


def mark_px(table: dict, *names: str) -> None:
    """Mark the token values ``names`` of ``table`` as written in CSS px (see ``CssPx``)."""
    for n in names:
        table[n] = CssPx(table[n])


def px_unit(value: str) -> float:
    """What one `px` of ``value`` is at the configured root: 1 for a CSS px token
    (``CssPx``), the root's scale for an em/rem length resolved to design px."""
    return 1.0 if isinstance(value, CssPx) else css_px(1.0)


def px(value: str) -> float:
    """'<n>px' (a token value) -> px at the configured root em: n itself for a length
    Fomantic writes in px (``CssPx``), else n of the 14-px design scaled by the root (n
    itself at the default)."""
    v = value.strip()
    if not v.endswith("px"):
        raise ValueError(f"not a px length: {value!r}")
    return float(v[:-2]) * px_unit(value)


def ms(value: str) -> float:
    """'<n>ms' or '<n>s' -> milliseconds."""
    v = value.strip()
    return float(v[:-2]) if v.endswith("ms") else float(v[:-1]) * 1000.0


def fmt_px(v: float) -> str:
    return f"{round(v, 4):g}px"


def easing_curve(keyword: str) -> QEasingCurve:
    """QEasingCurve with the exact CSS cubic-bezier control points."""
    x1, y1, x2, y2 = EASINGS[keyword]
    curve = QEasingCurve(QEasingCurve.Type.BezierSpline)
    curve.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1.0, 1.0))
    return curve


def bezier_of(curve: QEasingCurve) -> tuple[float, float, float, float] | None:
    pts = curve.toCubicSpline()
    return (pts[0].x(), pts[0].y(), pts[1].x(), pts[1].y()) if len(pts) >= 2 else None


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """Interpolate in premultiplied sRGB, as CSS transitions do."""
    aa, ba = a.alphaF(), b.alphaF()
    alpha = aa + (ba - aa) * t
    if alpha <= 0:
        return QColor(0, 0, 0, 0)
    chans = []
    for ca, cb in ((a.redF(), b.redF()), (a.greenF(), b.greenF()), (a.blueF(), b.blueF())):
        pa, pb = ca * aa, cb * ba
        chans.append((pa + (pb - pa) * t) / alpha)
    c = QColor()
    c.setRgbF(*(min(max(v, 0.0), 1.0) for v in chans), alpha)
    return c


class Track:
    """One transitioned value: its current value plus a 0..1 QVariantAnimation.

    ``retarget`` starts a transition from the current value, as a CSS
    transition does when the computed value changes mid-flight.
    """

    def __init__(self, owner: QObject, prop: str, value, duration_ms: float, easing: str,
                 on_change):
        self.prop, self.on_change = prop, on_change
        self.start = self.end = self.value = value
        self.anim = animation(owner)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(round(duration_ms))
        self.anim.setEasingCurve(easing_curve(easing))
        self.anim.valueChanged.connect(guard(owner, self._step))

    def retarget(self, value) -> None:
        if self._equal(value, self.end):
            return
        self.start, self.end = self.value, value
        self.anim.stop()
        self.anim.setCurrentTime(0)
        self.anim.start()

    @staticmethod
    def _equal(a, b) -> bool:
        if isinstance(a, QColor):
            return a.rgba() == b.rgba()
        return a == b

    def _step(self, t) -> None:
        t = float(t)
        if isinstance(self.start, QColor):
            self.value = mix(self.start, self.end, t)
        else:
            self.value = self.start + (self.end - self.start) * t
        self.on_change()
