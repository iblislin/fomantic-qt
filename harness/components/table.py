# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.table`: the default table, `celled`, `striped`, `compact`,
`very basic`, and a `selectable` table with one row in each state (plain, `active`,
`positive`, `negative`, `warning`, `disabled`).

Markup is this module's own (the markup policy in harness.component): a `table` with
a `thead` row of two `th` and `tbody` rows of two `td`. The specimen root is the table.
Every row is a part ``r<i>``, every cell ``r<i>c<j>`` and the header cells ``th<j>``.

The `app` table is what an application's data table needs beyond text: a third column whose cells
hold widgets (an empty block of a fixed size in the markup, a ``QWidget`` of that size in Qt, put
in by ``set_rows``), rows nested under the one above (`indents`, a `padding-left` on the first
`td` in the markup) and the pointer over a widget cell. A widget is the part ``w<i>c<j>``.
The table is 768 px wide in an 800 px page (table.css stacks a table below 768 px).

The `span` tables have a full-width group row in the body (`<td colspan="2"><b>`, a `Span` of
both columns in Qt, bold): the row's cell is one part, ``r<i>c1``, with the group's paddings and
borders, and the row's own colours. The reference is the plain `ui table` class, not `structured`:
Fomantic's `structured` switches the table to `border-collapse` with other side borders, which the
port does not model (the colspan itself is plain HTML).

The `definition` tables: an empty first title, a row in each state, a row whose first cell is
`td.ignored` and one with a `td.definition` in another column, a `thead.full-width`, no `thead` at
all (`left aligned` changes nothing and tells its markup apart), and the table of an application:
`compact celled striped selectable`, with widgets in the first and in the second column.

The table is CSS only in Fomantic, so there is no module JS: tier 4 compares hover
tracking (the pointer over a disabled row is over the table only, as its cells are
`pointer-events: none`), click counting and `.active` staying put on a click.

The tr of a state row is where the background and text colour sit and the cells
inherit the colour; a `selectable` table's hover changes the row's background at once
and the cells fade their colour over 0.1 s (tier 3).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable, Part,
                               Specimen, TokenSpec, TransitionSample)

PAGE_PAD = 16
VIEWPORT_W = 800
TABLE_W = VIEWPORT_W - 2 * PAGE_PAD
CELL = 320
HEADERS = ("Name", "Status")
PLAIN = ((("John", "Pending"), None), (("Jamie", "Approved"), None), (("Jill", "Denied"), None))
STATE_ROWS = ((("John", "Pending"), None), (("Jamie", "Selected"), "active"),
              (("Jill", "Approved"), "positive"), (("Jack", "Denied"), "negative"),
              (("Jess", "Expiring"), "warning"), (("Joan", "Archived"), "disabled"))


@dataclass(frozen=True)
class W:
    """A widget cell: an empty block of this size (a `div` in the markup, a QWidget in Qt)."""
    width: int
    height: int


@dataclass(frozen=True)
class Group:
    """A bold cell spanning ``columns`` columns: `<td colspan><b>text</b></td>` in the markup, a
    ``Span`` of the same text in Qt."""
    text: str
    columns: int


GROUP = "Latest models in the catalogue"


APP_HEADERS = ("Name", "Detail", "Action")
INDENT_PX = 21.0      # one nesting level: 1.5em of the 14 px page
APP_PAD_LEFT = 9.8    # a compact table's cell padding (0.7em)
APP_ROWS = ((("Total", "1.2 GB", W(56, 30)), None),
            (("Process A", "800 MB", "Idle"), None),
            (("Process B", W(40, 12), W(40, 29)), None))
APP_INDENTS = (0, 1, 2)
SPAN_ROWS = ((("John", "Pending"), None), ((Group(GROUP, 2),), None),
             (("Jamie", "Approved"), None), (("Jill", "Denied"), None))
# `definition`: (cells, state) as above; DEFINED has a `td.ignored` first cell in its second row and a
# `td.definition` in the third column of its third (plain) and last (disabled) row
DEFINED_HEADERS = ("Name", "Value", "Note")
DEFINED = ((("Title", "A report", "short"), None), (("Not a name", "plain", "ignored"), None),
           (("Pages", "80", "also a name"), None), (("Old title", "Notes", "also a name"), "disabled"))
DEFINED_CELLS = {(1, 0): "ignored", (2, 2): "definition", (3, 2): "definition"}
NAMED_ROWS = ((("Engine", W(40, 12)), None), (("Model", "r3.2"), None), ((W(56, 30), "ready"), None),
              (("Memory", "1.2 GB"), "positive"), (("Selected", "yes"), "active"))
HOVER_ROWS = (1, 2, 3, 4, 5)       # the rows a pointer can be over (the sixth is disabled)


@dataclass(frozen=True)
class Variant:
    id: str
    classes: str
    rows: tuple
    qt: dict
    states: tuple[str, ...] = ("default",)
    headers: tuple[str, ...] = HEADERS
    indents: tuple[int, ...] = ()
    cells: dict = field(default_factory=dict)       # {(row, cell): the class of its td}
    thead: str | None = ""                          # the class of the thead; None: no thead


VARIANTS: tuple[Variant, ...] = (
    Variant("default", "ui table", PLAIN, {}),
    Variant("celled", "ui celled table", PLAIN, {"celled": True}),
    Variant("striped", "ui striped table", PLAIN, {"striped": True}),
    Variant("compact", "ui compact table", PLAIN, {"compact": True}),
    Variant("very-basic", "ui very basic table", PLAIN, {"very_basic": True}),
    Variant("selectable", "ui selectable table", STATE_ROWS, {"selectable": True},
            ("default", *(f"hover-{i}" for i in HOVER_ROWS))),
    Variant("app", "ui compact celled striped selectable table", APP_ROWS,
            {"compact": True, "celled": True, "striped": True, "selectable": True},
            ("default", "hover-1", "hover-2", "hover-3"), APP_HEADERS, APP_INDENTS),
    Variant("span", "ui table", SPAN_ROWS, {}),
    Variant("span-celled", "ui celled table", SPAN_ROWS, {"celled": True}),
    Variant("definition", "ui definition table", STATE_ROWS, {"definition": True},
            headers=("", "Status")),
    Variant("definition-cells", "ui celled definition table", DEFINED,
            {"celled": True, "definition": True}, headers=DEFINED_HEADERS, cells=DEFINED_CELLS),
    Variant("definition-full", "ui striped definition table", DEFINED,
            {"striped": True, "definition": True, "full_width_head": True},
            headers=DEFINED_HEADERS, thead="full-width"),
    Variant("definition-headless", "ui left aligned definition table", PLAIN,
            {"definition": True, "head": False}, thead=None),
    Variant("definition-basic", "ui very basic definition table", SPAN_ROWS,
            {"very_basic": True, "definition": True}),
    Variant("definition-app", "ui compact celled striped selectable definition table", NAMED_ROWS,
            {"compact": True, "celled": True, "striped": True, "selectable": True,
             "definition": True}, ("default", *(f"hover-{i}" for i in HOVER_ROWS))),
)
BY_ID = {v.id: v for v in VARIANTS}


def _td(cell, style: str = "", cls: str | None = None) -> str:
    if cls:
        style += f' class="{cls}"'
    if isinstance(cell, Group):
        return f'<td colspan="{cell.columns}"{style}><b>{cell.text}</b></td>'
    inner = (f'<div style="width: {cell.width}px; height: {cell.height}px"></div>'
             if isinstance(cell, W) else cell)
    return f"<td{style}>{inner}</td>"


def _inner(v: Variant) -> str:
    head = "" if v.thead is None else (
        f"<thead{f' class={chr(34)}{v.thead}{chr(34)}' if v.thead else ''}><tr>"
        + "".join(f"<th>{h}</th>" for h in v.headers) + "</tr></thead>")
    body = ""
    for i, (cells, st) in enumerate(v.rows):
        level = v.indents[i] if i < len(v.indents) else 0
        first = (f' style="padding-left: {APP_PAD_LEFT + level * INDENT_PX:g}px"' if level else "")
        tds = "".join(_td(c, first if j == 0 else "", v.cells.get((i, j))) for j, c in enumerate(cells))
        body += f'<tr{f" class={chr(34)}{st}{chr(34)}" if st else ""}>{tds}</tr>'
    return f"{head}<tbody>{body}</tbody>"


MARKUP = "\n".join(f'<table class="{v.classes}">{_inner(v)}</table>' for v in VARIANTS)

SIDES = ("Top", "Right", "Bottom", "Left")
BORDER_PROPS = tuple(f"border{s}{k}" for k in ("Width", "Color") for s in SIDES)
CELL_DECLARED = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
                 "borderBottomWidth", "borderLeftWidth", "borderLeftColor", "fontWeight",
                 "fontSize")
TH_DECLARED = CELL_DECLARED + ("borderBottomColor",)

_TOKEN_KINDS = (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("lineHeight", "length"), ("borderRadius", "length"), ("background", "colour"),
    ("color", "colour"), ("borderWidth", "length"), ("borderColor", "colour"),
    ("internalBorderColor", "colour"), ("cellVerticalPadding", "length"),
    ("cellHorizontalPadding", "length"), ("headerBackground", "colour"),
    ("headerColor", "colour"), ("headerVerticalPadding", "length"),
    ("headerHorizontalPadding", "length"), ("headerFontWeight", "weight"),
    ("compactVerticalPadding", "length"), ("compactHorizontalPadding", "length"),
    ("stripedBackground", "colour"), ("selectableBackground", "colour"),
    ("selectableTextColor", "colour"), ("disabledTextColor", "colour"),
    ("activeColor", "colour"), ("activeBackgroundColor", "colour"),
    ("activeBackgroundHover", "colour"), ("activeColorHover", "colour"),
    *((f"{s}{n}", "colour") for s in ("positive", "negative", "error", "warning")
      for n in ("Color", "BackgroundColor", "BackgroundHover", "ColorHover")),
    ("definitionPageBackground", "colour"), ("definitionHeaderBackground", "colour"),
    ("definitionHeaderColor", "colour"), ("definitionHeaderFontWeight", "weight"),
    ("definitionColumnBackground", "colour"), ("definitionColumnFontWeight", "weight"),
    ("definitionColumnColor", "colour"), ("coloredBorderSize", "length"),
    ("coloredBorderSizeCover", "length"),
)
TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in _TOKEN_KINDS)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import table
        old = table.TOKENS[name]
        table.TOKENS[name] = value
        return f"table.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _stripes_on_odd_rows() -> str:
    """A cascade bug no token reveals: `tr:nth-child(2n)` read as the first, third, ... row."""
    from fomantic_qt import table
    original = table.Table._row_style

    def row_style(self, i):
        st = self.rows[i].state
        hover = self.selectable and i == self._hover
        return table.resolve_row(st, hover, self.striped and i % 2 == 0)
    table.Table._row_style = row_style
    del original
    return "Table._row_style: the stripe lands on the odd rows"


def _very_basic_ignored() -> str:
    """A layout bug: a very basic table keeps its first and last cell paddings and header top."""
    from fomantic_qt import table
    original = table._cell_box

    def cell_box(header, col, ncols, body_row, compact, celled, very_basic, *a, **kw):
        return original(header, col, ncols, body_row, compact, celled, False, *a, **kw)
    table._cell_box = cell_box
    return "table._cell_box: `very basic` paddings are not applied"


def _square_header_corners() -> str:
    """Declared values right, painting wrong: the header's first and last cells have square
    corners (their own `border-radius` is lost; only the pixel at the corner shows it)."""
    from fomantic_qt import table
    original = table.rounded
    table.rounded = lambda rect, radius: original(rect, 0.0 if isinstance(radius, tuple) else radius)
    return "table.rounded: per-corner radii are dropped"


def _disabled_rows_hover() -> str:
    from fomantic_qt import table

    def row_at(self, pos):
        p = table.QPointF(pos)
        return next((i for i, r in enumerate(self._layout.rows) if r.contains(p)), -1)
    table.Table.row_at = row_at
    return "Table.row_at: a disabled row can be hovered (its cells keep their pointer events)"


def _click_activates() -> str:
    """A click moves `.active` (a page script in Fomantic's examples, not the CSS)."""
    from fomantic_qt import table
    original = table.Table.mouseReleaseEvent

    def release(self, event):
        i = self.row_at(event.position())
        if i >= 0:
            self.rows = tuple(table.RowSpec(r.cells, "active" if k == i else
                                            (None if r.state == "active" else r.state))
                              for k, r in enumerate(self.rows))
        original(self, event)
    table.Table.mouseReleaseEvent = release
    return "Table.mouseReleaseEvent: a click on a row activates it"


def _indent_ignored() -> str:
    from fomantic_qt import table
    original = table._cell_box

    def cell_box(header, col, ncols, body_row, compact, celled, very_basic, indent=0):
        return original(header, col, ncols, body_row, compact, celled, very_basic, 0)
    table._cell_box = cell_box
    return "table._cell_box: a nested row's first cell is not indented"


def _widget_height_ignored() -> str:
    from fomantic_qt import table
    original = table.widget_size
    table.widget_size = lambda w: (original(w)[0], 0.0)
    return "table.widget_size: a widget cell is no taller than nothing (its row stays a line)"


def _widgets_not_centred() -> str:
    """A widget shorter than its row sits at the top of its cell, not in the middle."""
    from fomantic_qt import table
    original = table.Table._place_widgets

    def place(self):
        original(self)
        for i, r in enumerate(self.rows):
            for j, c in enumerate(r.cells):
                if isinstance(c, table.QWidget):
                    box = self._layout.boxes[i][j]
                    c.move(c.x(), round(self._layout.rows[i].top() + box.border[0] + box.pad[0]))
    table.Table._place_widgets = place
    return "Table._place_widgets: a short widget is top-aligned in a taller row"


def _widget_cells_hide_the_pointer() -> str:
    from fomantic_qt import table
    table._CellFilter.eventFilter = lambda self, obj, event: False
    return "_CellFilter: the pointer over a widget cell is not over its row"


def _span_cell_narrow() -> str:
    """A span's cell is only as wide as its first column: its rect misses the columns it covers."""
    from fomantic_qt import table
    original = table.layout

    def layout(headers, rows, *args, **kwargs):
        lay = original(headers, rows, *args, **kwargs)
        for i, cols in enumerate(lay.cell_cols):
            for k, (first, ncols) in enumerate(cols):
                if ncols > 1:
                    lay.cells[i][k].setWidth(lay.col_w[first])
        return lay
    table.layout = layout
    return "table.layout: a span's cell is as wide as its first column only"


def _definition_ignores_the_cells() -> str:
    from fomantic_qt import table
    table.names_row = lambda spec, k, first, columns, definition: (
        "first" if definition and k == 0 else None)
    return "table.names_row: `td.ignored` and `td.definition` change nothing"


def _definition_without_the_rule() -> str:
    from fomantic_qt import table
    table._ruled = lambda box, k, definition: box
    return "table._ruled: the second column of a definition table has no left border of its own"


def _definition_page_corner_plain() -> str:
    """Declared values right, painting wrong: the table's border goes round the first title."""
    from fomantic_qt import table
    table.Table._paint_page_corner = lambda self, p, cell, radii: None
    return "Table._paint_page_corner: the first title does not cover the table's border"


def _definition_text_like_the_row() -> str:
    """The first cell takes the text colour of its row's state and of the hover."""
    from fomantic_qt import table
    original = table.Table.cell_look

    def look(self, row, k):
        bg, _, weight = original(self, row, k)
        return bg, self._row_tracks[row]["color"].value, weight
    table.Table.cell_look = look
    return "Table.cell_look: the first cell has the text colour of its row"


def _definition_measured_plain() -> str:
    """The bold text of the first column is measured in the normal weight."""
    from fomantic_qt import table
    original = table._weight_of
    table._weight_of = lambda cell, names=None: original(cell)
    return "table._weight_of: a definition cell is not bold"


MUTATIONS = (
    Mutation("token-definition", 1, _token("definitionColumnBackground", "rgba(0, 0, 0, 0.04)")),
    Mutation("definition-cells", 2, _definition_ignores_the_cells),
    Mutation("definition-rule", 2, _definition_without_the_rule),
    Mutation("definition-corner", 2, _definition_page_corner_plain),
    Mutation("definition-colour", 2, _definition_text_like_the_row),
    Mutation("definition-weight", 2, _definition_measured_plain),
    Mutation("token-selectable", 1, _token("selectableBackground", "rgba(0, 0, 0, 0.06)"),
             "off-by-one alpha in the token table"),
    Mutation("compact-padding", 2, _token("compactVerticalPadding", "8px"),
             "the compact cells are a pixel taller"),
    Mutation("stripes", 2, _stripes_on_odd_rows, "a cascade bug no token reveals"),
    Mutation("very-basic", 2, _very_basic_ignored, "a layout bug no token reveals"),
    Mutation("header-corners", 2, _square_header_corners,
             "declared values right, painting wrong: only the corner pixel shows it"),
    Mutation("duration", 3, _token("defaultDuration", "150ms"),
             "the cells' colour fade runs 150 ms instead of 100 ms"),
    Mutation("easing", 3, _token("defaultEasing", "linear"), "the fade is linear, not `ease`"),
    Mutation("indent", 2, _indent_ignored, "a nested row's first cell loses its indent"),
    Mutation("widget-height", 2, _widget_height_ignored, "a widget cell does not stretch its row"),
    Mutation("widget-centring", 2, _widgets_not_centred,
             "a shorter widget is not vertically centred in its row"),
    Mutation("widget-hover", 4, _widget_cells_hide_the_pointer,
             "the pointer over a widget cell is not over its row"),
    Mutation("disabled-hover", 4, _disabled_rows_hover,
             "a pointer over a disabled row hovers it, though its cells ignore the pointer"),
    Mutation("click-activates", 4, _click_activates,
             "a click moves .active, which Fomantic's CSS-only table never does"),
    Mutation("span-width", 2, _span_cell_narrow,
             "a colspan cell covers only its first column"),
)


def _qt_cell(cell):
    """The Qt cell for a markup cell: a string, a QWidget of the block's size, or a Span."""
    if isinstance(cell, W):
        from PySide6.QtWidgets import QWidget
        w = QWidget()
        w.setFixedSize(cell.width, cell.height)
        return w
    if isinstance(cell, Group):
        from fomantic_qt.table import Span
        return Span(cell.text, cell.columns, bold=True)
    return cell


def _qt_rows(v: Variant) -> list:
    return [[_qt_cell(c) for c in cells] for cells, _ in v.rows]


def _widget_cells(variant: str):
    v = BY_ID[variant]
    return [((i, j), c) for i, (cells, _) in enumerate(v.rows)
            for j, c in enumerate(cells) if isinstance(c, W)]


def _row_kwargs(v: Variant, i: int) -> dict:
    """What a ``RowSpec`` says of the classes of the cells of row ``i``."""
    return {"ignored": v.cells.get((i, 0)) == "ignored",
            "definition": tuple(j for (row, j), cls in v.cells.items()
                                if row == i and cls == "definition")}


def _layout(variant: str):
    from fomantic_qt import table
    v = BY_ID[variant]
    kw = v.qt
    rows = tuple(table.RowSpec(tuple(_qt_cell(c) for c in cells), st,
                               v.indents[i] if i < len(v.indents) else 0, **_row_kwargs(v, i))
                 for i, (cells, st) in enumerate(v.rows))
    return table.layout(v.headers, rows, kw.get("celled", False), kw.get("compact", False),
                        kw.get("very_basic", False), TABLE_W,
                        **{k: kw[k] for k in ("definition", "full_width_head", "head") if k in kw})


def _logical_index(lay, row: int, column: int) -> int:
    """The logical cell of 0-based body row ``row`` that covers the 0-based ``column``."""
    return next(k for k, (first, n) in enumerate(lay.cell_cols[row])
                if first <= column < first + n)


class TableComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"table-{v.id}", variant=v.id, tag=found[v.id].tag,
                         classes=v.classes, inner_html=found[v.id].inner_html, text="",
                         states=v.states)
                for v in VARIANTS]

    def browser_state(self, state):
        if state.startswith("hover-"):
            n = int(state.removeprefix("hover-"))
            return BrowserState(force=((f"tbody tr:nth-child({n})", ("hover",)),))
        return BrowserState()

    def probe_points_for(self, specimen_id, img, style):
        """Flat colours from the library's own layout: the header and every body row's padding
        clear of text, the table's border on three sides, the pixel of the second column's left
        border (`celled`), the second row's top border, and the corners (the table's radius and
        the header's)."""
        lay = _layout(specimen_id.removeprefix("table-"))
        w, h = int(lay.width), int(lay.height)
        x2 = lay.col_x[1]
        f = math.floor
        pts = {"th-pad": (f(x2) + 3, f(lay.head.bottom()) - 6),
               "th-corner": (f(lay.head.left()), f(lay.head.top())),
               "th-border": (f(lay.col_x[0]) + 3, f(lay.head.bottom()) - 1),
               "divider": (f(x2), f(lay.rows[0].center().y())),
               "left": (0, h // 2), "top": (w // 2, 0), "right": (w - 1, h // 2),
               "corner-tl": (0, 0), "corner-bl": (0, h - 1),
               "top-first": (f(lay.col_x[0]) + 20, 0), "th1-pad": (f(lay.col_x[0]) + 3, f(lay.head.bottom()) - 4),
               "left-first": (0, 12)}
        if len(lay.rows) > 1:
            pts["row2-border"] = (f(x2) + 3, f(lay.rows[1].top()))
        for i, row in enumerate(lay.rows):
            pts[f"r{i + 1}-pad"] = (f(x2) + 3, f(row.bottom()) - 3)
            pts[f"r{i + 1}-edge"] = (f(lay.col_x[0]) + 2, f(row.bottom()) - 3)
        # a widget cell is transparent: the row's own colour (hover, stripe) shows through it
        for (i, j), c in _widget_cells(specimen_id.removeprefix("table-")):
            pts[f"w{i + 1}c{j + 1}-fill"] = (f(lay.contents[i][j].center().x()),
                                             f(lay.contents[i][j].center().y()))
        # The points come from the library's layout; a library whose layout is wrong (a
        # mutation) must make the pixels differ, not fall off the reference's image.
        iw, ih = img.size
        return {k: (min(max(x, 0), iw - 1), min(max(y, 0), ih - 1)) for k, (x, y) in pts.items()}

    def probe_points(self, img, style):
        raise NotImplementedError("table probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.table import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.table import RowSpec, Table
        v = BY_ID[specimen.variant]
        if v.indents or any(isinstance(c, W) for cells, _ in v.rows for c in cells):
            # the way an application fills a table: an empty one, then its body
            w = Table(v.headers, width=TABLE_W, parent=parent, **v.qt)
            w.set_rows([(cells, st) if st else cells for cells, (_, st) in
                        zip(_qt_rows(v), v.rows, strict=True)], indents=v.indents)
        else:
            w = Table(v.headers, tuple(RowSpec(tuple(_qt_cell(c) for c in cells), st,
                                               **_row_kwargs(v, i))
                                       for i, (cells, st) in enumerate(v.rows)),
                      width=TABLE_W, parent=parent, **v.qt)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        if state.startswith("hover-"):
            n = int(state.removeprefix("hover-"))
            c = widget.layout().rows[n - 1].center()
            QApplication.sendEvent(widget, QMouseEvent(
                QEvent.Type.MouseMove, QPointF(c), widget.mapToGlobal(QPointF(c)),
                Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt import table as T
        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px, px
        from fomantic_qt.table import content_of
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QWidget

        lay = widget.layout()
        em = px(T.TOKENS["emSize"])
        r = fmt_px(px(T.TOKENS["borderRadius"]))
        inner = css_colour(T.colour(T.TOKENS["internalBorderColor"]))

        def rect(q):
            return {"x": q.x(), "y": q.y(), "width": q.width(), "height": q.height()}

        rule = css_colour(T.colour(T.TOKENS["borderColor"]))

        def cell_style(box, ruled=False, **kw):
            t, rr, b, left = box.pad
            # a zero-width border's colour is `currentColor`
            return {"paddingTop": fmt_px(t), "paddingRight": fmt_px(rr),
                    "paddingBottom": fmt_px(b), "paddingLeft": fmt_px(left),
                    "borderBottomWidth": fmt_px(box.border[2]),
                    "borderBottomColor": inner if box.border[2] else kw["color"],
                    "borderLeftWidth": fmt_px(box.border[3]),
                    "borderLeftColor": (rule if ruled else inner) if box.border[3] else kw["color"],
                    "fontSize": fmt_px(em), **kw}

        parts = {}
        n = len(widget.headers)
        for j in range(n if widget.head else 0):
            box = lay.head_boxes[j]
            bg, fg, weight = widget.head_look(j)
            parts[f"th{j + 1}"] = {"rect": rect(lay.head_cells[j]), "style": plain_part(cell_style(
                box, ruled=j == 1 and widget.definition and not widget.full_width_head,
                color=css_colour(fg), backgroundColor=css_colour(bg), fontWeight=str(weight),
                borderTopWidth=fmt_px(box.border[0]), boxShadow=widget.head_shadow(j),
                borderTopLeftRadius=r if j == 0 else "0px",
                borderTopRightRadius=r if j == n - 1 else "0px"))}
        for i in range(len(widget.rows)):
            st = widget.row_style(i)
            parts[f"r{i + 1}"] = {"rect": rect(lay.rows[i]), "style": plain_part({
                "color": css_colour(st.color), "backgroundColor": css_colour(st.background)})}
            # one part per logical cell, named by its first column (a span is `r<i>c<first>`)
            for k, (first, _) in enumerate(lay.cell_cols[i]):
                box = lay.boxes[i][k]
                name = f"r{i + 1}c{first + 1}"
                bg, fg, weight = widget.cell_look(i, k)
                if isinstance(widget.rows[i].cells[k], T.Span):
                    # (the text of a bold span is in a `<b>`: this is the td)
                    weight = T._weight_of("", widget._names(i, k))
                parts[name] = {"rect": rect(lay.cells[i][k]), "style": plain_part(cell_style(
                    box, ruled=k == 1 and widget.definition, color=css_colour(fg),
                    backgroundColor=css_colour(bg), fontWeight=str(weight), borderTopWidth=fmt_px(box.border[0]),
                    borderTopColor=inner))}
                if isinstance(content_of(widget.rows[i].cells[k]), QWidget):
                    # a bare block: it inherits the cell's colour and paints nothing; its box
                    # is where the widget really is, not where the layout says it should be
                    parts[f"w{i + 1}c{first + 1}"] = {
                        "rect": rect(QRectF(content_of(widget.rows[i].cells[k]).geometry())),
                        "style": plain_part({"color": css_colour(fg)})}
        bw = lay.border
        root_box = Box(background=QColor(0, 0, 0, 0) if widget.very_basic else
                       T.colour(T.TOKENS["background"]), color=T.colour(T.TOKENS["color"]),
                       radius=px(T.TOKENS["borderRadius"]), font_px=em)
        border_css = {}
        for side in SIDES:
            border_css[f"border{side}Width"] = fmt_px(bw)
            border_css[f"border{side}Color"] = css_colour(
                T.colour(T.TOKENS["color"]) if widget.very_basic else
                T.colour(T.TOKENS["borderColor"]))
        return {"style": {**root_box.css(), **border_css}, "parts": parts,
                "box": widget.box_dict()}

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.table import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        hexa = QColor.NameFormat.HexArgb
        out = {}
        if len(widget.rows) >= 3:
            out["r1c1-color"] = widget.row_track(0, "color").value.name(hexa)
            out["r3c1-color"] = widget.row_track(2, "color").value.name(hexa)
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        lay = widget.layout()
        if part.startswith("th"):
            c = lay.head_cells[int(part[2:]) - 1].center()
        elif part.startswith("w"):      # a widget cell's content: w<row>c<column>
            row, _, col = part[1:].partition("c")
            r, k = int(row) - 1, _logical_index(lay, int(row) - 1, int(col) - 1)
            c = lay.contents[r][k].center()
        else:
            row, _, col = part[1:].partition("c")
            r, k = int(row) - 1, _logical_index(lay, int(row) - 1, int(col) - 1)
            c = lay.cells[r][k].center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_hover_row(self, widget):
        return widget.hover_row()

    def qt_active_row(self, widget):
        return widget.active_row()


def _selector_parts():
    out = [Part(f"th{j}", f"thead th:nth-child({j})", declared=TH_DECLARED) for j in (1, 2, 3)]
    out += [Part(f"r{i}", f"tbody tr:nth-child({i})") for i in range(1, len(STATE_ROWS) + 1)]
    out += [Part(f"r{i}c{j}", f"tbody tr:nth-child({i}) td:nth-child({j})",
                 declared=CELL_DECLARED)
            for i in range(1, len(STATE_ROWS) + 1) for j in (1, 2, 3)]
    # a widget cell's block, where the table has one
    out += [Part(f"w{i}c{j}", f"tbody tr:nth-child({i}) td:nth-child({j}) > div")
            for i in range(1, len(APP_ROWS) + 1) for j in (1, 2, 3)]
    return tuple(out)


COMPONENT = TableComponent(
    name="table",
    fomantic_type="collection",
    fomantic_name="table",
    markup=MARKUP,
    wanted={v.id: v.classes for v in VARIANTS},
    css=("reset", "site", "table"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=_selector_parts(),
    declared_extra=BORDER_PROPS,
    transitions=(TransitionSample("table-selectable", "hover-1"),
                 TransitionSample("table-selectable", "hover-3")),
    timing_specimen="table-selectable",
    timing_parts=("th1", "r1c1"),
    frame_values=(FrameValue("r1c1-color", "r1c1", "color", "colour"),
                  FrameValue("r3c1-color", "r3c1", "color", "colour")),
    observables=(
        Observable("hover-row", qt="qt_hover_row",
                   js="[...el.querySelectorAll(':scope > tbody > tr')]"
                      ".findIndex(r => r.matches(':hover'))"),
        Observable("active-row", qt="qt_active_row",
                   js="[...el.querySelectorAll(':scope > tbody > tr')]"
                      ".findIndex(r => r.classList.contains('active'))"),
    ),
    mutations=MUTATIONS,
)
