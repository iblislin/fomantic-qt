# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and table.css (MIT); see
# NOTICE.
"""Fomantic `.ui.table`: a header row and body rows of text cells, `celled`,
`striped`, `selectable` (row hover), `compact`, `very basic`, `definition`, and the row states
`active`, `positive`, `negative`, `error`, `warning` and `disabled`.

``Table(headers, rows, ...)`` lays the table out the way Chromium lays out
``table-layout: auto`` with ``border-collapse: separate; border-spacing: 0``:
the table is ``width: 100%`` of ``width`` and every column's width is its
widest cell's max-content width (text, padding, left border) plus that
column's share of the excess, in proportion to those max-content widths, in
1/64 px. In a table narrower than that the text of its cells wraps: every column gets its
min-content width (its widest unbreakable word) and the same part of the way from there to its
max-content, so the columns of long texts give way first; a table is never narrower than its
columns' min-content, and a given width below that makes it that wide (``column_widths``,
``share_out``). A `th` has ``13px 11px`` padding and a bottom border, a `td`
``11px`` all round and, but for the first body row, a top border; `celled`
adds a left border to every cell but the first of a row; `compact` and `very
basic` change the paddings. A row's background and text colour are its
state's, or the hover's on a `selectable` table (the hover colour applies to
the row at once; the cells fade their text colour over 0.1 s, as
``.ui.table td { transition: background, color }`` does).

The body rows sit in a ``tbody``; a ``disabled`` row has ``pointer-events: none``
on its cells, so the pointer over it is over the table only and ``hover_row()``
is -1. Like Fomantic's, the table is CSS only: a click is reported
(``clicked``) and moves no `.active`.

A body cell may span columns: ``Span(content, columns, bold=False)`` (HTML ``colspan``) takes the
place of ``columns`` cells of its row, and the cells of a row must add up to the number of headers.
A spanned cell is laid out over its columns: where its content is wider than them, they are widened
in proportion to their max-content (the way Chromium's auto layout does it), and it keeps the
padding and borders of its first column on the left and of its last column on the right.
``bold`` measures and draws its text at weight 700 (``<b>``); the header row has no spans.

A cell is a string, or a widget: ``set_rows`` and ``RowSpec`` take either (``Block(widget)``: a
widget that fills its cell's width, `display: block`, its min-content its ``minimumSizeHint()``
width and its height its ``heightForWidth()`` there). A widget cell is a
block of the widget's size hint at the cell's content box (left-aligned, as a block in a `td`;
the column is its max-content wide and the row at least its height tall); the table owns it, as
its parent, and deletes it when the rows are replaced. In a row made taller than a cell's own
height the cell's content is centred (`vertical-align: middle`, which table.css gives every cell).
``indent`` (``set_rows(rows, indents=...)``) is not Fomantic's: the first cell of a row at level n
has n * 1.5em more left padding, for a row nested under the one above (the HTML equivalent is a
`padding-left` on that `td`). The pointer over a widget cell is over its row, as over a text one.

The table lays itself out again when a widget cell asks for another size (its ``updateGeometry()``),
once for all the cells that changed in one turn of the event loop, and not at all when no size
hint is another one than at the last layout. A change in a hidden table, or in a closed group, is
seen when it is shown. A widget cell that the application hides is `display: none`: its `td` stays,
empty, so the column and the row keep only their paddings and what their other cells need. With
``QSizePolicy.setRetainSizeWhenHidden(True)`` it is `visibility: hidden`: it keeps its room.

Column widths an application controls: ``Table(..., collapsing=(0, 1))`` is Fomantic's
`collapsing` on those columns (`th.collapsing, td.collapsing { width: 1px; white-space: nowrap }`):
each is its text on one line wide, header included, and takes no share of the excess while another
column can. ``set_column_width(column, px)`` is a `width` in px on a column's cells: the column is at
least that wide, wraps only a word wider than that, and takes no share of the excess either (two
tables can line up a column this way). ``Table(..., overflow_wrap="anywhere")`` is CSS
`overflow-wrap: anywhere` on the cells: a word (a long path) breaks where it must, preferably after
a path separator, so it no longer sets the column's min-content. ``set_row_hidden(row, True)`` is
`display: none` on the
`tr`: the row has no height and no part in the column widths, and its widgets are hidden, not
deleted.

``set_headers(titles, collapsing, rows=...)`` changes the columns of a table that exists.
``set_header_tooltip(column, text)`` is the `title` attribute of a `th`; ``header_at`` and
``header_rect`` say where a title is, for an application that shows a tooltip of its own.

A collapsible row (not Fomantic's: the accordion's behaviour on a table row) is a group title row,
one ``Span`` over every column, with ``RowSpec(..., collapsible=True, expanded=False,
summary="...")``. It opens and closes the rows under it, up to the next group title row (one span
over every column) or the end of the body. Those rows stay in the same table: the same columns,
which a closed row still counts in (as a row with `visibility: collapse`). The title's text starts
after the accordion's chevron (its icon, 90 degree turn and 100 ms track), the summary is the
accordion's (0.875em, muted, elided). A click on the row, or Enter / Space while the keyboard is on
it (the table takes Tab once per collapsible row, with the accordion's focus ring), toggles it
and emits ``groupClicked(row)``; ``open_group(row, animate=False)`` and ``close_group`` do it from
code. The slide is the accordion's: 350 ms `easeOutQuad` on the group's height, the rows clipped
to it and faded over the same 350 ms (`ease`); the rows above never move and every row below moves
with it, and ``sizeHint()`` follows each frame. A closed group's widgets are hidden, so they take no
focus (``fold`` gives the layout as shown; ``layout()`` returns it).

``Table(definition=True)`` is `.ui.definition.table`: the first cell of a body row names the row. It
is bold, with a tint over the row's own background and a text colour of its own, which no row state
and no hover changes. The first header cell has the colour of the page and covers the table's border
there; the second column has a left border. ``full_width_head=True`` is `thead.full-width` (its first
cell looks like the others), ``RowSpec(ignored=True)`` a row whose first cell is `td.ignored` (no
highlight), ``RowSpec(definition=(2,))`` a row whose cell in column 2 is `td.definition`.
``Table(head=False)`` is a table without a `thead`: the headers only count the columns. The bold
font is for texts: a widget in a cell keeps its own font.

Not ported: `structured` (its `border-collapse` model and row spans; column spans
are ported as ``Span``), `sortable`, `fixed`,
`padded`, `attached`, `inverted`, colours and `marked` rows, cell
states (`td.positive`), `tfoot`, `basic` (without `very`), text alignment,
`single line`, the sizes, `stackable` and the stacked small-screen layout
(the harness page is 800 px wide), selectable cells and links, and a width in percent (`<col>`,
`one wide` .. `sixteen wide`; a px width is ``set_column_width``). A widget in a cell does not
shrink.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import partial

from PySide6.QtCore import (QEvent, QObject, QPointF, QRectF, QSize, Qt,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QToolTip, QWidget, QWidgetItem
from shiboken6 import isValid

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import Weak, alive, animation, guard, holds_window
from fomantic_qt._box import (BoxWidget, Exposed, LayoutWidth, Shadow, baseline, draw_text,
                              flat_rect, font, plain_tooltip, rounded, text_width)
from fomantic_qt._css import Track, bezier_of, colour, ms, px, mark_px
from fomantic_qt._timing import timing
from fomantic_qt.transition import STATIC, glow_light, glow_tint
from fomantic_qt._len import length
from fomantic_qt._snap import snap_edge
from fomantic_qt._textflow import check_overflow_wrap, lu_floor, lu_round, min_content, wrap

__all__ = ["Table", "RowSpec", "Span", "Block", "TOKENS", "TRANSITIONS", "STATES", "layout",
           "column_widths", "resolve_row", "declared_transitions"]

STATES = (None, "active", "positive", "negative", "error", "warning", "disabled")

# table.variables (site.variables first), resolved; em lengths in px at the 14 px page.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "lineHeight": "19.999px",
    "borderRadius": "4px",                 # 0.28571429rem
    "background": "#ffffff",
    "color": "rgba(0, 0, 0, 0.87)",
    "borderWidth": "1px",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "internalBorderColor": "rgba(34, 36, 38, 0.1)",
    "cellVerticalPadding": "11px",         # 0.78571429em
    "cellHorizontalPadding": "11px",
    "headerBackground": "#f9fafb",
    "headerColor": "rgba(0, 0, 0, 0.87)",
    "headerVerticalPadding": "13px",       # 0.92857143em
    "headerHorizontalPadding": "11px",
    "headerFontWeight": "bold",
    "compactVerticalPadding": "7px",       # 0.5em
    "compactHorizontalPadding": "9.8px",   # 0.7em
    "stripedBackground": "rgba(0, 0, 50, 0.02)",
    "selectableBackground": "rgba(0, 0, 0, 0.05)",
    "selectableTextColor": "rgba(0, 0, 0, 0.95)",
    "disabledTextColor": "rgba(40, 40, 40, 0.3)",
    "activeColor": "rgba(0, 0, 0, 0.87)",
    "activeBackgroundColor": "#e0e0e0",
    "activeBackgroundHover": "#efefef", "activeColorHover": "rgba(0, 0, 0, 0.95)",
    "positiveColor": "#2c662d", "positiveBackgroundColor": "#fcfff5",
    "positiveBackgroundHover": "#f7ffe6", "positiveColorHover": "#275b28",
    "negativeColor": "#9f3a38", "negativeBackgroundColor": "#fff6f6",
    "negativeBackgroundHover": "#ffe7e7", "negativeColorHover": "#943634",
    "errorColor": "#9f3a38", "errorBackgroundColor": "#fff6f6",
    "errorBackgroundHover": "#ffe7e7", "errorColorHover": "#943634",
    "warningColor": "#573a08", "warningBackgroundColor": "#fffaf3",
    "warningBackgroundHover": "#fff4e4", "warningColorHover": "#493107",
    "definitionPageBackground": "#ffffff",
    "definitionHeaderBackground": "#ffffff",
    "definitionHeaderColor": "rgba(0, 0, 0, 0.4)",
    "definitionHeaderFontWeight": "normal",
    "definitionColumnBackground": "rgba(0, 0, 0, 0.03)",
    "definitionColumnFontWeight": "bold",
    "definitionColumnColor": "rgba(0, 0, 0, 0.95)",
    "coloredBorderSize": "2.8px",          # 0.2em
    "coloredBorderSizeCover": "1.4px",     # 0.1em
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "borderWidth")

# `.ui.table th, .ui.table td { transition: background 0.1s ease, color 0.1s ease }`
TRANSITIONS: list[dict] = [
    {"property": p, "duration": "defaultDuration", "easing": "defaultEasing", "delay_ms": 0.0}
    for p in ("background", "color")
]

_WEIGHTS = {"bold": 700, "normal": 400}
TRANSPARENT = QColor(0, 0, 0, 0)
BORDER_LEFT_PX = 1.0           # celled: `border-left: 1px solid` (@cellBorder)
ROW_BORDER_PX = 1.0            # td border-top, th border-bottom (@rowBorder, @headerBorder)
INDENT_EM = 1.5                # one nesting level of a row's first cell (not Fomantic's)


@dataclass(frozen=True)
class Span:
    """A body cell covering ``columns`` (at least 2) columns of its row (HTML ``colspan``)."""
    content: str | QWidget
    columns: int
    bold: bool = False

    def __post_init__(self):
        if self.columns < 2:
            raise ValueError("a span covers at least two columns")
        if not isinstance(self.content, (str, QWidget)):
            raise ValueError("a span's content is a string or a widget")


@dataclass(frozen=True)
class Block:
    """A widget cell that is a block (`display: block` in the `td`): it fills its cell's content
    width; its min-content is the widget's ``minimumSizeHint()`` width and its max-content its
    ``sizeHint()`` width, and its height is its ``heightForWidth()`` at the width it gets (a label
    in it wraps with the column). A plain widget cell is an inline block of its size hint."""
    widget: QWidget

    def __post_init__(self):
        if not isinstance(self.widget, QWidget):
            raise ValueError("a block holds a widget")


def content_of(cell) -> str | QWidget:
    """A logical body cell's text or widget (a span's content, a block's widget)."""
    if isinstance(cell, Span):
        return cell.content
    return cell.widget if isinstance(cell, Block) else cell


def _display_none(w: QWidget) -> bool:
    """Whether the application hid the widget (a widget that was only never shown yet is not
    hidden) and its size policy does not keep its room (`visibility: hidden`)."""
    return (w.isHidden() and w.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)
            and not w.sizePolicy().retainSizeWhenHidden())


def block_widths(w: QWidget) -> tuple[float, float]:
    """A block's (min-content, max-content) widths: what its layout lets it shrink to, and its
    size hint (read from the widget itself, so a block not shown yet is measured too); none for
    a hidden block."""
    if _display_none(w):
        return 0.0, 0.0
    least = max(w.minimumSizeHint().width(), w.minimumWidth(), 0)
    most = max(w.sizeHint().width(), least)
    return float(least), float(most)


def block_height(w: QWidget, width: float) -> float:
    """A block's height at ``width``: its height for that width, else its size hint's; none for
    a hidden block."""
    if _display_none(w):
        return 0.0
    if w.hasHeightForWidth():
        return float(max(w.heightForWidth(max(0, round(width))), w.minimumHeight(), 0))
    return float(max(w.sizeHint().height(), w.minimumHeight(), 0))


@dataclass(frozen=True)
class RowSpec:
    cells: tuple              # one str, QWidget or Span per logical cell (see the module docstring)
    state: str | None = None
    indent: int = 0           # nesting level of the first cell (see the module docstring)
    hidden: bool = False      # `display: none`: no height, no paint, no part in the widths
    collapsible: bool = False  # a group title row that opens and closes the rows under it
    expanded: bool = False    # a collapsible row's state when the rows are set
    summary: str = ""         # a muted text after a collapsible row's title
    # in a `definition` table (see the module docstring)
    ignored: bool = False     # the first cell is `td.ignored`
    definition: tuple[int, ...] = ()    # the columns whose cells are `td.definition`


def is_title_row(spec: RowSpec, ncols: int) -> bool:
    """Whether a row is one span over every column (a group title, collapsible or not)."""
    return len(spec.cells) == 1 and isinstance(spec.cells[0], Span) \
        and spec.cells[0].columns == ncols


def group_members(rows, ncols: int) -> dict[int, list[int]]:
    """{collapsible row: the rows it opens and closes}: the rows under it, up to the next group
    title row (one span over every column) or the end of the body."""
    out: dict[int, list[int]] = {}
    for t, spec in enumerate(rows):
        if not spec.collapsible:
            continue
        members = []
        for j in range(t + 1, len(rows)):
            if is_title_row(rows[j], ncols):
                break
            members.append(j)
        out[t] = members
    return out


@dataclass
class RowStyle:
    background: QColor         # the `tr` background (transparent: the table's shows)
    color: QColor              # the text colour the cells inherit (or their own, if disabled)


def resolve_row(state: str | None = None, hover: bool = False, striped: bool = False, *,
                striped_table: bool = False) -> RowStyle:
    """A body row's background and text colour. State rules (`.ui.ui.ui.ui.table tr.positive`)
    beat the stripe; on a selectable table the hover beats both, with the state's own hover
    colours (`tr.positive:hover`) where it has them. ``striped``: the row has a stripe;
    ``striped_table``: the table is `striped`, where an active row has another hover colour."""
    T = TOKENS
    if state not in STATES:
        raise ValueError(f"unknown row state {state!r}")
    bg, fg = TRANSPARENT, colour(T["color"])
    if striped:
        bg = colour(T["stripedBackground"])
    if state == "active":
        bg, fg = colour(T["activeBackgroundColor"]), colour(T["activeColor"])
    elif state in ("positive", "negative", "error", "warning"):
        bg, fg = colour(T[f"{state}BackgroundColor"]), colour(T[f"{state}Color"])
    # a `disabled` row's `tr` keeps the table's colour: its cells carry the disabled colour
    if hover and state != "disabled":
        if state == "active":
            if striped_table:       # `.ui.striped.selectable.table tr.active:hover`
                bg, fg = colour(T["activeBackgroundHover"]), colour(T["activeColorHover"])
        elif state in ("positive", "negative", "error", "warning"):
            bg, fg = colour(T[f"{state}BackgroundHover"]), colour(T[f"{state}ColorHover"])
        else:
            bg, fg = colour(T["selectableBackground"]), colour(T["selectableTextColor"])
    return RowStyle(bg, fg)


# -- layout --------------------------------------------------------------------------

@dataclass
class CellBox:
    """One cell's declared box: paddings and borders (px). The paddings are the computed
    values (``9.8px``); layout uses them in 1/64 px, see ``lu_pad``."""
    pad: tuple[float, float, float, float]       # t r b l
    border: tuple[float, float, float, float]    # t r b l

    def lu_pad(self) -> tuple[float, float, float, float]:
        return tuple(lu_floor(v) for v in self.pad)  # type: ignore[return-value]


@dataclass
class Layout:
    width: float
    height: float
    border: float                      # the table's own border
    col_w: list[float]
    col_x: list[float]                 # in the table's coordinates
    head: QRectF                       # the header row
    head_cells: list[QRectF]
    head_boxes: list[CellBox]
    rows: list[QRectF]
    cells: list[list[QRectF]]
    boxes: list[list[CellBox]]
    contents: list[list[QRectF]]       # each body cell's content: its text lines, or its widget
    cell_cols: list[list[tuple[int, int]]]  # per body row, per logical cell: (column, columns)
    head_contents: list[QRectF]        # each header cell's text lines
    head_lines: list[list[str]]
    lines: list[list[list[str]]]       # per body row, per logical cell (a widget's: none)
    # what `fold` sets (the layout as shown while groups are closed or slide); the natural
    # layout has every row shown and no clip
    shown: list[bool] = field(default_factory=list)          # per body row: painted at all
    clips: list[QRectF | None] = field(default_factory=list)  # per body row: its group's clip


def row_columns(cells: tuple, ncols: int) -> list[tuple[int, int]]:
    """Each logical cell of a body row as (first column, columns); the columns must add up to
    ``ncols``."""
    out, col = [], 0
    for c in cells:
        span = c.columns if isinstance(c, Span) else 1
        out.append((col, span))
        col += span
    if col != ncols:
        raise ValueError(f"a row's cells cover {col} columns, the table has {ncols} headers")
    return out


def _cell_box(header: bool, col: int, ncols: int, body_row: int, compact: bool, celled: bool,
              very_basic: bool, indent: int = 0) -> CellBox:
    T = TOKENS
    if header:
        pv, ph = px(T["headerVerticalPadding"]), px(T["headerHorizontalPadding"])
        if compact:
            ph = px(T["compactHorizontalPadding"])
        pt, pb = pv, pv
        if very_basic and body_row == 0:
            pt = 0.0                              # `thead > tr:first-child > th { padding-top: 0 }`
    else:
        pv, ph = px(T["cellVerticalPadding"]), px(T["cellHorizontalPadding"])
        if compact:
            pv, ph = px(T["compactVerticalPadding"]), px(T["compactHorizontalPadding"])
        pt = pb = pv
    pl = pr = ph
    if very_basic:
        if col == 0:
            pl = 0.0
        if col == ncols - 1:
            pr = 0.0
    if indent and not header and col == 0:
        pl += indent * INDENT_EM * px(T["emSize"])   # the nested row's first cell, not Fomantic's
    pad = (pt, pr, pb, pl)
    bt = 0.0 if header or body_row == 0 else ROW_BORDER_PX
    bb = ROW_BORDER_PX if header else 0.0
    bl = BORDER_LEFT_PX if celled and col > 0 else 0.0
    return CellBox(pad, (bt, 0.0, bb, bl))  # type: ignore[arg-type]


def fold_icon_box() -> tuple[float, float, float]:
    """The chevron of a collapsible row: (width, height, gap after it), the accordion title's
    icon (``iconWidth``, ``iconHeight``, ``margin-right: 0.25rem``)."""
    from fomantic_qt import accordion as acc
    return (px(acc.TOKENS["iconWidth"]), px(acc.TOKENS["iconHeight"]),
            acc.ICON_MARGIN_RIGHT_REM * px(acc.TOKENS["emSize"]))


def _span_box(first: int, last: int, ncols: int, body_row: int, compact: bool, celled: bool,
              very_basic: bool, indent: int = 0, fold: bool = False) -> CellBox:
    """A spanned body cell's box: its left padding and border are its first column's, its right
    padding its last column's. ``fold``: the cell of a collapsible row, whose text starts after
    the chevron (its width and gap are added to the left padding)."""
    b = _cell_box(False, first, ncols, body_row, compact, celled, very_basic, indent)
    if last != first:
        r = _cell_box(False, last, ncols, body_row, compact, celled, very_basic)
        b = CellBox((b.pad[0], r.pad[1], b.pad[2], b.pad[3]), b.border)
    if fold:
        icon_w, _, gap = fold_icon_box()
        b = CellBox((b.pad[0], b.pad[1], b.pad[2], b.pad[3] + icon_w + gap), b.border)
    return b


def _ruled(box: CellBox, k: int, definition: bool) -> CellBox:
    """The box of the ``k``-th cell of a row: `.ui.definition.table` gives the second one a left
    border (`td:nth-child(2)`), `celled` or not."""
    if definition and k == 1:
        t, r, b, _ = box.border
        return replace(box, border=(t, r, b, px(TOKENS["borderWidth"])))
    return box


def names_row(spec: RowSpec, k: int, first: int, columns: int, definition: bool) -> str | None:
    """How a `definition` table highlights the ``k``-th cell of a row, which covers ``columns``
    columns from ``first`` on: ``"first"`` (`td:first-child:not(.ignored)`), ``"cell"``
    (`td.definition`) or None."""
    if not definition:
        return None
    if k == 0 and not spec.ignored:
        return "first"
    return "cell" if any(first <= c < first + columns for c in spec.definition) else None


def fixed_columns(ncols: int, collapsing=(), widths=None) -> list[bool]:
    """Which columns have a width of their own (``collapsing``, or a width in px): they take no
    share of the excess while another column can."""
    widths = widths or {}
    return [j in collapsing or j in widths for j in range(ncols)]


def widget_size(w: QWidget) -> tuple[float, float]:
    """A widget cell's size: what a layout would give it (its size hint, or its fixed size; none
    for a hidden widget, unless its size policy retains its size)."""
    hint = QWidgetItem(w).sizeHint()
    return float(max(hint.width(), 0)), float(max(hint.height(), 0))


class TextMeasures:
    """The widths of cell texts at the table's font size, each text measured once."""

    def __init__(self, overflow_wrap: str = "normal") -> None:
        self._max: dict[tuple[str, int], float] = {}
        self._min: dict[tuple[str, int], float] = {}
        self.overflow_wrap = overflow_wrap   # the cells' CSS `overflow-wrap`
        # what the widget cells answered, only while one layout is made (Table._lay_out): a widget
        # may change at any time, so its answer is not kept longer
        self.widgets: dict[tuple, tuple[float, float]] | None = None

    def widget(self, ask, w: QWidget) -> tuple[float, float]:
        """``ask(w)`` (``widget_size`` or ``block_widths``), once in one layout."""
        if self.widgets is None:
            return ask(w)
        key = (ask, id(w))
        if key not in self.widgets:
            self.widgets[key] = ask(w)
        return self.widgets[key]

    def max_content(self, text: str, weight: int) -> float:
        key = (text, weight)
        if key not in self._max:
            self._max[key] = text_width(text, px(TOKENS["emSize"]), weight)
        return self._max[key]

    def min_content(self, text: str, weight: int) -> float:
        key = (text, weight)
        if key not in self._min:
            self._min[key] = min_content(text, px(TOKENS["emSize"]), weight,
                                         overflow_wrap=self.overflow_wrap)
        return self._min[key]

    def lines(self, text: str, weight: int, width: float) -> list[str]:
        """The text's lines in a cell with ``width`` px for it (1/64 px of tolerance: column
        widths are rounded down to that)."""
        if self.max_content(text, weight) <= width + 1 / 64:
            return [text]
        return wrap(text, width, px(TOKENS["emSize"]), weight,
                    overflow_wrap=self.overflow_wrap) or [text]


def _weight_of(cell, names: str | None = None) -> int:
    """The weight of a cell's text; ``names``: what ``names_row`` says of it."""
    if isinstance(cell, Span) and cell.bold:
        return 700
    return _WEIGHTS[TOKENS["definitionColumnFontWeight"]] if names else 400


def _head_weight(j: int, definition: bool, full_width_head: bool) -> int:
    """The weight of the title of column ``j``."""
    first = j == 0 and definition and not full_width_head
    return _WEIGHTS[TOKENS["definitionHeaderFontWeight" if first else "headerFontWeight"]]


def page_corner_shadow() -> Shadow:
    """`box-shadow: -0.1em -0.2em 0 0.1em` of a `definition` table's first title, in the colour of
    the page."""
    cover = px(TOKENS["coloredBorderSizeCover"])
    return Shadow(-cover, -px(TOKENS["coloredBorderSize"]), 0.0, cover,
                  colour(TOKENS["definitionPageBackground"]))


def _head_box(j: int, ncols: int, compact: bool, celled: bool, very_basic: bool,
              definition: bool, full_width_head: bool) -> CellBox:
    return _ruled(_cell_box(True, j, ncols, 0, compact, celled, very_basic), j,
                  definition and not full_width_head)


def _extra(box: CellBox) -> float:
    """What a cell's paddings and borders add to its content's width."""
    p = box.lu_pad()
    return p[1] + p[3] + box.border[1] + box.border[3]


def share_out(target: float, lo: list[float], hi: list[float],
              fixed: list[bool] | None = None) -> list[float]:
    """``target`` px over columns with these min-content and max-content widths, as the automatic
    table layout shares it out (CSS Tables 3, "distributing"): every column its min-content when
    there is no more than that; between the two sums, each column the same part of the way from
    its min-content to its max-content; above, its max-content and a part of the rest in
    proportion to it (equal parts when all are zero). A ``fixed`` column (a width of its own)
    takes no part of that rest while an auto column is there to take it. What a column is given
    is rounded down to 1/64 px, and the last one takes what that leaves, as in Chromium (whether
    a word still fits can hang on it)."""
    least, most = sum(lo), sum(hi)
    if target <= least:
        return list(lo)
    if target < most:
        base, weights, rest = lo, [b - a for a, b in zip(lo, hi, strict=True)], target - least
    else:
        base, rest = hi, target - most
        auto = [not f for f in fixed] if fixed and not all(fixed) else [True] * len(hi)
        weights = [h if a else 0.0 for h, a in zip(hi, auto, strict=True)]
        if not sum(weights):
            weights = [1.0 if a else 0.0 for a in auto]
    total = sum(weights)
    out = [b + lu_floor(rest * w / total) for b, w in zip(base, weights, strict=True)]
    # the rounding rest goes to the last column (with fixed columns: the last that takes a share)
    last = len(out) - 1
    if fixed and any(fixed) and total:
        last = max(j for j, w in enumerate(weights) if w)
    out[last] += target - sum(out)
    return out


def column_widths(headers: tuple[str, ...], rows: tuple[RowSpec, ...], celled: bool = False,
                  compact: bool = False, very_basic: bool = False,
                  measures: TextMeasures | None = None, wraps: bool = True,
                  collapsing=(), widths: dict[int, float] | None = None, *,
                  definition: bool = False, full_width_head: bool = False, head: bool = True,
                  ) -> tuple[list[float], list[float]]:
    """The columns' (min-content, max-content) widths, with their cells' paddings and borders.

    A column is as wide as its widest single-column cell, a text cell between its widest
    unbreakable word and its text on one line, a widget cell always its ``widget_size``. A span
    that needs more than its columns have, at the least or at the most, widens them by
    ``share_out``. ``wraps=False`` does not look for the words (the first list is the second):
    enough for a table at least as wide as its max-content. A hidden row takes no part.

    A ``collapsing`` column (`th.collapsing, td.collapsing { width: 1px; white-space: nowrap }`)
    is its max-content wide at the least and at the most; a column with a width in ``widths``
    (px, a `width` on its cells) is at least that wide and no wider than its min-content allows."""
    ms_ = measures or TextMeasures()
    least_of = ms_.min_content if wraps else ms_.max_content
    n = len(headers)
    lo, hi = [], []
    for j, text in enumerate(headers):
        if not head:
            lo.append(0.0)
            hi.append(0.0)
            continue
        head_w = _head_weight(j, definition, full_width_head)
        more = _extra(_head_box(j, n, compact, celled, very_basic, definition, full_width_head))
        lo.append(least_of(text, head_w) + more)
        hi.append(ms_.max_content(text, head_w) + more)
    spans = []
    for i, r in enumerate(rows):
        if r.hidden:
            continue
        for k, (cell, (f, c)) in enumerate(zip(r.cells, row_columns(r.cells, n), strict=True)):
            more = _extra(_ruled(_span_box(f, f + c - 1, n, i, compact, celled, very_basic, r.indent,
                                           r.collapsible), k, definition))
            content = content_of(cell)
            if isinstance(cell, Block):
                least, most = ms_.widget(block_widths, content)
                least = least if wraps else most
            elif isinstance(content, QWidget):
                least = most = ms_.widget(widget_size, content)[0]
            else:
                weight = _weight_of(cell, names_row(r, k, f, c, definition))
                least, most = least_of(content, weight), ms_.max_content(content, weight)
            if c > 1:
                spans.append((f, f + c, least + more, most + more))
            else:
                lo[f], hi[f] = max(lo[f], least + more), max(hi[f], most + more)
    if collapsing and wraps:
        # nowrap: the whole column (header included) is measured on one line
        for j in collapsing:
            lo[j] = hi[j]
    fixed = fixed_columns(n, collapsing, widths)
    for a, b, least, most in sorted(spans, key=lambda s: s[1] - s[0]):     # the narrow ones first
        wider = (share_out(least, lo[a:b], hi[a:b], fixed[a:b]),
                 share_out(most, lo[a:b], hi[a:b], fixed[a:b]))
        lo[a:b] = map(max, lo[a:b], wider[0])
        hi[a:b] = map(max, hi[a:b], wider[1])
    for j in collapsing:
        lo[j] = hi[j] = max(lo[j], hi[j])
    for j, w in (widths or {}).items():
        lo[j] = max(lo[j], float(w))
        hi[j] = lo[j]
    return lo, hi


def layout(headers: tuple[str, ...], rows: tuple[RowSpec, ...], celled: bool = False,
           compact: bool = False, very_basic: bool = False,
           width: float | None = 768.0, measures: TextMeasures | None = None,
           collapsing=(), widths: dict[int, float] | None = None, *, definition: bool = False,
           full_width_head: bool = False, head: bool = True) -> Layout:
    """Column widths, row heights and every cell rect, as Chromium lays the table out;
    ``width=None``: the shrink-to-fit width (every column at its max-content).

    A cell is a string (a text, wrapped to its column), a widget (a block of its
    ``widget_size``) or a ``Span`` of either over several columns. The columns of a row's cells
    add up to the headers'. The table is never narrower than its min-content: given less, it is
    that wide (as a browser's table overflows its container). ``collapsing`` and ``widths``: see
    ``column_widths``. A hidden row has no height. This is the natural layout, every row of a
    group open; ``fold`` gives it as shown. Without a ``head`` the header row has no height."""
    T = TOKENS
    ms_ = measures or TextMeasures()
    n = len(headers)
    bw = 0.0 if very_basic else px(T["borderWidth"])
    line = lu_round(px(T["lineHeight"]))
    form = {"definition": definition, "full_width_head": full_width_head, "head": head}
    head_ws = [_head_weight(j, definition, full_width_head) for j in range(n)]
    hboxes = [_head_box(j, n, compact, celled, very_basic, definition, full_width_head)
              for j in range(n)]
    cols = [row_columns(r.cells, n) for r in rows]
    bboxes = [[_ruled(_span_box(f, f + c - 1, n, i, compact, celled, very_basic, rows[i].indent,
                                rows[i].collapsible), k, definition)
               for k, (f, c) in enumerate(cols[i])] for i in range(len(rows))]
    fixed = fixed_columns(n, collapsing, widths)
    lo, hi = column_widths(headers, rows, celled, compact, very_basic, ms_, wraps=False,
                           collapsing=collapsing, widths=widths, **form)
    if width is None:
        width = sum(hi) + 2 * bw
    if width - 2 * bw < sum(hi):
        lo, hi = column_widths(headers, rows, celled, compact, very_basic, ms_,
                               collapsing=collapsing, widths=widths, **form)
        width = max(width, sum(lo) + 2 * bw)
    avail = width - 2 * bw
    col_w = share_out(avail, lo, hi, fixed)
    xs, x = [], bw
    for w in col_w:
        xs.append(x)
        x += w

    def text_block(text: str, weight: int, room: float) -> tuple[list[str], tuple[float, float]]:
        lines = ms_.lines(text, weight, room)
        return lines, (max(ms_.max_content(t, weight) for t in lines), len(lines) * line)

    head_lines, head_sizes = zip(*(text_block(headers[j], head_ws[j], col_w[j] - _extra(hboxes[j]))
                                   for j in range(n)))
    # a body cell's content: its text's lines, or the widget's own box
    sizes, body_lines = [], []
    for i, r in enumerate(rows):
        row_sizes, row_lines = [], []
        for k, (f, c) in enumerate(cols[i]):
            content, lines = content_of(r.cells[k]), []
            if r.hidden:
                size = (0.0, 0.0)
            elif isinstance(r.cells[k], Block):
                room = sum(col_w[f:f + c]) - _extra(bboxes[i][k])
                size = (room, block_height(content, room))
            elif isinstance(content, QWidget):
                size = ms_.widget(widget_size, content)
            else:
                weight = _weight_of(r.cells[k], names_row(r, k, f, c, definition))
                lines, size = text_block(content, weight,
                                         sum(col_w[f:f + c]) - _extra(bboxes[i][k]))
            row_sizes.append(size)
            row_lines.append(lines)
        sizes.append(row_sizes)
        body_lines.append(row_lines)

    def cell_h(b: CellBox, content_h: float) -> float:
        return b.border[0] + b.lu_pad()[0] + content_h + b.lu_pad()[2] + b.border[2]

    def content_rect(b: CellBox, left: float, top: float, h: float,
                     size: tuple[float, float]) -> QRectF:
        """A cell's content in a row ``h`` tall. `vertical-align: middle`: a cell shorter than
        its row has the difference split above and below its content (a LayoutUnit)."""
        off = lu_floor((h - cell_h(b, size[1])) / 2)
        return QRectF(left + b.border[3] + b.pad[3], top + b.border[0] + b.pad[0] + off, *size)

    y = bw
    hh = max(cell_h(hboxes[j], head_sizes[j][1]) for j in range(n)) if head else 0.0
    head = QRectF(bw, y, avail, hh)
    head_cells = [QRectF(xs[j], y, col_w[j], hh) for j in range(n)]
    head_contents = [content_rect(hboxes[j], xs[j], y, hh, head_sizes[j]) for j in range(n)]
    y += hh
    row_rects, cell_rects, content_rects = [], [], []
    for i in range(len(rows)):
        h = 0.0 if rows[i].hidden else \
            max(cell_h(bboxes[i][k], sizes[i][k][1]) for k in range(len(cols[i])))
        row_rects.append(QRectF(bw, y, avail, h))
        rects, contents = [], []
        for k, (f, c) in enumerate(cols[i]):
            last = f + c - 1
            left, right = xs[f], xs[last] + col_w[last]
            rects.append(QRectF(left, y, right - left, h))
            contents.append(content_rect(bboxes[i][k], left, y, h, sizes[i][k]))
        cell_rects.append(rects)
        content_rects.append(contents)
        y += h
    return Layout(width, y + bw, bw, col_w, xs, head, head_cells, hboxes, row_rects, cell_rects,
                  bboxes, content_rects, cols, list(head_contents), list(head_lines), body_lines,
                  [not r.hidden for r in rows], [None] * len(rows))


def fold(lay: Layout, rows: tuple[RowSpec, ...], open_parts: dict[int, float]) -> Layout:
    """The natural layout as shown: the rows of the group under collapsible row ``t`` take
    ``open_parts[t]`` (0 closed, 1 open, between while it slides) of their natural height. They
    keep their natural places under the title and are clipped to that height (``clips``), and
    every row below the group moves up by what the group does not take. A closed group's rows
    are not ``shown``. The column widths do not change: a closed row still counts (as a row
    with `visibility: collapse` does)."""
    groups = group_members(rows, len(lay.col_w))
    owner = {m: t for t, members in groups.items() for m in members}
    shift, clip_of = 0.0, {}
    out_rows, out_cells, out_contents = [], [], []
    shown, clips = list(lay.shown), [None] * len(rows)
    for i in range(len(rows)):
        t = owner.get(i)
        if t is not None and t not in clip_of:
            members = groups[t]
            natural = sum(lay.rows[m].height() for m in members)
            part = max(0.0, min(1.0, open_parts.get(t, 1.0)))
            top = lay.rows[members[0]].top() - shift
            clip_of[t] = (QRectF(lay.rows[i].left(), top, lay.rows[i].width(), part * natural),
                          (1.0 - part) * natural)
        dy = -shift
        out_rows.append(lay.rows[i].translated(0, dy))
        out_cells.append([r.translated(0, dy) for r in lay.cells[i]])
        out_contents.append([r.translated(0, dy) for r in lay.contents[i]])
        if t is not None:
            clips[i] = clip_of[t][0]
            if clip_of[t][0].height() <= 0:
                shown[i] = False
            if i == groups[t][-1]:
                shift += clip_of[t][1]
    return replace(lay, height=lay.height - shift, rows=out_rows, cells=out_cells,
                   contents=out_contents, shown=shown, clips=clips)


def snap(v: float) -> int:
    return snap_edge(v)


def snapped(r: QRectF) -> QRectF:
    left, top = snap(r.left()), snap(r.top())
    return QRectF(left, top, snap(r.right()) - left, snap(r.bottom()) - top)


# -- the widget -----------------------------------------------------------------------

class _CellFilter(QObject):
    """Tells the table where the pointer is when it enters or moves over a widget cell (or
    anything inside one): the table gets no mouse event of its own there, but `tr:hover` is
    the row under the pointer whatever its cell holds."""

    _table = Weak()

    def __init__(self, table: "Table"):
        super().__init__(table)
        self._table = table

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.Enter, QEvent.Type.MouseMove) and self._table is not None:
            self._table._hover_at_global(event.globalPosition())
        return False


class _GroupClip(QWidget):
    """The widgets of one group's rows: it clips them to the group's shown height and carries
    their fade (the text of those rows is clipped and faded by the table's own painting)."""

    def __init__(self, table: "Table"):
        super().__init__(table)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.effect = QGraphicsOpacityEffect(self)
        self.effect.setEnabled(False)
        self.setGraphicsEffect(self.effect)
        self.hide()

    def event(self, event) -> bool:  # noqa: N802
        # a cell of the group: see Table.event. (A clip that new rows replaced has no parent any
        # more, but may still have a request that was posted before.)
        if event.type() == QEvent.Type.LayoutRequest and self.parentWidget() is not None:
            self.parentWidget()._check_cells()
        return super().event(event)


# How many layouts one change of a cell may cause: one for the new size, and one for a cell whose
# hint follows from the width that the first gave it.
_MAX_LAYOUTS = 2


class Table(BoxWidget):
    """`.ui.table`; see the module docstring.

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``), down to
    its min-content width; the cells' text wraps, and the height is set to what the rows need at
    each width."""

    _width = LayoutWidth()
    _one_line_at_hint = True

    clicked = Signal()
    groupClicked = Signal(int)      # the user toggled the collapsible row (a click, Enter, Space)

    def __init__(self, headers: tuple[str, ...], rows: tuple = (), celled: bool = False,
                 striped: bool = False, selectable: bool = False, compact: bool = False,
                 very_basic: bool = False, width: float | None = 768.0,
                 parent: QWidget | None = None, *, collapsing=(),
                 overflow_wrap: str = "normal", definition: bool = False,
                 full_width_head: bool = False, head: bool = True):
        super().__init__(parent)
        check_overflow_wrap(overflow_wrap)
        self.overflow_wrap = overflow_wrap
        self.headers = tuple(headers)
        if not self.headers:
            raise ValueError("a table needs at least one column")
        if full_width_head and not head:
            raise ValueError("full_width_head is a class of the head, and this table has none")
        self.celled, self.striped, self.selectable = celled, striped, selectable
        self.compact, self.very_basic = compact, very_basic
        self.definition, self.full_width_head, self.head = definition, full_width_head, head
        self.collapsing = self._existing(collapsing)
        self._widths: dict[int, float] = {}
        self._title_tips: dict[int, str] = {}
        self._width = width
        self._fixing = False        # in _resize_to_layout
        self._hover = -1
        self._filter = _CellFilter(self)
        self.setMouseTracking(True)
        # collapsible rows (see the module docstring): per title row
        self._phase: dict[int, str] = {}
        self._slide: dict[int, QVariantAnimation] = {}
        self._fade: dict[int, Track] = {}
        self._turn: dict[int, Track] = {}
        self._clips: dict[int, _GroupClip] = {}
        self._focus = -1            # the collapsible row the keyboard is on
        self._press = -1            # the collapsible row a left button went down on
        self._glows: dict[int, QVariantAnimation] = {}      # row -> its `glow` while it runs
        self._light: dict[int, float] = {}                  # row -> how far it is lit now
        self._glow_curve = None
        self.rows = self._specs(rows, None)
        self._row_tracks: list[dict[str, Track]] = []
        self._measures, self._hints = TextMeasures(self.overflow_wrap), {}
        self._hints_for = None      # the rows and the widths of their widgets that _hints is for
        self._width_cells: tuple = (None, [])       # see _cell_widths
        self._natural: Layout | None = None
        self._asked: list[tuple[QWidget, float | None]] = []    # see _cells_to_ask
        self._sizes: list[tuple[float, ...]] = []   # see _cell_sizes
        self._rebuild_groups()
        self._adopt_widgets(())     # first: a widget with no parent has no size in a layout
        self._layout = self._lay_out()
        head_fg = colour(TOKENS["headerColor"])
        self._head_tracks = {"background": self._track("header", "background", self._head_bg()),
                             "color": self._track("header", "color", head_fg)}
        self._rebuild_row_tracks()
        self._resize_to_layout()
        self._place_widgets()

    # -- rows -------------------------------------------------------------------------
    def _specs(self, rows, indents) -> tuple[RowSpec, ...]:
        """The rows as RowSpecs. A row is a RowSpec, a ``(cells, state)`` tuple, or a plain
        sequence of cells; a plain sequence without a span is padded with empty cells to the
        headers' count (too many is an error), the others must cover exactly the headers."""
        out = []
        for i, r in enumerate(rows):
            if isinstance(r, RowSpec):
                spec = r
                if indents is not None and i < len(indents):
                    spec = replace(r, indent=int(indents[i]))
            elif len(r) and isinstance(r[0], (tuple, list)):     # `(cells, state)`
                spec = RowSpec(*r)
                if indents is not None and i < len(indents):
                    spec = replace(spec, indent=int(indents[i]))
            else:
                cells = tuple(r)
                if not any(isinstance(c, Span) for c in cells):
                    if len(cells) > len(self.headers):
                        raise ValueError("a row has more cells than the table has headers")
                    cells += ("",) * (len(self.headers) - len(cells))
                level = int(indents[i]) if indents is not None and i < len(indents) else 0
                spec = RowSpec(cells, None, level)
            if spec.state not in STATES:
                raise ValueError(f"unknown row state {spec.state!r}")
            row_columns(spec.cells, len(self.headers))
            self._existing(spec.definition)
            if spec.collapsible and not is_title_row(spec, len(self.headers)):
                raise ValueError("a collapsible row is one span over every column")
            out.append(spec)
        return tuple(out)

    # -- collapsible rows -----------------------------------------------------------
    def _rebuild_groups(self) -> None:
        """New rows: one slide, fade, chevron turn and widget clip per collapsible row, in the
        state its ``expanded`` gives. The old clips are deleted by ``_adopt_widgets`` once their
        widgets have been moved out."""
        for a in self._slide.values():
            a.stop()
            a.deleteLater()
        for t in (*self._fade.values(), *self._turn.values()):
            t.drop()
        from fomantic_qt import accordion as acc
        self._old_clips = list(self._clips.values())
        self._phase, self._slide, self._fade, self._turn, self._clips = {}, {}, {}, {}, {}
        for t, spec in enumerate(self.rows):
            if not spec.collapsible:
                continue
            self._phase[t] = "open" if spec.expanded else "closed"
            a = animation(self)
            a.setStartValue(0.0)
            a.setEndValue(0.0)
            timing("table.slide", acc.SETTINGS["duration"], acc.SETTINGS["slide_easing"]).apply(a)
            a.valueChanged.connect(guard(self, self._refold, sender=a))
            a.finished.connect(guard(self, self._slide_finished, t, sender=a))
            self._slide[t] = a
            start = 1.0 if spec.expanded else 0.0
            self._fade[t] = Track(self, "opacity", start,
                                  timing("table.fade", acc.SETTINGS["duration"],
                                         acc.SETTINGS["fade_easing"]),
                                  partial(self._fade_changed, t))
            self._turn[t] = Track(self, "transform", start,
                                  timing("table.chevron", ms(acc.TOKENS["defaultDuration"]),
                                         acc.TOKENS["defaultEasing"]), self.update)
            self._clips[t] = _GroupClip(self)
        if self._focus not in self._phase:
            self._focus = -1
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus if self._phase else Qt.FocusPolicy.NoFocus)

    def groups(self) -> list[int]:
        """The collapsible rows."""
        return sorted(self._phase)

    def group_rows(self, row: int) -> list[int]:
        """The rows that collapsible row ``row`` opens and closes."""
        return group_members(self.rows, len(self.headers)).get(row, [])

    def group_phase(self, row: int) -> str:
        """'closed', 'opening', 'open' or 'closing'."""
        return self._phase[row]

    def group_open(self, row: int) -> bool:
        """Whether the group is open or opening (the chevron points down)."""
        return self._phase[row] in ("opening", "open")

    def group_animation(self, row: int) -> QVariantAnimation:
        """The slide of the group (0 closed .. 1 open): step it to test a frame."""
        return self._slide[row]

    def open_group(self, row: int, animate: bool = True) -> None:
        """Open the rows under collapsible row ``row``: a slide down, or at once (``animate=False``,
        the state a page starts in)."""
        if not animate:
            self._set_now(row, "open")
            return
        if self._phase[row] in ("opening", "open", "closing"):
            return
        self._phase[row] = "opening"
        self._run(row, 0.0, 1.0)

    def close_group(self, row: int, animate: bool = True) -> None:
        """Close the rows under collapsible row ``row``: a slide up, or at once."""
        if not animate:
            self._set_now(row, "closed")
            return
        if self._phase[row] not in ("opening", "open"):
            return
        self._finish(row)               # an opening slide jumps to its end first (accordion.js)
        self._phase[row] = "closing"
        self._run(row, 1.0, 0.0)

    def toggle_group(self, row: int) -> None:
        if self._phase[row] in ("open", "opening"):
            self.close_group(row)
        elif self._phase[row] == "closed":
            self.open_group(row)

    def set_summary(self, row: int, text: str) -> None:
        """Change the muted text after a collapsible row's title (``""`` removes it)."""
        r = self.rows[row]
        if r.summary == str(text):
            return
        self.rows = self.rows[:row] + (replace(r, summary=str(text)),) + self.rows[row + 1:]
        self.update()

    def summary(self, row: int) -> str:
        return self.rows[row].summary

    def focused_group(self) -> int:
        """The collapsible row the keyboard is on (-1 while the table has no focus)."""
        return self._focus if self.hasFocus() else -1

    def _run(self, row: int, start: float, end: float) -> None:
        a = self._slide[row]
        a.stop()
        a.setStartValue(start)
        a.setEndValue(end)
        a.setCurrentTime(0)
        f = self._fade[row]
        f.anim.stop()
        f.start = f.end = f.value = start
        f.retarget(end)
        self._turn[row].retarget(end)
        a.start()
        self._refold()

    def _finish(self, row: int) -> None:
        a = self._slide[row]
        if a.state() != QVariantAnimation.State.Stopped:
            a.setCurrentTime(a.duration())
            a.stop()
            self._slide_finished(row)

    def _set_now(self, row: int, phase: str) -> None:
        self._slide[row].stop()
        self._phase[row] = phase
        value = 1.0 if phase == "open" else 0.0
        for t in (self._fade[row], self._turn[row]):
            t.halt()
            t.start = t.end = t.value = value
        self._refold()

    def _slide_finished(self, row: int) -> None:
        if self._phase.get(row) == "opening":
            self._phase[row] = "open"
        elif self._phase.get(row) == "closing":
            self._phase[row] = "closed"
        self._refold()

    def _open_part(self, row: int) -> float:
        a = self._slide[row]
        if a.state() != QVariantAnimation.State.Stopped:
            return float(a.currentValue())
        return 1.0 if self._phase[row] in ("open", "opening") else 0.0

    def _fade_changed(self, row: int) -> None:
        clip = self._clips.get(row)
        if clip is not None:
            v = self._fade[row].value
            clip.effect.setEnabled(v < 1.0)
            clip.effect.setOpacity(min(max(v, 0.0), 1.0))
        self.update()

    def _refold(self, *_) -> None:
        """A group slid: lay the rows out as shown again (the text is not measured again)."""
        if self._natural is None:
            return
        self._layout = fold(self._natural, self.rows, {t: self._open_part(t) for t in self._phase})
        self._resize_to_layout()
        self._place_widgets()
        self.updateGeometry()
        self.update()

    # -- columns ---------------------------------------------------------------------
    def _existing(self, columns, count: int | None = None) -> tuple[int, ...]:
        """``columns`` as a tuple; an IndexError for one that the table (one of ``count`` columns)
        does not have. Asked before anything changes: a wrong number that is kept makes every
        later layout fail."""
        columns, count = tuple(columns), len(self.headers) if count is None else count
        for c in columns:
            if not 0 <= c < count:
                raise IndexError(f"column {c} does not exist, the table has {count} columns")
        return columns

    def set_headers(self, titles, collapsing=None, *, rows=None, indents=None) -> None:
        """Change the columns: their titles, which of them are `collapsing` (``None``: those that
        are and still exist) and, with ``rows`` (and ``indents``, see ``set_rows``), the body, in
        one layout. Without ``rows`` the rows stay, and they must cover the new columns.

        A width of ``set_column_width`` stays with its column number. The tooltip of a title stays
        only where the number and the title are the same: at another column it would say something
        false. An error (ValueError, IndexError) changes nothing."""
        titles = tuple(titles)
        if not titles:
            raise ValueError("a table needs at least one column")
        if rows is None and indents is not None:
            raise ValueError("indents belong to new rows")
        n = len(titles)
        if collapsing is None:
            collapsing = tuple(c for c in self.collapsing if c < n)
        else:
            collapsing = self._existing(collapsing, n)
        if rows is None:
            if (titles, collapsing) == (self.headers, self.collapsing):
                return
            for r in self.rows:
                row_columns(r.cells, n)
        before = self.headers, self.collapsing, self._widths, self._title_tips, self.rows
        self._widths = {c: w for c, w in self._widths.items() if c < n}
        self._title_tips = {c: tip for c, tip in self._title_tips.items()
                            if c < n and titles[c] == self.headers[c]}
        self.headers, self.collapsing = titles, collapsing
        if rows is None:
            self._reflow()
            self._sync_hover_to_cursor()
            return
        try:
            self.set_rows(rows, indents)        # the method of a subclass that makes its own rows
        except BaseException:
            if self.rows is before[4]:          # refused: nothing of the new rows is in the table
                self.headers, self.collapsing, self._widths, self._title_tips = before[:4]
            raise

    def set_header_tooltip(self, column: int, text: str) -> None:
        """The tooltip of the title of ``column``, a plain text; ``""`` removes it. It stays when the
        rows change. A title takes no focus and a screen reader does not get it: give the same text
        to a widget in the column, or to the table's accessible description."""
        self._existing((column,))
        if text:
            self._title_tips[column] = str(text)
        else:
            self._title_tips.pop(column, None)

    def header_tooltip(self, column: int) -> str:
        self._existing((column,))
        return self._title_tips.get(column, "")

    def header_rect(self, column: int) -> QRectF:
        """The rect of the title of ``column``. The constructor makes the first layout, so it is
        there before the table is shown."""
        self._existing((column,))
        return QRectF(self._layout.head_cells[column])

    def header_at(self, pos) -> int:
        """The column whose title is under ``pos``, or -1."""
        p = QPointF(pos)
        return next((c for c, r in enumerate(self._layout.head_cells) if r.contains(p)), -1)

    def _show_title_tip(self, event) -> bool:
        """Answer a ToolTip event over a title that has a tooltip. (An empty first title of a
        `definition` table has `pointer-events: none`.)"""
        column = self.header_at(event.pos())
        if column == 0 and self._page_corner() and not self.headers[0]:
            return False
        text = self._title_tips.get(column)
        if not text:
            return False
        QToolTip.showText(event.globalPos(), plain_tooltip(text), self,
                          self.header_rect(column).toAlignedRect())
        return True

    def set_column_width(self, column: int, width: float | None) -> None:
        """Give ``column`` a width of its own in px (``None`` removes it): it is at least that
        wide, takes no part of the excess while another column can, and wraps its text only
        where a word is wider (a `width` on the column's cells). A column that does not exist is
        an IndexError."""
        self._existing((column,))
        if width is None:
            self._widths.pop(column, None)
        else:
            self._widths[column] = float(width)
        self._reflow()

    def column_width(self, column: int) -> float | None:
        self._existing((column,))
        return self._widths.get(column)

    def set_collapsing(self, columns) -> None:
        """Make ``columns`` `collapsing`: as narrow as their text on one line, never wrapped. A
        column that does not exist is an IndexError."""
        self.collapsing = self._existing(columns)
        self._reflow()

    def cell_at(self, pos) -> tuple[int, int]:
        """(body row, column) of the cell under ``pos``, or (-1, -1); a span answers its first
        column."""
        p = QPointF(pos)
        lay = self._layout
        for i, cells in enumerate(lay.cells):
            if not lay.shown[i] or (lay.clips[i] is not None and not lay.clips[i].contains(p)):
                continue
            for k, rect in enumerate(cells):
                if rect.contains(p):
                    return i, lay.cell_cols[i][k][0]
        return -1, -1

    def cell_rect(self, row: int, column: int) -> QRectF:
        """The shown rect of the cell covering ``column`` in body row ``row``."""
        return QRectF(self._layout.cells[row][self._logical(row, column)])

    def _widgets(self) -> list[QWidget]:
        return [w for r in self.rows for w in map(content_of, r.cells) if isinstance(w, QWidget)]

    def _widget_parents(self) -> dict[int, QWidget]:
        """{id of a widget cell: the widget it is a child of}: the clip of its group for a row
        under a collapsible row, else the table."""
        owner = {m: t for t, members in group_members(self.rows, len(self.headers)).items()
                 for m in members}
        out = {}
        for i, r in enumerate(self.rows):
            for w in map(content_of, r.cells):
                if isinstance(w, QWidget):
                    out[id(w)] = self._clips.get(owner.get(i), self)
        return out

    def _adopt_widgets(self, old: list[QWidget]) -> None:
        """Parent the widget cells to the table (or to their group's clip) and watch them for the
        pointer; delete the cells of the rows that were replaced (unless the new rows hold the
        same widget again), and the clips of the groups that were replaced."""
        mine = self._widgets()
        for w in old:
            if w not in mine:
                w.removeEventFilter(self._filter)
                for child in w.findChildren(QWidget):
                    child.removeEventFilter(self._filter)
                w.hide()
                w.setParent(None)
                w.deleteLater()
        parents = self._widget_parents()
        hidden = {id(w) for r in self.rows if r.hidden
                  for w in map(content_of, r.cells) if isinstance(w, QWidget)}
        for w in mine:
            parent = parents[id(w)]
            if w.parentWidget() is not parent:
                w.setParent(parent)
            for member in (w, *w.findChildren(QWidget)):
                member.removeEventFilter(self._filter)
                member.installEventFilter(self._filter)
            w.setVisible(id(w) not in hidden)
        for clip in getattr(self, "_old_clips", ()):
            # its widgets were moved out above (a widget still in it was not a cell any more)
            clip.hide()
            clip.setParent(None)
            clip.deleteLater()
        self._old_clips = []

    def _track(self, part: str, prop: str, value) -> Track:
        return Track(self, prop, value, timing(f"table.{part}-{prop}", ms(TOKENS["defaultDuration"]),
                                               TOKENS["defaultEasing"]), self.update)

    def _rebuild_row_tracks(self) -> None:
        for row in self._row_tracks:
            for t in row.values():
                t.drop()
        self._row_tracks = []
        for i in range(len(self.rows)):
            st = self._row_style(i)
            self._row_tracks.append({"background": self._track("row", "background", TRANSPARENT),
                                     "color": self._track("row", "color", self._cell_color(i, st))})

    def set_rows(self, rows, indents=None) -> None:
        """Replace the body. A row is a sequence of one value per column (a string, or a widget
        the table takes over, see the module docstring) or a ``RowSpec``. ``indents``: one
        nesting level per row (0: none); a row beyond the list has none."""
        old, before = self._widgets(), self.rows
        self.rows = self._specs(rows, indents)
        for i in [i for i in self._glows                     # a glow stays with a row that stays
                  if i >= len(self.rows) or self.rows[i].cells != before[i].cells]:
            self._end_glow(i)
        self._hover = -1
        self._rebuild_groups()
        self._adopt_widgets(old)
        self._rebuild_row_tracks()
        self._reflow()
        self._sync_hover_to_cursor()

    def set_text(self, row: int, column: int, text: str) -> None:
        """Change a text cell in place: the rows, their colour fades and the hover stay. A span
        is addressed by any column it covers and keeps its columns and weight."""
        k = self._logical(row, column)
        r = self.rows[row]
        old = r.cells[k]
        if isinstance(content_of(old), QWidget):
            raise ValueError("a widget cell has no text to set")
        new = replace(old, content=str(text)) if isinstance(old, Span) else str(text)
        cells = r.cells[:k] + (new,) + r.cells[k + 1:]
        self.rows = self.rows[:row] + (replace(r, cells=cells),) + self.rows[row + 1:]
        self._reflow()

    def set_row_hidden(self, row: int, hidden: bool) -> None:
        """Hide a body row (`display: none`: no height, no part in the column widths, its widgets
        hidden) or show it again; its cells and its widgets are kept."""
        r = self.rows[row]
        if r.hidden == bool(hidden):
            return
        self.rows = self.rows[:row] + (replace(r, hidden=bool(hidden)),) + self.rows[row + 1:]
        for w in map(content_of, r.cells):
            if isinstance(w, QWidget):
                w.setVisible(not hidden)
        self._reflow()

    def cell(self, row: int, column: int) -> str | QWidget:
        """The text or widget of the cell covering ``column`` (a span answers for every column it
        covers)."""
        return content_of(self.rows[row].cells[self._logical(row, column)])

    def _logical(self, row: int, column: int) -> int:
        """The index of the logical cell of body row ``row`` that covers ``column``."""
        for k, (first, ncols) in enumerate(row_columns(self.rows[row].cells, len(self.headers))):
            if first <= column < first + ncols:
                return k
        raise IndexError(f"column {column} is not in row {row}")

    def _form(self) -> dict[str, bool]:
        """What the layout functions take of `definition`."""
        return {"definition": self.definition, "full_width_head": self.full_width_head,
                "head": self.head}

    def _page_corner(self) -> bool:
        """Whether the first title has the look that a `definition` table gives it."""
        return self.definition and self.head and not self.full_width_head

    def _names(self, row: int, k: int) -> str | None:
        """``names_row`` for the ``k``-th cell of a body row."""
        spec = self.rows[row]
        return names_row(spec, k, *row_columns(spec.cells, len(self.headers))[k], self.definition)

    def _lay_out(self) -> Layout:
        """The layout as shown; the natural one (every group open) is kept in ``_natural``."""
        self._measures.widgets = {}         # each widget cell is asked once in all of this
        try:
            self._natural = layout(self.headers, self.rows, self.celled, self.compact,
                                   self.very_basic, self._width, measures=self._measures,
                                   collapsing=self.collapsing, widths=self._widths, **self._form())
            self._asked = self._cells_to_ask()
            self._sizes = self._cell_sizes()
        finally:
            self._measures.widgets = None
        return fold(self._natural, self.rows, {t: self._open_part(t) for t in self._phase})

    def _reflow(self) -> None:
        """New content: lay the table out again (its width, if it has one, is kept)."""
        self._measures, self._hints = TextMeasures(self.overflow_wrap), {}
        self._hints_for, self._width_cells = None, (None, [])   # (they hold the rows, so the old widgets)
        self._layout = self._lay_out()
        self._resize_to_layout()
        self._place_widgets()
        self.updateGeometry()
        self.update()

    # -- a widget cell that changes its size ---------------------------------------------
    def _cell_sizes(self) -> list[tuple[float, ...]]:
        """What the widget cells ask of the layout now, each asked once: a plain cell's size, a
        block's widths and its height at the width it has. (A hidden row asks nothing.)"""
        ask = self._measures.widget
        return [ask(widget_size, w) if width is None else
                (*ask(block_widths, w), block_height(w, width)) for w, width in self._asked]

    def _cells_to_ask(self) -> list[tuple[QWidget, float | None]]:
        """The widget cells of the rows that are not hidden, a block with the width it has. Only
        a new layout changes them, and a check of the sizes must be cheap."""
        out: list[tuple[QWidget, float | None]] = []
        for r, contents in zip(self.rows, self._natural.contents, strict=True):
            if r.hidden:
                continue
            for c, rect in zip(r.cells, contents, strict=True):
                if isinstance(c, Block):
                    out.append((c.widget, rect.width()))
                elif isinstance(w := content_of(c), QWidget):
                    out.append((w, None))
        return out

    def _check_cells(self) -> None:
        """Lay the table out again if a widget cell asks for another size than the last layout
        gave it. A cell whose hint depends on its width may answer each layout with another hint:
        what it asks for after the last one is taken as seen, so it starts no endless loop.

        Qt also asks while a cell, or the table itself, is destroyed: then there is nothing to do
        (and an exception must not go back to Qt, see ``_alive``)."""
        if not alive(self) or not all(isValid(w) for w, _ in self._asked):
            return
        for _ in range(_MAX_LAYOUTS):
            if self._cell_sizes() == self._sizes or not all(map(isValid, self._widgets())):
                return
            self.relayout()
            self.updateGeometry()
            self.update()
        self._sizes = self._cell_sizes()

    def event(self, event) -> bool:  # noqa: N802
        # A cell that is shown, hidden or calls updateGeometry() makes Qt post a LayoutRequest to
        # its parent (this table, or its group's clip): one for all that happens in one turn of
        # the event loop. It does not say that a size changed: a cell with a layout of its own
        # sends one for each new text.
        if event.type() == QEvent.Type.LayoutRequest:
            self._check_cells()
        elif event.type() == QEvent.Type.ToolTip and self._show_title_tip(event):
            return True
        return super().event(event)

    def showEvent(self, event) -> None:  # noqa: N802
        self._check_cells()         # Qt posts no LayoutRequest to a parent that is not visible
        super().showEvent(event)

    def _place_widgets(self) -> None:
        lay = self._layout
        origin: dict[int, QPointF] = {}
        for t, clip in self._clips.items():
            members = self.group_rows(t)
            area = lay.clips[members[0]] if members else None
            if area is None or area.height() <= 0:
                clip.hide()
                continue
            box = snapped(area)
            clip.setGeometry(round(box.x()), round(box.y()), round(box.width()),
                             max(1, round(box.height())))
            origin[id(clip)] = QPointF(round(box.x()), round(box.y()))
            clip.show()
            self._fade_changed(t)
        for i, r in enumerate(self.rows):
            for k, c in enumerate(r.cells):
                content = content_of(c)
                if isinstance(content, QWidget):
                    rect = lay.contents[i][k]
                    at = origin.get(id(content.parentWidget()), QPointF(0, 0))
                    content.setGeometry(round(rect.x() - at.x()), round(rect.y() - at.y()),
                                        round(rect.width()), round(rect.height()))

    def _sync_hover_to_cursor(self) -> None:
        if self.underMouse():
            self._hover_at_global(QCursor.pos())

    def _hover_at_global(self, point) -> None:
        local = self.mapFromGlobal(point.toPoint() if hasattr(point, "toPoint") else point)
        self._set_hover(self.row_at(QPointF(local)))

    def _resize_to_layout(self) -> None:
        """Fix the height (and the width, unless it is the container's) to the layout's.

        Qt sets the minimum before the maximum, and the minimum can resize a visible table at once.
        ``resizeEvent`` then makes a new layout inside this call. That one must not fix a size
        itself, or the maximum of this call lands under its minimum (#64): it only leaves
        its layout here, and the size is fixed again when it is another one."""
        if self._fixing:
            return
        self._fixing = True
        try:
            for _ in range(_MAX_LAYOUTS + 1):
                height = snap(self._layout.height)
                if self.follows_layout():
                    self.setFixedHeight(height)
                else:
                    self.setFixedSize(snap(self._layout.width), height)
                if snap(self._layout.height) == height:
                    break
        finally:
            self._fixing = False

    def _cell_widths(self) -> list[tuple[float, ...]]:
        """What the widget cells of the shown rows ask of the columns now, from the widgets
        themselves. Only which widgets there are is kept, as long as the rows are the same."""
        rows, cells = self._width_cells
        if rows is not self.rows:
            cells = []
            for c in (c for r in self.rows if not r.hidden for c in r.cells):
                if isinstance(c, Block):
                    cells.append((block_widths, c.widget))
                elif isinstance(w := content_of(c), QWidget):
                    cells.append((widget_size, w))
            self._width_cells = self.rows, cells
        return [self._measures.widget(ask, w) for ask, w in cells]

    def _content_width(self, wraps: bool) -> float:
        """The table's min-content width (``wraps``) or its max-content width. A layout asks for it
        many times, so it is kept until the content changes. A widget cell can change and the table
        does not know it yet (its LayoutRequest is still posted, or the table is hidden and gets
        none): so each question asks the widgets, and reads all the rows again only after another
        answer."""
        measures = self._measures
        alone = measures.widgets is None        # (else a layout is made, and has its answers)
        if alone:
            measures.widgets = {}
        try:
            asked = self._cell_widths()
            rows, before = self._hints_for or (None, None)
            if rows is not self.rows or before != asked:
                self._hints, self._hints_for = {}, (self.rows, asked)
            if wraps not in self._hints:
                widths = column_widths(self.headers, self.rows, self.celled, self.compact,
                                       self.very_basic, measures, wraps,
                                       collapsing=self.collapsing, widths=self._widths,
                                       **self._form())
                borders = 0.0 if self.very_basic else 2 * px(TOKENS["borderWidth"])
                self._hints[wraps] = sum(widths[0]) + borders
            return self._hints[wraps]
        finally:
            if alone:
                measures.widgets = None

    def natural_width(self) -> float:
        return self._content_width(False)

    def min_layout_width(self) -> float:
        return self._content_width(True)

    def relayout(self) -> None:
        self._layout = self._lay_out()
        self._resize_to_layout()
        self._place_widgets()

    # -- state ----------------------------------------------------------------------
    def state(self) -> str:
        """'default', or 'hover-<n>' while the pointer is over the n-th (1-based) body row."""
        return "default" if self._hover < 0 else f"hover-{self._hover + 1}"

    def hover_row(self) -> int:
        """The 0-based body row the pointer is over (`tr:hover`), -1 for none or a disabled row."""
        return self._hover

    def active_row(self) -> int:
        return next((i for i, r in enumerate(self.rows) if r.state == "active"), -1)

    def layout(self) -> Layout:
        return self._layout

    def tracks(self) -> list[Track]:
        return list(self._head_tracks.values()) + \
            [t for row in self._row_tracks for t in row.values()]

    def animations(self) -> list:
        return [t.anim for t in self.tracks()]

    def row_track(self, row: int, prop: str) -> Track:
        return self._row_tracks[row][prop]

    def head_track(self, prop: str) -> Track:
        return self._head_tracks[prop]

    def head_look(self, column: int) -> tuple[QColor, QColor, int]:
        """The background, the text colour and the weight of a title."""
        weight = _head_weight(column, self.definition, self.full_width_head)
        if column == 0 and self._page_corner():
            return (colour(TOKENS["definitionHeaderBackground"]),
                    colour(TOKENS["definitionHeaderColor"]), weight)
        return self._head_tracks["background"].value, self._head_tracks["color"].value, weight

    def head_shadow(self, column: int) -> str:
        """The `box-shadow` of a title."""
        return page_corner_shadow().css() if column == 0 and self._page_corner() else "none"

    def cell_look(self, row: int, k: int) -> tuple[QColor, QColor, int]:
        """The own background, the text colour and the weight of the ``k``-th cell of a body row."""
        names, tracks = self._names(row, k), self._row_tracks[row]
        bg, fg = tracks["background"].value, tracks["color"].value
        if names:
            bg = colour(TOKENS["definitionColumnBackground"])
            # `tr.disabled td` beats `tr td.definition`, and not `tbody > tr > td:first-child`
            if names == "first" or self.rows[row].state != "disabled":
                fg = colour(TOKENS["definitionColumnColor"])
        return bg, fg, _weight_of(self.rows[row].cells[k], names)

    def _head_bg(self) -> QColor:
        return TRANSPARENT if self.very_basic else colour(TOKENS["headerBackground"])

    def _row_style(self, i: int) -> RowStyle:
        striped_row = self.striped and i % 2 == 1          # tbody > tr:nth-child(2n)
        hover = self.selectable and i == self._hover
        return resolve_row(self.rows[i].state, hover, striped_row, striped_table=self.striped)

    def row_style(self, i: int) -> RowStyle:
        return self._row_style(i)

    def _cell_color(self, i: int, st: RowStyle) -> QColor:
        """The text colour of row i's cells: disabled cells have their own colour."""
        if self.rows[i].state == "disabled":
            return colour(TOKENS["disabledTextColor"])
        return st.color

    def _set_hover(self, i: int) -> None:
        if i == self._hover:
            return
        self._hover = i
        for k in range(len(self.rows)):
            self._row_tracks[k]["color"].retarget(self._cell_color(k, self._row_style(k)))
        self.update()

    # -- glow: the transition module's `glow` for one row ------------------------------
    def glow_row(self, row: int, animate: bool = True) -> None:
        """The ground of body row ``row`` lights up once and fades (2000 ms). It begins and ends with
        the ground that is there: a stripe, a state or the hover. Again on a row that glows: from
        the start. ``animate=False`` (no motion wanted): no light, and a running one ends."""
        if not 0 <= row < len(self.rows):
            raise IndexError(f"row {row} does not exist, the table has {len(self.rows)} rows")
        if not animate:
            self._end_glow(row)
            return
        run = self._glows.get(row)
        if run is None:
            run = self._glows[row] = animation(self)
            run.setStartValue(0.0)
            run.setEndValue(1.0)
            glow = STATIC["glow"]
            made = timing("table.glow", glow.duration_ms(), glow.easing_spec())
            made.clock(run)                 # (``glow_light`` applies the curve)
            self._glow_curve = made.solver()
            run.valueChanged.connect(guard(self, self._glow_frame, row, sender=run))
            run.finished.connect(guard(self, self._end_glow, row, sender=run))
        else:
            run.stop()
        self._light[row] = 0.0
        self._update_row(row)
        run.start()

    def row_glow(self, row: int) -> float:
        """How far ``glow_row`` lights the row now, 0..1."""
        return self._light.get(row, 0.0)

    def glow_animation(self, row: int) -> QVariantAnimation | None:
        """The glow of the row while it runs (step it to test a frame), else None."""
        return self._glows.get(row)

    def _glow_frame(self, row: int, progress: float) -> None:
        if row in self._glows:
            self._light[row] = glow_light(progress, self._glow_curve)
            self._update_row(row)

    def _end_glow(self, row: int) -> None:
        run = self._glows.pop(row, None)
        self._light.pop(row, None)
        if run is not None:
            run.stop()
            run.deleteLater()
            self._update_row(row)

    def _update_row(self, row: int) -> None:
        if row < len(self._layout.rows):
            self.update(self._layout.rows[row].toAlignedRect())

    # -- geometry --------------------------------------------------------------------
    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(snap(self.width_hint()), snap(self._layout.height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        hint = self.sizeHint()
        if self.follows_layout():
            hint.setWidth(math.ceil(self.min_layout_width()))
        return hint

    def box_dict(self) -> dict:
        return {"x": 0.0, "y": 0.0, "width": self._layout.width, "height": self._layout.height}

    def row_at(self, pos) -> int:
        """The body row under ``pos`` that can be hovered (a disabled row cannot)."""
        p = QPointF(pos)
        lay = self._layout
        for i, r in enumerate(lay.rows):
            if not lay.shown[i] or (lay.clips[i] is not None and not lay.clips[i].contains(p)):
                continue
            if r.contains(p):
                return -1 if self.rows[i].state == "disabled" else i
        return -1

    # -- input -----------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._set_hover(self.row_at(event.position()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._set_hover(-1)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            row = self.row_at(event.position())
            self._press = row if row in self._phase else -1
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton \
                and QRectF(self.rect()).contains(event.position()):
            pressed, self._press = self._press, -1
            row = self.row_at(event.position())
            if pressed >= 0 and pressed == row:      # down and up on the same collapsible row
                if self.hasFocus():
                    self._focus = row               # the ring follows the pointer
                self.groupClicked.emit(row)
                self.toggle_group(row)
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # -- keyboard (collapsible rows) ---------------------------------------------------
    def focusInEvent(self, event) -> None:  # noqa: N802
        titles = self.groups()
        if titles:
            reason = event.reason()
            if reason == Qt.FocusReason.BacktabFocusReason:
                self._focus = titles[-1]
            elif reason == Qt.FocusReason.TabFocusReason or self._focus not in self._phase:
                self._focus = titles[0]
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self.update()
        super().focusOutEvent(event)

    def focusNextPrevChild(self, next_: bool) -> bool:  # noqa: N802
        """Tab and Shift+Tab visit the collapsible rows one by one before they leave the table."""
        titles = self.groups()
        if self.hasFocus() and self._focus in titles:
            k = titles.index(self._focus) + (1 if next_ else -1)
            if 0 <= k < len(titles):
                self._focus = titles[k]
                self.update()
                return True
        return super().focusNextPrevChild(next_)

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        keys = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)
        if self._focus in self._phase and event.key() in keys:
            if not event.isAutoRepeat():
                self.groupClicked.emit(self._focus)
                self.toggle_group(self._focus)
            event.accept()
            return
        super().keyPressEvent(event)

    # -- painting --------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        """Paints the header, the rows and the cells that the exposed part shows, and no others: a
        child that animates in one cell repaints the table under it many times a second."""
        T, lay = TOKENS, self._layout
        exposed = Exposed(event.region())
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        em = px(T["emSize"])
        rect = QRectF(0, 0, self.width(), self.height())
        r = px(T["borderRadius"])
        if not self.very_basic:
            bw = lay.border
            flat = flat_rect(rect, r, bw)
            if exposed.within(flat):
                p.fillRect(flat, colour(T["background"]))
            else:
                p.fillPath(rounded(rect, r), colour(T["background"]))
                p.fillPath(rounded(rect, r).subtracted(
                    rounded(rect.adjusted(bw, bw, -bw, -bw), max(r - bw, 0.0))),
                    colour(T["borderColor"]))
        inner = colour(T["internalBorderColor"])
        line = lu_round(px(T["lineHeight"]))

        def draw_lines(lines: list[str], at: QRectF, weight: int) -> None:
            for k, text in enumerate(lines):
                draw_text(p, QPointF(at.left(), baseline(at.top() + k * line, line, em, weight)),
                          text)
        # a row or a cell is left out only with an em to spare round it, for a glyph's overhang
        if self.head and exposed.meets(lay.head, em):
            self._paint_header(p, exposed, r, inner, draw_lines)
        # body rows: the row background, the cells' own background, borders, text
        owner = None
        for i, row in enumerate(lay.rows):
            if lay.shown[i] and exposed.meets(row, em):
                if owner is None:
                    owner = {m: t for t, members in
                             group_members(self.rows, len(self.headers)).items() for m in members}
                self._paint_row(p, i, exposed, inner, draw_lines, owner)
        if self.focused_group() >= 0:
            self._paint_focus_ring(p, self._focus)
        p.end()

    def _paint_header(self, p: QPainter, exposed: Exposed, r: float, inner: QColor,
                      draw_lines) -> None:
        T, lay = TOKENS, self._layout
        em = px(T["emSize"])
        # header cells: background (the first and last have the table's top radii), borders, text
        rule = colour(T["borderColor"])     # the left border of a definition table's second cell
        n = len(self.headers)
        looks = [self.head_look(j) for j in range(n)]
        for j, cell in enumerate(lay.head_cells):
            box = lay.head_boxes[j]
            c = snapped(cell)
            radii = (r if j == 0 else 0.0, r if j == n - 1 else 0.0, 0.0, 0.0)
            if self.very_basic:
                radii = (0.0, 0.0, 0.0, 0.0)
            if j == 0 and self._page_corner():
                self._paint_page_corner(p, c, radii)
            p.fillPath(rounded(c, radii), looks[j][0])
            if box.border[2]:
                p.fillRect(QRectF(c.left(), c.bottom() - box.border[2], c.width(), box.border[2]),
                           inner)
            if box.border[3]:   # the corner pixel belongs to the bottom border once
                p.fillRect(QRectF(c.left(), c.top(), box.border[3], c.height() - box.border[2]),
                           rule if j == 1 and self._page_corner() else inner)
        for (_, fg, weight), cell, lines, at in zip(looks, lay.head_cells, lay.head_lines,
                                                    lay.head_contents, strict=True):
            if exposed.meets(cell, em):
                p.setFont(font(em, weight))
                p.setPen(fg)
                draw_lines(lines, at, weight)

    def _paint_page_corner(self, p: QPainter, cell: QRectF, radii) -> None:
        """The shadow of the first title: it covers the table's border there. (What a browser paints
        of it outside the table is cut off: a widget has no room there.)"""
        sh = page_corner_shadow()
        shade = cell.adjusted(-sh.spread, -sh.spread, sh.spread, sh.spread).translated(sh.x, sh.y)
        around = tuple(r + sh.spread if r else 0.0 for r in radii)
        # Not QPainterPath.subtracted(): the two have a side in common but for the rounding of a float, and
        # at some widths it loses another side. The part of the cell that the shadow covers stays free.
        path = rounded(shade, around)
        path.addPath(rounded(cell.intersected(shade), radii))
        path.setFillRule(Qt.FillRule.OddEvenFill)
        p.fillPath(path, sh.colour)

    def _paint_row(self, p: QPainter, i: int, exposed: Exposed, inner: QColor, draw_lines,
                   owner: dict[int, int]) -> None:
        lay = self._layout
        em = px(TOKENS["emSize"])
        clipped = lay.clips[i] is not None
        if clipped:     # a row of a group: clipped to what the group shows, faded with it
            p.save()
            p.setClipRect(snapped(lay.clips[i]))
            p.setOpacity(min(max(self._fade[owner[i]].value, 0.0), 1.0))
        st = self._row_style(i)
        if st.background.alpha():
            p.fillRect(snapped(lay.rows[i]), st.background)
        rule = colour(TOKENS["borderColor"])
        light = self._light.get(i, 0.0)
        # (a stripe is almost clear: it does not say whether the ground is light or dark)
        tint = glow_tint(light, st.background if st.background.alpha() == 255
                         else colour(TOKENS["background"])) if light else None
        exposed_cells = [exposed.meets(cell, em) for cell in lay.cells[i]]
        for j, cell in enumerate(lay.cells[i]):
            if not exposed_cells[j]:
                continue
            box = lay.boxes[i][j]
            c = snapped(cell)
            cbg = self.cell_look(i, j)[0]
            if cbg.alpha():
                p.fillRect(c, cbg)
            if tint is not None:            # over the ground, under the lines and the text
                p.fillRect(c, tint)
            if box.border[0]:
                p.fillRect(QRectF(c.left(), c.top(), c.width(), box.border[0]), inner)
            if box.border[3]:   # the corner pixel belongs to the top border once
                p.fillRect(QRectF(c.left(), c.top() + box.border[0], box.border[3],
                                  c.height() - box.border[0]),
                           rule if j == 1 and self.definition else inner)
        for k, content in enumerate(lay.contents[i]):
            # (a widget cell has no lines: the child widget paints itself)
            if exposed_cells[k] and lay.lines[i][k]:
                _, fg, weight = self.cell_look(i, k)
                p.setFont(font(em, weight))
                p.setPen(fg)
                draw_lines(lay.lines[i][k], content, 400)
        if i in self._phase:
            self._paint_fold(p, i, lu_round(px(TOKENS["lineHeight"])), em, self.cell_look(i, 0)[1])
        if clipped:
            p.restore()

    def _paint_fold(self, p: QPainter, i: int, line: float, em: float, fg: QColor) -> None:
        """A collapsible row's chevron (turned 90 degrees while open, as the accordion's) before
        its text, and its summary after the first line of the text."""
        from fomantic_qt import accordion as acc
        from fomantic_qt import icon as _icon
        lay = self._layout
        content = lay.contents[i][0]
        icon_w, icon_h, gap = fold_icon_box()
        box = QRectF(content.left() - icon_w - gap, content.top() + (line - icon_h) / 2,
                     icon_w, icon_h)
        size = round(px(acc.TOKENS["titleFontSize"]))
        p.save()
        p.translate(box.center())
        p.rotate(90.0 * self._turn[i].value)
        _icon.draw(p, QPointF(-size / 2, -size / 2), "accordion-arrow", size, fg)
        p.restore()
        summary = self.rows[i].summary
        lines = lay.lines[i][0]
        if not summary or not lines:
            return
        weight = self.cell_look(i, 0)[2]
        spx = length(acc.TOKENS["summaryFontSize"], px(acc.TOKENS["titleFontSize"]))
        x = content.left() + text_width(lines[0], em, weight) + length(acc.TOKENS["summarySpacing"],
                                                                        spx)
        right = lay.cells[i][0].right() - lay.boxes[i][0].pad[1]
        shown = acc.elide(summary, spx, right - x)
        if shown:
            p.setFont(font(spx, 400))
            p.setPen(colour(acc.TOKENS["summaryColor"]))
            draw_text(p, QPointF(x, baseline(content.top(), line, em, weight)), shown)

    def _paint_focus_ring(self, p: QPainter, i: int) -> None:
        """A 1 px ring inside the focused collapsible row (the accordion title's focus blue)."""
        from fomantic_qt import accordion as acc
        r = snapped(self._layout.rows[i]).adjusted(1.5, 1.5, -1.5, -1.5)
        radius = px(acc.TOKENS["styledBorderRadius"])
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(colour(acc.TOKENS["focusRingColor"]), 1.0))
        p.drawRoundedRect(r, radius, radius)
        p.restore()


def declared_transitions(widget: Table) -> list[dict]:
    """The cells' transition timing, read back from the live tracks: the first header cell
    (``th1``) and the first body cell (``r1c1``)."""
    out = []
    for part, tracks in (("th1", widget._head_tracks), ("r1c1", widget._row_tracks[0])):
        for spec in TRANSITIONS:
            anim = tracks[spec["property"]].anim
            curve = anim.easingCurve()
            out.append({"part": part, "property": spec["property"],
                        "duration_ms": float(anim.duration()), "delay_ms": spec["delay_ms"],
                        "easing_type": curve.type().name, "bezier": bezier_of(curve)})
    return out
