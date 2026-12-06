# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.divider`: plain, hidden, section, horizontal (with
text) and vertical (inside a box that is its positioning context).

Own markup (the markup policy in harness.component): one `div` per variant.
A vertical divider is `position: absolute` and needs a positioned box around
it; the gallery gives it one, a 60 px tall `position: relative` wrapper with
no class (its centre line is what splits it into two columns, there is no grid
in the way). That wrapper is the specimen root of the vertical divider, so its
box is what tier 2 compares as the outer box, and the divider itself and its
two `::before` / `::after` lines are parts.
"""

from __future__ import annotations

from harness.component import Component, Mutation, Part, Specimen, TokenSpec

from fomantic_qt import divider as _divider

TEXT = "Or"
VARIANTS = {"plain": "ui divider", "hidden": "ui hidden divider",
            "section": "ui section divider", "horizontal": "ui horizontal divider",
            "vertical": "ui vertical divider"}
LABELLED = ("horizontal", "vertical")
MARKUP = "\n".join(f'<div class="{cls}">{TEXT if v in LABELLED else ""}</div>'
                   for v, cls in VARIANTS.items())
BOX_H = 60
WRAPPER_STYLE = f"position: relative; height: {BOX_H}px"
VIEWPORT_W = 400
PAGE_PAD = 16
BORDERS = tuple(f"border{s}{k}" for k in ("Width", "Color")
                for s in ("Top", "Right", "Bottom", "Left"))
LINE = ("borderLeftWidth", "borderLeftColor", "borderRightWidth", "borderRightColor")

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("medium", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("color", "colour"),
    TokenSpec("fontWeight", "weight"),
    TokenSpec("letterSpacing", "length"),
    TokenSpec("shadowColor", "colour"),
    TokenSpec("shadowWidth", "length"),
    TokenSpec("highlightColor", "colour"),
    TokenSpec("highlightWidth", "length"),
    TokenSpec("horizontalDividerMargin", "length"),
    TokenSpec("verticalDividerMargin", "length"),
    TokenSpec("sectionMargin", "length"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import divider
        old = divider.TOKENS[name]
        divider.TOKENS[name] = value
        return f"divider.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _hidden_keeps_rule() -> str:
    """A cascade bug: `.ui.hidden.divider` keeps its borders' colours."""
    from fomantic_qt import divider
    original = divider.resolve

    def resolve(variant="plain"):
        return original("plain" if variant == "hidden" else variant)
    divider.resolve = resolve
    return "resolve: a hidden divider resolves as a plain one"


def _flipped_line_image() -> str:
    """Paint-only bug: the horizontal divider's line image is drawn upside down,
    which no declared value (the image's URL, its position) reveals."""
    from fomantic_qt import divider
    original = divider.line_image
    divider.line_image = lambda: original().mirrored(False, True)
    return "line_image: the 1440 x 2 line image is flipped vertically"


MUTATIONS = (
    Mutation("token-colour", 1, _token("shadowColor", "rgba(34, 36, 38, 0.16)")),
    Mutation("section-margin", 2, _token("sectionMargin", "30px")),
    Mutation("text-gap", 2, _token("horizontalDividerMargin", "21px"),
             "the line ends 7 px closer to the text: the gap probe sees it"),
    Mutation("vertical-gap", 2, _token("verticalDividerMargin", "10px"),
             "the two vertical lines grow 4 px: only their part rects see it"),
    Mutation("cascade", 2, _hidden_keeps_rule, "a cascade bug no token reveals"),
    Mutation("line-paint", 2, _flipped_line_image,
             "only the pixel probes on the line's dark row can see it"),
)


class DividerComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = []
        for v, el in found.items():
            if v == "vertical":
                out.append(Specimen(
                    id=f"divider-{v}", variant=v, tag="div", classes="",
                    inner_html=f'<div class="{self.wanted[v]}">{el.inner_html}</div>',
                    text=el.text, states=("default",), attrs={"style": WRAPPER_STYLE}))
            else:
                out.append(Specimen(id=f"divider-{v}", variant=v, tag=el.tag,
                                    classes=self.wanted[v], inner_html=el.inner_html,
                                    text=el.text, states=("default",)))
        return out

    def probe_points(self, img, style):
        """The two border rows of a plain divider; for a horizontal one the line's
        dark row on both sides and in the gap before the text; for a vertical one
        the two columns of the upper line and the gap below it."""
        w, h = img.size
        if h == BOX_H:   # the vertical divider's wrapper
            return {"line-dark": (w // 2, 8), "line-light": (w // 2 + 1, 8),
                    "line-below": (w // 2, 52), "gap": (w // 2, 20)}
        if h == 14:      # the horizontal divider (line-height 1 at 14 px)
            # the line ends 1em (14 px) before the text cell, at 159.3 on the left
            return {"line-left": (150, 7), "line-right": (w - 150, 7),
                    "line-end-left": (157, 7), "line-end-right": (w - 157, 7),
                    "gap-left": (166, 7), "gap-right": (w - 166, 7)}
        return {"top-rule": (w // 2, 0), "bottom-rule": (w // 2, 1), "left-rule": (2, 0)}

    def qt_tokens(self):
        from fomantic_qt.divider import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.divider import Divider
        w = Divider(TEXT if specimen.variant in LABELLED else "", specimen.variant,
                    width=VIEWPORT_W - 2 * PAGE_PAD, height=BOX_H, parent=parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        from fomantic_qt.divider import line_image_css

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        s = widget.style_now()
        lay = widget.layout_now()
        b = s.box
        vertical = widget.variant == "vertical"
        style = {**b.css(), **b.border_css(), "marginTop": fmt_px(s.margin_top),
                 "marginBottom": fmt_px(s.margin_bottom), "display": s.display,
                 "letterSpacing": "normal" if vertical else fmt_px(s.letter_spacing),
                 "textTransform": "none" if vertical else "uppercase"}
        text = css_colour(s.text_color)
        parts = {}
        if widget.variant == "horizontal":
            for name, cell, pos in (("before", lay.before, "calc(100% - 14px) 50%"),
                                    ("after", lay.after, "14px 50%")):
                parts[name] = {"style": plain_part({
                    "color": text, "backgroundImage": line_image_css(),
                    "backgroundPosition": pos, "backgroundRepeat": "no-repeat",
                    "display": "table-cell", "width": fmt_px(cell.width()),
                    "height": fmt_px(cell.height())})}
        if vertical:
            parts["divider"] = {"rect": rect(lay.text), "style": plain_part({
                "color": text, "fontSize": fmt_px(s.font_px), "fontWeight": str(s.text_weight),
                "letterSpacing": fmt_px(s.letter_spacing), "textTransform": "uppercase",
                "display": "block", "lineHeight": fmt_px(s.line_height)})}
            for name, line in (("vbefore", lay.before), ("vafter", lay.after)):
                parts[name] = {"rect": rect(line), "style": plain_part({
                    "color": text, "borderLeftWidth": "1px", "borderRightWidth": "1px",
                    "borderLeftColor": css_colour(s.shadow),
                    "borderRightColor": css_colour(s.highlight)})}
        return {"style": style, "parts": parts, "box": widget.box_dict()}


COMPONENT = DividerComponent(
    name="divider",
    fomantic_type="element",
    fomantic_name="divider",
    markup=MARKUP,
    wanted=VARIANTS,
    css=("reset", "site", "divider"),
    # a divider's top margin collapses through its cell and pushes every later
    # cell down (14 + 14 + 28 + 14 px before the last): room for that
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + 60 * len(VARIANTS) + 100),
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(Part("before", "", pseudo="::before",
                declared=("backgroundPosition", "backgroundRepeat", "display"),
                measured=("width", "height")),
           Part("after", "", pseudo="::after",
                declared=("backgroundPosition", "backgroundRepeat", "display"),
                measured=("width", "height")),
           Part("divider", ".divider", declared=("fontSize", "fontWeight", "letterSpacing",
                                                 "textTransform", "display", "lineHeight")),
           Part("vbefore", ".divider::before", declared=LINE),
           Part("vafter", ".divider::after", declared=LINE)),
    declared_extra=BORDERS + ("marginTop", "marginBottom", "display", "letterSpacing",
                              "textTransform"),
    mutations=MUTATIONS,
)
