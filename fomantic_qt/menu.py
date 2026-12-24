# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and menu.css (MIT);
# see NOTICE.
"""Fomantic `.ui.menu`: horizontal, vertical, tabular, vertical tabular and
secondary pointing menus whose items are text, or an icon and text.

In a vertical menu the icon is at the right end of the item (`.ui.vertical.menu .item > i.icon
{ float: right }`). ``icon_side="left"`` puts it before the text, with the margin menu.css gives an
icon there (`.item > .label + i.icon { float: none; margin: 0 0.5em 0 0 }`).

A vertical menu is 15rem wide. ``width=None`` is `ui fluid vertical menu` (the width its layout
gives), ``width="content"`` is `ui compact vertical menu` (the width of its widest item) and a number
is a width in px. The content width counts each item in the weight it has when it is active, which
CSS does not: the column keeps its width when another item becomes `.active`. A compact vertical
tabular menu has a divider over its last item in menu.css; ``width=None`` in a layout that aligns the
menu (``addWidget(menu, 0, Qt.AlignLeft)``) has the content width without it.

``ItemSpec(text, header=True)`` in a vertical menu is a `.header.item`: bold, never `.active`, and a
click on it reports nothing. A hidden item (``ItemSpec(text, hidden=True)``, ``set_item_hidden``) is
not in the menu, as if the page did not hold it: the item after a hidden first one is the first. A
header goes with its group, the items up to the next header, when all of them are hidden.

``ItemSpec(text, mark="blue")`` or ``set_item_mark`` puts a dot at the right end of an item: the
`ui empty circular label` of Fomantic, floated and offset as menu.css does it for a label.
``animate=True`` lets a removed dot fade out, an addition of this port.

Looks follow menu.css's cascade, flattened per variant, item position
(first / last) and item state (default, hover, pressed, active). Every visual
value comes from ``TOKENS`` (the menu's LESS scope: site.variables then
menu.variables) and every transition from ``TRANSITIONS``; the harness reads
both.

Behaviour follows Fomantic: the menu is CSS only. Hovering an item restyles it
and a click is reported (``itemClicked``), but a click does NOT move the
`.active` item (page script does that in Fomantic's own examples) and an
`a.item` without an `href` is not focusable. Call ``set_active_index`` from
``itemClicked`` for a tab column.

``selectable=True`` is an extension of this port (``deviations.yaml``, ``menu-selection``): the menu is
then a single-selection control. A click selects its item, the menu is one Tab stop, Up and Down
(Left and Right in a horizontal menu) select the next item in the menu that is no header, Home and
End the first and the last one, a ring marks the active item while the menu has the focus, and a
screen reader gets its text and its place among the items: ``place_text`` says it, a format string
with ``{text}``, ``{number}`` and ``{count}`` (headers and hidden items do not count).

``glide=True`` (a vertical menu) is an addition too: the box of the active item glides to the item
that becomes active, under the texts, in ``GLIDE_MS``. Everything else changes at once, and at rest
the menu has the pixels it has without it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import partial

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt import label as _label
from fomantic_qt._endless import reduced_motion
from fomantic_qt._alive import holds_window, while_alive
from fomantic_qt._box import (Box, BoxWidget, Exposed, Shadow, baseline, draw_text, font,
                              paint_box, plain_part, radii, shared_style, text_width)
from fomantic_qt._css import Track, bezier_of, colour, css_colour, fmt_px, ms, px, mark_px
from fomantic_qt._timing import easing_curve, timing
from fomantic_qt._snap import snap

__all__ = ["Menu", "ItemSpec", "TOKENS", "TRANSITIONS", "VARIANTS", "declared_transitions",
           "resolve_item", "resolve_root"]

VARIANTS = ("menu", "vertical", "tabular", "vertical-tabular", "secondary-pointing")

# Fomantic LESS variables in the menu scope (site.variables, then
# menu.variables), resolved. Same value forms as fomantic_qt.tokens.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    # Menu
    "background": "#ffffff",
    "borderWidth": "1px",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "boxShadow": "0px 1px 2px 0px rgba(34, 36, 38, 0.15)",
    "borderRadius": "4px",
    "minHeight": "40px",
    # Item
    "itemVerticalPadding": "13px",
    "itemHorizontalPadding": "16px",
    "itemTextColor": "rgba(0, 0, 0, 0.87)",
    "itemFontWeight": "normal",
    "dividerSize": "1px",
    "dividerBackground": "rgba(34, 36, 38, 0.1)",
    "iconOpacity": "0.9",
    "relative5px": "5px",
    "headerWeight": "bold",
    # States
    "hoverItemBackground": "rgba(0, 0, 0, 0.03)",
    "hoverItemTextColor": "rgba(0, 0, 0, 0.95)",
    "pressedItemBackground": "rgba(0, 0, 0, 0.03)",
    "pressedItemTextColor": "rgba(0, 0, 0, 0.95)",
    "activeItemBackground": "rgba(0, 0, 0, 0.05)",
    "activeItemTextColor": "rgba(0, 0, 0, 0.95)",
    "activeItemFontWeight": "normal",
    "activeIconOpacity": "1",
    "activeHoverItemBackground": "rgba(0, 0, 0, 0.05)",
    "activeHoverItemColor": "rgba(0, 0, 0, 0.95)",
    # Vertical
    "verticalBackground": "#ffffff",
    "verticalBoxShadow": "0px 1px 2px 0px rgba(34, 36, 38, 0.15)",
    # Tabular
    "white": "#ffffff",
    "tabularBorderColor": "#d4d4d5",
    "tabularBorderWidth": "1px",
    "tabularOppositeBorderWidth": "2px",
    "tabularVerticalPadding": "13px",
    "tabularHorizontalPadding": "20px",
    "tabularBorderRadius": "4px",
    "tabularTextColor": "rgba(0, 0, 0, 0.87)",
    "tabularHoveredTextColor": "rgba(0, 0, 0, 0.8)",
    "tabularActiveColor": "rgba(0, 0, 0, 0.95)",
    "tabularActiveWeight": "bold",
    # Secondary pointing
    "secondaryPointingBorderWidth": "2px",
    "secondaryPointingBorderColor": "rgba(34, 36, 38, 0.15)",
    "secondaryPointingItemVerticalPadding": "12px",
    "secondaryPointingItemHorizontalPadding": "16px",
    "secondaryPointingHoverTextColor": "rgba(0, 0, 0, 0.87)",
    "secondaryPointingActiveTextColor": "rgba(0, 0, 0, 0.95)",
    "secondaryPointingActiveFontWeight": "bold",
    # The extension (not Fomantic's menu): the ring of ``selectable``, the blue of the dropdown's and
    # the checkbox's focus borders, as the accordion's titles have it.
    "focusRingColor": "#96c8da",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "borderWidth", "boxShadow", "dividerSize", "secondaryPointingBorderWidth",
        "tabularBorderWidth", "tabularOppositeBorderWidth", "verticalBoxShadow")
T = TOKENS

# Literals in menu.less / icon.less that are not LESS variables.
VERTICAL_WIDTH_REM = 15.0       # `.ui.vertical.menu { width: 15rem }`
ICON_WIDTH_EM = 1.18            # icon.css `i.icon { width: 1.18em }`
VERTICAL_ICON_GAP_EM = 0.5      # `.ui.vertical.menu .item > i.icon { margin: 0 0 0 0.5em }`
ICON_SIDES = ("right", "left")  # of a vertical menu's items
# The dot: `.ui.empty.circular.label`, its padding of 0.5em on each side round nothing, in em of the
# label's own font size (label.css 0.85714286rem), and menu.css's margins for a label in an item.
MARK_SIZE_EM = 1.0
MARK_RADIUS_REM = 500.0         # `.ui.circular.label { border-radius: 500rem }`
MARK_OFFSET_EM = -0.15          # `.ui.vertical.menu .item > .label { margin-top: -0.15em }`
MARK_GAP_EM = 1.0               # `.ui.menu .item > .label:not(.floating) { margin-left: 1em }`
MARK_RIGHT_EM = 0.14285714      # `.ui.label { margin: 0 0.14285714em }`, 0 for a last child
# The fade of a removed dot is ours; its timing is that of transition.css (`.transition`).
MARK_FADE_MS, MARK_FADE_EASING = 300.0, "ease"
# The glide of the active box is ours: it starts and ends at rest, and takes a transition's time.
GLIDE_MS, GLIDE_EASING = 300.0, "ease-in-out"
# Ours: what a screen reader hears of the active item of a selectable menu.
PLACE_TEXT = "{text}, tab {number} of {count}"
MENU_CSS_WIDTH = "15rem"       # ``width`` of a vertical menu: the rule above
CONTENT_WIDTH = "content"       # ... `.ui.compact.vertical.menu { width: auto }`
PAINT_OUTSET = 4                # px: the 0 1px 2px shadow (3 sigma) fits inside

# Machine-readable animation table (tier 3), per variant, for every item:
# `.ui.menu .item { transition: background, box-shadow, color }`; the
# secondary menu's item only fades `color`.
_ITEM_TRANSITION = ("background", "box-shadow", "color")
TRANSITIONS: dict[str, list[dict]] = {
    variant: [{"property": p, "duration": "defaultDuration", "easing": "defaultEasing",
               "delay_ms": 0.0}
              for p in (("color",) if variant == "secondary-pointing" else _ITEM_TRANSITION)]
    for variant in VARIANTS
}

_WEIGHTS = {"bold": 700, "normal": 400}
CLEAR = QColor(0, 0, 0, 0)


def _c(name: str) -> QColor:
    return colour(T[name])


def _w(name: str) -> int:
    return _WEIGHTS[T[name]]


def _px(name: str) -> float:
    return px(T[name])


def _shadow(value: str) -> Shadow:
    lengths, col = value[:value.index("rgb")].split(), value[value.index("rgb"):]
    x, y, blur, spread = (px(v) for v in lengths)
    return Shadow(x, y, blur, spread, colour(col))


@dataclass(frozen=True)
class ItemSpec:
    text: str
    icon: str | None = None  # a Fomantic icon name with a Phosphor glyph mapped
    header: bool = False     # a `.header.item` over the items after it (a vertical menu)
    hidden: bool = False     # not in the menu
    mark: str | None = None  # the colour of a dot: a name of label.COLOURS, or a CSS colour
    mark_text: str = ""      # what the dot says, for a screen reader


def mark_colour(mark: str) -> QColor:
    """The colour of a dot: a Fomantic colour name (as of a label) or a CSS colour."""
    return colour(_label.TOKENS[mark] if mark in _label.COLOURS else mark)


def _mark_em() -> float:
    """The font size of the label that is the dot."""
    return px(_label.TOKENS["medium"])


def _mark_right(spec: ItemSpec, icon_side: str) -> float:
    """The dot's right margin: a label before an icon is not the item's last child."""
    return MARK_RIGHT_EM * _mark_em() if spec.icon and icon_side == "left" else 0.0


def _check_place_text(value: str) -> None:
    """Try ``place_text`` once, where the caller sets it: it is used in the handlers of keys and of
    the focus, which Qt calls, and an error there can end the process. The sample text is empty,
    as the text of an item can be."""
    try:
        if not isinstance(value, str):
            raise TypeError("not a string")
        value.format(text="", number=1, count=1)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"place_text is a format string with {{text}}, {{number}} and {{count}}, "
                         f"not {value!r}") from error


def shown_items(specs: list[ItemSpec]) -> list[int]:
    """The indices of the items in the menu, in order: those not hidden, without a header whose
    items (up to the next header) are all hidden."""
    out: list[int] = []
    group: list[ItemSpec] = []
    for i in reversed(range(len(specs))):
        spec = specs[i]
        if not spec.header:
            group.append(spec)
        if not spec.hidden and not (spec.header and group and all(s.hidden for s in group)):
            out.append(i)
        if spec.header:
            group = []
    return out[::-1]


# -- the cascade ---------------------------------------------------------------

@dataclass
class ItemStyle:
    """Declared style of one item (CSS terms, lengths in px)."""
    background: QColor
    color: QColor
    weight: int
    padding: tuple[float, float, float, float]       # t r b l
    border: tuple[float, float, float, float]        # widths, t r b l
    border_colors: tuple[QColor | None, ...]         # t r b l; None: currentColor
    margin: tuple[float, float, float, float]        # t r b l
    radius: tuple[float, float, float, float]        # tl tr br bl
    icon_opacity: float
    divider: str | None                              # None | 'right' | 'top' (::before)
    align_end: bool                                  # align-self: flex-end


@dataclass
class RootStyle:
    background: QColor
    color: QColor
    border: tuple[float, float, float, float]
    border_colors: tuple[QColor | None, ...]         # None: currentColor
    radius: float | tuple[float, float, float, float]   # all, or tl tr br bl
    shadows: list[Shadow]
    min_height: float
    fixed_width: float | None


def current(colours, now: QColor) -> tuple[QColor, ...]:
    """Per-side border colours with ``None`` (currentColor) replaced by ``now``."""
    return tuple(QColor(now) if c is None else c for c in colours)


def resolve_root(variant: str, attached: bool = False) -> RootStyle:
    """``attached``: `ui top attached tabular menu`, which differs from a plain tabular
    menu only in `.ui[class*="top attached"].menu { border-radius: r r 0 0 }`
    (it comes after `.ui.tabular.menu { border-radius: 0 }` and wins the tie)."""
    if attached and variant != "tabular":
        raise ValueError("only a tabular menu is ported as attached")
    if variant not in VARIANTS:
        raise ValueError(f"unknown menu variant {variant!r}")
    text = _c("itemTextColor")
    bw, radius = _px("borderWidth"), _px("borderRadius")
    if variant == "menu":
        b = (bw,) * 4
        return RootStyle(_c("background"), text, b, (_c("borderColor"),) * 4, radius,
                         [_shadow(T["boxShadow"])], _px("minHeight"), None)
    if variant == "vertical":
        b = (bw,) * 4
        return RootStyle(_c("verticalBackground"), text, b, (_c("borderColor"),) * 4, radius,
                         [_shadow(T["verticalBoxShadow"])], _px("minHeight"),
                         VERTICAL_WIDTH_REM * _px("emSize"))
    if variant == "tabular":
        tb = _px("tabularBorderWidth")
        return RootStyle(CLEAR, text, (0, 0, tb, 0),
                         (None, None, _c("tabularBorderColor"), None),
                         (radius, radius, 0.0, 0.0) if attached else 0.0,
                         [], _px("minHeight"), None)
    if variant == "vertical-tabular":
        tb = _px("tabularBorderWidth")
        return RootStyle(CLEAR, text, (0, tb, 0, 0),
                         (None, _c("tabularBorderColor"), None, None), 0.0,
                         [], _px("minHeight"), VERTICAL_WIDTH_REM * _px("emSize"))
    pb = _px("secondaryPointingBorderWidth")
    return RootStyle(CLEAR, text, (0, 0, pb, 0),
                     (None, None, _c("secondaryPointingBorderColor"), None),
                     0.0, [], _px("minHeight"), None)


def resolve_item(variant: str, index: int, count: int, active: bool = False,
                 state: str = "default", attached: bool = False,
                 compact: bool = False, header: bool = False) -> ItemStyle:
    """menu.css's cascade for one item: variant x position x active x state.

    ``state`` is default, hover or pressed (a press is also a hover).
    ``attached``: a `top attached` tabular menu, whose first item has
    `.ui.top.attached.menu > .item:first-child { border-radius: r 0 0 0 }`.
    ``compact``: a `compact` vertical menu, whose last item has
    `.ui.compact.menu:not(.secondary) .item:last-child { border-radius: 0 r r 0 }` and, also in a
    tabular menu, a divider: `.ui.compact.vertical.menu .item:last-child::before { display: block }`.
    ``header``: a `.header.item`, a `div` in the page. Only `.ui.tabular.menu .item:hover` styles
    one under the pointer; the other hover and pressed rules are for an `a.item`.
    """
    if header:
        s = resolve_item(variant, index, count, False,
                         state if variant == "vertical-tabular" else "default", compact=compact)
        s.weight = _w("headerWeight")
        return s
    if compact:
        s = resolve_item(variant, index, count, active, state)
        # (the active tab's own radius is `!important`)
        if index == count - 1 and not (active and variant == "vertical-tabular"):
            r = _px("borderRadius")
            s.radius = (0.0, r, r, 0.0)
        if index == count - 1 and index > 0:    # (a first child has none, `!important`)
            s.divider = "top"
        return s
    if attached and variant != "tabular":
        raise ValueError("only a tabular menu is ported as attached")
    if variant not in VARIANTS:
        raise ValueError(f"unknown menu variant {variant!r}")
    if state not in ("default", "hover", "pressed"):
        raise ValueError(state)
    first, last = index == 0, index == count - 1
    text = _c("itemTextColor")
    zero = (0.0, 0.0, 0.0, 0.0)
    r = _px("borderRadius")
    hover = state in ("hover", "pressed")
    icon_opacity = float(T["activeIconOpacity" if active else "iconOpacity"])

    if variant in ("menu", "vertical"):
        pad = (_px("itemVerticalPadding"), _px("itemHorizontalPadding")) * 2
        pad = (pad[0], pad[1], pad[0], pad[1])
        if variant == "menu":
            radius = (r, 0.0, 0.0, r) if first else (0.0,) * 4
            divider = "right"
        else:
            radius = (r if first else 0.0, r if first else 0.0,
                      r if last else 0.0, r if last else 0.0)
            divider = None if first else "top"
        bg, fg, weight = CLEAR, text, _w("itemFontWeight")
        if active:
            bg, fg, weight = (_c("activeItemBackground"), _c("activeItemTextColor"),
                              _w("activeItemFontWeight"))
        elif state == "pressed":
            bg, fg = _c("pressedItemBackground"), _c("pressedItemTextColor")
        elif hover:
            bg, fg = _c("hoverItemBackground"), _c("hoverItemTextColor")
        return ItemStyle(bg, fg, weight, pad, zero, (None,) * 4, zero, radius,
                         icon_opacity, divider, False)

    if variant in ("tabular", "vertical-tabular"):
        pad = (_px("tabularVerticalPadding"), _px("tabularHorizontalPadding"))
        pad = (pad[0], pad[1], pad[0], pad[1])
        bw, opp = _px("tabularBorderWidth"), _px("tabularOppositeBorderWidth")
        edge = _c("tabularBorderColor")
        fg, bg, weight = _c("tabularTextColor"), CLEAR, _w("itemFontWeight")
        if variant == "tabular":
            border = (opp, bw, 0.0, bw)
            explicit = (CLEAR, CLEAR, None, CLEAR)
            radius = (r, 0.0, 0.0, 0.0 if attached else r) if first else (0.0,) * 4
            margin = zero
        else:
            border = (bw, 0.0, bw, bw)
            explicit = (CLEAR, None, CLEAR, CLEAR)
            radius = (r if first else 0.0, r if first else 0.0,
                      r if last else 0.0, r if last else 0.0)
            margin = zero
        if active:
            bg, fg, weight = _c("white"), _c("tabularActiveColor"), _w("tabularActiveWeight")
            explicit = (edge,) * 4
            if variant == "tabular":
                border = (bw, bw, 0.0, bw)
                margin = (0.0, 0.0, -bw, 0.0)
                radius = (r, r, 0.0, 0.0)
            else:
                margin = (0.0, -bw, 0.0, 0.0)
                radius = (r, 0.0, 0.0, r)
        elif hover:
            fg = _c("tabularHoveredTextColor")
        return ItemStyle(bg, fg, weight, pad, border, explicit, margin,
                         radius, icon_opacity, None, False)

    # secondary pointing
    pad = (_px("secondaryPointingItemVerticalPadding"),
           _px("secondaryPointingItemHorizontalPadding"))
    pad = (pad[0], pad[1], pad[0], pad[1])
    pb = _px("secondaryPointingBorderWidth")
    bg, fg, weight = CLEAR, text, _w("itemFontWeight")
    colours: tuple[QColor | None, ...] = (None, None, CLEAR, None)  # bottom: transparent
    if active:
        # `border-color: currentColor` sets every side
        fg, weight, colours = (_c("secondaryPointingActiveTextColor"),
                               _w("secondaryPointingActiveFontWeight"), (None,) * 4)
    elif state == "pressed":
        # `a.item:active { border-color: @borderColor }` sets every side too
        fg, colours = (_c("secondaryPointingHoverTextColor"),
                       (_c("secondaryPointingBorderColor"),) * 4)
    elif hover:
        fg = _c("secondaryPointingHoverTextColor")
    return ItemStyle(bg, fg, weight, pad, (0.0, 0.0, pb, 0.0), colours, (0.0, 0.0, -pb, 0.0),
                     zero, icon_opacity, None, True)


# -- layout --------------------------------------------------------------------

@dataclass
class ItemLayout:
    rect: QRectF                  # border box, widget coordinates
    text_x: float
    text_top: float               # top of the 14 px line box
    icon: QRectF | None           # the icon element's box
    width_text: float
    mark: QRectF | None = None    # where a dot is, or would be (an item of a vertical menu)


@dataclass
class MenuLayout:
    box: QRectF
    items: list[ItemLayout] = field(default_factory=list)


def _font_px() -> float:
    return _px("emSize")


def icon_box_width() -> float:
    """`i.icon { width: 1.18em }` in Chromium's 1/64 px units."""
    return math.floor(ICON_WIDTH_EM * _font_px() * 64) / 64


def _shared_item(*args, **kwargs) -> ItemStyle:
    """``resolve_item`` for a question about the geometry: remembered, and read only."""
    return shared_style(resolve_item, (T,), *args, **kwargs)


def _item_metrics(variant: str, spec: ItemSpec, index: int, count: int,
                  active: bool) -> ItemStyle:
    extra = {"header": True} if spec.header else {}
    return _shared_item(variant, index, count, active, **extra)


def layout(variant: str, specs: list[ItemSpec], active: int | None, box_width: float,
           margins: tuple[float, float, float, float], *, icon_side: str = "right",
           vertical_width: float | None = None) -> MenuLayout:
    """Where menu.css puts the root and every item (flex row or block column).
    ``vertical_width``: the border box of a vertical menu that is not 15rem wide. An item that is
    not in the menu has an empty ``rect``."""
    root = shared_style(resolve_root, (T,), variant)
    shown = shown_items(specs)
    fpx = _font_px()
    styles = {i: _item_metrics(variant, specs[i], k, len(shown), i == active)
              for k, i in enumerate(shown)}
    rt, rr, rb, rl = root.border
    mt, mr, mb, ml = margins
    gap = _px("relative5px")
    iw = icon_box_width()

    def content_w(i: int) -> tuple[float, float]:
        tw = text_width(specs[i].text, fpx, styles[i].weight)
        return tw + ((iw + gap) if specs[i].icon else 0.0), tw

    horizontal = variant in ("menu", "tabular", "secondary-pointing")
    out = MenuLayout(QRectF(), [ItemLayout(QRectF(), 0.0, 0.0, None, 0.0) for _ in specs])
    if horizontal:
        outer = {}
        for i, s in styles.items():
            t, r, b, left = s.border
            outer[i] = t + s.padding[0] + fpx + s.padding[2] + b + s.margin[0] + s.margin[2]
        cross = max(max(outer.values(), default=0.0), root.min_height - rt - rb)
        x = ml + rl
        for i, s in styles.items():
            cw, tw = content_w(i)
            w = s.border[3] + s.padding[3] + cw + s.padding[1] + s.border[1]
            natural = outer[i] - s.margin[0] - s.margin[2]
            if s.align_end:
                h = natural
                y = mt + rt + cross - outer[i] + s.margin[0]
            else:
                h = cross - s.margin[0] - s.margin[2]
                y = mt + rt + s.margin[0]
            rect = QRectF(x + s.margin[3], y, w, h)
            avail = h - s.border[0] - s.border[2] - s.padding[0] - s.padding[2]
            top = y + s.border[0] + s.padding[0] + (avail - fpx) / 2
            left_x = rect.x() + s.border[3] + s.padding[3]
            icon = QRectF(left_x, top, iw, fpx) if specs[i].icon else None
            tx = left_x + ((iw + gap) if specs[i].icon else 0.0)
            out.items[i] = ItemLayout(rect, tx, top, icon, tw)
            x += w + s.margin[3] + s.margin[1]
        out.box = QRectF(ml, mt, box_width, cross + rt + rb)
        return out
    inner_w = (root.fixed_width if vertical_width is None else vertical_width) - rl - rr
    y = mt + rt
    gap, lpx = VERTICAL_ICON_GAP_EM * fpx, _mark_em()
    for i, s in styles.items():
        tw = text_width(specs[i].text, fpx, s.weight)
        h = s.border[0] + s.padding[0] + fpx + s.padding[2] + s.border[2]
        w = inner_w - s.margin[3] - s.margin[1]
        rect = QRectF(ml + rl + s.margin[3], y + s.margin[0], w, h)
        top = rect.y() + s.border[0] + s.padding[0]
        tx = rect.x() + s.border[3] + s.padding[3]
        icon = None
        right = rect.right() - s.border[1] - s.padding[1]       # where the next float goes
        if specs[i].icon and icon_side == "left":
            icon = QRectF(tx, top, iw, fpx)
            tx += iw + gap
        elif specs[i].icon:
            icon = QRectF(right - iw, top, iw, fpx)
            right -= iw + gap
        dot = MARK_SIZE_EM * lpx
        mark = QRectF(right - _mark_right(specs[i], icon_side) - dot, top + MARK_OFFSET_EM * lpx,
                      dot, dot)
        out.items[i] = ItemLayout(rect, tx, top, icon, tw, mark)
        y += h + s.margin[0] + s.margin[2]
    total = max(y - mt + rb, root.min_height)
    out.box = QRectF(ml, mt, inner_w + rl + rr, total)
    return out


# -- the widget ----------------------------------------------------------------

class Menu(BoxWidget):
    """A `.ui` menu of one of ``VARIANTS``; ``items`` are strings or ``ItemSpec``s."""

    _margins_are_ink = True

    itemClicked = Signal(int)
    clicked = Signal(int)   # same signal, the name the harness counts
    activeChanged = Signal(int)     # the active item is another one (-1: none)

    def __init__(self, items, variant: str = "menu", active: int | None = None,
                 parent: QWidget | None = None, attached: bool = False, *,
                 icon_side: str = "right", width: float | str | None = MENU_CSS_WIDTH,
                 mark_room: bool = False, selectable: bool = False,
                 glide: bool = False, place_text: str = PLACE_TEXT):
        _check_place_text(place_text)   # first: a refused menu leaves no child in its parent
        super().__init__(parent)
        root = resolve_root(variant, **({"attached": True} if attached else {}))
        self.variant = variant
        self.attached = attached
        if width != MENU_CSS_WIDTH and root.fixed_width is None:
            raise ValueError("only a vertical menu takes a width")
        if isinstance(width, str) and width not in (MENU_CSS_WIDTH, CONTENT_WIDTH):
            raise ValueError(f"unknown menu width {width!r}")
        self._vertical_width = width
        if glide and root.fixed_width is None:
            raise ValueError("only the active box of a vertical menu glides")
        # how far the painted active box is from the active item (px, down)
        self._glide = Track(self, "top", 0.0, timing("menu.glide", GLIDE_MS, GLIDE_EASING),
                            self._glide_frame) if glide else None
        self._glide_drawn = QRectF()
        if width is None:
            self._fixed_width = None        # (see BoxWidget.follows_layout)
            policy = self.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
            self.setSizePolicy(policy)
        if icon_side not in ICON_SIDES:
            raise ValueError(f"unknown icon side {icon_side!r}")
        self._icon_side = icon_side
        self._specs = [i if isinstance(i, ItemSpec) else ItemSpec(i) for i in items]
        if not self._specs:
            raise ValueError("a menu needs at least one item")
        for s in self._specs:
            if s.icon is not None:
                _icon.require(s.icon)
            if s.header and root.fixed_width is None:
                raise ValueError("a header item is only ported for vertical menus")
            self._check_mark(s, s.mark, root)
        self._mark_room = bool(mark_room)
        self._fading: dict[int, str] = {}   # the colours of the removed dots that still show
        self._fades: dict[int, Track] = {}
        self._on_screen = False             # between a showEvent and a hideEvent
        self._order: dict[int, int] = {}    # item -> its place among the items in the menu
        self._place_items()
        self._refuse_header(active)
        self._active = active
        self._hover = -1
        self._pressed = -1
        o = float(PAINT_OUTSET) if resolve_root(variant).shadows else 0.0
        self.margins = (o, o, o, o)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        # an `a.item` without href is not focusable (opt in with `selectable`; a click never focuses)
        self.selectable = bool(selectable)
        self._place_text = place_text
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus if self.selectable
                            else Qt.FocusPolicy.NoFocus)
        self._auto_name = self._auto_description = ""
        self._bg: list[Track] = []
        self._fg: list[Track] = []
        self._build_tracks()
        self._update_accessible()

    @property
    def place_text(self) -> str:
        """What a screen reader hears of the active item of a selectable menu: a format string
        with ``{text}``, ``{number}`` and ``{count}``. A wrong one is refused (ValueError)."""
        return self._place_text

    @place_text.setter
    def place_text(self, value: str) -> None:
        _check_place_text(value)
        self._place_text = value
        self._update_accessible()

    # -- items --------------------------------------------------------------
    def count(self) -> int:
        return len(self._specs)

    def active_index(self) -> int | None:
        return self._active

    def set_active_index(self, index: int | None, animate: bool = False) -> None:
        """Move `.active`. The look jumps by default; ``animate`` runs the items'
        colour and background transitions as the browser does when a script moves
        the class (a tab menu). A menu with ``glide`` moves the active box instead."""
        if index == self._active:
            return
        self._refuse_header(index)
        before = self._active_rect(self.layout()) if self._glide is not None else None
        self._active = index
        if animate and self._glide is None:
            self._restyle()
        else:
            self._snap()
        self._start_glide(before)
        self.updateGeometry()
        self.update()
        self._update_accessible()
        self.activeChanged.emit(-1 if index is None else index)

    def _selectable_items(self) -> list[int]:
        """The items in the menu that are no header, in order."""
        return [i for i in self._order if not self._specs[i].header]

    def _neighbour(self, step: int) -> int | None:
        """The item that is no header next to the active one, up (-1) or down (1) the menu."""
        items = self._selectable_items()
        if step > 0:
            at = -1 if self._active is None else self._active
            return next((i for i in items if i > at), None)
        at = self.count() if self._active is None else self._active
        return next((i for i in reversed(items) if i < at), None)

    def _shown_active(self) -> int | None:
        return self._active if self._active in self._order else None

    # -- the glide of the active box -------------------------------------------
    def _active_rect(self, lay: MenuLayout) -> QRectF | None:
        """Where the box of the active item is painted, on whole px (whole device px on its way)."""
        active = self._shown_active()
        if active is None:
            return None
        rect = snap(lay.items[active].rect)
        if self._glide is not None and self._glide.value:
            ratio = self.devicePixelRatioF()
            rect.moveTop(round((rect.y() + self._glide.value) * ratio) / ratio)
        return rect

    def _start_glide(self, before: QRectF | None) -> None:
        """The active item is a new one: its box comes from ``before``, where it was painted."""
        if self._glide is None:
            return
        self._end_glide()
        now = self._active_rect(self.layout())
        if before is None or now is None or before.y() == now.y() or not self._moves():
            return
        track = self._glide
        track.start = track.value = before.y() - now.y()
        self._glide_drawn = before
        track.anim.setCurrentTime(0)
        track.anim.start()

    def _glide_frame(self) -> None:
        now, drawn = self._active_rect(self.layout()), self._glide_drawn
        if now is None or (now == drawn and self._glide.value):
            return              # (the last frame paints: the order of the boxes is another one)
        self._glide_drawn = now
        self.update(now.united(drawn).toAlignedRect().adjusted(-1, -1, 1, 1))

    def _end_glide(self) -> None:
        if self._glide is not None:
            self._glide.halt()
            self._glide.start = self._glide.value = 0.0

    def _update_accessible(self) -> None:
        """A selectable menu says its active item: the text and the place (``place_text``) are the
        accessible name, and what the dot means the description. A name the application chose
        stays, and the text and the place are then in the description."""
        if not self.selectable:
            return
        active = self._shown_active()
        spec, placed = ItemSpec(""), ""
        if active is not None:
            spec, items = self._specs[active], self._selectable_items()
            placed = self.place_text.format(text=spec.text, number=items.index(active) + 1,
                                            count=len(items))
        said = [spec.mark_text]
        if self.accessibleName() in ("", self._auto_name):
            if self._auto_name != placed:
                self._auto_name = placed
                self.setAccessibleName(placed)
        else:
            said.insert(0, placed)
        description = ". ".join(s for s in said if s)
        if (self.accessibleDescription() in ("", self._auto_description)
                and self._auto_description != description):
            self._auto_description = description
            self.setAccessibleDescription(description)

    def _refuse_header(self, index: int | None) -> None:
        if index is not None and 0 <= index < self.count() and self._specs[index].header:
            raise ValueError(f"item {index} is a header: it cannot be active")

    def _place_items(self) -> None:
        self._order = {i: k for k, i in enumerate(shown_items(self._specs))}

    def is_item_hidden(self, i: int) -> bool:
        """Whether item ``i`` is not in the menu (a header also when its items are hidden)."""
        return range(self.count())[i] not in self._order

    def set_item_hidden(self, i: int, hidden: bool = True) -> None:
        """Take item ``i`` out of the menu, or put it back. The active item stays the active
        one: an application that hides it selects another."""
        if self._specs[i].hidden == bool(hidden):
            return
        self._specs[i] = replace(self._specs[i], hidden=bool(hidden))
        self._place_items()
        if self._hover not in self._order:
            self._hover = -1
        if self._pressed not in self._order:
            self._pressed = -1
        self._end_glide()
        self._snap()
        self.updateGeometry()
        self.update()
        self._update_accessible()

    # -- the dot of an item ---------------------------------------------------
    @staticmethod
    def _check_mark(spec: ItemSpec, mark: str | None, root: RootStyle) -> None:
        if mark is None:
            return
        if spec.header or root.fixed_width is None:
            raise ValueError("only an item of a vertical menu that is no header has a mark")
        mark_colour(mark)       # (raises for what is no colour)

    def item_mark(self, i: int) -> str | None:
        """The colour of item ``i``'s dot (None: no dot, or one that fades out)."""
        return self._specs[i].mark

    def set_item_mark(self, i: int, mark: str | None, text: str = "",
                      animate: bool = False) -> None:
        """Show a dot on item ``i`` in the colour ``mark``, or remove it (None). ``text`` says
        what the dot means, for a screen reader. ``animate``: a removed dot fades out, unless
        the menu is not on the screen or the system asks for reduced motion."""
        old = self._specs[i]
        text = text if mark is not None else ""
        if (mark, text) == (old.mark, old.mark_text):
            return
        self._check_mark(old, mark, shared_style(resolve_root, (T,), self.variant))
        self._specs[i] = replace(old, mark=mark, mark_text=text)
        self._end_fade(i)
        if mark is None and animate and self._moves():
            self._start_fade(i, old.mark)
        if (mark is None) != (old.mark is None):
            self.updateGeometry()
        self._update_mark(i)
        self._update_accessible()

    def _moves(self) -> bool:
        """Whether an animation that starts now can be seen, and is wanted."""
        return self._on_screen and not reduced_motion()

    def _start_fade(self, i: int, mark: str) -> None:
        if i not in self._fades:
            self._fades[i] = Track(self, "opacity", 1.0,
                                   timing("menu.mark", MARK_FADE_MS, MARK_FADE_EASING),
                                   partial(self._fade_frame, i))
        track = self._fades[i]
        track.start = track.end = track.value = 1.0
        self._fading[i] = mark
        track.retarget(0.0)

    def _fade_frame(self, i: int) -> None:
        if self._fades[i].value <= 0.0 and self._fading.pop(i, None) is not None:
            self.updateGeometry()
        self._update_mark(i)

    def _end_fade(self, i: int) -> None:
        if self._fading.pop(i, None) is not None:
            self._fades[i].halt()

    def _update_mark(self, i: int) -> None:
        rect = self.layout().items[i].mark
        if rect is not None:
            self.update(rect.toAlignedRect().adjusted(-1, -1, 1, 1))

    def _end_motion(self) -> None:
        """Nobody sees the menu now: what moves is at its end at once."""
        self._end_glide()
        if self._fading:
            for i in list(self._fading):
                self._end_fade(i)
            self.updateGeometry()

    def hover_index(self) -> int:
        return self._hover

    def item_style(self, i: int) -> ItemStyle:
        state = "default"
        if i == self._pressed and i == self._hover:
            state = "pressed"
        elif i == self._hover:
            state = "hover"
        extra = {"attached": True} if self.attached else {}
        if self._vertical_width == CONTENT_WIDTH:
            extra["compact"] = True
        if self._specs[i].header:
            extra["header"] = True
        return resolve_item(self.variant, self._order.get(i, i), len(self._order),
                            i == self._active, state, **extra)

    # -- transitions ----------------------------------------------------------
    def _build_tracks(self) -> None:
        duration, easing = ms(T["defaultDuration"]), T["defaultEasing"]
        bg, fg = timing("menu.background", duration, easing), timing("menu.color", duration, easing)
        for i in range(self.count()):
            s = self.item_style(i)
            self._bg.append(Track(self, "background", s.background, bg, self.update))
            self._fg.append(Track(self, "color", s.color, fg, self.update))

    def tracks(self) -> list[Track]:
        return [t for pair in zip(self._bg, self._fg) for t in pair]

    def _restyle(self) -> None:
        for i in range(self.count()):
            s = self.item_style(i)
            self._bg[i].retarget(s.background)
            self._fg[i].retarget(s.color)
        self.update()

    def _snap(self) -> None:
        """Jump to the declared style without animating (the active item moved)."""
        for i in range(self.count()):
            s = self.item_style(i)
            for track, value in ((self._bg[i], s.background), (self._fg[i], s.color)):
                track.halt()
                track.start = track.end = track.value = value

    # -- state ------------------------------------------------------------------
    def state(self) -> str:
        if self._pressed >= 0 and self._pressed == self._hover:
            return f"pressed-{self._pressed + 1}"
        if self._hover >= 0:
            return f"hover-{self._hover + 1}"
        return "default"

    # -- geometry ------------------------------------------------------------------
    def _box_width(self) -> float:
        m = self.margins
        return max(self.width() - m[1] - m[3], 0.0)

    def layout(self) -> MenuLayout:
        return self._layout_in(self._box_width())

    def _layout_in(self, box_width: float) -> MenuLayout:
        return layout(self.variant, self._specs, self._active, box_width, self.margins,
                      icon_side=self._icon_side, vertical_width=self._width_in(box_width))

    def _width_in(self, box_width: float) -> float | None:
        """The border-box width of a vertical menu in ``box_width`` px (None: menu.css's)."""
        width = self._vertical_width
        if width == MENU_CSS_WIDTH:
            return None
        if width is None:
            return self.box_width_in(box_width)
        return self.natural_width()

    def _content_width(self) -> float:
        """The border-box width of a vertical menu that just fits its items, each one as wide as
        it is at rest or active, whichever is more."""
        n, fpx = len(self._order), _font_px()
        widest = 0.0
        for i, k in self._order.items():
            spec = self._specs[i]
            extra = icon_box_width() + VERTICAL_ICON_GAP_EM * fpx if spec.icon else 0.0
            if not spec.header and (self._mark_room or spec.mark or i in self._fading):
                extra += ((MARK_GAP_EM + MARK_SIZE_EM) * _mark_em()
                          + _mark_right(spec, self._icon_side))
            for active in (False, True):
                s = _item_metrics(self.variant, spec, k, n, active)
                widest = max(widest, s.border[1] + s.border[3] + s.padding[1] + s.padding[3]
                             + s.margin[1] + s.margin[3] + extra
                             + text_width(spec.text, fpx, s.weight))
        root = shared_style(resolve_root, (T,), self.variant)
        return widest + root.border[1] + root.border[3]

    def natural_width(self) -> float:
        """The border-box width that just fits the items (horizontal, or a vertical menu with
        ``width=None`` or ``"content"``), else the vertical menu's own width (15rem)."""
        root = shared_style(resolve_root, (T,), self.variant)
        if root.fixed_width is not None:
            width = self._vertical_width
            if width == MENU_CSS_WIDTH:
                return root.fixed_width
            return self._content_width() if width in (None, CONTENT_WIDTH) else float(width)
        n = len(self._order)
        total = root.border[1] + root.border[3]
        for i, k in self._order.items():
            spec = self._specs[i]
            s = _shared_item(self.variant, k, n, i == self._active)
            tw = text_width(spec.text, _font_px(), s.weight)
            if spec.icon:
                tw += icon_box_width() + _px("relative5px")
            total += s.border[1] + s.border[3] + s.padding[1] + s.padding[3] + tw
        return total

    def sizeHint(self) -> QSize:  # noqa: N802
        m = self.margins
        lay = self._layout_in(self.natural_width())
        return QSize(round(lay.box.width() + m[1] + m[3]), round(lay.box.height() + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def item_at(self, pos) -> int:
        for i, it in enumerate(self.layout().items):
            if it.rect.contains(QPointF(pos)):
                return i
        return -1

    def item_rect(self, i: int) -> QRectF:
        return self.layout().items[i].rect

    # -- events ------------------------------------------------------------------
    def showEvent(self, event) -> None:  # noqa: N802
        self._on_screen = True
        super().showEvent(event)

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        self._on_screen = False
        self._end_motion()
        super().hideEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        i = self.item_at(event.position())
        if i != self._hover:
            self._hover = i
            self._restyle()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover != -1:
            self._hover = -1
            self._restyle()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            i = self.item_at(event.position())
            if i != self._hover:
                self._hover = i
            self._pressed = i
            self._restyle()
            event.accept()
            return
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pressed, self._pressed = self._pressed, -1
            over = self.item_at(event.position())
            self._hover = over
            self._restyle()
            if pressed >= 0 and pressed == over and not self._specs[over].header:
                if self.selectable:
                    self.set_active_index(over)
                self.itemClicked.emit(over)
                self.clicked.emit(over)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        vertical = self.variant.startswith("vertical")
        back, forward = ((Qt.Key.Key_Up, Qt.Key.Key_Down) if vertical
                         else (Qt.Key.Key_Left, Qt.Key.Key_Right))
        plain = event.modifiers() in (Qt.KeyboardModifier.NoModifier,
                                      Qt.KeyboardModifier.KeypadModifier)
        if self.selectable and plain and event.key() in (back, forward, Qt.Key.Key_Home,
                                                        Qt.Key.Key_End):
            if event.key() in (back, forward):
                item = self._neighbour(-1 if event.key() == back else 1)
            else:
                items = self._selectable_items()
                item = items[0 if event.key() == Qt.Key.Key_Home else -1] if items else None
            if item is not None:
                self.set_active_index(item)
                if event.isAutoRepeat():
                    self._end_glide()       # (a key held down is faster than the glide)
            event.accept()      # (at the end too: the key is not the parent's to scroll with)
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._update_accessible()       # (the application may have set a name since)
        self.update(self._ring_area())
        super().focusInEvent(event)

    @while_alive
    def focusOutEvent(self, event) -> None:  # noqa: N802
        self.update(self._ring_area())
        super().focusOutEvent(event)

    # -- painting ------------------------------------------------------------------
    def _ring_rect(self, lay: MenuLayout) -> QRectF:
        """What the focus ring goes round: the active item, else the menu."""
        active = self._active_rect(lay)
        return snap(lay.box) if active is None else active

    def _ring_area(self) -> QRect:
        return self._ring_rect(self.layout()).toAlignedRect()

    def root_style(self) -> RootStyle:
        return resolve_root(self.variant, **({"attached": True} if self.attached else {}))

    def root_box(self) -> Box:
        r = self.root_style()
        return Box(background=r.background, color=r.color, border_width=r.border,
                   side_colors=current(r.border_colors, r.color), radius=r.radius,
                   shadows=r.shadows, font_px=_font_px())

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        lay = self.layout()
        exposed = Exposed(event.region())
        paint_box(p, lay.box, self.root_box(), exposed=exposed)
        active, active_rect = self._shown_active(), self._active_rect(lay)
        fpx = _font_px()

        def painted(it: ItemLayout) -> QRectF:
            # (an item of a vertical menu has a fixed width, and a long text leaves it)
            return it.rect.united(QRectF(it.text_x, it.text_top, it.width_text, fpx))
        styles = {i: self.item_style(i) for i in self._order
                  if exposed.meets(painted(lay.items[i]), fpx)}
        gliding = active is not None and self._glide is not None and self._glide.value != 0.0
        if gliding and exposed.meets(active_rect):      # under the contents of all the items
            self._paint_item_box(p, active, active_rect, self.item_style(active))
        for i, s in styles.items():
            # one item after the other: at 1.5 two of them share a column of pixels
            if not (gliding and i == active):
                self._paint_item_box(p, i, snap(lay.items[i].rect), s)
            self._paint_item_content(p, i, lay.items[i], s)
        if self.selectable and self.hasFocus():
            self._paint_focus_ring(p, self._ring_rect(lay))
        p.end()

    def _paint_focus_ring(self, p: QPainter, rect: QRectF) -> None:
        """A 1 px ring inside the borders of the active item (as an accordion's title has)."""
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_c("focusRingColor"), 1.0))
        p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), _px("borderRadius"),
                          _px("borderRadius"))
        p.restore()

    def _paint_item_box(self, p: QPainter, i: int, rect: QRectF, s: ItemStyle) -> None:
        """The item's background and borders at ``rect`` (whole px)."""
        bg, fg = self._bg[i].value, self._fg[i].value
        box = Box(background=bg, color=fg, border_width=s.border,
                  side_colors=current(s.border_colors, fg), radius=s.radius,
                  font_px=_font_px(), font_weight=s.weight)
        paint_box(p, rect, box, background=bg)

    def _paint_item_content(self, p: QPainter, i: int, it: ItemLayout, s: ItemStyle) -> None:
        """What is on the item's box: the divider, the icon, the dot and the text."""
        spec, fg, fpx = self._specs[i], self._fg[i].value, _font_px()
        if s.divider:
            self._paint_divider(p, it.rect, s)
        if it.icon is not None:
            self._paint_icon(p, it.icon, spec.icon, fg, s.icon_opacity)
        if spec.mark is not None:
            self._paint_mark(p, it.mark, spec.mark, 1.0)
        elif i in self._fading:
            self._paint_mark(p, it.mark, self._fading[i], self._fades[i].value)
        y = baseline(it.text_top, fpx, fpx, s.weight)
        p.setFont(font(fpx, s.weight))
        p.setPen(fg)
        draw_text(p, QPointF(it.text_x, y), spec.text)

    def _paint_mark(self, p: QPainter, rect: QRectF, mark: str, opacity: float) -> None:
        box = snap(rect)
        p.save()
        p.setOpacity(opacity)
        paint_box(p, box, Box(background=mark_colour(mark), color=CLEAR,
                              radius=min(box.width(), box.height()) / 2))
        p.restore()

    def _paint_divider(self, p: QPainter, rect: QRectF, s: ItemStyle) -> None:
        d = _divider_rect(rect, s)
        if d is not None:
            p.fillRect(snap(d), _c("dividerBackground"))

    def _paint_icon(self, p: QPainter, box: QRectF, name: str, fg: QColor,
                    opacity: float) -> None:
        size = round(_font_px())
        img = _icon.render(name, size, fg)
        p.save()
        p.setOpacity(opacity)
        p.drawImage(QPointF(box.x() + (box.width() - size) / 2, box.y()), img)
        p.restore()


def _divider_rect(rect: QRectF, s: ItemStyle) -> QRectF | None:
    size = _px("dividerSize")
    if s.divider == "right":
        return QRectF(rect.right() - size - s.border[1], rect.y() + s.border[0], size,
                      rect.height() - s.border[0] - s.border[2])
    if s.divider == "top":
        return QRectF(rect.x() + s.border[3], rect.y() + s.border[0],
                      rect.width() - s.border[3] - s.border[1], size)
    return None


# -- what the harness reads ------------------------------------------------------

def declared_transitions(widget: Menu) -> list[dict]:
    """Per item (``part`` m<i>), timing read back from the live animation where
    one exists (so a mutated table reaches both the declaration and the motion)."""
    out = []
    live = {}
    for i in range(widget.count()):
        live[(i, "background")] = widget._bg[i]
        live[(i, "color")] = widget._fg[i]
    for i in range(widget.count()):
        for spec in TRANSITIONS[widget.variant]:
            track = live.get((i, spec["property"]))
            if track is not None:
                curve = track.anim.easingCurve()
                duration = float(track.anim.duration())
            else:
                curve = easing_curve(T[spec["easing"]])
                duration = float(round(ms(T[spec["duration"]])))
            out.append({"part": f"m{i + 1}", "property": spec["property"],
                        "duration_ms": duration, "delay_ms": spec["delay_ms"],
                        "easing_type": curve.type().name, "bezier": bezier_of(curve)})
    return out


def item_css(s: ItemStyle, color: QColor, background: QColor) -> dict[str, str]:
    """An item part's style as the browser's computed values (harness part props);
    ``color`` / ``background`` are the (possibly mid-transition) painted values."""
    names = ("Top", "Right", "Bottom", "Left")
    out = {
        "color": css_colour(color), "backgroundColor": css_colour(background),
        "backgroundImage": "none", "boxShadow": "none", "opacity": "1",
        "fontWeight": str(s.weight), "fontSize": fmt_px(_font_px()),
        "borderTopLeftRadius": fmt_px(s.radius[0]), "borderTopRightRadius": fmt_px(s.radius[1]),
        "borderBottomRightRadius": fmt_px(s.radius[2]),
        "borderBottomLeftRadius": fmt_px(s.radius[3]),
    }
    for side, w, c, pad, mar in zip(names, s.border, current(s.border_colors, color), s.padding,
                                    s.margin):
        out[f"border{side}Width"] = fmt_px(w)
        out[f"border{side}Color"] = css_colour(c)
        out[f"padding{side}"] = fmt_px(pad)
        out[f"margin{side}"] = fmt_px(mar)
    return out


def measure(widget: Menu) -> dict:
    """Root style, item / divider / icon parts and the border box (widget coordinates)."""
    def rect(r: QRectF) -> dict:
        return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

    root = widget.root_style()
    names = ("Top", "Right", "Bottom", "Left")
    tl, tr, br, bl = radii(root.radius)
    rs = {**widget.root_box().css(), "minHeight": fmt_px(root.min_height),
          "borderTopRightRadius": fmt_px(tr),
          "borderBottomRightRadius": fmt_px(br),
          "borderBottomLeftRadius": fmt_px(bl)}
    for side, w, c in zip(names, root.border, current(root.border_colors, root.color)):
        rs[f"border{side}Width"] = fmt_px(w)
        rs[f"border{side}Color"] = css_colour(c)
    lay = widget.layout()
    parts = {}
    for i, it in enumerate(lay.items):
        if widget.is_item_hidden(i):
            continue
        s = widget.item_style(i)
        bg, fg = widget._bg[i].value, widget._fg[i].value  # mid-transition values
        parts[f"m{i + 1}"] = {"rect": rect(it.rect), "style": item_css(s, fg, bg)}
        d = _divider_rect(it.rect, s)
        if d is not None:
            parts[f"d{i + 1}"] = {"rect": rect(d), "style": plain_part({
                "color": css_colour(fg), "backgroundColor": css_colour(_c("dividerBackground"))})}
        if it.icon is not None:
            parts[f"i{i + 1}"] = {"rect": rect(it.icon), "style": plain_part({
                "color": css_colour(fg), "opacity": f"{s.icon_opacity:g}"})}
        mark = widget.item_mark(i)
        if mark is not None:
            corner = fmt_px(MARK_RADIUS_REM * _font_px())
            parts[f"l{i + 1}"] = {"rect": rect(it.mark), "style": plain_part({
                "color": css_colour(_c("white")), "backgroundColor": css_colour(mark_colour(mark)),
                "borderTopLeftRadius": corner, "borderTopRightRadius": corner})}
    return {"style": rs, "parts": parts, "box": rect(lay.box)}
