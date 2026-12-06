# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.items`: one item with an image, a header, a meta line, a two
paragraph description and an extra line; an item without an image; two items; `divided`,
`relaxed`, `very relaxed` and `relaxed divided` stacks; `link` items (hovered: the header turns
blue) and an item whose header is a link (`a.header`, whose colour fades in 0.1 s).

Own markup (the markup policy in harness.component): every specimen is described once, as a list
of item dicts, and both its HTML and the Qt side's ``ItemSpec`` list are made from that, so the
two cannot drift. Images are generated 175 x 90 PNGs (a data URI): the `.image`'s width, so each
is shown at its natural size and both sides copy its pixels (the 0.125rem corner rounding is the
one difference; probes stay off the corners).

The page is 1000 px wide: item.css's tablet and mobile rules (a 150 px image, stacked items)
apply below 992 px and are not ported, so the harness runs on the desktop layout. The items sit
in a 500 px column (a 250 px page margin), which makes the description wrap onto three lines.

Compared: each item's box, margins, padding and rule; image, content, header, meta, description,
extra and first paragraph rects; text declarations and colours; pixel probes on every text run
(ink colour, stem foot, a flat stem's foot) and on the image's three bands and the divider rules.
"""

from __future__ import annotations

import base64
import io

from PIL import Image
from PySide6.QtCore import QPoint

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable, Part,
                               Specimen, TokenSpec, TransitionSample)

VIEWPORT_W = 1000
PAGE_PAD = 250
AVAIL = VIEWPORT_W - 2 * PAGE_PAD     # 500
CELL = 300
MAX_ITEMS = 3

HEADER = "Veronika Ossi"
META = ("Union Square 14", "Today")
DESC = ("The quick brown fox jumps over the lazy dog while a calm wind carries the scent of "
        "rain across the quiet valley.", "A second paragraph.")
EXTRA = ("2 mins ago", "Friends")
SHORT = ("Rain moved across the valley.",)


def _png() -> bytes:
    """A 175 x 90 generated image: three coloured bands."""
    img = Image.new("RGB", (175, 90), (33, 133, 208))
    for y in range(30, 60):
        for x in range(175):
            img.putpixel((x, y), (251, 189, 8))
    for y in range(60, 90):
        for x in range(175):
            img.putpixel((x, y), (33, 186, 69))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


PNG = _png()
DATA_URI = "data:image/png;base64," + base64.b64encode(PNG).decode()
BANDS = ((33, 133, 208), (251, 189, 8), (33, 186, 69))   # the image's rows 0-29, 30-59, 60-89


def full(header_link: bool = False) -> dict:
    return {"image": True, "header": HEADER, "meta": META, "description": DESC, "extra": EXTRA,
            "header_link": header_link}


def compact(image: bool = False) -> dict:
    return {"image": image, "header": HEADER, "meta": (), "description": SHORT, "extra": (),
            "header_link": False}


# variant -> (root class list, items, states)
DEFAULT = ("default",)
VARIANTS: dict[str, tuple[str, list[dict], tuple[str, ...]]] = {
    "item": ("ui items", [full()], DEFAULT),
    "no-image": ("ui items", [{**full(), "image": False}], DEFAULT),
    "items": ("ui items", [compact(True), compact()], DEFAULT),
    "divided": ("ui divided items", [compact(), compact(), compact()], DEFAULT),
    "relaxed": ("ui relaxed items", [compact(), compact()], DEFAULT),
    "very-relaxed": ("ui very relaxed items", [compact(), compact()], DEFAULT),
    "relaxed-divided": ("ui relaxed divided items", [compact(), compact()], DEFAULT),
    "link": ("ui link items", [compact(True), compact(True)], ("default", "hover-item")),
    "link-header": ("ui items", [full(header_link=True)], ("default", "hover-header")),
}


def _item_html(it: dict) -> str:
    img = f'<div class="image"><img src="{DATA_URI}"></div>' if it["image"] else ""
    tag = "a" if it["header_link"] else "div"
    parts = [f'<{tag} class="header">{it["header"]}</{tag}>']
    if it["meta"]:
        parts.append('<div class="meta">' + "".join(f"<span>{m}</span>" for m in it["meta"])
                     + "</div>")
    if it["description"]:
        parts.append('<div class="description">'
                     + "".join(f"<p>{d}</p>" for d in it["description"]) + "</div>")
    if it["extra"]:
        parts.append('<div class="extra">' + "".join(f"<span>{e}</span>" for e in it["extra"])
                     + "</div>")
    return f'<div class="item">{img}<div class="content">{"".join(parts)}</div></div>'


def inner_html(variant: str) -> str:
    return "".join(_item_html(it) for it in VARIANTS[variant][1])


MARKUP = "\n".join(f'<div class="{cls}">{inner_html(v)}</div>' for v, (cls, _, _) in
                   VARIANTS.items())


def _token_specs() -> tuple[TokenSpec, ...]:
    """Every token of the library's table, classified by its value."""
    import re

    from fomantic_qt.item import TOKENS
    out = []
    for name, v in TOKENS.items():
        if v.startswith(("#", "rgb")):
            kind = "colour"
        elif name.endswith("FontWeight"):
            kind = "weight"
        elif name == "defaultEasing":
            kind = "easing"
        elif name == "defaultDuration":
            kind = "duration"
        elif re.fullmatch(r"-?[\d.]+(px|em|rem)|0", v):
            kind = "length"
        elif name.endswith("Opacity"):
            kind = "number"
        else:
            kind = "text"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()

BOX = ("marginTop", "marginBottom", "paddingTop", "paddingBottom", "display")
TEXT = ("fontSize", "fontWeight", "lineHeight", "marginTop", "marginBottom", "display")


def _parts() -> tuple[Part, ...]:
    out = []
    for k in range(1, MAX_ITEMS + 1):
        it = f".item:nth-child({k})"
        out += [
            Part(f"item{k}", it, declared=(*BOX, "width", "minHeight")),
            Part(f"image{k}", f"{it} > .image", declared=("width", "display")),
            Part(f"img{k}", f"{it} > .image > img", declared=("display", "width")),
            Part(f"content{k}", f"{it} > .content", declared=("paddingLeft", "display")),
            Part(f"header{k}", f"{it} .header", declared=TEXT),
            Part(f"meta{k}", f"{it} .meta", declared=TEXT),
            Part(f"mspan{k}", f"{it} .meta > span:nth-child(2)", declared=("marginRight",)),
            Part(f"desc{k}", f"{it} .description", declared=TEXT),
            Part(f"para{k}", f"{it} .description > p", declared=("lineHeight", "marginBottom")),
            Part(f"extra{k}", f"{it} .extra", declared=TEXT),
            Part(f"espan{k}", f"{it} .extra > span:nth-child(2)", declared=("marginRight",
                                                                           "marginTop")),
        ]
    return tuple(out)


PARTS = _parts()
SCENARIO_PARTS = {"item1": ".item:nth-child(1)", "item2": ".item:nth-child(2)",
                  "header1": ".item:nth-child(1) .header"}


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import item
        old = item.TOKENS[name]
        item.TOKENS[name] = value
        return f"item.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _no_collapse() -> str:
    """A layout bug: the meta's bottom and the description's top margins add instead of
    collapsing."""
    from fomantic_qt import item
    item._collapsed = lambda prev_bottom, top: prev_bottom + top
    return "_collapsed: adjacent margins add"


def _header_always_blue() -> str:
    """A cascade bug: a link item's header is blue without a hover."""
    from fomantic_qt import item
    original = item.Items._header_target
    item.Items._header_target = lambda self, i: item.colour(
        item.TOKENS["headerLinkHoverColor"]) if self.link else original(self, i)
    return "Items._header_target: a link item's header is always the hover colour"


def _hover_ignored() -> str:
    """A cascade bug: `.ui.link.items > .item:hover .header` never applies."""
    from fomantic_qt import item
    original = item.Items._header_target
    item.Items._header_target = lambda self, i: original(self, i) if self._hover_header == i \
        else item.colour(item.TOKENS["headerColor"])
    return "Items._header_target: a hovered link item keeps its header colour"


def _slow_fade() -> str:
    return _token("defaultDuration", "0.2s")()


def _paint_header_low() -> str:
    """Paint-only bug: the widget draws the header 1 px low while its boxes, declared values and
    the layout function the probes use are unchanged."""
    from fomantic_qt import item
    original = item.Items.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for lay in self._layouts:
            for r in lay.runs:
                if r.role == "header":
                    r.baseline += 1
    item.Items.__init__ = init
    return "Items.__init__: the header text is drawn 1 px lower than its box"


def _paint_image_square() -> str:
    """Paint-only bug: the image is drawn with a 12 px corner radius."""
    from fomantic_qt import item
    original = item.length
    item.length = lambda value, em=14.0: 12.0 if value == "0.125rem" else original(value, em)
    return "length: the image's corner radius is 12 px"


MUTATIONS = (
    Mutation("token-header-colour", 1, _token("headerLinkHoverColor", "#1e70c0")),
    Mutation("token-spacing", 1, _token("itemSpacing", "1.1em")),
    Mutation("token-duration", 1, _token("defaultDuration", "0.2s")),
    Mutation("image-distance", 2, _token("contentImageDistance", "1.75em"),
             "the content starts 3.5 px right: every wrapped line moves"),
    Mutation("header-size", 2, _token("headerFontSize", "1.35em"),
             "the header is 19 px, not 18"),
    Mutation("description-gap", 2, _token("descriptionDistance", "0.8em"),
             "the description starts 2.8 px lower"),
    Mutation("extra-margin", 2, _token("extraMargin", "1rem 0 0"),
             "the extra line is 7 px lower"),
    Mutation("meta-spacing", 2, _token("metaSpacing", "0.6em"),
             "the second meta span is 4.2 px right"),
    Mutation("divided-padding", 2, _token("dividedPadding", "1.5em 0"),
             "the divided items are 14 px taller"),
    Mutation("relaxed-spacing", 2, _token("relaxedItemSpacing", "2em")),
    Mutation("paragraph-gap", 2, _token("paragraphDistance", "0.7em"),
             "the second paragraph is 2.8 px lower"),
    Mutation("collapse", 2, _no_collapse, "a layout bug no token reveals"),
    Mutation("link-always-blue", 2, _header_always_blue, "a cascade bug no token reveals"),
    Mutation("paint-header", 2, _paint_header_low,
             "boxes and declared values are right: only the baseline probes see it"),
    Mutation("paint-radius", 2, _paint_image_square,
             "declared radius, boxes: only the pixels at the image's corner see it"),
    Mutation("fade-duration", 3, _slow_fade, "the header's colour fades in 0.2 s, not 0.1 s"),
    Mutation("hover-ignored", 4, _hover_ignored,
             "the link item's header never turns blue under the pointer"),
)


def round_half_up(v: float) -> int:
    import math
    return math.floor(v + 0.5)


def _darkest(img, box, ref):
    left, top, right, bottom = box
    right, bottom = min(right, img.width), min(bottom, img.height)
    best, at = -1, (max(left, 0), max(top, 0))
    for y in range(max(top, 0), bottom):
        for x in range(max(left, 0), right):
            c = img.getpixel((x, y))
            d = sum(abs(a - b) for a, b in zip(c, ref, strict=True))
            if d > best:
                best, at = d, (x, y)
    return at


def _flat_foot(img, box, ref):
    """The column of a flat-bottomed stem in ``box`` (the baseline is its bottom), or None; see
    harness.components.statistic for why only a flat stem is a fair probe under the baseline."""
    left, _, right, base = box
    xs = range(max(left, 0), min(right, img.width))
    if not xs or not 1 <= base < img.height:
        return None

    def dist(p):
        return sum(abs(a - b) for a, b in zip(p, ref, strict=True))

    above = {x: dist(img.getpixel((x, base - 1))) for x in xs}
    below = {x: dist(img.getpixel((x, base))) for x in xs}
    peak = max(above.values())
    flat = [x for x in xs if above[x] >= 0.85 * peak and below[x] <= 6]
    return flat[0] if flat else None


def _qt_image():
    from PySide6.QtGui import QImage
    return QImage.fromData(PNG)


def specs_of(variant: str):
    from fomantic_qt.item import ItemSpec
    out = []
    for it in VARIANTS[variant][1]:
        out.append(ItemSpec(header=it["header"], image=_qt_image() if it["image"] else None,
                            header_link=it["header_link"], meta=tuple(it["meta"]),
                            description=tuple(it["description"]), extra=tuple(it["extra"])))
    return out


def _flags(variant: str) -> dict:
    cls = VARIANTS[variant][0].split()
    relaxed = "very relaxed" if "very" in cls else ("relaxed" if "relaxed" in cls else None)
    return {"divided": "divided" in cls, "relaxed": relaxed, "link": "link" in cls}


def layouts(variant: str):
    from fomantic_qt.item import layout_items
    f = _flags(variant)
    return layout_items(specs_of(variant), float(AVAIL), f["divided"], f["relaxed"])


class ItemComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [Specimen(id=f"item-{v}", variant=v, tag="div", classes=cls,
                         inner_html=inner_html(v), text="", states=states)
                for v, (cls, _, states) in VARIANTS.items()]

    def browser_state(self, state):
        if state == "hover-item":
            return BrowserState(force=((".item", ("hover",)),))
        if state == "hover-header":
            return BrowserState(force=(("a.header", ("hover",)),))
        return BrowserState()

    def probe_points_for(self, specimen_id, img, style):
        """Two blank corners, a pixel in each of the image's three bands, a divider rule and the
        pixel above it, and for every text run its darkest pixel (the painted colour) and the
        pixel under a flat stem's foot."""
        v = specimen_id.removeprefix("item-")
        w, h = img.size
        ref = (255, 255, 255)            # items paint no background of their own
        pts = {"corner-bottom-right": (w - 1, h - 1)}
        lays, _, lead = layouts(v)   # the capture starts `lead` below the items' origin
        n = 0
        for i, lay in enumerate(lays):
            if lay.image is not None:
                r = lay.image
                for b, dy in enumerate((10, 40, 70)):
                    pts[f"image{i}-band{b}"] = (int(r.x()) + 87, round_half_up(r.y() - lead) + dy)
            if lay.border_top:
                y = round_half_up(lay.rect.y() - lead)
                pts[f"rule{i}"] = (w // 2, y)
                pts[f"above-rule{i}"] = (w // 2, y - 1)
            for run in lay.runs:
                from fomantic_qt._box import text_width
                asc = round(0.7 * run.px)
                base = round_half_up(run.baseline - lead)
                right = int(run.x + text_width(run.text, run.px, run.weight)) + 2
                box = (int(run.x) - 1, base - asc, right, base)
                pts[f"ink-{n}"] = _darkest(img, box, ref)
                # a 14 px stem's foot is a faint pixel in Qt where Chromium's is blank (tier 3
                # probes Qt at the browser's column), so only the header's bold 18 px is probed
                x = _flat_foot(img, box, ref) if run.role == "header" else None
                if x is not None:
                    pts[f"below-{n}"] = (x, base)
                n += 1
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("item probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.item import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.item import Items
        f = _flags(specimen.variant)
        return Items(specs_of(specimen.variant), divided=f["divided"], relaxed=f["relaxed"],
                     link=f["link"], width=float(AVAIL), parent=parent)

    def qt_set_state(self, widget, state):
        if state == "default":
            widget.set_hover(None)
        elif state == "hover-item":
            widget.set_hover(0)
        elif state == "hover-header":
            widget.set_hover(0, header=True)
        else:
            raise ValueError(state)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return _measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.item import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {"header-colour": widget.header_colour(0).name(QColor.NameFormat.HexArgb)}

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        lays = widget.layout_now()
        r = {"item1": lays[0].rect, "item2": lays[1].rect if len(lays) > 1 else None,
             "header1": lays[0].header}[part]
        return widget, QPoint(round(r.center().x()), round(r.center().y()))

    def qt_hover_item(self, widget):
        return widget.hover_item()

    def qt_header_colours(self, widget):
        out = []
        for i in range(len(widget.specs)):
            c = widget.header_colour(i)
            out.append(f"{c.red()},{c.green()},{c.blue()},{round(c.alphaF(), 4):g}")
        return "|".join(out)


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _px(v: float) -> str:
    from fomantic_qt._css import fmt_px
    return fmt_px(v)


def _computed(value: str, em: float = 14.0) -> str:
    """A token length as a browser reports the computed value: the float32 product, not the
    LayoutUnit the layout uses (0.6em of 14 px is 8.4px, laid out as 8.390625)."""
    import numpy as np
    v = value.strip()
    if v == "0":
        return "0px"
    if v.endswith("rem"):
        return _px(float(np.float32(v[:-3]) * np.float32(14.0)))
    if v.endswith("em"):
        return _px(float(np.float32(v[:-2]) * np.float32(em)))
    return v


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import item as I
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import css_colour

    T = I.TOKENS
    text = css_colour(I.colour(T["textColor"]))
    lays = widget.layout_now()
    f = {"divided": widget.divided, "relaxed": widget.relaxed}
    parts = {}
    em = I.length(T["emSize"])
    hpx = I.length(T["headerFontSize"], em)
    line_h = _px(19.999)
    for k, (lay, spec) in enumerate(zip(lays, widget.specs, strict=True), start=1):
        s = I.resolve_item(k - 1, len(lays), f["divided"], f["relaxed"])
        border = {}
        if lay.border_top:
            border = {"borderTopWidth": _px(lay.border_top),
                      "borderTopColor": css_colour(I.colour(T["dividedBorder"].split(None, 2)[2]))}
        parts[f"item{k}"] = {"rect": _rect(lay.rect), "style": plain_part({
            "color": text, "marginTop": _px(s.margin[0]), "marginBottom": _px(s.margin[1]),
            "paddingTop": _px(s.padding[0]), "paddingBottom": _px(s.padding[1]),
            "display": "flex", "width": _px(lay.rect.width()), "minHeight": "0px", **border})}
        if lay.image is not None:
            parts[f"image{k}"] = {"rect": _rect(lay.image), "style": plain_part({
                "color": text, "width": _px(lay.image.width()), "display": "block"})}
            parts[f"img{k}"] = {"rect": _rect(lay.image), "style": plain_part({
                "color": text, "display": "block", "width": _px(lay.image.width()),
                "borderTopLeftRadius": _px(I.length(T["imageBorderRadius"])),
                "borderTopRightRadius": _px(I.length(T["imageBorderRadius"]))})}
        pad = I.length(T["contentImageDistance"]) if lay.image is not None else 0.0
        parts[f"content{k}"] = {"rect": _rect(lay.content), "style": plain_part({
            "color": text, "paddingLeft": _px(pad), "display": "block"})}
        head_color = css_colour(widget.header_colour(k - 1))
        parts[f"header{k}"] = {"rect": _rect(lay.header), "style": plain_part({
            "color": head_color, "fontSize": _px(hpx), "fontWeight": "700", "lineHeight": line_h,
            "marginTop": _computed(T["headerMargin"].split()[0], hpx), "marginBottom": "0px",
            "display": "inline-block"})}
        if lay.meta is not None:
            parts[f"meta{k}"] = {"rect": _rect(lay.meta), "style": plain_part({
                "color": css_colour(I.colour(T["metaColor"])), "fontSize": _px(em),
                "fontWeight": "400", "lineHeight": _px(em),
                "marginTop": _computed(T["metaMargin"].split()[0], em),
                "marginBottom": _computed(T["metaMargin"].split()[2], em), "display": "block"})}
        if len(lay.meta_spans) > 1:
            parts[f"mspan{k}"] = {"rect": _rect(lay.meta_spans[1]), "style": plain_part({
                "color": css_colour(I.colour(T["metaColor"])), "marginRight": "0px"})}
        if len(lay.extra_spans) > 1:
            parts[f"espan{k}"] = {"rect": _rect(lay.extra_spans[1]), "style": plain_part({
                "color": css_colour(I.colour(T["extraColor"])),
                "marginRight": _computed("0.5rem"), "marginTop": _computed("0.25rem")})}
        if lay.description is not None:
            parts[f"desc{k}"] = {"rect": _rect(lay.description), "style": plain_part({
                "color": css_colour(I.colour(T["descriptionColor"])), "fontSize": _px(em),
                "fontWeight": "400", "lineHeight": line_h,
                "marginTop": _computed(T["descriptionDistance"], em), "marginBottom": "0px",
                "display": "block"})}
            parts[f"para{k}"] = {"rect": _rect(lay.paragraphs[0]), "style": plain_part({
                "color": css_colour(I.colour(T["descriptionColor"])), "lineHeight": line_h,
                "marginBottom": _computed(T["paragraphDistance"], em)
                if len(lay.paragraphs) > 1 else "0px"})}
        if lay.extra is not None:
            parts[f"extra{k}"] = {"rect": _rect(lay.extra), "style": plain_part({
                "color": css_colour(I.colour(T["extraColor"])), "fontSize": _px(em),
                "fontWeight": "400", "lineHeight": line_h,
                "marginTop": _computed(T["extraMargin"].split()[0], em), "marginBottom": "0px",
                "display": "block"})}
    style = Box(background=QColor(0, 0, 0, 0), color=I.colour(T["textColor"]),
                font_px=14.0).css()
    style["color"] = text
    return {"style": style, "parts": parts,
            "box": {"x": 0.0, "y": widget.lead(), "width": widget.width(),
                    "height": widget.height_now()}}


def _frame_values() -> tuple[FrameValue, ...]:
    return (FrameValue("header-colour", "header1", "color", "colour"),)


COMPONENT = ItemComponent(
    name="item",
    fomantic_type="view",
    fomantic_name="item",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "item"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    transitions=(TransitionSample("item-link-header", "hover-header"),),
    timing_specimen="item-link-header",
    timing_parts=("item1", "header1", "extra1"),
    frame_values=_frame_values(),
    observables=(
        Observable("hover-item",
                   "[...el.querySelectorAll('.item')].findIndex(i => i.matches(':hover'))",
                   "qt_hover_item"),
        Observable("header-colours",
                   "[...el.querySelectorAll('.item .header')].map(h => { const m = "
                   "getComputedStyle(h).color.match(/[\\d.]+/g); return m[0] + ',' + m[1] + ',' "
                   "+ m[2] + ',' + (m[3] === undefined ? '1' : m[3]); }).join('|')",
                   "qt_header_colours"),
    ),
    scenario_parts=SCENARIO_PARTS,
    mutations=MUTATIONS,
)
