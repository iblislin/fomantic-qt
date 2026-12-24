# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in: a `.ui.table` whose cells wrap in a narrow container (issue #21).

Tables with short and long cells, each at several widths (an inline `width` on the table; the
page stays 800 px wide, because table.css stacks a table in a viewport below 768 px). Every cell
is `width: auto`, so what is compared is the automatic table layout: each column between its
min-content and its max-content width, the same part of the way for all of them; the rows as tall
as their tallest cell; a shorter cell's text centred in its row. `span` tables have a cell over
two or three columns that is wider than they are: its own min-content and max-content widen them.
The smallest width is less than the table's min-content: the table is then that wide, in the
browser and in Qt.

On the Qt side the widget is ``Table(width=None)`` resized to the width, and at the smallest one
``Table(width=...)``.
"""

from __future__ import annotations

import functools

from harness.component import Mutation, Specimen
from harness.components import _ink
from harness.components import table as base
from harness.components.table import Group, W

HEADERS = ("Name", "What happened", "State")
ROWS = ((("John Smith", "The connection was lost while the changes were being saved", "Open"),
         None),
        (("Jamie", "Waiting for an answer", "Closed for good"), "positive"),
        (("Jill", "Nothing", "Open"), None))
LONG = "The latest models in the whole catalogue of this year, with their descriptions"
SPAN2 = ((("John Smith", "Waiting for an answer", "Open"), None), ((Group(LONG, 2), "Open"), None))
SPAN3 = ((("x", "y z", "Open"), None), ((Group(LONG, 3),), None))
BOTH = ((("a b c", "d e", "Open", "f"), None), ((Group(LONG, 3), "g"), None),
        ((Group("Incomprehensibilities of the year", 2), "h", "i"), None))
WIDGETS = ((("John Smith", ROWS[0][0][1], W(56, 30)), None), (("Jamie", W(90, 12), "Open"), None))
CJK_HEADERS = ("姓名", "發生了什麼事", "狀態")
CJK_ROWS = ((("王小明", "儲存變更時連線中斷了，所以變更會先保存在這台電腦上。", "處理中"), None),
            (("陳大文", "等待回覆", "已經結案"), None))
TOO_NARROW = 120
WIDTHS = (TOO_NARROW, 260, 340, 460)

# variant -> (classes, headers, rows, Table kwargs)
VARIANTS = {
    "plain": ("ui table", HEADERS, ROWS, {}),
    "celled": ("ui celled table", HEADERS, ROWS, {"celled": True}),
    "compact": ("ui compact table", HEADERS, ROWS, {"compact": True}),
    "very-basic": ("ui very basic table", HEADERS, ROWS, {"very_basic": True}),
    "span2": ("ui celled table", HEADERS, SPAN2, {"celled": True}),
    "span3": ("ui celled table", HEADERS, SPAN3, {"celled": True}),
    "spans": ("ui table", ("A", "B", "C", "D"), BOTH, {}),
    "widgets": ("ui table", HEADERS, WIDGETS, {}),
    "cjk": ("ui table", CJK_HEADERS, CJK_ROWS, {}),
}
CELL = 420      # the tallest, at the narrowest width


def _inner(headers, rows) -> str:
    return base._inner(base.Variant("", "", rows, {}, headers=headers))


MARKUP = "\n".join(f'<table class="{cls}">{_inner(h, rows)}</table>'
                   for cls, h, rows, _ in VARIANTS.values())


def _split(specimen_id: str) -> tuple[str, int]:
    variant, _, width = specimen_id.removeprefix("table-narrow-").rpartition("-w")
    return variant, int(width)


def _specs(rows):
    from fomantic_qt.table import RowSpec
    return tuple(RowSpec(tuple(base._qt_cell(c) for c in cells), st) for cells, st in rows)


@functools.lru_cache(maxsize=None)
def _layout(specimen_id: str):
    """The library's layout of a specimen, from a table (which parents the widget cells: one with
    no parent has no size)."""
    from fomantic_qt import table
    variant, width = _split(specimen_id)
    _, headers, rows, kw = VARIANTS[variant]
    return table.Table(headers, _specs(rows), width=float(width), **kw).layout()


def _floor_is_max_content() -> str:
    from fomantic_qt import table
    table.Table.min_layout_width = lambda self: self.natural_width()
    return "Table.min_layout_width: the max-content width (issue #21)"


def _shrink_in_proportion() -> str:
    """A narrow table takes the same part of every column's max-content (a naive rule), not the
    same part of the way from its min-content."""
    from fomantic_qt import table

    def share_out(target, lo, hi, *_fixed):
        most = sum(hi)
        return [b * target / most if most else target / len(hi) for b in hi]
    table.share_out = share_out
    return "table.share_out: every column in proportion to its max-content"


def _span_least_ignored() -> str:
    """A span's min-content does not widen its columns."""
    from fomantic_qt import table
    original = table.column_widths

    def column_widths(headers, rows, *args, **kwargs):
        lo, hi = original(headers, rows, *args, **kwargs)
        plain = tuple(table.RowSpec(tuple(
            x for c in r.cells for x in ([""] * c.columns if isinstance(c, table.Span) else [c])),
            r.state, r.indent) for r in rows)
        return original(headers, plain, *args, **kwargs)[0], hi
    table.column_widths = column_widths
    return "table.column_widths: a span's widest word is not counted in the columns' min-content"


def _text_at_the_top() -> str:
    """A text shorter than its row sits at the top of its cell."""
    from fomantic_qt import table
    original = table.layout

    def layout(*args, **kwargs):
        lay = original(*args, **kwargs)
        for i, row in enumerate(lay.rows):
            for k, at in enumerate(lay.contents[i]):
                box = lay.boxes[i][k]
                at.moveTop(row.top() + box.border[0] + box.pad[0])
        return lay
    table.layout = layout
    return "table.layout: cells are top-aligned, not `vertical-align: middle`"


MUTATIONS = (
    Mutation("token-selectable", 1, base._token("selectableBackground", "rgba(0, 0, 0, 0.06)")),
    Mutation("min-is-max", 2, _floor_is_max_content, "the table never gets narrower"),
    Mutation("share-out", 2, _shrink_in_proportion, "the columns' widths in a narrow table"),
    Mutation("span-least", 2, _span_least_ignored, "only the narrow `span` tables see it"),
    Mutation("text-at-the-top", 2, _text_at_the_top,
             "the boxes are right: only the ink of a short cell sees it"),
)


class TableNarrowComponent(base.TableComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()      # the unknown-class check over the whole markup
        return [Specimen(id=f"table-narrow-{v}-w{w}", variant=v, tag="table", classes=cls,
                         inner_html=_inner(h, rows), text="", states=("default",),
                         attrs={"style": f"width: {w}px"})
                for v, (cls, h, rows, _) in VARIANTS.items() for w in WIDTHS]

    def probe_points_for(self, specimen_id, img, style):
        """Flat colours beside the second column's edge in the header and every row, and the ink
        of every Latin header line: bold text, whose last row of stems a line at another height
        does not have. (Regular 14 px text has no pixel both sides fully cover but its colour,
        which the base component compares.)"""
        from fomantic_qt._box import baseline, text_width
        lay = _layout(specimen_id)
        iw, ih = img.size
        pts = {"th-pad": (int(lay.col_x[1]) + 3, int(lay.head.bottom()) - 6)}
        for i, row in enumerate(lay.rows):
            pts[f"r{i + 1}-edge"] = (int(lay.col_x[0]) + 2, int(row.bottom()) - 3)
        pts = {k: (min(max(x, 0), iw - 1), min(max(y, 0), ih - 1)) for k, (x, y) in pts.items()}
        if _split(specimen_id)[0] == "cjk":         # the CJK face is the machine's
            return pts
        runs = [(14.0, text_width(line, 14.0, 700), at.left(),
                 baseline(at.top() + k * 20.0, 20.0, 14.0, 700), "f")
                for lines, at in zip(lay.head_lines, lay.head_contents, strict=True)
                for k, line in enumerate(lines)]
        return {**pts, **_ink.run_probes(img, runs, ref=img.getpixel(pts["th-pad"]), prefix="th-")}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.table import Table
        variant, width = _split(specimen.id)
        _, headers, rows, kw = VARIANTS[variant]
        if width == TOO_NARROW:         # a layout gives no less than the minimum
            return Table(headers, _specs(rows), width=float(width), parent=parent, **kw)
        w = Table(headers, _specs(rows), width=None, parent=parent, **kw)
        w.resize(width, w.height())     # the table sets its own height
        return w

    def qt_measure(self, widget):
        """The base component names a cell after its first column; a selector counts the cells of
        the row, and here a span is followed by others."""
        out = super().qt_measure(widget)
        parts = {k: v for k, v in out["parts"].items() if "c" not in k}
        for i, cells in enumerate(widget.layout().cell_cols, 1):
            for k, (first, _) in enumerate(cells, 1):
                for kind in "rw":
                    if f"{kind}{i}c{first + 1}" in out["parts"]:
                        parts[f"{kind}{i}c{k}"] = out["parts"][f"{kind}{i}c{first + 1}"]
        return {**out, "parts": parts}


def _parts():
    from harness.component import Part
    keep = [p for p in base.COMPONENT.parts
            if not p.name.startswith("r") or int(p.name[1]) <= 3]
    return (*keep, Part("th4", "thead th:nth-child(4)", declared=base.TH_DECLARED),
            Part("r1c4", "tbody tr:nth-child(1) td:nth-child(4)", declared=base.CELL_DECLARED))


COMPONENT = TableNarrowComponent(
    name="table-narrow",
    fomantic_type="collection",
    fomantic_name="table",
    markup=MARKUP,
    wanted={"plain": "ui table", "celled": "ui celled table", "compact": "ui compact table",
            "very-basic": "ui very basic table"},
    css=base.COMPONENT.css,
    viewport=(base.VIEWPORT_W, 2 * base.PAGE_PAD + CELL * len(VARIANTS) * len(WIDTHS)),
    cell_px=CELL,
    page_pad_px=base.PAGE_PAD,
    token_specs=base.TOKEN_SPECS,
    parts=_parts(),
    declared_extra=base.COMPONENT.declared_extra,
    mutations=MUTATIONS,
)
