# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Fomantic `.ui.button` (default, primary, red, basic) — spike implementation.

Minimal on purpose: it exists so the acceptance harness has something to
measure. Every visual value comes from ``fomantic_qt.tokens.TOKENS`` and every
animation from ``TRANSITIONS``; the harness reads both, so a mutation of
either reaches the rendered widget as well as the declared tables.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFont, QPainter, QPainterPath,
                           QPolygonF, QTransform)
from PySide6.QtWidgets import QAbstractButton, QMenu, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt import tokens as _tokens
from fomantic_qt._alive import LateAnimation, holds_window, let_go_after_event, while_alive
from fomantic_qt._box import (Memo, _logical_dpi, baseline, draw_centred, font_px, font_text_width,
                              inset_shadow)
from fomantic_qt._css import ms, px_unit
from fomantic_qt._timing import timing
from fomantic_qt._endless import Endless
from fomantic_qt._snap import snap_edge
from fomantic_qt.config import state_key, text_font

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
    # Red (`.ui.red.button`: site.variables @red and its hover, focus, down and active shades)
    "redColor": "#db2828",
    "redColorHover": "#d01919",
    "redColorFocus": "#ca1010",
    "redColorDown": "#b21e1e",
    "redColorActive": "#d41515",
    # `.ui.primary.active.button`: the chosen member of a group
    "primaryColorActive": "#1279c6",
    # Circular (`.ui.circular.button`: `border-radius: 10em; min-width: 2.5em`; the icon is 1em wide)
    "circularMinWidth": "35px",           # 2.5em
    "circularRadius": "140px",            # 10em
    "circularIconWidth": "14px",          # 1em
    # The caret of a button with a menu (`.ui.dropdown > .dropdown.icon`: 0.85714286em of the
    # button's font, 1em of its own font away from the text)
    "menuIconFontSize": "12px",           # the icon's box is 1em of it: `Dropdown` font, 1em advance
    "menuIconMargin": "12px",
    "menuIconOpacity": "0.8",
    # Sizes (`.ui.ui.ui.ui.mini.button { font-size: @mini }`, in rem). Every `em` length of a button
    # follows its font size (``Button._em``); the corners are in rem and the borders in px: they stay.
    "mini": "11px", "tiny": "12px", "small": "13px", "large": "16px", "big": "18px",
    "huge": "20px", "massive": "24px",
}
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")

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


def colour(value: str) -> QColor:
    """Parse '#rrggbb' or 'rgba(r, g, b, a)' into a QColor."""
    s = value.strip()
    if s.startswith("rgba"):
        r, g, b, a = (p.strip() for p in s[5:-1].split(","))
        c = QColor(int(r), int(g), int(b))
        c.setAlphaF(float(a))
        return c
    return QColor(s)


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
    size: str = "medium"

    @property
    def padding(self) -> tuple[float, float, float, float]:
        return _declared_padding(self.size)


def _declared_padding(size: str = "medium") -> tuple[float, float, float, float]:
    """A plain button's padding (top, right, bottom, left): the same in each variant and state."""
    v, h = _em("verticalPadding", size), _em("horizontalPadding", size)
    return (v, h, v, h)


VARIANTS = ("default", "primary", "red", "basic")


def _em(name: str, size: str) -> float:
    """An `em` length of ``TOKENS`` or ``EXTRA_TOKENS`` (which have it at the usual font size) in px,
    in a button of this size."""
    v = _px(name) if name in T else _ex(name)
    return v if size == "medium" else v * _ex(size) / _px("medium")


def _tok(name: str) -> str:
    """A value of the button's LESS scope: ``TOKENS`` first, then ``EXTRA_TOKENS``."""
    return T[name] if name in T else EXTRA_TOKENS[name]


# the colours of the filled variants: state -> token name, and the `.active` colour
_FILLED = {
    "primary": ({"default": "primaryColor", "hover": "primaryColorHover",
                 "focus": "primaryColorFocus", "active": "primaryColorDown",
                 "disabled": "primaryColor"}, "primaryColorActive"),
    "red": ({"default": "redColor", "hover": "redColorHover", "focus": "redColorFocus",
             "active": "redColorDown", "disabled": "redColor"}, "redColorActive"),
}


def resolve_style(variant: str, state: str, active: bool = False) -> Style:
    """Fomantic's cascade for the spike's variants and states, flattened.

    ``active`` is Fomantic's `.active` class (the selected member of a `.ui.buttons` group).
    The default variant and the filled ones (`primary`, `red`) support it. A filled button that
    is `.active` keeps its active colour in every state (`.ui.primary.active.button` comes after
    the hover, focus and down rules with the same specificity), white text included.
    """
    transparent = QColor(0, 0, 0, 0)
    if active and variant == "basic" and state != "disabled":
        raise ValueError("an active basic button is not implemented")
    if active and state != "disabled" and variant == "default":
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
    elif variant in _FILLED:
        by_state, on_active = _FILLED[variant]
        bg = on_active if active else by_state[state]
        style = Style(colour(_tok(bg)), colour(T["primaryTextColor"]),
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


def font_weight(variant: str) -> int:
    """The weight of a variant's text, which no state changes (``resolve_style`` without the
    colours)."""
    return _weight("basicFontWeight" if variant == "basic" else "fontWeight")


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


class _Track(LateAnimation):
    """One animated property: current value plus a QVariantAnimation 0..1."""

    def __init__(self, owner: "Button", prop: str, value):
        self.prop = prop
        self.start = self.end = self.value = value
        spec = next(t for t in TRANSITIONS if t["property"] == prop)
        duration, easing = spec["duration"], spec["easing"]     # names of tokens, or literals
        self._plan(owner, timing(f"button.{prop}", ms(T.get(duration, duration)),
                                 T.get(easing, easing)))

    def retarget(self, value) -> None:
        if self._equal(value, self.end):
            return
        self.start, self.end = self.value, value
        self.anim.stop()
        self.anim.setCurrentTime(0)
        self.anim.start()

    def jump(self, value) -> None:
        """Take ``value`` at once (a transition of 0 s), cancelling one in flight."""
        self.halt()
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
    menu: QRectF | None = None   # the caret of a button with a menu


@dataclass(frozen=True)
class Joint:
    """What a button takes over from the input it is attached to (`.ui.action.input > .button`):
    it is stretched to the input's height with its content in the middle, it is faded with the
    input and not once more, and in the error state it has a border (top, right, bottom, left, px)
    in ``colour``, which adds to its width. ``divider`` is the colour of a line at its left edge.
    ``several``: it is one of several buttons. The outline then belongs to all of them, so a disabled
    button does not fade its part of it; the border of a single one fades with it, as in CSS."""
    border: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    colour: QColor | None = None
    divider: QColor | None = None
    several: bool = False


_layouts = Memo(1024)
_text_widths = Memo(1024)


class Button(QAbstractButton):
    """`.ui.button` with variant 'default', 'primary' or 'basic'.

    ``icon`` names a Fomantic icon (a key of ``icon.PHOSPHOR``) and gives the button one of
    button.css's three icon forms: with no text, a `ui icon button`; with text and
    ``labeled=True``, a `ui labeled icon button` (a 2.57em square at the edge, tinted); with
    text only, an inline icon before the text. ``icon_side`` ("left" or "right") picks the
    side (`right labeled`, `right icon`). The form follows the text and the icon that the button
    has now: with ``labeled=True`` both can come later (``setText``, ``set_icon``).

    ``variant`` is "default", "primary", "red" (`.ui.red.button`) or "basic". ``active=True``
    through ``set_active`` is Fomantic's `.active` (the chosen member of a group) for the
    default, primary and red variants. ``circular=True`` is `.ui.circular.button`: a pill, or
    with an icon and no text a circle (at least 2.5em wide; the icon is 1em wide).
    ``set_icon(name)`` changes the icon of a button that exists (``None`` removes it).
    ``set_menu(menu)`` attaches a ``QMenu``: a click opens it under the button and a caret
    follows the text.

    ``size`` is "mini", "tiny", "small", "medium" (the usual one), "large", "big", "huge" or
    "massive" (`.ui.mini.button`): the font size, and with it the padding, the icon, the ring and the
    caret. The corners and the borders stay as they are. ``size_name`` says which one it is.

    ``set_loading(True)`` is the `loading` state: the text and icon go transparent and a ring
    with a quarter arc turning once every 0.6 s takes their place. Like Fomantic's it neither
    disables nor resizes the button, and colours change at once (`transition: all 0s`).
    """

    _joint: Joint | None = None     # set by the Input that the button is attached to

    def __init__(self, text: str = "", variant: str = "default",
                 parent: QWidget | None = None, *, icon: str | None = None,
                 labeled: bool = False, icon_side: str = "left", circular: bool = False,
                 size: str = "medium"):
        super().__init__(parent)
        if variant not in VARIANTS:
            raise ValueError(variant)
        if size not in SIZES:
            raise ValueError(f"unknown button size {size!r}")
        if icon is not None:
            _icon.require(icon)
        if icon_side not in ICON_SIDES:
            raise ValueError(f"icon_side must be one of {ICON_SIDES}, not {icon_side!r}")
        self.variant = variant
        self.size_name = size
        self._icon_name = icon
        self._labeled_asked = bool(labeled)
        self._icon_side = icon_side
        self._circular = bool(circular)
        self._menu: QMenu | None = None
        self._menu_hidden_at = float("-inf")
        self._loading = False
        self._spinner: Endless | None = None
        self._shown: bool | None = None     # on screen or not; None: never shown yet
        self.setText(text)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hovered = False
        self.active = False      # Fomantic's `.active` class
        # Rounded corners (top-left, top-right, bottom-right, bottom-left);
        # a `.ui.buttons` member rounds only the group's outer corners.
        self.corners: tuple[bool, bool, bool, bool] = (True, True, True, True)
        font = text_font()
        font.setPixelSize(round(_px("medium") if size == "medium" else _ex(size)))
        font.setWeight(QFont.Weight(font_weight(variant)))      # as _restyle() keeps it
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
        self.pressed.connect(self._open_menu)

    def _em(self, name: str) -> float:
        """An `em` length of the tables in px, in the font size of this button."""
        return _em(name, self.size_name)

    # -- state ------------------------------------------------------------
    def state(self) -> str:
        if not self.isEnabled():
            # in a disabled input the input fades the button (`.ui.disabled.input`): the button is
            # `.disabled` itself only when it was disabled itself
            if self._joint is not None and self.isEnabledTo(self.parentWidget()):
                return "default"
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
        s = resolve_style(self.variant, self.state(), self.active)
        s.size = self.size_name
        return s

    def set_active(self, active: bool) -> None:
        self.active = bool(active)
        self._restyle()

    def set_corners(self, corners: tuple[bool, bool, bool, bool]) -> None:
        self.corners = tuple(bool(c) for c in corners)
        self.update()

    def _join(self, joint: Joint | None) -> None:
        """Be attached to an input (``Input.set_action`` calls this), or be free again."""
        if joint != self._joint:
            self._joint = joint
            self._restyle()
            self.update()

    def _padding_box(self) -> QRectF:
        """The widget less the border that an input in the error state gives the button."""
        r = QRectF(self.rect())
        if self._joint is None:
            return r
        t, right, b, left = self._joint.border
        return r.adjusted(left, t, -right, -b)

    def corner_radius(self, corner: int) -> float:
        """Declared radius of one corner (0 tl, 1 tr, 2 br, 3 bl). A circular button has
        `border-radius: 10em`, which the box clamps to half of its shorter side."""
        if self._circular:
            w, h = (self.width(), self.height()) if self.width() > 0 else self.box_size()
            return min(self._em("circularRadius"), w / 2, h / 2)
        return _px("borderRadius") if self.corners[corner] else 0.0

    # -- icon, circular and menu, changed after the button exists ---------------
    def icon_name(self) -> str | None:
        return self._icon_name

    @property
    def _labeled(self) -> bool:
        """Whether it is a `labeled icon button` now: it was asked for, and there are an icon and a
        text. (Not kept: ``setText()`` and ``set_icon()`` can come in any order, #100.)"""
        return self._labeled_asked and self._icon_name is not None and bool(self.text())

    def set_icon(self, name: str | None) -> None:
        """Change the icon in place (``None`` removes it). The button keeps its variant, state
        and place in a layout, and tells the layout that its size changed. A labeled button
        without an icon is a plain one, and is labeled when an icon comes."""
        if name is not None:
            _icon.require(name)
        if name == self._icon_name:
            return
        self._icon_name = name
        self.updateGeometry()
        self.update()

    def is_circular(self) -> bool:
        return self._circular

    def set_circular(self, circular: bool) -> None:
        if bool(circular) == self._circular:
            return
        self._circular = bool(circular)
        self.updateGeometry()
        self.update()

    def menu(self) -> QMenu | None:
        return self._menu

    def set_menu(self, menu: QMenu | None) -> None:
        """Attach a menu (``None`` detaches it). A press opens it with its top left corner at
        the bottom left corner of the button, and a caret follows the text. The button does not
        own the menu. A press that closes the open menu does not open it again."""
        if menu is self._menu:
            return
        if self._menu is not None:
            self._menu.aboutToHide.disconnect(self._menu_closed)
        self._menu = menu
        if menu is not None:
            menu.aboutToHide.connect(self._menu_closed)
        self.updateGeometry()
        self.update()

    def _menu_closed(self) -> None:
        self._menu_hidden_at = time.monotonic()

    def _open_menu(self) -> None:
        menu = self._menu
        if menu is None:
            return
        # the press that closes an open menu is replayed to the button: it must not reopen it
        if time.monotonic() - self._menu_hidden_at > 0.2 and not menu.isVisible():
            menu.popup(self.mapToGlobal(QPoint(0, self.height())))
        self.setDown(False)
        self._restyle()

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

    @while_alive
    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self._restyle()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == event.Type.EnabledChange:
            self._restyle()

    @holds_window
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
        f.setWeight(QFont.Weight(font_weight(self.variant)))
        return f

    def _layout_font(self) -> QFont:
        # Headless Chromium on Linux lays text out with integer glyph
        # advances; FreeType full hinting reproduces them exactly (measured on
        # 7 strings, see docs/spike-report.md), while unhinted fractional
        # advances drift by up to 4.5px on a 10-glyph string.
        f = self._text_font()
        f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
        return f

    def _text_key(self) -> tuple:
        """What the width of the text depends on (a size in points also on the screen's DPI)."""
        f = self.font()
        return (self.text(), f.key(), f.kerning(), font_weight(self.variant),
                _logical_dpi() if f.pixelSize() <= 0 else 0.0)

    def _text_width(self) -> float:
        return _text_widths.get(self._text_key(),
                                lambda: font_text_width(self._layout_font(), self.text()))

    def padding(self) -> tuple[float, float, float, float]:
        """The padding (top, right, bottom, left): an icon-only button takes .78571429em all
        round (`.ui.icon.button`), a labeled icon button 4.07142857em on the icon's side
        (`!important`)."""
        top, right, bottom, left = _declared_padding(self.size_name)
        if self._icon_name is not None and not self.text():
            return (top, top, top, top)
        if self._labeled:
            big = self._em("labeledIconPadding")
            return (top, right, bottom, big) if self._icon_side == "left" else \
                (top, big, bottom, left)
        return (top, right, bottom, left)

    def _layout(self) -> _Layout:
        """The border box and the content's places at the button's natural width, remembered: a
        layout or a table asks for it many times. The key holds all that it depends on, so no
        setter has to forget anything (the state, `.active` and `.loading` move nothing). The
        object is shared: read it only."""
        key = (self._text_key(), self.size_name, self._icon_name is not None, self._labeled,
               self._icon_side, self._circular, self._menu is not None, state_key(),
               tuple(T.values()), tuple(EXTRA_TOKENS.values()), _icon.TOKENS["width"])
        return _layouts.get(key, self._make_layout)

    def _make_layout(self) -> _Layout:
        """The content, then the caret of a menu, and at least 2.5em for a circular button."""
        lay = self._base_layout()
        if self._menu is None and not self._circular:
            return lay
        w = lay.width
        menu = None
        if self._menu is not None:
            right = self.padding()[1]
            em = self._em("menuIconFontSize")           # the icon box is 1em of its own font: 12 px
            x = w - right + self._em("menuIconMargin")
            # centred on the line box (`vertical-align: baseline` puts it 1 px under its top)
            menu = QRectF(x, self.padding()[0] + (self._em("lineHeight") - em) / 2, em, em)
            w = x + em + right
        if self._circular:
            w = max(w, self._em("circularMinWidth"))
        return _Layout(w, lay.height, lay.text_x, lay.icon, menu)

    def _base_layout(self) -> _Layout:
        """The content's places without the caret and the circular minimum."""
        top, right, bottom, left = self.padding()
        tw = self._text_width()
        line = self._em("lineHeight")
        h = top + line + bottom
        if self._icon_name is None:
            return _Layout(left + tw + right, h, left, None)
        em = self._em("medium")
        iw = (self._em("circularIconWidth") if self._circular     # `.ui.circular.button > .icon`: 1em
              else _icon.width_em() * em)                    # i.icon { width: 1.18em }
        if not self.text():
            # `.ui.icon.button`: padding .78571429em all round, a 1em tall icon, no margins
            return _Layout(2 * top + iw, h, top + iw, QRectF(top, top, iw, line))
        if self._labeled:
            lw, pad = self._em("labeledIconWidth"), self._em("labeledIconPadding")
            if self._icon_side == "left":
                return _Layout(pad + tw + right, h, pad, QRectF(0, 0, lw, h))
            w = left + tw + pad
            return _Layout(w, h, left, QRectF(w - lw, 0, lw, h))
        gap = self._em("iconDistance")              # margin 0 .42857143em 0 -.21428571em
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
        if self._joint is not None:
            return self._fitted_in(lay, self._padding_box())
        # (a widget is whole pixels: up to a pixel wider than the box is just its rounding)
        extra = max(0.0, self.width() - math.ceil(lay.width)) / 2
        if not extra:
            return lay
        icon = lay.icon
        if icon is not None and not self._labeled:
            icon = icon.translated(extra, 0)
        elif icon is not None and self._icon_side == "right":
            icon = QRectF(self.width() - icon.width(), icon.y(), icon.width(), icon.height())
        menu = lay.menu.translated(extra, 0) if lay.menu is not None else None
        return _Layout(lay.width, lay.height, lay.text_x + extra, icon, menu)

    def _fitted_in(self, lay: _Layout, box: QRectF) -> _Layout:
        """The layout of an attached button, stretched to ``box``: `display: flex; align-items:
        center` puts the content in the middle of the height too, and a labeled icon is as tall as
        the box."""
        dx = box.left() + max(0.0, box.width() - math.ceil(lay.width)) / 2
        dy = self._lower()
        icon = lay.icon
        if icon is not None and self._labeled:
            x = box.left() if self._icon_side == "left" else box.right() - icon.width()
            icon = QRectF(x, box.top(), icon.width(), box.height())
        elif icon is not None:
            icon = icon.translated(dx, dy)
        menu = lay.menu.translated(dx, dy) if lay.menu is not None else None
        return _Layout(lay.width, lay.height, lay.text_x + dx, icon, menu)

    def _lower(self) -> float:
        """How much lower than in a free button the content of an attached one is."""
        if self._joint is None:
            return 0.0
        box = self._padding_box()
        return box.top() + (box.height() - self._layout().height) / 2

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
        box = self._fitted().icon
        return None if box is None else QRectF(box)     # a copy: the layout is shared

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
        if not self._labeled or self._loading:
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
                # `animation: loader ... linear`
                self._spinner = Endless(self, timing("button.loading", self.spinner_duration_ms(),
                                                     "straight"), self.update)
                if self._shown is not None:     # tell it what the events so far said
                    self._spinner.off_screen(False)
                    self._spinner.off_screen(not self._shown)
            self._spinner.start()
        elif self._spinner is not None:
            self._spinner.stop()
        self._restyle()
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        self._shown = True
        if self._spinner is not None:
            self._spinner.off_screen(False)
        super().showEvent(event)

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        if self._shown is not None:
            self._shown = False
        if self._spinner is not None:
            self._spinner.off_screen(True)
        super().hideEvent(event)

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
        size = self._em("loaderSize")
        box = self._padding_box()
        left, top = box.left() + (box.width() - size) / 2, box.top() + (box.height() - size) / 2
        x0, y0 = snap_edge(left), snap_edge(top)
        return QRectF(x0, y0, snap_edge(left + size) - x0, snap_edge(top + size) - y0)

    def spinner_arc_box(self) -> QRectF:
        """The arc's square (`::after`): the ring's square, which Chromium paints on whole
        pixels although the box carries the animation's transform (measured at the four turns)."""
        return self.spinner_ring()

    def loader_border(self) -> float:
        """Chromium floors a 0.2em border to whole pixels (2.8 px paints 2 px)."""
        return float(max(math.floor(self._em("loaderLineWidth") + 1e-9), 1))

    # -- painting ---------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(self._opacity.value)
        r = QRectF(self.rect())
        radius = self.corner_radius(0) if self._circular else _px("borderRadius")
        outer = rounded_path(r, [self.corner_radius(i) for i in range(4)])
        p.fillPath(outer, self._bg.value)
        joint = self._joint
        if joint is not None:
            outer = self._paint_joint(p, joint, outer)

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
            if joint is not None:       # in the padding box; a square corner is square inside too
                inner = self._inside(self._padding_box(), max(joint.border), sh.spread)
            else:
                inner = QPainterPath()
                inner.addRoundedRect(r.adjusted(sh.spread, sh.spread, -sh.spread, -sh.spread),
                                     max(radius - sh.spread, 0), max(radius - sh.spread, 0))
            p.fillPath(outer.subtracted(inner), c)

        top, right, bottom, left = self.padding()
        if joint is not None:
            r = self._padding_box()
            left += r.left()
            top += self._lower()
        lay = self._fitted()
        if self._loading:
            self._paint_spinner(p)
            p.end()
            return
        if lay.icon is not None and self._labeled:
            tint = self.icon_background()
            left_side = self._icon_side == "left"
            radii = ([self.corner_radius(0), 0.0, 0.0, self.corner_radius(3)] if left_side
                     else [0.0, self.corner_radius(1), self.corner_radius(2), 0.0])
            p.fillPath(rounded_path(lay.icon, radii), tint)
        if self.text():
            if lay.icon is None and lay.menu is None:
                text_rect = QRectF(left, top, r.right() - left - right, self._em("lineHeight"))
            else:
                text_rect = QRectF(lay.text_x, top, self._text_width(), self._em("lineHeight"))
            f, base = self._text_font(), None
            if self.size_name != "medium":      # (the usual padding is whole pixels)
                base = baseline(top, text_rect.height(), font_px(f), f.weight())
            p.setFont(f)
            p.setPen(self._fg.value)
            draw_centred(p, text_rect, self.text(), base)
        if lay.icon is not None:
            size = round(self._em("medium"))
            # a whole-pixel glyph centred in the icon's box
            cx, cy = lay.icon.center().x(), lay.icon.center().y()
            p.save()
            p.setOpacity(p.opacity() * self.icon_opacity())
            _icon.draw(p, QPointF(round(cx - size / 2), round(cy - size / 2)), self._icon_name, size,
                       self._fg.value)
            p.restore()
        if lay.menu is not None:
            p.save()
            p.setOpacity(p.opacity() * float(EXTRA_TOKENS["menuIconOpacity"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._fg.value)
            p.drawPolygon(caret_polygon(lay.menu))
            p.restore()
        p.end()

    def _inside(self, box: QRectF, border: float, by: float) -> QPainterPath:
        """``box`` made smaller by ``by`` on each side, with the inner curve of the corners."""
        return rounded_path(box.adjusted(by, by, -by, -by),
                            [max(self.corner_radius(i) - border - by, 0.0) for i in range(4)])

    def _paint_joint(self, p: QPainter, joint: Joint, outer: QPainterPath) -> QPainterPath:
        """The border and the divider of an attached button. Returns the shape of its padding box."""
        inner, opacity = outer, p.opacity()
        if joint.several:
            p.setOpacity(1.0)
        if any(joint.border):
            inner = self._inside(self._padding_box(), max(joint.border), 0.0)
            p.fillPath(outer.subtracted(inner), joint.colour)
        if joint.divider is not None:
            p.fillRect(QRectF(0.0, 0.0, 1.0, self.height()), joint.divider)
        p.setOpacity(opacity)
        return inner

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
    ``.ui.labeled.button``), or on its left with ``label_side="left"`` (`ui left labeled button`).

    The label is a 14 px basic label (``font-size: 1em`` of the button) as tall as the button
    with its text centred, it overlaps the button's last pixel column (``margin: 0 0 0 -1px``),
    and the two square their joined corners. Only the button is a tab stop; ``clicked`` fires
    for the button and for a click on the label (the label is a link in Fomantic's example; with
    ``label_link=False`` it only tells something, and a click on it does nothing).
    In a wider widget the label keeps its width at its edge and the button takes the rest.

    On the left the same margin of -1 px moves the label out of the pair's box, and nothing overlaps. A
    child of a widget cannot be outside of it, so the widget is that pixel wider than the box in CSS.

    ``icon`` is the icon of the button, as for ``Button``. ``size`` is the size of the button and of the
    label (`ui mini labeled button`, and `mini` on the button in it too).

    ``add_button()`` puts a second button on the other side of the label. Fomantic's documentation and
    its test pages have no such example. The joins are those of its CSS: the label lies over the last
    pixel column of the button at its left (`.ui.labeled.button > .label`), and the button at its right
    begins where the label ends (as in `ui left labeled button`). The corners at both joins are square.
    """

    clicked = Signal()

    def __init__(self, text: str = "", label: str = "", variant: str = "default",
                 parent: QWidget | None = None, *, label_side: str = "right",
                 label_colour: str | None = None, label_link: bool = True,
                 icon: str | None = None, size: str = "medium"):
        super().__init__(parent)
        from fomantic_qt.label import Label
        if variant not in VARIANTS:
            raise ValueError(variant)
        if label_side not in ("left", "right"):
            raise ValueError(f"label_side must be 'left' or 'right', got {label_side!r}")
        self._label_side, self._label_link = label_side, bool(label_link)
        right = label_side == "right"
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button = Button(text, variant, self, icon=icon, size=size)
        self.size_name = size
        self.second_button: Button | None = None
        self.button.set_corners((right, not right, not right, right))
        self.button.clicked.connect(self.clicked)
        self.label_widget = Label(label, label_colour, basic=True, parent=self)
        self.label_widget._set_font_size(_tok(size))      # `.ui.labeled.button > .label { font-size: 1em }`
        self.label_widget.set_corners((not right, right, right, not right))
        self.label_widget.set_text_centred(True)
        self.label_widget.installEventFilter(self)
        self.label_widget.raise_()
        self._place()

    # -- content ----------------------------------------------------------
    def text(self) -> str:
        return self.button.text()

    def set_text(self, text: str) -> None:
        if text == self.text():
            return
        self.button.setText(text)
        self._refresh()

    def label(self) -> str:
        return self.label_widget.text()

    def set_label(self, label: str) -> None:
        if label == self.label():
            return
        self.label_widget.set_text(label)
        self._refresh()

    def label_side(self) -> str:
        return self._label_side

    def label_colour(self) -> str | None:
        return self.label_widget.variant["colour"]

    def set_label_colour(self, colour: str | None) -> None:
        """Change the colour of the label: its text and its border (``None``: the usual one)."""
        self.label_widget.set_colour(colour)

    def add_button(self, text: str = "", variant: str = "default", *, icon: str | None = None) -> Button:
        """Put a second button on the other side of the label, and return it (``second_button`` is it
        too). It has the size of the pair, and its own ``clicked``. A pair has one second button."""
        if self.second_button is not None:
            raise ValueError("the pair has a second button already")
        right = self._label_side == "right"         # (the side of the new button too)
        new = Button(text, variant, self, icon=icon, size=self.size_name)
        new.set_corners((not right, right, right, not right))
        self.second_button = new
        self.label_widget.set_corners((False, False, False, False))
        # From the left to the right, at the place that the pair has among other widgets: a new child
        # is the last of the window. So it goes behind the button first, also when it comes before it.
        QWidget.setTabOrder(self.button, new)
        if not right:
            QWidget.setTabOrder(new, self.button)
        self._refresh()
        if self.isVisible():
            new.show()
        return new

    def _refresh(self) -> None:
        self.updateGeometry()
        self._place()

    # -- geometry ---------------------------------------------------------
    def _overlap(self) -> int:
        """How much of the button at its left the label covers (0: it is the first of the pair)."""
        first = self._label_side == "left" and self.second_button is None
        return 0 if first else LABEL_OVERLAP_PX

    def _label_size(self) -> tuple[int, int]:
        w, h = self.label_widget.box_size()
        return round(w), round(h)

    def sizeHint(self) -> QSize:
        b = self.button.sizeHint()
        lw, lh = self._label_size()
        w, h = b.width() + lw - self._overlap(), max(b.height(), lh)
        if self.second_button is not None:
            s = self.second_button.sizeHint()
            w, h = w + s.width(), max(h, s.height())
        return QSize(w, h)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _rects(self) -> tuple[QRectF, ...]:
        """(the button's box, the label's box, the second button's box if there is one) in the widget as
        it is now."""
        lw, _lh = self._label_size()
        hint = self.sizeHint()
        sized = self.testAttribute(Qt.WidgetAttribute.WA_Resized)
        h = max(self.height(), 1) if sized else hint.height()
        more = max(self.width() - hint.width(), 0) if sized else 0
        bw = self.button.sizeHint().width()
        if self.second_button is None:
            if self._label_side == "left":
                return QRectF(lw, 0, bw + more, h), QRectF(0, 0, lw, h)
            return QRectF(0, 0, bw + more, h), QRectF(bw + more - self._overlap(), 0, lw, h)
        sw = self.second_button.sizeHint().width()
        left, right = (bw, sw) if self._label_side == "right" else (sw, bw)
        left += more // 2
        right += more - more // 2
        at = left - self._overlap()
        a, lab, b = QRectF(0, 0, left, h), QRectF(at, 0, lw, h), QRectF(at + lw, 0, right, h)
        return (a, lab, b) if self._label_side == "right" else (b, lab, a)

    def _place(self) -> None:
        parts = (self.button, self.label_widget, self.second_button)
        for part, rect in zip(parts, self._rects()):
            part.setGeometry(rect.toRect())
        self.label_widget.raise_()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place()

    def button_rect(self) -> QRectF:
        return self._rects()[0]

    def label_rect(self) -> QRectF:
        return self._rects()[1]

    # -- events -----------------------------------------------------------
    @while_alive
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if (self._label_link and obj is self.label_widget and event.type() == event.Type.MouseButtonRelease
                and event.button() == Qt.MouseButton.LeftButton
                and obj.rect().contains(event.position().toPoint())):
            let_go_after_event(self)
            self.clicked.emit()
        return False


# The solid down triangle of Fomantic's `Dropdown` icon font (U+F0D7, `.dropdown.icon`) in the
# unit square of the icon's 1em box, measured in Chromium at 8x (the ink of the 12 px glyph
# spans x 2.5 to 9.4 and y 4.1 to 8.0): a flat top and sides at about 45 degrees.
CARET_TRIANGLE = ((0.2083, 0.35), (0.7917, 0.35), (0.5, 0.6625))


def caret_polygon(box: QRectF) -> QPolygonF:
    """The caret of a button with a menu, drawn in ``box`` (the icon's box)."""
    return QPolygonF([QPointF(box.x() + fx * box.width(), box.y() + fy * box.height())
                      for fx, fy in CARET_TRIANGLE])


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


_inset_shadow = inset_shadow     # the blurred inset shadow lives in _box (see there)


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


__all__ = ["Button", "LabeledButton", "SIZES", "TRANSITIONS", "declared_transitions", "resolve_style"]
