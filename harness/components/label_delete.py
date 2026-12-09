# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for the removable label: `.ui.label` with a `.delete.icon` after its text
(label.css: ``.ui.label > .delete.icon { font-size: 0.92857143em; opacity: 0.5 }``, fully
opaque on ``:hover``, ``margin: 0 0 0 0.5em``).

Own markup (the markup policy in harness.component): a default, a coloured, a basic and two
sized labels, each ``Label<i class="delete icon"></i>``. The icon is a Phosphor glyph on the Qt
side and Font Awesome in the reference, so its box, colour, size and opacity are compared and
its shape is n/a. The icon sits on the text's baseline, so it also changes the label's own
height (the inline-block is taller than the strut's ascent): the root rect and the text pixels
compare that.

Tier 4: the pointer over the icon lights it (`icon-opacity`), and a click on the icon is a
click on the label (`clicks`); what removing does is the page's own handler in Fomantic, and
``deleteClicked`` in Qt.
"""

from __future__ import annotations

from harness.component import BrowserState, Mutation, Observable, Part, Specimen, TransitionSample
from harness.components import label as _label

TEXT = "Label"
ICON = '<i class="delete icon"></i>'
# variant -> (class list, Label kwargs)
VARIANTS: dict[str, tuple[str, dict]] = {
    "default": ("ui label", {}),
    "red": ("ui red label", {"colour": "red"}),
    "basic": ("ui basic label", {"basic": True}),
    "small": ("ui small label", {"size": "small"}),
    "big": ("ui big label", {"size": "big"}),
}
MARKUP = "\n".join(f'<div class="{cls}">{TEXT}{ICON}</div>' for cls, _ in VARIANTS.values())
STATES = ("default", "hover-icon")


# -- mutations ---------------------------------------------------------------

def _opacity(value: float):
    def apply() -> str:
        from fomantic_qt import label
        old = label.DELETE_OPACITY
        label.DELETE_OPACITY = value
        return f"label.DELETE_OPACITY: {old} -> {value}"
    return apply


def _icon_em() -> str:
    from fomantic_qt import label
    old = label.DELETE_ICON_EM
    label.DELETE_ICON_EM = 1.0
    return f"label.DELETE_ICON_EM: {old} -> 1.0"


def _icon_gap() -> str:
    from fomantic_qt import label
    old = label.DELETE_GAP_EM
    label.DELETE_GAP_EM = 0.75
    return f"label.DELETE_GAP_EM: {old} -> 0.75"


def _baseline_not_moved() -> str:
    """The line box's top is 2 px too close to the baseline: the icon and the text both sit 2 px
    high (outside the +-1 px a rect may differ by)."""
    from fomantic_qt import label
    original = label.delete_layout

    def delete_layout(font_px, font_weight):
        d = original(font_px, font_weight)
        d.above = d.above - 2.0
        return d
    label.delete_layout = delete_layout
    return "label.delete_layout: the line box's ascent is 2 px short"


def _hover_never_lights() -> str:
    from fomantic_qt import label
    label.Label.delete_opacity = lambda self: label.DELETE_OPACITY
    return "Label.delete_opacity: the icon stays at 0.5 under the pointer"


def _click_never_emits() -> str:
    from fomantic_qt import label
    label.Label._over_delete = lambda self, pos: False
    return "Label._over_delete: the icon is never under the pointer"


MUTATIONS = (
    Mutation("token-colour", 1, _label._token("red", "#db2829"), "off-by-one colour"),
    Mutation("icon-size", 2, _icon_em, "the icon is 1em, not 0.92857143em"),
    Mutation("icon-gap", 2, _icon_gap, "the icon's left margin is 0.75em, not 0.5em"),
    Mutation("icon-opacity", 2, _opacity(0.6), "the resting icon is 0.6 opaque, not 0.5"),
    Mutation("baseline", 2, _baseline_not_moved, "the icon and the text sit 2 px high"),
    Mutation("duration", 3, _label._transition("duration", "150ms"),
             "the icon's `background` transition takes 150 ms"),
    Mutation("hover", 4, _hover_never_lights),
    Mutation("click", 4, _click_never_emits),
)


class LabelDeleteComponent(_label.LabelComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()
        out = []
        for variant, el in self.extract().items():
            out.append(Specimen(id=f"label-delete-{variant}", variant=variant, tag=el.tag,
                                classes=self.wanted[variant], inner_html=el.inner_html,
                                text=el.text, states=STATES))
        return out

    def browser_state(self, state: str) -> BrowserState:
        if state == "hover-icon":
            return BrowserState(force=((".delete.icon", ("hover",)),))
        return BrowserState()

    def qt_tokens(self):
        from fomantic_qt.label import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.label import Label
        w = Label(specimen.text, parent=parent, delete=True, **VARIANTS[specimen.variant][1])
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        if state == "hover-icon":
            from PySide6.QtCore import QEvent, QPointF, Qt
            from PySide6.QtGui import QMouseEvent
            from PySide6.QtWidgets import QApplication
            c = widget.delete_rect().center()
            QApplication.sendEvent(widget, QMouseEvent(
                QEvent.Type.MouseMove, c, widget.mapToGlobal(c), Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def qt_state(self, widget):
        return "hover-icon" if widget.delete_opacity() == 1.0 else "default"

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        out = super().qt_measure(widget)
        s = widget.style_now()
        r = widget.delete_rect()
        d = widget._delete_layout(s.box)
        out["parts"]["icon"] = {
            "rect": {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()},
            "style": plain_part({"color": css_colour(s.box.color), "fontSize": fmt_px(d.icon_em),
                                 "opacity": f"{widget.delete_opacity():g}"})}
        return out

    def qt_declared_transitions(self, widget):
        from fomantic_qt.label import declared_transitions
        return declared_transitions(widget)

    def qt_activated(self, widget):
        return widget.deleteClicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        c = widget.delete_rect().center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_icon_opacity(self, widget):
        return f"{widget.delete_opacity():g}"


COMPONENT = LabelDeleteComponent(
    name="label-delete",
    fomantic_type="element",
    fomantic_name="label",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _) in VARIANTS.items()},
    css=("reset", "site", "label", "icon"),
    viewport=(400, 16 * 2 + 60 * len(VARIANTS)),
    font_px=12.0,
    token_specs=_label.TOKEN_SPECS,
    parts=(Part("icon", ".delete.icon", kind="icon", declared=("fontSize", "opacity")),),
    declared_extra=_label.BORDERS + _label.MARGINS,
    capture_outset=_label.OUTSET,
    scenario_parts={"icon": ".delete.icon"},
    transitions=(TransitionSample("label-delete-default", "hover-icon"),),
    timing_specimen="label-delete-default",
    timing_parts=("icon",),
    observables=(Observable("icon-opacity", qt="qt_icon_opacity",
                            js="getComputedStyle(el.querySelector('.delete.icon')).opacity"),),
    mutations=MUTATIONS,
)
