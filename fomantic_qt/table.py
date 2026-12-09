# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and table.css (MIT); see
# NOTICE.
"""Fomantic `.ui.table`: a header row and body rows of text cells, `celled`,
`striped`, `selectable` (row hover), `compact`, `very basic`, and the row states
`active`, `positive`, `negative`, `error`, `warning` and `disabled`.

``Table(headers, rows, ...)`` lays the table out the way Chromium lays out
``table-layout: auto`` with ``border-collapse: separate; border-spacing: 0``:
the table is ``width: 100%`` of ``width`` and every column's width is its
widest cell's max-content width (text, padding, left border) plus that
column's share of the excess, in proportion to those max-content widths, in
1/64 px. A `th` has ``13px 11px`` padding and a bottom border, a `td`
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

Not ported: `definition`, `structured` (row / column spans), `sortable`, `fixed`,
`collapsing`, `padded`, `attached`, `inverted`, colours and `marked` rows, cell
states (`td.positive`), `tfoot`, `basic` (without `very`), text alignment,
`single line`, the sizes, `stackable` and the stacked small-screen layout
(the harness page is 800 px wide), selectable cells and links, text that wraps
in a cell.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._box import (BoxWidget, LayoutWidth, baseline, draw_text, font, rounded,
                              text_width)
from fomantic_qt._css import Track, bezier_of, colour, ms, px, mark_px
from fomantic_qt._snap import snap_edge
from fomantic_qt._textflow import lu_floor, lu_round

__all__ = ["Table", "RowSpec", "TOKENS", "TRANSITIONS", "STATES", "layout", "resolve_row",
           "declared_transitions"]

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
    "positiveColor": "#2c662d", "positiveBackgroundColor": "#fcfff5",
    "positiveBackgroundHover": "#f7ffe6", "positiveColorHover": "#275b28",
    "negativeColor": "#9f3a38", "negativeBackgroundColor": "#fff6f6",
    "negativeBackgroundHover": "#ffe7e7", "negativeColorHover": "#943634",
    "errorColor": "#9f3a38", "errorBackgroundColor": "#fff6f6",
    "errorBackgroundHover": "#ffe7e7", "errorColorHover": "#943634",
    "warningColor": "#573a08", "warningBackgroundColor": "#fffaf3",
    "warningBackgroundHover": "#fff4e4", "warningColorHover": "#493107",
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


@dataclass(frozen=True)
class RowSpec:
    cells: tuple[str, ...]
    state: str | None = None


@dataclass
class RowStyle:
    background: QColor         # the `tr` background (transparent: the table's shows)
    color: QColor              # the text colour the cells inherit (or their own, if disabled)


def resolve_row(state: str | None = None, hover: bool = False, striped: bool = False) -> RowStyle:
    """A body row's background and text colour. State rules (`.ui.ui.ui.ui.table tr.positive`)
    beat the stripe; on a selectable table the hover beats both, with the state's own hover
    colours (`tr.positive:hover`) where it has them."""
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
            bg, fg = colour(T["activeBackgroundColor"]), colour(T["activeColor"])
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


def _cell_box(header: bool, col: int, ncols: int, body_row: int, compact: bool, celled: bool,
              very_basic: bool) -> CellBox:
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
    pad = (pt, pr, pb, pl)
    bt = 0.0 if header or body_row == 0 else ROW_BORDER_PX
    bb = ROW_BORDER_PX if header else 0.0
    bl = BORDER_LEFT_PX if celled and col > 0 else 0.0
    return CellBox(pad, (bt, 0.0, bb, bl))  # type: ignore[arg-type]


def layout(headers: tuple[str, ...], rows: tuple[RowSpec, ...], celled: bool = False,
           compact: bool = False, very_basic: bool = False,
           width: float | None = 768.0) -> Layout:
    """Column widths, row heights and every cell rect, as Chromium lays the table out;
    ``width=None``: the shrink-to-fit width (every column at its max-content)."""
    T = TOKENS
    n = len(headers)
    em = px(T["emSize"])
    bw = 0.0 if very_basic else px(T["borderWidth"])
    line = lu_round(px(T["lineHeight"]))
    head_w = _WEIGHTS[T["headerFontWeight"]]
    hboxes = [_cell_box(True, j, n, 0, compact, celled, very_basic) for j in range(n)]
    bboxes = [[_cell_box(False, j, n, i, compact, celled, very_basic) for j in range(n)]
              for i in range(len(rows))]

    def extra(box: CellBox) -> float:
        p = box.lu_pad()
        return p[1] + p[3] + box.border[1] + box.border[3]

    # a column's max-content: its widest cell with its paddings and left border
    maxc = []
    for j in range(n):
        w = text_width(headers[j], em, head_w) + extra(hboxes[j])
        for i, r in enumerate(rows):
            w = max(w, text_width(r.cells[j], em, 400) + extra(bboxes[i][j]))
        maxc.append(w)
    total = sum(maxc)
    if width is None:
        width = total + 2 * bw
    avail = width - 2 * bw
    if avail < total:
        raise ValueError("the table is narrower than its content (wrapping cells are not ported)")
    spare = avail - total
    col_w = [lu_floor(m + spare * m / total) for m in maxc]
    # the last column takes what flooring left over (the table is exactly `avail` wide)
    col_w[-1] = avail - sum(col_w[:-1])
    xs, x = [], bw
    for w in col_w:
        xs.append(x)
        x += w

    def row_h(boxes) -> float:
        return max(b.border[0] + b.lu_pad()[0] + line + b.lu_pad()[2] + b.border[2]
                   for b in boxes)

    y = bw
    hh = row_h(hboxes)
    head = QRectF(bw, y, avail, hh)
    head_cells = [QRectF(xs[j], y, col_w[j], hh) for j in range(n)]
    y += hh
    row_rects, cell_rects = [], []
    for i in range(len(rows)):
        h = row_h(bboxes[i])
        row_rects.append(QRectF(bw, y, avail, h))
        cell_rects.append([QRectF(xs[j], y, col_w[j], h) for j in range(n)])
        y += h
    return Layout(width, y + bw, bw, col_w, xs, head, head_cells, hboxes, row_rects, cell_rects,
                  bboxes)


def snap(v: float) -> int:
    return snap_edge(v)


def snapped(r: QRectF) -> QRectF:
    left, top = snap(r.left()), snap(r.top())
    return QRectF(left, top, snap(r.right()) - left, snap(r.bottom()) - top)


# -- the widget -----------------------------------------------------------------------

class Table(BoxWidget):
    """`.ui.table`; see the module docstring.

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``)."""

    _width = LayoutWidth()

    clicked = Signal()

    def __init__(self, headers: tuple[str, ...], rows: tuple, celled: bool = False,
                 striped: bool = False, selectable: bool = False, compact: bool = False,
                 very_basic: bool = False, width: float | None = 768.0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.headers = tuple(headers)
        self.rows = tuple(r if isinstance(r, RowSpec) else RowSpec(*r) for r in rows)
        for r in self.rows:
            if r.state not in STATES:
                raise ValueError(f"unknown row state {r.state!r}")
            if len(r.cells) != len(self.headers):
                raise ValueError("every row needs one cell per header")
        self.celled, self.striped, self.selectable = celled, striped, selectable
        self.compact, self.very_basic = compact, very_basic
        self._width = width
        self._layout = layout(self.headers, self.rows, celled, compact, very_basic, self._width)
        self._hover = -1
        self.setMouseTracking(True)

        def dur() -> float:
            return ms(TOKENS["defaultDuration"])

        def track(prop, value):
            return Track(self, prop, value, dur(), TOKENS["defaultEasing"], self.update)
        head_fg = colour(TOKENS["headerColor"])
        self._head_tracks = {"background": track("background", self._head_bg()),
                             "color": track("color", head_fg)}
        self._row_tracks = []
        for i in range(len(self.rows)):
            st = self._row_style(i)
            self._row_tracks.append({"background": track("background", TRANSPARENT),
                                     "color": track("color", self._cell_color(i, st))})
        self._resize_to_layout()

    def _resize_to_layout(self) -> None:
        if self.follows_layout():
            self.setFixedHeight(snap(self._layout.height))      # the width is the layout's
        else:
            self.setFixedSize(snap(self._layout.width), snap(self._layout.height))

    def natural_width(self) -> float:
        return layout(self.headers, self.rows, self.celled, self.compact, self.very_basic,
                      None).width

    def relayout(self) -> None:
        self._layout = layout(self.headers, self.rows, self.celled, self.compact,
                              self.very_basic, self._width)
        self._resize_to_layout()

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

    def _head_bg(self) -> QColor:
        return TRANSPARENT if self.very_basic else colour(TOKENS["headerBackground"])

    def _row_style(self, i: int) -> RowStyle:
        striped_row = self.striped and i % 2 == 1          # tbody > tr:nth-child(2n)
        hover = self.selectable and i == self._hover
        return resolve_row(self.rows[i].state, hover, striped_row)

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

    # -- geometry --------------------------------------------------------------------
    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(snap(self.width_hint()), snap(self._layout.height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def box_dict(self) -> dict:
        return {"x": 0.0, "y": 0.0, "width": self._layout.width, "height": self._layout.height}

    def row_at(self, pos) -> int:
        """The body row under ``pos`` that can be hovered (a disabled row cannot)."""
        p = QPointF(pos)
        for i, r in enumerate(self._layout.rows):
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

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton \
                and QRectF(self.rect()).contains(event.position()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # -- painting --------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        T, lay = TOKENS, self._layout
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        em = px(T["emSize"])
        rect = QRectF(0, 0, self.width(), self.height())
        r = px(T["borderRadius"])
        if not self.very_basic:
            p.fillPath(rounded(rect, r), colour(T["background"]))
            bw = lay.border
            p.fillPath(rounded(rect, r).subtracted(
                rounded(rect.adjusted(bw, bw, -bw, -bw), max(r - bw, 0.0))), colour(T["borderColor"]))
        inner = colour(T["internalBorderColor"])
        # header cells: background (the first and last have the table's top radii), borders, text
        head_bg = self._head_tracks["background"].value
        n = len(self.headers)
        for j, cell in enumerate(lay.head_cells):
            box = lay.head_boxes[j]
            c = snapped(cell)
            radii = (r if j == 0 else 0.0, r if j == n - 1 else 0.0, 0.0, 0.0)
            if self.very_basic:
                radii = (0.0, 0.0, 0.0, 0.0)
            p.fillPath(rounded(c, radii), head_bg)
            if box.border[2]:
                p.fillRect(QRectF(c.left(), c.bottom() - box.border[2], c.width(), box.border[2]),
                           inner)
            if box.border[3]:   # the corner pixel belongs to the bottom border once
                p.fillRect(QRectF(c.left(), c.top(), box.border[3],
                                  c.height() - box.border[2]), inner)
        hfg = self._head_tracks["color"].value
        p.setFont(font(em, _WEIGHTS[T["headerFontWeight"]]))
        p.setPen(hfg)
        for j, cell in enumerate(lay.head_cells):
            box = lay.head_boxes[j]
            top = cell.top() + box.border[0] + box.pad[0]
            draw_text(p, QPointF(cell.left() + box.border[3] + box.pad[3],
                                 baseline(top, lu_round(px(T["lineHeight"])), em,
                                          _WEIGHTS[T["headerFontWeight"]])), self.headers[j])
        # body rows: the row background, the cells' own background, borders, text
        for i, row in enumerate(lay.rows):
            st = self._row_style(i)
            if st.background.alpha():
                p.fillRect(snapped(row), st.background)
            tracks = self._row_tracks[i]
            for j, cell in enumerate(lay.cells[i]):
                box = lay.boxes[i][j]
                c = snapped(cell)
                cbg = tracks["background"].value
                if cbg.alpha():
                    p.fillRect(c, cbg)
                if box.border[0]:
                    p.fillRect(QRectF(c.left(), c.top(), c.width(), box.border[0]), inner)
                if box.border[3]:   # the corner pixel belongs to the top border once
                    p.fillRect(QRectF(c.left(), c.top() + box.border[0], box.border[3],
                                      c.height() - box.border[0]), inner)
            p.setFont(font(em, 400))
            p.setPen(tracks["color"].value)
            for j, cell in enumerate(lay.cells[i]):
                box = lay.boxes[i][j]
                top = cell.top() + box.border[0] + box.pad[0]
                draw_text(p, QPointF(cell.left() + box.border[3] + box.pad[3],
                                     baseline(top, lu_round(px(T["lineHeight"])), em, 400)),
                             self.rows[i].cells[j])
        p.end()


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
