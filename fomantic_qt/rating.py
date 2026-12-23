# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, rating.css and the rating module
# (MIT); see NOTICE.
"""Fomantic `.ui.rating`: a row of star or heart icons, the first N of them active.

Looks follow rating.css's cascade (``RULES``: every selector of the file that styles an
icon, with its specificity and source order, resolved the way a browser resolves it, so a
state the file does not spell out, such as a hovered partial icon, comes out as it does
in Chromium). Every visual value comes from ``TOKENS`` (the rating's LESS scope: site.variables
then rating.variables) and every animation from ``TRANSITIONS``; the harness reads both.

Behaviour follows Fomantic's rating module as measured against the pinned build
(tests/test_rating.py and scenarios/rating pin it):

- an icon is `active` while it is within the rating; a fractional rating makes the icon after
  the last full one `partial` (and active), filled up to the fraction;
- pointing at an icon marks it and every icon before it `selected` (`mouseenter` on the icon);
  leaving the icon clears every mark. A click sets the rating to the icon's position, which
  also clears every mark until the pointer enters an icon again; clicking the current rating
  clears it when ``clearable`` is true, or `auto` and the rating has a single icon;
- ``rated`` is the module's ``onRate``: it fires for every ``set_rating`` except the initial one;
- a disabled rating (the `disabled` class) ignores the pointer. The module has no keyboard
  handling and the icons are not focusable, so the rating never takes focus.

Glyphs: Phosphor `star` and `heart` (fill weight), so glyph shape is n/a against Font Awesome.
A partially active icon is the glyph with the module's two-colour gradient clipped to it; the
coloured variants' 0.78 px text stroke is approximated by an outline of the same width.
Not ported: icon names other than `star` and `heart`, the `loading` class.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import animation, guard
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import BoxWidget, Exposed
from fomantic_qt._css import (bezier_of, colour, css_colour, easing_curve, fmt_px, mix, ms,
                              mark_px, px_unit)
from fomantic_qt.config import root_px

__all__ = ["Rating", "TOKENS", "TRANSITIONS", "COLOURS", "SIZES", "RULES", "IconStyle",
           "resolve_icon", "declared_transitions", "measure"]

COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal",
           "blue", "violet", "purple", "pink", "brown", "grey", "black")
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")
# Fomantic's icon name -> the Phosphor fill glyph that stands in for it.
GLYPHS = {"star": "star-fill", "heart": "heart-fill"}
ICON_DIR = Path(__file__).resolve().parent / "icons" / "phosphor" / "fill"


def _site_names(c: str) -> tuple[str, str, str, str]:
    """(colour, light, hover, light hover) variable names in site.variables."""
    if c in ("primary", "secondary"):
        return (f"{c}Color", f"light{c.capitalize()}Color", f"{c}ColorHover",
                f"light{c.capitalize()}ColorHover")
    return c, f"light{c.capitalize()}", f"{c}Hover", f"light{c.capitalize()}Hover"


# Fomantic LESS variables in the rating scope (site.variables, then rating.variables), as
# LESS writes them. The colour rows are the four site.variables colours each variant uses.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "iconWidth": "1.25em",
    "inactiveBackground": "transparent",
    "inactiveColor": "rgba(0, 0, 0, 0.15)",
    "selectedBackground": "transparent",
    "selectedColor": "rgba(0, 0, 0, 0.87)",
    "activeBackground": "transparent",
    "activeColor": "rgba(0, 0, 0, 0.85)",
    "shadowWidth": "1px",
    "interactiveActiveIconOpacity": "1",
    "interactiveSelectedIconOpacity": "1",
    "mini": "0.78571429rem", "tiny": "0.85714286rem", "small": "0.92857143rem",
    "medium": "1rem", "large": "1.14285714rem", "big": "1.28571429rem",
    "huge": "1.42857143rem", "massive": "2rem",
    "primaryColor": "#2185d0", "lightPrimaryColor": "#54c8ff",
    "primaryColorHover": "#1678c2", "lightPrimaryColorHover": "#21b8ff",
    "secondaryColor": "#1b1c1d", "lightSecondaryColor": "#545454",
    "secondaryColorHover": "#27292a", "lightSecondaryColorHover": "#6e6e6e",
    "red": "#db2828", "lightRed": "#ff695e", "redHover": "#d01919", "lightRedHover": "#ff392b",
    "orange": "#f2711c", "lightOrange": "#ff851b", "orangeHover": "#f26202",
    "lightOrangeHover": "#e76b00",
    "yellow": "#fbbd08", "lightYellow": "#ffe21f", "yellowHover": "#eaae00",
    "lightYellowHover": "#ebcd00",
    "olive": "#b5cc18", "lightOlive": "#d9e778", "oliveHover": "#a7bd0d",
    "lightOliveHover": "#d2e745",
    "green": "#21ba45", "lightGreen": "#2ecc40", "greenHover": "#16ab39",
    "lightGreenHover": "#1ea92e",
    "teal": "#00b5ad", "lightTeal": "#6dffff", "tealHover": "#009c95",
    "lightTealHover": "#3affff",
    "blue": "#2185d0", "lightBlue": "#54c8ff", "blueHover": "#1678c2",
    "lightBlueHover": "#21b8ff",
    "violet": "#6435c9", "lightViolet": "#a291fb", "violetHover": "#5829bb",
    "lightVioletHover": "#745aff",
    "purple": "#a333c8", "lightPurple": "#dc73ff", "purpleHover": "#9627ba",
    "lightPurpleHover": "#cf40ff",
    "pink": "#e03997", "lightPink": "#ff8edf", "pinkHover": "#e61a8d",
    "lightPinkHover": "#ff5bd1",
    "brown": "#a5673f", "lightBrown": "#d67c1c", "brownHover": "#975b33",
    "lightBrownHover": "#b0620f",
    "grey": "#767676", "lightGrey": "#dcddde", "greyHover": "#838383",
    "lightGreyHover": "#c2c4c5",
    "black": "#1b1c1d", "lightBlack": "#545454", "blackHover": "#27292a",
    "lightBlackHover": "#000000",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "shadowWidth")
T = TOKENS

# Literals in rating.css that are not LESS variables.
STROKE_WIDTH = 0.78        # `-webkit-text-stroke: <colour> 0.78px` of a coloured partial icon
PAGE_TEXT = "rgba(0, 0, 0, 0.87)"   # the colour a `unset` text stroke inherits from the page
TRANSPARENT = QColor(0, 0, 0, 0)

# `.ui.rating .icon { transition: opacity, background, text-shadow, color }` (every duration
# and easing is the default one). The rating itself has no transition.
TRANSITIONS: dict[str, list[dict]] = {
    "icon": [{"property": p, "duration": "defaultDuration", "easing": "defaultEasing",
              "delay_ms": 0.0} for p in ("opacity", "background", "text-shadow", "color")],
}


def _spec(prop: str) -> dict:
    return next(t for t in TRANSITIONS["icon"] if t["property"] == prop)


def length(value: str, font_px: float | None = None) -> float:
    """'<n>px' / '<n>em' / '<n>rem' -> px; em at ``font_px`` (default: @emSize)."""
    base = root_px()
    fpx = base if font_px is None else font_px
    v = value.strip()
    for unit, factor in (("rem", base), ("em", fpx), ("px", px_unit(value))):
        if v.endswith(unit):
            return round(float(v[:-len(unit)]) * factor, 4)
    raise ValueError(f"not a length: {value!r}")


def _c(name: str) -> QColor:
    return colour(T[name])


def font_px(size: str | None = None) -> float:
    return length(T[size or "medium"])


def icon_width(fpx: float) -> float:
    return length(T["iconWidth"], fpx)


# -- the cascade ---------------------------------------------------------------

@dataclass(frozen=True)
class Shadow1:
    """One text-shadow layer; ``blur`` is always 0 in rating.css."""
    x: float
    y: float
    colour: QColor

    def css(self) -> str:
        return f"{_rgb(self.colour)} {self.x:g}px {self.y:g}px 0px"


def _rgb(c: QColor) -> str:
    """Chromium's computed colour text: rgb() when opaque, rgba() otherwise."""
    if c.alpha() == 255:
        return f"rgb({c.red()}, {c.green()}, {c.blue()})"
    return css_colour(c)


@dataclass(frozen=True)
class IconStyle:
    """The computed style of one icon."""
    color: QColor
    gradient: tuple[QColor, QColor, float] | None   # background-image: left, right, --full
    clip_text: bool                                  # background-clip: text
    shadows: tuple[Shadow1, ...]                     # text-shadow (empty: none)
    stroke_width: float
    stroke_color: QColor
    opacity: float
    background: QColor = field(default_factory=lambda: QColor(0, 0, 0, 0))

    def gradient_css(self) -> str:
        if self.gradient is None:
            return "none"
        a, b, full = self.gradient
        pct = f"{round(full * 100, 4):g}%"
        return (f"linear-gradient(to right, {_rgb(a)} 0%, {_rgb(a)} {pct}, "
                f"{_rgb(b)} {pct}, {_rgb(b)} 100%)")

    def shadow_css(self) -> str:
        return ", ".join(s.css() for s in self.shadows) or "none"


@dataclass(frozen=True)
class Rule:
    """One selector of rating.css: ``spec`` is its class count (all are class-only), ``when``
    its condition on (active, partial, selected, root_selected, colour)."""
    spec: int
    when: Callable[[bool, bool, bool, bool, str | None], bool]
    decls: dict


def _shadow4(c: QColor) -> tuple[Shadow1, ...]:
    w = length(T["shadowWidth"])
    return (Shadow1(0, -w, c), Shadow1(-w, 0, c), Shadow1(0, w, c), Shadow1(w, 0, c))


def _build_rules() -> list[Rule]:
    """The rules in source order: standard icon, the central override, then the colour block
    (each colour's three rules together), then the user-interactive opacities."""
    R = Rule
    # `background: <colour>` resets the image too: the gradient of a partial icon is gone.
    SELECTED = {"color": "selected", "clip": False, "gradient": None}
    SELECTED_COLOUR = {"color": "lightHover", "shadow": "hover", "stroke": "unset",
                       "clip": False, "gradient": None}
    rules = [
        R(3, lambda a, p, s, r, c: True, {"color": "inactive", "gradient": None}),    # .ui.rating .icon
        R(4, lambda a, p, s, r, c: a, {"color": "active", "gradient": None}),         # .active.icon
        R(5, lambda a, p, s, r, c: p and a, {"gradient": "active"}),                  # .icon.partial.active
        R(7, lambda a, p, s, r, c: p and a,                                           # .ui.ui.ui.rating ...
          {"clip": True, "color": "transparent", "shadow": "none"}),
        R(4, lambda a, p, s, r, c: s, SELECTED),                                      # .icon.selected
        R(5, lambda a, p, s, r, c: s and a, SELECTED),
        R(6, lambda a, p, s, r, c: s and p and a, SELECTED),
    ]
    for name in COLOURS:
        def on(c, name=name):
            return c == name
        rules += [
            R(5, lambda a, p, s, r, c, on=on: on(c) and a,                            # .active.icon
              {"color": "light", "shadow": "base"}),
            R(5, lambda a, p, s, r, c, on=on: on(c) and s,                            # .icon.selected
              SELECTED_COLOUR),
            R(6, lambda a, p, s, r, c, on=on: on(c) and s and a,
              SELECTED_COLOUR),
            R(7, lambda a, p, s, r, c, on=on: on(c) and s and p and a,
              SELECTED_COLOUR),
            R(6, lambda a, p, s, r, c, on=on: on(c) and p and a,                      # .icon.partial.active
              {"gradient": "light", "stroke": "base"}),
        ]
    rules += [
        R(5, lambda a, p, s, r, c: r and a, {"opacity": "interactiveActiveIconOpacity"}),
        R(4, lambda a, p, s, r, c: s, {"opacity": "interactiveSelectedIconOpacity"}),
    ]
    return rules


RULES: list[Rule] = _build_rules()


def resolve_icon(active: bool = False, partial: bool = False, selected: bool = False,
                 root_selected: bool = False, colour_name: str | None = None,
                 full: float = 0.0) -> IconStyle:
    """The cascade of rating.css for one icon: per property the matching rule with the
    highest specificity wins, a later one among equals. ``full`` is `--full` (0..1)."""
    won: dict[str, tuple[tuple[int, int], object]] = {}
    for order, rule in enumerate(RULES):
        if rule.when(active, partial, selected, root_selected, colour_name):
            for prop, value in rule.decls.items():
                if prop not in won or (rule.spec, order) >= won[prop][0]:
                    won[prop] = ((rule.spec, order), value)
    pick = {k: v for k, (_, v) in won.items()}
    names = _site_names(colour_name) if colour_name else None

    def pal(key: str) -> QColor:
        if key == "inactive":
            return _c("inactiveColor")
        if key == "active":
            return _c("activeColor")
        if key == "selected":
            return _c("selectedColor")
        if key == "transparent":
            return QColor(0, 0, 0, 0)
        assert names is not None
        return _c(names[("base", "light", "hover", "lightHover").index(key)])

    color = pal(pick["color"])
    gradient = None
    if pick.get("gradient") is not None:
        gradient = (pal(pick["gradient"]), _c("inactiveColor"), full)
    shadow_kind = pick.get("shadow", "none")
    shadows = () if shadow_kind == "none" else _shadow4(pal(shadow_kind))
    stroke = pick.get("stroke")
    if stroke == "base":
        sw, sc = STROKE_WIDTH, pal("base")
    else:  # `unset` is `inherit` of the rating's own (zero width, `currentcolor`) stroke
        sw, sc = 0.0, color
    opacity = float(T[pick["opacity"]]) if "opacity" in pick else 1.0
    return IconStyle(color, gradient, bool(pick.get("clip", False)), shadows, sw, sc, opacity)


def mix_style(a: IconStyle, b: IconStyle, t: float) -> IconStyle:
    """A transition in flight (``t`` 0..1, already eased): the colour, the text-shadow and
    the opacity interpolate. The background image (a gradient to `none` has no in-between), the
    `background-clip` and the text stroke are not interpolable or not in the transition list,
    so they take the end value at once, as Chromium does (measured: a partial icon that becomes
    `selected` is invisible from the first frame)."""
    def shadow_list(s: IconStyle, other: IconStyle) -> tuple[Shadow1, ...]:
        if s.shadows or not other.shadows:
            return s.shadows
        return tuple(Shadow1(0.0, 0.0, QColor(0, 0, 0, 0)) for _ in other.shadows)

    sa, sb = shadow_list(a, b), shadow_list(b, a)
    shadows = tuple(Shadow1(x.x + (y.x - x.x) * t, x.y + (y.y - x.y) * t,
                            mix(x.colour, y.colour, t))
                    for x, y in zip(sa, sb)) if len(sa) == len(sb) else b.shadows
    return replace(b, color=mix(a.color, b.color, t), shadows=shadows,
                   opacity=a.opacity + (b.opacity - a.opacity) * t)


# -- the module's class state ---------------------------------------------------

def classes_for(rating: float, n: int) -> tuple[list[bool], int, float]:
    """`set.rating`: (active flags, partial index or -1, filled fraction)."""
    active = [False] * n
    partial, full = -1, 0.0
    if rating > 0:
        idx = math.floor(rating - 1 if rating - 1 >= 0 else 0)
        if idx < n:  # `$icon.eq(idx)` is empty beyond the last icon: nothing is marked
            for i in range(idx + 1):
                active[i] = True
            if rating % 1 != 0:
                p = idx if rating <= 1 else idx + 1
                if p < n:
                    partial, full = p, (rating % 1)
                    active[p] = True
    return active, partial, full


# -- the widget -------------------------------------------------------------------

class Rating(BoxWidget):
    """`.ui.rating`: ``max_rating`` icons, ``rating`` of them active."""

    rated = Signal(float)   # the module's onRate: every set_rating except the initial one
    clicked = Signal()      # a click on an icon

    def __init__(self, max_rating: int = 4, rating: float = 0.0, icon: str = "star",
                 colour_name: str | None = None, size: str | None = None,
                 clearable: bool | str = "auto", disabled: bool = False,
                 parent: QWidget | None = None):
        super().__init__(parent)
        if icon not in GLYPHS:
            raise ValueError(f"no glyph for the {icon!r} icon (ported: {sorted(GLYPHS)})")
        if colour_name is not None and colour_name not in COLOURS:
            raise ValueError(f"unknown colour {colour_name!r}")
        if size is not None and size not in SIZES:
            raise ValueError(f"unknown size {size!r}")
        self._icon, self._colour, self._size = icon, colour_name, size
        self._n = max_rating
        self._clearable = clearable
        self._disabled = disabled
        self._hover = -1          # the icon the pointer is over (-1: none)
        self._pressed = -1
        self._selected_through = -1   # `.selected` marks icons 0..this (-1: none)
        self._root_selected = False
        self._active, self._partial, self._full = [False] * max_rating, -1, 0.0
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # the module has no keyboard handling
        self._glyphs: dict[tuple, QImage] = {}
        self._anims: list[_IconTrack] = [_IconTrack(self, i) for i in range(max_rating)]
        self._apply(rating)
        for t in self._anims:
            t.settle()

    # -- the module's API -----------------------------------------------------------
    def max_rating(self) -> int:
        return self._n

    def rating(self) -> int:
        """`get rating`: the number of `active` icons (a partial icon counts)."""
        return sum(self._active)

    def partial_index(self) -> int:
        return self._partial

    def partial_fraction(self) -> float:
        return self._full

    def active_flags(self) -> list[bool]:
        return list(self._active)

    def selected_count(self) -> int:
        return self._selected_through + 1

    def set_rating(self, rating: float) -> None:
        """`set rating`: marks the icons, clears every `selected`, and fires ``rated``."""
        self._apply(rating)
        self.rated.emit(rating)

    def clear_rating(self) -> None:
        self.set_rating(0)

    def _apply(self, rating: float) -> None:
        self._selected_through, self._root_selected = -1, False
        self._active, self._partial, self._full = classes_for(rating, self._n)
        self._restyle()

    def is_disabled(self) -> bool:
        return self._disabled or not self.isEnabled()

    def enable(self) -> None:
        self._disabled = False
        self.update()

    def disable(self) -> None:
        """`disable`: the module adds `disabled`, which sets `pointer-events: none`."""
        self._disabled = True
        self._mouse_left()

    def can_clear(self) -> bool:
        return self._n == 1 if self._clearable == "auto" else bool(self._clearable)

    # -- styles ------------------------------------------------------------------
    def target_style(self, i: int) -> IconStyle:
        return resolve_icon(self._active[i], self._partial == i,
                            i <= self._selected_through, self._root_selected, self._colour,
                            self._full if self._partial == i else 0.0)

    def style_of(self, i: int) -> IconStyle:
        return self._anims[i].current

    def _restyle(self) -> None:
        for i, t in enumerate(self._anims):
            t.retarget(self.target_style(i))
        self.update()

    def tracks(self) -> list[QVariantAnimation]:
        return [t.anim for t in self._anims]

    # -- pointer ----------------------------------------------------------------------
    def icon_at(self, x: float, y: float) -> int:
        b = self.box_rect()
        if not (b.top() <= y < b.bottom()) or x < b.left():
            return -1
        i = int((x - b.left()) // self.icon_width())
        return i if 0 <= i < self._n else -1

    def _mouse_left(self) -> None:
        """`mouseleave` on an icon: every `selected` mark goes."""
        self._hover = -1
        self._selected_through, self._root_selected = -1, False
        self._restyle()

    def _mouse_entered(self, i: int) -> None:
        """`mouseenter` on icon ``i``: it and every icon before it become `selected`."""
        self._hover = i
        self._selected_through, self._root_selected = i, True
        self._restyle()

    def _move_to(self, i: int) -> None:
        if i == self._hover:
            return
        if self._hover >= 0:
            self._mouse_left()
        if i >= 0:
            self._mouse_entered(i)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self.is_disabled():
            return
        self._move_to(self.icon_at(event.position().x(), event.position().y()))

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover >= 0:
            self._mouse_left()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and not self.is_disabled():
            self._pressed = self.icon_at(event.position().x(), event.position().y())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and not self.is_disabled():
            pressed, self._pressed = self._pressed, -1
            i = self.icon_at(event.position().x(), event.position().y())
            if i >= 0 and i == pressed:
                self._click(i)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _click(self, i: int) -> None:
        """The module's `click` handler."""
        self.clicked.emit()
        rating = i + 1
        if self.can_clear() and self.rating() == rating:
            self.clear_rating()
        else:
            self.set_rating(rating)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._mouse_left()

    # -- geometry -----------------------------------------------------------------------
    def font_px(self) -> float:
        return font_px(self._size)

    def icon_width(self) -> float:
        return icon_width(self.font_px())

    def box_size(self) -> tuple[float, float]:
        return self._n * self.icon_width(), self.font_px()

    def sizeHint(self) -> QSize:  # noqa: N802
        w, h = self.box_size()
        return QSize(round(w), round(h))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def icon_rect(self, i: int) -> QRectF:
        """Icon ``i``'s border box in this widget's coordinates."""
        b, w = self.box_rect(), self.icon_width()
        return QRectF(b.x() + i * w, b.y(), w, self.font_px())

    def glyph_rect(self, i: int) -> QRectF:
        """The square the glyph is drawn in: the font size, centred in the icon box."""
        r, fpx = self.icon_rect(i), self.font_px()
        return QRectF(r.x() + (r.width() - fpx) / 2, r.y(), fpx, fpx)

    # -- painting -------------------------------------------------------------------------
    def _mask(self, side: int) -> QImage:
        key = (self._icon, side)
        if key not in self._glyphs:
            img = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            p = open_painter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            QSvgRenderer(str(ICON_DIR / f"{GLYPHS[self._icon]}.svg")).render(
                p, QRectF(0, 0, side, side))
            p.end()
            self._glyphs[key] = img
        return self._glyphs[key]

    @staticmethod
    def _tinted(mask: QImage, c: QColor) -> QImage:
        img = QImage(mask)
        p = open_painter(img)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(img.rect(), c)
        p.end()
        return img

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        side = max(1, round(self.font_px()))
        mask = self._mask(side)
        exposed = Exposed(event.region())
        for i in range(self._n):
            # (an em to spare: the shadows and the outline of a glyph leave its square)
            if exposed.meets(self.icon_rect(i).united(self.glyph_rect(i)), side):
                self._paint_icon(p, i, mask, side)
        p.end()

    def _paint_icon(self, p: QPainter, i: int, mask: QImage, side: int) -> None:
        s = self.style_of(i)
        g = self.glyph_rect(i)
        p.save()
        p.setOpacity(p.opacity() * s.opacity)
        for sh in s.shadows:  # text-shadow: the glyph again, offset, in the shadow colour
            if sh.colour.alpha():
                p.drawImage(QPointF(g.x() + sh.x, g.y() + sh.y), self._tinted(mask, sh.colour))
        if s.clip_text:
            if s.gradient is not None:
                p.drawImage(g.topLeft(), self._gradient_glyph(mask, s, self.icon_rect(i), g))
        else:
            p.drawImage(g.topLeft(), self._tinted(mask, s.color))
        if s.stroke_width > 0 and s.stroke_color.alpha():  # `-webkit-text-stroke`, over the fill
            p.drawImage(g.topLeft(), self._tinted(self._outline(mask, s.stroke_width), s.stroke_color))
        p.restore()

    @staticmethod
    def _outline(mask: QImage, width: float) -> QImage:
        """The glyph's edge, ``width`` wide and centred on it: the glyph grown by half the
        width minus the glyph shrunk by half of it."""
        r = width / 2
        offsets = [(r * x, r * y) for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7),
                                               (.7, -.7), (-.7, .7), (-.7, -.7))]
        grown = QImage(mask.size(), QImage.Format.Format_ARGB32_Premultiplied)
        grown.fill(Qt.GlobalColor.transparent)
        shrunk = QImage(mask)
        gp, sp = open_painter(grown), open_painter(shrunk)
        sp.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        for dx, dy in offsets:
            gp.drawImage(QPointF(dx, dy), mask)
            sp.drawImage(QPointF(dx, dy), mask)
        gp.drawImage(0, 0, mask)
        gp.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        gp.drawImage(0, 0, shrunk)
        gp.end()
        sp.end()
        return grown

    @staticmethod
    def _gradient_glyph(mask: QImage, s: IconStyle, box: QRectF, g: QRectF) -> QImage:
        """The glyph filled with the icon box's two-colour gradient (hard edge at --full)."""
        left, right, full = s.gradient
        img = QImage(mask.size(), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        q = open_painter(img)
        edge = box.x() + full * box.width() - g.x()
        q.fillRect(QRectF(0, 0, max(edge, 0), img.height()), left)
        q.fillRect(QRectF(max(edge, 0), 0, img.width(), img.height()), right)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        q.drawImage(0, 0, mask)
        q.end()
        return img

    # -- state the harness reads ------------------------------------------------------------
    def state(self) -> str:
        return f"hover-{self._hover + 1}" if self._hover >= 0 else "default"

    def hover_icon(self, i: int) -> None:
        """The pointer enters icon ``i`` (what a `mouseenter` does)."""
        self._move_to(i)


class _IconTrack:
    """One icon's transitioned style: `start` -> `end` over one 0..1 animation, restarted from
    the current value whenever the target changes (as CSS transitions do)."""

    def __init__(self, owner: Rating, index: int):
        self.owner, self.index = owner, index
        self.start = self.end = self.current = owner.target_style(index)
        spec = _spec("color")   # one animation drives every property: they share one timing
        self.anim = animation(owner)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(round(ms(T.get(spec["duration"], spec["duration"]))))
        self.anim.setEasingCurve(easing_curve(T.get(spec["easing"], spec["easing"])))
        self.anim.valueChanged.connect(guard(owner, self._step))

    def retarget(self, style: IconStyle) -> None:
        if style == self.end:
            return
        self.start, self.end = self.current, style
        self.anim.stop()
        self.anim.setCurrentTime(0)
        self.anim.start()

    def settle(self) -> None:
        self.anim.stop()
        self.start = self.end = self.current = self.end

    def _step(self, t) -> None:
        self.current = mix_style(self.start, self.end, float(t))
        self.owner.update()


# -- what the harness reads --------------------------------------------------------------------

def declared_transitions(widget: Rating) -> list[dict]:
    """Per icon part (``i1`` ...), timing read back from the live animation."""
    out = []
    for i, track in enumerate(widget._anims):
        for spec in TRANSITIONS["icon"]:
            if spec["property"] == "color":   # the live animation
                curve, duration = track.anim.easingCurve(), float(track.anim.duration())
            else:
                curve = easing_curve(T.get(spec["easing"], spec["easing"]))
                duration = float(round(ms(T.get(spec["duration"], spec["duration"]))))
            out.append({"property": spec["property"], "duration_ms": duration,
                        "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                        "bezier": bezier_of(curve), "part": f"i{i + 1}"})
    return out


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def icon_style_css(s: IconStyle) -> dict[str, str]:
    """An icon's declared values, as the harness compares them."""
    from fomantic_qt._box import plain_part
    return plain_part({
        "color": css_colour(s.color), "backgroundColor": css_colour(s.background),
        "backgroundImage": s.gradient_css(), "opacity": f"{round(s.opacity, 4):g}",
        "textShadow": s.shadow_css(), "webkitTextStrokeWidth": fmt_px(s.stroke_width),
        "webkitTextStrokeColor": css_colour(s.stroke_color),
    })


def measure(widget: Rating) -> dict:
    """Root style, and one part ``i<n>`` per icon."""
    fpx = widget.font_px()
    root = {"backgroundColor": "rgba(0, 0, 0, 0)", "color": PAGE_TEXT, "boxShadow": "none",
            "borderTopLeftRadius": "0px", "paddingTop": "0px", "paddingRight": "0px",
            "paddingBottom": "0px", "paddingLeft": "0px", "fontSize": fmt_px(fpx),
            "fontWeight": "400", "opacity": "1"}
    parts = {}
    for i in range(widget.max_rating()):
        parts[f"i{i + 1}"] = {"rect": _rect(widget.icon_rect(i)),
                              "style": icon_style_css(widget.style_of(i))}
    return {"style": root, "parts": parts, "box": _rect(widget.box_rect())}
