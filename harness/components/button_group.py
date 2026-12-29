# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.buttons` (a standard button group).

Markup is this module's own: the first `ui buttons` element of the pinned
example page is a dropdown combo, not a plain group, so it cannot be the
source. Three `ui button` members, the second one `active` (Fomantic's
selected member); no `or` divider.

Fomantic's button group has no module JS: in the browser a click does not
move `.active`, and Tab visits each member. The selection model on the Qt
side is the project's decision (deviations.yaml `button-group-selection`);
checkpoints after a selection-moving step skip its `active` key only, and
tests/test_button_group_qt.py pins the Qt behaviour itself.
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable,
                               Part, Specimen, TokenSpec, TransitionSample)

LABELS = ("One", "Two", "Three")
ACTIVE = 1
# the usual size, and the two ends of the others (#116): the group has the class, its members have none
WANTED = {"group": "ui buttons", "mini": "ui mini buttons", "massive": "ui massive buttons"}
MARKUP = "\n".join(f'<div class="{group}">'
                   + "".join(f'<button class="ui{" active" if i == ACTIVE else ""} button">{t}</button>'
                             for i, t in enumerate(LABELS))
                   + "</div>" for group in WANTED.values())
STATES = ("default", "hover", "active-hover", "pressed")
# state -> (member index, pseudo-classes forced on it)
FORCED = {"hover": (0, ("hover",)), "active-hover": (ACTIVE, ("hover",)),
          "pressed": (0, ("hover", "active"))}
PARTS = tuple(Part(f"m{i + 1}", f".button:nth-child({i + 1})") for i in range(len(LABELS)))
# The page's inherited text colour (site @textColor): the group element
# itself paints nothing, so Qt reports the same inherited value.
PAGE_TEXT_COLOR = "rgba(0, 0, 0, 0.87)"

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("medium", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("verticalPadding", "length"),
    TokenSpec("horizontalPadding", "length"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("fontWeight", "weight"),
    TokenSpec("backgroundColor", "colour"),
    TokenSpec("textColor", "colour"),
    TokenSpec("hoverBackgroundColor", "colour"),
    TokenSpec("hoverColor", "colour"),
    TokenSpec("downBackgroundColor", "colour"),
    TokenSpec("downColor", "colour"),
    TokenSpec("activeBackgroundColor", "colour"),
    TokenSpec("activeColor", "colour"),
)


# -- mutations -----------------------------------------------------------

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import tokens
        old = tokens.TOKENS[name]
        tokens.TOKENS[name] = value
        return f"TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _all_corners_rounded() -> str:
    from fomantic_qt import button
    original = button.Button.set_corners
    button.Button.set_corners = lambda self, corners: original(self, (True,) * 4)
    return "Button.set_corners: every member rounds every corner (not segmented)"


def _active_not_styled() -> str:
    from fomantic_qt import button
    button.Button.set_active = lambda self, active: None
    return "Button.set_active: the selected member keeps the plain style"


def _members_one_size() -> str:
    from fomantic_qt import button_group
    original = button_group.Button
    button_group.Button = lambda *a, size="medium", **kw: original(*a, **kw)
    return "ButtonGroup: the size does not reach the members"


def _member_duration() -> str:
    from fomantic_qt import button
    entry = next(t for t in button.TRANSITIONS if t["property"] == "background-color")
    old, entry["duration"] = entry["duration"], "150ms"
    return f"button.TRANSITIONS[background-color][duration]: {old} -> 150ms"


def _not_a_tab_stop() -> str:
    from PySide6.QtCore import Qt

    from fomantic_qt import button_group
    original = button_group.ButtonGroup.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
    button_group.ButtonGroup.__init__ = init
    return "ButtonGroup: Tab no longer reaches the group"


MUTATIONS = (
    Mutation("token-active", 1, _token("activeBackgroundColor", "#c0c1c3"),
             "off-by-one active background in the token table"),
    Mutation("corners", 2, _all_corners_rounded, "the segmented look is lost"),
    Mutation("active-style", 2, _active_not_styled, "the selected member looks unselected"),
    Mutation("member-duration", 3, _member_duration),
    Mutation("tab-stop", 4, _not_a_tab_stop),
    # (`button_group_attached` takes the ones above by their places)
    Mutation("group-size", 2, _members_one_size, "each group has the usual size"),
)


class ButtonGroupComponent(Component):
    def specimens(self) -> list[Specimen]:
        return [Specimen(id=f"bg-{name}", variant=name, tag=el.tag, classes=self.wanted[name],
                         inner_html=el.inner_html, text=el.text,
                         states=STATES if name == "group" else ("default",), cell_px=80 if name == "massive" else None)
                for name, el in self.extract().items()]

    def browser_state(self, state: str) -> BrowserState:
        if state not in FORCED:
            return BrowserState()
        index, pseudo = FORCED[state]
        return BrowserState(force=((f".button:nth-child({index + 1})", pseudo),))

    def probe_points(self, img, style):
        """Top padding row (never text) of the first, middle and last member,
        and the group's two top corners (rounded) and a seam pixel."""
        w, h = img.size
        return {"first": (5, 3), "middle": (w // 2, 3), "last": (w - 5, 3),
                "corner-tl": (0, 0), "corner-tr": (w - 1, 0), "bottom-mid": (w // 2, h - 1)}

    def qt_tokens(self):
        from fomantic_qt.tokens import TOKENS
        return {t.name: TOKENS[t.name] for t in TOKEN_SPECS if t.name in TOKENS}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button_group import ButtonGroup
        size = "medium" if specimen.variant == "group" else specimen.variant
        g = ButtonGroup(list(LABELS), active=ACTIVE, parent=parent, size=size)
        g.resize(g.sizeHint())
        return g

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state in FORCED:
            m = widget.members()[FORCED[state][0]]
            qt_driver.enter(m)
            if "active" in FORCED[state][1]:
                qt_driver.press(m)

    def qt_state(self, widget):
        ms = widget.members()
        if ms[0].isDown():
            return "pressed"
        if ms[0]._hovered:
            return "hover"
        if ms[ACTIVE]._hovered:
            return "active-hover"
        return "default"

    def qt_measure(self, widget):
        from PySide6.QtGui import QColor

        def css(c: QColor) -> str:
            if c.alpha() == 255:
                return f"rgb({c.red()}, {c.green()}, {c.blue()})"
            return f"rgba({c.red()}, {c.green()}, {c.blue()}, {round(c.alphaF(), 4):g})"

        parts = {}
        for i, m in enumerate(widget.members()):
            s, mg = m.style_now(), m.geometry()
            parts[f"m{i + 1}"] = {
                # Widget-local, like every qt_measure rect: the driver maps it.
                "rect": {"x": mg.x(), "y": mg.y(), "width": mg.width(),
                         "height": mg.height()},
                "style": {"color": css(s.color), "backgroundColor": css(s.background),
                          "backgroundImage": "none", "borderTopWidth": "0px",
                          "borderTopColor": css(s.color),
                          "borderTopLeftRadius": f"{m.corner_radius(0):g}px",
                          "borderTopRightRadius": f"{m.corner_radius(1):g}px",
                          "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
                          "opacity": f"{s.opacity:g}"}}
        return {"style": {
            "backgroundColor": "rgba(0, 0, 0, 0)", "color": PAGE_TEXT_COLOR,
            "boxShadow": "none", "borderTopLeftRadius": "0px",
            "paddingTop": "0px", "paddingRight": "0px", "paddingBottom": "0px",
            "paddingLeft": "0px", "fontSize": "0px",  # `.ui.buttons { font-size: 0 }`
            "fontWeight": "400", "opacity": "1"}, "parts": parts}

    def qt_animations(self, widget):
        return [t.anim for m in widget.members() for t in m.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.button import declared_transitions
        return [{**d, "part": f"m{i + 1}"} for i, m in enumerate(widget.members())
                for d in declared_transitions(m)]

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        m = widget.members()[0]
        return {"m1-bg": m._bg.value.name(QColor.NameFormat.HexArgb),
                "m1-color": m._fg.value.name(QColor.NameFormat.HexArgb)}

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        m = widget.members()[int(part[1:]) - 1]
        return m, QPoint(m.width() // 2, m.height() // 2)

    def qt_active(self, widget):
        return widget.active_index()


COMPONENT = ButtonGroupComponent(
    name="button-group",
    fomantic_type="element",
    fomantic_name="button",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "button"),
    viewport=(400, 260),
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    transitions=(TransitionSample("bg-group", "hover"),),
    timing_specimen="bg-group",
    timing_parts=tuple(p.name for p in PARTS),
    frame_values=(FrameValue("m1-bg", "m1", "backgroundColor", "colour"),
                  FrameValue("m1-color", "m1", "color", "alpha")),
    observables=(Observable(
        "active", qt="qt_active",
        js="[...el.querySelectorAll(':scope > .button')]"
           ".findIndex(b => b.classList.contains('active'))"),),
    mutations=MUTATIONS,
)
