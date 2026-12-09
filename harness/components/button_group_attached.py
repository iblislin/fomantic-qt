# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `ui three top attached buttons` (button.css `.ui.attached.buttons`,
`[class*="top attached"].buttons`, `.ui.three.buttons`): a group that takes the width it is
given, each of its three members an equal share, with only its outer top corners round.

Own markup (the markup policy in harness.component). The -1 px side margins of
`.ui.attached.buttons` are removed on the specimen (`margin: 0`), so that its box is the page's
content width; where a layout puts the group is its own business. The group's selection
behaviour is the same project decision as `button-group`'s (`button-group-selection`).
"""

from __future__ import annotations

from harness.component import Mutation, Specimen
from harness.components import button_group as _bg

LABELS = _bg.LABELS
ACTIVE = _bg.ACTIVE
CLASSES = "ui three top attached buttons"
MARKUP = (f'<div class="{CLASSES}">'
          + "".join(f'<button class="ui{" active" if i == ACTIVE else ""} button">{t}</button>'
                    for i, t in enumerate(LABELS))
          + "</div>")
PAGE_PAD = 16
WIDTH = 400 - 2 * PAGE_PAD       # the content width of the 400 px viewport
STATES = _bg.STATES

TOKEN_SPECS = _bg.TOKEN_SPECS


# -- mutations ---------------------------------------------------------------

def _bottom_corners_round() -> str:
    """The attached group rounds its bottom corners too (it is not attached)."""
    from fomantic_qt import button
    original = button.Button.set_corners

    def set_corners(self, corners):
        tl, tr, br, bl = corners
        original(self, (tl, tr, tr, tl))
    button.Button.set_corners = set_corners
    return "Button.set_corners: the group's bottom corners are round"


def _unequal_shares() -> str:
    """The members keep their natural widths instead of an equal share."""
    from fomantic_qt import button_group
    original = button_group.ButtonGroup.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        lay = self.layout()
        for i in range(lay.count()):
            lay.setStretch(i, 0)
        lay.addStretch(1)
    button_group.ButtonGroup.__init__ = init
    return "ButtonGroup: the members are not given equal shares"


MUTATIONS = (
    Mutation("token-active", 1, _bg.MUTATIONS[0].apply,
             "off-by-one active background in the token table"),
    Mutation("bottom-corners", 2, _bottom_corners_round, "the group is not attached"),
    Mutation("equal-shares", 2, _unequal_shares, "the members do not share the width equally"),
    Mutation("active-style", 2, _bg.MUTATIONS[2].apply, "the selected member looks unselected"),
    Mutation("member-duration", 3, _bg.MUTATIONS[3].apply),
    Mutation("tab-stop", 4, _bg.MUTATIONS[4].apply),
)


class ButtonGroupAttachedComponent(_bg.ButtonGroupComponent):
    def specimens(self) -> list[Specimen]:
        el = self.extract()["group"]
        return [Specimen(id="bga-group", variant="group", tag=el.tag, classes=self.wanted["group"],
                         inner_html=el.inner_html, text=el.text, states=STATES,
                         attrs={"style": "margin-left:0;margin-right:0"})]

    def probe_points(self, img, style):
        """The three members' top padding rows, the group's four corners (the top ones round,
        the bottom ones square) and the middle of the bottom edge."""
        w, h = img.size
        return {"first": (5, 3), "middle": (w // 2, 3), "last": (w - 5, 3),
                "corner-tl": (0, 0), "corner-tr": (w - 1, 0), "corner-bl": (0, h - 1),
                "corner-br": (w - 1, h - 1), "bottom-mid": (w // 2, h - 1)}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button_group import ButtonGroup
        g = ButtonGroup(list(LABELS), active=ACTIVE, parent=parent, attached="top")
        g.resize(WIDTH, g.sizeHint().height())
        return g

    def qt_measure(self, widget):
        out = super().qt_measure(widget)
        # `[class*="top attached"].buttons { border-radius: .28571429rem .28571429rem 0 0 }`
        out["style"]["borderTopLeftRadius"] = "4px"
        return out


COMPONENT = ButtonGroupAttachedComponent(
    name="button-group-attached",
    fomantic_type="element",
    fomantic_name="button",
    markup=MARKUP,
    wanted={"group": CLASSES},
    css=("reset", "site", "button"),
    viewport=(400, 200),
    token_specs=TOKEN_SPECS,
    parts=_bg.PARTS,
    transitions=(_bg.TransitionSample("bga-group", "hover"),),
    timing_specimen="bga-group",
    timing_parts=_bg.COMPONENT.timing_parts,
    frame_values=_bg.COMPONENT.frame_values,
    observables=_bg.COMPONENT.observables,
    mutations=MUTATIONS,
)
