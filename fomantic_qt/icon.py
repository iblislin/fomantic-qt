# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Fomantic icon names drawn with Phosphor glyphs (@phosphor-icons/core 2.1.1, MIT).

The SVG files under ``fomantic_qt/icons/phosphor/<weight>/`` are copied
unmodified from the package's ``assets/`` folder; its licence is
``fomantic_qt/icons/phosphor/LICENSE``. Weight rule: Thin at 24 CSS px and
above, Regular below (thin strokes vanish at small sizes), on every screen.

A component draws its icon with ``draw()``: it makes the glyph for the pixels of the
painter's device, so an icon is as sharp as the text beside it at every scale (#101).

An application adds icons of its own with ``register(name, regular=path, thin=None)``; every
component that takes an icon name then accepts that name, with the same weight rule.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QImage, QPainter, QTransform
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import animation, guard
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import Box, BoxWidget, Memo, Shadow, lengths_of, rounded
from fomantic_qt._css import Track, bezier_of, colour, ms, px
from fomantic_qt._timing import timing
from fomantic_qt._textflow import lu_floor

ICON_DIR = Path(__file__).resolve().parent / "icons" / "phosphor"
THIN_FROM_PX = 24.0
_glyphs = Memo(64)      # (name, size, colour, ratio): the image that draw() paints

# Fomantic icon name -> Phosphor icon name.
PHOSPHOR: dict[str, str] = {
    "search": "magnifying-glass",
    "home": "house",
    "dropdown": "caret-down",
    # accordion.css re-skins `.dropdown.icon` with its own font whose glyph is a
    # right-pointing caret (rotated 90 degrees when the title is active).
    "accordion-arrow": "caret-right",
    "inbox": "tray",
    "close": "x",
    "delete": "x",     # label.css `.delete.icon`: the same glyph as `close`
    "settings": "gear",
    "notched circle": "circle-notch",
    "folder": "folder",
    "file": "file",
    "plane": "airplane",
    "like": "heart",
    "heart": "heart",       # the button.html example's icon (the same glyph as `like`)
    # breadcrumb icon dividers (`right angle icon divider`)
    "right angle": "caret-right",
    "right chevron": "caret-right",
    # step icons (`truck`, `credit card`, `info`) and a completed step's check mark
    "truck": "truck",
    "credit card": "credit-card",
    "info": "info",
    "check": "check",
    # calendar header arrows
    "chevron left": "caret-left",
    "chevron right": "caret-right",
    # input label icons (a `ui labeled input` with an icon label)
    "mail": "envelope",
    "lock": "lock",
}

# Advance width, in em, of the Font Awesome glyph Fomantic's `icons` font draws
# for each name (measured in Chromium at 1000 px). A `display: table-cell` icon
# (a header's or a list item's) is as wide as that advance when it is more than
# the `width` token, so layout needs it even though the glyph is drawn from
# Phosphor.
ADVANCE_EM: dict[str, float] = {
    "search": 1.0, "home": 1.125, "dropdown": 0.625, "settings": 1.25,
    "notched circle": 1.0, "folder": 1.0, "file": 0.75, "plane": 1.125, "like": 1.0,
    "truck": 1.25, "credit card": 1.125, "info": 0.375, "mail": 1.0, "lock": 0.875,
}


# -- an application's own icons ---------------------------------------------------
#
# ``register()`` adds a name to every component that takes an icon name (all of them test it
# with ``is_known()`` / ``require()``); the built-in table above is never changed. A registered
# icon keeps the content of its SVG files, so a later change of the working directory, or of the
# files, does not touch it.

# The advance, in em, a registered icon has where a layout needs one (a list item's, a step's or
# a statistic's icon cell, a header's icon cell, a message's icon, an input label's icon): the
# built-in glyphs carry the measured advance of Font Awesome's glyph in ``ADVANCE_EM``, which an
# application's own glyph has no counterpart for. 1 em is the width of a square glyph drawn in
# its em box, which is how Phosphor's (and most icon sets') SVGs are drawn.
REGISTERED_ADVANCE_EM = 1.0


@dataclass(frozen=True)
class _Registered:
    regular: Path                     # absolute
    thin: Path | None
    regular_svg: bytes                # the files' content when they were registered
    thin_svg: bytes | None


_REGISTRY: dict[str, _Registered] = {}


def _load(path, what: str) -> tuple[Path, bytes]:
    """The absolute path and the content of an SVG file Qt can render, or a ValueError."""
    if not isinstance(path, (str, os.PathLike)):
        raise ValueError(f"the {what} icon file must be a str or a Path, not {path!r}")
    absolute = Path(path).resolve()
    if not absolute.exists():
        raise ValueError(f"the {what} icon file {str(path)!r} does not exist")
    if not absolute.is_file():
        raise ValueError(f"the {what} icon file {str(path)!r} is not a file")
    try:
        data = absolute.read_bytes()
    except OSError as e:
        raise ValueError(f"the {what} icon file {str(path)!r} cannot be read: {e}") from e
    renderer = QSvgRenderer(QByteArray(data))
    if not renderer.isValid():
        raise ValueError(f"the {what} icon file {str(path)!r} is not an SVG file Qt can load")
    if renderer.defaultSize().isEmpty():
        raise ValueError(f"the {what} icon file {str(path)!r} is an SVG with no size "
                         "(it needs a viewBox, or a width and a height)")
    return absolute, data


def register(name: str, regular, thin=None) -> None:
    """Make ``name`` an icon name every component accepts, drawn from the SVG file ``regular``
    (a ``str`` or a ``Path``) and, from 24 CSS px up, from ``thin`` when one is given
    (``weight_for``'s rule, as for the built-in icons; without a thin file the regular one is
    used at every size).

    Only the shape of the SVG is used: it is rendered as a mask and tinted with the colour of
    the component, as the built-in glyphs are. The files are read now and their content
    remembered, so the working directory and the files may change afterwards. Registering the
    same name again with the same files does nothing. Nothing is registered at import time.

    A ``ValueError`` refuses a built-in name, an empty or non-string name, a file that does
    not exist or that Qt's SVG renderer cannot load, and a name already registered with other
    files. Where a layout needs the glyph's advance, a registered icon is
    ``REGISTERED_ADVANCE_EM`` wide.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"an icon name is a non-empty string, not {name!r}")
    if name in PHOSPHOR:
        raise ValueError(f"{name!r} is a built-in icon name and cannot be registered; "
                         "choose another name")
    reg_path, reg_svg = _load(regular, "regular")
    thin_path = thin_svg = None
    if thin is not None:
        thin_path, thin_svg = _load(thin, "thin")
    known = _REGISTRY.get(name)
    if known is not None:
        if (known.regular, known.thin) == (reg_path, thin_path):
            return
        raise ValueError(f"{name!r} is already registered with other files "
                         f"({known.regular}" + (f", {known.thin}" if known.thin else "") + ")")
    _REGISTRY[name] = _Registered(reg_path, thin_path, reg_svg, thin_svg)


def registered() -> tuple[str, ...]:
    """The names registered with ``register()``, in registration order."""
    return tuple(_REGISTRY)


def _forget(name: str) -> None:
    """Undo a registration (for tests; the library itself never unregisters)."""
    del _REGISTRY[name]
    Memo.clear_all()


def is_known(name) -> bool:
    """Whether ``name`` is a built-in icon name or one registered with ``register()``."""
    return name in PHOSPHOR or name in _REGISTRY


def require(name: str) -> None:
    """Raise the ``ValueError`` every component raises for an icon name nothing maps."""
    if not is_known(name):
        raise ValueError(f"no Phosphor glyph mapped for icon {name!r}; to use your own SVG, "
                         f"call fomantic_qt.icon.register({name!r}, regular=<path to an SVG>)")


def advance_em(name: str, missing: float | None = None) -> float:
    """The advance, in em, of the glyph a layout lays out for ``name``: the measured one of a
    built-in glyph (``ADVANCE_EM``), ``REGISTERED_ADVANCE_EM`` for a registered icon. A built-in
    glyph nobody measured is ``missing`` when that is given, else a ``KeyError``."""
    if name in ADVANCE_EM:
        return ADVANCE_EM[name]
    if name in _REGISTRY:
        return REGISTERED_ADVANCE_EM
    if missing is not None:
        return missing
    raise KeyError(name)


def weight_for(size_px: float, device_pixel_ratio: float = 1.0) -> str:
    """The weight of the glyph for a size in CSS px. The ratio changes nothing (#101): an icon has
    the same look on every screen, as a glyph of a font has."""
    return "thin" if size_px >= THIN_FROM_PX else "regular"


def svg_path(name: str, weight: str) -> Path:
    reg = _REGISTRY.get(name)
    if reg is not None:
        return reg.thin if weight == "thin" and reg.thin is not None else reg.regular
    base = PHOSPHOR[name]
    file = f"{base}.svg" if weight == "regular" else f"{base}-{weight}.svg"
    return ICON_DIR / weight / file


def _renderer(name: str, weight: str) -> QSvgRenderer:
    reg = _REGISTRY.get(name)
    if reg is None:
        return QSvgRenderer(str(svg_path(name, weight)))
    data = reg.thin_svg if weight == "thin" and reg.thin_svg is not None else reg.regular_svg
    return QSvgRenderer(QByteArray(data))


def render(name: str, size_px: int, colour: QColor, device_pixel_ratio: float = 1.0) -> QImage:
    """The glyph in ``colour`` on a clear size_px x size_px image.

    Phosphor's SVGs fill with ``currentColor``; the glyph is rendered as a
    mask and then tinted, so no SVG is edited. A registered icon (``register``) is
    rendered the same way.
    """
    phys = round(size_px * device_pixel_ratio)
    renderer = _renderer(name, weight_for(size_px))
    img = QImage(phys, phys, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    p = open_painter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(p, QRectF(0, 0, phys, phys))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(img.rect(), colour)
    p.end()
    img.setDevicePixelRatio(device_pixel_ratio)
    return img


def _device_ratio(p: QPainter) -> float:
    """The device pixels of one CSS px where ``p`` paints: what its device adds to its own
    transform. (Not ``devicePixelRatioF()`` of the device: that is the widget's screen, also while
    the widget is rendered into an image with another ratio. And without the painter's own scale: a
    popup that grows would ask for another image in each frame.)"""
    def scale(t: QTransform) -> float:
        return math.hypot(t.m11(), t.m12())
    own = scale(p.worldTransform()) if p.worldMatrixEnabled() else 1.0
    return round(scale(p.deviceTransform()) / own, 4) if own else 1.0


def draw(p: QPainter, pos: QPointF, name: str, size_px: int, colour: QColor) -> None:
    """The glyph ``size_px`` CSS px wide with its top left corner at ``pos``, sharp on the painter's
    device.

    At the ratio 1 this is ``p.drawImage(pos, render(...))``. At another ratio the image has the
    device's pixels, and it is drawn pixel for pixel at the nearest whole one: without smoothing, or
    each pixel is a mixture of two. A painter that is turned by an angle that is not a quarter turn,
    or that scales, draws it smoothly at its exact place."""
    ratio = _device_ratio(p)
    img = _glyphs.get((name, size_px, colour.getRgbF(), ratio),
                      lambda: render(name, size_px, colour, ratio))
    if ratio == 1.0:
        p.drawImage(pos, img)
        return
    centre = pos + QPointF(size_px / 2, size_px / 2)
    to_device = p.deviceTransform()
    turned = min(abs(to_device.m11()), abs(to_device.m12())) > 1e-6
    scaled = abs(math.hypot(to_device.m11(), to_device.m12()) - ratio) > 1e-3
    side = float(size_px) if turned or scaled else img.width() / ratio
    smooth = p.testRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, turned or scaled)
    p.drawImage(QRectF(centre.x() - side / 2, centre.y() - side / 2, side, side), img)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, smooth)


# -- the `i.icon` element -------------------------------------------------------
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
# Keys are the LESS variable names in the icon's scope (site.variables then
# icon.variables). Lengths in em are relative to the icon's own font size.

COLOURS = ("red", "orange", "yellow", "olive", "green", "teal", "blue", "violet",
           "purple", "pink", "brown", "grey", "black")
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "disabledOpacity": "0.45",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "width": "1.18em",
    "height": "1em",
    "distanceFromText": "0.25rem",
    "opacity": "1",
    "linkOpacity": "0.8",
    "loadingDuration": "2s",
    "circularSize": "2em",
    "borderedSize": "2em",
    "circularShadow": "0 0 0 0.1em rgba(0, 0, 0, 0.1) inset",
    "borderedShadow": "0 0 0 0.1em rgba(0, 0, 0, 0.1) inset",
    "mini": "0.4em", "tiny": "0.5em", "small": "0.75em", "medium": "1em",
    "large": "1.5em", "big": "2em", "huge": "4em", "massive": "8em",
    "white": "#ffffff",
    "red": "#db2828", "orange": "#f2711c", "yellow": "#fbbd08", "olive": "#b5cc18",
    "green": "#21ba45", "teal": "#00b5ad", "blue": "#2185d0", "violet": "#6435c9",
    "purple": "#a333c8", "pink": "#e03997", "brown": "#a5673f", "grey": "#767676",
    "black": "#1b1c1d",
}
CIRCULAR_RADIUS_EM = 500.0     # `border-radius: 500em !important` is a literal in icon.less

# Machine-readable animation table (tier 3). `i.link.icon:not(.disabled)` fades
# opacity on hover; the loading spin is a keyframe animation (`loader`, linear,
# infinite) that tier 3 samples as frames, not as a declared transition.
TRANSITIONS: list[dict] = [
    {"property": "opacity", "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0},
]


def _len(value: str, font_px: float, root_px: float) -> float:
    """A token length in px: px, em (of ``font_px``) or rem."""
    v = value.strip()
    if v == "0":
        return 0.0
    if v.endswith("rem"):
        return float(v[:-3]) * root_px
    if v.endswith("em"):
        return float(v[:-2]) * font_px
    return px(v)


def width_em() -> float:
    """The `width` token (1.18em) as a factor of the icon's font size."""
    return _len(TOKENS["width"], 1.0, 1.0)


def cell_width(name: str, font_px: float) -> float:
    """Width of an icon that is a table cell: the `width` token, or the glyph's
    advance rounded to whole pixels (a browser's hinted advance) when that is more."""
    return max(lu_floor(width_em() * font_px), float(int(advance_em(name) * font_px + 0.5)))


def _shadow(value: str, font_px: float) -> Shadow:
    """'x y blur spread rgba(...) inset' with em lengths -> Shadow in px."""
    inset = "inset" in value.split()
    head, _, rest = value.replace("inset", " ").partition("rgba")
    lengths = [_len(t, font_px, font_px) for t in head.split()]
    lengths += [0.0] * (4 - len(lengths))
    return Shadow(lengths[0], lengths[1], lengths[2], lengths[3],
                  colour("rgba" + rest.strip()), inset=inset)


@dataclass
class IconStyle:
    box: Box
    width: float           # border box
    height: float
    margin_right: float


def resolve(colour_name: str | None = None, size: str = "medium", shape: str | None = None,
            inverted: bool = False, disabled: bool = False, link: bool = False,
            state: str = "default", context_px: float | None = None) -> IconStyle:
    """icon.css's cascade for one variant x state, flattened.

    ``shape``: None, ``circular`` or ``bordered``. ``context_px`` is the font
    size the icon sits in (default: ``emSize``); sizes scale it. ``inverted``
    is ported without a colour only.
    """
    T = TOKENS
    if size not in SIZES:
        raise ValueError(f"unknown icon size {size!r}")
    if colour_name is not None and colour_name not in COLOURS:
        raise ValueError(f"unknown colour {colour_name!r}")
    if shape not in (None, "circular", "bordered"):
        raise ValueError(f"unknown icon shape {shape!r}")
    if inverted and colour_name:
        raise ValueError("coloured inverted icons are not ported")
    em_px = px(T["emSize"])
    ctx = em_px if context_px is None else context_px
    fs = ctx * _len(T[size], 1.0, 1.0)
    colour_ = colour(T[colour_name]) if colour_name else colour(T["textColor"])
    background = QColor(0, 0, 0, 0)
    shadows: list[Shadow] = []
    radius = 0.0
    padding = (0.0, 0.0, 0.0, 0.0)
    w, h = lu_floor(_len(T["width"], fs, em_px) ), lu_floor(_len(T["height"], fs, em_px))
    if shape:
        side = _len(T["circularSize" if shape == "circular" else "borderedSize"], fs, em_px)
        w = h = lu_floor(side)
        pad = (side - _len(T["height"], fs, em_px)) / 2
        padding = (pad, 0.0, pad, 0.0)
        shadows = [_shadow(T["circularShadow" if shape == "circular" else "borderedShadow"],
                           fs)]
        if shape == "circular":
            radius = CIRCULAR_RADIUS_EM * fs
    if inverted:
        colour_ = colour(T["white"])
        if shape:   # `i.inverted.circular.icon`: dark disc, no ring
            background, shadows = colour(T["black"]), []
    opacity = float(T["opacity"])
    if link and not disabled:
        opacity = float(T["opacity"]) if state == "hover" else float(T["linkOpacity"])
    if disabled:
        opacity = float(T["disabledOpacity"])
    box = Box(background=background, color=colour_, padding=padding, radius=radius,
              shadows=shadows, opacity=opacity, font_px=fs, font_weight=400)
    return IconStyle(box, w, h, _len(T["distanceFromText"], fs, em_px))


def glyph_matrix(angle_deg: float) -> str:
    """CSS `transform` text of a rotation about the box centre."""
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)

    def n(v: float) -> str:
        return f"{round(v, 6) + 0.0:g}"   # + 0.0: never "-0"
    return f"matrix({n(c)}, {n(s)}, {n(-s)}, {n(c)}, 0, 0)"


def inset_ring(rect: QRectF, radius: float, spread: float):
    """A blur-free inset box-shadow: the shape minus itself shrunk by ``spread``."""
    inner = rounded(rect.adjusted(spread, spread, -spread, -spread), max(radius - spread, 0.0))
    return rounded(rect, radius).subtracted(inner)


class Icon(BoxWidget):
    """`i.icon`: a Phosphor glyph in the icon's box.

    The widget is the CSS border box plus the room a spinning (``loading``)
    glyph needs. ``link`` fades opacity on hover.
    """

    def __init__(self, name: str = "search", colour: str | None = None, size: str = "medium",
                 shape: str | None = None, inverted: bool = False, disabled: bool = False,
                 loading: bool = False, link: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        require(name)
        self.name = name
        self.variant = dict(colour_name=colour, size=size, shape=shape, inverted=inverted,
                            disabled=disabled, link=link)
        self.loading = loading
        self._hovered = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, link and not disabled)
        self.setEnabled(not disabled)
        s = self.style_now()
        spill = (math.ceil(math.hypot(s.width, s.height) / 2 - min(s.width, s.height) / 2)
                 if loading else 0)
        self.margins = (float(spill),) * 4
        self._opacity = Track(self, "opacity", s.box.opacity,
                              timing("icon.opacity", ms(TOKENS["defaultDuration"]),
                                     TOKENS["defaultEasing"]), self.update)
        self._spin = animation(self)
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(1.0)
        timing("icon.loading", ms(TOKENS["loadingDuration"]), "straight").apply(self._spin)
        self._spin.setLoopCount(-1)
        self._spin.valueChanged.connect(guard(self, self._turned, sender=self._spin))

    def _turned(self, _value) -> None:
        self.update()

    # A spinning icon turns only while it is on screen: an infinite animation on a
    # widget nobody can see would keep ticking for the life of the process.
    def showEvent(self, event) -> None:
        if self.loading and self._spin.state() == QVariantAnimation.State.Stopped:
            self._spin.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        if self.loading:
            self._spin.stop()
        super().hideEvent(event)

    # -- state ------------------------------------------------------------
    def state(self) -> str:
        if self.variant["disabled"]:
            return "disabled"
        return "hover" if self.variant["link"] and self._hovered else "default"

    def style_now(self) -> IconStyle:
        return resolve(**self.variant, state="hover" if self._hovered else "default")

    def tracks(self) -> list[Track]:
        return [self._opacity] if self.variant["link"] else []

    def animations(self) -> list:
        return [t.anim for t in self.tracks()] + ([self._spin] if self.loading else [])

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._opacity.retarget(self.style_now().box.opacity)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._opacity.retarget(self.style_now().box.opacity)
        super().leaveEvent(event)

    def angle(self) -> float:
        """Rotation of the glyph now, in degrees (the `loader` keyframes)."""
        return 360.0 * float(self._spin.currentValue()) if self.loading else 0.0

    def transform_css(self) -> str:
        return glyph_matrix(self.angle()) if self.loading else "none"

    # -- geometry ---------------------------------------------------------
    def sizeHint(self) -> QSize:
        # (no state changes the size)
        s = lengths_of(self, Icon, resolve, (TOKENS,), **self.variant)
        t, r, b, left = self.margins
        return QSize(round(left + s.width + r), round(t + s.height + b))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- painting ---------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        b = s.box
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setOpacity(self._opacity.value)
        rect = self.box_rect()
        radius = min(b.radius, min(rect.width(), rect.height()) / 2)
        shape = rounded(rect, radius)
        if b.background.alpha():
            p.fillPath(shape, b.background)
        for sh in b.shadows:
            if sh.inset:
                p.fillPath(inset_ring(rect, radius, sh.spread), sh.colour)
        size = max(round(b.font_px), 1)
        p.save()
        p.translate(rect.center())
        p.rotate(self.angle())
        draw(p, QPointF(-size / 2, -size / 2), self.name, size, b.color)
        p.restore()
        p.end()


def declared_transitions(widget: Icon) -> list[dict]:
    """Read the timing back from the live QVariantAnimation (tier 3)."""
    out = []
    for spec, track in zip(TRANSITIONS, widget.tracks(), strict=False):
        curve = track.anim.easingCurve()
        out.append({"property": spec["property"], "duration_ms": float(track.anim.duration()),
                    "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                    "bezier": bezier_of(curve)})
    return out
