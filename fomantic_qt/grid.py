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
aligned classes and the colours. The breakpoint-only variants (`stackable`,
`doubling`, `reversed`, `only`, `page`, `N wide mobile` and its siblings) are
viewport rules the harness cannot compare, and are refused.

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

from fomantic_qt import container as _container
from fomantic_qt._box import BoxWidget, Shadow, font, text_width
from fomantic_qt._css import colour, css_colour
from fomantic_qt._snap import snap
from fomantic_qt._textflow import lu_floor, lu_round, wrap
from fomantic_qt.text import inline_box
from harness.values import parse_box_shadow

__all__ = ["Grid", "Row", "Column", "TOKENS", "NUMBERS", "COLUMN_PCT", "WIDE_PCT", "COLOURS",
           "column_style", "row_style", "grid_style", "layout"]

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
    "primaryColor": "#2185d0", "secondaryColor": "#1b1c1d",
    "red": "#db2828", "orange": "#f2711c", "yellow": "#fbbd08", "olive": "#b5cc18",
    "green": "#21ba45", "teal": "#00b5ad", "blue": "#2185d0", "violet": "#6435c9",
    "purple": "#a333c8", "pink": "#e03997", "brown": "#a5673f", "grey": "#767676",
    "black": "#1b1c1d",
}


def _len(value: str) -> float:
    """'<n>px' / '<n>em' / '<n>rem' in px (the page's 14 px is both the em and the rem here)."""
    v = value.strip()
    base = float(TOKENS["emSize"][:-2])
    for unit, mul in (("rem", base), ("em", base), ("px", 1.0)):
        if v.endswith(unit):
            return round(float(v[:-len(unit)]) * mul, 6)
    raise ValueError(f"not a length: {value!r}")


def _shadow(token: str) -> Shadow:
    (_, x, y, blur, spread, rgba), = parse_box_shadow(TOKENS[token])
    c = QColor(rgba[0], rgba[1], rgba[2])
    c.setAlphaF(rgba[3])
    return Shadow(x, y, blur, spread, c)


def pct_of(percent: str, base: float) -> float:
    """``percent`` % of ``base`` as Chromium resolves it: a float32 product, truncated to a
    LayoutUnit (a multiple of 1/64 px)."""
    v = np.float32(base) * np.float32(percent) / np.float32(100)
    return int(float(v) * 64) / 64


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


_GRID_OK = {"ui", "grid", "equal", "width", "relaxed", "very", "divided", "vertically",
            "celled", "internally", "padded", "horizontally", "centered", "left", "center",
            "right", "aligned", "top", "middle", "bottom", "container", "column", *NUMBERS}
_ROW_OK = {"row", "column", "centered", "divided", "relaxed", "very", "left", "center",
           "right", "aligned", "top", "middle", "bottom", *NUMBERS}
_COLUMN_OK = {"column", "wide", "centered", "left", "right", "floated", "center", "aligned",
              "top", "middle", "bottom", *NUMBERS, *COLOURS}


def _check(cls: str, ok: set[str], what: str) -> None:
    bad = sorted(set(cls.split()) - ok)
    if bad:
        raise ValueError(f"unsupported {what} class {bad} in {cls!r}")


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


def grid_style(cls: str, available_width: float = 1369.0,
               viewport_width: float = 1401.0) -> GridStyle:
    _check(cls, _GRID_OK, "grid")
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
    centered = _tok(cls, "centered")
    justify = "center" if centered or _has(cls, "center aligned") else "normal"
    shadows = []
    if celled and not internally:
        shadows.append(_shadow("celledGridDivider"))
    return GridStyle(mt, mb, ml, mr, width, max_width, justify,
                     "center" if centered else "start", shadows, celled)


def _aligned(cls: str, word: str) -> bool:
    return _has(cls, f"{word} aligned")


def _align(g: str, r: str | None, c: str, word: str) -> bool:
    return _aligned(g, word) or (r is not None and _aligned(r, word)) or _aligned(c, word)


def column_style(g: str, r: str | None, c: str, first: bool, only: bool,
                 first_row: bool = False) -> NodeStyle:
    """grid.css's cascade for one column.

    ``g`` / ``r`` / ``c``: the class attributes of the grid, the row the column is in (None
    for a column directly in the grid) and the column; ``first`` / ``only``: `:first-child`
    / `:only-child` among its parent's children; ``first_row``: its row is `:first-child`.
    """
    _check(c, _COLUMN_OK, "column")
    if r is not None:
        _check(r, _ROW_OK, "row")
    T = TOKENS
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
    if _tok(g, "divided") and not vdiv and not first:
        shadows.append(_shadow("dividedBorder"))
    if in_row and _tok(r, "divided") and not first:
        shadows.append(_shadow("dividedBorder"))
    if celled and not first:
        shadows = [_shadow("celledColumnDivider")]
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
                     grow=grow, background=background, color=colour_, shadows=shadows)


def row_style(g: str, r: str, first: bool, grid_justify: str, grid_text_align: str) -> NodeStyle:
    """grid.css's cascade for one row (``first``: it is the grid's `:first-child`)."""
    _check(r, _ROW_OK, "row")
    T = TOKENS
    py = _len(T["rowSpacing"]) / 2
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
    return NodeStyle((py, 0.0, py, 0.0), 0.0, 0.0, 0.0, 0.0, "100", text_align, "auto",
                     justify=justify, shadows=shadows, has_line=has_line, line=line,
                     line_margin=line_margin)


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


def flex(items: list[_Item], width: float, justify: str) -> float:
    """CSS flexbox for a `flex-flow: row wrap` container: positions every item (``x`` /
    ``y`` / ``w`` / ``h`` in the container's content box) and returns the content height."""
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
        for i in line:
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
                  first_row: bool) -> tuple[list[_Item], dict[int, Placed]]:
    items = []
    only = len(cols) == 1
    for i, c in enumerate(cols):
        st = column_style(g, r, c.cls, first=i == 0, only=only, first_row=first_row)
        main = pct_of(st.pct, width)
        pad_x = st.padding[1] + st.padding[3]
        main = max(main, pad_x)
        items.append(_Item(st, main, lambda w, st=st, c=c: _column_layout(st, c, w).height,
                           st.margin_left, st.margin_right, payload=c))
    return items, {}


def _lay_columns(g: str, r: str | None, cols: tuple[Column, ...], width: float, justify: str,
                 first_row: bool) -> tuple[list[Placed], float]:
    items, _ = _column_items(g, r, cols, width, first_row)
    height = flex(items, width, justify)
    placed = []
    for it in items:
        p = _column_layout(it.style, it.payload, it.w)
        p.x, p.y, p.width, p.height = it.x, it.y, it.w, it.h
        p.margin_left, p.margin_right = it.ml_used, it.mr_used
        placed.append(p)
    return placed, height


def layout(cls: str, children: tuple[Row | Column, ...], available_width: float = 1369.0,
           viewport_width: float = 1401.0, padding: float = 14.0):
    """(grid style, the grid's border box as (x, y, width, height) in the containing block's
    own coordinates, placed children in grid coordinates, the containing block's height)."""
    gs = grid_style(cls, available_width - 2 * padding, viewport_width)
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
    items: list[_Item] = []
    n = len(children)
    for idx, ch in enumerate(children):
        if isinstance(ch, Row):
            rs = row_style(cls, ch.cls, first=idx == 0, grid_justify=gs.justify,
                           grid_text_align=gs.text_align)
            first_row = idx == 0

            def rh(w, ch=ch, rs=rs, first_row=first_row):
                placed, inner = _lay_columns(cls, ch.cls, ch.columns, w, rs.justify, first_row)
                return rs.padding[0] + inner + rs.padding[2]
            items.append(_Item(rs, width, rh, 0.0, 0.0, payload=ch))
        else:
            cs = column_style(cls, None, ch.cls, first=idx == 0, only=n == 1)
            main = max(pct_of(cs.pct, width), cs.padding[1] + cs.padding[3])
            items.append(_Item(cs, main, lambda w, cs=cs, ch=ch: _column_layout(cs, ch, w).height,
                               cs.margin_left, cs.margin_right, payload=ch))
    height = flex(items, width, gs.justify)
    placed: list[Placed] = []
    for it in items:
        if isinstance(it.payload, Row):
            rs = it.style
            cols, inner = _lay_columns(cls, it.payload.cls, it.payload.columns, it.w, rs.justify,
                                       it is items[0])
            for c in cols:
                c.y += rs.padding[0]
                c.x += rs.padding[3]
                # a column stretches to its line, which is inside the row's padding
            p = Placed(it.x, it.y, it.w, it.h, rs, it.payload.cls, kind="row", children=cols)
        else:
            p = _column_layout(it.style, it.payload, it.w)
            p.x, p.y, p.width, p.height = it.x, it.y, it.w, it.h
            p.margin_left, p.margin_right = it.ml_used, it.mr_used
        placed.append(p)
    top = padding + gs.margin_top
    return gs, (gx, top, width, height), placed, top + height + gs.margin_bottom + padding


class Grid(BoxWidget):
    """A containing block (``padding`` px all round) holding one `.ui.grid`."""

    def __init__(self, children: tuple[Row | Column, ...], cls: str = "ui grid",
                 available_width: float = 1369.0, viewport_width: float = 1401.0,
                 padding: float = 14.0, parent: QWidget | None = None):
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
        for i, line in enumerate(flat):
            if line:
                p.drawText(QPointF(rect.x() + c.text_x[i], top + i * c.line_h + base), line)

    def paintEvent(self, event) -> None:
        gs, (gx, gy, gw, gh), placed, _ = self.layout_now()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self._paint_shadows(p, QRectF(gx, gy, gw, gh), gs.shadows)
        for ch in placed:
            if ch.kind == "row":
                rect = QRectF(gx + ch.x, gy + ch.y, ch.width, ch.height)
                self._paint_shadows(p, rect, ch.style.shadows)
                if ch.style.line is not None:
                    m = ch.style.line_margin
                    self._paint_shadows(p, QRectF(rect.x() + m, rect.y(), ch.width - 2 * m, 1.0),
                                        [ch.style.line])
                for c in ch.children:
                    self._paint_column(p, c, rect.x(), rect.y())
            else:
                self._paint_column(p, ch, gx, gy)
        p.end()
