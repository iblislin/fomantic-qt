# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.image`: the sizes mini to massive, `rounded`, `circular`,
`bordered`, `fluid`, `avatar`, `spaced`, `left` / `right spaced`, `left` / `right floated`,
`centered`, `disabled`, `hidden`, `hidden transition`, a `<div class="ui image">` around
an `<img>`, and `ui images` groups (sized, bordered, rounded, circular, centred, wrapping).

Own markup (the markup policy in harness.component): one `<img class="ui ... image">`
(or `<div>`, or a group in a wrapper) per variant. The pictures are generated here, never
taken from anywhere: ``wide`` is 200 x 50 px in four vertical stripes of solid colour and
``square`` 120 x 120 px in four solid quadrants, written with PIL and handed to both sides
as the same PNG bytes (a `data:` URI in the page, `QImage.fromData` in Qt). Solid blocks
keep the scaled picture exact inside a block, whatever resampling each side uses, so the
pixel probes sit at block centres.

Where the specimen is the image itself its box is the root; a `fluid` image, a `hidden`
one (beside a visible `mini`) and a group each sit in a wrapper that is the root, and the
images are its parts (`i1`.., `group`, `inner`).

The page is 1401 px wide, so only the viewport-independent rules are compared; Fomantic
declares no image rule for a media query.
"""

from __future__ import annotations

import base64
import io

from harness.component import Component, Mutation, Part, Specimen, TokenSpec

VIEWPORT_W = 1401
PAGE_PAD = 16
CELL_PX = 260
CELL_W = VIEWPORT_W - 2 * PAGE_PAD
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")
STRIPES = ((33, 133, 208), (219, 40, 40), (33, 186, 69), (251, 189, 8))


def source_png(kind: str) -> bytes:
    """The generated picture: ``wide`` four vertical stripes, ``square`` four quadrants."""
    from PIL import Image as PILImage
    w, h = (200, 50) if kind == "wide" else (120, 120)
    img = PILImage.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (STRIPES[x * 4 // w] if kind == "wide"
                        else STRIPES[(x * 2 // w) + 2 * (y * 2 // h)])
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


SOURCES = {k: source_png(k) for k in ("wide", "square")}
DATA_URI = {k: "data:image/png;base64," + base64.b64encode(v).decode() for k, v in SOURCES.items()}


# -- the specimens ----------------------------------------------------------------------

def Z(kind: str, classes, source: str = "square", count: int = 1, wrapper: str | None = None,
      width: float | None = None, padding: float = 0.0):
    return dict(kind=kind, classes=classes, source=source, count=count, wrapper=wrapper,
                width=width, padding=padding)


SPECS: dict[str, dict] = {
    "plain": Z("img", ("ui image",)),
    **{f"size-{s}": Z("img", (f"ui {s} image",), "wide") for s in SIZES},
    "rounded": Z("img", ("ui rounded image",)),
    "circular": Z("img", ("ui circular image",)),
    "bordered": Z("img", ("ui bordered image",)),
    "bordered-rounded": Z("img", ("ui bordered rounded image",)),
    "avatar": Z("img", ("ui avatar image",)),
    "spaced": Z("img", ("ui spaced image",)),
    "left-spaced": Z("img", ("ui left spaced image",)),
    "right-spaced": Z("img", ("ui right spaced image",)),
    "left-floated": Z("img", ("ui left floated image",)),
    "right-floated": Z("img", ("ui right floated image",)),
    "centered": Z("img", ("ui centered image",)),
    "disabled": Z("img", ("ui disabled image",)),
    "hidden-transition": Z("img", ("ui hidden transition image",)),
    "fluid": Z("img", ("ui fluid image",), "wide", wrapper="div", width=300.0),
    "hidden": Z("img", ("ui hidden image", "ui mini image"), "wide", wrapper="div"),
    "div-small": Z("div", "ui small image", "wide"),
    "div-rounded": Z("div", "ui small rounded image", "wide"),
    "div-circular": Z("div", "ui small circular image", "wide"),
    "div-bordered": Z("div", "ui small bordered image", "wide"),
    "images-small": Z("images", "ui small images", "wide", 3, "group", padding=3.5),
    "images-bordered": Z("images", "ui tiny bordered images", "wide", 3, "group", padding=3.5),
    "images-rounded": Z("images", "ui tiny rounded images", "wide", 3, "group", padding=3.5),
    "images-circular": Z("images", "ui tiny circular images", "square", 3, "group", padding=3.5),
    "images-centered": Z("images", "ui tiny centered images", "wide", 3, "group", padding=3.5),
    "images-wrapping": Z("images", "ui medium images", "wide", 5, "group", padding=3.5),
}
VARIANTS = tuple(SPECS)


def _img(cls: str, source: str, part: str | None) -> str:
    extra = f' data-part="{part}"' if part else ""
    return f'<img class="{cls}" src="{DATA_URI[source]}"{extra}>'


def spec_inner(vid: str) -> str:
    z = SPECS[vid]
    src = z["source"]
    if z["kind"] == "images":
        kids = "".join(_img("image", src, f"i{i + 1}") for i in range(z["count"]))
        return f'<div class="{z["classes"]}" data-part="group">{kids}</div>'
    if z["kind"] == "div":
        return f'<img src="{DATA_URI[src]}" data-part="inner">'
    if z["wrapper"]:
        parts = []
        for i, cls in enumerate(z["classes"]):
            hidden = "hidden" in cls.split() and "transition" not in cls.split()
            parts.append(_img(cls, src, None if hidden else f"i{i + 1}"))
        return "".join(parts)
    return ""


def specimen_for(vid: str) -> Specimen:
    z = SPECS[vid]
    attrs: dict[str, str] = {}
    if z["kind"] == "img" and not z["wrapper"]:
        return Specimen(id=f"image-{vid}", variant=vid, tag="img", classes=z["classes"][0],
                        inner_html="", text="", states=("default",),
                        attrs={"src": DATA_URI[z["source"]]})
    if z["kind"] == "div":
        return Specimen(id=f"image-{vid}", variant=vid, tag="div", classes=z["classes"],
                        inner_html=spec_inner(vid), text="", states=("default",))
    if z["wrapper"] == "group":
        attrs["style"] = f"padding: 0 {z['padding']}px"
    elif z["width"]:
        attrs["style"] = f"width: {z['width']:g}px"
    return Specimen(id=f"image-{vid}", variant=vid, tag="div", classes="",
                    inner_html=spec_inner(vid), text="", states=("default",), attrs=attrs)


MARKUP = "\n".join(
    (f'<img class="{SPECS[v]["classes"][0]}">' if SPECS[v]["kind"] == "img"
     and not SPECS[v]["wrapper"]
     else f'<div class="{SPECS[v]["classes"]}"><img></div>' if SPECS[v]["kind"] == "div"
     else f"<div>{spec_inner(v)}</div>") for v in VARIANTS)
WANTED = {"plain": "ui image"}

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("placeholderColor", "colour"),
    TokenSpec("disabledOpacity", "number"),
    TokenSpec("circularRadius", "length"),
    TokenSpec("roundedBorderRadius", "length"),
    TokenSpec("imageHorizontalMargin", "length"),
    TokenSpec("imageVerticalMargin", "length"),
    TokenSpec("avatarSize", "length"),
    TokenSpec("avatarMargin", "length"),
    TokenSpec("spacedDistance", "length"),
    TokenSpec("floatedHorizontalMargin", "length"),
    TokenSpec("floatedVerticalMargin", "length"),
    *(TokenSpec(f"{s}Width", "length") for s in SIZES),
    *(TokenSpec(s, "length") for s in SIZES),
)

BORDERS = tuple(f"border{s}{k}" for k in ("Width",) for s in ("Top", "Right", "Bottom", "Left"))
IMAGE_DECLARED = ("display", "verticalAlign", "marginTop", "marginRight", "marginBottom",
                  "marginLeft", "float", "fontSize", "overflow", "visibility", "borderTopWidth",
                  "borderRightWidth", "borderBottomWidth", "borderLeftWidth", "maxWidth")
MAX_CHILDREN = 5
PARTS = (
    Part("group", '[data-part="group"]',
         declared=("display", "fontSize", "marginTop", "marginRight", "marginBottom",
                   "marginLeft", "overflow", "justifyContent")),
    Part("inner", '[data-part="inner"]', declared=IMAGE_DECLARED),
    *(Part(f"i{i}", f'[data-part="i{i}"]', declared=IMAGE_DECLARED)
      for i in range(1, MAX_CHILDREN + 1)),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import image
        old = image.TOKENS[name]
        image.TOKENS[name] = value
        return f"image.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _border_two() -> str:
    from fomantic_qt import image
    image.BORDER_WIDTH = 2.0
    return "image.BORDER_WIDTH: 1 -> 2 (a `bordered` image has a 2 px border)"


def _strut() -> str:
    from fomantic_qt import image
    image.STRUT = 28.0
    return "image.STRUT: 20 -> 28 (the line box of a group is taller)"


def _centered_left() -> str:
    """A cascade bug: a `centered` image keeps its left margin of 0."""
    from fomantic_qt import image
    original = image.resolve

    def resolve(cls, *a, **kw):
        s = original(cls, *a, **kw)
        s.auto_margins = False
        return s
    image.resolve = resolve
    return "resolve: `centered` has no auto margins"


def _right_float_left() -> str:
    """A cascade bug: `right floated` floats left."""
    from fomantic_qt import image
    original = image.resolve

    def resolve(cls, *a, **kw):
        s = original(cls, *a, **kw)
        if s.float_ == "right":
            s.float_ = "left"
        return s
    image.resolve = resolve
    return "resolve: `right floated` is laid out as `left floated`"


def _paint_flipped() -> str:
    """Paint-only bug: the picture is drawn mirrored left to right."""

    from fomantic_qt import image
    original = image.Image.paint_picture

    def paint(self, p, box, style, opacity):
        saved = self.source
        self.source = saved.mirrored(True, False)
        try:
            original(self, p, box, style, opacity)
        finally:
            self.source = saved
    image.Image.paint_picture = paint
    return "Image.paint_picture: the picture is mirrored horizontally"


def _paint_unclipped() -> str:
    """Paint-only bug: the picture ignores the border radius (declared values and boxes are
    unchanged)."""
    from fomantic_qt import image
    original = image.Image.paint_picture

    def paint(self, p, box, style, opacity):
        import copy
        s = copy.copy(style)
        s.radius = 0.0
        original(self, p, box, s, opacity)
    image.Image.paint_picture = paint
    return "Image.paint_picture: the clip ignores the border radius"


def _paint_undimmed() -> str:
    """Paint-only bug: a `disabled` image is drawn at full opacity."""
    from fomantic_qt import image
    original = image.Image.paint_picture

    def paint(self, p, box, style, opacity):
        original(self, p, box, style, 1.0)
    image.Image.paint_picture = paint
    return "Image.paint_picture: the 45 % blend of `disabled` is not applied"


def _paint_hidden_visible() -> str:
    """Paint-only bug: `visibility: hidden` still paints the picture."""
    from fomantic_qt import image
    original = image.Image.paint_picture

    def paint(self, p, box, style, opacity):
        import copy
        s = copy.copy(style)
        s.visibility = "visible"
        original(self, p, box, s, opacity)
    image.Image.paint_picture = paint
    return "Image.paint_picture: a hidden transition image is painted"


MUTATIONS = (
    Mutation("token-width", 1, _token("miniWidth", "36px")),
    Mutation("size-width", 2, _token("smallWidth", "160px")),
    Mutation("rounded-radius", 2, _token("roundedBorderRadius", "0.4em")),
    Mutation("avatar-size", 2, _token("avatarSize", "2.5em")),
    Mutation("group-margin", 2, _token("imageVerticalMargin", "0.75rem")),
    Mutation("border-width", 2, _border_two),
    Mutation("group-strut", 2, _strut),
    Mutation("centered", 2, _centered_left, "a cascade bug no token reveals"),
    Mutation("right-floated", 2, _right_float_left, "a cascade bug no token reveals"),
    Mutation("paint-flipped", 2, _paint_flipped,
             "boxes and declared values are right: only the stripe probes see it"),
    Mutation("paint-unclipped", 2, _paint_unclipped,
             "boxes and declared radii are right: only the corner probes see it"),
    Mutation("paint-undimmed", 2, _paint_undimmed,
             "the declared opacity is right: only the pixel probes see it"),
    Mutation("paint-hidden", 2, _paint_hidden_visible,
             "the declared visibility is right: only the pixel probes see it"),
)


# -- probes: every point derived from the CSS numbers (block centres of the generated picture)

def _centres(source: str, w: int, h: int, inset: int = 0) -> dict:
    """Centres of the picture's solid blocks inside a w x h box with a ``inset`` px border."""
    iw, ih = w - 2 * inset, h - 2 * inset
    if source == "wide":
        return {f"stripe-{k}": (inset + int(iw * (k + 0.5) / 4), inset + ih // 2)
                for k in range(4)}
    return {f"quadrant-{n}": (inset + int(iw * (0.25 + 0.5 * (n % 2))),
                              inset + int(ih * (0.25 + 0.5 * (n // 2)))) for n in range(4)}


def probes_for(vid: str, img) -> dict:
    z = SPECS[vid]
    w, h = img.size
    if z["kind"] == "images":
        return _group_probes(vid, w, h)
    pts: dict = {}
    if vid == "hidden":
        return {"mini-stripe": (int(35 * 0.625), h // 2), "below": (5, h - 1)}
    if vid == "fluid":
        return _centres(z["source"], w, h)
    if vid == "hidden-transition":
        return {"blank-centre": (w // 2, h // 2), "blank-corner": (w // 4, h // 4)}
    inset = 1 if "bordered" in z["classes"][0].split() or "bordered" in str(z["classes"]).split() \
        else 0
    cls = z["classes"][0] if z["kind"] == "img" else z["classes"]
    pts.update(_centres(z["source"], w, h, inset))
    if "bordered" in cls.split():
        pts.update({"border-left": (0, h // 2), "border-top": (w // 2, 0),
                    "border-right": (w - 1, h // 2), "border-bottom": (w // 2, h - 1)})
    if "rounded" in cls.split():
        pts.update({"corner": (0, 0), "corner-far": (w - 1, h - 1), "corner-in": (3, 3)})
    if "circular" in cls.split() or "avatar" in cls.split():
        pts.update({"corner": (int(w * 0.1), int(h * 0.1)),
                    "corner-far": (w - 1 - int(w * 0.1), h - 1 - int(h * 0.1))})
    return pts


def _group_probes(vid: str, w: int, h: int) -> dict:
    z = SPECS[vid]
    cls = z["classes"]
    width = {"small": 150.0, "tiny": 80.0, "medium": 300.0}[next(
        s for s in ("small", "tiny", "medium") if s in cls.split())]
    bw = 1.0 if "bordered" in cls.split() else 0.0
    ch = (width - 2 * bw) * (50 / 200) + 2 * bw       # the picture's height from its ratio
    pts: dict = {}
    centred = "centered" in cls.split()
    cursor = (1362 + 7 - z["count"] * (width + 7)) / 2 if centred else 0.0
    cursor = int(cursor * 64) / 64
    n_line = int((1369) // (width + 7))
    for i in range(z["count"]):
        line, k = divmod(i, n_line)
        x = k * (width + 7) + (cursor if line == 0 else 0.0) + 3.5 - 3.5
        top = line * (ch + 7 + (0 if centred else 10))
        sub = _centres(z["source"], int(width), int(ch), int(bw))
        for name, (px_, py) in sub.items():
            pts[f"c{i + 1}-{name}"] = (int(x) + px_, int(top) + py)
        if "circular" in cls.split():
            pts[f"c{i + 1}-corner"] = (int(x + width * 0.1), int(top + ch * 0.1))
    return pts


class ImageComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [specimen_for(v) for v in VARIANTS]

    def probe_points_for(self, specimen_id, img, style):
        return probes_for(specimen_id.removeprefix("image-"), img)

    def probe_points(self, img, style):
        return {"corner": (0, 0)}

    def qt_tokens(self):
        from fomantic_qt.image import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from PySide6.QtGui import QImage

        from fomantic_qt.image import Image
        z = SPECS[specimen.variant]
        src = QImage.fromData(SOURCES[z["source"]], "PNG")
        wrapper = z["wrapper"] is not None
        classes = z["classes"] if z["kind"] != "images" and z["kind"] != "div" else z["classes"]
        w = Image(src, classes, z["kind"], z["count"],
                  available_width=z["width"] or CELL_W, wrapper=wrapper,
                  wrapper_padding=z["padding"], parent=parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return "default"

    def qt_measure(self, widget):
        from PySide6.QtGui import QColor

        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px

        lay = widget.layout_now()
        text = QColor(0, 0, 0)
        text.setAlphaF(0.87)

        def rect(b, ox=0.0):
            return {"x": b.x + ox, "y": b.y, "width": b.width, "height": b.height}

        def declared(st, margins=None):
            m = st.margin if margins is None else margins
            return {
                "display": st.display, "verticalAlign": st.vertical_align,
                "marginTop": fmt_px(m[0]), "marginRight": fmt_px(m[1]),
                "marginBottom": fmt_px(m[2]), "marginLeft": fmt_px(m[3]),
                "float": st.float_, "fontSize": fmt_px(st.font_px), "overflow": st.overflow,
                "visibility": st.visibility, "maxWidth": st.max_width,
                **{f"border{s}Width": fmt_px(st.border_width)
                   for s in ("Top", "Right", "Bottom", "Left")}}

        def border_colour(st):
            return css_colour(st.border_colour) if st.border_width else css_colour(text)

        def part_style(st, margins=None, extra=None):
            return plain_part({
                "color": css_colour(text), "fontSize": fmt_px(st.font_px),
                "borderTopWidth": fmt_px(st.border_width), "borderTopColor": border_colour(st),
                "borderTopLeftRadius": fmt_px(st.radius), "borderTopRightRadius": fmt_px(st.radius),
                "opacity": f"{st.opacity:g}", **declared(st, margins), **(extra or {})})

        ox = widget.wrapper_padding
        parts = {}
        is_group = widget.kind == "images"
        if is_group:
            g = lay.group
            parts["group"] = {"rect": rect(g, ox), "style": plain_part({
                "color": css_colour(text), "display": "flex" if "centered" in widget.classes
                else "block", "fontSize": "0px", "marginTop": "0px", "marginRight": "-3.5px",
                "marginBottom": "0px", "marginLeft": "-3.5px",
                "overflow": "hidden" if "circular" in widget.classes else "visible",
                "justifyContent": "center" if "centered" in widget.classes else "normal"})}
            for i, c in enumerate(lay.elements, 1):
                parts[f"i{i}"] = {"rect": rect(c, ox), "style": part_style(c.style)}
        elif widget.wrapper:
            for i, c in enumerate(lay.elements, 1):
                if c.style.display != "none":
                    parts[f"i{i}"] = {"rect": rect(c, ox), "style": part_style(c.style)}
        elif widget.kind == "div":  # the root is the `<div class="ui image">` itself
            e = lay.elements[0]
            parts["inner"] = {"rect": rect(e.inner, ox), "style": part_style(e.inner.style)}
        if is_group or widget.wrapper:   # a plain `<div>` around the images
            root_style = {
                **Box(background=QColor(0, 0, 0, 0), color=text, padding=(0, ox, 0, ox)).css(),
                "display": "block", "verticalAlign": "baseline", "float": "none",
                "overflow": "visible", "visibility": "visible", "maxWidth": "none",
                "fontSize": "14px", **{k: "0px" for k in ("marginTop", "marginRight",
                                                          "marginBottom", "marginLeft", *BORDERS)},
                **{f"border{s}Color": css_colour(text) for s in ("Top", "Right", "Bottom", "Left")}}
        else:
            e = lay.elements[0]
            st = e.style
            root_style = {**Box(background=QColor(0, 0, 0, 0), color=text, font_px=st.font_px,
                                radius=st.radius, opacity=st.opacity).css(),
                          **declared(st, (st.margin[0], e.margin_right, st.margin[2],
                                          e.margin_left)), **{f"border{s}Color": border_colour(st)
                                             for s in ("Top", "Right", "Bottom", "Left")}}
        return {"style": root_style, "parts": parts, "box": widget.root_dict()}


COMPONENT = ImageComponent(
    name="image",
    fomantic_type="element",
    fomantic_name="image",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "image"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL_PX * len(VARIANTS)),
    cell_px=CELL_PX,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=IMAGE_DECLARED + tuple(f"border{s}Color" for s in
                                          ("Top", "Right", "Bottom", "Left")),
    mutations=MUTATIONS,
)
