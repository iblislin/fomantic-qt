# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, dropdown.css and the
# dropdown / transition modules (MIT); see NOTICE.
"""Fomantic `.ui.selection.dropdown`: a closed box showing the chosen item (or
the placeholder), and a menu of items that slides open below it.

Looks follow dropdown.css's cascade for the selection dropdown (default, hover,
focus, open = `.active.visible`, disabled; menu items default, hover, chosen).
Every visual value comes from ``TOKENS`` (the dropdown's LESS scope:
site.variables then dropdown.variables) and every animation from
``TRANSITIONS`` / ``SLIDE``; the harness reads both.

Behaviour follows Fomantic's dropdown module as measured against the pinned
build (tests/test_dropdown.py and scenarios/dropdown pin it):

- a press focuses the box, a click toggles the menu; a click on an item chooses
  it, closes the menu and BLURS the box (the module blurs the active element);
  a press anywhere outside closes the menu and blurs;
- closed: Down opens, Space / Enter / Up do nothing; open: Up / Down move the
  highlight AND choose the item (`selectOnKeydown`), Down at the bottom and Up
  at the top do nothing, Enter on the highlighted item chooses it, closes and
  blurs, Enter with nothing highlighted does nothing, Escape closes and keeps
  focus; losing focus (Tab) closes;
- the highlight (`.selected`) and the chosen item (`.active`) are always the
  same item, so there is one index.

A disabled dropdown is neither focusable nor clickable (Qt's model; the
project's ``disabled-follows-qt`` decision).

Options that Fomantic's dropdown has and the first port did not (issues #40 to #43; each has
Fomantic's behaviour or the port's earlier behaviour as its default):

- items that are ``disabled`` (`.disabled.item`: faded to 0.45, skipped by the keys, no click, a
  tooltip may say why) or ``hidden``; ``set_items`` replaces the items of a dropdown that exists;
- ``set_error`` (`.ui.error.dropdown`: red border, fill and text);
- type-ahead: a letter key moves to the next item that starts with it, open or closed;
- ``scrolling`` / ``max_menu_height``: a menu no taller than Fomantic's `max-height` that scrolls
  (wheel, the keys, a 10 px scroll bar as the site's webkit scroll bar), and ``direction``: the
  menu opens upward when it does not fit below (`.upward`), and is kept inside the window.

- ``search`` (`.ui.search.selection.dropdown`): a text editor in the box filters the items while
  the user types, and ``allow_additions`` (`allowAdditions`) offers the typed text as a new item.

- ``label`` / ``label_icon`` / ``label_side`` (`.ui.labeled.input` around a dropdown): a label
  joined to the box on one side. The box has square corners and no border on that side.
  ``set_label`` and ``set_label_icon`` change it later.
- ``clearable`` (`.ui.clearable.dropdown`): a clear icon that empties the box (``clear()``).
- ``viewport_width``: the width that picks the tier of the menu's maximum height (the screen's,
  by default).

Not ported: Page Up / Down, multiple, sub menus.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import Weak, holds_window, let_go_after_event, weakly, while_alive
from fomantic_qt import icon as _icon
from fomantic_qt import input as _input
from fomantic_qt.button import caret_polygon
from fomantic_qt._editor import LineEditor, neutralise as _neutralise
from fomantic_qt._css import (px_unit, mark_px, Track, bezier_of, colour, css_colour,
                              easing_curve, fmt_px, ms)
from fomantic_qt._timing import timing
from fomantic_qt._box import (Box, BoxWidget, Shadow, baseline, draw_text, exposed_now, font,
                              paint_box, plain_part, shared_style, text_width)
from fomantic_qt.config import css_px, root_px
from fomantic_qt._snap import snap

__all__ = ["Dropdown", "DropdownItem", "EXTRA_TOKENS", "TOKENS", "TRANSITIONS", "SLIDE", "declared_transitions",
           "resolve_root", "resolve_menu", "resolve_item", "measure"]

# Fomantic LESS variables in the dropdown scope (site.variables, then
# dropdown.variables), as LESS writes them (em / rem kept: the icon's lengths
# are em of ITS font size, the rest of the root's).
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "borderRadius": "0.28571429rem",
    "raisedShadow": "0px 2px 3px 0px rgba(34, 36, 38, 0.15)",
    # Menu
    "menuBackground": "#ffffff",
    "menuBorderWidth": "1px",
    "menuBorderColor": "rgba(34, 36, 38, 0.15)",
    "menuBoxShadow": "0px 2px 3px 0px rgba(34, 36, 38, 0.15)",
    "menuBorderRadius": "0.28571429rem",
    # Selection box
    "selectionMinWidth": "14em",
    "selectionMinHeight": "2.71428571em",
    "selectionVerticalPadding": "0.78571429em",
    "selectionHorizontalPadding": "1em",
    "selectionIconDistance": "3.2em",
    "selectionBackground": "#ffffff",
    "selectionTextColor": "rgba(0, 0, 0, 0.87)",
    "selectionBorderColor": "rgba(34, 36, 38, 0.15)",
    "selectionBorderRadius": "0.28571429rem",
    "selectionHoverBorderColor": "rgba(34, 36, 38, 0.35)",
    "selectionFocusBorderColor": "#96c8da",
    "selectionVisibleBorderColor": "#96c8da",
    "selectionVisibleBoxShadow": "0px 2px 3px 0px rgba(34, 36, 38, 0.15)",
    "selectionMenuBoxShadow": "0px 2px 3px 0px rgba(34, 36, 38, 0.15)",
    "selectionVisibleTextColor": "rgba(0, 0, 0, 0.8)",
    "selectionVisibleTextFontWeight": "normal",
    "defaultTextColor": "rgba(191, 191, 191, 0.87)",
    "textLineHeight": "1em",
    "disabledOpacity": "0.45",
    # Dropdown icon (lengths in em of the icon's own font size)
    "dropdownIconSize": "0.85714286em",
    "selectionIconHitbox": "0.78571429em",
    "selectionIconPadding": "0.91666667em",
    "selectionIconOpacity": "0.5",
    "selectionIconFocusOpacity": "1",
    "inputLineHeight": "1.21428571em",
    # Menu item
    "solidInternalBorderColor": "#fafafa",
    "selectionItemVerticalPadding": "0.78571429rem",
    "selectionItemHorizontalPadding": "1.14285714rem",
    "itemColor": "rgba(0, 0, 0, 0.87)",
    "itemFontWeight": "normal",
    "itemLineHeight": "1em",
    "hoveredItemBackground": "#f2f2f2",
    "hoveredItemColor": "rgba(0, 0, 0, 0.95)",
    "activeItemFontWeight": "bold",
    "activeItemColor": "rgba(0, 0, 0, 0.95)",
    "selectedBackground": "#f7f7f7",
    "selectedColor": "rgba(0, 0, 0, 0.95)",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "menuBorderWidth", "menuBoxShadow", "raisedShadow", "selectionMenuBoxShadow",
        "selectionVisibleBoxShadow")
T = TOKENS

# What the options need and the dropdown's LESS scope has no variable for (dropdown.css literals
# and the site's error colours), kept apart from ``TOKENS``, which the harness compares.
EXTRA_TOKENS: dict[str, str] = {
    # `.ui.dropdown.error` (form.variables @formErrorColor and friends)
    "errorBackground": "#fff6f6",
    "errorBorderColor": "#e0b4b4",
    "errorTextColor": "#9f3a38",
    "errorHoveredItemBackground": "#fbe7e7",
    "errorActiveItemBackground": "#fdcfcf",
    # `.ui.selection.dropdown:not(.unlimited) .menu` max-height per media tier (under 768 px,
    # from 768, from 992, from 1920): the window's width picks one, as the media queries do
    "menuMaxHeightMobile": "8.01428571rem",
    "menuMaxHeightTablet": "10.68571429rem",
    "menuMaxHeightComputer": "16.02857143rem",
    "menuMaxHeightWide": "21.37142857rem",
    # `.ui.scrolling.dropdown .menu { min-width: 100% !important }`: Chromium measured the menu
    # of a scrolling dropdown 2 px narrower than the box (194 against 196 px)
    "scrollingMenuInset": "2px",
    # site.css `body ::-webkit-scrollbar`
    "scrollbarWidth": "10px",
    "scrollbarTrack": "rgba(0, 0, 0, 0.1)",
    "scrollbarThumb": "rgba(0, 0, 0, 0.25)",
    "scrollbarThumbHover": "rgba(128, 135, 139, 0.8)",
    "scrollbarThumbRadius": "5px",
    "scrollbarThumbMin": "20px",
    # `.ui.upward.selection.dropdown` (measured in Chromium)
    "upwardMenuShadow": "0px -2px 3px 0px rgba(0, 0, 0, 0.08)",
    "upwardRootShadow": "0px 0px 3px 0px rgba(0, 0, 0, 0.08)",
    "upwardRootHoverShadow": "0px 0px 3px 0px rgba(0, 0, 0, 0.05)",
    "wheelStep": "100px",
    # `.ui.search.dropdown`: the box text moves 1 px (`.text { left: 1px }`), and the message of a
    # menu with no results (`.ui.dropdown .menu > .message`)
    "searchTextOffset": "1px",
    "caretTop": "0.9px",            # the caret's 1em box under the top of the icon's content box
    "messageColor": "rgba(0, 0, 0, 0.4)",
    "searchEditorColor": "rgb(0, 0, 0)",
    # `.ui.dropdown:not(.button) > input:focus ~ .default.text`: the placeholder of a search box
    # whose editor has the focus
    "searchFocusPlaceholderColor": "rgba(115, 115, 115, 0.87)",
    # `.ui.dropdown > .remove.icon` of a `.ui.clearable.dropdown` (12 px font, the caret's hitbox
    # margin and padding): 3em from the right padding edge, opacity .5 and 1 under the pointer;
    # the text of a box with a value has `margin-right: 1.5em`. The glyph is 8.25 px square, its
    # ink starts 11 px and 12.4 px from the icon box's left and top edges (Chromium, 8x).
    "clearRight": "3em",
    "clearTextMargin": "1.5em",
    "clearInkSize": "8.25px",
    "clearInkLeft": "11px",
    "clearStroke": "2.4px",
    "clearInkTop": "12.375px",
    "clearOpacity": "0.5",
    "clearHoverOpacity": "1",
    "editorLineHeight": "17px",
}
mark_px(EXTRA_TOKENS, "scrollingMenuInset", "upwardMenuShadow", "upwardRootShadow",
        "upwardRootHoverShadow", "searchTextOffset", "caretTop", "clearInkSize",
        "clearInkLeft", "clearInkTop", "clearStroke")

# Literals in dropdown.variables / dropdown.css / the Icons font that are not
# LESS variables of this scope.
DIRECTIONS = ("auto", "downward", "upward")
ADDITION = -1                  # the row that offers the typed text as a new item
ROOT_BORDER_WIDTH = 1.0        # `@selectionBorder: 1px solid ...`
ITEM_BORDER_WIDTH = 1.0        # `@selectionItemDivider: 1px solid ...`
ICON_GLYPH_ADVANCE = 7.0       # the caret-down glyph's advance at 12 px in Fomantic's Icons font
PAINT_OUTSET = 6               # px: the raised shadow (0 2px 3px) fits inside

# Machine-readable animation table (tier 3), per part:
# `.ui.dropdown { transition: box-shadow, width }` and the icon's `opacity`.
# (The menu also declares `transition: opacity`, but it is `display: none`
# whenever it is not animating, so that transition never runs and no tier 3
# state can read it; the module's own open / close animation is SLIDE.)
TRANSITIONS: dict[str, list[dict]] = {
    "root": [{"property": p, "duration": "defaultDuration", "easing": "defaultEasing",
              "delay_ms": 0.0} for p in ("box-shadow", "width")],
    "icon": [{"property": "opacity", "duration": "defaultDuration",
              "easing": "defaultEasing", "delay_ms": 0.0}],
}
# `slide down in` / `out` (transition.css, transition.js): the dropdown module's
# default duration is 200 ms and `.transition` animates with `ease`; opacity
# and scaleY go 0 -> 1 (in) and 1 -> 0 (out) about the menu's top edge.
SLIDE = {"duration_ms": 200.0, "easing": "ease"}

_WEIGHTS = {"bold": 700, "normal": 400}


def _track(owner, name: str, part: str, prop: str, value, on_change) -> Track:
    """A `Track` for the animation ``name``, built from the TRANSITIONS table row of ``part`` /
    ``prop`` (a duration or easing names a token, or is a literal)."""
    spec = next(t for t in TRANSITIONS[part] if t["property"] == prop)
    return Track(owner, prop, value,
                 timing(name, ms(T.get(spec["duration"], spec["duration"])),
                        T.get(spec["easing"], spec["easing"])), on_change)


def _c(name: str) -> QColor:
    return colour(T[name])


def _w(name: str) -> int:
    return _WEIGHTS[T[name]]


def length(value: str, font_px: float | None = None) -> float:
    """'<n>px' / '<n>em' / '<n>rem' -> px; em at ``font_px`` (default: @emSize)."""
    base = root_px()
    fpx = base if font_px is None else font_px
    v = value.strip()
    # LESS writes 0.28571429rem for 4 px: round the 8th digit away
    if v.endswith("rem"):
        return round(float(v[:-3]) * base, 4)
    if v.endswith("em"):
        return round(float(v[:-2]) * fpx, 4)
    if v.endswith("px"):
        return round(float(v[:-2]) * px_unit(value), 4)
    raise ValueError(f"not a length: {value!r}")


def _len(name: str, font_px: float | None = None) -> float:
    return length(T[name], font_px)


def _shadow(name: str) -> Shadow:
    return _shadow_of(T[name])


def _shadow_of(value: str) -> Shadow:
    lengths, col = value[:value.index("rgb")].split(), value[value.index("rgb"):]
    x, y, blur, spread = (length(v) for v in lengths)
    return Shadow(x, y, blur, spread, colour(col))


CLEAR = QColor(0, 0, 0, 0)


# -- the cascade ---------------------------------------------------------------

@dataclass
class RootStyle:
    border_color: QColor
    shadow: bool
    radius: tuple[float, float, float, float]
    icon_opacity: float
    text_color: QColor
    text_weight: int
    opacity: float
    background: QColor | None = None
    icon_color: QColor | None = None


def resolve_root(open_: bool = False, focus: bool = False, hover: bool = False,
                 disabled: bool = False, has_value: bool = False,
                 error: bool = False, upward: bool = False,
                 search_focus: bool = False) -> RootStyle:
    """dropdown.css for `.ui.selection.dropdown`: hover, open (`.active`), focus
    and open + hover come in that order in the source and have one specificity,
    so a later one wins. The border colour is the same for open and focus; the
    raised shadow is lost to `:focus { box-shadow: none }` unless the pointer
    is also over the box (`.active:hover` comes last).

    ``error`` is `.ui.selection.dropdown.error` (measured in Chromium): the fill, the border
    and the text are the error colours in every state, except that an open box with a value
    keeps the visible text colour (`.ui.selection.visible.dropdown > .text:not(.default)`
    is the more specific rule)."""
    r = _len("selectionBorderRadius")
    if error:
        border = colour(EXTRA_TOKENS["errorBorderColor"])
    elif open_:
        border = _c("selectionVisibleBorderColor")
    elif focus:
        border = _c("selectionFocusBorderColor")
    elif hover:
        border = _c("selectionHoverBorderColor")
    else:
        border = _c("selectionBorderColor")
    text = _c("defaultTextColor") if not has_value else _c("selectionTextColor")
    weight = 400
    if error:
        text = colour(EXTRA_TOKENS["errorTextColor"])
    if search_focus and not has_value:      # that rule is more specific than `.error > .default.text`
        text = colour(EXTRA_TOKENS["searchFocusPlaceholderColor"])
    if open_ and has_value:  # `.ui.selection.visible.dropdown > .text:not(.default)`
        text, weight = _c("selectionVisibleTextColor"), _w("selectionVisibleTextFontWeight")
    raised = open_ and (not focus or hover)
    background = colour(EXTRA_TOKENS["errorBackground"]) if error else _c("selectionBackground")
    icon = colour(EXTRA_TOKENS["errorTextColor"]) if error else _c("selectionTextColor")
    # `.ui.upward.selection.dropdown.visible`: the box loses its top corners, not its bottom ones
    opened = (0.0, 0.0, r, r) if upward else (r, r, 0.0, 0.0)
    return RootStyle(border, raised, opened if open_ else (r,) * 4,
                     float(T["selectionIconFocusOpacity" if focus else "selectionIconOpacity"]),
                     text, weight, float(T["disabledOpacity"]) if disabled else 1.0,
                     background, icon)


@dataclass
class MenuStyle:
    border_color: QColor
    background: QColor
    radius: tuple[float, float, float, float]
    border: tuple[float, float, float, float]   # t r b l
    shadow: Shadow


def resolve_menu(open_: bool = False, focus: bool = False, error: bool = False,
                 upward: bool = False) -> MenuStyle:
    """`.ui.selection.dropdown .menu`: its border follows the dropdown being
    `.active` or `:focus`, whether or not the menu is displayed; an `error` dropdown has the
    error border otherwise (`.ui.dropdown.error > .menu`; the open and focus rules win)."""
    if open_:
        border = _c("selectionVisibleBorderColor")
    elif focus:
        border = _c("selectionFocusBorderColor")
    elif error:
        border = colour(EXTRA_TOKENS["errorBorderColor"])
    else:
        border = _c("menuBorderColor")
    r = _len("menuBorderRadius")
    bw = _len("menuBorderWidth")
    if upward:      # `.ui.ui.upward.selection.dropdown > .menu`
        return MenuStyle(border, _c("menuBackground"), (r, r, 0.0, 0.0), (bw, bw, 0.0, bw),
                         _shadow_of(EXTRA_TOKENS["upwardMenuShadow"]))
    return MenuStyle(border, _c("menuBackground"), (0.0, 0.0, r, r), (0.0, bw, bw, bw),
                     _shadow("selectionMenuBoxShadow"))


@dataclass
class ItemStyle:
    background: QColor
    color: QColor
    weight: int
    padding: tuple[float, float, float, float]
    border_top: QColor
    opacity: float = 1.0


def resolve_item(chosen: bool = False, hover: bool = False, error: bool = False,
                 disabled: bool = False, scrolling: bool = False,
                 selected: bool = False) -> ItemStyle:
    """`.ui.dropdown .menu > .item`: a chosen item is `.active.selected` (its
    `.selected` background wins over `:hover`, which comes earlier). A `.disabled.item` is faded
    to 0.45 and has `pointer-events: none`, so it never shows the hover. In an `error` dropdown
    the text is the error colour, the hover fill #fbe7e7 and the chosen fill #fdcfcf. The items of a
    `.scrolling` dropdown have no top border (`.ui.ui.ui.scrolling.dropdown .menu .item`)."""
    vp, hp = _len("selectionItemVerticalPadding"), _len("selectionItemHorizontalPadding")
    bg, fg, weight = CLEAR, _c("itemColor"), _w("itemFontWeight")
    if error:
        fg = colour(EXTRA_TOKENS["errorTextColor"])
    if chosen or selected:
        # `.active` is the chosen item (bold), `.selected` the highlighted one: in a search
        # dropdown they are different items
        bg = _c("selectedBackground")
        weight = _w("activeItemFontWeight") if chosen else weight
        fg = fg if error else _c("selectedColor")
        if error:
            bg = colour(EXTRA_TOKENS["errorActiveItemBackground"])
    elif hover and not disabled:
        bg = colour(EXTRA_TOKENS["errorHoveredItemBackground"]) if error else _c("hoveredItemBackground")
        fg = fg if error else _c("hoveredItemColor")
    return ItemStyle(bg, fg, weight, (vp, hp, vp, hp), CLEAR if scrolling else _c("solidInternalBorderColor"),
                     float(T["disabledOpacity"]) if disabled else 1.0)


# -- geometry ------------------------------------------------------------------

def line_height() -> float:
    return _len("textLineHeight")


def root_padding() -> tuple[float, float, float, float]:
    return (_len("selectionVerticalPadding"), _len("selectionIconDistance"),
            _len("selectionVerticalPadding"), _len("selectionHorizontalPadding"))


def root_height() -> float:
    t, _, b, _ = root_padding()
    return max(_len("selectionMinHeight"),
               2 * ROOT_BORDER_WIDTH + t + line_height() + b)


def root_width(text_w: float) -> float:
    _, r, _, left = root_padding()
    return max(_len("selectionMinWidth"), 2 * ROOT_BORDER_WIDTH + left + text_w + r)


def item_height(scrolling: bool = False) -> float:
    """An item's border box: its top border (none in a scrolling dropdown), its padding, one line."""
    vp = _len("selectionItemVerticalPadding")
    return (0.0 if scrolling else ITEM_BORDER_WIDTH) + 2 * vp + _len("itemLineHeight")


def menu_height(n: int, scrolling: bool = False) -> float:
    return n * item_height(scrolling) + _len("menuBorderWidth")


def icon_geometry(box: QRectF) -> tuple[QRectF, QRectF, float]:
    """(the icon element's border box, its content box, its font px) for the
    root border box ``box``: `position: absolute; top, right; margin: -hitbox;
    padding: hitbox` at the icon's own 12 px font size."""
    fpx = _len("dropdownIconSize")
    top = _len("selectionVerticalPadding", fpx)
    right = _len("selectionHorizontalPadding", fpx)
    margin = _len("selectionIconHitbox", fpx)
    pad = _len("selectionIconPadding", fpx)
    width = css_px(ICON_GLYPH_ADVANCE) + 2 * pad
    height = _len("inputLineHeight", fpx) + 2 * pad
    padding_right = box.right() - ROOT_BORDER_WIDTH
    x1 = padding_right - right + margin
    y0 = box.top() + ROOT_BORDER_WIDTH + top - margin
    outer = QRectF(x1 - width, y0, width, height)
    inner = outer.adjusted(pad, pad, -pad, -pad)
    return outer, inner, fpx


# -- the widget ----------------------------------------------------------------

@dataclass
class DropdownItem:
    """One item of a dropdown: its ``text``, its ``value`` and what Fomantic's classes say about
    it. ``disabled`` is `.disabled.item` (faded to 0.45, skipped by the keys, no click),
    ``hidden`` removes it from the menu, and ``tooltip`` is shown over the item (also over a
    disabled one, to say why)."""
    text: str
    value: str
    disabled: bool = False
    hidden: bool = False
    tooltip: str = ""


def _as_item(spec) -> DropdownItem:
    """A text, a (text, value) pair, a (text, value, flags...) tuple or a ``DropdownItem``."""
    if isinstance(spec, DropdownItem):
        return DropdownItem(spec.text, spec.value, spec.disabled, spec.hidden, spec.tooltip)
    if isinstance(spec, str):
        return DropdownItem(spec, spec)
    return DropdownItem(spec[0], spec[1])


class _Panel(QWidget):
    """The open menu: a child of the window, so it can overlap what is below."""

    owner = Weak()

    def __init__(self, owner: Dropdown):
        super().__init__(owner.window())
        self.owner = owner
        self.hover = -1          # the row under the pointer (an enabled item), or -1
        self._pressed = -1
        self._drag: float | None = None     # the pointer's offset in the thumb while it is dragged
        self._thumb_hover = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.hide()

    def box(self) -> QRectF:
        o = float(PAINT_OUTSET)
        return QRectF(o, o, self.width() - 2 * o, self.height() - 2 * o)

    def menu_style(self) -> MenuStyle:
        own = self.owner
        return resolve_menu(own.is_open(), own.hasFocus(), own.error, own._upward)

    def viewport(self) -> QRectF:
        """Where the items show: inside the menu's borders."""
        b, m = self.box(), self.menu_style().border
        return QRectF(b.x() + m[3], b.y() + m[0], b.width() - m[1] - m[3], b.height() - m[0] - m[2])

    def item_rect(self, row: int) -> QRectF:
        v, h = self.viewport(), item_height(self.owner.scrolling)
        return QRectF(v.x(), v.y() + row * h - self.owner._scroll, v.width() - self.owner.scrollbar_width(), h)

    def row_at(self, pos) -> int:
        pos = QPointF(pos)
        if not self.viewport().contains(pos):
            return -1
        for row in range(len(self.owner._rows())):
            if self.item_rect(row).contains(pos):
                return row
        return -1

    def item_at(self, pos) -> int:
        """The row under ``pos``, or -1."""
        return self.row_at(pos)

    def _enabled(self, row: int) -> bool:
        rows = self.owner._rows()
        return 0 <= row < len(rows) and not self.owner._row_item(rows[row]).disabled

    # -- the scroll bar (site.css `::-webkit-scrollbar`)
    def track_rect(self) -> QRectF:
        v, w = self.viewport(), self.owner.scrollbar_width()
        return QRectF(v.right() - w, v.y(), w, v.height())

    def thumb_rect(self) -> QRectF:
        own = self.owner
        t, mx = self.track_rect(), own.max_scroll()
        if mx <= 0:
            return QRectF()
        content = own.viewport_height() + mx
        h = max(t.height() * own.viewport_height() / content, length(EXTRA_TOKENS["scrollbarThumbMin"]))
        return QRectF(t.x(), t.y() + (t.height() - h) * own._scroll / mx, t.width(), h)

    # -- events
    def wheelEvent(self, event) -> None:  # noqa: N802
        own = self.owner
        if own.max_scroll() > 0 and own.is_open():
            own.set_scroll(own._scroll - event.angleDelta().y() / 120.0
                           * length(EXTRA_TOKENS["wheelStep"]))
            event.accept()
            return
        super().wheelEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        own = self.owner
        pos = event.position()
        if self._drag is not None:
            t, mx = self.track_rect(), own.max_scroll()
            room = t.height() - self.thumb_rect().height()
            if room > 0:
                own.set_scroll((pos.y() - self._drag - t.y()) / room * mx)
            return
        over_thumb = self.thumb_rect().contains(pos)
        if over_thumb != self._thumb_hover:
            self._thumb_hover = over_thumb
            self.update()
        row = self.row_at(pos) if own.is_open() else -1
        hover = row if self._enabled(row) else -1       # `pointer-events: none` on a disabled item
        rows = own._rows()
        tip = own._row_item(rows[row]).tooltip if 0 <= row < len(rows) else ""
        if tip != self.toolTip():
            self.setToolTip(tip)
        if hover != self.hover:
            self.hover = hover
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.hover = -1
        self._thumb_hover = False
        self.setToolTip("")
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        own = self.owner
        if event.button() == Qt.MouseButton.LeftButton and own.is_open():
            pos = event.position()
            if own.max_scroll() > 0 and self.track_rect().contains(pos):
                thumb = self.thumb_rect()
                if thumb.contains(pos):
                    self._drag = pos.y() - thumb.y()
                else:       # a click on the track pages toward it
                    own.set_scroll(own._scroll + (own.viewport_height() if pos.y() > thumb.y()
                                                  else -own.viewport_height()))
                event.accept()
                return
            row = self.row_at(pos)
            self._pressed = row if self._enabled(row) else -1
            event.accept()
            return
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if self._drag is not None:
                self._drag = None
                event.accept()
                return
            pressed, self._pressed = self._pressed, -1
            if self.owner.is_open():
                row = self.row_at(event.position())
                self.owner._clicked_inside()
                if row >= 0 and row == pressed and self._enabled(row):
                    self.owner._item_clicked(self.owner._rows()[row])
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- painting
    def _paint_separator(self, p: QPainter, item: QRectF, colour: QColor) -> None:
        """The item's `border-top` line."""
        p.fillRect(QRectF(item.x(), item.y(), item.width(), ITEM_BORDER_WIDTH), colour)

    def render_menu(self, p: QPainter) -> None:
        """The menu at full size (scale 1), in this widget's coordinates."""
        own = self.owner
        m = self.menu_style()
        box = Box(background=m.background, color=_c("selectionTextColor"),
                  border_width=m.border, border_color=m.border_color, radius=m.radius,
                  shadows=[m.shadow])
        rect = self.box()
        paint_box(p, snap(rect), box)
        fpx = _len("emSize")
        p.save()
        p.setClipRect(self.viewport())
        rows = own._rows()
        # (while it slides, it is drawn on a layer that is scaled: all of it then)
        exposed = exposed_now() if own._slide.value >= 1.0 else None
        if not rows and own._shows_message():
            self._paint_message(p)
        for row, idx in enumerate(rows):
            item = own._row_item(idx)
            r = snap(self.item_rect(row))
            if r.bottom() < self.viewport().top() or r.top() > self.viewport().bottom():
                continue
            if exposed is not None and not exposed.meets(
                    QRectF(0.0, r.y(), self.width(), r.height()), fpx):
                continue
            s = resolve_item(own.chosen_index() == idx, self.hover == row, own.error,
                             item.disabled, own.scrolling, own.search and own._hl == row)
            p.save()
            p.setOpacity(p.opacity() * s.opacity)
            p.fillRect(r, s.background)
            sep = 0.0 if own.scrolling else ITEM_BORDER_WIDTH
            if sep:
                self._paint_separator(p, r, s.border_top)
            y = baseline(r.y() + sep + s.padding[0], line_height(), fpx, s.weight)
            x = r.x() + s.padding[3]
            p.setFont(font(fpx, s.weight))
            p.setPen(s.color)
            if idx == ADDITION:         # `Add <b>term</b>`: the typed text is bold
                p.setFont(font(fpx, 400))
                draw_text(p, QPointF(x, y), own._addition_prefix)
                x += text_width(own._addition_prefix, fpx, 400)
                p.setFont(font(fpx, 700))
                draw_text(p, QPointF(x, y), own._filter)
            else:
                draw_text(p, QPointF(x, y), item.text)
            p.restore()
        p.restore()
        if own.max_scroll() > 0:
            self._paint_scrollbar(p)

    def _paint_message(self, p: QPainter) -> None:
        """`.ui.dropdown .menu > .message`: the line that says nothing matched."""
        own, v = self.owner, self.viewport()
        fpx = _len("emSize")
        vp, hp = _len("selectionItemVerticalPadding"), _len("selectionItemHorizontalPadding")
        p.setFont(font(fpx, 400))
        p.setPen(colour(EXTRA_TOKENS["messageColor"]))
        y = baseline(v.y() + vp, line_height(), fpx, 400)
        draw_text(p, QPointF(v.x() + hp, y), own.no_results_text)

    def _paint_scrollbar(self, p: QPainter) -> None:
        p.save()
        p.setClipRect(self.viewport())
        p.fillRect(self.track_rect(), colour(EXTRA_TOKENS["scrollbarTrack"]))
        thumb = self.thumb_rect()
        hot = self._thumb_hover or self._drag is not None
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour(EXTRA_TOKENS["scrollbarThumbHover" if hot else "scrollbarThumb"]))
        r = length(EXTRA_TOKENS["scrollbarThumbRadius"])
        p.drawRoundedRect(thumb, r, r)
        p.restore()

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        s = self.owner._slide.value if self.owner is not None else 0.0
        if s <= 0.0:
            return
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        if s >= 1.0:
            self.render_menu(p)
            p.end()
            return
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = open_painter(layer)
        lp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        lp.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self.render_menu(lp)
        lp.end()
        anchor = self.box().bottom() if self.owner._upward else self.box().top()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setOpacity(s)
        p.translate(0, anchor)  # transform-origin: top center (bottom center when upward)
        p.scale(1.0, s)
        p.translate(0, -anchor)
        p.drawImage(0, 0, layer)
        p.end()


class Dropdown(BoxWidget):
    """`.ui.selection.dropdown`; ``items`` are texts or (text, value) pairs."""

    _margins_are_ink = True

    changed = Signal(str)   # the chosen value, when it changes
    clicked = Signal()      # a click on the box or on a menu item

    def __init__(self, items, placeholder: str = "Choose", value: str | None = None,
                 parent: QWidget | None = None, *, error: bool = False,
                 scrolling: bool = False, max_menu_height: float | None = None,
                 direction: str = "auto", search: bool = False, allow_additions: bool = False,
                 add_on_blur: bool = False, no_results_text: str = "No results found.",
                 add_text: str = "Add ", label: str | None = None,
                 label_icon: str | None = None, label_side: str = "left",
                 clearable: bool = False, viewport_width: float | None = None):
        super().__init__(parent)
        self.clearable = bool(clearable)
        self.viewport_width = viewport_width
        self._clear_hover = False
        if label and label_icon:
            raise ValueError("a label holds text or an icon, not both")
        if label_icon is not None:
            _icon.require(label_icon)
        if label_side not in ("left", "right"):
            raise ValueError(f"unknown label side {label_side!r}")
        self.label_text, self.label_icon, self.label_side = label, label_icon, label_side
        self._items = [_as_item(i) for i in items]
        if not self._items:
            raise ValueError("a dropdown needs at least one item")
        if direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {DIRECTIONS}, not {direction!r}")
        if allow_additions and not search:
            raise ValueError("allow_additions needs search=True")
        self.error = bool(error)
        self.scrolling = bool(scrolling)
        self.search = bool(search)
        self.allow_additions = bool(allow_additions)
        self.add_on_blur = bool(add_on_blur)
        self.no_results_text = no_results_text
        self._addition_prefix = add_text
        self._filter = ""                      # what the user has typed (search)
        self._hl = -1                          # the highlighted row of a search dropdown
        self._edit: QLineEdit | None = None
        self.max_menu_height = max_menu_height
        self.direction = direction
        self._upward = False                   # the menu is above the box (decided at each open)
        self._menu_h: float | None = None      # the height of the open menu (None: natural)
        self._scroll = 0.0
        self._placeholder = placeholder
        self._index = -1
        self._open = False
        self._hovered = False
        self._panel: _Panel | None = None
        self._filtering = False
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        s = self._root_style()
        self._shadow = _track(self, "dropdown.box-shadow", "root", "box-shadow", 0.0, self.update)
        self._icon = _track(self, "dropdown.caret", "icon", "opacity", s.icon_opacity, self.update)
        self._clear = _track(self, "dropdown.clear", "icon", "opacity",
                             float(EXTRA_TOKENS["clearOpacity"]), self.update)
        self.setMouseTracking(True)
        self._slide = Track(self, "slide", 0.0,
                            timing("dropdown.menu", SLIDE["duration_ms"], SLIDE["easing"]),
                            self._slide_changed)
        self._slide.done = weakly(self._slide_finished)
        if self.search:
            self._make_editor()
        if value is not None:
            self.set_value(value)

    # -- value ------------------------------------------------------------------
    def items(self) -> list[tuple[str, str]]:
        """(text, value) of every item, hidden ones included."""
        return [(i.text, i.value) for i in self._items]

    def count(self) -> int:
        return len(self._items)

    def _matches(self, item: DropdownItem) -> bool:
        """Whether a typed filter finds the item: a case-insensitive part of its text or value
        (the module's default `fullTextSearch` over `searchFields: name, value`)."""
        needle = self._filter.lower()
        return needle in item.text.lower() or needle in item.value.lower()

    def _offers_addition(self) -> bool:
        """The "Add <text>" row: the user typed something that no item has as its text."""
        if not (self.allow_additions and self._filter.strip()):
            return False
        typed = self._filter.strip().lower()
        return not any(item.text.lower() == typed for item in self._items)

    def _rows(self) -> list[int]:
        """The rows of the menu in order: the indexes of the items it shows (those that match
        the typed text in a search dropdown), and ``ADDITION`` first when text can be added."""
        rows = [i for i, item in enumerate(self._items) if not item.hidden
                and (not (self.search and self._filter) or self._matches(item))]
        return [ADDITION] + rows if self.search and self._offers_addition() else rows

    def _row_item(self, idx: int) -> DropdownItem:
        """The item of a row; the addition row has the typed text as its value."""
        if idx == ADDITION:
            return DropdownItem(self._addition_prefix + self._filter.strip(), self._filter.strip())
        return self._items[idx]

    def _shows_message(self) -> bool:
        """A search dropdown with a filter and no row says so (`No results found.`)."""
        return self.search and bool(self._filter) and not self._rows()

    def visible_count(self) -> int:
        """The rows of the menu (the items shown, and the addition row)."""
        return len(self._rows())

    def chosen_index(self) -> int:
        return self._index

    def value(self) -> str:
        return self._items[self._index].value if self._index >= 0 else ""

    def text(self) -> str:
        return self._items[self._index].text if self._index >= 0 else self._placeholder

    def set_value(self, value: str) -> None:
        for i, item in enumerate(self._items):
            if item.value == value:
                self._choose(i)
                return
        raise ValueError(f"no item with value {value!r}")

    def _index_of(self, value: str) -> int:
        for i, item in enumerate(self._items):
            if item.value == value:
                return i
        raise ValueError(f"no item with value {value!r}")

    def item(self, value: str) -> DropdownItem:
        """A copy of the item with ``value`` (change it with the ``set_item_*`` methods)."""
        i = self._items[self._index_of(value)]
        return DropdownItem(i.text, i.value, i.disabled, i.hidden, i.tooltip)

    def set_items(self, items, value: str | None = None) -> None:
        """Replace the items of the dropdown in place: the widget, its focus and its place in a
        layout stay. The chosen value stays when an item has it still (or ``value`` chooses
        one); otherwise nothing is chosen and ``changed("")`` is emitted. An open menu is laid out
        again. The list may be empty."""
        before, new = self.value(), [_as_item(i) for i in items]
        if value is None and new == self._items:
            return              # (they are copies, so a changed item of the caller is another one)
        self._items = new
        self._index = -1
        keep = value if value is not None else before
        for i, item in enumerate(self._items):
            if keep and item.value == keep:
                self._index = i
        if value is not None and self._index < 0:
            raise ValueError(f"no item with value {value!r}")
        self._items_changed()
        if self.value() != before:
            self.changed.emit(self.value())

    def set_item_disabled(self, value: str, disabled: bool = True,
                          tooltip: str | None = None) -> None:
        """Make an item `.disabled.item` (or enable it again). ``tooltip`` sets the text that
        says why; None leaves it as it is."""
        item = self._items[self._index_of(value)]
        item.disabled = bool(disabled)
        if tooltip is not None:
            item.tooltip = tooltip
        self._items_changed()

    def set_item_hidden(self, value: str, hidden: bool = True) -> None:
        """Take an item out of the menu (or put it back). A hidden item that is chosen stays
        chosen and shows its text."""
        self._items[self._index_of(value)].hidden = bool(hidden)
        self._items_changed()

    def set_item_tooltip(self, value: str, tooltip: str) -> None:
        self._items[self._index_of(value)].tooltip = tooltip or ""

    def _items_changed(self) -> None:
        self.updateGeometry()
        self.update()
        if self._panel is not None:
            if self._open:
                self._layout_menu()
                self._scroll = min(self._scroll, self.max_scroll())
                self._place_panel()
            self._panel.hover = -1
            self._panel.update()

    def _choose(self, i: int) -> None:
        if i == self._index:
            return
        self._index = i
        self.update()
        if self._open:
            self._reveal(i)
        if self._panel is not None:
            self._panel.update()
        self.changed.emit(self.value())

    # -- clearable (`.ui.clearable.dropdown`) ---------------------------------------
    def clear(self) -> None:
        """Empty the box, as the module's `clear` does: nothing is chosen (the placeholder shows
        again), the typed text of a search box goes, and ``changed("")`` is emitted when there
        was a value."""
        self._clear_search()
        self._choose(-1)
        self._set_clear_hover(False)

    def set_clearable(self, clearable: bool = True) -> None:
        self.clearable = bool(clearable)
        self._place_editor()
        self.updateGeometry()
        self.update()

    def has_clear(self) -> bool:
        """Whether the clear icon shows: a clearable box with a value, that is not disabled
        (`input[value=""] ~ .remove.icon` and `.disabled.dropdown > .remove.icon` hide it)."""
        return self.clearable and self._index >= 0 and self.isEnabled()

    def clear_rect(self) -> QRectF:
        """The clear icon's border box (22 px square): 3em of its 12 px font from the right
        padding edge, with the margin that offsets its padding, so it sits at the top edge."""
        fpx = _len("dropdownIconSize")
        b = self.box_rect()
        pad, hit = _len("selectionIconPadding", fpx), _len("selectionIconHitbox", fpx)
        side = 2 * pad
        right = b.right() - ROOT_BORDER_WIDTH - length(EXTRA_TOKENS["clearRight"], fpx) + hit
        return QRectF(right - side, b.top() + ROOT_BORDER_WIDTH, side, side)

    def _set_clear_hover(self, hover: bool) -> None:
        if hover != self._clear_hover:
            self._clear_hover = hover
            self._clear.retarget(float(EXTRA_TOKENS["clearHoverOpacity" if hover
                                                     else "clearOpacity"]))

    def set_error(self, error: bool = True) -> None:
        """The `error` class: the fill, the border and the text are the error colours."""
        if bool(error) == self.error:
            return
        self.error = bool(error)
        self._restyle()

    # -- search (`.ui.search.selection.dropdown`) ---------------------------------------
    def _make_editor(self) -> None:
        """The editor over the text area: frameless, transparent, with a stylesheet of its own
        (see ``_editor``), and the focus proxy of the box."""
        edit = LineEditor(self)
        edit.setFrame(False)
        edit.setFont(font(_len("emSize"), 400))
        text = colour(EXTRA_TOKENS["searchEditorColor"])
        _neutralise(edit, (text, text), (text, text))   # (the box paints the placeholder)
        pal = edit.palette()
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive,
                      QPalette.ColorGroup.Disabled):
            pal.setColor(group, QPalette.ColorRole.Text, text)
            pal.setColor(group, QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
            pal.setColor(group, QPalette.ColorRole.Window, QColor(0, 0, 0, 0))
        edit.setPalette(pal)
        edit.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.setFocusProxy(edit)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        edit.installEventFilter(self)
        edit.textEdited.connect(self._typed)
        self._edit = edit
        self._place_editor()

    def _place_editor(self) -> None:
        """Put the editor on the text area, as wide as the box less the icon's distance. A
        QLineEdit keeps a 2 px horizontal and 1 px vertical inner margin: the editor is that
        much bigger, so the text starts where the box's text does."""
        if self._edit is None:
            return
        b, tr = self.box_rect(), self.text_rect()
        right = b.right() - ROOT_BORDER_WIDTH - _len("selectionIconDistance")
        if self.has_clear():                # the clear icon's box is not the editor's
            right = min(right, self.clear_rect().left())
        h = length(EXTRA_TOKENS["editorLineHeight"])
        self._edit.setGeometry(round(tr.left()) - 2, round(tr.center().y() - h / 2),
                               round(right - tr.left()) + 4, round(h) + 2)

    def search_text(self) -> str:
        """The text the user has typed (search), or ''."""
        return self._edit.text() if self._edit is not None else ""

    def is_typing(self) -> bool:
        return bool(self.search_text())

    def _typed(self, text: str) -> None:
        """The user edited the text: filter the items, highlight the first row, open the menu."""
        self._filter = text
        self._hl = 0 if self._rows() else -1
        if not self._open:
            self.open()
        else:
            self._refresh_menu()
        self.update()

    def _refresh_menu(self) -> None:
        """The rows changed while the menu is open: lay it out again from the top."""
        if self._panel is None or not self._open:
            return
        self._layout_menu()
        self._scroll = 0.0
        self._place_panel()
        self._panel.hover = -1
        self._panel.update()

    def _clear_search(self) -> None:
        if self._edit is None:
            return
        self._filter = ""
        self._hl = -1
        self._edit.blockSignals(True)
        self._edit.clear()
        self._edit.blockSignals(False)
        self.update()

    def add_item(self, text: str, value: str | None = None) -> int:
        """Append an item (a typed text that matches no item becomes one) and return its index;
        an item with that text already (any case) is not added twice."""
        for i, item in enumerate(self._items):
            if item.text.lower() == text.lower():
                return i
        self._items.append(DropdownItem(text, text if value is None else value))
        self._items_changed()
        return len(self._items) - 1

    def _move_highlight(self, step: int) -> None:
        """Up and Down in a search dropdown: highlight the next row that can be chosen and
        choose it, as the module's `selectOnKeydown` does; the typed text goes."""
        rows = self._rows()
        row = self._hl + step
        while 0 <= row < len(rows) and self._row_item(rows[row]).disabled:
            row += step
        if not 0 <= row < len(rows):
            return
        self._hl = row
        self._reveal_row(row)
        if rows[row] != ADDITION:
            let_go_after_event(self)
            self._choose(rows[row])
            self._edit.blockSignals(True)
            self._edit.clear()
            self._edit.blockSignals(False)
        if self._panel is not None:
            self._panel.update()
        self.update()

    def _reveal_row(self, row: int) -> None:
        h = item_height(self.scrolling)
        y = row * h
        if y < self._scroll:
            self.set_scroll(y)
        elif y + h > self._scroll + self.viewport_height():
            self.set_scroll(y + h - self.viewport_height())

    def _commit_row(self, idx: int) -> None:
        """Choose a row of the menu: an item, or the typed text as a new item."""
        if idx == ADDITION:
            idx = self.add_item(self._filter.strip())
        self._choose(idx)

    def _editor_event(self, event) -> bool:
        """The keys, the clicks and the focus of the editor (a filter on it)."""
        kind = event.type()
        if kind == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down:
                if not self._open:
                    self.open()
                else:
                    self._move_highlight(1)
                return True
            if key == Qt.Key.Key_Up:
                if self._open:
                    self._move_highlight(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                rows = self._rows()
                if self._open and 0 <= self._hl < len(rows):
                    let_go_after_event(self)
                    self._item_clicked(rows[self._hl])
                return True
            if key == Qt.Key.Key_Escape and self._open:
                self.close_menu(keep_text=self.allow_additions)
                return True
        elif kind == QEvent.Type.MouseButtonPress and not self._open \
                and event.button() == Qt.MouseButton.LeftButton:
            self.open()
        elif kind == QEvent.Type.FocusIn:
            self._restyle()
        elif kind == QEvent.Type.FocusOut:
            if event.reason() not in (Qt.FocusReason.ActiveWindowFocusReason,
                                      Qt.FocusReason.PopupFocusReason):
                self._leave_search()
            self._restyle()
        return False

    def _leave_search(self) -> None:
        """The box lost the focus and the menu closes. A search dropdown clears the typed text,
        as Fomantic does; one with ``allow_additions`` keeps it in the box (measured in Chromium:
        the text stays, the value does not change). With ``add_on_blur`` (not in Fomantic) the
        typed text is the value instead: the item that has it, or a new item."""
        typed = self.search_text().strip()
        if typed and self.add_on_blur and self.allow_additions:
            let_go_after_event(self)
            self._choose(self.add_item(typed))
            self._clear_search()
        elif not self.allow_additions:
            self._clear_search()
        self.close_menu(keep_text=True)

    # -- state --------------------------------------------------------------------
    def is_open(self) -> bool:
        return self._open

    def _root_style(self) -> RootStyle:
        return resolve_root(self._open, self.hasFocus(), self._hovered,
                            not self.isEnabled(), self._index >= 0, self.error, self._upward,
                            self.search and self.hasFocus())

    def style_now(self) -> RootStyle:
        return self._root_style()

    def state(self) -> str:
        if not self.isEnabled():
            return "disabled"
        if not self._open and self._panel is not None and self._panel.isVisible():
            return "closing"  # the menu is sliding out
        if self._open:
            hov = self._panel.hover if self._panel is not None else -1
            if hov >= 0:
                return f"open-item-hover-{hov + 1}"
            return "open-focus" if self.hasFocus() else "open"
        if self.hasFocus():
            return "focus"
        return "hover" if self._hovered else "default"

    def underMouse(self) -> bool:  # noqa: N802 - the menu is part of the dropdown (DOM child)
        panel_under = self._panel is not None and self._panel.isVisible() \
            and self._panel.underMouse()
        return super().underMouse() or panel_under

    def tracks(self) -> list[Track]:
        return [self._shadow, self._icon, self._clear, self._slide]

    def _restyle(self) -> None:
        s = self._root_style()
        self._shadow.retarget(1.0 if s.shadow else 0.0)
        self._icon.retarget(s.icon_opacity)
        self.update()
        if self._panel is not None:
            self._panel.update()

    # -- open / close ------------------------------------------------------------
    def open(self) -> None:
        if self._open or not self.isEnabled():
            return
        self._open = True
        self._ensure_panel()
        self._layout_menu()
        self._scroll = 0.0
        if self.search:     # the chosen item, else the first row, is the highlighted one
            rows = self._rows()
            self._hl = rows.index(self._index) if self._index in rows else (0 if rows else -1)
        if self._index >= 0:
            self._reveal(self._index, top=True)     # the module scrolls the chosen item to the top
        self._place_panel()
        self._panel.show()
        self._panel.raise_()
        self._slide.retarget(1.0)
        self._restyle()
        QApplication.instance().installEventFilter(self)

    def close_menu(self, keep_text: bool = False) -> None:
        """Close the menu. A search dropdown clears the typed text, unless ``keep_text``."""
        if not self._open:
            return
        self._open = False
        QApplication.instance().removeEventFilter(self)
        if not keep_text:
            self._clear_search()
        self._slide.retarget(0.0)
        if self._panel is not None:
            self._panel.hover = -1
        self._restyle()

    def toggle(self) -> None:
        self.close_menu() if self._open else self.open()

    def _slide_changed(self) -> None:
        if self._panel is not None:
            self._panel.update()

    def _slide_finished(self) -> None:
        if not self._open and self._panel is not None:
            self._panel.hide()
            self._menu_h = None

    def _ensure_panel(self) -> None:
        if self._panel is None or self._panel.parentWidget() is not self.window():
            if self._panel is not None:
                self._panel.deleteLater()
            self._panel = _Panel(self)

    # -- the menu's size, its side and its scrolling -----------------------------------
    def _max_height(self) -> float | None:
        """The tallest the menu may be: ``max_menu_height``, else with ``scrolling`` Fomantic's
        `max-height` of the window's width tier; None for a menu as tall as its items."""
        if self.max_menu_height is not None:
            return float(self.max_menu_height)
        if not (self.scrolling or self.search):     # `.ui.search.dropdown:not(.unlimited) .menu`
            return None
        w = self._viewport_width()
        tier = ("Wide" if w >= 1920 else "Computer" if w >= 992 else "Tablet" if w >= 768
                else "Mobile")
        return length(EXTRA_TOKENS[f"menuMaxHeight{tier}"])

    def _viewport_width(self) -> float:
        """The width that picks the tier of `max-height`. Fomantic's media queries read the
        viewport, which a desktop program does not have: this is ``viewport_width`` if it was
        given, else the width of the screen the widget is on (a page fills its browser, and the
        browser the screen), else the window's. A dialog narrower than the screen does not
        change the tier."""
        if self.viewport_width is not None:
            return float(self.viewport_width)
        screen = self.screen()
        return float(screen.geometry().width()) if screen is not None else float(self.window().width())

    def set_viewport_width(self, width: float | None) -> None:
        """Pick the tier of the menu's maximum height for ``width`` px (None: the screen's)."""
        self.viewport_width = width
        if self._open:
            self._layout_menu()
            self._place_panel()
            if self._panel is not None:
                self._panel.update()

    def _natural_menu_height(self) -> float:
        if self._shows_message():       # one `.message` line of the padding of an item
            h = 2 * _len("selectionItemVerticalPadding") + _len("itemLineHeight") \
                + _len("menuBorderWidth")
        else:
            h = menu_height(self.visible_count(), self.scrolling)
        cap = self._max_height()
        return h if cap is None else min(h, cap)

    def _layout_menu(self) -> None:
        """Choose the side and the height of the menu for this open: below the box, unless it
        does not fit there and fits above (or has more room above); never taller than the room
        on the chosen side, so that it stays inside the window."""
        h = self._natural_menu_height()
        win, b = self.window(), self.box_rect()
        top = self.mapTo(win, b.topLeft().toPoint()).y()
        below = win.height() - (top + b.height() - ROOT_BORDER_WIDTH)
        above = top + ROOT_BORDER_WIDTH
        if self.direction == "upward":
            up = True
        elif self.direction == "downward":
            up = False
        else:
            up = h > below and (h <= above or above > below)
        least = item_height(self.scrolling) + _len("menuBorderWidth")
        if (above if up else below) < least <= (below if up else above):
            up = not up                       # an explicit side with no room at all: the other one
        room = above if up else below
        self._upward = up
        self._menu_h = min(h, max(room, least))

    def is_upward(self) -> bool:
        """Whether the open menu is above the box."""
        return self._upward

    def menu_box(self) -> QRectF:
        """The menu's border box in this widget's coordinates."""
        b = self.box_rect()
        h = self._menu_h if self._menu_h is not None else self._natural_menu_height()
        inset = length(EXTRA_TOKENS["scrollingMenuInset"]) if self.scrolling else 0.0
        y = b.top() + ROOT_BORDER_WIDTH - h if self._upward else b.bottom() - ROOT_BORDER_WIDTH
        return QRectF(b.x(), y, b.width() - inset, h)

    def viewport_height(self) -> float:
        """The height of the menu that shows items: the menu less its one vertical border."""
        return self.menu_box().height() - _len("menuBorderWidth")

    def content_height(self) -> float:
        return self.visible_count() * item_height(self.scrolling)

    def max_scroll(self) -> float:
        return max(0.0, self.content_height() - self.viewport_height())

    def scroll_offset(self) -> float:
        return self._scroll

    def has_scrollbar(self) -> bool:
        return self.max_scroll() > 0.5

    def scrollbar_width(self) -> float:
        """The width of the classic scroll bar the items make room for (0 when there is none)."""
        return length(EXTRA_TOKENS["scrollbarWidth"]) if self.has_scrollbar() else 0.0

    def set_scroll(self, offset: float) -> None:
        """Scroll the items to ``offset`` px from the top (clamped)."""
        offset = min(max(float(offset), 0.0), self.max_scroll())
        if offset != self._scroll:
            self._scroll = offset
            if self._panel is not None:
                self._panel.update()

    def _reveal(self, i: int, top: bool = False) -> None:
        """Scroll item ``i`` into view: to the top of the menu (``top``, as the module does when
        it opens), else by the least that shows it."""
        rows = self._rows()
        if i not in rows:
            return
        h = item_height(self.scrolling)
        y = rows.index(i) * h
        if top:
            self.set_scroll(y)
        elif y < self._scroll:
            self.set_scroll(y)
        elif y + h > self._scroll + self.viewport_height():
            self.set_scroll(y + h - self.viewport_height())

    def _place_panel(self) -> None:
        if self._panel is None:
            return
        m, o = self.menu_box(), float(PAINT_OUTSET)
        top_left = self.mapTo(self.window(), m.topLeft().toPoint())
        self._panel.setGeometry(top_left.x() - PAINT_OUTSET, top_left.y() - PAINT_OUTSET,
                                round(m.width() + 2 * o), round(m.height() + 2 * o))

    def item_rect(self, i: int) -> QRectF:
        """Item i's border box in this widget's coordinates (an empty rectangle when the item
        is hidden), at the scroll position now."""
        rows = self._rows()
        if i not in rows:
            return QRectF()
        m, h = self.menu_box(), item_height(self.scrolling)
        mb = resolve_menu(self._open, self.hasFocus(), self.error, self._upward).border
        return QRectF(m.x() + mb[3], m.y() + mb[0] + rows.index(i) * h - self._scroll,
                      m.width() - mb[1] - mb[3] - self.scrollbar_width(), h)

    # -- events -------------------------------------------------------------------
    @while_alive
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        """A press outside the dropdown closes it and blurs, as the module's
        document click handler does. The editor of a search dropdown is filtered too."""
        if obj is self._edit and self._edit is not None:
            return self._editor_event(event)
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            inside = (obj is self or self.isAncestorOf(obj) or obj is self._panel
                      or (self._panel is not None and self._panel.isAncestorOf(obj)))
            if not inside and self._open:
                if self.search:
                    self._leave_search()
                else:
                    self.close_menu()
                self.clearFocus()
        return False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self._restyle()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._set_clear_hover(False)
        self._restyle()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._set_clear_hover(self.has_clear() and self.clear_rect().contains(event.position()))
        super().mouseMoveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._restyle()

    @while_alive
    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        # The module ignores a blur caused by the page losing focus.
        if event.reason() not in (Qt.FocusReason.ActiveWindowFocusReason,
                                  Qt.FocusReason.PopupFocusReason):
            self.close_menu()
        self._restyle()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            if not self.isEnabled():
                self.close_menu()
            self._restyle()

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if self._open:
            self._place_panel()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_editor()
        if self._open:
            self._place_panel()

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self.close_menu()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.has_clear() \
                and self.clear_rect().contains(QPointF(event.position())):
            self.clear()                # `clearIcon.click`: it empties, it does not open or close
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self.box_rect().contains(
                QPointF(event.position())):
            self.clicked.emit()
            self.toggle()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _clicked_inside(self) -> None:
        self.clicked.emit()

    def _item_clicked(self, i: int) -> None:
        self._commit_row(i)
        self.close_menu()
        self.clearFocus()  # the module blurs the active element on an item click

    def _step(self, direction: int) -> int:
        """The index of the next item in ``direction`` that the keys can reach (not disabled,
        not hidden), or -1 when there is none."""
        rows = [i for i in self._rows() if i != ADDITION and not self._items[i].disabled]
        if direction > 0:
            after = [i for i in rows if i > self._index]
            return after[0] if after else -1
        if self._index < 0:                 # the module's Up with nothing chosen: the first item
            return rows[0] if rows else -1
        before = [i for i in rows if i < self._index]
        return before[-1] if before else -1

    def _type_ahead(self, letter: str) -> bool:
        """The module's `selectedLetter`: the next item when the chosen one starts with the
        letter and the one after it does too, else the first item that starts with it."""
        letter = letter.lower()
        rows = [i for i in self._rows() if i != ADDITION and not self._items[i].disabled]

        def starts(i: int) -> bool:
            return self._items[i].text[:1].lower() == letter

        target = -1
        if self._index in rows and starts(self._index):
            pos = rows.index(self._index)
            if pos + 1 < len(rows) and starts(rows[pos + 1]):
                target = rows[pos + 1]
        if target < 0:
            target = next((i for i in rows if starts(i)), -1)
        if target < 0:
            return False
        self._choose(target)
        return True

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key.Key_Down:
            if not self._open:
                self.open()
            else:
                nxt = self._step(1)
                if nxt >= 0:
                    self._choose(nxt)
            event.accept()
        elif key == Qt.Key.Key_Up and self._open:
            nxt = self._step(-1)
            if nxt >= 0:
                self._choose(nxt)
            event.accept()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._open:
            if self._index >= 0:
                self._item_clicked(self._index)
            event.accept()
        elif key == Qt.Key.Key_Escape and self._open:
            self.close_menu()
            event.accept()
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space,
                     Qt.Key.Key_Escape):
            event.accept()  # closed: the module prevents the default and does nothing
        elif (len(event.text()) == 1 and event.text().isprintable() and not event.text().isspace()
              and not event.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                           | Qt.KeyboardModifier.AltModifier
                                           | Qt.KeyboardModifier.MetaModifier)):
            if self._type_ahead(event.text()):      # type-ahead, open or closed
                event.accept()
            else:
                super().keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    # -- the label of a labeled input ---------------------------------------------
    def has_label(self) -> bool:
        return bool(self.label_text) or self.label_icon is not None

    def _label_style(self) -> Box | None:
        """The `.ui.label` of the labeled input (the box and colours `Input` uses)."""
        if not self.has_label():
            return None
        return _input.resolve(label=True, label_side=self.label_side).label

    def label_width(self) -> float:
        """The label's border box width: its padding and its content (the text, or the icon)."""
        if not self.has_label():
            return 0.0
        # (lengths only: a layout asks many times)
        b = shared_style(_input.resolve, (_input.TOKENS, _input._label.TOKENS, _input._form.TOKENS),
                         label=True, label_side=self.label_side).label
        if self.label_icon is not None:
            content = _icon.advance_em(self.label_icon, 1.0) * b.font_px
        else:
            content = text_width(self.label_text, b.font_px, b.font_weight)
        return float(round(b.padding[3] + content + b.padding[1]))

    def _label_changed(self) -> None:
        """The label's width changed: the widget's hint, the editor and an open menu follow."""
        self.updateGeometry()
        self._place_editor()
        if self._open:
            self._place_panel()
        self.update()

    def set_label(self, text: str | None) -> None:
        """Set (or, with None or '', remove) the label's text; it replaces an icon label."""
        text = text or None
        if text == self.label_text and self.label_icon is None:
            return
        self.label_text, self.label_icon = text, None
        self._label_changed()

    def set_label_icon(self, name: str | None) -> None:
        """Set (or, with None, remove) the label's icon (a Fomantic name); it replaces the text.
        A wrong name raises ``ValueError`` and changes nothing."""
        if name is not None:
            _icon.require(name)
        if name == self.label_icon and not self.label_text:
            return
        self.label_icon, self.label_text = name, None
        self._label_changed()

    def label_rect(self) -> QRectF | None:
        """The label's border box in this widget's coordinates: as tall as the box."""
        if not self.has_label():
            return None
        full, w = super().box_rect(), self.label_width()
        x = full.left() if self.label_side == "left" else full.right() - w
        return QRectF(x, full.top(), w, full.height())

    def box_rect(self) -> QRectF:
        """The dropdown's border box: what the label leaves over."""
        full, w = super().box_rect(), self.label_width()
        if self.label_side == "left":
            return QRectF(full.left() + w, full.top(), full.width() - w, full.height())
        return QRectF(full.left(), full.top(), full.width() - w, full.height())

    def _paint_label(self, p: QPainter) -> None:
        b, lr = self._label_style(), self.label_rect()
        if b is None:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        paint_box(p, snap(lr), b)
        if self.label_icon is not None:
            size = round(b.font_px)
            img = _icon.render(self.label_icon, size, b.color)
            p.drawImage(QPointF(round(lr.center().x() - size / 2),
                                round(lr.center().y() - size / 2)), img)
        else:
            y = baseline(lr.top() + b.padding[0], b.font_px, b.font_px, b.font_weight)
            p.setFont(font(b.font_px, b.font_weight))
            p.setPen(b.color)
            draw_text(p, QPointF(lr.left() + b.padding[3], y), self.label_text)

    # -- geometry -----------------------------------------------------------------
    def box_size(self) -> tuple[float, float]:
        tw = text_width(self.text(), _len("emSize"), 400)
        if self.clearable and self._index >= 0:     # `.ui.clearable.dropdown .text:not(.default)`
            tw += length(EXTRA_TOKENS["clearTextMargin"])
        return root_width(tw), root_height()

    def sizeHint(self) -> QSize:  # noqa: N802
        w, h = self.box_size()
        m = self.margins
        return QSize(round(w + self.label_width() + m[1] + m[3]), round(h + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def text_rect(self) -> QRectF:
        b = self.box_rect()
        t, _, _, left = root_padding()
        tw = text_width(self.text(), _len("emSize"), 400)
        shift = length(EXTRA_TOKENS["searchTextOffset"]) if self.search else 0.0   # `.text { left: 1px }`
        return QRectF(b.x() + ROOT_BORDER_WIDTH + left + shift, b.y() + ROOT_BORDER_WIDTH + t, tw,
                      line_height())

    def clear_ink_rect(self) -> QRectF:
        """Where the clear glyph's ink is (8.25 px square), as in Chromium."""
        r, ink = self.clear_rect(), length(EXTRA_TOKENS["clearInkSize"])
        return QRectF(r.x() + length(EXTRA_TOKENS["clearInkLeft"]),
                      r.y() + length(EXTRA_TOKENS["clearInkTop"]), ink, ink)

    def icon_rects(self) -> tuple[QRectF, QRectF, float]:
        return icon_geometry(self.box_rect())

    def caret_box(self) -> QRectF:
        """The 1 em box of the caret glyph (`.dropdown.icon`, Fomantic's Dropdown font), the
        box ``button.caret_polygon`` draws the solid triangle in. The icon element's content box
        is the glyph's 7 px advance: the 12 px em box is centred on it across, and its top is
        0.9 px under the content box's top (measured in Chromium at 8x: the ink spans 6.9 px
        from the content box's left edge, and 5.1 to 9.0 px under its top)."""
        _, inner, ipx = self.icon_rects()
        return QRectF(inner.center().x() - ipx / 2, inner.y() + length(EXTRA_TOKENS["caretTop"]),
                      ipx, ipx)

    def part_rect(self, part: str) -> QRectF:
        if part == "root":
            return self.box_rect()
        if part == "menu":
            return self.menu_box()
        if part.startswith("item"):
            return self.item_rect(int(part[4:]) - 1)
        if part == "text":
            return self.text_rect()
        if part == "icon":
            return self.icon_rects()[0]
        raise KeyError(part)

    # -- painting -----------------------------------------------------------------
    def current_shadows(self) -> list[Shadow]:
        """The raised shadow mixed with `none` by the box-shadow transition."""
        t = max(min(self._shadow.value, 1.0), 0.0)
        if t <= 0.0:
            return []
        full = (_shadow_of(EXTRA_TOKENS["upwardRootHoverShadow" if self._hovered
                                        else "upwardRootShadow"])
                if self._upward else _shadow("selectionVisibleBoxShadow"))
        c = QColor(full.colour)
        c.setAlphaF(full.colour.alphaF() * t)
        return [Shadow(full.x * t, full.y * t, full.blur * t, full.spread * t, c)]

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        s = self._root_style()
        if self.has_label():        # `.ui.disabled.dropdown` dims the box, not the label next to it
            lp = open_painter(self)
            self._paint_label(lp)
            lp.end()
        if s.opacity >= 1.0:
            p = open_painter(self)
            self._paint(p, s)
            p.end()
            return
        # CSS opacity composites the whole box (and its text and icon) as one group.
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = open_painter(layer)
        self._paint(lp, s)
        lp.end()
        p = open_painter(self)
        p.setOpacity(s.opacity)
        p.drawImage(0, 0, layer)
        p.end()

    def _paint(self, p: QPainter, s: RootStyle) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        box = self.root_box(s)
        rect = self.box_rect()
        paint_box(p, snap(rect), box)
        fpx = _len("emSize")
        tr = self.text_rect()
        y = baseline(tr.y(), line_height(), fpx, s.text_weight)
        p.setFont(font(fpx, s.text_weight))
        p.setPen(s.text_color)
        if not self.is_typing():                    # `.text.filtered` is hidden while the user types
            draw_text(p, QPointF(tr.x(), y), self.text())
        p.save()
        p.setOpacity(p.opacity() * self._icon.value)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(s.icon_color or _c("selectionTextColor"))
        p.drawPolygon(caret_polygon(self.caret_box()))
        p.restore()
        if self.has_clear():
            # Fomantic's `remove` glyph (Font Awesome's heavy x): two flat-ended bars across the
            # ink square. (Phosphor's `x` is a thin stroke: its ink is a third of the weight.)
            ink = self.clear_ink_rect()
            w = length(EXTRA_TOKENS["clearStroke"])
            k = w * 0.35355339         # the flat end of a 45 degree bar reaches w / (2 sqrt 2) sideways
            p.save()
            p.setOpacity(p.opacity() * self._clear.value)
            pen = QPen(s.icon_color or _c("selectionTextColor"), w, Qt.PenStyle.SolidLine,
                       Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.drawLine(QPointF(ink.left() + k, ink.top() + k), QPointF(ink.right() - k, ink.bottom() - k))
            p.drawLine(QPointF(ink.right() - k, ink.top() + k), QPointF(ink.left() + k, ink.bottom() - k))
            p.restore()

    def root_box(self, s: RootStyle | None = None) -> Box:
        s = s or self._root_style()
        pad = root_padding()
        box = Box(background=s.background or _c("selectionBackground"),
                  color=_c("selectionTextColor"), padding=pad, border_width=(ROOT_BORDER_WIDTH,) * 4,
                  border_color=s.border_color, radius=s.radius,
                  shadows=self.current_shadows(), font_px=_len("emSize"), font_weight=400)
        if self.has_label():
            # `.ui.labeled.input .label:first-child + .dropdown` and `.ui[class*="right labeled"]
            # .input > .dropdown:not(:last-child)`: the side at the label has square corners and a
            # transparent border, whatever the state (open, focus, hover, error)
            tl, tr, br, bl = s.radius
            if self.label_side == "left":
                box.radius = (0.0, tr, br, 0.0)
                box.side_colors = (s.border_color, s.border_color, s.border_color, CLEAR)
            else:
                box.radius = (tl, 0.0, 0.0, bl)
                box.side_colors = (s.border_color, CLEAR, s.border_color, s.border_color)
        return box


# -- what the harness reads ------------------------------------------------------

def declared_transitions(widget: Dropdown) -> list[dict]:
    """Per part, timing read back from the live animation where one exists."""
    live = {("root", "box-shadow"): widget._shadow, ("icon", "opacity"): widget._icon}
    out = []
    for part, specs in TRANSITIONS.items():
        for spec in specs:
            track = live.get((part, spec["property"]))
            if track is not None:
                curve = track.anim.easingCurve()
                duration = float(track.anim.duration())
            else:
                curve = easing_curve(T.get(spec["easing"], spec["easing"]))
                duration = float(round(ms(T.get(spec["duration"], spec["duration"]))))
            d = {"property": spec["property"], "duration_ms": duration,
                 "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                 "bezier": bezier_of(curve)}
            if part != "root":
                d["part"] = part
            out.append(d)
    return out


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Dropdown) -> dict:
    """Root style, text / icon / menu / item parts and the border box."""
    s = widget.style_now()
    names = ("Top", "Right", "Bottom", "Left")
    box = widget.root_box(s)
    root = {**box.css(), "minHeight": fmt_px(_len("selectionMinHeight")),
            "opacity": f"{s.opacity:g}",
            "borderTopRightRadius": fmt_px(s.radius[1]),
            "borderBottomRightRadius": fmt_px(s.radius[2]),
            "borderBottomLeftRadius": fmt_px(s.radius[3]), "boxShadow": ", ".join(
                sh.css() for sh in widget.current_shadows()) or "none"}
    for side in names:
        root[f"border{side}Width"] = fmt_px(ROOT_BORDER_WIDTH)
        root[f"border{side}Color"] = css_colour(s.border_color)
    parts = {"text": {"rect": _rect(widget.text_rect()), "style": plain_part({
        "color": css_colour(s.text_color), "fontWeight": str(s.text_weight),
        "fontSize": fmt_px(_len("emSize"))})}}
    outer, _, _ = widget.icon_rects()
    pad = _len("selectionIconPadding", _len("dropdownIconSize"))
    parts["icon"] = {"rect": _rect(outer), "style": plain_part({
        "color": css_colour(s.icon_color or _c("selectionTextColor")),
        "opacity": f"{widget._icon.value:g}",
        **{f"padding{n}": fmt_px(pad) for n in names}})}
    panel = widget._panel
    if panel is not None and panel.isVisible():
        m = resolve_menu(widget.is_open(), widget.hasFocus(), widget.error, widget._upward)
        slide = widget._slide.value
        mstyle = {
            "color": css_colour(_c("selectionTextColor")),
            "backgroundColor": css_colour(m.background), "backgroundImage": "none",
            "borderTopWidth": fmt_px(m.border[0]), "borderTopColor": css_colour(m.border_color),
            "borderRightWidth": fmt_px(m.border[1]), "borderBottomWidth": fmt_px(m.border[2]),
            "borderLeftWidth": fmt_px(m.border[3]),
            "borderRightColor": css_colour(m.border_color),
            "borderBottomColor": css_colour(m.border_color),
            "borderLeftColor": css_colour(m.border_color),
            "borderTopLeftRadius": fmt_px(m.radius[0]), "borderTopRightRadius": fmt_px(m.radius[1]),
            "borderBottomRightRadius": fmt_px(m.radius[2]),
            "borderBottomLeftRadius": fmt_px(m.radius[3]),
            "boxShadow": m.shadow.css(), "opacity": f"{slide:g}" if slide < 1 else "1",
            "transform": (f"matrix(1, 0, 0, {slide:g}, 0, 0)" if slide < 1 else "none"),
        }
        parts["menu"] = {"rect": _rect(widget.menu_box()), "style": mstyle}
        for row, i in enumerate(widget._rows()):
            st = resolve_item(widget.chosen_index() == i, panel.hover == row, widget.error,
                              widget._row_item(i).disabled, widget.scrolling,
                              widget.search and widget._hl == row)
            parts[f"i{row + 1}"] = {"rect": _rect(widget.item_rect(i)), "style": plain_part({
                "color": css_colour(st.color), "backgroundColor": css_colour(st.background),
                "borderTopWidth": fmt_px(ITEM_BORDER_WIDTH),
                "borderTopColor": css_colour(st.border_top), "fontWeight": str(st.weight),
                **{f"padding{n}": fmt_px(v) for n, v in zip(names, st.padding)}})}
    if widget.has_clear():
        parts["clear"] = {"rect": _rect(widget.clear_rect()), "style": plain_part({
            "opacity": f"{widget._clear.value:g}", "color": css_colour(
                s.icon_color or _c("selectionTextColor"))})}
    if widget.has_label():
        lb = widget._label_style()
        parts["label"] = {"rect": _rect(widget.label_rect()), "style": plain_part({
            "color": css_colour(lb.color), "backgroundColor": css_colour(lb.background),
            "fontWeight": str(lb.font_weight), "fontSize": fmt_px(lb.font_px),
            **{f"padding{n}": fmt_px(v) for n, v in zip(names, lb.padding)}})}
    return {"style": root, "parts": parts, "box": _rect(widget.box_rect())}
