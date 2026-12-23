# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.grid`: rows and columns of a flexbox grid, flattened from
grid.css (and container.css for `ui grid container`).

Every visual value comes from ``TOKENS`` (the grid's LESS scope: site.variables
then grid.variables). Fomantic declares no transition or animation for a grid,
so there is no transition table.

A grid is a flex container (`flex-flow: row wrap`) whose children are `column`s
(`6.25%` wide unless an `N column` or `N wide` class says otherwise) or `row`s
(`100%` wide, each a flex container of columns). It paints nothing of its own
except `celled` / `divided` lines and coloured columns: what a reader sees is
where the columns sit and where their text goes. The negative `-1rem` margin
assumes the grid sits in a block with that much padding (a segment's `1em`):
``Grid`` is that containing block, ``padding`` wide, holding one grid.

Supported classes (anything else is refused, never ignored): on the grid
`N column`, `equal width`, `relaxed`, `very relaxed`, `divided`,
`vertically divided`, `celled`, `internally celled`, `padded`,
`horizontally padded`, `vertically padded`, `centered`, `left` / `center` /
`right aligned`, `top` / `middle` / `bottom aligned`, `container`; on a row
`N column`, `centered`, `divided`, `relaxed`, `very relaxed` and the aligned
classes; on a column `N wide`, `centered`, `left floated`, `right floated`, the
aligned classes and the colours.

The viewport rules take the viewport's width (``viewport_width``: a media query is a function
of the viewport, not of the grid's parent): `stackable` (below 768 px every column is as wide as
the grid and padded 1rem all round), `doubling` (a grid of N columns shows fewer per line on a
tablet and on a mobile screen), `mobile` / `tablet` / `computer reversed` (a row-reverse line),
`stackable mobile reversed` (column-reverse), `mobile` / `tablet` / `computer` / `large screen`
/ `widescreen only` (hidden: grid.css's `display: none` rules, `:not(.mobile)` exceptions and
all), `page` (side padding by device) and `N wide mobile` / `tablet` / `computer` / `large
screen` / `widescreen` (a column's width by device). Their combinations with the variants that
grid.css styles on their own (`celled`, `inverted`, `relaxed`, `padded`, `container`, ...) are
not ported and are refused, as is anything else not listed.

Layout is the CSS flexbox algorithm for the cases above: items are collected
into lines by their `width` (a percentage of the container, truncated to the
1/64 px LayoutUnit), lines share out free space by `flex-grow`
(`equal width`) or auto margins (`centered` / `floated` columns), then by
`justify-content`; a line is as tall as its tallest item and `stretch` items
fill it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt import container as _container
from fomantic_qt._box import (BoxWidget, Exposed, Shadow, draw_text, exposed_now, font, shadow_pad,
                              text_width)
from fomantic_qt._css import colour, mark_px, px_unit
from fomantic_qt.config import root_px
from fomantic_qt._snap import snap
from fomantic_qt._textflow import lu_floor, lu_round, wrap
from fomantic_qt.text import inline_box

__all__ = ["Grid", "Row", "Column", "TOKENS", "NUMBERS", "COLUMN_PCT", "WIDE_PCT", "COLOURS",
           "column_style", "row_style", "grid_style", "layout", "DEVICES", "bucket",
           "only_hidden", "ONLY_HIDDEN", "DOUBLING_TABLET", "DOUBLING_MOBILE", "page_gutter",
           "wide_device_applies", "reversed_applies", "reversed_direction"]

NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
           "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen")
# `.ui[class*="N column"].grid > .row > .column { width: ... }`, exactly as grid.css writes it.
COLUMN_PCT = ("100", "50", "33.33333333", "25", "20", "16.66666667", "14.28571429", "12.5",
              "11.11111111", "10", "9.09090909", "8.33333333", "7.69230769", "7.14285714",
              "6.66666667", "6.25")
# `[class*="N wide"].column { width: ... !important }`
WIDE_PCT = ("6.25", "12.5", "18.75", "25", "31.25", "37.5", "43.75", "50", "56.25", "62.5",
            "68.75", "75", "81.25", "87.5", "93.75", "100")
COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal", "blue",
           "violet", "purple", "pink", "brown", "grey", "black")

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "lineHeight": "1.4285em",               # the page's, which every column's text inherits
    "textColor": "rgba(0, 0, 0, 0.87)",
    "white": "#ffffff",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "solidBorderColor": "#d4d4d5",
    "gutterWidth": "2rem",
    "rowSpacing": "2rem",
    "relaxedGutterWidth": "3rem",
    "veryRelaxedGutterWidth": "5rem",
    "dividedBorder": "-1px 0px 0px 0px rgba(34, 36, 38, 0.15)",
    "verticallyDividedBorder": "0px -1px 0px 0px rgba(34, 36, 38, 0.15)",
    "celledWidth": "1px",
    "celledPadding": "1em",
    "celledRelaxedPadding": "1.5em",
    "celledVeryRelaxedPadding": "2em",
    "celledGridDivider": "0px 0px 0px 1px #d4d4d5",
    "celledRowDivider": "0px -1px 0px 0px #d4d4d5",
    "celledColumnDivider": "-1px 0px 0px 0px #d4d4d5",
    # the viewport's media queries: site.variables' breakpoints, and the `page` grid's side
    # padding in each of them (grid.variables' legacy @mobileGutter ... @widescreenMonitorGutter)
    "mobileBreakpoint": "320px",
    "tabletBreakpoint": "768px",
    "computerBreakpoint": "992px",
    "largeMonitorBreakpoint": "1200px",
    "widescreenMonitorBreakpoint": "1920px",
    "largestMobileScreen": "767.98px",
    "largestTabletScreen": "991.98px",
    "largestSmallMonitor": "1199.98px",
    "largestLargeMonitor": "1919.98px",
    "mobileGutter": "0",
    "tabletGutter": "2em",
    "computerGutter": "3%",
    "largeMonitorGutter": "15%",
    "widescreenMonitorGutter": "23%",
    "stackableRowSpacing": "2rem",
    "stackableGutter": "2rem",
    "primaryColor": "#2185d0", "secondaryColor": "#1b1c1d",
    "red": "#db2828", "orange": "#f2711c", "yellow": "#fbbd08", "olive": "#b5cc18",
    "green": "#21ba45", "teal": "#00b5ad", "blue": "#2185d0", "violet": "#6435c9",
    "purple": "#a333c8", "pink": "#e03997", "brown": "#a5673f", "grey": "#767676",
    "black": "#1b1c1d",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "celledColumnDivider", "celledGridDivider", "celledRowDivider", "celledWidth",
        "computerBreakpoint", "dividedBorder", "largeMonitorBreakpoint", "largestLargeMonitor",
        "largestMobileScreen", "largestSmallMonitor", "largestTabletScreen", "mobileBreakpoint",
        "tabletBreakpoint", "verticallyDividedBorder", "widescreenMonitorBreakpoint")


def _len(value: str) -> float:
    """'<n>px' / '<n>em' / '<n>rem' in px (the page's 14 px is both the em and the rem here)."""
    v = value.strip()
    base = root_px()
    for unit, mul in (("rem", base), ("em", base), ("px", px_unit(value))):
        if v.endswith(unit):
            return round(float(v[:-len(unit)]) * mul, 6)
    raise ValueError(f"not a length: {value!r}")


def _shadow(token: str) -> Shadow:
    """A token such as `-1px 0px 0px 0px rgba(34, 36, 38, 0.15)`: four lengths, then a colour."""
    x, y, blur, spread, rest = TOKENS[token].split(None, 4)
    return Shadow(*(_len(v) for v in (x, y, blur, spread)), colour(rest))


def pct_of(percent: str, base: float) -> float:
    """``percent`` % of ``base`` as Chromium resolves it: a float32 product, truncated to a
    LayoutUnit (a multiple of 1/64 px)."""
    v = np.float32(base) * np.float32(percent) / np.float32(100)
    return int(float(v) * 64) / 64


# -- the viewport: grid.css's media queries ----------------------------------------

DEVICES = ("mobile", "tablet", "computer", "large screen", "widescreen")
DEVICE_NUMBERS = {d: n for n, d in enumerate(DEVICES)}


def _bp(token: str) -> float:
    return _len(TOKENS[token])


def bucket(viewport_width: float) -> str:
    """Which of the five device ranges the viewport is in: `max-width: 767.98px`, 768 to
    991.98, 992 to 1199.98, 1200 to 1919.98 and `min-width: 1920px` (the bounds grid.css's
    `page`, `doubling`, `stackable` and `only` blocks share)."""
    if viewport_width <= _bp("largestMobileScreen"):
        return "mobile"
    if viewport_width <= _bp("largestTabletScreen"):
        return "tablet"
    if viewport_width <= _bp("largestSmallMonitor"):
        return "computer"
    if viewport_width <= _bp("largestLargeMonitor"):
        return "large screen"
    return "widescreen"


def wide_device_applies(device: str, viewport_width: float) -> bool:
    """Whether the `N wide <device>` rules of that device are in force. They are written with
    their own media queries: `mobile` starts at 320 px, and `computer` has no upper bound (it
    stays in force on a large and a wide screen, where the later blocks override it)."""
    b = bucket(viewport_width)
    if device == "mobile":
        return b == "mobile" and viewport_width >= _bp("mobileBreakpoint")
    if device == "computer":
        return viewport_width >= _bp("computerBreakpoint")
    return b == device


def reversed_applies(device: str, viewport_width: float) -> bool:
    """`<device> reversed`: the mobile and tablet queries are bounded, the computer one is not."""
    if device == "computer":
        return viewport_width >= _bp("computerBreakpoint")
    return bucket(viewport_width) == device


# `Only (Device)` in grid.css: in each device range, the `<word> only` elements that are hidden
# (`display: none !important`) unless they also carry the class named second. The exceptions are
# grid.css's own, including the ones that look like typos (a `large screen only` element is
# kept on a large screen by nothing but its `mobile` class, never by `large screen`).
ONLY_HIDDEN: dict[str, tuple[tuple[str, str], ...]] = {
    "mobile": (("tablet", "mobile"), ("computer", "mobile"), ("large screen", "mobile"),
               ("widescreen", "mobile")),
    "tablet": (("mobile", "tablet"), ("computer", "tablet"), ("large screen", "mobile"),
               ("widescreen", "mobile")),
    "computer": (("mobile", "computer"), ("tablet", "computer"), ("large screen", "mobile"),
                 ("widescreen", "mobile")),
    "large screen": (("mobile", "computer"), ("tablet", "computer"), ("widescreen", "mobile")),
    "widescreen": (("mobile", "computer"), ("tablet", "computer")),
}


def only_hidden(cls: str, viewport_width: float) -> bool:
    """Whether the `<device> only` classes of a grid, row or column hide it at this width."""
    return any(f"{word} only" in cls and not _tok(cls, exempt)
               for word, exempt in ONLY_HIDDEN[bucket(viewport_width)])


# `Doubling` in grid.css: the width (percent) of a column of an `N column` doubling grid or row
# on a tablet, and on a mobile screen when the grid is not also `stackable`.
# (indexed like NUMBERS; there is no rule for `one column`, whose columns are 100% anyway)
DOUBLING_TABLET = (None, "100", "50", "50", "33.33333333", "33.33333333", "33.33333333", "25",
                   "25", "20", "20", "16.66666667", "16.66666667", "14.28571429", "14.28571429",
                   "12.5")
DOUBLING_MOBILE = (None, "100", "50", "50", "50", "50", "50", "50", "33.33333333",
                   "33.33333333", "33.33333333", "33.33333333", "33.33333333", "25", "25", "25")


# -- the markup the library lays out ------------------------------------------

@dataclass(frozen=True)
class Column:
    """A `.column`: ``lines`` of text (one per `<br>`), ``cls`` the whole class attribute."""
    lines: tuple[str, ...]
    cls: str = "column"


@dataclass(frozen=True)
class Row:
    columns: tuple[Column, ...]
    cls: str = "row"


def _has(cls: str, needle: str) -> bool:
    """`[class*="needle"]`: a substring of the whole class attribute."""
    return needle in cls


def _tok(cls: str, token: str) -> bool:
    """`.token`: one class of the attribute."""
    return token in cls.split()


def _count(cls: str, noun: str) -> int | None:
    """The `N column` / `N wide` class the cascade applies (the last rule in grid.css wins)."""
    found = [i for i, n in enumerate(NUMBERS) if f"{n} {noun}" in cls]
    return found[-1] if found else None


_DEVICE_WORDS = {"mobile", "tablet", "computer", "large", "screen", "widescreen", "only"}
_GRID_OK = {"ui", "grid", "equal", "width", "relaxed", "very", "divided", "vertically",
            "celled", "internally", "padded", "horizontally", "centered", "left", "center",
            "right", "aligned", "top", "middle", "bottom", "container", "column", *NUMBERS,
            "stackable", "doubling", "reversed", "page", *_DEVICE_WORDS}
_ROW_OK = {"row", "column", "centered", "divided", "relaxed", "very", "left", "center",
           "right", "aligned", "top", "middle", "bottom", *NUMBERS, "doubling", "reversed",
           *_DEVICE_WORDS}
_COLUMN_OK = {"column", "wide", "centered", "left", "right", "floated", "center", "aligned",
              "top", "middle", "bottom", *NUMBERS, *COLOURS, *_DEVICE_WORDS}


def _check(cls: str, ok: set[str], what: str) -> None:
    bad = sorted(set(cls.split()) - ok)
    if bad:
        raise ValueError(f"unsupported {what} class {bad} in {cls!r}")


def _check_viewport(cls: str) -> None:
    """Refuse a viewport variant combined with a variant that grid.css styles on its own and
    this port does not model together (a combination silently laid out as if the other class
    were absent would be a wrong answer that looks right)."""
    layout = [w for w in ("stackable", "doubling", "page") if _tok(cls, w)]
    if _has(cls, "reversed"):
        rest = cls
        for device in DEVICES[:3]:      # `reversed` is a viewport rule: it names its device
            rest = rest.replace(f"{device} vertically reversed", "").replace(
                f"{device} reversed", "")
        if "reversed" in rest:
            raise ValueError(f"`reversed` needs a device (mobile, tablet or computer) in {cls!r}")
        layout.append("reversed")
    if not layout:
        return
    clash = [w for w in ("celled", "container", "relaxed") if _tok(cls, w)]
    clash += [w for w in ("internally celled", "padded", "very relaxed", "vertically divided")
              if _has(cls, w)]
    if _tok(cls, "divided") and not _has(cls, "vertically divided") and layout != ["reversed"]:
        clash.append("divided")
    if _tok(cls, "page") and _tok(cls, "stackable"):
        clash.append("page + stackable")
    if clash:
        raise ValueError(f"{' / '.join(layout)} is not ported together with {sorted(clash)} "
                         f"in {cls!r}")


# -- the cascade, flattened -----------------------------------------------------

@dataclass
class GridStyle:
    margin_top: float
    margin_bottom: float
    margin_left: float | None        # None: `auto` (a container is centred)
    margin_right: float | None
    width: float | None              # None: `auto`, the containing block less the margins
    max_width: str
    justify: str                     # computed `justify-content`
    text_align: str
    shadows: list[Shadow]
    celled: bool = False
    hidden: bool = False             # `display: none` (a `<device> only` rule)
    direction: str = "row"           # computed `flex-direction`
    pad_left: float = 0.0            # a `page` grid's side padding
    pad_right: float = 0.0


@dataclass
class NodeStyle:
    """A row's or a column's computed style."""
    padding: tuple[float, float, float, float]       # top right bottom left
    margin_top: float
    margin_bottom: float
    margin_left: float | None                        # None: `auto`
    margin_right: float | None
    pct: str                                         # the `width`, as a percentage of the parent
    text_align: str
    align_self: str                                  # computed value
    justify: str = "normal"                          # a row's `justify-content`
    grow: float = 0.0
    background: QColor | None = None
    color: QColor = field(default_factory=lambda: colour(TOKENS["textColor"]))
    shadows: list[Shadow] = field(default_factory=list)
    has_line: bool = False                           # a vertically divided row has a `::before`
    line: Shadow | None = None                       # ... whose shadow (none on the first row)
    line_margin: float = 0.0                         # its left and right margin
    hidden: bool = False                             # `display: none` (a `<device> only` rule)
    direction: str = "row"                           # a row's computed `flex-direction`


def page_gutter(device: str, containing_width: float) -> float:
    """A `page` grid's side padding in a device range: the legacy `@<device>Gutter` variable,
    a length or a percentage of the containing block's width."""
    key = {"mobile": "mobileGutter", "tablet": "tabletGutter", "computer": "computerGutter",
           "large screen": "largeMonitorGutter", "widescreen": "widescreenMonitorGutter"}[device]
    v = TOKENS[key]
    if v.endswith("%"):
        return pct_of(v[:-1], containing_width)
    return 0.0 if v == "0" else _len(v)


def reversed_direction(cls: str, viewport_width: float, node: str) -> str:
    """The computed `flex-direction` the `<device> reversed` classes give a grid (``node``
    "grid") or a row ("row"): `row-reverse` for the grid and its rows, `column-reverse` for a
    `<device> vertically reversed` or a `stackable mobile reversed` grid (its rows keep
    `row-reverse`); a row's own `<device> reversed` reverses that row."""
    if node == "grid":
        for device in DEVICES[:3]:
            if reversed_applies(device, viewport_width):
                if _has(cls, f"{device} vertically reversed"):
                    return "column-reverse"
        if (_tok(cls, "stackable") and _has(cls, "mobile reversed")
                and reversed_applies("mobile", viewport_width)):
            return "column-reverse"
    for device in DEVICES[:3]:
        if reversed_applies(device, viewport_width) and _has(cls, f"{device} reversed"):
            return "row-reverse"
    return "row"


def grid_style(cls: str, available_width: float = 1369.0,
               viewport_width: float = 1401.0) -> GridStyle:
    _check(cls, _GRID_OK, "grid")
    _check_viewport(cls)
    T = TOKENS
    very = _has(cls, "very relaxed")
    relaxed = _tok(cls, "relaxed")
    gx = _len(T["veryRelaxedGutterWidth"] if very else T["relaxedGutterWidth"] if relaxed
              else T["gutterWidth"]) / 2
    gy = _len(T["rowSpacing"]) / 2
    mt = mb = -gy
    ml = mr = -gx
    celled = _tok(cls, "celled")
    internally = _has(cls, "internally celled")
    vertical_pad = _has(cls, "vertically padded")
    horizontal_pad = _has(cls, "horizontally padded")
    if _tok(cls, "padded") and not _tok(cls, "vertically") and not _tok(cls, "horizontally"):
        mt = mb = ml = mr = 0.0
    if horizontal_pad:
        ml = mr = 0.0
    if vertical_pad:
        mt = mb = 0.0
    width: float | None = None
    max_width = "none"
    if celled:                                    # `.ui.celled.grid { width: 100%; margin: 1em 0 }`
        mt = mb = _len(T["celledPadding"])
        ml = mr = 0.0
        width = available_width
    if internally:
        mt = mb = ml = mr = 0.0
    if _tok(cls, "container"):
        bp = _container.breakpoint(viewport_width)
        gutter = _len(T["veryRelaxedGutterWidth"] if very else T["relaxedGutterWidth"]
                      if relaxed else T["gutterWidth"])
        max_width = "100%"
        if bp == "mobile":                        # `width: auto`, the container's `1em` margins
            ml = mr = _len("1em")
            width = None
        else:
            width = lu_floor(min(_len(_container.TOKENS[bp + "Width"]) + gutter,
                                 available_width))
            ml = mr = None                        # `margin: auto`
    pad_l = pad_r = 0.0
    if _tok(cls, "page"):          # `width: auto`, no margins, the side padding of the device
        ml = mr = 0.0
        width = None
        pad_l = pad_r = page_gutter(bucket(viewport_width), available_width)
    centered = _tok(cls, "centered")
    justify = "center" if centered or _has(cls, "center aligned") else "normal"
    shadows = []
    if celled and not internally:
        shadows.append(_shadow("celledGridDivider"))
    return GridStyle(mt, mb, ml, mr, width, max_width, justify,
                     "center" if centered else "start", shadows, celled,
                     hidden=only_hidden(cls, viewport_width),
                     direction=reversed_direction(cls, viewport_width, "grid"),
                     pad_left=pad_l, pad_right=pad_r)


def _aligned(cls: str, word: str) -> bool:
    return _has(cls, f"{word} aligned")


def _align(g: str, r: str | None, c: str, word: str) -> bool:
    return _aligned(g, word) or (r is not None and _aligned(r, word)) or _aligned(c, word)


def column_style(g: str, r: str | None, c: str, first: bool, only: bool,
                 first_row: bool = False, viewport_width: float = 1401.0,
                 last: bool = False) -> NodeStyle:
    """grid.css's cascade for one column.

    ``g`` / ``r`` / ``c``: the class attributes of the grid, the row the column is in (None
    for a column directly in the grid) and the column; ``first`` / ``only`` / ``last``:
    `:first-child` / `:only-child` / `:last-child` among its parent's children; ``first_row``:
    its row is `:first-child`; ``viewport_width``: what the media queries are evaluated at.
    """
    _check(c, _COLUMN_OK, "column")
    if r is not None:
        _check(r, _ROW_OK, "row")
    _check_viewport(g)
    T = TOKENS
    vw = viewport_width
    dev = bucket(vw)
    in_row = r is not None
    celled = _tok(g, "celled")
    # width
    pct = "6.25"
    if only:
        pct = "100"
    n = _count(g, "column")
    if n is not None:
        pct = COLUMN_PCT[n]
    nr = _count(r, "column") if in_row else None
    if nr is not None:
        pct = COLUMN_PCT[nr]
    w = _count(c, "wide")
    if w is not None:
        pct = WIDE_PCT[w]
    for device in DEVICES:          # `N wide <device>`: later blocks override earlier ones
        wd = _count(c, f"wide {device}")
        if wd is not None and wide_device_applies(device, vw):
            pct = WIDE_PCT[wd]
    # `doubling` (more specific than every rule above) on a tablet, and on a mobile screen
    # unless the grid is `stackable`
    dbl_g, dbl_r = _tok(g, "doubling"), in_row and _tok(r, "doubling")
    table = {"tablet": DOUBLING_TABLET, "mobile": DOUBLING_MOBILE}.get(dev)
    doubling = bool(table) and (dbl_g or dbl_r)
    if table and dbl_g and not (dev == "mobile" and _tok(g, "stackable")):
        if n is not None and table[n] is not None:
            pct = table[n]
    if table and dbl_r and nr is not None and table[nr] is not None:
        pct = table[nr]
    stacked = _tok(g, "stackable") and dev == "mobile"
    if stacked:
        pct = "100"
    # padding and margins
    very = _has(g, "very relaxed") or (in_row and _has(r, "very relaxed"))
    relaxed = _tok(g, "relaxed") or (in_row and _tok(r, "relaxed"))
    px_ = _len(T["veryRelaxedGutterWidth"] if very else T["relaxedGutterWidth"] if relaxed
               else T["gutterWidth"]) / 2
    py = 0.0 if in_row else _len(T["rowSpacing"]) / 2
    mt = mb = 0.0
    vdiv = _has(g, "vertically divided")
    if vdiv:
        mt = mb = _len(T["rowSpacing"]) / 2
        py = 0.0
        if in_row and first_row:
            mt = 0.0
    pt = pb = py
    pl = pr = px_
    if celled:
        pad = _len(T["celledVeryRelaxedPadding"] if very else T["celledRelaxedPadding"]
                   if relaxed else T["celledPadding"])
        pt = pb = pl = pr = pad
    # text-align and align-self
    text_align = "start"
    if _tok(g, "centered") and not (_tok(c, "aligned") or _tok(c, "justified")):
        text_align = "left"
    elif in_row and _tok(r, "centered") and not (_tok(c, "aligned") or _tok(c, "justified")):
        text_align = "left"
    else:
        for word in ("left", "center", "right"):
            if _align(g, r, c, word):
                text_align = word
    align_self = "auto"
    for word, value in (("top", "flex-start"), ("middle", "center"), ("bottom", "flex-end")):
        if _align(g, r, c, word):
            align_self = value
    # margins that absorb free space
    ml: float | None = 0.0
    mr: float | None = 0.0
    if _tok(c, "centered"):
        ml = mr = None
    if _has(c, "left floated"):
        mr = None
    if _has(c, "right floated"):
        ml = None
    # shadows
    shadows: list[Shadow] = []
    reversed_g = any(reversed_applies(d, vw) and _has(g, f"{d} reversed") for d in DEVICES[:3])
    if _tok(g, "divided") and not vdiv and not first:
        shadows.append(_shadow("dividedBorder"))
    if reversed_g and _tok(g, "divided") and not vdiv:
        # the line moves to the other side of the order: every column but the LAST has one
        shadows = [] if last else [_shadow("dividedBorder")]
    if in_row and _tok(r, "divided") and not first:
        shadows.append(_shadow("dividedBorder"))
    if celled and not first:
        shadows = [_shadow("celledColumnDivider")]
    if doubling and in_row:
        pt = pb = _len(T["rowSpacing"]) / 2           # `padding-top / -bottom: 1rem !important`
        shadows = []
        mt = mb = 0.0
        if not (ml is None or mr is None):
            ml = mr = 0.0
    if stacked:               # `width: 100%; margin: 0; box-shadow: none; padding: 1rem 1rem`
        pt = pb = _len(T["stackableRowSpacing"]) / 2
        pl = pr = _len(T["stackableGutter"]) / 2
        mt = mb = 0.0
        ml = mr = 0.0
        shadows = []
    # colour
    background, colour_ = None, colour(T["textColor"])
    for name in COLOURS:
        if _tok(c, name):
            background = colour(T[{"primary": "primaryColor",
                                   "secondary": "secondaryColor"}.get(name, name)])
            colour_ = colour(T["white"])
    grow = 1.0 if (_has(g, "equal width") or (in_row and _has(r, "equal width"))) \
        and not _tok(c, "wide") else 0.0
    return NodeStyle((pt, pr, pb, pl), mt, mb, ml, mr, pct, text_align, align_self,
                     grow=grow, background=background, color=colour_, shadows=shadows,
                     hidden=only_hidden(c, vw))


def row_style(g: str, r: str, first: bool, grid_justify: str, grid_text_align: str,
              viewport_width: float = 1401.0) -> NodeStyle:
    """grid.css's cascade for one row (``first``: it is the grid's `:first-child`)."""
    _check(r, _ROW_OK, "row")
    _check_viewport(g)
    T = TOKENS
    vw = viewport_width
    dev = bucket(vw)
    py = _len(T["rowSpacing"]) / 2
    if dev in ("mobile", "tablet") and (_tok(g, "doubling") or _tok(r, "doubling")):
        py = 0.0                                      # `margin: 0 !important; padding: 0 !important`
    if _tok(g, "stackable") and dev == "mobile":
        py = 0.0                                      # `.ui.stackable.grid:not(.vertically) > .row`
    celled = _tok(g, "celled")
    shadows: list[Shadow] = []
    if celled:
        py = 0.0
        if not (_has(g, "internally celled") and first):
            shadows.append(_shadow("celledRowDivider"))
    centered = _tok(r, "centered")
    justify = "center" if centered else grid_justify
    text_align = "center" if centered else grid_text_align
    has_line = _has(g, "vertically divided")
    line = _shadow("verticallyDividedBorder") if has_line and not first else None
    very = _has(g, "very relaxed")
    relaxed = _tok(g, "relaxed")
    line_margin = _len(T["veryRelaxedGutterWidth"] if very else T["relaxedGutterWidth"]
                       if relaxed else T["gutterWidth"]) / 2
    direction = "row-reverse" if "row-reverse" in (reversed_direction(g, vw, "row"),
                                                   reversed_direction(r, vw, "row")) else "row"
    return NodeStyle((py, 0.0, py, 0.0), 0.0, 0.0, 0.0, 0.0, "100", text_align, "auto",
                     justify=justify, shadows=shadows, has_line=has_line, line=line,
                     line_margin=line_margin, hidden=only_hidden(r, vw), direction=direction)


# -- layout ----------------------------------------------------------------------

@dataclass
class Placed:
    """A laid-out column or row: its border box in its container's content coordinates."""
    x: float
    y: float
    width: float
    height: float
    style: NodeStyle
    cls: str
    kind: str = "column"                                   # `row` or `column`
    margin_left: float = 0.0                               # the used margins (an `auto` one resolved)
    margin_right: float = 0.0
    lines: list[list[str]] = field(default_factory=list)   # a column: wrapped lines per source line
    children: list[Placed] = field(default_factory=list)   # a row: its columns
    text_x: list[float] = field(default_factory=list)      # a column: the left of each line
    line_h: float = 20.0
    collapsed: bool = False    # no box at all: it, or an ancestor, is `display: none`


@dataclass
class _Item:
    style: NodeStyle
    main: float
    height_of: object          # callable(width) -> border-box height
    ml: float | None = 0.0
    mr: float | None = 0.0
    payload: object = None
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    ml_used: float = 0.0
    mr_used: float = 0.0


def _flex_column_reverse(items: list[_Item], width: float) -> float:
    """`flex-direction: column-reverse` of an auto-height container: one line, the items
    stacked from the bottom, so the last one is on top; the cross axis is the horizontal one
    (an item keeps its own `width`, starting at its left margin)."""
    heights = [i.height_of(i.main) for i in items]
    y = 0.0
    for h, i in reversed(list(zip(heights, items, strict=True))):
        free = width - i.main - (i.ml or 0.0) - (i.mr or 0.0)
        autos = (i.ml is None) + (i.mr is None)
        share = lu_floor(free / autos) if autos and free > 0 else 0.0
        i.ml_used = share if i.ml is None else i.ml
        i.mr_used = share if i.mr is None else i.mr
        i.x, i.w, i.h = i.ml_used, i.main, h
        i.y = y + i.style.margin_top
        y += h + i.style.margin_top + i.style.margin_bottom
    return y


def flex(items: list[_Item], width: float, justify: str, direction: str = "row") -> float:
    """CSS flexbox for a `flex-flow: row wrap` container: positions every item (``x`` /
    ``y`` / ``w`` / ``h`` in the container's content box) and returns the content height.

    ``direction``: `row-reverse` fills each line from the right (the lines still stack from
    the top, and `justify-content: normal` is `flex-start`: the right edge); `column-reverse`
    stacks every item in one column, the last on top."""
    if direction == "column-reverse":
        return _flex_column_reverse(items, width)
    lines: list[list[_Item]] = []
    used = 0.0
    for it in items:
        outer = it.main + (it.ml or 0.0) + (it.mr or 0.0)
        if lines and used + outer <= width + 1e-9:
            lines[-1].append(it)
            used += outer
        else:
            lines.append([it])
            used = outer
    y = 0.0
    for line in lines:
        total = sum(i.main + (i.ml or 0.0) + (i.mr or 0.0) for i in line)
        free = width - total
        grow = sum(i.style.grow for i in line)
        if grow > 0 and free > 0:
            for i in line:
                i.main += lu_floor(free * i.style.grow / grow)
            free = width - sum(i.main + (i.ml or 0.0) + (i.mr or 0.0) for i in line)
        autos = sum((i.ml is None) + (i.mr is None) for i in line)
        if autos and free > 0:
            share = lu_floor(free / autos)
            for i in line:
                i.ml_used = share if i.ml is None else i.ml
                i.mr_used = share if i.mr is None else i.mr
            free = 0.0
        else:
            for i in line:
                i.ml_used = 0.0 if i.ml is None else i.ml
                i.mr_used = 0.0 if i.mr is None else i.mr
        x = lu_floor(free / 2) if justify == "center" and free > 0 else 0.0
        if direction == "row-reverse":
            if justify != "center":
                x = free                    # packed against the main-start edge: the right
            line_in_order = line[::-1]      # the first item is the rightmost
        else:
            line_in_order = line
        for i in line_in_order:
            x += i.ml_used
            i.x, i.w = x, i.main
            x += i.main + i.mr_used
        heights = [i.height_of(i.w) for i in line]
        cross = max(h + i.style.margin_top + i.style.margin_bottom for h, i in zip(heights, line))
        for h, i in zip(heights, line):
            outer_h = h + i.style.margin_top + i.style.margin_bottom
            if i.style.align_self in ("auto", "stretch"):
                i.h, i.y = cross - i.style.margin_top - i.style.margin_bottom, y + i.style.margin_top
            elif i.style.align_self == "flex-start":
                i.h, i.y = h, y + i.style.margin_top
            elif i.style.align_self == "center":
                i.h, i.y = h, y + lu_floor((cross - outer_h) / 2) + i.style.margin_top
            else:
                i.h, i.y = h, y + cross - i.style.margin_bottom - h
        y += cross
    return y


def _line_height() -> float:
    return lu_round(_len(TOKENS["lineHeight"]))


def _column_layout(style: NodeStyle, c: Column, width: float) -> Placed:
    """A column at a given border-box width: its wrapped text and the height that makes."""
    pl, pr = style.padding[3], style.padding[1]
    content = width - pl - pr
    fs = _len(TOKENS["emSize"])
    lh = _line_height()
    wrapped = [wrap(t, content, fs, 400) or [""] for t in c.lines]
    n = sum(len(w) for w in wrapped)
    height = style.padding[0] + n * lh + style.padding[2]
    p = Placed(0.0, 0.0, width, height, style, c.cls, kind="column", lines=wrapped, line_h=lh)
    for group in wrapped:
        for line in group:
            tw = text_width(line, fs, 400) if line else 0.0
            if style.text_align == "center":
                x = pl + lu_floor((content - tw) / 2)
            elif style.text_align == "right":
                x = pl + content - tw
            else:
                x = pl
            p.text_x.append(x)
    return p


def _column_items(g: str, r: str | None, cols: tuple[Column, ...], width: float,
                  first_row: bool, viewport_width: float) -> list[_Item]:
    items = []
    only = len(cols) == 1
    for i, c in enumerate(cols):
        st = column_style(g, r, c.cls, first=i == 0, only=only, first_row=first_row,
                          viewport_width=viewport_width, last=i == len(cols) - 1)
        main = pct_of(st.pct, width)
        pad_x = st.padding[1] + st.padding[3]
        main = max(main, pad_x)
        items.append(_Item(st, main, lambda w, st=st, c=c: _column_layout(st, c, w).height,
                           st.margin_left, st.margin_right, payload=c))
    return items


def _collapsed(style: NodeStyle, cls: str, kind: str = "column",
               children: list[Placed] | None = None) -> Placed:
    """A box that is not rendered (`display: none`, or inside such): zero size, no text."""
    return Placed(0.0, 0.0, 0.0, 0.0, style, cls, kind=kind, children=children or [],
                  collapsed=True)


def _lay_columns(g: str, r: str | None, cols: tuple[Column, ...], width: float, justify: str,
                 first_row: bool, viewport_width: float = 1401.0, direction: str = "row",
                 hidden: bool = False) -> tuple[list[Placed], float]:
    """The columns of one row (or of the grid itself) in DOM order. A hidden column (or every
    column of a hidden row, ``hidden``) takes no part in the flex layout."""
    items = _column_items(g, r, cols, width, first_row, viewport_width)
    visible = [] if hidden else [it for it in items if not it.style.hidden]
    height = flex(visible, width, justify, direction)
    placed = []
    for it in items:
        if hidden or it.style.hidden:
            placed.append(_collapsed(it.style, it.payload.cls))
            continue
        p = _column_layout(it.style, it.payload, it.w)
        p.x, p.y, p.width, p.height = it.x, it.y, it.w, it.h
        p.margin_left, p.margin_right = it.ml_used, it.mr_used
        placed.append(p)
    return placed, height


def layout(cls: str, children: tuple[Row | Column, ...], available_width: float = 1369.0,
           viewport_width: float = 1401.0, padding: float | None = None):
    """(grid style, the grid's border box as (x, y, width, height) in the containing block's
    own coordinates, placed children in grid coordinates, the containing block's height)."""
    padding = root_px() if padding is None else padding
    gs = grid_style(cls, available_width - 2 * padding, viewport_width)
    vw = viewport_width
    avail = available_width - 2 * padding
    ml = gs.margin_left
    mr = gs.margin_right
    if gs.width is not None:
        width = gs.width
    else:
        width = avail - (ml or 0.0) - (mr or 0.0)
    width = lu_floor(width)
    if ml is None:                                  # `margin: auto`
        ml = lu_floor((avail - width) / 2)
    gx = padding + ml
    # the children's containing block: the grid's content box (a `page` grid has side padding)
    inner = width - gs.pad_left - gs.pad_right
    items: list[_Item] = []
    n = len(children)
    for idx, ch in enumerate(children):
        if isinstance(ch, Row):
            rs = row_style(cls, ch.cls, first=idx == 0, grid_justify=gs.justify,
                           grid_text_align=gs.text_align, viewport_width=vw)
            first_row = idx == 0

            def rh(w, ch=ch, rs=rs, first_row=first_row):
                placed, h = _lay_columns(cls, ch.cls, ch.columns, w, rs.justify, first_row, vw,
                                         rs.direction)
                return rs.padding[0] + h + rs.padding[2]
            items.append(_Item(rs, inner, rh, 0.0, 0.0, payload=ch))
        else:
            cs = column_style(cls, None, ch.cls, first=idx == 0, only=n == 1,
                              viewport_width=vw, last=idx == n - 1)
            main = max(pct_of(cs.pct, inner), cs.padding[1] + cs.padding[3])
            items.append(_Item(cs, main, lambda w, cs=cs, ch=ch: _column_layout(cs, ch, w).height,
                               cs.margin_left, cs.margin_right, payload=ch))
    visible = [] if gs.hidden else [it for it in items if not it.style.hidden]
    height = flex(visible, inner, gs.justify, gs.direction)
    placed: list[Placed] = []
    for idx, it in enumerate(items):
        if isinstance(it.payload, Row):
            rs = it.style
            gone = gs.hidden or rs.hidden
            cols, _ = _lay_columns(cls, it.payload.cls, it.payload.columns, it.w, rs.justify,
                                   idx == 0, vw, rs.direction, hidden=gone)
            for c in cols:
                c.y += rs.padding[0]
                c.x += rs.padding[3]
                # a column stretches to its line, which is inside the row's padding
            if gone:
                p = _collapsed(rs, it.payload.cls, "row", cols)
            else:
                p = Placed(it.x, it.y, it.w, it.h, rs, it.payload.cls, kind="row", children=cols)
        elif gs.hidden or it.style.hidden:
            p = _collapsed(it.style, it.payload.cls)
        else:
            p = _column_layout(it.style, it.payload, it.w)
            p.x, p.y, p.width, p.height = it.x, it.y, it.w, it.h
            p.margin_left, p.margin_right = it.ml_used, it.mr_used
        if not p.collapsed:
            p.x += gs.pad_left
        placed.append(p)
    if gs.hidden:                                   # no box, no margins: only the containing block
        return gs, (gx, padding, 0.0, 0.0), placed, 2 * padding
    top = padding + gs.margin_top
    return gs, (gx, top, width, height), placed, top + height + gs.margin_bottom + padding


class Grid(BoxWidget):
    """A containing block (``padding`` px all round) holding one `.ui.grid`."""

    def __init__(self, children: tuple[Row | Column, ...], cls: str = "ui grid",
                 available_width: float = 1369.0, viewport_width: float = 1401.0,
                 padding: float | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.cls = cls
        self.children_spec = tuple(children)
        self.params = dict(available_width=available_width, viewport_width=viewport_width,
                           padding=padding)
        self._cached = None
        self.layout_now()   # validate early

    def state(self) -> str:
        return "default"

    def layout_now(self):
        if self._cached is None:
            self._cached = layout(self.cls, self.children_spec, **self.params)
        return self._cached

    def box_dict(self) -> dict:
        return {"x": 0.0, "y": 0.0, "width": self.params["available_width"],
                "height": self.layout_now()[3]}

    def sizeHint(self) -> QSize:
        return QSize(math.ceil(self.params["available_width"]), math.ceil(self.layout_now()[3]))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- painting ----------------------------------------------------------------
    def _paint_shadows(self, p: QPainter, rect: QRectF, shadows: list[Shadow]) -> None:
        box = snap(rect)
        for sh in reversed(shadows):
            r = snap(rect.translated(sh.x, sh.y).adjusted(-sh.spread, -sh.spread,
                                                          sh.spread, sh.spread))
            path = QPainterPath()
            path.addRect(r)
            hole = QPainterPath()
            hole.addRect(box)
            p.fillPath(path.subtracted(hole), sh.colour)

    def _paint_column(self, p: QPainter, c: Placed, ox: float, oy: float) -> None:
        rect = QRectF(ox + c.x, oy + c.y, c.width, c.height)
        self._paint_shadows(p, rect, c.style.shadows)
        if c.style.background is not None:
            p.fillRect(snap(rect), c.style.background)
        fs = _len(TOKENS["emSize"])
        asc, desc = inline_box(fs)
        base = math.floor((c.line_h - (asc + desc)) / 2) + asc
        p.setFont(font(fs, 400))
        p.setPen(c.style.color)
        top = rect.y() + c.style.padding[0]
        flat = [line for group in c.lines for line in group]
        exposed = exposed_now()
        for i, line in enumerate(flat):
            if line and exposed.meets_text(rect.x() + c.text_x[i], top + i * c.line_h + base, line,
                                           fs, 400):
                draw_text(p, QPointF(rect.x() + c.text_x[i], top + i * c.line_h + base), line)

    def _shows(self, exposed: Exposed, c: Placed, ox: float, oy: float) -> bool:
        """Whether column ``c`` can have ink in the exposed part: its box with its divider lines, or
        a line of text (a long word can leave the box at the side)."""
        reach = max(map(shadow_pad, c.style.shadows), default=1)
        at = QRectF(ox + c.x, oy + c.y, c.width, c.height)
        if exposed.meets(at, reach):
            return True
        fs = _len(TOKENS["emSize"])
        lines = [line for group in c.lines for line in group]
        return (exposed.meets(QRectF(0.0, at.y(), self.width(), c.height), fs)
                and any(exposed.meets(QRectF(at.x() + x, at.y(), text_width(line, fs, 400), c.height),
                                      fs) for x, line in zip(c.text_x, lines)))

    @paints
    def paintEvent(self, event) -> None:
        gs, (gx, gy, gw, gh), placed, _ = self.layout_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        if gs.hidden:                       # `display: none`: nothing is painted
            p.end()
            return
        self._paint_shadows(p, QRectF(gx, gy, gw, gh), gs.shadows)
        exposed = Exposed(event.region())
        for ch in placed:
            if ch.collapsed:
                continue
            if ch.kind == "row":
                rect = QRectF(gx + ch.x, gy + ch.y, ch.width, ch.height)
                if exposed.meets(rect, max(map(shadow_pad, ch.style.shadows), default=1)):
                    self._paint_shadows(p, rect, ch.style.shadows)
                if ch.style.line is not None and exposed.meets(
                        QRectF(rect.x(), rect.y(), rect.width(), 1.0), shadow_pad(ch.style.line)):
                    m = ch.style.line_margin
                    self._paint_shadows(p, QRectF(rect.x() + m, rect.y(), ch.width - 2 * m, 1.0),
                                        [ch.style.line])
                for c in ch.children:
                    if not c.collapsed and self._shows(exposed, c, rect.x(), rect.y()):
                        self._paint_column(p, c, rect.x(), rect.y())
            elif self._shows(exposed, ch, gx, gy):
                self._paint_column(p, ch, gx, gy)
        p.end()
