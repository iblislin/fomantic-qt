# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.menu`: horizontal, vertical, tabular, vertical
tabular and secondary pointing menus, with a Phosphor icon item.

Markup is this module's own (the pinned package's menu example page holds no
vertical menu, no vertical tabular menu and no icon item): ``a.item`` elements
in the `.ui` container, one of them `active`. Each item is a part ``m<i>``,
its ``::before`` (the divider) ``d<i>``, an icon ``i<i>``.

A menu is CSS only in Fomantic, so there is no module JS: a click does not move
`.active`, an `a.item` without `href` is not focusable. Tier 4 compares exactly
that (hover tracking, click counting, no focus, `.active` unchanged).

States are ``default``, ``hover-<n>`` (item n hovered, forced through CDP) and
``pressed-<n>`` (hovered and :active).
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable,
                               Part, Specimen, TokenSpec, TransitionSample)

ACTIVE = 1  # the second item of every specimen
ITEMS = {
    "menu": ('<a class="item"><i class="home icon"></i>Home</a>'
             '<a class="active item">Messages</a><a class="item">Friends</a>'),
    "vertical": ('<a class="item">Inbox</a><a class="active item">Spam</a>'
                 '<a class="item">Updates</a>'),
    "tabular": ('<a class="item">Tab One</a><a class="active item">Tab Two</a>'
                '<a class="item">Tab Three</a>'),
    "vertical-tabular": ('<a class="item">General</a><a class="active item">Audio</a>'
                         '<a class="item">Advanced</a>'),
    "secondary-pointing": ('<a class="item">Home</a><a class="active item">Messages</a>'
                           '<a class="item">Friends</a>'),
}
CLASSES = {"menu": "ui menu", "vertical": "ui vertical menu", "tabular": "ui tabular menu",
           "vertical-tabular": "ui vertical tabular menu",
           "secondary-pointing": "ui secondary pointing menu"}
# (text, icon) of every item, in the Qt widget's terms.
QT_ITEMS = {
    "menu": (("Home", "home"), ("Messages", None), ("Friends", None)),
    "vertical": (("Inbox", None), ("Spam", None), ("Updates", None)),
    "tabular": (("Tab One", None), ("Tab Two", None), ("Tab Three", None)),
    "vertical-tabular": (("General", None), ("Audio", None), ("Advanced", None)),
    "secondary-pointing": (("Home", None), ("Messages", None), ("Friends", None)),
}
MARKUP = "\n".join(f'<div class="{CLASSES[v]}">{ITEMS[v]}</div>' for v in CLASSES)
STATES = {
    "menu": ("default", "hover-1", "hover-2", "hover-3"),
    "vertical": ("default", "hover-1", "hover-2", "hover-3", "pressed-1"),
    "tabular": ("default", "hover-1", "hover-2"),
    "vertical-tabular": ("default", "hover-1", "hover-2", "hover-3", "pressed-1"),
    "secondary-pointing": ("default", "hover-1", "hover-2", "pressed-1"),
}
FILL = ("menu", "tabular", "secondary-pointing")  # block-level flex rows: the page's width
OUTSET = 4

SIDES = ("Top", "Right", "Bottom", "Left")
BORDER_PROPS = (tuple(f"border{s}Width" for s in SIDES) + tuple(f"border{s}Color" for s in SIDES))
RADII = ("borderTopRightRadius", "borderBottomRightRadius", "borderBottomLeftRadius")
ITEM_DECLARED = (
    "borderRightWidth", "borderBottomWidth", "borderLeftWidth", "borderRightColor",
    "borderBottomColor", "borderLeftColor", "borderBottomRightRadius",
    "borderBottomLeftRadius", "fontWeight", "fontSize",
    *(f"padding{s}" for s in SIDES), *(f"margin{s}" for s in SIDES))
ITEM_PARTS = tuple(Part(f"m{i}", f".item:nth-child({i})", declared=ITEM_DECLARED)
                   for i in (1, 2, 3))
DIVIDER_PARTS = tuple(Part(f"d{i}", f".item:nth-child({i})::before") for i in (1, 2, 3))
ICON_PARTS = (Part("i1", ".item:nth-child(1) > i.icon", kind="icon", declared=("opacity",)),)

TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("background", "colour"), ("borderWidth", "length"), ("borderColor", "colour"),
    ("boxShadow", "shadow"), ("borderRadius", "length"), ("minHeight", "length"),
    ("itemVerticalPadding", "length"), ("itemHorizontalPadding", "length"),
    ("itemTextColor", "colour"), ("itemFontWeight", "weight"), ("dividerSize", "length"),
    ("dividerBackground", "colour"), ("iconOpacity", "number"), ("relative5px", "length"),
    ("hoverItemBackground", "colour"), ("hoverItemTextColor", "colour"),
    ("pressedItemBackground", "colour"), ("pressedItemTextColor", "colour"),
    ("activeItemBackground", "colour"), ("activeItemTextColor", "colour"),
    ("activeItemFontWeight", "weight"), ("activeIconOpacity", "number"),
    ("activeHoverItemBackground", "colour"), ("activeHoverItemColor", "colour"),
    ("verticalBackground", "colour"), ("verticalBoxShadow", "shadow"),
    ("white", "colour"), ("tabularBorderColor", "colour"), ("tabularBorderWidth", "length"),
    ("tabularOppositeBorderWidth", "length"), ("tabularVerticalPadding", "length"),
    ("tabularHorizontalPadding", "length"), ("tabularBorderRadius", "length"),
    ("tabularTextColor", "colour"), ("tabularHoveredTextColor", "colour"),
    ("tabularActiveColor", "colour"), ("tabularActiveWeight", "weight"),
    ("secondaryPointingBorderWidth", "length"), ("secondaryPointingBorderColor", "colour"),
    ("secondaryPointingItemVerticalPadding", "length"),
    ("secondaryPointingItemHorizontalPadding", "length"),
    ("secondaryPointingHoverTextColor", "colour"),
    ("secondaryPointingActiveTextColor", "colour"),
    ("secondaryPointingActiveFontWeight", "weight"),
))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import menu
        old = menu.TOKENS[name]
        menu.TOKENS[name] = value
        return f"menu.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _tabular_hover_unstyled() -> str:
    """A cascade bug no token reveals: a hovered tab keeps its resting colour."""
    from fomantic_qt import menu
    original = menu.resolve_item

    def resolve_item(variant, index, count, active=False, state="default"):
        s = original(variant, index, count, active, state)
        if variant == "tabular" and state != "default" and not active:
            s.color = original(variant, index, count, active, "default").color
        return s
    menu.resolve_item = resolve_item
    return "resolve_item: a hovered tabular item keeps its resting text colour"


def _active_bg_unpainted() -> str:
    """Declared values right, painting wrong: the active item's fill is never painted."""
    from fomantic_qt import menu
    original = menu.paint_box

    def paint_box(p, rect, box, background=None, border=None):
        if box.background.alpha() and box.background.alpha() < 255:
            background = menu.CLEAR  # the translucent active / hover fills vanish
        return original(p, rect, box, background, border)
    menu.paint_box = paint_box
    return "paint_box: a translucent item background is not painted (declared values unchanged)"


def _duration() -> str:
    """The animations run 150 ms while the token table still says 100 ms."""
    from fomantic_qt import menu
    original = menu.ms
    menu.ms = lambda value: 150.0 if value == "100ms" else original(value)
    return "menu.ms: the item transitions are built 150 ms long (tier 1 cannot see it)"


def _click_activates() -> str:
    """A click moves the active item (page script in Fomantic's examples, not the CSS)."""
    from fomantic_qt import menu
    original = menu.Menu.mouseReleaseEvent

    def release(self, event):
        i = self.item_at(event.position())
        original(self, event)
        if i >= 0:
            self.set_active_index(i)
    menu.Menu.mouseReleaseEvent = release
    return "Menu.mouseReleaseEvent: a click also activates the item"


MUTATIONS = (
    Mutation("token-tab-border", 1, _token("tabularBorderColor", "#d4d4d6"),
             "off-by-one tab border colour in the token table"),
    Mutation("tabular-hover", 2, _tabular_hover_unstyled,
             "a cascade bug no token reveals: tabular hover loses its colour"),
    Mutation("active-fill", 2, _active_bg_unpainted,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("duration", 3, _duration, "the item fade runs 150 ms instead of 100 ms"),
    Mutation("click-activates", 4, _click_activates,
             "a click moves .active, which Fomantic's CSS-only menu never does"),
)


class MenuComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"menu-{v}", variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=el.text, states=STATES[v])
                for v, el in found.items()]

    def browser_state(self, state: str) -> BrowserState:
        if state == "default":
            return BrowserState()
        kind, _, n = state.partition("-")
        pseudo = ("hover", "active") if kind == "pressed" else ("hover",)
        return BrowserState(force=((f".item:nth-child({n})", pseudo),))

    def probe_points(self, img, style):
        """Padding rows and edge midpoints of the border box (never text), and
        the pixel just under the bottom edge (the outer shadow)."""
        w, h = img.size
        o = OUTSET
        bw, bh = w - 2 * o, h - 2 * o
        pts = {"top-left": (o + 3, o + 3), "top-mid": (o + bw // 2, o + 3),
               "top-right": (o + bw - 8, o + 3), "left-mid": (o + 2, o + bh // 2),
               "right-mid": (o + bw - 3, o + bh // 2), "bottom-left": (o + 10, o + bh - 3),
               "bottom-mid": (o + bw // 2, o + bh - 3),
               "shadow": (o + bw // 2, o + bh), "shadow-2": (o + bw // 2, o + bh + 1)}
        for k in (1, 2, 3):
            pts[f"edge-{k}"] = (o + bw - 8, o + (bh * k) // 4)
        for k in range(1, 8):  # across the top padding row: every item of a horizontal menu
            pts[f"row-{k}"] = (o + (bw * k) // 8, o + 3)
        return pts

    def qt_tokens(self):
        from fomantic_qt.menu import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from PySide6.QtCore import QSize

        from fomantic_qt.menu import ItemSpec, Menu
        specs = [ItemSpec(t, i) for t, i in QT_ITEMS[specimen.variant]]
        w = Menu(specs, specimen.variant, active=ACTIVE, parent=parent)
        hint = w.sizeHint()
        width = hint.width()
        if specimen.variant in FILL:
            m = w.margins
            width = parent.width() - 2 * self.page_pad_px + round(m[1] + m[3])
        w.resize(QSize(width, hint.height()))
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication

        from harness import qt_driver
        if state == "default":
            return
        kind, _, n = state.partition("-")
        c = widget.item_rect(int(n) - 1).center()
        pos = QPointF(c.x(), c.y())
        QApplication.sendEvent(widget, QMouseEvent(
            QEvent.Type.MouseMove, pos, widget.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        if kind == "pressed":
            qt_driver.press(widget, pos.toPoint())

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.menu import measure
        return measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.menu import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        out = {}
        for i in range(widget.count()):
            out[f"m{i + 1}-bg"] = widget._bg[i].value.name(QColor.NameFormat.HexArgb)
            out[f"m{i + 1}-color"] = widget._fg[i].value.name(QColor.NameFormat.HexArgb)
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        c = widget.item_rect(int(part[4:]) - 1).center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_hover_item(self, widget):
        return widget.hover_index()

    def qt_active_item(self, widget):
        a = widget.active_index()
        return -1 if a is None else a


COMPONENT = MenuComponent(
    name="menu",
    fomantic_type="collection",
    fomantic_name="menu",
    markup=MARKUP,
    wanted=CLASSES,
    css=("reset", "site", "menu", "icon"),
    viewport=(400, 32 + 150 * len(CLASSES)),
    cell_px=150,
    token_specs=TOKEN_SPECS,
    parts=ITEM_PARTS + DIVIDER_PARTS + ICON_PARTS,
    declared_extra=BORDER_PROPS + RADII + ("minHeight",),
    capture_outset=OUTSET,
    transitions=tuple(TransitionSample(f"menu-{v}", "hover-1") for v in CLASSES),
    timing_specimen="menu-menu",
    timing_parts=tuple(p.name for p in ITEM_PARTS),
    frame_values=tuple(FrameValue(f"m{i}-{n}", f"m{i}", prop, "colour")
                       for i in (1, 2, 3)
                       for n, prop in (("bg", "backgroundColor"), ("color", "color"))),
    scenario_parts={f"item{i}": f".item:nth-child({i})" for i in (1, 2, 3)},
    observables=(
        Observable("hover-item", qt="qt_hover_item",
                   js="[...el.querySelectorAll(':scope > .item')]"
                      ".findIndex(i => i.matches(':hover'))"),
        Observable("active-item", qt="qt_active_item",
                   js="[...el.querySelectorAll(':scope > .item')]"
                      ".findIndex(i => i.classList.contains('active'))"),
    ),
    mutations=MUTATIONS,
)
