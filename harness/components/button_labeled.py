# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `ui labeled button`: a `ui button` followed by a `ui basic label`
(button.css `.ui.labeled.button`), default and primary.

Own markup (the markup policy in harness.component): the example in Fomantic's documentation,
written from the class names. Both specimens share the class set `ui labeled button`, which the
extractor cannot tell apart, so ``specimens()`` builds the inner HTML from this module's own
constants; ``extract()`` still validates the whole of ``MARKUP`` against the stylesheets.

The wrapper is the specimen root; the button and the label are parts. The label is an
inline-flex item as tall as the button with its text centred, it overlaps the button's last
pixel column (``margin: 0 0 0 -1px``), and the two square their joined corners. Hover, focus
and pressed states belong to the button (the label is not a link here).

Tier 4: a click on the button or on the label is a click on the pair, Tab reaches only the
button, and Enter activates it.
"""

from __future__ import annotations

from harness.component import (BrowserState, Mutation, Part, Specimen, TokenSpec,
                               TransitionSample)
from harness.components import button as _button

TEXT, LABEL = "Like", "2,048"
VARIANTS = {"default": "ui button", "primary": "ui primary button"}
MARKUP = "\n".join(
    f'<div class="ui labeled button"><button class="{cls}">{TEXT}</button>'
    f'<div class="ui basic label">{LABEL}</div></div>' for cls in VARIANTS.values())
STATES = ("default", "hover", "focus", "active")
FORCED = {"hover": ("hover",), "focus": ("focus",), "active": ("hover", "active")}

# The label's own tokens are resolved in the label's scope, by the `label` row.
TOKEN_SPECS: tuple[TokenSpec, ...] = _button.TOKEN_SPECS


# -- mutations ---------------------------------------------------------------

def _overlap(px: int):
    def apply() -> str:
        from fomantic_qt import button
        old = button.LABEL_OVERLAP_PX
        button.LABEL_OVERLAP_PX = px
        return f"button.LABEL_OVERLAP_PX: {old} -> {px}"
    return apply


def _label_bigger() -> str:
    """The label is the button's `large` size (16 px) instead of its 14 px."""
    from fomantic_qt import label
    original = label.Label.__init__

    def init(self, text="", *a, **kw):
        if kw.get("basic") and kw.get("size") == "large":
            kw["size"] = "big"
        original(self, text, *a, **kw)
    label.Label.__init__ = init
    return "Label.__init__: the joined label is `big`, not 14 px"


def _all_corners_round() -> str:
    from fomantic_qt import button
    original = button.Button.set_corners
    button.Button.set_corners = lambda self, corners: original(self, (True,) * 4)
    return "Button.set_corners: the joined side of the button is round"


def _label_clicks_ignored() -> str:
    from fomantic_qt import button
    button.LabeledButton.eventFilter = lambda self, obj, event: False
    return "LabeledButton.eventFilter: a click on the label does nothing"


MUTATIONS = (
    Mutation("token-colour", 1, _button.MUTATIONS[0].apply, "off-by-one colour"),
    Mutation("overlap", 2, _overlap(3), "the label overlaps the button by 3 px, not 1"),
    Mutation("label-size", 2, _label_bigger, "the label is a bigger label"),
    Mutation("corners", 2, _all_corners_round, "the joined corners are round"),
    Mutation("duration", 3, _button._transition("background-color", "duration", "150ms")),
    Mutation("label-click", 4, _label_clicks_ignored),
)


class ButtonLabeledComponent(_button.ButtonComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()
        return [Specimen(
            id=f"lb-{v}", variant=v, tag="div", classes="ui labeled button",
            inner_html=f'<button class="{cls}">{TEXT}</button>'
                       f'<div class="ui basic label">{LABEL}</div>',
            text=TEXT, states=STATES) for v, cls in VARIANTS.items()]

    def browser_state(self, state: str) -> BrowserState:
        if state not in FORCED:
            return BrowserState()
        return BrowserState(force=((".button", FORCED[state]),))

    def probe_points(self, img, style):
        """The button's and the label's padding rows, the four corners (the joined ones are
        square), and the bottom edge of each; never text."""
        w, h = img.size
        return {"button-bg": (4, 3), "label-bg": (w - 4, 3), "corner-tl": (0, 0),
                "corner-tr": (w - 1, 0), "corner-bl": (0, h - 1), "corner-br": (w - 1, h - 1),
                "label-bottom": (w - 8, h - 1)}

    def qt_tokens(self):
        from fomantic_qt.tokens import TOKENS
        return {t.name: TOKENS[t.name] for t in TOKEN_SPECS}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button import LabeledButton
        w = LabeledButton(TEXT, LABEL, specimen.variant, parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        super().qt_set_state(widget.button, state)

    def qt_state(self, widget):
        return widget.button.state()

    def qt_measure(self, widget):
        from fomantic_qt._css import css_colour, fmt_px
        from fomantic_qt.button import colour
        from fomantic_qt.tokens import TOKENS as T
        out = super().qt_measure(widget.button)
        # The wrapper itself: `.ui.labeled.button:not(.icon)` strips its background, padding and
        # shadow, and it keeps the button class's text colour and font.
        # (the wrapper is not the element a state is forced on, so its colour stays the button
        # class's resting one)
        out["style"].update(backgroundColor="rgba(0, 0, 0, 0)", boxShadow="none",
                            color=css_colour(colour(T["textColor"])),
                            paddingTop="0px", paddingRight="0px", paddingBottom="0px",
                            paddingLeft="0px", opacity="1")
        s, b = widget.button.style_now(), widget.button
        ls = widget.label_widget.style_now()
        lb = ls.box

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        out["parts"] = {
            "button": {"rect": rect(widget.button_rect()), "style": {
                "color": css_colour(s.color), "backgroundColor": css_colour(s.background),
                "backgroundImage": "none", "borderTopWidth": "0px",
                "borderTopColor": css_colour(s.color),
                "borderTopLeftRadius": fmt_px(b.corner_radius(0)),
                "borderTopRightRadius": fmt_px(b.corner_radius(1)),
                "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
                "opacity": f"{s.opacity:g}"}},
            "label": {"rect": rect(widget.label_rect()), "style": {
                "color": css_colour(lb.color), "backgroundColor": css_colour(lb.background),
                "backgroundImage": "none", "borderTopWidth": fmt_px(lb.border_width[0]),
                "borderTopColor": css_colour(lb.border_color),
                "borderTopLeftRadius": "0px", "borderTopRightRadius": fmt_px(lb.radius),
                "boxShadow": "none", "opacity": "1"}},
        }
        return out

    def qt_animations(self, widget):
        return super().qt_animations(widget.button)

    def qt_declared_transitions(self, widget):
        # the wrapper and the button inside it both carry `.ui.button`'s transition list
        own = super().qt_declared_transitions(widget.button)
        return [*own, *({**d, "part": "button"} for d in own)]

    def qt_frame_values(self, widget):
        return super().qt_frame_values(widget.button)

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        child = widget.button if part == "button" else widget.label_widget
        return child, child.rect().center()


COMPONENT = ButtonLabeledComponent(
    name="button-labeled",
    fomantic_type="element",
    fomantic_name="button",
    markup=MARKUP,
    wanted={"default": "ui labeled button"},
    css=("reset", "site", "button", "label"),
    viewport=(400, 16 * 2 + 60 * len(VARIANTS)),
    token_specs=TOKEN_SPECS,
    parts=(Part("button", ".button"), Part("label", ".label")),
    scenario_parts={"button": ".button", "label": ".label"},
    transitions=(TransitionSample("lb-default", "hover"),),
    timing_specimen="lb-default",
    timing_parts=("button",),
    frame_values=(),
    mutations=MUTATIONS,
)
