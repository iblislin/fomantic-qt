# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.label`: default, link, basic, 13 colours, basic
colour, 7 sizes, 4 pointing directions and basic pointing.

Own markup (the markup policy in harness.component): one element per
variant, written from the class names in label.css. ``pointing below`` is
spelt with Fomantic's documented alias ``bottom pointing``, because the
own-markup check requires every class to appear as a `.class` selector and
label.css spells `below` only inside `[class*="pointing below"]`.
"""

from __future__ import annotations

from harness.component import (Component, FrameValue, Mutation, Part, Specimen, TokenSpec,
                               TransitionSample)

from fomantic_qt import label as _label

COLOURS = _label.COLOURS
SIZES = tuple(s for s in _label.SIZES if s != "medium")
OUTSET = 8  # px: the arrow reaches 0.6666em * sqrt(2) / 2 = 5.66 px past the box

# variant -> (class list, Label kwargs). The link label is the default's
# element rendered as <a> (`a.ui.label`), see specimens().
VARIANTS: dict[str, tuple[str, dict]] = {
    "default": ("ui label", {}),
    "basic": ("ui basic label", {"basic": True}),
    **{c: (f"ui {c} label", {"colour": c}) for c in COLOURS},
    "basic-red": ("ui basic red label", {"basic": True, "colour": "red"}),
    **{s: (f"ui {s} label", {"size": s}) for s in SIZES},
    "pointing-above": ("ui pointing label", {"pointing": "above"}),
    "pointing-below": ("ui bottom pointing label", {"pointing": "below"}),
    "pointing-left": ("ui left pointing label", {"pointing": "left"}),
    "pointing-right": ("ui right pointing label", {"pointing": "right"}),
    "basic-pointing": ("ui basic pointing label", {"basic": True, "pointing": "above"}),
}
LINK = ("link", {"link": True})
TEXT = "Label"

MARKUP = "\n".join(f'<div class="{cls}">{TEXT}</div>' for cls, _ in VARIANTS.values())

BORDERS = tuple(f"border{s}{k}" for k in ("Width", "Color")
                for s in ("Top", "Right", "Bottom", "Left"))
MARGINS = ("marginTop", "marginRight", "marginBottom", "marginLeft")

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("labelTransitionDuration", "duration"),
    TokenSpec("labelTransitionEasing", "easing"),
    *(TokenSpec(s, "length") for s in _label.SIZES),
    TokenSpec("backgroundColor", "colour"),
    TokenSpec("color", "colour"),
    TokenSpec("verticalPadding", "length"),
    TokenSpec("horizontalPadding", "length"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("fontWeight", "weight"),
    TokenSpec("labelHoverBackgroundColor", "colour"),
    TokenSpec("labelHoverTextColor", "colour"),
    TokenSpec("basicBorderWidth", "length"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("textColor", "colour"),
    TokenSpec("white", "colour"),
    TokenSpec("pointingTriangleSize", "length"),
    TokenSpec("pointingVerticalDistance", "length"),
    TokenSpec("pointingBorderWidth", "length"),
    *(TokenSpec(c, "colour") for c in COLOURS),
    *(TokenSpec(f"{c}TextColor", "colour") for c in COLOURS),
)


# -- mutations ---------------------------------------------------------------

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import label
        old = label.TOKENS[name]
        label.TOKENS[name] = value
        return f"label.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _basic_colour_text_lost() -> str:
    """A cascade bug: `.ui.basic.red.label` keeps the basic grey text colour."""
    from fomantic_qt import label
    original = label.resolve

    def resolve(*a, **kw):
        s = original(*a, **kw)
        if kw.get("basic") and kw.get("colour"):
            s.box.color = label.colour(label.TOKENS["textColor"])
        return s
    label.resolve = resolve
    return "resolve: basic + colour keeps the basic text colour"


def _arrow_sides_swapped() -> str:
    from fomantic_qt import label
    label._ARROW_BORDERS["above"] = (0, 1, 1, 0)
    return "_ARROW_BORDERS['above']: (1, 0, 0, 1) -> (0, 1, 1, 0)"


def _transition(key: str, value: str):
    def apply() -> str:
        from fomantic_qt import label
        name = label.TRANSITIONS[0][key]
        old = label.TOKENS[name]
        label.TOKENS[name] = value
        return f"label.TOKENS[{name!r}] (transition {key}): {old} -> {value}"
    return apply


MUTATIONS = (
    Mutation("token-colour", 1, _token("red", "#db2829"), "off-by-one colour"),
    Mutation("padding", 2, _token("horizontalPadding", "11px")),
    Mutation("cascade", 2, _basic_colour_text_lost,
             "basic + colour cascade bug no token reveals"),
    Mutation("arrow-sides", 2, _arrow_sides_swapped,
             "pointing-above arrow outlined on the wrong sides"),
    Mutation("pointing-margin", 2, _token("pointingVerticalDistance", "10px")),
    Mutation("duration", 3, _transition("duration", "150ms")),
    Mutation("easing", 3, _transition("easing", "linear")),
)


class LabelComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = []
        for variant, el in found.items():
            out.append(Specimen(id=f"label-{variant}", variant=variant, tag=el.tag,
                                classes=self.wanted[variant], inner_html=el.inner_html,
                                text=el.text, states=("default",)))
            if variant == "default":
                out.append(Specimen(id="label-link", variant="link", tag="a",
                                    classes=self.wanted[variant], inner_html=el.inner_html,
                                    text=el.text, states=("default", "hover")))
        return out

    def probe_points(self, img, style):
        """Padding-area background, the left edge, and the arrow if pointing."""
        from harness.values import parse_px
        o = OUTSET
        w, h = img.size[0] - 2 * o, img.size[1] - 2 * o
        bl = parse_px(style["borderLeftWidth"])
        pts = {"background": (o + int(bl + parse_px(style["paddingLeft"]) / 2), o + h // 2),
               "edge-left": (o, o + h // 2)}
        if parse_px(style["marginTop"]) > 0:
            pts["arrow"] = (o + w // 2, o - 2)
        elif parse_px(style["marginBottom"]) > 0:
            pts["arrow"] = (o + w // 2, o + h + 1)
        elif parse_px(style["marginLeft"]) > 0:
            pts["arrow"] = (o - 2, o + h // 2)
        elif parse_px(style["marginRight"]) > 0:
            pts["arrow"] = (o + w + 1, o + h // 2)
        return pts

    def qt_tokens(self):
        from fomantic_qt.label import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.label import Label
        kwargs = LINK[1] if specimen.variant == "link" else VARIANTS[specimen.variant][1]
        w = Label(specimen.text, parent=parent, **kwargs)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "hover":
            qt_driver.enter(widget)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        s = widget.style_now()
        style = {**s.box.css(), **s.box.border_css(),
                 **{k: fmt_px(v) for k, v in zip(MARGINS, s.margins)}}
        parts = {}
        if s.arrow:
            a = s.arrow
            ast = {"color": css_colour(s.box.color), "backgroundColor": css_colour(a.background),
                   "width": fmt_px(a.size), "height": fmt_px(a.size)}
            for side, bw in zip(("Top", "Right", "Bottom", "Left"), a.border_width):
                ast[f"border{side}Width"] = fmt_px(bw)
                ast[f"border{side}Color"] = css_colour(a.border_color)
            parts["arrow"] = {"style": plain_part(ast)}
        return {"style": style, "parts": parts, "box": widget.box_dict()}

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.label import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {"color": widget.style_now().box.color.name(QColor.NameFormat.HexArgb),
                "background": widget.tracks()[0].value.name(QColor.NameFormat.HexArgb)}


COMPONENT = LabelComponent(
    name="label",
    fomantic_type="element",
    fomantic_name="label",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _) in VARIANTS.items()},
    css=("reset", "site", "label"),
    viewport=(400, 16 * 2 + 60 * (len(VARIANTS) + 1)),
    font_px=12.0,
    token_specs=TOKEN_SPECS,
    parts=(Part("arrow", "", pseudo="::before", declared=BORDERS,
                measured=("width", "height")),),
    declared_extra=BORDERS + MARGINS,
    capture_outset=OUTSET,
    transitions=(TransitionSample("label-link", "hover"),),
    timing_specimen="label-link",
    frame_values=(FrameValue("color", None, "color", "alpha"),),
    mutations=MUTATIONS,
)
