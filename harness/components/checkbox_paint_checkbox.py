# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for ``fomantic_qt.checkbox.paint_checkbox``: the box with its check or dash painted
by a function (an item delegate has no widget), compared with Fomantic's `.ui.checkbox`.

As ``checkbox_paint_toggle.py``: the browser side is a checkbox with an EMPTY label, so the only paint is
the box (``label::before``) and the glyph (``label::after``); the Qt side is a plain widget whose
``paintEvent`` calls ``paint_checkbox`` and nothing else. All states of the checkbox in ``checkbox.py`` are
compared. A delegate paints at rest, so tiers 3 and 4 are n/a.

Markup is this module's own (the markup policy in harness.component).
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Signal
from PySide6.QtWidgets import QWidget

from harness.component import Component, Mutation, Part, Specimen, TokenSpec
from harness.components import checkbox as _checkbox

MARKUP = '<div class="ui checkbox"><input type="checkbox"><label></label></div>'
# 31 x 25 around the 17 x 17 box: the box is centred 7 px right and 4 px below the rect's origin.
RECT = QRectF(-7, -4, 31, 25)
TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(t for t in _checkbox.TOKEN_SPECS
                                           if not t.name.startswith("toggle"))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import checkbox
        old = checkbox.TOKENS[name]
        checkbox.TOKENS[name] = value
        return f"checkbox.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _drawn(change, text: str):
    """Declared values right, painting wrong: ``change(style, border)`` before the box is drawn."""
    def apply() -> str:
        from dataclasses import replace

        from fomantic_qt import checkbox
        original = checkbox._draw_box

        def draw(p, x, y, s, border):
            s = replace(s)
            original(p, x, y, s, change(s, border) or border)
        checkbox._draw_box = draw
        return f"checkbox._draw_box: {text}"
    return apply


def _dash_for_check(s, _border) -> None:
    if s.mark:
        s.mark = "checked"


def _no_focus_ring(_s, _border):
    from fomantic_qt.checkbox import TOKENS, colour
    return colour(TOKENS["solidBorderColor"])


def _not_centred() -> str:
    from fomantic_qt import checkbox
    original = checkbox.paint_checkbox

    def paint(p, rect, value, state="default"):
        s = checkbox.checkbox_size()
        original(p, type(rect)(rect.x(), rect.y(), s.width(), s.height()), value, state)
    checkbox.paint_checkbox = paint
    return "checkbox.paint_checkbox: the box sits at the rect's top-left"


MUTATIONS = (
    Mutation("token-focus-border", 1, _token("checkboxFocusBorderColor", "#96c8db"),
             "off-by-one focus border colour in the token table"),
    Mutation("dash", 2, _drawn(_dash_for_check, "a check in place of the dash"),
             "the dash is painted as a check: only the pixels catch it"),
    Mutation("border", 2, _drawn(_no_focus_ring, "the border has the resting colour"),
             "the border does not follow the state: only the pixels catch it"),
    Mutation("centring", 2, _not_centred, "a rect larger than the box paints it in a corner"),
)


class CheckboxPaintComponent(Component):
    def specimens(self) -> list[Specimen]:
        el = self.extract()["checkbox"]
        out = []
        for disabled in (False, True):
            classes = "ui disabled checkbox" if disabled else self.wanted["checkbox"]
            inner = el.inner_html
            if disabled:
                inner = inner.replace('<input type="checkbox">',
                                      '<input type="checkbox" disabled>', 1)
            out.append(Specimen(id=f"pc-checkbox{'-disabled' if disabled else ''}",
                                variant="checkbox", tag=el.tag, classes=classes, inner_html=inner,
                                text="", states=_checkbox.DISABLED_STATES if disabled
                                else _checkbox.STATES["checkbox"], disabled=disabled))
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
    """A widget that paints ONLY through ``paint_checkbox``; a real Checkbox is kept (never shown
    or painted) as the source of the declared values ``measure()`` reports for the same state."""

    activated = Signal()   # a painter has no activation; never emitted (tier 4 is n/a)

    def __init__(self, parent):
        super().__init__(parent)
        from fomantic_qt.checkbox import Checkbox
        self.state = "default"
        self._model = Checkbox("", "checkbox", self)
        self._model.hide()
        self._model.resize(self._model.sizeHint())

    def set_disabled(self, disabled: bool) -> None:
        self.setEnabled(not disabled)
        self._model.setEnabled(not disabled)

    def value(self):
        from fomantic_qt.checkbox import CheckState
        return {"unchecked": CheckState.Unchecked, "checked": CheckState.Checked,
                "indeterminate": CheckState.PartiallyChecked}[_checkbox.split_state(self.state)[0]]

    def set_state(self, state: str) -> None:
        self.state = state
        interaction = _checkbox.split_state(state)[1]
        m = self._model
        m.setCheckState(self.value())
        m.interaction = lambda: interaction
        self.update()

    def measure(self) -> dict:
        out = self._model.measure()
        # An empty label has no line, so its box in the browser is 0 px tall (a toggle's has padding).
        out["parts"]["label"]["rect"]["height"] = 0.0
        return out

    def sizeHint(self):  # noqa: N802
        return self._model.sizeHint()

    def paintEvent(self, event):  # noqa: N802
        from PySide6.QtGui import QPainter

        from fomantic_qt import checkbox
        p = QPainter(self)
        # A rect larger than the box, whose centred box lands where the browser's is.
        checkbox.paint_checkbox(p, RECT, self.value(), _checkbox.split_state(self.state)[1])
        p.end()


COMPONENT = CheckboxPaintComponent(
    name="checkbox-paint-checkbox",
    fomantic_type="module",
    fomantic_name="checkbox",
    markup=MARKUP,
    wanted={"checkbox": "ui checkbox"},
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
