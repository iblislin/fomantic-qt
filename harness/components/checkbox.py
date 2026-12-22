# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.checkbox` and `.ui.toggle.checkbox`.

Markup is this module's own (the pinned package ships no checkbox example
page): the two elements Fomantic's checkbox CSS and JS expect, an
``<input type="checkbox">`` followed by its ``<label>``. A disabled specimen
carries both documented markers, the ``disabled`` class and the input's
``disabled`` attribute.

Reference behaviour comes from Fomantic's own checkbox module
(``scripts=("checkbox",)``), initialised on every specimen.

States are composite: ``[checked-|indeterminate-]<interaction>`` where
interaction is default, hover, focus, active (pressed) or disabled, and a
bare ``checked`` / ``indeterminate`` means that value with no interaction.
The browser reaches them through the documented selectors: ``:hover`` and
``:active`` on the label (a press is also a hover), ``:focus`` on the input,
and the input's ``checked`` / ``indeterminate`` properties.
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, FrameValue, KnownDifference, Mutation,
                               Observable, Part, Specimen, TokenSpec, TransitionSample)

MARKUP = """
<div class="ui checkbox"><input type="checkbox"><label>Checkbox</label></div>
<div class="ui toggle checkbox"><input type="checkbox"><label>Toggle</label></div>
"""

INDETERMINATE_ID = "cb-checkbox-indeterminate"
INTERACTIONS = ("default", "hover", "focus", "active")
STATES = {
    "checkbox": (*INTERACTIONS, "checked", "checked-hover", "checked-focus", "checked-active",
                 "indeterminate", "indeterminate-hover", "indeterminate-focus"),
    "toggle": (*INTERACTIONS, "checked", "checked-hover", "checked-focus", "checked-active"),
}
DISABLED_STATES = ("disabled", "checked-disabled")


def split_state(state: str) -> tuple[str, str]:
    """'checked-hover' -> ('checked', 'hover'); one home, in the library."""
    from fomantic_qt.checkbox import split_state as split
    return split(state)


TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("checkboxSize", "length"),
    TokenSpec("checkboxLineHeight", "length"),
    TokenSpec("labelDistance", "length"),
    TokenSpec("checkboxBackground", "colour"),
    TokenSpec("solidBorderColor", "colour"),
    TokenSpec("checkboxBorderRadius", "length"),
    TokenSpec("checkboxCheckFontSize", "length"),
    TokenSpec("checkboxColor", "colour"),
    TokenSpec("labelFontSize", "length"),
    TokenSpec("labelColor", "colour"),
    TokenSpec("checkboxHoverBackground", "colour"),
    TokenSpec("checkboxHoverBorderColor", "colour"),
    TokenSpec("labelHoverColor", "colour"),
    TokenSpec("checkboxPressedBackground", "colour"),
    TokenSpec("checkboxPressedBorderColor", "colour"),
    TokenSpec("checkboxPressedColor", "colour"),
    TokenSpec("labelPressedColor", "colour"),
    TokenSpec("checkboxFocusBackground", "colour"),
    TokenSpec("checkboxFocusBorderColor", "colour"),
    TokenSpec("checkboxFocusCheckColor", "colour"),
    TokenSpec("labelFocusColor", "colour"),
    TokenSpec("checkboxActiveBackground", "colour"),
    TokenSpec("checkboxActiveBorderColor", "colour"),
    TokenSpec("checkboxActiveCheckColor", "colour"),
    TokenSpec("checkboxActiveCheckOpacity", "number"),
    TokenSpec("checkboxActiveFocusBackground", "colour"),
    TokenSpec("checkboxActiveFocusBorderColor", "colour"),
    TokenSpec("checkboxActiveFocusCheckColor", "colour"),
    TokenSpec("checkboxIndeterminateBackground", "colour"),
    TokenSpec("checkboxIndeterminateBorderColor", "colour"),
    TokenSpec("checkboxIndeterminateCheckOpacity", "number"),
    TokenSpec("checkboxIndeterminateCheckColor", "colour"),
    TokenSpec("disabledCheckboxOpacity", "number"),
    TokenSpec("disabledCheckboxLabelColor", "colour"),
    TokenSpec("toggleLaneWidth", "length"),
    TokenSpec("toggleHandleSize", "length"),
    TokenSpec("toggleTransitionDuration", "duration"),
    TokenSpec("toggleLaneBackground", "colour"),
    TokenSpec("toggleOffOffset", "length"),
    TokenSpec("toggleOnOffset", "length"),
    TokenSpec("toggleLabelDistance", "length"),
    TokenSpec("toggleLabelOffset", "length"),
    TokenSpec("toggleFocusColor", "colour"),
    TokenSpec("toggleHoverColor", "colour"),
    TokenSpec("toggleOffLabelColor", "colour"),
    TokenSpec("toggleOnLabelColor", "colour"),
    TokenSpec("toggleOnLaneColor", "colour"),
    TokenSpec("toggleOnFocusLaneColor", "colour"),
)


# The label is painted with unhinted advances and Chromium lays it out with hinted ones: 39.66 px
# against 38 for "Toggle". The widget holds the wider, or the last letter is cut (#36).
KNOWN = tuple(KnownDifference(("cb-toggle", "cb-toggle-disabled"), metric, 101, 103, 36,
                              "as wide as the label we paint, or its last letter is cut")
              for metric in ("outer width", "label width"))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import checkbox
        old = checkbox.TOKENS[name]
        checkbox.TOKENS[name] = value
        return f"checkbox.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _transition(prop: str, key: str, value: str):
    def apply() -> str:
        from fomantic_qt import checkbox
        entry = next(t for t in checkbox.TRANSITIONS["toggle"] if t["property"] == prop
                     and t["part"] == "mark")
        old = entry[key]
        entry[key] = value
        return f"checkbox.TRANSITIONS[toggle][mark {prop}][{key}]: {old} -> {value}"
    return apply


def _focus_ring_dropped() -> str:
    """The focused box keeps its resting border (the focus ring is lost)."""
    from fomantic_qt import checkbox
    original = checkbox.resolve_style

    def resolve_style(variant, state):
        s = original(variant, state)
        if variant == "checkbox" and split_state(state)[1] == "focus":
            s.box_border = original(variant, "default").box_border
        return s
    checkbox.resolve_style = resolve_style
    return "resolve_style: checkbox focus keeps the default border colour"


def _knob_not_painted() -> str:
    """The declared knob position is right but the knob is painted at rest."""
    from fomantic_qt import checkbox
    checkbox.Checkbox._paint_knob_left = lambda self: self.knob_rest_left()
    return "Checkbox._paint_knob_left: the knob is always painted at its off position"


def _space_ignored() -> str:
    from PySide6.QtWidgets import QAbstractButton

    from fomantic_qt import checkbox
    original = checkbox.Checkbox.keyPressEvent

    def key_press(self, event):
        from PySide6.QtCore import Qt
        if event.key() == Qt.Key.Key_Space:
            QAbstractButton.keyPressEvent(self, event)  # Qt default, with keyRelease no-op
            self.setDown(False)
            event.accept()
            return
        original(self, event)
    checkbox.Checkbox.keyPressEvent = key_press
    checkbox.Checkbox.keyReleaseEvent = lambda self, event: event.accept()
    return "Checkbox: Space no longer toggles"


MUTATIONS = (
    Mutation("token-focus-border", 1, _token("checkboxFocusBorderColor", "#96c8db"),
             "off-by-one focus border colour in the token table"),
    Mutation("focus-ring", 2, _focus_ring_dropped,
             "a cascade bug no token reveals: the focus ring is lost"),
    Mutation("knob-paint", 2, _knob_not_painted,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("knob-duration", 3, _transition("left", "duration", "200ms"),
             "the toggle's knob slides in 200 ms instead of 300 ms"),
    Mutation("space", 4, _space_ignored),
)


class CheckboxComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = []
        for variant, el in found.items():
            base = self.wanted[variant].split()
            for disabled in (False, True):
                classes = base[:-1] + (["disabled"] if disabled else []) + base[-1:]
                inner = el.inner_html
                if disabled:
                    inner = inner.replace('<input type="checkbox">',
                                          '<input type="checkbox" disabled>', 1)
                out.append(Specimen(
                    id=f"cb-{variant}{'-disabled' if disabled else ''}",
                    variant=variant, tag=el.tag, classes=" ".join(classes),
                    inner_html=inner, text=el.text,
                    states=DISABLED_STATES if disabled else STATES[variant],
                    disabled=disabled))
        # A tier 4 fixture that STARTS indeterminate (init_js sets it through
        # the module); its looks are covered by cb-checkbox's states.
        el = found["checkbox"]
        out.append(Specimen(id=INDETERMINATE_ID, variant="checkbox", tag=el.tag,
                            classes=self.wanted["checkbox"], inner_html=el.inner_html,
                            text=el.text, states=()))
        return out

    def browser_state(self, state: str) -> BrowserState:
        value, interaction = split_state(state)
        force = {"hover": (("label", ("hover",)),),
                 "active": (("label", ("hover", "active")),),
                 "focus": (("input", ("focus",)),)}.get(interaction, ())
        enter = {"checked": "el.querySelector('input').checked = true;",
                 "indeterminate": "el.querySelector('input').indeterminate = true;"}.get(value, "")
        leave = ("const i = el.querySelector('input'); i.checked = false; "
                 "i.indeterminate = false;") if enter else ""
        return BrowserState(force=force, enter_js=enter, leave_js=leave)

    def probe_points(self, img, style):
        """Never the label text. Box: border and fill; toggle: lane and both knob seats."""
        from harness.values import parse_px
        if parse_px(style["minHeight"]) >= 21:  # toggle: min-height 1.5rem
            return {"lane": (25, 10), "seat-off": (10, 10), "seat-on": (40, 10),
                    "lane-top": (25, 1)}
        # (7, 10) is solid ink of the check glyph and blank in the dash;
        # (7, 7) is the reverse (read off the reference pixels).
        return {"box-edge": (0, 8), "box-fill": (2, 2), "check-ink": (7, 10),
                "dash-ink": (7, 7)}

    def qt_tokens(self):
        from fomantic_qt.checkbox import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.checkbox import Checkbox
        from fomantic_qt.checkbox import CheckState
        w = Checkbox(specimen.text, specimen.variant, parent)
        w.setEnabled(not specimen.disabled)
        if specimen.id == INDETERMINATE_ID:
            w.setCheckState(CheckState.PartiallyChecked)
            for t in w.tracks():  # built in that state, not animated into it
                t.jump(t.end)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from fomantic_qt.checkbox import CheckState
        from harness import qt_driver
        value, interaction = split_state(state)
        widget.setCheckState({"unchecked": CheckState.Unchecked, "checked": CheckState.Checked,
                              "indeterminate": CheckState.PartiallyChecked}[value])
        if interaction == "hover":
            qt_driver.enter(widget)
        elif interaction == "focus":
            qt_driver.focus(widget)
        elif interaction == "active":
            qt_driver.enter(widget)
            qt_driver.press(widget)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return widget.measure()

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.checkbox import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        return widget.frame_values()

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        r = widget.part_rect(part)
        return widget, QPoint(int(r.center().x()), int(r.center().y()))

    def qt_checked(self, widget):
        return widget.is_checked()

    def qt_indeterminate(self, widget):
        return widget.is_indeterminate()


COMPONENT = CheckboxComponent(
    name="checkbox",
    fomantic_type="module",
    fomantic_name="checkbox",
    markup=MARKUP,
    wanted={"checkbox": "ui checkbox", "toggle": "ui toggle checkbox"},
    css=("reset", "site", "checkbox"),
    scripts=("checkbox",),
    init_js=("$('.ui.checkbox').checkbox();\n"
             f"$('#{INDETERMINATE_ID}').checkbox('set indeterminate');"),
    viewport=(300, 300),
    cell_px=50,
    token_specs=TOKEN_SPECS,
    known=KNOWN,
    parts=(Part("label", "label"), Part("box", "label::before"),
           Part("mark", "label::after")),
    # `input` is the (invisible) native input under the box / lane: a click
    # there is a click on the box.
    scenario_parts={"label": "label", "input": "input"},
    transitions=(TransitionSample("cb-checkbox", "hover"),
                 TransitionSample("cb-checkbox", "checked"),
                 TransitionSample("cb-toggle", "checked"),
                 TransitionSample("cb-toggle", "hover")),
    timing_specimen="cb-checkbox",
    timing_parts=("label", "box", "mark"),
    # The box border's animation is visible only on a checkbox (a toggle's
    # lane border is 0 px), so it is checked by the box-edge pixel probe on
    # every frame rather than as a declared value of both variants.
    frame_values=(FrameValue("label-color", "label", "color", "colour"),
                  FrameValue("mark-left", "mark", "left", "px")),
    observables=(
        Observable("checked", js="el.querySelector('input').checked", qt="qt_checked"),
        Observable("indeterminate", js="el.querySelector('input').indeterminate",
                   qt="qt_indeterminate"),
    ),
    mutations=MUTATIONS,
)
