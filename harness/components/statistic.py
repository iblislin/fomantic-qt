# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.statistic` / `.ui.statistics`: a value over a label, a label over a
value, a text value (`<br>`), `horizontal`, the sizes mini to massive, the 15 colours (and their
`inverted` forms on a dark background), `inverted`, an icon or an image in the value, left and
right `floated`, and groups (`ui statistics` and `ui three statistics`).

Own markup (the markup policy in harness.component): one fragment per specimen, the specimen's
class list and inner HTML taken from ``VARIANTS`` (``self.extract()`` runs once over the whole
markup, for its check that every class is one the css files name). An inverted statistic has
white text, so it sits on an inline `background-color: #1b1c1d` of its own element, which the
Qt side paints too. The image is a generated 42 x 42 PNG (a data URI): 3rem, the value's
`max-height`, so it is shown at its natural size and both sides copy its pixels.

Compared: the root's box, margins, display and flex declarations; the value's and label's rects
and text properties; the icon's and the image's boxes (the glyph's shape is not compared: Phosphor
against Font Awesome); and pixel probes on the text: the darkest pixel inside each text run (its
painted colour), the stem's foot just above the baseline and the pixel just below it, so a
baseline a pixel off is seen. The page is 520 px wide with a 40 px margin: a group's negative
margins (1.5em = 21 px) reach left of its first item and stay on the page.
"""

from __future__ import annotations

import base64
import io

from PIL import Image

from harness.component import Component, Mutation, Part, Specimen, TokenSpec

VIEWPORT_W = 520
PAGE_PAD = 40
AVAIL = VIEWPORT_W - 2 * PAGE_PAD     # 440
CELL = 130
SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")
COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal", "blue",
           "violet", "purple", "pink", "brown", "grey", "black")
DARK = "#1b1c1d"


def _png() -> bytes:
    """A 42 x 42 generated image: three coloured bands."""
    img = Image.new("RGB", (42, 42), (33, 133, 208))
    for y in range(14, 28):
        for x in range(42):
            img.putpixel((x, y), (251, 189, 8))
    for y in range(28, 42):
        for x in range(42):
            img.putpixel((x, y), (33, 186, 69))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


PNG = _png()
DATA_URI = "data:image/png;base64," + base64.b64encode(PNG).decode()


def _stat(cls: str, value_html: str, label: str, label_first: bool = False) -> str:
    v = f'<div class="value">{value_html}</div>'
    lab = f'<div class="label">{label}</div>'
    return f'<div class="{cls}">{lab + v if label_first else v + lab}</div>'


def _inner(value_html: str, label: str, label_first: bool = False,
           value_class: str = "value") -> str:
    v = f'<div class="{value_class}">{value_html}</div>'
    lab = f'<div class="label">{label}</div>'
    return lab + v if label_first else v + lab


# variant -> (root class list, inner HTML, Qt kwargs (see fomantic_qt.statistic), root inline
# style or None)
VARIANTS: dict[str, tuple[str, str, dict, str | None]] = {}


def _add(name, cls, inner, kw, style=None):
    VARIANTS[name] = (cls, inner, kw, style)


_add("plain", "ui statistic", _inner("22", "Saves"), {"value": ("22",), "label": "Saves"})
_add("label-first", "ui statistic", _inner("40", "Flipped", True),
     {"value": ("40",), "label": "Flipped", "label_first": True})
_add("text", "ui statistic", _inner("Three<br>Thousand", "Views", value_class="text value"),
     {"value": ("Three", "Thousand"), "label": "Views", "text_value": True})
_add("horizontal", "ui horizontal statistic", _inner("54", "Views"),
     {"value": ("54",), "label": "Views", "horizontal": True})
for _s in SIZES:
    _add(_s, f"ui {_s} statistic", _inner("31,200", "Views"),
         {"value": ("31,200",), "label": "Views", "size": _s})
for _c in COLOURS:
    _add(_c, f"ui {_c} statistic", _inner("14", "Views"),
         {"value": ("14",), "label": "Views", "colour_name": _c})
    _add(f"inverted-{_c}", f"ui inverted {_c} statistic", _inner("14", "Views"),
         {"value": ("14",), "label": "Views", "colour_name": _c, "inverted": True},
         f"background-color: {DARK}")
_add("inverted", "ui inverted statistic", _inner("22", "Saves"),
     {"value": ("22",), "label": "Saves", "inverted": True}, f"background-color: {DARK}")
ICON = '<i class="plane icon"></i>'
_add("text-horizontal", "ui horizontal statistic",
     _inner("Three<br>Thousand", "Views", value_class="text value"),
     {"value": ("Three", "Thousand"), "label": "Views", "text_value": True, "horizontal": True})
_add("icon", "ui statistic", _inner(f"{ICON} 4", "Flights"),
     {"value": (" 4",), "icon": "plane", "label": "Flights"})
_add("icon-tiny", "ui tiny statistic", _inner(f"{ICON} 4", "Flights"),
     {"value": (" 4",), "icon": "plane", "label": "Flights", "size": "tiny"})
_add("icon-horizontal", "ui horizontal statistic", _inner(f"{ICON} 4", "Flights"),
     {"value": (" 4",), "icon": "plane", "label": "Flights", "horizontal": True})
_add("image", "ui statistic", _inner(f'<img src="{DATA_URI}"> 42', "Team Members"),
     {"value": (" 42",), "image": True, "label": "Team Members"})
_add("floated-left", "ui left floated statistic", _inner("22", "Saves"),
     {"value": ("22",), "label": "Saves", "floated": "left"})
_add("floated-right", "ui right floated statistic", _inner("22", "Saves"),
     {"value": ("22",), "label": "Saves", "floated": "right"})
GROUP = (("22", "Saves"), ("31,200", "Views"), ("22", "Members"))
_add("group", "ui statistics",
     "".join(_stat("statistic", v, label) for v, label in GROUP),
     {"group": GROUP})
_add("group-three", "ui three statistics",
     "".join(_stat("statistic", v, label) for v, label in GROUP),
     {"group": GROUP, "count": "three"})
MARKUP = "\n".join(f'<div class="{cls}">{inner}</div>' for cls, inner, _, _ in VARIANTS.values())
GROUPS = ("group", "group-three")

def _token_specs() -> tuple[TokenSpec, ...]:
    """Every token of the library's table, by kind: colours (a name that is a colour or ends in
    `Color`), weights (`*FontWeight`), the composites and keywords compared as text, lengths."""
    from fomantic_qt.statistic import COLOURS, TOKENS
    colours = {"black", "white", "red", "orange", "yellow", "olive", "green", "teal", "blue",
               "violet", "purple", "pink", "brown", "grey"}
    text = {"margin", "textAlign", "maxWidth", "elementMaxWidth", "groupMargin", "elementMargin",
            "valueFont", "labelFont", "valueTextTransform", "labelTextTransform",
            "imageVerticalAlign", "horizontalGroupElementMargin", "leftFloatedMargin",
            "rightFloatedMargin", "itemGroupMargin", "itemMargin"}
    del COLOURS
    out = []
    for name in TOKENS:
        if name in text:
            kind = "text"
        elif name in colours or name.endswith("Color") or name.startswith("light"):
            kind = "colour"
        elif name.endswith("FontWeight"):
            kind = "weight"
        else:
            kind = "length"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()

FONT_DECLARED = ("fontSize", "fontWeight", "lineHeight", "textTransform", "textAlign")
ROOT_EXTRA = ("display", "flexDirection", "alignItems", "flexWrap", "marginTop", "marginRight",
              "marginBottom", "marginLeft", "maxWidth", "float")


def _parts() -> tuple[Part, ...]:
    out = [Part("value", ":scope > .value", declared=(*FONT_DECLARED, "minHeight", "display")),
           Part("label", ":scope > .label", declared=(*FONT_DECLARED, "marginLeft", "display")),
           Part("icon", ":scope > .value > i.icon", kind="icon",
                declared=("fontSize", "width", "marginRight", "opacity")),
           Part("image", ":scope > .value > img", declared=("verticalAlign",))]
    for k in (1, 2, 3):
        sel = f":scope > .statistic:nth-child({k})"
        out.append(Part(f"s{k}", sel, declared=("marginTop", "marginRight", "marginBottom",
                                                "marginLeft", "display", "minWidth")))
        out.append(Part(f"value{k}", f"{sel} > .value", declared=FONT_DECLARED))
        out.append(Part(f"label{k}", f"{sel} > .label", declared=FONT_DECLARED))
    return tuple(out)


PARTS = _parts()


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import statistic
        old = statistic.TOKENS[name]
        statistic.TOKENS[name] = value
        return f"statistic.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _icon_metrics_off() -> str:
    """The icons font's ascent is taken as 0.75 em, not 0.875 em: the icon sits several pixels
    low at the large sizes."""
    from fomantic_qt import statistic
    statistic.FA_ASCENT, statistic.FA_DESCENT = 0.75, 0.25
    return "FA_ASCENT / FA_DESCENT: 0.875 / 0.125 -> 0.75 / 0.25"


def _text_loses_to_horizontal() -> str:
    """A cascade bug no token reveals: a text value's size follows the horizontal rule."""
    from fomantic_qt import statistic
    original = statistic._value_size_token
    statistic._value_size_token = lambda size, horizontal, text: original(
        size, horizontal, text and not horizontal)
    return "_value_size_token: the horizontal rule wins over the text value's"


def _inverted_label_dark() -> str:
    """A cascade bug: `inverted` recolours the value but not the label."""
    from fomantic_qt import statistic
    original = statistic.resolve

    def resolve(*a, **kw):
        s = original(*a, **kw)
        s.label_colour = statistic.colour(statistic.TOKENS["labelColor"])
        return s
    statistic.resolve = resolve
    return "resolve: an inverted statistic keeps the dark label colour"


def _baseline_one_low() -> str:
    """Paint-only bug: the widget draws every run 1 px low; declared values, boxes and the layout
    function the probes use are unchanged."""
    from fomantic_qt import statistic
    original = statistic.Statistic.layout_now

    def layout_now(self):
        lay = original(self)
        for r in lay.value_runs:
            r.baseline += 1
        lay.label_run.baseline += 1
        return lay
    statistic.Statistic.layout_now = layout_now
    return "Statistic.layout_now: the text is drawn 1 px lower than its boxes say"


def _label_not_centred() -> str:
    """Paint-only bug: the label is drawn at the left of its box (`text-align: center` lost)."""
    from fomantic_qt import statistic
    original = statistic.layout

    def layout(*a, **kw):
        lay = original(*a, **kw)
        lay.label_run.x = lay.label.x()
        return lay
    statistic.layout = layout
    return "layout: the label is left aligned"


MUTATIONS = (
    Mutation("token-colour", 1, _token("lightTeal", "#6dfffe")),
    Mutation("token-size", 1, _token("hugeValueSize", "6.5rem")),
    Mutation("token-margin", 1, _token("elementMargin", "0 1.5em 1.1em")),
    Mutation("value-size", 2, _token("valueSize", "3.5rem"),
             "the default value is 49 px, not 56 px: it, its width and the height move"),
    Mutation("horizontal-size", 2, _token("horizontalValueSize", "3.5rem")),
    Mutation("text-size", 2, _token("textValueSize", "2.5rem")),
    Mutation("label-gap", 2, _token("horizontalLabelDistance", "1em"),
             "the label of a horizontal statistic is 3.5 px further right"),
    Mutation("floated-margin", 2, _token("rightFloatedMargin", "0 0 1em 3em"),
             "declared margins differ; the box does not move"),
    Mutation("group-spacing", 2, _token("elementMargin", "0 2em 1em"),
             "every item after the first moves right by 14 px"),
    Mutation("count-width", 2, _token("itemMargin", "0 0.5em 1em")),
    Mutation("min-height", 2, _token("textValueMinHeight", "3em"),
             "the text value is 28 px taller"),
    Mutation("image-cap", 2, _token("imageHeight", "2rem"),
             "the 42 px image is capped at 28 px"),
    Mutation("icon-metrics", 2, _icon_metrics_off,
             "the icon is 7 px low in the default value, and the line is taller"),
    Mutation("text-cascade", 2, _text_loses_to_horizontal, "a cascade bug no token reveals"),
    Mutation("inverted-label", 2, _inverted_label_dark, "a cascade bug no token reveals"),
    Mutation("paint-baseline", 2, _baseline_one_low,
             "declared values and boxes are right: only the baseline probes see it"),
    Mutation("paint-label-align", 2, _label_not_centred,
             "boxes are right: only the pixels under the label see it"),
)


def _darkest(img, box, ref):
    """(x, y) of the pixel farthest from ``ref`` in ``box`` (left, top, right, bottom)."""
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
    """The column of a flat-bottomed stem in ``box`` (``box``'s bottom is the baseline), or None:
    the leftmost column whose last row above the baseline is nearly as inked as any and whose
    pixel under the baseline is blank. A round glyph's overshoot paints a faint pixel under the
    baseline that Qt and Chromium anti-alias differently, so only a flat stem is a fair probe.
    A text drawn a pixel low has no such stem (every glyph's ink reaches the row under the
    baseline): its image then has no probe, which fails the row the reference has."""
    left, _, right, base = box
    xs = range(max(left, 0), min(right, img.width))
    if not xs or not 1 <= base < img.height:      # a run laid out outside the capture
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


def _statistic_kwargs(v: str, width: float | None = None) -> dict:
    cls, _, kw, style = VARIANTS[v]
    out = {k: val for k, val in kw.items() if k not in ("value", "image", "icon", "group",
                                                          "count")}
    from fomantic_qt.statistic import Value
    img = _qt_image() if kw.get("image") else None
    out["value"] = Value(tuple(kw["value"]), icon=kw.get("icon"), image=img)
    if style:
        from PySide6.QtGui import QColor
        out["background"] = QColor(DARK)
    out["available_width"] = AVAIL
    return out


class StatisticComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        out = []
        for v, (cls, inner, _, style) in VARIANTS.items():
            out.append(Specimen(id=f"statistic-{v}", variant=v, tag="div", classes=cls,
                                inner_html=inner, text="", states=("default",),
                                attrs={"style": style} if style else {}))
        return out

    def probe_points_for(self, specimen_id, img, style):
        """Two blank corners and, for every text run, the darkest pixel inside it (its painted
        colour) and a flat-bottomed stem's foot: the last inked row above the baseline and the
        pixel under it, which a baseline a pixel off makes inked (or the foot blank)."""
        v = specimen_id.removeprefix("statistic-")
        w, h = img.size
        ref = img.getpixel((0, 0))
        pts = {"corner-top-left": (0, 0), "corner-bottom-right": (w - 1, h - 1)}
        for i, (px_, run) in enumerate(_runs(v)):
            asc = round(0.7 * px_)
            tw = _text_extent(run, px_, v, i)
            base = int(run["baseline"])
            box = (int(run["x"]) - 1, base - asc, int(run["x"] + tw) + 2, base)
            pts[f"ink-{i}"] = _darkest(img, box, ref)
            pts[f"foot-{i}"] = _darkest(img, (box[0], base - 1, box[2], base), ref)
            x = _flat_foot(img, box, ref)
            if x is not None:
                pts[f"below-{i}"] = (x, base)
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("statistic probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.statistic import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.statistic import Statistic, Statistics
        kw = VARIANTS[specimen.variant][2]
        if "group" in kw:
            w = Statistics(list(kw["group"]), count=kw.get("count"), available_width=AVAIL,
                           parent=parent)
        else:
            w = Statistic(parent=parent, **_statistic_kwargs(specimen.variant))
        return w

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return "default"

    def qt_measure(self, widget):
        return _measure(widget)


def _text_extent(run: dict, px_: float, v: str, i: int) -> float:
    from fomantic_qt._box import text_width
    return text_width(run["text"], px_, run["weight"])


def _runs(v: str):
    """[(font px, run dict)] of every text run of a specimen, from the library's layout, in the
    specimen's own coordinates (a group's items offset)."""
    from fomantic_qt import statistic as S
    kw = VARIANTS[v][2]
    out = []
    if "group" in kw:
        gl, lays = _group(v)
        for _, rect, lay, st in lays:      # relative to the group's own box, which is the capture
            out += _layout_runs(lay, st, rect.x() - gl.box.x(), rect.y() - gl.box.y())
        return out
    kws = _statistic_kwargs(v)
    st = S.resolve(size=kws.get("size"), colour_name=kws.get("colour_name"),
                   inverted=kws.get("inverted", False), horizontal=kws.get("horizontal", False),
                   text_value=kws.get("text_value", False))
    lay = S.layout(st, kws["value"], kws["label"], kws.get("label_first", False))
    return _layout_runs(lay, st, 0.0, 0.0)             # relative to the statistic's own box


def _layout_runs(lay, st, ox, oy):
    out = [(st.value_px, {"text": r.text, "x": ox + r.x, "baseline": oy + r.baseline,
                          "weight": st.value_weight}) for r in lay.value_runs if r.text.strip()]
    r = lay.label_run
    out.append((st.label_px, {"text": r.text, "x": ox + r.x, "baseline": oy + r.baseline,
                              "weight": st.label_weight}))
    return out


def _group(v: str):
    """(GroupLayout, [((value, label), item rect, layout, style)]) of a group specimen."""
    from fomantic_qt import statistic as S
    kw = VARIANTS[v][2]
    count = kw.get("count")
    gm = S.margin_box(S.TOKENS["itemGroupMargin"] if count else S.TOKENS["groupMargin"])
    mw = S.min_width(AVAIL - gm[1] - gm[3], count)
    st = S.resolve()
    lays = [S.layout(st, S.Value((val,)), label, min_width=mw) for val, label in kw["group"]]
    gl = S.group_layout([(lay.width, lay.height) for lay in lays], AVAIL, count)
    return gl, [(item, r, lay, st) for item, r, lay in zip(kw["group"], gl.items, lays,
                                                           strict=True)]


def _rect(r, dx=0.0, dy=0.0) -> dict:
    return {"x": r.x() + dx, "y": r.y() + dy, "width": r.width(), "height": r.height()}


def _min_width_css(count: str | None) -> str:
    """A flex item's computed `min-width`: `auto`, or a counted group's percentage."""
    from fomantic_qt import statistic as S
    if not count:
        return "auto"
    return f"{float(S.COUNT_MIN_WIDTH[count].removesuffix('%')):.4f}".rstrip("0") + "%"


def _px(v: float) -> str:
    from fomantic_qt._css import fmt_px
    return fmt_px(v)


def _font_style(px_: float, weight: int, lh: float, colour_css: str) -> dict:
    from fomantic_qt._box import plain_part
    return plain_part({
        "color": colour_css, "fontSize": _px(px_), "fontWeight": str(weight),
        "lineHeight": _px(lh), "textTransform": "uppercase", "textAlign": "center"})


def _item_parts(lay, st, ox: float, oy: float, suffix: str, with_boxes: bool) -> dict:
    from fomantic_qt._css import css_colour
    parts = {}
    vcol, lcol = css_colour(st.value_colour), css_colour(st.label_colour)
    value = _font_style(st.value_px, st.value_weight, st.value_lh, vcol)
    label = _font_style(st.label_px, st.label_weight, 19.999, lcol)
    if with_boxes:
        min_h = "auto"
        if st.text_value:
            min_h = _px(st.min_height)
        value.update({"minHeight": min_h, "display": "block"})
        label.update({"marginLeft": _px(st.label_gap), "display": "block"})
    parts[f"value{suffix}"] = {"rect": _rect(lay.value, ox, oy), "style": value}
    parts[f"label{suffix}"] = {"rect": _rect(lay.label, ox, oy), "style": label}
    return parts


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import statistic as S
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import css_colour, fmt_px

    page_text = "rgba(0, 0, 0, 0.87)"
    if isinstance(widget, S.Statistics):
        gl = widget.layout_now()
        count = widget.count
        parts = {}
        st = S.resolve()
        mw = S.min_width(gl.box.width(), count)
        for k, (item, rect) in enumerate(zip(widget.statistics, gl.items, strict=True), start=1):
            lay = S.layout(st, item.value, item.label(), min_width=mw)
            parts[f"s{k}"] = {"rect": _rect(rect), "style": plain_part({
                "color": page_text, "marginTop": _px(gl.item_margin[0]),
                "marginRight": _px(gl.item_margin[1]), "marginBottom": _px(gl.item_margin[2]),
                "marginLeft": _px(gl.item_margin[3]), "display": "flex",   # a flex item
                "minWidth": _min_width_css(count)})}
            parts.update(_item_parts(lay, st, rect.x(), rect.y(), str(k), False))
        box = gl.box
        style = {**Box(background=QColor(0, 0, 0, 0), color=S.colour("#000000"),
                       font_px=14.0).css(), "color": page_text, "display": "flex",
                 "flexDirection": "row", "alignItems": "flow-start", "flexWrap": "wrap",
                 "marginTop": _px(gl.margin[0]), "marginRight": _px(gl.margin[1]),
                 "marginBottom": _px(gl.margin[2]), "marginLeft": _px(gl.margin[3]),
                 "maxWidth": "none", "float": "none"}
        return {"style": style, "parts": parts,
                "box": {"x": box.x(), "y": box.y(), "width": box.width(), "height": box.height()}}
    s = widget.style_now()
    lay = widget.layout_now()
    m = S.resolve_margin(floated=widget.floated)
    ox = widget.margins[3]
    parts = _item_parts(lay, s, ox, 0.0, "", True)
    parts = {"value": parts["value"], "label": parts["label"]}
    if lay.icon is not None:
        parts["icon"] = {"rect": _rect(lay.icon, ox), "style": plain_part({
            "color": css_colour(s.value_colour), "fontSize": fmt_px(s.value_px),
            "width": fmt_px(lay.icon.width()), "marginRight": "0px"})}
    if lay.image is not None:
        parts["image"] = {"rect": _rect(lay.image, ox), "style": plain_part({
            "color": css_colour(s.value_colour), "verticalAlign": "baseline"})}
    bg = widget.background if widget.background is not None else QColor(0, 0, 0, 0)
    style = {**Box(background=bg, color=S.colour("#000000"), font_px=14.0).css(),
             "color": page_text, "display": "flex" if widget.floated else "inline-flex",
             "flexDirection": "row" if s.horizontal else "column",
             "alignItems": "center" if s.horizontal else "normal", "flexWrap": "nowrap",
             "marginTop": _px(m[0]), "marginRight": _px(m[1]), "marginBottom": _px(m[2]),
             "marginLeft": _px(m[3]), "maxWidth": "none", "float": widget.floated or "none"}
    return {"style": style, "parts": parts,
            "box": {"x": ox, "y": 0.0, "width": lay.width, "height": lay.height}}


COMPONENT = StatisticComponent(
    name="statistic",
    fomantic_type="view",
    fomantic_name="statistic",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "statistic", "icon"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS) + 100),   # a group reaches below its cell
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    mutations=MUTATIONS,
)
