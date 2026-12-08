# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.selection.dropdown`.

Markup is this module's own (the pinned package ships no dropdown example
page; menu.html has only menu-embedded dropdowns): the hidden input, the
dropdown icon, the default text and a `.menu` of three `.item`s. Reference
behaviour comes from Fomantic's own dropdown and transition modules
(``scripts=("transition", "dropdown")``), initialised on every specimen.

Specimens: ``dd-selection`` (no value chosen), ``dd-value`` (item 2 chosen by
the module) and ``dd-disabled``.

States are ``default``, ``hover``, ``focus``, ``disabled``, ``open`` (the module's
`show`: `.active.visible`, no focus), ``open-focus`` and ``open-item-hover-<n>``;
``closing`` (open, then the `slide down out` just started) exists for tier 3 only.
``.menu.transition:not(.hidden)`` selects the menu only while it is displayed
(or animating), so a part is absent on both sides while the menu is closed.
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

ITEMS = (("One", "1"), ("Two", "2"), ("Three", "3"))
INNER = ('<input type="hidden" name="choice"><i class="dropdown icon"></i>'
         '<div class="default text">Choose</div><div class="menu">'
         + "".join(f'<div class="item" data-value="{v}">{t}</div>' for t, v in ITEMS)
         + "</div>")
MARKUP = (f'<div class="ui selection dropdown">{INNER}</div>\n'
          f'<div class="ui disabled selection dropdown">{INNER}</div>')
WANTED = {"selection": "ui selection dropdown", "disabled": "ui disabled selection dropdown"}
CHOSEN = "2"
STATES = {
    "dd-selection": ("default", "hover", "focus", "open", "open-focus", "open-item-hover-2"),
    "dd-value": ("default", "open", "open-item-hover-1", "open-item-hover-2"),
    "dd-disabled": ("disabled",),
}
OUTSET = 120   # the open menu hangs 112 px below the box
PAD = 124      # page padding: keeps the outset capture inside the page
CELL = 160

SIDES = ("Top", "Right", "Bottom", "Left")
BORDER_PROPS = (tuple(f"border{s}Width" for s in SIDES) + tuple(f"border{s}Color" for s in SIDES))
RADII = ("borderTopRightRadius", "borderBottomRightRadius", "borderBottomLeftRadius")
MENU = ".menu.transition:not(.hidden)"
PADDINGS = tuple(f"padding{s}" for s in SIDES)
MENU_DECLARED = ("borderRightWidth", "borderBottomWidth", "borderLeftWidth", "borderRightColor",
                 "borderBottomColor", "borderLeftColor", "borderBottomRightRadius",
                 "borderBottomLeftRadius", "transform", "opacity")
PARTS = (
    Part("text", ".text", declared=("fontWeight", "fontSize")),
    Part("icon", "i.dropdown.icon", kind="icon", declared=("opacity",) + PADDINGS),
    Part("menu", MENU, declared=MENU_DECLARED),
    *(Part(f"i{i}", f"{MENU} > .item:nth-child({i})", declared=("fontWeight",) + PADDINGS)
      for i in (1, 2, 3)),
)

TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("borderRadius", "length"), ("raisedShadow", "shadow"), ("menuBackground", "colour"),
    ("menuBorderWidth", "length"), ("menuBorderColor", "colour"), ("menuBoxShadow", "shadow"),
    ("menuBorderRadius", "length"), ("selectionMinWidth", "length"),
    ("selectionMinHeight", "length"), ("selectionVerticalPadding", "length"),
    ("selectionHorizontalPadding", "length"), ("selectionIconDistance", "length"),
    ("selectionBackground", "colour"), ("selectionTextColor", "colour"),
    ("selectionBorderColor", "colour"), ("selectionBorderRadius", "length"),
    ("selectionHoverBorderColor", "colour"), ("selectionFocusBorderColor", "colour"),
    ("selectionVisibleBorderColor", "colour"), ("selectionVisibleBoxShadow", "shadow"),
    ("selectionMenuBoxShadow", "shadow"), ("selectionVisibleTextColor", "colour"),
    ("selectionVisibleTextFontWeight", "weight"), ("defaultTextColor", "colour"),
    ("textLineHeight", "length"), ("disabledOpacity", "number"),
    ("dropdownIconSize", "length"), ("selectionIconHitbox", "length"),
    ("selectionIconPadding", "length"), ("selectionIconOpacity", "number"),
    ("selectionIconFocusOpacity", "number"), ("inputLineHeight", "length"),
    ("solidInternalBorderColor", "colour"), ("selectionItemVerticalPadding", "length"),
    ("selectionItemHorizontalPadding", "length"), ("itemColor", "colour"),
    ("itemFontWeight", "weight"), ("itemLineHeight", "length"),
    ("hoveredItemBackground", "colour"), ("hoveredItemColor", "colour"),
    ("activeItemFontWeight", "weight"), ("activeItemColor", "colour"),
    ("selectedBackground", "colour"), ("selectedColor", "colour"),
))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import dropdown
        old = dropdown.TOKENS[name]
        dropdown.TOKENS[name] = value
        return f"dropdown.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _open_keeps_corners() -> str:
    """A cascade bug no token reveals: the open box keeps its rounded bottom corners."""
    from fomantic_qt import dropdown
    original = dropdown.resolve_root

    def resolve_root(*a, **kw):
        s = original(*a, **kw)
        r = dropdown._len("selectionBorderRadius")
        s.radius = (r, r, r, r)
        return s
    dropdown.resolve_root = resolve_root
    return "resolve_root: an open dropdown keeps its bottom corners rounded"


def _separators_unpainted() -> str:
    """Declared values right, painting wrong: the item separator lines are not painted."""
    from fomantic_qt import dropdown
    dropdown._Panel._paint_separator = lambda self, p, item, colour: None
    return "_Panel._paint_separator: the item separator lines vanish (declared values unchanged)"


def _slide_duration() -> str:
    """The menu slides in 250 ms while the table says 200 ms (only the frames see it)."""
    from fomantic_qt import dropdown
    dropdown.SLIDE["duration_ms"] = 250.0
    return "SLIDE['duration_ms']: 200 -> 250"


def _icon_fade_duration() -> str:
    from fomantic_qt import dropdown
    dropdown.TRANSITIONS["icon"][0]["duration"] = "150ms"
    return "TRANSITIONS['icon'][0]['duration']: defaultDuration -> 150ms"


def _item_click_keeps_focus() -> str:
    """The module blurs the box when an item is chosen; keep the focus instead."""
    from fomantic_qt import dropdown

    def item_clicked(self, i):
        self._choose(i)
        self.close_menu()
    dropdown.Dropdown._item_clicked = item_clicked
    return "Dropdown._item_clicked: choosing an item no longer blurs the dropdown"


MUTATIONS = (
    Mutation("token-focus-border", 1, _token("selectionFocusBorderColor", "#96c8db"),
             "off-by-one focus border colour in the token table"),
    Mutation("open-corners", 2, _open_keeps_corners,
             "a cascade bug no token reveals: the open box keeps its bottom corners"),
    Mutation("separators", 2, _separators_unpainted,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("icon-fade", 3, _icon_fade_duration,
             "the icon's opacity transition runs 150 ms instead of 100 ms"),
    Mutation("slide-duration", 3, _slide_duration,
             "the open animation runs 250 ms instead of 200 ms (frames only)"),
    Mutation("item-click-focus", 4, _item_click_keeps_focus,
             "choosing an item must blur the dropdown, as the module does"),
)


class DropdownComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        sel, dis = found["selection"], found["disabled"]
        out = []
        for sid, el, variant, disabled in (
                ("dd-selection", sel, "selection", False), ("dd-value", sel, "value", False),
                ("dd-disabled", dis, "disabled", True)):
            out.append(Specimen(id=sid, variant=variant, tag=el.tag,
                                classes=self.wanted["disabled" if disabled else "selection"],
                                inner_html=el.inner_html, text=el.text, states=STATES[sid],
                                disabled=disabled))
        return out

    def browser_state(self, state: str) -> BrowserState:
        if state in ("default", "disabled"):
            return BrowserState()
        if state == "hover":
            return BrowserState(force=((None, ("hover",)),))
        if state == "focus":
            return BrowserState(force=((None, ("focus",)),))
        show = "$(el).dropdown('show');"
        hide = "$(el).dropdown('hide');"
        if state == "closing":
            # shown and settled, then hidden: the `slide down out` frames. Tier 3 holds
            # the timeline before this runs (transition_hold), so the show is settled by
            # finishing its animation, not by waiting for it: a frame then dispatches the
            # `animationend` on which the transition module completes the show and the
            # dropdown module marks itself `.visible`. A real 350 ms wait was here before
            # (issue #2): it settles nothing on a held timeline.
            return BrowserState(enter_js=show + """ return (async () => {
                const menu = el.querySelector(':scope > .menu');
                const busy = () => !el.classList.contains('visible')
                  || menu.classList.contains('animating');
                for (let i = 0; i < 100 && busy(); i++) {
                  document.getAnimations().forEach(a => {
                    if (a.effect && a.effect.target && el.contains(a.effect.target)) a.finish();
                  });
                  await new Promise(r => requestAnimationFrame(r));
                }
                if (busy()) throw new Error('dropdown: the show did not settle');
                $(el).dropdown('hide');
              })();""", leave_js=hide)
        if state == "open":
            return BrowserState(enter_js=show, leave_js=hide)
        if state == "open-focus":
            return BrowserState(force=((None, ("focus",)),), enter_js=show, leave_js=hide)
        n = state.rsplit("-", 1)[1]  # open-item-hover-<n>
        return BrowserState(force=((f".menu .item:nth-child({n})", ("hover",)),),
                            enter_js=show, leave_js=hide)

    def probe_points(self, img, style):
        """Padding and edge pixels of the box, the menu's side and bottom borders
        and shadow, and each item's separator and padding row (never text)."""
        w, h = img.size
        o = OUTSET
        bw, bh = w - 2 * o, h - 2 * o
        top = o + bh - 1  # the menu's top edge (it overlaps the box's bottom border)
        pts = {"pad-top": (o + bw // 2, o + 3), "border-top": (o + bw // 2, o),
               "border-left": (o, o + bh // 2), "border-right": (o + bw - 1, o + bh // 2),
               "pad-right": (o + bw - 3, o + bh // 2), "shadow-left": (o - 2, o + bh // 2),
               "bottom-edge": (o + 30, o + bh - 1)}
        for k, y in enumerate((60, 100, 140)):
            pts[f"menu-left-{k}"] = (o, o + y)
            pts[f"menu-right-{k}"] = (o + bw - 1, o + y)
        pts["menu-bottom"] = (o + bw // 2, top + 111)
        pts["menu-shadow-1"] = (o + bw // 2, top + 113)
        pts["menu-shadow-2"] = (o + bw // 2, top + 115)
        for k in range(3):
            pts[f"item-{k}-sep"] = (o + 170, top + 37 * k)
            pts[f"item-{k}-pad"] = (o + 170, top + 37 * k + 6)
        return pts

    def qt_tokens(self):
        from fomantic_qt.dropdown import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.dropdown import Dropdown
        w = Dropdown(list(ITEMS), placeholder="Choose", parent=parent)
        w.setEnabled(not specimen.disabled)
        if specimen.id == "dd-value":
            w.set_value(CHOSEN)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication

        from harness import qt_driver
        if state in ("default", "disabled"):
            return
        if state == "hover":
            qt_driver.enter(widget)
        elif state == "focus":
            qt_driver.focus(widget)
        elif state == "closing":
            widget.open()
            qt_driver.settle(self, widget)  # fully open, then start sliding out
            widget.close_menu()
        else:
            widget.open()
            if state == "open-focus":
                qt_driver.focus(widget)
            elif state.startswith("open-item-hover-"):
                i = int(state.rsplit("-", 1)[1]) - 1
                panel = widget._panel
                c = panel.item_rect(i).center()
                pos = QPointF(c.x(), c.y())
                QApplication.sendEvent(panel, QMouseEvent(
                    QEvent.Type.MouseMove, pos, panel.mapToGlobal(pos),
                    Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                    Qt.KeyboardModifier.NoModifier))

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.dropdown import measure
        return measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.dropdown import declared_transitions
        return declared_transitions(widget)

    def qt_frame_parts(self, widget):
        out = {"icon": {"opacity": f"{widget._icon.value:.4f}"}}
        panel = widget._panel
        s = widget._slide.value
        # A menu that has finished sliding out is `.hidden` (display: none): no part.
        if panel is not None and panel.isVisible() and (widget.is_open() or s > 0):
            done = s >= 1.0  # the module's `visible` state: no animation left on the menu
            out["menu"] = {"opacity": "1" if done else f"{s:.4f}",
                           "transform": "none" if done else f"matrix(1, 0, 0, {s:.6f}, 0, 0)"}
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "root":
            c = widget.box_rect().center()
            return widget, QPoint(round(c.x()), round(c.y()))
        if part == "icon":
            c = widget.icon_rects()[0].center()
            return widget, QPoint(round(c.x()), round(c.y()))
        if part.startswith("item"):
            panel = widget._panel
            c = panel.item_rect(int(part[4:]) - 1).center()
            return panel, QPoint(round(c.x()), round(c.y()))
        return super().qt_part_at(widget, part)

    def qt_open(self, widget):
        return widget.is_open()

    def qt_value(self, widget):
        return widget.value()

    def qt_text(self, widget):
        return widget.text()

    def qt_chosen(self, widget):
        return widget.chosen_index()


def _item_index(cls: str) -> str:
    return (f"[...el.querySelectorAll(':scope > .menu > .item')]"
            f".findIndex(i => i.classList.contains('{cls}'))")


COMPONENT = DropdownComponent(
    name="dropdown",
    fomantic_type="module",
    fomantic_name="dropdown",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "dropdown", "transition", "icon"),
    scripts=("transition", "dropdown"),
    # The transition module also completes a show / hide with a fail-safe timer
    # (animation duration + 100 ms) in case `animationend` never comes. Tier 3
    # pauses the animations to sample them, which would let that timer complete
    # (and hide) the menu behind the seek; `animationend` still fires when an
    # animation is finished, so only the timer is turned off.
    init_js=("$.fn.transition.settings.useFailSafe = false;\n"
             "$('.ui.dropdown').dropdown();\n"
             f"$('#dd-value').dropdown('set selected', '{CHOSEN}');"),
    viewport=(196 + 2 * PAD, 2 * PAD + CELL * len(STATES)),
    cell_px=CELL,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=BORDER_PROPS + RADII + ("minHeight",),
    scenario_parts={"root": "", "icon": "i.dropdown.icon",
                    **{f"item{i}": f".menu .item:nth-child({i})" for i in (1, 2, 3)}},
    transitions=(TransitionSample("dd-selection", "open"),
                 TransitionSample("dd-selection", "closing"),
                 TransitionSample("dd-selection", "focus")),
    transition_hold="before_enter",  # see browser_state: "closing" settles without the clock
    timing_specimen="dd-selection",
    timing_parts=("icon",),
    observables=(
        # `.active` is set when the menu starts to show and removed when it starts
        # to hide; `.visible` lags both by the 200 ms animation.
        Observable("open", js="el.classList.contains('active')", qt="qt_open"),
        Observable("value", js="el.querySelector('input').value", qt="qt_value"),
        Observable("text", js="el.querySelector(':scope > .text').textContent", qt="qt_text"),
        Observable("selected", js=_item_index("selected"), qt="qt_chosen"),
        Observable("active", js=_item_index("active"), qt="qt_chosen"),
    ),
    mutations=MUTATIONS,
)
