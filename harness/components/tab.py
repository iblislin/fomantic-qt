# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for the tab module: a `ui top attached tabular menu` and the
`ui bottom attached tab segment` panes it switches.

Markup is this module's own (the pinned package ships no tab example page): the
menu's `a.item`s carry `data-tab`, and each pane the matching `data-tab`, the
first pane `.active`. The specimen root is a classless `div` around the menu and
the three panes, so the `.menu ~ .attached.segment` coupling rules apply.

Reference behaviour comes from Fomantic's own tab module (``scripts=("tab",)``),
initialised on the menu's items with the specimen as its context.

States: ``default`` (first tab active), ``hover-<n>`` (menu item n hovered) and
``tab-<n>`` (tab n active, its colour fades finished). ``tab-2`` is also the
tier 3 transition: the active item moves (its background and colour fade over
100 ms) and the pane is swapped at once.

Parts: ``menu``, ``m<i>`` (items) and ``pane`` (the displayed pane).
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable,
                               Part, Specimen, TokenSpec, TransitionSample)
from harness.components.menu import ITEM_DECLARED

TABS = (("First", "First tab"), ("Second", "Second tab"), ("Third", "Third tab"))
DATA = ("first", "second", "third")
MARKUP = (
    '<div class="ui top attached tabular menu">'
    + '<a class="active item" data-tab="first">First</a>'
    + '<a class="item" data-tab="second">Second</a>'
    + '<a class="item" data-tab="third">Third</a></div>\n'
    + '<div class="ui bottom attached active tab segment" data-tab="first">First tab</div>\n'
    + '<div class="ui bottom attached tab segment" data-tab="second">Second tab</div>')
WANTED = {"menu": "ui top attached tabular menu",
          "active": "ui bottom attached active tab segment",
          "inactive": "ui bottom attached tab segment"}
SPECIMEN = "tab-top"
STATES = ("default", "hover-1", "hover-2", "tab-2", "tab-3")
VIEWPORT = (400, 150)
PAD = 16
OUTSET = 4

MENU_DECLARED = ("borderBottomWidth", "borderBottomColor", "borderBottomLeftRadius",
                 "borderBottomRightRadius", "minHeight")
PANE_DECLARED = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
                 "borderRightWidth", "borderBottomWidth", "borderLeftWidth",
                 "borderRightColor", "borderBottomColor", "borderLeftColor",
                 "borderBottomLeftRadius", "borderBottomRightRadius", "marginBottom")
ITEM = ".menu > .item:nth-child({i})"
PARTS = (Part("menu", ".menu", declared=MENU_DECLARED),
         *(Part(f"m{i}", ITEM.format(i=i), declared=ITEM_DECLARED) for i in (1, 2, 3)),
         Part("pane", ".tab.active", declared=PANE_DECLARED))

TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("textColor", "colour"), ("white", "colour"), ("solidBorderColor", "colour"),
    ("defaultBorderRadius", "length"), ("bottomShadow", "shadow"),
))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import tab
        old = tab.TOKENS[name]
        tab.TOKENS[name] = value
        return f"tab.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _pane_keeps_top_border() -> str:
    """A cascade bug no token reveals: the pane keeps a top border (the
    `.tabular.menu ~ .attached:not(.top).segment { border-top: none }` rule is lost)."""
    from fomantic_qt import tab
    original = tab.pane_box

    def pane_box():
        b = original()
        b.border_width = (1.0,) + tuple(b.border_width[1:])
        return b
    tab.pane_box = pane_box
    return "pane_box: the pane keeps `border-top: 1px`"


def _menu_loses_radius() -> str:
    """The `top attached` radius rule is not applied to the tabular menu."""
    from fomantic_qt import menu
    original = menu.resolve_root

    def resolve_root(variant, attached=False):
        return original(variant, False)
    menu.resolve_root = resolve_root
    return "menu.resolve_root: an attached tabular menu keeps `border-radius: 0`"


def _shadow_unpainted() -> str:
    """Declared values right, painting wrong: the pane's shadow is never painted."""
    from fomantic_qt import tab
    original = tab.paint_box

    def paint_box(p, rect, box, background=None, border=None):
        saved, box.shadows = box.shadows, []
        try:
            return original(p, rect, box, background, border)
        finally:
            box.shadows = saved
    tab.paint_box = paint_box
    return "tab.paint_box: the pane's outer shadow is not painted (declared value unchanged)"


def _fade_duration() -> str:
    """The active item's fade runs 150 ms while the token table still says 100 ms."""
    from fomantic_qt import menu
    original = menu.ms
    menu.ms = lambda value: 150.0 if value == "100ms" else original(value)
    return "menu.ms: the tab items' transitions are built 150 ms long"


def _click_does_not_switch() -> str:
    """A click on a tab changes nothing."""
    from fomantic_qt import tab
    tab.Tab.set_active = lambda self, index, animate=True: None
    return "Tab.set_active: a click no longer changes the tab"


def _pane_does_not_follow() -> str:
    """A click moves `.active` in the menu but the pane stays on the first tab."""
    from fomantic_qt import tab

    def set_active(self, index, animate=True):
        self.menu.set_active_index(index, animate=animate)
    tab.Tab.set_active = set_active
    return "Tab.set_active: only the menu item changes, the pane does not"


def _focusable() -> str:
    """A tab item becomes keyboard operable (Fomantic's `a.item` without href is not)."""
    from PySide6.QtCore import Qt

    from fomantic_qt import tab
    original = tab.Tab.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    tab.Tab.__init__ = init
    return "Tab: focusable (Tab reaches it)"


MUTATIONS = (
    Mutation("token-border", 1, _token("solidBorderColor", "#d4d4d6"),
             "off-by-one pane border colour in the token table"),
    Mutation("pane-top-border", 2, _pane_keeps_top_border,
             "a cascade bug no token reveals: the pane keeps a top border"),
    Mutation("menu-radius", 2, _menu_loses_radius,
             "a cascade bug no token reveals: the attached menu loses its top radius"),
    Mutation("pane-shadow", 2, _shadow_unpainted,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("fade-duration", 3, _fade_duration, "the tab fade runs 150 ms instead of 100 ms"),
    Mutation("no-switch", 4, _click_does_not_switch, "a click does not change the tab"),
    Mutation("pane-stays", 4, _pane_does_not_follow,
             "the menu item becomes active but the pane does not change"),
    Mutation("focusable", 4, _focusable, "the tab becomes focusable"),
)


class TabComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        menu, active, inactive = found["menu"], found["active"], found["inactive"]

        def element(e, classes, attrs, inner):
            extra = "".join(f' {k}="{v}"' for k, v in attrs.items() if k != "class")
            return f'<{e.tag} class="{classes}"{extra}>{inner}</{e.tag}>'

        panes = [element(active, self.wanted["active"], active.attrs, active.inner_html)]
        panes.append(element(inactive, self.wanted["inactive"], inactive.attrs,
                             inactive.inner_html))
        panes.append(element(inactive, self.wanted["inactive"], {"data-tab": DATA[2]},
                             TABS[2][1]))
        inner = element(menu, self.wanted["menu"], {}, menu.inner_html) + "".join(panes)
        return [Specimen(id=SPECIMEN, variant="top", tag="div", classes="", inner_html=inner,
                         text="", states=STATES)]

    def browser_state(self, state: str) -> BrowserState:
        if state == "default":
            return BrowserState()
        kind, _, n = state.partition("-")
        if kind == "hover":
            return BrowserState(force=((ITEM.format(i=n), ("hover",)),))
        click = "el.querySelector('.menu > .item:nth-child({n})').click();"
        return BrowserState(enter_js=click.format(n=n), leave_js=click.format(n=1))

    def probe_points(self, img, style):
        """The row of top borders and the menu's bottom border (every item, so the
        gap under the active one is seen wherever it is), a column at the right
        edge, the pane's side borders and the pixels under its bottom edge. Never text."""
        w, h = img.size
        o = OUTSET
        bw = w - 2 * o
        pts = {}
        # Away from the items' rounded corners (x = 0, ~70, ~158, ~232: anti-aliased
        # arcs that Chromium and Qt rasterise differently), inside each item.
        for lo, hi in ((8, 58), (80, 146), (168, 220), (242, bw - 8)):
            for k in range(lo, hi, 7):
                pts[f"top-{k}"] = (o + k, o)
                pts[f"top2-{k}"] = (o + k, o + 1)
                pts[f"menu-bottom-{k}"] = (o + k, o + 42)
        for k, y in enumerate(range(o + 4, h - o, 5)):
            pts[f"right-{k}"] = (o + bw - 10, y)
        pts.update({"pane-left": (o, h - o - 20), "pane-right": (o + bw - 1, h - o - 20),
                    "pane-bottom": (o + bw // 2, h - o - 1), "shadow-1": (o + bw // 2, h - o),
                    "shadow-2": (o + bw // 2, h - o + 1)})
        return pts

    def qt_tokens(self):
        from fomantic_qt.tab import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.tab import Tab
        w = Tab(TABS, active=0, width=VIEWPORT[0] - 2 * PAD, parent=parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        if state == "default":
            return
        kind, _, n = state.partition("-")
        if kind == "tab":
            widget.set_active(int(n) - 1)
            return
        c = widget.menu.item_rect(int(n) - 1).center()
        pos = QPointF(c.x(), c.y())
        QApplication.sendEvent(widget.menu, QMouseEvent(
            QEvent.Type.MouseMove, pos, widget.menu.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.tab import measure
        return measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.menu.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.menu import declared_transitions
        return declared_transitions(widget.menu)

    def qt_frame_values(self, widget):
        from fomantic_qt.tab import frame_colours
        return frame_colours(widget)

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "pane":
            c = widget.pane_rect().center()
            return widget, QPoint(round(c.x()), round(c.y()))
        c = widget.menu.item_rect(int(part[4:]) - 1).center()
        return widget.menu, QPoint(round(c.x()), round(c.y()))

    def qt_active_item(self, widget):
        a = widget.menu.active_index()
        return -1 if a is None else a

    def qt_hover_item(self, widget):
        return widget.menu.hover_index()

    def qt_active_tab(self, widget):
        return widget.active_index()

    def qt_shown_tabs(self, widget):
        return [widget.active_index()]


def _indices(selector: str, test: str) -> str:
    return (f"[...el.querySelectorAll(':scope > {selector}')]"
            f".map((c, i) => ({test}) ? i : -1).filter(i => i >= 0)")


COMPONENT = TabComponent(
    name="tab",
    fomantic_type="module",
    fomantic_name="tab",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "menu", "segment", "tab"),
    scripts=("tab",),
    init_js=f"$('#{SPECIMEN} > .menu > .item').tab({{context: '#{SPECIMEN}'}});",
    viewport=VIEWPORT,
    cell_px=130,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    scenario_parts={"item1": ITEM.format(i=1), "item2": ITEM.format(i=2),
                    "item3": ITEM.format(i=3), "pane": ".tab.active"},
    transitions=(TransitionSample(SPECIMEN, "tab-2"), TransitionSample(SPECIMEN, "hover-2")),
    timing_specimen=SPECIMEN,
    timing_parts=("m1", "m2", "m3"),
    frame_values=tuple(FrameValue(f"m{i}-{n}", f"m{i}", prop, "colour")
                       for i in (1, 2, 3)
                       for n, prop in (("bg", "backgroundColor"), ("color", "color"))),
    observables=(
        Observable("active-item", qt="qt_active_item",
                   js="[...el.querySelectorAll(':scope > .menu > .item')]"
                      ".findIndex(i => i.classList.contains('active'))"),
        Observable("hover-item", qt="qt_hover_item",
                   js="[...el.querySelectorAll(':scope > .menu > .item')]"
                      ".findIndex(i => i.matches(':hover'))"),
        Observable("active-tab", qt="qt_active_tab",
                   js="[...el.querySelectorAll(':scope > .tab')]"
                      ".findIndex(t => t.classList.contains('active'))"),
        Observable("shown-tabs", qt="qt_shown_tabs",
                   js=_indices(".tab", "getComputedStyle(c).display !== 'none'")),
    ),
    mutations=MUTATIONS,
)
