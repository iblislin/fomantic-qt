# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.button` (default, primary, basic)."""

from __future__ import annotations

from harness.component import (Component, FrameValue, Mutation, Specimen, TokenSpec,
                               TransitionSample)

STATES = ("default", "hover", "focus", "active")

# Every LESS variable the button (default / primary / basic; default, hover,
# focus, down, disabled) depends on. A token in the Qt table but not here, or
# here but not in the Qt table, is itself a tier 1 failure.
TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("medium", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("disabledOpacity", "number"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("selectedBorderColor", "colour"),
    TokenSpec("hoveredTextColor", "colour"),
    TokenSpec("pressedTextColor", "colour"),
    TokenSpec("primaryColor", "colour"),
    TokenSpec("primaryColorHover", "colour"),
    TokenSpec("primaryColorFocus", "colour"),
    TokenSpec("primaryColorDown", "colour"),
    TokenSpec("backgroundColor", "colour"),
    TokenSpec("textColor", "colour"),
    TokenSpec("fontWeight", "weight"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("verticalPadding", "length"),
    TokenSpec("horizontalPadding", "length"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("hoverBackgroundColor", "colour"),
    TokenSpec("hoverColor", "colour"),
    TokenSpec("focusBackgroundColor", "colour"),
    TokenSpec("focusColor", "colour"),
    TokenSpec("downBackgroundColor", "colour"),
    TokenSpec("downColor", "colour"),
    TokenSpec("activeBackgroundColor", "colour"),
    TokenSpec("activeColor", "colour"),
    TokenSpec("invertedTextColor", "colour"),
    TokenSpec("primaryTextColor", "colour"),
    TokenSpec("basicFontWeight", "weight"),
    TokenSpec("basicBorderSize", "length"),
    TokenSpec("basicHoverBackground", "colour"),
    TokenSpec("basicDownBackground", "colour"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import tokens
        old = tokens.TOKENS[name]
        tokens.TOKENS[name] = value
        return f"TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _transition(prop: str, key: str, value: str):
    def apply() -> str:
        from fomantic_qt import button
        entry = next(t for t in button.TRANSITIONS if t["property"] == prop)
        old = entry[key]
        entry[key] = value
        return f"TRANSITIONS[{prop}][{key}]: {old} -> {value}"
    return apply


def _no_enter() -> str:
    from PySide6.QtWidgets import QAbstractButton

    from fomantic_qt import button
    button.Button.keyPressEvent = QAbstractButton.keyPressEvent
    return "Button.keyPressEvent: Enter/Return no longer activates (Qt default)"


def _basic_disabled_ring_dropped() -> str:
    """Re-introduce spike bug 1: the cascade drops the basic ring when disabled."""
    from fomantic_qt import button
    original = button.resolve_style

    def resolve_style(variant, state, active=False):
        s = original(variant, state, active)
        if variant == "basic" and state == "disabled":
            s.shadows = []
        return s
    button.resolve_style = resolve_style
    return "resolve_style: basic+disabled loses its box-shadow ring"


MUTATIONS = (
    Mutation("token-colour", 1, _token("primaryColor", "#2185d1"),
             "off-by-one colour in the token table"),
    Mutation("padding", 2, _token("horizontalPadding", "24px")),
    Mutation("padding-1px", 2, _token("horizontalPadding", "22px"),
             "1 px declared padding: the spike's loose tolerance let it pass (T2)"),
    Mutation("colour-1unit", 2, _token("hoverBackgroundColor", "#cacbce"),
             "1-unit colour (dE2000 < 1): tier 2 must compare declared colours "
             "exactly, not only through tier 1 (spike T1)"),
    Mutation("cascade", 2, _basic_disabled_ring_dropped,
             "a cascade bug no token reveals (spike F4)"),
    Mutation("duration", 3, _transition("background-color", "duration", "150ms")),
    Mutation("easing", 3, _transition("background-color", "easing", "linear")),
    Mutation("behaviour", 4, _no_enter),
)


class ButtonComponent(Component):
    def specimens(self) -> list[Specimen]:
        from harness import gallery
        found = gallery.extract_from_example(self.example, self.wanted)
        out = []
        for variant, el in found.items():
            base = self.wanted[variant].split()
            for disabled in (False, True):
                classes = base[:-1] + (["disabled"] if disabled else []) + base[-1:]
                out.append(Specimen(
                    id=f"btn-{variant}{'-disabled' if disabled else ''}",
                    variant=variant, tag=el.tag, classes=" ".join(classes),
                    inner_html=el.inner_html, text=el.text,
                    states=("disabled",) if disabled else STATES, disabled=disabled))
        return out

    def probe_points(self, img, style):
        """Padding-area background and two edge midpoints; never the text."""
        from harness.values import parse_px
        w, h = img.size
        return {"background": (max(int(parse_px(style["paddingLeft"]) // 2), 2), h // 2),
                "edge-top": (w // 2, 0), "edge-left": (0, h // 2)}

    def qt_tokens(self):
        from fomantic_qt.tokens import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button import Button
        b = Button(specimen.text, specimen.variant, parent)
        b.setEnabled(not specimen.disabled)
        b.resize(b.sizeHint())
        return b

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "hover":
            qt_driver.enter(widget)
        elif state == "focus":
            qt_driver.focus(widget)
        elif state == "active":
            qt_driver.press(widget)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from PySide6.QtGui import QColor

        from fomantic_qt.button import _px
        s = widget.style_now()
        top, right, bottom, left = s.padding
        f = widget._text_font()

        def css(c: QColor) -> str:
            return f"rgba({c.red()}, {c.green()}, {c.blue()}, {round(c.alphaF(), 4):g})"

        return {"style": {
            "backgroundColor": css(s.background), "color": css(s.color),
            "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
            "borderTopLeftRadius": f"{_px('borderRadius'):g}px",
            "paddingTop": f"{top:g}px", "paddingRight": f"{right:g}px",
            "paddingBottom": f"{bottom:g}px", "paddingLeft": f"{left:g}px",
            "fontSize": f"{f.pixelSize()}px", "fontWeight": str(int(f.weight())),
            "fontFamily": f.family(), "opacity": f"{s.opacity:g}",
        }}

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.button import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {t.prop: (t.value.name(QColor.NameFormat.HexArgb)
                         if isinstance(t.value, QColor) else t.value)
                for t in widget.tracks()}

    def qt_activated(self, widget):
        return widget.clicked


COMPONENT = ButtonComponent(
    name="button",
    fomantic_type="element",
    fomantic_name="button",
    example="examples/components/button.html",
    wanted={"default": "ui button", "primary": "ui primary button", "basic": "ui basic button"},
    css=("reset", "site", "button"),
    viewport=(400, 420),
    token_specs=TOKEN_SPECS,
    transitions=tuple(TransitionSample(s, "hover")
                      for s in ("btn-default", "btn-primary", "btn-basic")),
    timing_specimen="btn-default",
    frame_values=(FrameValue("color", None, "color", "alpha"),),
    mutations=MUTATIONS,
)
