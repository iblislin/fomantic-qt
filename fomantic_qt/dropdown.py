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

Not ported: Page Up / Down, multiple, sub menus.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt import icon as _icon
from fomantic_qt._css import (px_unit, mark_px, Track, bezier_of, colour, css_colour,
                              easing_curve, fmt_px, ms)
from fomantic_qt._box import (Box, BoxWidget, Shadow, baseline, draw_text, font, paint_box,
                              plain_part, text_width)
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
}
mark_px(EXTRA_TOKENS, "scrollingMenuInset", "upwardMenuShadow", "upwardRootShadow",
        "upwardRootHoverShadow")

# Literals in dropdown.variables / dropdown.css / the Icons font that are not
# LESS variables of this scope.
DIRECTIONS = ("auto", "downward", "upward")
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


def _track(owner, part: str, prop: str, value, on_change) -> Track:
    """A `Track` built from the TRANSITIONS table row of ``part`` / ``prop``
    (a duration or easing names a token, or is a literal)."""
    spec = next(t for t in TRANSITIONS[part] if t["property"] == prop)
    return Track(owner, prop, value, ms(T.get(spec["duration"], spec["duration"])),
                 T.get(spec["easing"], spec["easing"]), on_change)


def _c(name: str) -> QColor:
    return colour(T[name])


def _w(name: str) -> int:
    return _WEIGHTS[T[name]]


def length(value: str, font_px: float | None = None) -> float:
    """'<n>px' / '<n>em' / '<n>rem' -> px; em at ``font_px`` (default: @emSize)."""
    base = root_px()
    fpx = base if font_px is None else font_px
    v = value.strip()
    for unit, factor in (("rem", base), ("em", fpx), ("px", px_unit(value))):
        if v.endswith(unit):  # LESS writes 0.28571429rem for 4 px: round the 8th digit away
            return round(float(v[:-len(unit)]) * factor, 4)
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
                 error: bool = False, upward: bool = False) -> RootStyle:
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
                 disabled: bool = False, scrolling: bool = False) -> ItemStyle:
    """`.ui.dropdown .menu > .item`: a chosen item is `.active.selected` (its
    `.selected` background wins over `:hover`, which comes earlier). A `.disabled.item` is faded
    to 0.45 and has `pointer-events: none`, so it never shows the hover. In an `error` dropdown
    the text is the error colour, the hover fill #fbe7e7 and the chosen fill #fdcfcf. The items of a
    `.scrolling` dropdown have no top border (`.ui.ui.ui.scrolling.dropdown .menu .item`)."""
    vp, hp = _len("selectionItemVerticalPadding"), _len("selectionItemHorizontalPadding")
    bg, fg, weight = CLEAR, _c("itemColor"), _w("itemFontWeight")
    if error:
        fg = colour(EXTRA_TOKENS["errorTextColor"])
    if chosen:
        bg, weight = _c("selectedBackground"), _w("activeItemFontWeight")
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
        return 0 <= row < len(rows) and not self.owner._items[rows[row]].disabled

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
        tip = own._items[rows[row]].tooltip if 0 <= row < len(rows) else ""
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
        for row, idx in enumerate(own._rows()):
            item = own._items[idx]
            r = snap(self.item_rect(row))
            if r.bottom() < self.viewport().top() or r.top() > self.viewport().bottom():
                continue
            s = resolve_item(own.chosen_index() == idx, self.hover == row, own.error,
                             item.disabled, own.scrolling)
            p.save()
            p.setOpacity(p.opacity() * s.opacity)
            p.fillRect(r, s.background)
            sep = 0.0 if own.scrolling else ITEM_BORDER_WIDTH
            if sep:
                self._paint_separator(p, r, s.border_top)
            y = baseline(r.y() + sep + s.padding[0], line_height(), fpx, s.weight)
            p.setFont(font(fpx, s.weight))
            p.setPen(s.color)
            draw_text(p, QPointF(r.x() + s.padding[3], y), item.text)
            p.restore()
        p.restore()
        if own.max_scroll() > 0:
            self._paint_scrollbar(p)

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

    def paintEvent(self, event) -> None:  # noqa: N802
        s = self.owner._slide.value
        if s <= 0.0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        if s >= 1.0:
            self.render_menu(p)
            p.end()
            return
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = QPainter(layer)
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

    changed = Signal(str)   # the chosen value, when it changes
    clicked = Signal()      # a click on the box or on a menu item

    def __init__(self, items, placeholder: str = "Choose", value: str | None = None,
                 parent: QWidget | None = None, *, error: bool = False,
                 scrolling: bool = False, max_menu_height: float | None = None,
                 direction: str = "auto"):
        super().__init__(parent)
        self._items = [_as_item(i) for i in items]
        if not self._items:
            raise ValueError("a dropdown needs at least one item")
        if direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {DIRECTIONS}, not {direction!r}")
        self.error = bool(error)
        self.scrolling = bool(scrolling)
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
        self._shadow = _track(self, "root", "box-shadow", 0.0, self.update)
        self._icon = _track(self, "icon", "opacity", s.icon_opacity, self.update)
        self._slide = Track(self, "slide", 0.0, SLIDE["duration_ms"], SLIDE["easing"],
                            self._slide_changed)
        self._slide.anim.finished.connect(self._slide_finished)
        if value is not None:
            self.set_value(value)

    # -- value ------------------------------------------------------------------
    def items(self) -> list[tuple[str, str]]:
        """(text, value) of every item, hidden ones included."""
        return [(i.text, i.value) for i in self._items]

    def count(self) -> int:
        return len(self._items)

    def _rows(self) -> list[int]:
        """The indexes of the items the menu shows, in order."""
        return [i for i, item in enumerate(self._items) if not item.hidden]

    def visible_count(self) -> int:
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
        before = self.value()
        self._items = [_as_item(i) for i in items]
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

    def set_error(self, error: bool = True) -> None:
        """The `error` class: the fill, the border and the text are the error colours."""
        if bool(error) == self.error:
            return
        self.error = bool(error)
        self._restyle()

    # -- state --------------------------------------------------------------------
    def is_open(self) -> bool:
        return self._open

    def _root_style(self) -> RootStyle:
        return resolve_root(self._open, self.hasFocus(), self._hovered,
                            not self.isEnabled(), self._index >= 0, self.error, self._upward)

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
        return [self._shadow, self._icon, self._slide]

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
        if self._index >= 0:
            self._reveal(self._index, top=True)     # the module scrolls the chosen item to the top
        self._place_panel()
        self._panel.show()
        self._panel.raise_()
        self._slide.retarget(1.0)
        self._restyle()
        QApplication.instance().installEventFilter(self)

    def close_menu(self) -> None:
        if not self._open:
            return
        self._open = False
        QApplication.instance().removeEventFilter(self)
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
        if not self.scrolling:
            return None
        w = self.window().width()
        tier = ("Wide" if w >= 1920 else "Computer" if w >= 992 else "Tablet" if w >= 768
                else "Mobile")
        return length(EXTRA_TOKENS[f"menuMaxHeight{tier}"])

    def _natural_menu_height(self) -> float:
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
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        """A press outside the dropdown closes it and blurs, as the module's
        document click handler does."""
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            inside = (obj is self or self.isAncestorOf(obj) or obj is self._panel
                      or (self._panel is not None and self._panel.isAncestorOf(obj)))
            if not inside and self._open:
                self.close_menu()
                self.clearFocus()
        return False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self._restyle()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._restyle()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._restyle()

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
        if self._open:
            self._place_panel()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self.close_menu()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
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
        self._choose(i)
        self.close_menu()
        self.clearFocus()  # the module blurs the active element on an item click

    def _step(self, direction: int) -> int:
        """The index of the next item in ``direction`` that the keys can reach (not disabled,
        not hidden), or -1 when there is none."""
        rows = [i for i in self._rows() if not self._items[i].disabled]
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
        rows = [i for i in self._rows() if not self._items[i].disabled]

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

    # -- geometry -----------------------------------------------------------------
    def box_size(self) -> tuple[float, float]:
        tw = text_width(self.text(), _len("emSize"), 400)
        return root_width(tw), root_height()

    def sizeHint(self) -> QSize:  # noqa: N802
        w, h = self.box_size()
        m = self.margins
        return QSize(round(w + m[1] + m[3]), round(h + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def text_rect(self) -> QRectF:
        b = self.box_rect()
        t, _, _, left = root_padding()
        tw = text_width(self.text(), _len("emSize"), 400)
        return QRectF(b.x() + ROOT_BORDER_WIDTH + left, b.y() + ROOT_BORDER_WIDTH + t, tw,
                      line_height())

    def icon_rects(self) -> tuple[QRectF, QRectF, float]:
        return icon_geometry(self.box_rect())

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

    def paintEvent(self, event) -> None:  # noqa: N802
        s = self._root_style()
        if s.opacity >= 1.0:
            p = QPainter(self)
            self._paint(p, s)
            p.end()
            return
        # CSS opacity composites the whole box (and its text and icon) as one group.
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = QPainter(layer)
        self._paint(lp, s)
        lp.end()
        p = QPainter(self)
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
        draw_text(p, QPointF(tr.x(), y), self.text())
        _, inner, ipx = self.icon_rects()
        size = round(ipx)
        img = _icon.render("dropdown", size, s.icon_color or _c("selectionTextColor"))
        p.save()
        p.setOpacity(p.opacity() * self._icon.value)
        p.drawImage(QPointF(inner.x() + (inner.width() - size) / 2,
                            inner.y() + (inner.height() - size) / 2), img)
        p.restore()

    def root_box(self, s: RootStyle | None = None) -> Box:
        s = s or self._root_style()
        pad = root_padding()
        return Box(background=s.background or _c("selectionBackground"),
                   color=_c("selectionTextColor"), padding=pad, border_width=(ROOT_BORDER_WIDTH,) * 4,
                   border_color=s.border_color, radius=s.radius,
                   shadows=self.current_shadows(), font_px=_len("emSize"), font_weight=400)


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
                              widget._items[i].disabled, widget.scrolling)
            parts[f"i{row + 1}"] = {"rect": _rect(widget.item_rect(i)), "style": plain_part({
                "color": css_colour(st.color), "backgroundColor": css_colour(st.background),
                "borderTopWidth": fmt_px(ITEM_BORDER_WIDTH),
                "borderTopColor": css_colour(st.border_top), "fontWeight": str(st.weight),
                **{f"padding{n}": fmt_px(v) for n, v in zip(names, st.padding)}})}
    return {"style": root, "parts": parts, "box": _rect(widget.box_rect())}
