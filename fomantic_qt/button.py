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
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter,
                           QPainterPath, QPolygonF, QTransform)
from PySide6.QtWidgets import QAbstractButton, QWidget

from fomantic_qt import icon as _icon
from fomantic_qt import tokens as _tokens
from fomantic_qt._css import px_unit
from fomantic_qt._snap import snap_edge
from fomantic_qt.config import family

T = _tokens.TOKENS

# More of the button's LESS scope (site.variables then button.variables), for the `loading`
# state and the icon buttons; same value forms as ``tokens.TOKENS``. Kept apart so the plain
# button's table (and the components that read it whole) stays as it was.
EXTRA_TOKENS: dict[str, str] = {
    # Icon (`.ui.button > .icon`)
    "iconDistance": "6px",                # @relative6px: margin of an inline icon (half of it
                                          # is the negative margin on the other side)
    "iconOpacity": "0.8",
    "iconButtonOpacity": "0.9",           # `.ui.icon.button > .icon`
    # Labeled icon (`.ui.labeled.icon.button`)
    "labeledIconWidth": "36px",           # 1em + 2 x @verticalPadding
    "labeledIconBackgroundColor": "rgba(0, 0, 0, 0.05)",
    "labeledIconPadding": "57px",         # @horizontalPadding + @labeledIconWidth
    # Loading (`.ui.loading.button`)
    "loaderSize": "18px",                 # @relativeBig = 1.28571429em
    "loaderLineWidth": "2.8px",           # 0.2em
    "loaderSpeed": "600ms",
    "invertedLoaderFillColor": "rgba(0, 0, 0, 0.15)",     # the ring
    "invertedLoaderLineColor": "#ffffff",                 # the arc
    "loaderFillColor": "rgba(0, 0, 0, 0.1)",              # a basic button's ring
}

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


def _ex(name: str) -> float:
    """A length of ``EXTRA_TOKENS`` in px."""
    v = EXTRA_TOKENS[name]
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

    def jump(self, value) -> None:
        """Take ``value`` at once (a transition of 0 s), cancelling one in flight."""
        self.anim.stop()
        self.start = self.end = self.value = value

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


ICON_SIDES = ("left", "right")
LABEL_OVERLAP_PX = 1      # `.ui.labeled.button > .label { margin: 0 0 0 -1px }`
ARC_SPAN_DEGREES = 90.0   # the arc is the top border's sector, between the box's diagonals


@dataclass
class _Layout:
    """Where a button's content sits, in widget coordinates (px)."""
    width: float                 # the border box at its natural size
    height: float
    text_x: float                # the text's left edge
    icon: QRectF | None          # the `.icon` element's box


class Button(QAbstractButton):
    """`.ui.button` with variant 'default', 'primary' or 'basic'.

    ``icon`` names a Fomantic icon (a key of ``icon.PHOSPHOR``) and gives the button one of
    button.css's three icon forms: with no text, a `ui icon button`; with text and
    ``labeled=True``, a `ui labeled icon button` (a 2.57em square at the edge, tinted); with
    text only, an inline icon before the text. ``icon_side`` ("left" or "right") picks the
    side (`right labeled`, `right icon`).

    ``set_loading(True)`` is the `loading` state: the text and icon go transparent and a ring
    with a quarter arc turning once every 0.6 s takes their place. Like Fomantic's it neither
    disables nor resizes the button, and colours change at once (`transition: all 0s`).
    """

    def __init__(self, text: str = "", variant: str = "default",
                 parent: QWidget | None = None, *, icon: str | None = None,
                 labeled: bool = False, icon_side: str = "left"):
        super().__init__(parent)
        if variant not in VARIANTS:
            raise ValueError(variant)
        if icon is not None and icon not in _icon.PHOSPHOR:
            raise ValueError(f"no Phosphor glyph mapped for icon {icon!r}")
        if labeled and icon is None:
            raise ValueError("a labeled button needs an icon")
        if icon_side not in ICON_SIDES:
            raise ValueError(f"icon_side must be one of {ICON_SIDES}, not {icon_side!r}")
        self.variant = variant
        self._icon_name = icon
        self._labeled = bool(labeled and text)
        self._icon_side = icon_side
        self._loading = False
        self._spinner: QVariantAnimation | None = None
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
        ring = s.shadows[0].colour if s.shadows else QColor(0, 0, 0, 0)
        if self._loading:
            # `.ui.loading.button { transition: all 0s linear, opacity 0.1s ease }`
            for track, value in ((self._bg, s.background), (self._fg, s.color),
                                 (self._ring, ring)):
                track.jump(value)
        else:
            self._bg.retarget(s.background)
            self._fg.retarget(s.color)
            self._ring.retarget(ring)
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

    def _text_width(self) -> float:
        return QFontMetricsF(self._layout_font()).horizontalAdvance(self.text())

    def padding(self) -> tuple[float, float, float, float]:
        """The padding (top, right, bottom, left): an icon-only button takes .78571429em all
        round (`.ui.icon.button`), a labeled icon button 4.07142857em on the icon's side
        (`!important`)."""
        top, right, bottom, left = self.style_now().padding
        if self._icon_name is not None and not self.text():
            return (top, top, top, top)
        if self._labeled:
            big = _ex("labeledIconPadding")
            return (top, right, bottom, big) if self._icon_side == "left" else \
                (top, big, bottom, left)
        return (top, right, bottom, left)

    def _layout(self) -> _Layout:
        """The border box and the content's places at the button's natural width."""
        top, right, bottom, left = self.padding()
        tw = self._text_width()
        h = top + _px("lineHeight") + bottom
        if self._icon_name is None:
            return _Layout(left + tw + right, h, left, None)
        em, line = _px("medium"), _px("lineHeight")
        iw = _icon.width_em() * em                  # i.icon { width: 1.18em }
        if not self.text():
            # `.ui.icon.button`: padding .78571429em all round, a 1em tall icon, no margins
            return _Layout(2 * top + iw, h, top + iw, QRectF(top, top, iw, line))
        if self._labeled:
            lw, pad = _ex("labeledIconWidth"), _ex("labeledIconPadding")
            if self._icon_side == "left":
                return _Layout(pad + tw + right, h, pad, QRectF(0, 0, lw, h))
            w = left + tw + pad
            return _Layout(w, h, left, QRectF(w - lw, 0, lw, h))
        gap = _ex("iconDistance")                   # margin 0 .42857143em 0 -.21428571em
        if self._icon_side == "left":
            x = left - gap / 2
            text_x = x + iw + gap
            return _Layout(text_x + tw + right, h, text_x, QRectF(x, top, iw, line))
        x = left + tw + gap                         # `.right.icon`: margin 0 -.2142em 0 .4285em
        return _Layout(x + iw - gap / 2 + right, h, left, QRectF(x, top, iw, line))

    def _fitted(self) -> _Layout:
        """The layout in the widget as it is: inline content (and the text of a labeled icon
        button) is centred in a box wider than its natural width, as `text-align: center`
        centres it; the labeled icon itself stays at its edge."""
        lay = self._layout()
        # (a widget is whole pixels: up to a pixel wider than the box is just its rounding)
        extra = max(0.0, self.width() - math.ceil(lay.width)) / 2
        if not extra:
            return lay
        icon = lay.icon
        if icon is not None and not (self._labeled and self.text()):
            icon = icon.translated(extra, 0)
        elif icon is not None and self._icon_side == "right":
            icon = QRectF(self.width() - icon.width(), icon.y(), icon.width(), icon.height())
        return _Layout(lay.width, lay.height, lay.text_x + extra, icon)

    def box_size(self) -> tuple[float, float]:
        """The border box at its natural size (what sizeHint rounds)."""
        lay = self._layout()
        return lay.width, lay.height

    def sizeHint(self) -> QSize:
        w, h = self.box_size()
        return QSize(round(w), round(h))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- icon -------------------------------------------------------------
    def icon_rect(self) -> QRectF | None:
        """The `.icon` element's box in widget coordinates, or None without an icon."""
        return self._fitted().icon

    def text_x(self) -> float:
        return self._fitted().text_x

    def icon_opacity(self) -> float:
        """`.ui.icon.button > .icon` is 0.9, and a `labeled icon` button is an `icon` button
        too; an inline icon is 0.8 (hover and focus do not change it: `.ui.button >
        .icon:not(.button)` comes later than `:hover .icon`)."""
        key = ("iconButtonOpacity" if self._icon_name and (self._labeled or not self.text())
               else "iconOpacity")
        return float(EXTRA_TOKENS[key])

    def icon_background(self) -> QColor:
        """The tint behind a labeled icon (transparent while loading: `.loading .icon`)."""
        if not (self._labeled and self.text()) or self._loading:
            return QColor(0, 0, 0, 0)
        return colour(EXTRA_TOKENS["labeledIconBackgroundColor"])

    # -- loading ----------------------------------------------------------
    def is_loading(self) -> bool:
        return self._loading

    def set_loading(self, loading: bool) -> None:
        """Enter or leave `.loading`. The spinner turns only while it is on."""
        loading = bool(loading)
        if loading == self._loading:
            return
        self._loading = loading
        if loading:
            if self._spinner is None:
                self._spinner = QVariantAnimation(self)
                self._spinner.setStartValue(0.0)
                self._spinner.setEndValue(1.0)
                self._spinner.setLoopCount(-1)
                self._spinner.setDuration(self.spinner_duration_ms())
                # `animation: loader ... linear`
                self._spinner.setEasingCurve(QEasingCurve(QEasingCurve.Type.Linear))
                self._spinner.valueChanged.connect(lambda _v: self.update())
            self._spinner.start()
        elif self._spinner is not None:
            self._spinner.stop()
        self._restyle()
        self.update()

    def spinner_duration_ms(self) -> int:
        return round(float(EXTRA_TOKENS["loaderSpeed"][:-2]))

    def spinner_animation(self) -> QVariantAnimation | None:
        return self._spinner

    def animations_running(self) -> int:
        return int(self._spinner is not None
                   and self._spinner.state() == QVariantAnimation.State.Running)

    def spinner_jump(self, turn: float) -> None:
        """Hold the arc at ``turn`` (0..1 of a turn): for a static capture."""
        if self._spinner is not None:
            self._spinner.pause()
            self._spinner.setCurrentTime(round(turn * self._spinner.duration()))

    def spinner_turn(self) -> float:
        if self._spinner is None:
            return 0.0
        v = self._spinner.currentValue()
        return float(v) if v is not None else 0.0

    def spinner_rotation(self) -> float:
        """The arc's rotation in degrees (`@keyframes loader`: linear, clockwise)."""
        return 360.0 * self.spinner_turn()

    def loading_colours(self) -> tuple[QColor, QColor]:
        """(the ring's colour, the arc's). A basic button's ring is fainter
        (`.ui.basic.loading.button:not(.inverted)::before`). Its arc stays white, though button.css
        asks for #767676 (`::after`): loader.css's `.ui.ui.ui.ui.loading:not(.usual)::after {
        border-color: currentColor }` is more specific, and the reference page has loader.css (as
        the full semantic.css does), where the arc's keyframes come from."""
        ring = "loaderFillColor" if self.variant == "basic" else "invertedLoaderFillColor"
        return colour(EXTRA_TOKENS[ring]), colour(EXTRA_TOKENS["invertedLoaderLineColor"])

    def spinner_ring(self) -> QRectF:
        """The ring's square (`::before`, snapped to whole pixels like any untransformed box)."""
        size = _ex("loaderSize")
        left, top = (self.width() - size) / 2, (self.height() - size) / 2
        x0, y0 = snap_edge(left), snap_edge(top)
        return QRectF(x0, y0, snap_edge(left + size) - x0, snap_edge(top + size) - y0)

    def spinner_arc_box(self) -> QRectF:
        """The arc's square (`::after`): the ring's square, which Chromium paints on whole
        pixels although the box carries the animation's transform (measured at the four turns)."""
        return self.spinner_ring()

    def loader_border(self) -> float:
        """Chromium floors a 0.2em border to whole pixels (2.8 px paints 2 px)."""
        return float(max(math.floor(_ex("loaderLineWidth") + 1e-9), 1))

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

        top, right, bottom, left = self.padding()
        lay = self._fitted()
        if self._loading:
            self._paint_spinner(p)
            p.end()
            return
        if lay.icon is not None and self._labeled and self.text():
            tint = self.icon_background()
            left_side = self._icon_side == "left"
            radii = ([self.corner_radius(0), 0.0, 0.0, self.corner_radius(3)] if left_side
                     else [0.0, self.corner_radius(1), self.corner_radius(2), 0.0])
            p.fillPath(rounded_path(lay.icon, radii), tint)
        if self.text():
            if lay.icon is None:
                text_rect = QRectF(left, top, r.width() - left - right, _px("lineHeight"))
            else:
                text_rect = QRectF(lay.text_x, top, self._text_width(), _px("lineHeight"))
            p.setFont(self._text_font())
            p.setPen(self._fg.value)
            p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self.text())
        if lay.icon is not None:
            size = round(_px("medium"))
            img = _icon.render(self._icon_name, size, self._fg.value)
            # a whole-pixel glyph centred in the icon's box
            cx, cy = lay.icon.center().x(), lay.icon.center().y()
            p.save()
            p.setOpacity(p.opacity() * self.icon_opacity())
            p.drawImage(QPointF(round(cx - size / 2), round(cy - size / 2)), img)
            p.restore()
        p.end()

    def _paint_spinner(self, p: QPainter) -> None:
        """`::before` (the ring) and `::after` (the arc, the top border's 90 degree sector
        turned by the animation), as loader.py draws them."""
        track, arc_colour = self.loading_colours()
        bw = self.loader_border()
        ring = self.spinner_ring()
        outer = QPainterPath()
        outer.addEllipse(ring)
        inner = QPainterPath()
        inner.addEllipse(ring.adjusted(bw, bw, -bw, -bw))
        p.fillPath(outer.subtracted(inner), track)
        box = self.spinner_arc_box()
        o2 = QPainterPath()
        o2.addEllipse(box)
        i2 = QPainterPath()
        i2.addEllipse(box.adjusted(bw, bw, -bw, -bw))
        band = o2.subtracted(i2)
        c, reach = box.center(), box.width()
        half = math.radians(ARC_SPAN_DEGREES / 2)
        wedge = QPainterPath()
        wedge.addPolygon(QPolygonF([
            c, QPointF(c.x() - 2 * reach * math.sin(half), c.y() - 2 * reach * math.cos(half)),
            QPointF(c.x() + 2 * reach * math.sin(half), c.y() - 2 * reach * math.cos(half))]))
        wedge.closeSubpath()
        tr = QTransform()
        tr.translate(c.x(), c.y())
        tr.rotate(self.spinner_rotation())
        tr.translate(-c.x(), -c.y())
        p.fillPath(tr.map(band.intersected(wedge)), arc_colour)


class LabeledButton(QWidget):
    """`ui labeled button`: a button joined to a `ui basic label` on its right (button.css:
    ``.ui.labeled.button``).

    The label is a 14 px basic label (``font-size: 1em`` of the button) as tall as the button
    with its text centred, it overlaps the button's last pixel column (``margin: 0 0 0 -1px``),
    and the two square their joined corners. Only the button is a tab stop; ``clicked`` fires
    for the button and for a click on the label (the label is a link in Fomantic's example).
    In a wider widget the label keeps its width at the right edge and the button takes the rest.
    """

    clicked = Signal()

    def __init__(self, text: str = "", label: str = "", variant: str = "default",
                 parent: QWidget | None = None):
        super().__init__(parent)
        from fomantic_qt.label import Label
        if variant not in VARIANTS:
            raise ValueError(variant)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button = Button(text, variant, self)
        self.button.set_corners((True, False, False, True))
        self.button.clicked.connect(self.clicked)
        self.label_widget = Label(label, basic=True, size="large", parent=self)
        self.label_widget.set_corners((False, True, True, False))
        self.label_widget.set_text_centred(True)
        self.label_widget.installEventFilter(self)
        self.label_widget.raise_()
        self._place()

    # -- content ----------------------------------------------------------
    def text(self) -> str:
        return self.button.text()

    def set_text(self, text: str) -> None:
        self.button.setText(text)
        self._refresh()

    def label(self) -> str:
        return self.label_widget.text()

    def set_label(self, label: str) -> None:
        self.label_widget.set_text(label)
        self._refresh()

    def _refresh(self) -> None:
        self.updateGeometry()
        self._place()

    # -- geometry ---------------------------------------------------------
    def _label_size(self) -> tuple[int, int]:
        w, h = self.label_widget.box_size()
        return round(w), round(h)

    def sizeHint(self) -> QSize:
        b = self.button.sizeHint()
        lw, lh = self._label_size()
        return QSize(b.width() + lw - LABEL_OVERLAP_PX, max(b.height(), lh))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _rects(self) -> tuple[QRectF, QRectF]:
        """(the button's box, the label's box) in the widget as it is now."""
        b = self.button.sizeHint()
        lw, _lh = self._label_size()
        sized = self.testAttribute(Qt.WidgetAttribute.WA_Resized)
        h = max(self.height(), 1) if sized else self.sizeHint().height()
        button_w = max(b.width(), self.width() - lw + LABEL_OVERLAP_PX) if sized else b.width()
        return (QRectF(0, 0, button_w, h),
                QRectF(button_w - LABEL_OVERLAP_PX, 0, lw, h))

    def _place(self) -> None:
        b, lab = self._rects()
        self.button.setGeometry(b.toRect())
        self.label_widget.setGeometry(lab.toRect())
        self.label_widget.raise_()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place()

    def button_rect(self) -> QRectF:
        return self._rects()[0]

    def label_rect(self) -> QRectF:
        return self._rects()[1]

    # -- events -----------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if (obj is self.label_widget and event.type() == event.Type.MouseButtonRelease
                and event.button() == Qt.MouseButton.LeftButton
                and obj.rect().contains(event.position().toPoint())):
            self.clicked.emit()
        return False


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
    """Read the timing back from the live QVariantAnimations (Tier 3).

    A loading button declares only its opacity: `transition: all 0s linear, opacity 0.1s ease`
    (a 0 s transition is none)."""
    by_prop = {t.prop: t for t in button.tracks()}
    out = []
    for spec in TRANSITIONS:
        prop = spec["property"]
        if button.is_loading() and prop != "opacity":
            continue
        track = by_prop.get("background-color" if prop == "background" else prop)
        curve = track.anim.easingCurve()
        pts = curve.toCubicSpline()
        bez = (pts[0].x(), pts[0].y(), pts[1].x(), pts[1].y()) if len(pts) >= 2 else None
        out.append({"property": prop, "duration_ms": float(track.anim.duration()),
                    "delay_ms": spec["delay_ms"],
                    "easing_type": curve.type().name, "bezier": bez})
    return out


__all__ = ["Button", "LabeledButton", "TRANSITIONS", "declared_transitions", "resolve_style"]
