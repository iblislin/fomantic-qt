# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `i.icon`: sizes mini to massive, disabled, 13 colours,
circular, bordered, inverted circular, link (hover fade) and loading (spin).

Own markup (the markup policy in harness.component): one `<i>` per variant.
The reference draws Font Awesome glyphs from Fomantic's icon font, the Qt
side Phosphor glyphs (docs/harness.md, Tiers and tolerances): the whole icon box is one
icon part, so its box, colour and transform are compared and the glyph shape
is reported `n/a: different icon set` and masked out of the diff image.
"""

from __future__ import annotations

from harness.component import (Component, Mutation, Part, Specimen, TokenSpec,
                               TransitionSample)

from fomantic_qt import icon as _icon

COLOURS = _icon.COLOURS
SIZES = tuple(s for s in _icon.SIZES if s not in ("medium", "massive"))
GLYPH = ("search", "search")  # Fomantic class, kwargs name

# variant -> (class list, Icon kwargs, states). `massive` is last: it is 112 px
# tall and the viewport leaves room below the last cell for it.
VARIANTS: dict[str, tuple[str, dict, tuple[str, ...]]] = {
    "default": ("search icon", {}, ("default",)),
    **{s: (f"{s} search icon", {"size": s}, ("default",)) for s in SIZES},
    "disabled": ("disabled search icon", {"disabled": True}, ("disabled",)),
    **{c: (f"{c} search icon", {"colour": c}, ("default",)) for c in COLOURS},
    "circular": ("circular search icon", {"shape": "circular"}, ("default",)),
    "bordered": ("bordered search icon", {"shape": "bordered"}, ("default",)),
    "inverted-circular": ("inverted circular search icon",
                          {"shape": "circular", "inverted": True}, ("default",)),
    "link": ("link search icon", {"link": True}, ("default", "hover")),
    "loading": ("loading notched circle icon", {"name": "notched circle", "loading": True},
                ("default",)),
    "massive": ("massive search icon", {"size": "massive"}, ("default",)),
}
MARKUP = "\n".join(f'<i class="{cls}"></i>' for cls, _, _ in VARIANTS.values())
VIEWPORT = (400, 2 * 16 + 60 * len(VARIANTS) + 60)

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("disabledOpacity", "number"),
    TokenSpec("textColor", "colour"),
    TokenSpec("width", "length"),
    TokenSpec("height", "length"),
    TokenSpec("distanceFromText", "length"),
    TokenSpec("opacity", "number"),
    TokenSpec("linkOpacity", "number"),
    TokenSpec("loadingDuration", "duration"),
    TokenSpec("circularSize", "length"),
    TokenSpec("borderedSize", "length"),
    TokenSpec("circularShadow", "shadow"),
    TokenSpec("borderedShadow", "shadow"),
    *(TokenSpec(s, "length") for s in _icon.SIZES),
    TokenSpec("white", "colour"),
    *(TokenSpec(c, "colour") for c in COLOURS),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import icon
        old = icon.TOKENS[name]
        icon.TOKENS[name] = value
        return f"icon.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _inverted_keeps_ring() -> str:
    """A cascade bug no token reveals: `i.inverted.circular.icon` keeps the grey ring."""
    from fomantic_qt import icon
    original = icon.resolve

    def resolve(*a, **kw):
        s = original(*a, **kw)
        if kw.get("inverted") and kw.get("shape"):
            s.box.shadows = [icon._shadow(icon.TOKENS["circularShadow"], s.box.font_px)]
        return s
    icon.resolve = resolve
    return "resolve: inverted circular keeps its box-shadow ring"


def _thin_ring() -> str:
    """Paint-only bug: the ring is declared 0.1em but painted half as thick."""
    from fomantic_qt import icon
    original = icon.inset_ring
    icon.inset_ring = lambda rect, radius, spread: original(rect, radius, spread / 2)
    return "inset_ring: the ring is painted half as thick as declared"


MUTATIONS = (
    Mutation("token-colour", 1, _token("red", "#db2829"), "off-by-one colour"),
    Mutation("size", 2, _token("big", "2.1em"), "icon font size, box and glyph"),
    Mutation("ring-cascade", 2, _inverted_keeps_ring,
             "inverted circular cascade bug no token reveals"),
    Mutation("ring-paint", 2, _thin_ring,
             "only the pixel probe on the ring can see it: declared values are unchanged"),
    Mutation("link-duration", 3, _token("defaultDuration", "150ms")),
    Mutation("link-easing", 3, _token("defaultEasing", "linear")),
    Mutation("spin-duration", 3, _token("loadingDuration", "1500ms"),
             "only the sampled frames can see it"),
)


class IconComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"icon-{v}", variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=el.text, states=VARIANTS[v][2],
                         disabled=bool(VARIANTS[v][1].get("disabled")))
                for v, el in found.items()]

    def probe_points(self, img, style):
        """The bottom-left corner (clear of the magnifier and of the notched
        circle), and for a disc or ring the ring's top midpoint, the column
        beside its left midpoint and an interior point clear of the glyph."""
        w, h = img.size
        pts = {"corner": (0, h - 1)}
        if style["boxShadow"] != "none" or style["backgroundColor"].replace(" ", "") not in (
                "rgba(0,0,0,0)",):
            pts.update({"ring-top": (w // 2, 0), "ring-left": (1, h // 2),
                        "inside": (w // 2, 3)})
        return pts

    def probe_points_for(self, specimen_id, img, style):
        """A spinning icon's box is not the same size on both sides in a frame
        (the browser's is the rotated bounding box), so its one probe is the
        top-left corner, which exists in every frame's image on both sides."""
        if specimen_id == "icon-loading":
            return {"corner": (0, 0)}
        return self.probe_points(img, style)

    def qt_tokens(self):
        from fomantic_qt.icon import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.icon import Icon
        kwargs = dict(VARIANTS[specimen.variant][1])
        w = Icon(kwargs.pop("name", "search"), parent=parent, **kwargs)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "hover":
            qt_driver.enter(widget)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._css import fmt_px
        s = widget.style_now()
        b = s.box
        vertical = "baseline" if widget.variant["size"] == "medium" or widget.variant["shape"] \
            else "middle"
        style = {**b.css(), "marginRight": fmt_px(s.margin_right),
                 "width": fmt_px(s.width), "height": fmt_px(s.height),
                 "verticalAlign": vertical}
        glyph = {**b.part_css(), "opacity": f"{widget._opacity.value:g}",
                 "transform": widget.transform_css()}
        style["opacity"] = glyph["opacity"]
        box = widget.box_dict()
        return {"style": style, "parts": {"glyph": {"rect": box, "style": glyph}},
                "box": box}

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.icon import declared_transitions
        return declared_transitions(widget)

    def qt_frame_parts(self, widget):
        if widget.loading:
            return {"glyph": {"transform": widget.transform_css()}}
        if widget.tracks():
            return {"glyph": {"opacity": f"{widget._opacity.value:.4f}"}}
        return {}


COMPONENT = IconComponent(
    name="icon",
    fomantic_type="element",
    fomantic_name="icon",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _, _) in VARIANTS.items()},
    css=("reset", "site", "icon", "loader"),   # `animation: loader` lives in loader.css
    viewport=VIEWPORT,
    token_specs=TOKEN_SPECS,
    parts=(Part("glyph", "", kind="icon", declared=("transform", "opacity")),),
    declared_extra=("marginRight", "width", "height", "verticalAlign"),
    transitions=(TransitionSample("icon-link", "hover"),
                 TransitionSample("icon-loading", "default")),
    timing_specimen="icon-link",
    mutations=MUTATIONS,
)
