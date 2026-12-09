# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Fomantic `.ui.button` (default, primary, basic) — spike implementation.

Minimal on purpose: it exists so the acceptance harness has something to
measure. Every visual value comes from ``fomantic_qt.tokens.TOKENS`` and every
animation from ``TRANSITIONS``; the harness reads both, so a mutation of
either reaches the rendered widget as well as the declared tables.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import (QEasingCurve, QPointF, QRectF, QSize, Qt,
                            QVariantAnimation)
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter,
                           QPainterPath)
from PySide6.QtWidgets import QAbstractButton, QWidget

from fomantic_qt import tokens as _tokens
from fomantic_qt._css import px_unit
from fomantic_qt.config import family

T = _tokens.TOKENS

# CSS easing keywords -> cubic-bezier control points (CSS Easing Level 1).
EASINGS = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
}

# Machine-readable animation table (Tier 3 "declared timing"). Mirrors the CSS
# `transition` list of `.ui.button`. `background` is the shorthand Fomantic
# lists next to `background-color`; in Qt both drive the same fill.
TRANSITIONS: list[dict] = [
    {"property": p, "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0}
    for p in ("opacity", "background-color", "color", "box-shadow", "background")
]


def _px(name: str) -> float:
    v = T[name]
    assert v.endswith("px"), (name, v)
    return float(v[:-2]) * px_unit(v)


def _ms(name: str) -> float:
    """Duration of a token name, or of a literal such as '150ms'."""
    v = T.get(name, name)
    return float(v[:-2]) if v.endswith("ms") else float(v[:-1]) * 1000.0


def colour(value: str) -> QColor:
    """Parse '#rrggbb' or 'rgba(r, g, b, a)' into a QColor."""
    s = value.strip()
    if s.startswith("rgba"):
        r, g, b, a = (p.strip() for p in s[5:-1].split(","))
        c = QColor(int(r), int(g), int(b))
        c.setAlphaF(float(a))
        return c
    return QColor(s)


def easing_curve(name_or_token: str) -> QEasingCurve:
    """QEasingCurve with the exact CSS cubic-bezier control points."""
    keyword = T.get(name_or_token, name_or_token)
    x1, y1, x2, y2 = EASINGS[keyword]
    curve = QEasingCurve(QEasingCurve.Type.BezierSpline)
    curve.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1.0, 1.0))
    return curve


@dataclass
class Shadow:
    """An inset, unblurred box-shadow ring (the only kind the spike paints)."""
    spread: float
    colour: QColor
    inset: bool = True
    x: float = 0.0
    y: float = 0.0
    blur: float = 0.0

    def css(self) -> str:
        c = self.colour
        return (f"{'inset ' if self.inset else ''}{self.x:g}px {self.y:g}px "
                f"{self.blur:g}px {self.spread:g}px "
                f"rgba({c.red()}, {c.green()}, {c.blue()}, {round(c.alphaF(), 4):g})")


@dataclass
class Style:
    """Declared style for one variant x state, in CSS terms."""
    background: QColor
    color: QColor
    shadows: list[Shadow] = field(default_factory=list)
    opacity: float = 1.0
    font_weight: int = 700

    @property
    def padding(self) -> tuple[float, float, float, float]:
        v, h = _px("verticalPadding"), _px("horizontalPadding")
        return (v, h, v, h)


VARIANTS = ("default", "primary", "basic")


def resolve_style(variant: str, state: str, active: bool = False) -> Style:
    """Fomantic's cascade for the spike's variants and states, flattened.

    ``active`` is Fomantic's `.active` class (the selected member of a
    `.ui.buttons` group); only the default variant supports it so far.
    """
    transparent = QColor(0, 0, 0, 0)
    if active and state != "disabled":
        if variant != "default":
            raise ValueError(f"an active {variant} button is not implemented")
        # `.ui.active.button` beats :hover and :focus; pressed, the
        # background stays (`.ui.active.button:active`) and the colour is
        # the down colour (`.ui.button:active, .ui.active.button:active`).
        fg = "downColor" if state == "active" else "activeColor"
        return Style(colour(T["activeBackgroundColor"]), colour(T[fg]),
                     font_weight=_weight("fontWeight"))
    if variant == "default":
        bg = {"default": "backgroundColor", "hover": "hoverBackgroundColor",
              "focus": "focusBackgroundColor", "active": "downBackgroundColor",
              "disabled": "backgroundColor"}[state]
        fg = {"default": "textColor", "hover": "hoverColor", "focus": "focusColor",
              "active": "downColor", "disabled": "textColor"}[state]
        style = Style(colour(T[bg]), colour(T[fg]), font_weight=_weight("fontWeight"))
    elif variant == "primary":
        bg = {"default": "primaryColor", "hover": "primaryColorHover",
              "focus": "primaryColorFocus", "active": "primaryColorDown",
              "disabled": "primaryColor"}[state]
        style = Style(colour(T[bg]), colour(T["primaryTextColor"]),
                      font_weight=_weight("fontWeight"))
    elif variant == "basic":
        bg = {"default": None, "hover": "basicHoverBackground",
              "focus": "basicHoverBackground", "active": "basicDownBackground",
              "disabled": None}[state]
        fg = {"default": "textColor", "hover": "hoveredTextColor",
              "focus": "hoveredTextColor", "active": "pressedTextColor",
              "disabled": "textColor"}[state]
        # Disabled keeps the basic ring: `.ui.disabled.button {box-shadow:none}`
        # and `.ui.basic.button {box-shadow: ...}` have equal specificity and
        # the basic rule comes later in button.css, so it wins.
        ring = {"default": "borderColor", "hover": "selectedBorderColor",
                "focus": "selectedBorderColor", "active": "borderColor",
                "disabled": "borderColor"}[state]
        style = Style(colour(T[bg]) if bg else transparent, colour(T[fg]),
                      font_weight=_weight("basicFontWeight"))
        if state == "active":
            # Fomantic: 0 0 0 1px rgba(0,0,0,.15) inset, 0 1px 4px 0 <border> inset
            style.shadows = [Shadow(_px("basicBorderSize"), colour("rgba(0, 0, 0, 0.15)")),
                             Shadow(0.0, colour(T["borderColor"]), y=1.0, blur=4.0)]
        elif ring:
            style.shadows = [Shadow(_px("basicBorderSize"), colour(T[ring]))]
    else:
        raise ValueError(variant)
    if state == "disabled":
        style.opacity = float(T["disabledOpacity"])
        if variant != "basic":
            style.shadows = []
    return style


def _weight(name: str) -> int:
    return {"bold": 700, "normal": 400}[T[name]]


def _mix(a: QColor, b: QColor, t: float) -> QColor:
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


class _Track:
    """One animated property: current value plus a QVariantAnimation 0..1."""

    def __init__(self, owner: "Button", prop: str, value):
        self.owner, self.prop = owner, prop
        self.start = self.end = self.value = value
        spec = next(t for t in TRANSITIONS if t["property"] == prop)
        self.anim = QVariantAnimation(owner)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(round(_ms(spec["duration"])))
        self.anim.setEasingCurve(easing_curve(spec["easing"]))
        self.anim.valueChanged.connect(self._step)

    def retarget(self, value) -> None:
        if self._equal(value, self.end):
            return
        self.start, self.end = self.value, value
        self.anim.stop()
        self.anim.setCurrentTime(0)
        self.anim.start()

    def _equal(self, a, b) -> bool:
        if isinstance(a, QColor):
            return a.rgba() == b.rgba()
        return a == b

    def _step(self, t) -> None:
        t = float(t)
        if isinstance(self.start, QColor):
            self.value = _mix(self.start, self.end, t)
        else:
            self.value = self.start + (self.end - self.start) * t
        self.owner.update()


class Button(QAbstractButton):
    """`.ui.button` with variant 'default', 'primary' or 'basic'."""

    def __init__(self, text: str = "", variant: str = "default",
                 parent: QWidget | None = None):
        super().__init__(parent)
        if variant not in VARIANTS:
            raise ValueError(variant)
        self.variant = variant
        self.setText(text)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hovered = False
        self.active = False      # Fomantic's `.active` class
        # Rounded corners (top-left, top-right, bottom-right, bottom-left);
        # a `.ui.buttons` member rounds only the group's outer corners.
        self.corners: tuple[bool, bool, bool, bool] = (True, True, True, True)
        font = QFont(family())
        font.setPixelSize(round(_px("medium")))
        # Painting uses unhinted outlines (closest to Chromium's glyph
        # rasterisation); layout uses full-hinted metrics, see _layout_font().
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        self.setFont(font)
        s = resolve_style(variant, self.state())
        self._bg = _Track(self, "background-color", s.background)
        self._fg = _Track(self, "color", s.color)
        self._ring = _Track(self, "box-shadow",
                            s.shadows[0].colour if s.shadows else QColor(0, 0, 0, 0))
        self._opacity = _Track(self, "opacity", s.opacity)
        self.pressed.connect(self._restyle)
        self.released.connect(self._restyle)

    # -- state ------------------------------------------------------------
    def state(self) -> str:
        if not self.isEnabled():
            return "disabled"
        if self.isDown():
            return "active"
        if self.hasFocus():
            return "focus"
        if self._hovered:
            return "hover"
        return "default"

    def style_now(self) -> Style:
        """Declared style for the current state (what Tier 2 compares)."""
        return resolve_style(self.variant, self.state(), self.active)

    def set_active(self, active: bool) -> None:
        self.active = bool(active)
        self._restyle()

    def set_corners(self, corners: tuple[bool, bool, bool, bool]) -> None:
        self.corners = tuple(bool(c) for c in corners)
        self.update()

    def corner_radius(self, corner: int) -> float:
        """Declared radius of one corner (0 tl, 1 tr, 2 br, 3 bl)."""
        return _px("borderRadius") if self.corners[corner] else 0.0

    def tracks(self) -> list[_Track]:
        return [self._bg, self._fg, self._ring, self._opacity]

    def _restyle(self) -> None:
        s = self.style_now()
        self._bg.retarget(s.background)
        self._fg.retarget(s.color)
        self._ring.retarget(s.shadows[0].colour if s.shadows else QColor(0, 0, 0, 0))
        self._opacity.retarget(s.opacity)
        f = self.font()
        if f.weight() != s.font_weight:
            f.setWeight(QFont.Weight(s.font_weight))
            self.setFont(f)
            self.updateGeometry()
        self.update()

    # -- events -----------------------------------------------------------
    def enterEvent(self, event) -> None:
        self._hovered = True
        self._restyle()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._restyle()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self._restyle()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self._restyle()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == event.Type.EnabledChange:
            self._restyle()

    def keyPressEvent(self, event) -> None:
        # An HTML <button> activates on Enter (keydown) as well as Space
        # (keyup); QAbstractButton only handles Space.
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)

    # -- geometry ---------------------------------------------------------
    def _text_font(self) -> QFont:
        f = QFont(self.font())
        f.setWeight(QFont.Weight(self.style_now().font_weight))
        return f

    def _layout_font(self) -> QFont:
        # Headless Chromium on Linux lays text out with integer glyph
        # advances; FreeType full hinting reproduces them exactly (measured on
        # 7 strings, see docs/spike-report.md), while unhinted fractional
        # advances drift by up to 4.5px on a 10-glyph string.
        f = self._text_font()
        f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
        return f

    def sizeHint(self) -> QSize:
        s = self.style_now()
        top, right, bottom, left = s.padding
        fm = QFontMetricsF(self._layout_font())
        w = left + fm.horizontalAdvance(self.text()) + right
        h = top + _px("lineHeight") + bottom
        return QSize(round(w), round(h))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- painting ---------------------------------------------------------
    def paintEvent(self, event) -> None:
        s = self.style_now()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(self._opacity.value)
        r = QRectF(self.rect())
        radius = _px("borderRadius")
        outer = rounded_path(r, [self.corner_radius(i) for i in range(4)])
        p.fillPath(outer, self._bg.value)

        # Inset shadows, last listed painted first (CSS paints the first on
        # top). The first one's colour is animated.
        for i in reversed(range(len(s.shadows))):
            sh = s.shadows[i]
            if sh.blur > 0:
                p.save()
                p.setClipPath(outer)
                p.drawImage(0, 0, _inset_shadow(self.width(), self.height(), radius, sh))
                p.restore()
                continue
            if sh.spread <= 0:
                continue
            c = self._ring.value if i == 0 else sh.colour
            inner = QPainterPath()
            inner.addRoundedRect(r.adjusted(sh.spread, sh.spread, -sh.spread, -sh.spread),
                                 max(radius - sh.spread, 0), max(radius - sh.spread, 0))
            p.fillPath(outer.subtracted(inner), c)

        top, right, bottom, left = s.padding
        text_rect = QRectF(left, top, r.width() - left - right, _px("lineHeight"))
        p.setFont(self._text_font())
        p.setPen(self._fg.value)
        p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


def rounded_path(r: QRectF, radii: list[float]) -> QPainterPath:
    """A rectangle with per-corner radii (top-left, top-right, bottom-right,
    bottom-left). Equal radii give exactly ``addRoundedRect``'s path."""
    path = QPainterPath()
    if len(set(radii)) == 1:
        path.addRoundedRect(r, radii[0], radii[0])
        return path
    tl, tr, br, bl = radii
    path.moveTo(r.left() + tl, r.top())
    path.lineTo(r.right() - tr, r.top())
    if tr:
        path.arcTo(QRectF(r.right() - 2 * tr, r.top(), 2 * tr, 2 * tr), 90, -90)
    path.lineTo(r.right(), r.bottom() - br)
    if br:
        path.arcTo(QRectF(r.right() - 2 * br, r.bottom() - 2 * br, 2 * br, 2 * br), 0, -90)
    path.lineTo(r.left() + bl, r.bottom())
    if bl:
        path.arcTo(QRectF(r.left(), r.bottom() - 2 * bl, 2 * bl, 2 * bl), 270, -90)
    path.lineTo(r.left(), r.top() + tl)
    if tl:
        path.arcTo(QRectF(r.left(), r.top(), 2 * tl, 2 * tl), 180, -90)
    path.closeSubpath()
    return path


_SHADOW_CACHE: dict[tuple, QImage] = {}


def _inset_shadow(w: int, h: int, radius: float, sh: Shadow) -> QImage:
    """Blurred inset box-shadow, per CSS Backgrounds 3: the area outside the
    offset, spread-shrunk padding box, Gaussian-blurred with sigma = blur / 2.

    Spike note: uses numpy for the blur; a shipped version would want a
    dependency-free blur (or a cached nine-patch).
    """
    key = (w, h, radius, sh.css())
    if key in _SHADOW_CACHE:
        return _SHADOW_CACHE[key]
    import numpy as np

    sigma = sh.blur / 2.0
    pad = int(math.ceil(3 * sigma + abs(sh.x) + abs(sh.y))) + 1
    W, H = w + 2 * pad, h + 2 * pad
    mask = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    mask.fill(QColor(255, 255, 255, 255))
    mp = QPainter(mask)
    mp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    mp.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    hole = QRectF(pad + sh.x + sh.spread, pad + sh.y + sh.spread,
                  w - 2 * sh.spread, h - 2 * sh.spread)
    r = max(radius - sh.spread, 0.0)
    path = QPainterPath()
    path.addRoundedRect(hole, r, r)
    mp.fillPath(path, QColor(0, 0, 0, 255))
    mp.end()
    a = np.frombuffer(bytes(mask.constBits()), dtype=np.uint8).reshape(H, mask.bytesPerLine() // 4, 4)
    alpha = a[:, :W, 3].astype(np.float64) / 255.0
    if sigma > 0:
        k = int(math.ceil(3 * sigma))
        xs = np.arange(-k, k + 1)
        g = np.exp(-(xs ** 2) / (2 * sigma ** 2))
        g /= g.sum()
        alpha = np.pad(alpha, k, mode="edge")
        alpha = np.apply_along_axis(lambda v: np.convolve(v, g, mode="valid"), 1, alpha)
        alpha = np.apply_along_axis(lambda v: np.convolve(v, g, mode="valid"), 0, alpha)
    alpha = alpha[pad:pad + h, pad:pad + w] * sh.colour.alphaF()
    rgba = np.empty((h, w, 4), dtype=np.uint8)  # premultiplied BGRA (little endian ARGB32)
    rgba[..., 0] = np.round(sh.colour.blue() * alpha)
    rgba[..., 1] = np.round(sh.colour.green() * alpha)
    rgba[..., 2] = np.round(sh.colour.red() * alpha)
    rgba[..., 3] = np.round(255 * alpha)
    img = QImage(rgba.tobytes(), w, h, 4 * w, QImage.Format.Format_ARGB32_Premultiplied).copy()
    _SHADOW_CACHE[key] = img
    return img


def declared_transitions(button: Button) -> list[dict]:
    """Read the timing back from the live QVariantAnimations (Tier 3)."""
    by_prop = {t.prop: t for t in button.tracks()}
    out = []
    for spec in TRANSITIONS:
        prop = spec["property"]
        track = by_prop.get("background-color" if prop == "background" else prop)
        curve = track.anim.easingCurve()
        pts = curve.toCubicSpline()
        bez = (pts[0].x(), pts[0].y(), pts[1].x(), pts[1].y()) if len(pts) >= 2 else None
        out.append({"property": prop, "duration_ms": float(track.anim.duration()),
                    "delay_ms": spec["delay_ms"],
                    "easing_type": curve.type().name, "bezier": bez})
    return out


__all__ = ["Button", "TRANSITIONS", "declared_transitions", "resolve_style"]
