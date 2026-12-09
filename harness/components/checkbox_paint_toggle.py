# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for ``fomantic_qt.checkbox.paint_toggle``: the toggle's lane and knob painted
by a function (an item delegate has no widget), compared with Fomantic's `.ui.toggle.checkbox`.

The browser side is the toggle checkbox with an EMPTY label, so the only paint is the lane
(``label::before``) and the knob (``label::after``); the Qt side is a plain widget whose
``paintEvent`` calls ``paint_toggle`` for the specimen's state and nothing else. Every state of
the toggle in ``checkbox.py`` is compared, pixel and declared value alike; the slide is not (a
delegate paints at rest, there is no animation to compare), so tiers 3 and 4 are n/a.

Markup is this module's own (the markup policy in harness.component).
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Signal
from PySide6.QtWidgets import QWidget

from harness.component import Component, Mutation, Part, Specimen, TokenSpec
from harness.components import checkbox as _checkbox

MARKUP = '<div class="ui toggle checkbox"><input type="checkbox"><label></label></div>'
INTERACTIONS = ("default", "hover", "focus", "active")
STATES = (*INTERACTIONS, "checked", "checked-hover", "checked-focus", "checked-active")
DISABLED_STATES = ("disabled", "checked-disabled")
# 63 x 29 around the 49 x 21 lane: the lane is centred 7 px right and 4 px below the rect's origin.
RECT = QRectF(-7, -4, 63, 29)

# The toggle's own tokens: the checkbox module's table, the subset a lane and a knob read.
_TOGGLE_TOKENS = {
    "emSize", "defaultDuration", "defaultEasing", "toggleLaneWidth", "toggleHandleSize",
    "toggleLaneBackground", "toggleOffOffset", "toggleOnOffset", "toggleFocusColor",
    "toggleHoverColor", "toggleOnLaneColor", "toggleOnFocusLaneColor", "checkboxActiveBorderColor",
    "disabledCheckboxOpacity", "toggleOffLabelColor", "toggleOnLabelColor", "labelHoverColor",
    "labelFocusColor", "disabledCheckboxLabelColor", "checkboxColor", "checkboxPressedColor",
    "checkboxFocusCheckColor", "checkboxActiveCheckColor", "toggleTransitionDuration",
    "toggleLabelDistance", "toggleLabelOffset", "labelFontSize", "labelColor",
}
TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(t for t in _checkbox.TOKEN_SPECS
                                           if t.name in _TOGGLE_TOKENS)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import checkbox
        old = checkbox.TOKENS[name]
        checkbox.TOKENS[name] = value
        return f"checkbox.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _knob_always_off() -> str:
    """Declared values right, painting wrong: a checked toggle is painted with its knob at rest."""
    from fomantic_qt import checkbox
    original = checkbox._draw_toggle

    def draw(p, x, y, s, knob_left):
        original(p, x, y, s, checkbox._px("toggleOffOffset"))
    checkbox._draw_toggle = draw
    return "checkbox._draw_toggle: the knob is always painted at its off position"


def _focus_lane_dropped() -> str:
    from fomantic_qt import checkbox
    original = checkbox.resolve_style

    def resolve_style(variant, state):
        s = original(variant, state)
        if state == "checked-focus":
            s.box_background = original(variant, "checked").box_background
        return s
    checkbox.resolve_style = resolve_style
    return "resolve_style: a checked + focused toggle keeps the resting lane colour"


def _not_centred() -> str:
    """The lane is painted at the rect's top-left corner, not centred in the rect."""
    from fomantic_qt import checkbox
    original = checkbox.paint_toggle

    def paint(p, rect, checked, state="default"):
        s = checkbox.toggle_size()
        original(p, type(rect)(rect.x(), rect.y(), s.width(), s.height()), checked, state)
    checkbox.paint_toggle = paint
    return "checkbox.paint_toggle: the lane sits at the rect's top-left"


def _disabled_not_faded() -> str:
    from fomantic_qt import checkbox
    original = checkbox.resolve_style

    def resolve_style(variant, state):
        s = original(variant, state)
        s.label_opacity = 1.0
        return s
    checkbox.resolve_style = resolve_style
    return "resolve_style: a disabled toggle keeps full opacity"


MUTATIONS = (
    Mutation("token-lane", 1, _token("toggleOnLaneColor", "#2185d1"),
             "off-by-one lane colour in the token table"),
    Mutation("focus-lane", 2, _focus_lane_dropped,
             "a cascade bug no token reveals: a focused checked lane keeps the resting blue"),
    Mutation("knob-paint", 2, _knob_always_off,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("centring", 2, _not_centred, "a rect larger than the lane paints it in a corner"),
    Mutation("disabled-fade", 2, _disabled_not_faded, "a disabled toggle is not faded"),
)


class CheckboxPaintToggleComponent(Component):
    def specimens(self) -> list[Specimen]:
        el = self.extract()["toggle"]
        out = []
        for disabled in (False, True):
            classes = "ui disabled toggle checkbox" if disabled else self.wanted["toggle"]
            inner = el.inner_html
            if disabled:
                inner = inner.replace('<input type="checkbox">',
                                      '<input type="checkbox" disabled>', 1)
            out.append(Specimen(id=f"pt-toggle{'-disabled' if disabled else ''}",
                                variant="toggle", tag=el.tag, classes=classes, inner_html=inner,
                                text="", states=DISABLED_STATES if disabled else STATES,
                                disabled=disabled))
        return out

    def browser_state(self, state):
        return _checkbox.COMPONENT.browser_state(state)

    def probe_points(self, img, style):
        return _checkbox.COMPONENT.probe_points(img, style)

    def qt_tokens(self):
        from fomantic_qt.checkbox import TOKENS
        return {t.name: TOKENS[t.name] for t in TOKEN_SPECS}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        w = _Painted(parent)
        w.set_disabled(specimen.disabled)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        widget.set_state(state)

    def qt_state(self, widget):
        return widget.state

    def qt_measure(self, widget):
        return widget.measure()

    def qt_animations(self, widget):
        return []

    def qt_declared_transitions(self, widget):
        return []

    def qt_frame_values(self, widget):
        return {}

    def qt_activated(self, widget):
        return widget.activated


class _Painted(QWidget):
    """A widget that paints ONLY through ``paint_toggle``; a real Checkbox is kept (never shown
    or painted) as the source of the declared values ``measure()`` reports for the same state."""

    activated = Signal()   # a painter has no activation; never emitted (tier 4 is n/a)

    def __init__(self, parent):
        super().__init__(parent)
        from fomantic_qt.checkbox import Checkbox
        self.state = "default"
        self._model = Checkbox("", "toggle", self)
        self._model.hide()
        self._model.resize(self._model.sizeHint())

    def set_disabled(self, disabled: bool) -> None:
        self.setEnabled(not disabled)
        self._model.setEnabled(not disabled)

    def set_state(self, state: str) -> None:
        from fomantic_qt.checkbox import CheckState
        value, interaction = _checkbox.split_state(state)
        self.state = state
        m = self._model
        m.setCheckState(CheckState.Checked if value == "checked" else CheckState.Unchecked)
        m._hovered = interaction in ("hover", "active")
        m.interaction = lambda: interaction
        m._restyle()
        for t in m.tracks():
            t.jump(t.end)
        self.update()

    def measure(self) -> dict:
        return self._model.measure()

    def sizeHint(self):  # noqa: N802
        return self._model.sizeHint()

    def paintEvent(self, event):  # noqa: N802
        from PySide6.QtGui import QPainter

        from fomantic_qt.checkbox import paint_toggle
        value, interaction = _checkbox.split_state(self.state)
        p = QPainter(self)
        # A rect larger than the lane, whose centred lane lands where the browser's is.
        paint_toggle(p, RECT, value == "checked", interaction)
        p.end()


COMPONENT = CheckboxPaintToggleComponent(
    name="checkbox-paint-toggle",
    fomantic_type="module",
    fomantic_name="checkbox",
    markup=MARKUP,
    wanted={"toggle": "ui toggle checkbox"},
    css=("reset", "site", "checkbox"),
    scripts=("checkbox",),
    init_js="$('.ui.checkbox').checkbox();",
    viewport=(300, 150),
    cell_px=50,
    token_specs=TOKEN_SPECS,
    parts=(Part("label", "label"), Part("box", "label::before"),
           Part("mark", "label::after")),
    mutations=MUTATIONS,
)
