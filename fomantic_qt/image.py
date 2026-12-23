# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.image`: the sizes mini to massive, `rounded`, `circular`, `bordered`,
`fluid`, `avatar`, `spaced`, `floated`, `centered`, `disabled`, `hidden`, an `<img>`
or a `<div class="ui image">` around one, and a `ui images` group of them.

Every visual value comes from ``TOKENS`` (the image's LESS scope: site.variables then
image.variables). Fomantic declares no transition or animation for an image, so there is
no transition table.

An image paints nothing of its own but the picture: scaled into its content box, clipped
to the border radius, with a 1 px border drawn over its edge and `disabled` blending it
to 45 %. What the CSS decides is its box: a width (a size class, `2em` for an avatar,
100 % for `fluid`, else the picture's own width), a height that follows the picture's
aspect ratio, margins, and where the box sits (`float`, auto margins, the line box of a
group). ``Image`` is the containing block holding one image or one group, ``width`` wide.

Supported classes (anything else is refused): `mini` ... `massive`, `rounded`,
`circular`, `bordered`, `fluid`, `avatar`, `spaced`, `left spaced`, `right spaced`,
`left floated`, `right floated`, `centered`, `disabled`, `hidden`, `transition` (with
`hidden`: `visibility: hidden` keeps the space), `inline` and `top` / `middle` /
`bottom aligned` (all inline-block). A `middle`-aligned inline-block that is shorter than
the 20 px line box it sits in is refused: where it lands depends on the font's x-height.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import Box, BoxWidget, Exposed, paint_box, rounded
from fomantic_qt._css import colour, mark_px, px_unit
from fomantic_qt.config import css_px, root_px
from fomantic_qt._snap import snap
from fomantic_qt._textflow import lu_floor

__all__ = ["Image", "ImageStyle", "TOKENS", "SIZES", "resolve", "layout", "BORDER_WIDTH",
           "BORDER_COLOUR"]

SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "placeholderColor": "transparent",
    "disabledOpacity": "0.45",
    "circularRadius": "500rem",
    "roundedBorderRadius": "0.3125em",
    "imageHorizontalMargin": "0.25rem",
    "imageVerticalMargin": "0.5rem",
    "avatarSize": "2em",
    "avatarMargin": "0.25em",
    "spacedDistance": "0.5em",
    "floatedHorizontalMargin": "1em",
    "floatedVerticalMargin": "1em",
    "miniWidth": "35px", "tinyWidth": "80px", "smallWidth": "150px", "mediumWidth": "300px",
    "largeWidth": "450px", "bigWidth": "600px", "hugeWidth": "800px", "massiveWidth": "960px",
    "mini": "0.78571429rem", "tiny": "0.85714286rem", "small": "0.92857143rem",
    "medium": "1rem", "large": "1.14285714rem", "big": "1.28571429rem",
    "huge": "1.42857143rem", "massive": "1.71428571rem",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "bigWidth", "hugeWidth", "largeWidth", "massiveWidth", "mediumWidth",
        "miniWidth", "smallWidth", "tinyWidth")
# `@imageBorder: 1px solid rgba(0, 0, 0, 0.1)`, a three-part value the harness cannot compare as one
# token; image.css's `.ui.bordered.image` rules and tests/test_image.py pin it.
BORDER_WIDTH = 1.0
BORDER_COLOUR = "rgba(0, 0, 0, 0.1)"
STRUT = 20.0   # a line of 14 px text: `line-height: 1.4285em`, which an `images` group inherits
# A `middle`-aligned inline-block of this height or more has its top above the line's strut
# (measured: 28 px and 37.5 px sit at the line top, 8.75 px 7 px below it); shorter ones are refused.
MIN_INLINE_BLOCK = 24.0

_OK = {"ui", "image", "images", "rounded", "circular", "bordered", "fluid", "avatar",
       "spaced", "left", "right", "floated", "centered", "disabled", "hidden", "transition",
       "inline", "top", "middle", "bottom", "aligned", *SIZES}


def _len(value: str, font_px: float) -> float:
    v = value.strip()
    root = root_px()
    for unit, base in (("rem", root), ("em", font_px), ("px", px_unit(value))):
        if v.endswith(unit):
            return round(float(v[:-len(unit)]) * base, 6)
    raise ValueError(f"not a length: {value!r}")


def _has(cls: str, needle: str) -> bool:
    return needle in cls


def _tok(cls: str, token: str) -> bool:
    return token in cls.split()


@dataclass
class ImageStyle:
    """One image element's (or group's) computed style."""
    display: str
    width: float | None            # the border-box width, None: the picture's own
    height: float | None           # the border-box height, None: from the aspect ratio
    font_px: float
    margin: tuple[float, float, float, float]       # top right bottom left
    auto_margins: bool             # `margin-left` and `-right` are `auto`
    float_: str
    vertical_align: str
    border_width: float
    border_colour: QColor
    radius: float                  # as declared (`500rem` is 7000 px)
    overflow: str
    opacity: float
    visibility: str
    max_width: str = "100%"
    fluid: bool = False


def resolve(cls: str, kind: str = "img", last_child: bool = True) -> ImageStyle:
    """image.css's cascade for one class attribute, flattened.

    ``kind``: `img` (an `<img class="ui image">`), `div` (a `<div class="ui image">` around
    an `<img>`; the border and radius rules of its picture are in ``resolve_inner``) or
    `child` (an `<img class="image">` of a `ui images` group, ``cls`` being the group's).
    """
    bad = sorted(set(cls.split()) - _OK)
    if bad:
        raise ValueError(f"unsupported image class {bad} in {cls!r}")
    T = TOKENS
    group = kind == "child"
    em = root_px()
    size = next((s for s in SIZES if _tok(cls, s)), None)
    font_px = _len(T[size], em) if size else 0.0 if group else em   # `.ui.images { font-size: 0 }`
    display = "inline-block" if (kind == "div" or group) else "block"
    width: float | None = None
    height: float | None = None
    fluid = False
    margin = [0.0, 0.0, 0.0, 0.0]
    auto = False
    float_ = "none"
    valign = "middle" if not group else "baseline"
    if group:
        margin = [0.0, _len(T["imageHorizontalMargin"], em), _len(T["imageVerticalMargin"], em),
                  _len(T["imageHorizontalMargin"], em)]
    if _tok(cls, "inline") or any(_has(cls, f"{w} aligned") for w in ("top", "middle", "bottom")):
        display = "inline-block"
    for word in ("top", "middle", "bottom"):
        if _has(cls, f"{word} aligned"):
            valign = word
    if _tok(cls, "fluid"):
        display, width, height, fluid = "block", -1.0, None, True       # `width: 100%`
    radius = 0.0
    overflow = "visible" if kind == "div" else "clip"      # the user agent's `img { overflow: clip }`
    if _tok(cls, "rounded"):
        radius = _len(T["roundedBorderRadius"], font_px)
    if _tok(cls, "circular"):
        radius = _len(T["circularRadius"], font_px)
        overflow = "clip" if group else "hidden"
    if _tok(cls, "avatar"):
        display = "inline-block"
        margin[1] = _len(T["avatarMargin"], font_px)
        width = height = _len(T["avatarSize"], font_px)
        radius = _len(T["circularRadius"], font_px)
    if _tok(cls, "spaced") or _has(cls, "left spaced") or _has(cls, "right spaced"):
        d = _len(T["spacedDistance"], font_px)
        display = "inline-block"
        margin[3] = margin[1] = d
        if _has(cls, "left spaced"):
            margin[1] = 0.0
        if _has(cls, "right spaced"):
            margin[3] = 0.0
    if _tok(cls, "floated"):
        float_ = "right" if _has(cls, "right floated") else "left"
        display = "block"                                               # a float is blockified
        hm, vm = (_len(T["floatedHorizontalMargin"], font_px),
                  _len(T["floatedVerticalMargin"], font_px))
        if float_ == "left":
            margin[1], margin[2] = hm, vm
        else:
            margin[1], margin[2], margin[3] = 0.0, vm, hm
        if last_child:
            margin[2] = 0.0                                             # `.ui.floated.image:last-child`
    if _tok(cls, "centered") and not group:
        display = "block"
        auto = True
    if size:
        width, height, fluid = _len(T[f"{size}Width"], em), None, False
    visibility = "visible"
    if _tok(cls, "hidden"):
        if _tok(cls, "transition"):
            display, visibility = "block", "hidden"
        else:
            display = "none"
    bordered = _tok(cls, "bordered") and (kind == "img" or group)
    return ImageStyle(display, width, height, font_px, tuple(margin), auto, float_, valign,
                      BORDER_WIDTH if bordered else 0.0, colour(BORDER_COLOUR), radius, overflow,
                      float(T["disabledOpacity"]) if _tok(cls, "disabled") else 1.0, visibility,
                      max_width="none" if group else "100%", fluid=fluid)


def resolve_inner(cls: str) -> ImageStyle:
    """The `<img>` inside a `<div class="ui image">`: `display: block; max-width: 100%;
    height: auto`, the border of `.ui.bordered.image img`, the radius of `.ui.rounded.image > *`
    and `.ui.circular.image > *`, the avatar's, and the wrapper's font size."""
    outer = resolve(cls, "div")
    return ImageStyle("block", None, None, outer.font_px, (0.0,) * 4, False, "none", "baseline",
                      BORDER_WIDTH if _tok(cls, "bordered") else 0.0, colour(BORDER_COLOUR),
                      outer.radius, "clip", 1.0, "visible")


# -- layout -----------------------------------------------------------------------------

@dataclass
class Box_:
    """A laid-out element: its border box in the containing block's content coordinates."""
    x: float
    y: float
    width: float
    height: float
    style: ImageStyle
    margin_left: float = 0.0
    margin_right: float = 0.0
    inner: Box_ | None = None        # the `<img>` inside a `<div class="ui image">`


@dataclass
class ImageLayout:
    elements: list[Box_]             # the images (a group's pictures), in document order
    group: Box_ | None               # a `ui images` group's own box
    height: float                    # the containing block's content height


def _fit(style: ImageStyle, natural: tuple[int, int], available: float,
         width: float | None = None) -> tuple[float, float]:
    """(border-box width, border-box height) of a picture with the style's width rules."""
    nw, nh = natural
    b = style.border_width
    if width is None:
        width = available if style.fluid else style.width if style.width is not None else nw + 2 * b
    width = min(width, available)                                  # `max-width: 100%`
    if style.height is not None and style.width is not None and not style.fluid:
        return width, style.height                                 # an avatar: `height: 2em`
    return width, lu_floor((width - 2 * b) * nh / nw) + 2 * b


def _element(cls: str, kind: str, natural: tuple[int, int], available: float, y: float) -> Box_:
    st = resolve(cls, kind)
    if st.display == "none":
        return Box_(0.0, y, 0.0, 0.0, st)
    inner = None
    if kind == "img":
        w, h = _fit(st, natural, available)
    else:
        inner_style = resolve_inner(cls)
        w = min(st.width if st.width is not None else natural[0] + 2 * inner_style.border_width,
                available)
        iw, ih = _fit(inner_style, natural, w)
        h, inner = ih, Box_(0.0, y, iw, ih, inner_style)
    ml, mr = st.margin[3], st.margin[1]
    if st.auto_margins:
        ml = mr = lu_floor((available - w) / 2)
    x = available - w - mr if st.float_ == "right" else ml
    if st.display == "inline-block" and st.vertical_align == "middle" and h < MIN_INLINE_BLOCK:
        raise ValueError(f"an inline-block image {h:g} px tall sits inside the 20 px line box: "
                         f"where depends on the font's x-height (not ported)")
    if inner is not None:
        inner.x = x
    return Box_(x, y, w, h, st, ml, mr, inner)


def layout(classes: tuple[str, ...] | str, kind: str, natural: tuple[int, int], count: int = 1,
           available: float = 1369.0) -> ImageLayout:
    """The boxes of ``classes`` (one `<img>` per class attribute, stacked as blocks; or one
    `<div class="ui image">` around a picture), or of a `ui images` group of ``count``
    pictures, in a containing block ``available`` px wide (a group: the wrapper's content
    box, which the group's own side margins extend)."""
    if kind == "images":
        return _group(classes if isinstance(classes, str) else classes[0], natural, count,
                      available)
    out: list[Box_] = []
    y = 0.0
    for cls in ([classes] if isinstance(classes, str) else classes):
        e = _element(cls, kind, natural, available, y)
        out.append(e)
        if e.style.display != "none":
            y += e.height + e.style.margin[0] + e.style.margin[2]
    return ImageLayout(out, None, y)


def _group(cls: str, natural: tuple[int, int], count: int, available: float) -> ImageLayout:
    st = resolve(cls, "child")
    hm = _len(TOKENS["imageHorizontalMargin"], root_px())
    vm = _len(TOKENS["imageVerticalMargin"], root_px())
    width = available + 2 * hm
    sizes = [_fit(st, natural, width) for _ in range(count)]
    centered = _tok(cls, "centered")
    if centered:
        st.display = "block"                           # a flex item is blockified
    lines: list[list[int]] = []
    used = 0.0
    for i, (w, _) in enumerate(sizes):
        outer = w + 2 * hm
        if lines and used + outer <= width + 1e-9:
            lines[-1].append(i)
            used += outer
        else:
            lines.append([i])
            used = outer
    boxes: list[Box_] = [None] * count    # type: ignore[list-item]
    y = 0.0
    for line in lines:
        if centered:                                   # `display: flex; justify-content: center`
            above, below = max(sizes[i][1] + vm for i in line), 0.0
            free = width - sum(sizes[i][0] + 2 * hm for i in line)
            cursor = lu_floor(free / 2) if free > 0 else 0.0
        else:                                          # inline-blocks on a baseline, strut 20 px
            half = css_px(STRUT) / 2
            above, below = max(max(sizes[i][1] + vm for i in line), half), half
            cursor = 0.0
        for i in line:
            w, h = sizes[i]
            # the group starts `hm` left of the wrapper's content box and each picture is `hm`
            # in from the start of its margin box: the two cancel
            boxes[i] = Box_(cursor, y + above - h - vm, w, h, st, hm, hm)
            cursor += w + 2 * hm
        y += above + below
    return ImageLayout(boxes, Box_(-hm, 0.0, width, y, st), y)


class Image(BoxWidget):
    """A containing block ``available_width`` wide holding one `.ui.image` (an `<img>`, a
    stack of them, or a `<div>` around one) or one `.ui.images` group of ``count`` pictures.

    ``wrapper``: the block is the root specimen (a group's `-0.25rem` margins are cancelled by
    ``wrapper_padding``); otherwise the root is the first image itself.
    """

    def __init__(self, source: QImage, classes: tuple[str, ...] | str, kind: str = "img",
                 count: int = 1, available_width: float = 1369.0, wrapper: bool = False,
                 wrapper_padding: float = 0.0, parent: QWidget | None = None):
        super().__init__(parent)
        self.source = source
        self.classes = classes
        self.kind = kind
        self.count = count
        self.available_width = available_width
        self.wrapper = wrapper
        self.wrapper_padding = wrapper_padding
        self._layout: ImageLayout | None = None
        self.layout_now()   # validate early

    def state(self) -> str:
        first = self.classes if isinstance(self.classes, str) else self.classes[0]
        return "disabled" if _tok(first, "disabled") else "default"

    def natural(self) -> tuple[int, int]:
        return self.source.width(), self.source.height()

    def layout_now(self) -> ImageLayout:
        if self._layout is None:
            self._layout = layout(self.classes, self.kind, self.natural(), self.count,
                                  self.available_width - 2 * self.wrapper_padding)
        return self._layout

    def root_dict(self) -> dict:
        """The specimen's root box in the widget's coordinates."""
        lay = self.layout_now()
        if self.wrapper:
            return {"x": 0.0, "y": 0.0, "width": self.available_width, "height": lay.height}
        e = lay.elements[0]
        return {"x": e.x, "y": e.y, "width": e.width, "height": e.height}

    box_dict = root_dict

    def sizeHint(self) -> QSize:
        lay = self.layout_now()
        e = lay.elements[0]
        return QSize(math.ceil(self.available_width), math.ceil(max(lay.height, e.height)))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- painting -----------------------------------------------------------------------
    def paint_picture(self, p: QPainter, box: Box_, style: ImageStyle, opacity: float) -> None:
        if style.display == "none" or style.visibility == "hidden" or box.width <= 0:
            return
        rect = snap(QRectF(box.x + self.wrapper_padding, box.y, box.width, box.height))
        r = min(style.radius, rect.width() / 2, rect.height() / 2)
        b = style.border_width
        p.save()
        p.setOpacity(opacity)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        clip = QPainterPath()
        clip.addPath(rounded(rect, r))
        p.setClipPath(clip)
        p.drawImage(rect.adjusted(b, b, -b, -b), self.source)
        p.setClipping(False)
        if b:
            paint_box(p, rect, Box(background=QColor(0, 0, 0, 0), color=QColor(0, 0, 0),
                                   border_width=(b,) * 4, border_color=style.border_colour,
                                   radius=r))
        p.restore()

    @paints
    def paintEvent(self, event) -> None:
        lay = self.layout_now()
        p = open_painter(self)
        exposed = Exposed(event.region())
        for e in lay.elements:
            target = e.inner if e.inner is not None else e
            if not exposed.meets(QRectF(target.x + self.wrapper_padding, target.y, target.width,
                                        target.height), 2.0):
                continue
            self.paint_picture(p, target, target.style, e.style.opacity)
        p.end()
