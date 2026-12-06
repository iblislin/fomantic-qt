# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.table`: the default table, `celled`, `striped`, `compact`,
`very basic`, and a `selectable` table with one row in each state (plain, `active`,
`positive`, `negative`, `warning`, `disabled`).

Markup is this module's own (the markup policy in harness.component): a `table` with
a `thead` row of two `th` and `tbody` rows of two `td`. The specimen root is the table.
Every row is a part ``r<i>``, every cell ``r<i>c<j>`` and the header cells ``th<j>``.
The table is 768 px wide in an 800 px page (table.css stacks a table below 768 px).

The table is CSS only in Fomantic, so there is no module JS: tier 4 compares hover
tracking (the pointer over a disabled row is over the table only, as its cells are
`pointer-events: none`), click counting and `.active` staying put on a click.

The tr of a state row is where the background and text colour sit and the cells
inherit the colour; a `selectable` table's hover changes the row's background at once
and the cells fade their colour over 0.1 s (tier 3).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable, Part,
                               Specimen, TokenSpec, TransitionSample)

PAGE_PAD = 16
VIEWPORT_W = 800
TABLE_W = VIEWPORT_W - 2 * PAGE_PAD
CELL = 320
HEADERS = ("Name", "Status")
PLAIN = (("John", "Pending", None), ("Jamie", "Approved", None), ("Jill", "Denied", None))
STATE_ROWS = (("John", "Pending", None), ("Jamie", "Selected", "active"),
              ("Jill", "Approved", "positive"), ("Jack", "Denied", "negative"),
              ("Jess", "Expiring", "warning"), ("Joan", "Archived", "disabled"))
HOVER_ROWS = (1, 2, 3, 4, 5)       # the rows a pointer can be over (the sixth is disabled)


@dataclass(frozen=True)
class Variant:
    id: str
    classes: str
    rows: tuple
    qt: dict
    states: tuple[str, ...] = ("default",)


VARIANTS: tuple[Variant, ...] = (
    Variant("default", "ui table", PLAIN, {}),
    Variant("celled", "ui celled table", PLAIN, {"celled": True}),
    Variant("striped", "ui striped table", PLAIN, {"striped": True}),
    Variant("compact", "ui compact table", PLAIN, {"compact": True}),
    Variant("very-basic", "ui very basic table", PLAIN, {"very_basic": True}),
    Variant("selectable", "ui selectable table", STATE_ROWS, {"selectable": True},
            ("default", *(f"hover-{i}" for i in HOVER_ROWS))),
)
BY_ID = {v.id: v for v in VARIANTS}


def _inner(rows) -> str:
    head = "<thead><tr>" + "".join(f"<th>{h}</th>" for h in HEADERS) + "</tr></thead>"
    body = "".join(
        f'<tr{f" class={chr(34)}{st}{chr(34)}" if st else ""}><td>{a}</td><td>{b}</td></tr>'
        for a, b, st in rows)
    return f"{head}<tbody>{body}</tbody>"


MARKUP = "\n".join(f'<table class="{v.classes}">{_inner(v.rows)}</table>' for v in VARIANTS)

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
    *((f"{s}{n}", "colour") for s in ("positive", "negative", "error", "warning")
      for n in ("Color", "BackgroundColor", "BackgroundHover", "ColorHover")),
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

    def cell_box(header, col, ncols, body_row, compact, celled, very_basic):
        return original(header, col, ncols, body_row, compact, celled, False)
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


MUTATIONS = (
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
    Mutation("disabled-hover", 4, _disabled_rows_hover,
             "a pointer over a disabled row hovers it, though its cells ignore the pointer"),
    Mutation("click-activates", 4, _click_activates,
             "a click moves .active, which Fomantic's CSS-only table never does"),
)


def _layout(variant: str):
    from fomantic_qt import table
    v = BY_ID[variant]
    kw = v.qt
    rows = tuple(table.RowSpec((a, b), st) for a, b, st in v.rows)
    return table.layout(HEADERS, rows, kw.get("celled", False), kw.get("compact", False),
                        kw.get("very_basic", False), TABLE_W)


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
               "corner-tl": (0, 0), "corner-bl": (0, h - 1)}
        if len(lay.rows) > 1:
            pts["row2-border"] = (f(x2) + 3, f(lay.rows[1].top()))
        for i, row in enumerate(lay.rows):
            pts[f"r{i + 1}-pad"] = (f(x2) + 3, f(row.bottom()) - 3)
            pts[f"r{i + 1}-edge"] = (f(lay.col_x[0]) + 2, f(row.bottom()) - 3)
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
        w = Table(HEADERS, tuple(RowSpec((a, b), st) for a, b, st in v.rows), width=TABLE_W,
                  parent=parent, **v.qt)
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
        from PySide6.QtGui import QColor

        lay = widget.layout()
        em = px(T.TOKENS["emSize"])
        r = fmt_px(px(T.TOKENS["borderRadius"]))
        inner = css_colour(T.colour(T.TOKENS["internalBorderColor"]))

        def rect(q):
            return {"x": q.x(), "y": q.y(), "width": q.width(), "height": q.height()}

        def cell_style(box, **kw):
            t, rr, b, left = box.pad
            # a zero-width border's colour is `currentColor`
            return {"paddingTop": fmt_px(t), "paddingRight": fmt_px(rr),
                    "paddingBottom": fmt_px(b), "paddingLeft": fmt_px(left),
                    "borderBottomWidth": fmt_px(box.border[2]),
                    "borderBottomColor": inner if box.border[2] else kw["color"],
                    "borderLeftWidth": fmt_px(box.border[3]),
                    "borderLeftColor": inner if box.border[3] else kw["color"],
                    "fontSize": fmt_px(em), **kw}

        parts = {}
        head_color = css_colour(widget.head_track("color").value)
        head_bg = css_colour(widget.head_track("background").value)
        n = len(HEADERS)
        for j in range(n):
            box = lay.head_boxes[j]
            parts[f"th{j + 1}"] = {"rect": rect(lay.head_cells[j]), "style": plain_part(cell_style(
                box, color=head_color, backgroundColor=head_bg, fontWeight="700",
                borderTopWidth=fmt_px(box.border[0]),
                borderTopLeftRadius=r if j == 0 else "0px",
                borderTopRightRadius=r if j == n - 1 else "0px"))}
        for i in range(len(widget.rows)):
            st = widget.row_style(i)
            parts[f"r{i + 1}"] = {"rect": rect(lay.rows[i]), "style": plain_part({
                "color": css_colour(st.color), "backgroundColor": css_colour(st.background)})}
            for j in range(n):
                box = lay.boxes[i][j]
                parts[f"r{i + 1}c{j + 1}"] = {"rect": rect(lay.cells[i][j]),
                                              "style": plain_part(cell_style(
                    box, color=css_colour(widget.row_track(i, "color").value),
                    backgroundColor=css_colour(widget.row_track(i, "background").value),
                    fontWeight="400", borderTopWidth=fmt_px(box.border[0]),
                    borderTopColor=inner))}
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
        else:
            row, _, col = part[1:].partition("c")
            c = lay.cells[int(row) - 1][int(col) - 1].center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_hover_row(self, widget):
        return widget.hover_row()

    def qt_active_row(self, widget):
        return widget.active_row()


def _selector_parts():
    out = [Part(f"th{j}", f"thead th:nth-child({j})", declared=TH_DECLARED) for j in (1, 2)]
    out += [Part(f"r{i}", f"tbody tr:nth-child({i})") for i in range(1, len(STATE_ROWS) + 1)]
    out += [Part(f"r{i}c{j}", f"tbody tr:nth-child({i}) td:nth-child({j})",
                 declared=CELL_DECLARED)
            for i in range(1, len(STATE_ROWS) + 1) for j in (1, 2)]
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
