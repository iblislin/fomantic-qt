# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for the icon buttons: `ui icon button`, `ui labeled icon button`,
`ui right labeled icon button` and a `ui button` with an inline icon (left of its text, and
right of it with the `right` icon).

Own markup (the markup policy in harness.component): the example page ships the first three
with Font Awesome's `heart`; the inline ones are this module's. The icon is a Phosphor glyph on
the Qt side and Font Awesome in the reference, so its box, colour, opacity and tint are
compared and its shape is n/a. A labeled icon button's tint (`rgba(0, 0, 0, 0.05)` over the
button's own background) is the icon part's declared background and a pixel probe on both
sides.

Tier 4: a pointer click on the icon is a click on the button (the icon is not a control of
its own), and a labeled button activates from the keyboard like any button.
"""

from __future__ import annotations

from harness.component import Mutation, Observable, Part, Specimen, TokenSpec, TransitionSample
from harness.components import button as _button

ICON = '<i class="heart icon"></i>'
RIGHT_ICON = '<i class="right heart icon"></i>'
# variant -> (class list, inner html, Button kwargs)
VARIANTS: dict[str, tuple[str, str, dict]] = {
    "icon": ("ui icon button", ICON, {"icon": "heart"}),
    "primary-icon": ("ui primary icon button", ICON, {"icon": "heart", "variant": "primary"}),
    "labeled": ("ui labeled icon button", f"{ICON}Labeled",
                {"icon": "heart", "labeled": True}),
    "right-labeled": ("ui right labeled icon button", f"{ICON}Labeled",
                      {"icon": "heart", "labeled": True, "icon_side": "right"}),
    "inline": ("ui button", f"{ICON}Inline", {"icon": "heart"}),
    "inline-right": ("ui basic button", f"Inline{RIGHT_ICON}",
                     {"icon": "heart", "icon_side": "right", "variant": "basic"}),
}
TEXT = {"icon": "", "primary-icon": "", "labeled": "Labeled", "right-labeled": "Labeled",
        "inline": "Inline", "inline-right": "Inline"}
MARKUP = "\n".join(f'<button class="{cls}">{inner}</button>' for cls, inner, _ in VARIANTS.values())
STATES = ("default", "hover", "focus", "active")

_EXTRA = (
    TokenSpec("iconDistance", "length"),
    TokenSpec("iconOpacity", "number"),
    TokenSpec("iconButtonOpacity", "number"),
    TokenSpec("labeledIconWidth", "length"),
    TokenSpec("labeledIconBackgroundColor", "colour"),
    TokenSpec("labeledIconPadding", "length"),
)
TOKEN_SPECS: tuple[TokenSpec, ...] = (*_button.TOKEN_SPECS, *_EXTRA)


# -- mutations ---------------------------------------------------------------

def _extra(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import button
        old = button.EXTRA_TOKENS[name]
        button.EXTRA_TOKENS[name] = value
        return f"button.EXTRA_TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _tint_dropped() -> str:
    from PySide6.QtGui import QColor

    from fomantic_qt import button
    button.Button.icon_background = lambda self: QColor(0, 0, 0, 0)
    return "Button.icon_background: a labeled icon has no tint"


def _right_labeled_on_left() -> str:
    from fomantic_qt import button
    original = button.Button._layout

    def layout(self):
        lay = original(self)
        if self._labeled and self._icon_side == "right":
            lay.icon.moveLeft(0)
        return lay
    button.Button._layout = layout
    return "Button._layout: a right labeled icon sits at the left edge"


def _icon_ignores_clicks() -> str:
    from fomantic_qt import button
    button.Button.hitButton = lambda self, pos: (
        self.icon_rect() is None or not self.icon_rect().contains(pos.x(), pos.y()))
    return "Button.hitButton: a click on the icon does nothing"


MUTATIONS = (
    Mutation("token-tint", 1, _extra("labeledIconBackgroundColor", "rgba(0, 0, 0, 0.06)"),
             "the tint's alpha is off by a hundredth"),
    Mutation("icon-gap", 2, _extra("iconDistance", "9px"), "the inline icon's margin is 9 px"),
    Mutation("labeled-width", 2, _extra("labeledIconWidth", "38px"),
             "the labeled icon's square is 38 px"),
    Mutation("icon-opacity", 2, _extra("iconButtonOpacity", "0.8"),
             "an icon-only button's icon is 0.8 opaque, not 0.9"),
    Mutation("tint", 2, _tint_dropped, "a labeled icon has no tint"),
    Mutation("right-side", 2, _right_labeled_on_left,
             "a right labeled icon is painted on the left"),
    Mutation("duration", 3, _button._transition("background-color", "duration", "150ms")),
    Mutation("icon-click", 4, _icon_ignores_clicks),
)


class ButtonIconComponent(_button.ButtonComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()
        return [Specimen(id=f"bi-{v}", variant=v, tag="button", classes=cls, inner_html=inner,
                         text=TEXT[v], states=STATES)
                for v, (cls, inner, _kw) in VARIANTS.items()]

    def probe_points(self, img, style):
        """A pixel of the padding area at the top left, two edge midpoints, and (labeled) the
        icon's tint next to the glyph; never the text or the glyph."""
        from harness.values import parse_px
        w, h = img.size
        pts = {"background": (max(int(parse_px(style["paddingLeft"]) // 2), 2), 2),
               "edge-top": (w // 2, 0), "edge-left": (0, h // 2)}
        if parse_px(style["paddingLeft"]) > 50:      # `ui labeled icon button`: the 36 px square
            pts["tint"] = (18, 3)
        elif parse_px(style["paddingRight"]) > 50:   # `right labeled`: the square is at the right
            pts["tint"] = (w - 18, 3)
        return pts

    def qt_tokens(self):
        from fomantic_qt.button import EXTRA_TOKENS
        from fomantic_qt.tokens import TOKENS
        merged = {**TOKENS, **EXTRA_TOKENS}
        return {t.name: merged[t.name] for t in TOKEN_SPECS}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button import Button
        kw = dict(VARIANTS[specimen.variant][2])
        variant = kw.pop("variant", "default")
        b = Button(specimen.text, variant, parent, **kw)
        b.resize(b.sizeHint())
        return b

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        out = super().qt_measure(widget)
        top, right, bottom, left = widget.padding()
        out["style"].update(paddingTop=f"{top:g}px", paddingRight=f"{right:g}px",
                            paddingBottom=f"{bottom:g}px", paddingLeft=f"{left:g}px")
        r = widget.icon_rect()
        s = widget.style_now()
        left_labeled = widget._labeled and widget._icon_side == "left"
        right_labeled = widget._labeled and widget._icon_side == "right"
        radius = fmt_px(widget.corner_radius(0))
        out["parts"] = {"icon": {
            "rect": {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()},
            "style": plain_part({
                "color": css_colour(s.color),
                "fontSize": fmt_px(widget._em("medium")), "opacity": f"{widget.icon_opacity():g}",
                "backgroundColor": css_colour(widget.icon_background()),
                "borderTopLeftRadius": radius if left_labeled else "0px",
                "borderTopRightRadius": radius if right_labeled else "0px"})}}
        return out

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        c = widget.icon_rect().center()
        return widget, QPoint(round(c.x()), round(c.y()))


COMPONENT = ButtonIconComponent(
    name="button-icon",
    fomantic_type="element",
    fomantic_name="button",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _i, _k) in VARIANTS.items()},
    css=("reset", "site", "button", "icon"),
    viewport=(400, 16 * 2 + 60 * len(VARIANTS)),
    token_specs=TOKEN_SPECS,
    parts=(Part("icon", ".icon", kind="icon", declared=("fontSize",)),),
    scenario_parts={"icon": ".icon"},
    transitions=tuple(TransitionSample(f"bi-{v}", "hover") for v in ("icon", "labeled")),
    timing_specimen="bi-icon",
    frame_values=(),
    mutations=MUTATIONS,
)
