# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.grid`: the column counts (`one column` to `sixteen
column`), every `N wide` column, rows, `equal width`, `divided` / `vertically
divided` / `celled` / `internally celled`, `relaxed` / `very relaxed`, the three
`padded`, `centered` (grid, row and column), the horizontal and vertical
alignments, coloured columns and the `ui grid container` widths.

Own markup (the markup policy in harness.component): each specimen is one
gallery cell holding a plain `<div style="padding: 1rem">` (the root, standing
in for the containing block Fomantic's `-1rem` margin assumes, a segment's `1em`)
around one `ui ... grid`. Every `row` / `column` carries a `data-part`
attribute and every column's text sits in a `<span>`, so tier 2 compares each
column's border box, its first line of text and its declared padding, margins,
alignment and shadows (parts `r1`.., `c1`.., `t1`..); a vertically divided row's
line is the `::before` of its row.

The stylesheets load in the alphabetical order Fomantic's own bundle uses
(container.css before grid.css), which is what makes `ui grid container` stay a
flex container. The page is 1401 px wide, a "large monitor" in container.css's
media queries; the viewport rules (`stackable`, `doubling`, `reversed`, `only`,
`page`, `N wide mobile` / `tablet` / `computer` / `large screen` / `widescreen`,
and the other three container widths) have no comparison and are proposed as
n/a to the user.
"""

from __future__ import annotations

from harness.component import Component, Mutation, Part, Specimen, TokenSpec

NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
           "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen")
VIEWPORT_W = 1401
PAGE_PAD = 16
CELL_PX = 160
CELL_W = VIEWPORT_W - 2 * PAGE_PAD
WRAPPER_PAD = 14.0
WRAPPER_STYLE = "padding: 1rem"
MAX_COLUMNS = 17
MAX_ROWS = 4


# -- the specimens: one description builds the markup and the Qt widget -------------

def C(cls: str = "", lines: int = 1):
    return ("col", cls, lines)


def R(cols, cls: str = ""):
    return ("row", cls, list(cols))


def _n(n: int, cls: str = "") -> list:
    return [C(cls) for _ in range(n)]


SPECS: dict[str, tuple[str, list]] = {
    "plain": ("ui grid", _n(3)),
    **{f"count-{NUMBERS[n - 1]}": (f"ui {NUMBERS[n - 1]} column grid", _n(n + 1))
       for n in range(1, 17)},
    "wide-a": ("ui grid", [R([C("one wide"), C("two wide"), C("three wide"), C("four wide"),
                              C("six wide")]),
                           R([C("five wide"), C("eleven wide")]),
                           R([C("seven wide"), C("nine wide")])]),
    "wide-b": ("ui grid", [R([C("eight wide"), C("eight wide")]),
                           R([C("ten wide"), C("six wide")]),
                           R([C("twelve wide"), C("four wide")])]),
    "wide-c": ("ui grid", [R([C("thirteen wide"), C("three wide")]),
                           R([C("fourteen wide"), C("two wide")]),
                           R([C("fifteen wide"), C("one wide")])]),
    "wide-d": ("ui grid", [R([C("sixteen wide")]), R([C("nine wide"), C("nine wide")])]),
    "rows": ("ui grid", [R(_n(4)), R(_n(3), "three column"), R(_n(2), "two column")]),
    "equal": ("ui equal width grid", [R(_n(3)), R([C(), C("five wide"), C()])]),
    "divided": ("ui divided four column grid", _n(5)),
    "divided-rows": ("ui divided grid", [R(_n(3)), R(_n(3))]),
    "divided-row": ("ui grid", [R(_n(3), "divided")]),
    "vertically-divided": ("ui vertically divided two column grid", [R(_n(2)), R(_n(2))]),
    "celled": ("ui celled two column grid", [R(_n(2)), R(_n(2))]),
    "internally-celled": ("ui internally celled three column grid", [R(_n(3)), R(_n(3))]),
    "relaxed": ("ui relaxed three column grid", _n(3)),
    "very-relaxed": ("ui very relaxed three column grid", _n(3)),
    "relaxed-celled": ("ui relaxed celled three column grid", [R(_n(3))]),
    "padded": ("ui padded three column grid", _n(3)),
    "horizontally-padded": ("ui horizontally padded three column grid", _n(3)),
    "vertically-padded": ("ui vertically padded three column grid", _n(3)),
    "centered": ("ui centered grid", _n(3)),
    "centered-row": ("ui grid", [R(_n(3), "centered")]),
    "centered-column": ("ui grid", [R([C("four wide centered")]),
                                    R([C("four wide left floated"), C("four wide right floated")])]),
    "left-aligned": ("ui left aligned three column grid", _n(3)),
    "center-aligned": ("ui center aligned four column grid", _n(3)),
    "right-aligned": ("ui right aligned three column grid", _n(3)),
    "top-aligned": ("ui top aligned three column grid", [R([C(lines=3), C(), C()])]),
    "middle-aligned": ("ui middle aligned three column grid", [R([C(lines=3), C(), C()])]),
    "bottom-aligned": ("ui bottom aligned three column grid", [R([C(lines=3), C(), C()])]),
    "container": ("ui three column grid container", _n(3)),
    "container-relaxed": ("ui relaxed three column grid container", _n(3)),
    "container-very-relaxed": ("ui very relaxed three column grid container", _n(3)),
    "colored": ("ui three column grid", [C("red"), C("blue"), C("green"), C("primary")]),
}
VARIANTS = tuple(SPECS)


class _Counter:
    def __init__(self):
        self.row = self.col = 0


def _col_html(node, counter: _Counter, label: str) -> str:
    _, cls, lines = node
    counter.col += 1
    n = counter.col
    spans = [f'<span data-part="t{n}">{label}</span>']
    spans += [f"<span>{label}.{i}</span>" for i in range(2, lines + 1)]
    return f'<div class="{(cls + " column").strip()}" data-part="c{n}">{"<br>".join(spans)}</div>'


def spec_html(vid: str, specs: dict | None = None) -> str:
    """The grid element of a specimen, with the `data-part` attributes (``specs``: another
    table of specimens than SPECS, as the responsive component has)."""
    cls, children = (SPECS if specs is None else specs)[vid]
    counter = _Counter()
    out = []
    for node in children:
        if node[0] == "row":
            counter.row += 1
            r = counter.row
            cols = "".join(_col_html(c, counter, str(counter.col + 1)) for c in node[2])
            out.append(f'<div class="{(node[1] + " row").strip()}" data-part="r{r}">{cols}</div>')
        else:
            out.append(_col_html(node, counter, str(counter.col + 1)))
    return f'<div class="{cls}" data-part="grid">{"".join(out)}</div>'


def spec_model(vid: str, specs: dict | None = None):
    """The same description as ``fomantic_qt.grid`` Row / Column objects."""
    table = SPECS if specs is None else specs
    from fomantic_qt.grid import Column, Row
    counter = _Counter()

    def col(node):
        _, cls, lines = node
        counter.col += 1
        n = counter.col
        return Column(tuple([str(n)] + [f"{n}.{i}" for i in range(2, lines + 1)]),
                      (cls + " column").strip())

    out = []
    for node in table[vid][1]:
        if node[0] == "row":
            out.append(Row(tuple(col(c) for c in node[2]), (node[1] + " row").strip()))
        else:
            out.append(col(node))
    return table[vid][0], tuple(out)


MARKUP = "\n".join(spec_html(v) for v in VARIANTS)
WANTED = {"plain": "ui grid"}

COLOUR_TOKENS = ("primaryColor", "secondaryColor", "red", "orange", "yellow", "olive", "green",
                 "teal", "blue", "violet", "purple", "pink", "brown", "grey", "black")
TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("white", "colour"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("solidBorderColor", "colour"),
    TokenSpec("gutterWidth", "length"),
    TokenSpec("rowSpacing", "length"),
    TokenSpec("relaxedGutterWidth", "length"),
    TokenSpec("veryRelaxedGutterWidth", "length"),
    TokenSpec("dividedBorder", "shadow"),
    TokenSpec("verticallyDividedBorder", "shadow"),
    TokenSpec("celledWidth", "length"),
    TokenSpec("celledPadding", "length"),
    TokenSpec("celledRelaxedPadding", "length"),
    TokenSpec("celledVeryRelaxedPadding", "length"),
    TokenSpec("celledGridDivider", "shadow"),
    TokenSpec("celledRowDivider", "shadow"),
    TokenSpec("celledColumnDivider", "shadow"),
    # the viewport's media queries and the `page` / `stackable` values the responsive
    # component (grid-responsive) compares
    *(TokenSpec(n, "length") for n in (
        "mobileBreakpoint", "tabletBreakpoint", "computerBreakpoint", "largeMonitorBreakpoint",
        "widescreenMonitorBreakpoint", "largestMobileScreen", "largestTabletScreen",
        "largestSmallMonitor", "largestLargeMonitor", "mobileGutter", "tabletGutter",
        "stackableRowSpacing", "stackableGutter")),
    *(TokenSpec(n, "percent") for n in ("computerGutter", "largeMonitorGutter",
                                       "widescreenMonitorGutter")),
    *(TokenSpec(c, "colour") for c in COLOUR_TOKENS),
)


# -- parts -------------------------------------------------------------------------------

COLUMN_DECLARED = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "marginTop",
                   "marginBottom", "marginLeft", "marginRight", "textAlign", "alignSelf",
                   "display", "flexGrow", "position")
ROW_DECLARED = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "marginTop",
                "marginBottom", "display", "flexDirection", "justifyContent", "textAlign",
                "position")
GRID_DECLARED = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "marginTop",
                 "marginBottom", "marginLeft", "marginRight", "display", "flexDirection",
                 "flexWrap", "justifyContent", "alignItems", "textAlign", "maxWidth")
LINE_DECLARED = ("marginLeft", "marginRight", "position", "left", "top")

PARTS = (
    Part("grid", '[data-part="grid"]', declared=GRID_DECLARED),
    *(Part(f"r{i}", f'[data-part="r{i}"]', declared=ROW_DECLARED) for i in range(1, MAX_ROWS + 1)),
    *(Part(f"l{i}", f'[data-part="r{i}"]', pseudo="::before", declared=LINE_DECLARED,
           measured=("width", "height")) for i in range(1, MAX_ROWS + 1)),
    *(Part(f"c{i}", f'[data-part="c{i}"]', declared=COLUMN_DECLARED)
      for i in range(1, MAX_COLUMNS + 1)),
    *(Part(f"t{i}", f'[data-part="t{i}"]') for i in range(1, MAX_COLUMNS + 1)),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import grid
        old = grid.TOKENS[name]
        grid.TOKENS[name] = value
        return f"grid.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _wide_five() -> str:
    from fomantic_qt import grid
    pct = list(grid.WIDE_PCT)
    pct[4] = "30"
    grid.WIDE_PCT = tuple(pct)
    return "WIDE_PCT: `five wide` is 30% instead of 31.25%"


def _count_seven() -> str:
    from fomantic_qt import grid
    pct = list(grid.COLUMN_PCT)
    pct[6] = "14"
    grid.COLUMN_PCT = tuple(pct)
    return "COLUMN_PCT: `seven column` is 14% instead of 14.28571429%"


def _equal_does_not_grow() -> str:
    """A cascade bug: `equal width` columns keep their 1/16 basis."""
    from fomantic_qt import grid
    original = grid.column_style

    def column_style(*a, **kw):
        s = original(*a, **kw)
        s.grow = 0.0
        return s
    grid.column_style = column_style
    return "column_style: `equal width` columns do not grow"


def _centered_stays_left() -> str:
    """A cascade bug: `centered` justifies at the start."""
    from fomantic_qt import grid
    original = grid.grid_style

    def grid_style(*a, **kw):
        s = original(*a, **kw)
        s.justify = "normal"
        return s
    grid.grid_style = grid_style
    return "grid_style: a `centered` grid keeps `justify-content: normal`"


def _middle_is_top() -> str:
    """A cascade bug: `middle aligned` columns sit at the top of their line."""
    from fomantic_qt import grid
    original = grid.column_style

    def column_style(*a, **kw):
        s = original(*a, **kw)
        if s.align_self == "center":
            s.align_self = "flex-start"
        return s
    grid.column_style = column_style
    return "column_style: `middle aligned` is laid out as `top aligned`"


def _celled_internal_ring() -> str:
    """A cascade bug: an `internally celled` grid keeps the celled outline."""
    from fomantic_qt import grid
    original = grid.grid_style

    def grid_style(cls, *a, **kw):
        s = original(cls.replace("internally celled", "celled"), *a, **kw)
        return s
    grid.grid_style = grid_style
    return "grid_style: `internally celled` is resolved as `celled`"


def _paint_divider_offset() -> str:
    """Paint-only bug: every divider line is drawn one pixel too far to the left, whatever
    the layout and the declared shadows say."""
    from fomantic_qt import grid
    original = grid.Grid._paint_shadows

    def paint(self, p, rect, shadows):
        from fomantic_qt._box import Shadow
        moved = [Shadow(s.x - 1 if s.x else s.x, s.y, s.blur, s.spread, s.colour) for s in shadows]
        original(self, p, rect, moved)
    grid.Grid._paint_shadows = paint
    return "Grid._paint_shadows: vertical divider lines are drawn 1 px further left"


def _paint_text_left() -> str:
    """Paint-only bug: the text of every column is drawn at its left edge whatever the
    alignment (and so whatever the layout and the declared text-align say)."""
    from fomantic_qt import grid
    original = grid.Grid._paint_column

    def paint(self, p, c, ox, oy):
        saved = list(c.text_x)
        c.text_x = [c.style.padding[3]] * len(saved)
        try:
            original(self, p, c, ox, oy)
        finally:
            c.text_x = saved
    grid.Grid._paint_column = paint
    return "Grid._paint_column: text is drawn left aligned"


def _paint_row_line_high() -> str:
    """Paint-only bug: the `vertically divided` row lines are drawn 2 px above their row."""
    from fomantic_qt import grid
    original = grid.Grid._paint_shadows

    def paint(self, p, rect, shadows):
        from PySide6.QtCore import QRectF
        if rect.height() == 1.0:
            rect = QRectF(rect.x(), rect.y() - 2, rect.width(), rect.height())
        original(self, p, rect, shadows)
    grid.Grid._paint_shadows = paint
    return "Grid._paint_shadows: the row lines are drawn 2 px too high"


def _paint_colour_swapped() -> str:
    """Paint-only bug: a coloured column is painted in the colour of the next name."""
    from PySide6.QtGui import QColor

    from fomantic_qt import grid
    original = grid.Grid._paint_column

    def paint(self, p, c, ox, oy):
        bg = c.style.background
        if bg is not None:
            c.style.background = QColor(bg.red(), bg.green(), max(bg.blue() - 12, 0))
        try:
            original(self, p, c, ox, oy)
        finally:
            c.style.background = bg
    grid.Grid._paint_column = paint
    return "Grid._paint_column: a coloured column's blue channel is 12 lower"


MUTATIONS = (
    Mutation("token-gutter", 1, _token("gutterWidth", "3rem")),
    Mutation("gutter", 2, _token("gutterWidth", "3rem"),
             "every column gets 21 px side padding and the grid 21 px side margins"),
    Mutation("relaxed", 2, _token("relaxedGutterWidth", "4rem")),
    Mutation("celled-padding", 2, _token("celledPadding", "1.2em")),
    Mutation("wide-five", 2, _wide_five),
    Mutation("count-seven", 2, _count_seven),
    Mutation("equal-width", 2, _equal_does_not_grow, "a cascade bug no token reveals"),
    Mutation("centered", 2, _centered_stays_left, "a cascade bug no token reveals"),
    Mutation("middle-aligned", 2, _middle_is_top, "a cascade bug no token reveals"),
    Mutation("internally-celled", 2, _celled_internal_ring, "a cascade bug no token reveals"),
    Mutation("paint-divider", 2, _paint_divider_offset,
             "declared shadows and rects are right: only the pixel probes see it"),
    Mutation("paint-text-left", 2, _paint_text_left,
             "declared text-align and the text rects are right: only the blank-strip probes "
             "see it"),
    Mutation("paint-row-line", 2, _paint_row_line_high,
             "declared values are right: only the row-line probes see it"),
    Mutation("paint-colour", 2, _paint_colour_swapped,
             "the declared background is right: only the pixel probes see it"),
)


# -- probes ---------------------------------------------------------------------------------

def _pct_of(percent: float, base: float) -> float:
    import numpy as np
    v = np.float32(base) * np.float32(percent) / np.float32(100)
    return int(float(v) * 64) / 64


def _edge(v: float) -> int:
    import math
    return math.floor(v + 0.5)


def _darkest(img, box):
    """(x, y) of the pixel farthest from white in ``box`` (left, top, right, bottom)."""
    left, top, right, bottom = box
    best, at = -1, (left, top)
    for y in range(top, bottom):
        for x in range(left, right):
            d = sum(255 - c for c in img.getpixel((x, y)))
            if d > best:
                best, at = d, (x, y)
    return at


class GridComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [Specimen(id=f"grid-{v}", variant=v, tag="div", classes="",
                         inner_html=spec_html(v), text="", states=("default",),
                         attrs={"style": WRAPPER_STYLE})
                for v in VARIANTS]

    def probe_points_for(self, specimen_id, img, style):
        v = specimen_id.removeprefix("grid-")
        w, h = img.size
        pts = {"top-left": (0, 0), "bottom-right": (w - 1, h - 1)}
        pts.update(PROBES.get(v, lambda img: {})(img))
        return pts

    def probe_points(self, img, style):
        w, h = img.size
        return {"top-left": (0, 0), "bottom-right": (w - 1, h - 1)}

    def qt_tokens(self):
        from fomantic_qt.grid import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.grid import Grid
        cls, children = spec_model(specimen.variant)
        w = Grid(children, cls, available_width=CELL_W, viewport_width=VIEWPORT_W,
                 padding=WRAPPER_PAD, parent=parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from PySide6.QtGui import QColor

        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px

        def rect(x, y, w, h):
            return {"x": x, "y": y, "width": w, "height": h}

        gs, (gx, gy, gw, gh), placed, _ = widget.layout_now()
        pad = widget.params["padding"]
        avail = widget.params["available_width"] - 2 * pad
        ml_used = gx - pad
        mr_used = gs.margin_right if gs.margin_right is not None else ml_used
        if gs.margin_right is not None and gs.width is not None:
            mr_used = avail - gw - ml_used
        none = QColor(0, 0, 0, 0)
        style = {**Box(background=none, color=widget_text(), padding=(pad,) * 4, font_px=14.0,
                       font_weight=400).css()}
        text = css_colour(widget_text())

        def shadows(items):
            return ", ".join(s.css() for s in items) or "none"

        # A `display: none` box has the rect (0, 0, 0, 0) in the page, whatever the layout
        # says: in the widget's own coordinates that is the page's origin.
        gone = rect(-widget.x(), -widget.y(), 0.0, 0.0)
        parts = {"grid": {"rect": gone if gs.hidden else rect(gx, gy, gw, gh),
                          "style": plain_part({
            "color": text, "boxShadow": shadows(gs.shadows),
            "paddingTop": "0px", "paddingRight": fmt_px(gs.pad_right), "paddingBottom": "0px",
            "paddingLeft": fmt_px(gs.pad_left), "marginTop": fmt_px(gs.margin_top),
            "marginBottom": fmt_px(gs.margin_bottom), "marginLeft": fmt_px(ml_used),
            "marginRight": fmt_px(mr_used), "display": "none" if gs.hidden else "flex",
            "flexDirection": gs.direction,
            "flexWrap": "wrap", "justifyContent": gs.justify, "alignItems": "stretch",
            "textAlign": gs.text_align, "maxWidth": gs.max_width})}}
        counter = {"c": 0, "r": 0}
        asc, desc = _inline_box()

        def column(c, ox, oy):
            counter["c"] += 1
            n = counter["c"]
            st = c.style
            col_style = plain_part({
                "color": css_colour(st.color), "boxShadow": shadows(st.shadows),
                "backgroundColor": css_colour(st.background if st.background is not None
                                              else none),
                "paddingTop": fmt_px(st.padding[0]), "paddingRight": fmt_px(st.padding[1]),
                "paddingBottom": fmt_px(st.padding[2]), "paddingLeft": fmt_px(st.padding[3]),
                "marginTop": fmt_px(st.margin_top), "marginBottom": fmt_px(st.margin_bottom),
                "marginLeft": fmt_px(c.margin_left), "marginRight": fmt_px(c.margin_right),
                "textAlign": st.text_align, "alignSelf": _computed_align(st.align_self),
                # a flex item is blockified (`inline-block` is `block`); a column that has no
                # box because an ancestor is `display: none` keeps its specified value
                "display": ("none" if st.hidden else "inline-block" if c.collapsed
                            else "block"),
                "flexGrow": f"{st.grow:g}", "position": "relative"})
            if c.collapsed:
                parts[f"c{n}"] = {"rect": gone, "style": col_style}
                parts[f"t{n}"] = {"rect": gone,
                                  "style": plain_part({"color": css_colour(st.color)})}
                return
            parts[f"c{n}"] = {"rect": rect(ox + c.x, oy + c.y, c.width, c.height),
                              "style": col_style}
            first = c.lines[0][0]
            from fomantic_qt._box import text_width
            tw = text_width(first, 14.0, 400)
            top = oy + c.y + st.padding[0]
            import math
            wy = math.floor((c.line_h - (asc + desc)) / 2)
            parts[f"t{n}"] = {"rect": rect(ox + c.x + c.text_x[0], top + wy, tw, asc + desc),
                              "style": plain_part({"color": css_colour(st.color)})}

        for ch in placed:
            if ch.kind == "row":
                counter["r"] += 1
                r = counter["r"]
                st = ch.style
                rx, ry = gx + ch.x, gy + ch.y
                parts[f"r{r}"] = {"rect": gone if ch.collapsed else rect(rx, ry, ch.width,
                                                                          ch.height),
                                  "style": plain_part({
                    "color": text, "boxShadow": shadows(st.shadows),
                    "paddingTop": fmt_px(st.padding[0]), "paddingRight": fmt_px(st.padding[1]),
                    "paddingBottom": fmt_px(st.padding[2]), "paddingLeft": fmt_px(st.padding[3]),
                    "marginTop": "0px", "marginBottom": "0px",
                    "display": "none" if st.hidden else "flex",
                    "flexDirection": st.direction,
                    "justifyContent": st.justify, "textAlign": st.text_align,
                    "position": "relative"})}
                if st.has_line and not ch.collapsed:
                    parts[f"l{r}"] = {"style": plain_part({
                        "color": text, "boxShadow": shadows([st.line] if st.line else []),
                        "marginLeft": fmt_px(st.line_margin),
                        "marginRight": fmt_px(st.line_margin), "position": "absolute",
                        "left": "0px", "top": "0px",
                        "width": fmt_px(ch.width - 2 * st.line_margin), "height": "1px"})}
                for c in ch.children:
                    column(c, rx, ry)
            else:
                column(ch, gx, gy)
        return {"style": style, "parts": parts, "box": widget.box_dict()}


def _computed_align(value: str) -> str:
    """How the reference Chromium serialises `align-self`: `flex-start` / `flex-end` come
    back as `flow-start` / `flow-end` (an adapter spelling; the library keeps the CSS one)."""
    return {"flex-start": "flow-start", "flex-end": "flow-end"}.get(value, value)


def widget_text():
    from fomantic_qt._css import colour
    from fomantic_qt.grid import TOKENS
    return colour(TOKENS["textColor"])


def _inline_box():
    from fomantic_qt.text import inline_box
    return inline_box(14.0)


# -- per-specimen probes: every point is derived from the CSS numbers, not from the library ---
# All x are in the root's (the wrapper's) coordinates; the grid starts at x = 0 unless a
# specimen says otherwise (the `-1rem` margin cancels the wrapper's 1rem padding).

GRID_W = CELL_W - 2 * WRAPPER_PAD + 2 * WRAPPER_PAD   # a default grid: the cell, 1369 px
INNER_W = CELL_W - 2 * WRAPPER_PAD                    # a `celled` grid: 100% of the wrapper
LINE_Y = 24                                           # mid-height of a 20 px line in a 14 px row


def _vline(x: float, y: int, name: str) -> dict:
    """A 1 px `-1px 0 0 0` divider left of a box at ``x``: it fills the pixel before the
    box's snapped left edge. The pixel before it must stay blank (a line drawn too wide or
    too far left would show there)."""
    return {name: (_edge(x) - 1, y), f"{name}-outside": (_edge(x) - 2, y)}


def _probes_divided(img):
    pts = {}
    for k in (1, 2, 3):
        pts.update(_vline(k * _pct_of(25, GRID_W), 24, f"divider-{k}"))
    pts["inside-column"] = (_edge(_pct_of(25, GRID_W)) + 3, 24)
    pts["first-column-edge"] = (0, 24)
    pts["wrapped-column-edge"] = (0, 48 + 24)          # the 5th column is not :first-child
    return pts


def _probes_divided_rows(img):
    sixteenth = _pct_of(6.25, GRID_W)
    pts = {}
    for k in (1, 2):
        pts.update(_vline(k * sixteenth, 24, f"divider-{k}"))
        pts.update(_vline(k * sixteenth, 48 + 24, f"divider-row2-{k}"))
    pts["first-column-edge"] = (0, 24)
    return pts


def _probes_divided_row(img):
    sixteenth = _pct_of(6.25, GRID_W)
    return {**_vline(sixteenth, 24, "divider-1"), **_vline(2 * sixteenth, 24, "divider-2"),
            "first-column-edge": (0, 24)}


def _probes_celled(img):
    half = _pct_of(50, INNER_W)
    gx, top = int(WRAPPER_PAD), int(WRAPPER_PAD) + 14
    return {"ring-left": (gx - 1, top + 20), "ring-left-outside": (gx - 2, top + 20),
            "ring-top": (gx + 100, top - 1), "ring-top-outside": (gx + 100, top - 2),
            "ring-right": (_edge(gx + INNER_W), top + 20),
            "ring-right-outside": (_edge(gx + INNER_W) + 1, top + 20),
            "ring-bottom": (gx + 100, top + 96), "ring-bottom-outside": (gx + 100, top + 97),
            "row-line": (gx + 100, top + 48 - 1), "row-line-above": (gx + 100, top + 48 - 2),
            **_vline(gx + half, top + 20, "column-line"),
            **_vline(gx + half, top + 48 + 20, "column-line-2"),
            "first-column-edge": (gx, top + 20), "inside": (gx + 100, top + 5)}


def _probes_internally(img):
    third = _pct_of(33.33333333, INNER_W)
    top = int(WRAPPER_PAD)
    gx = int(WRAPPER_PAD)
    return {"no-ring-top": (gx + 100, top - 1), "no-ring-left": (gx - 1, top + 20),
            "no-first-row-line": (gx + 100, top - 1), "row-line": (gx + 100, top + 48 - 1),
            "row-line-above": (gx + 100, top + 48 - 2),
            **_vline(gx + third, top + 20, "column-line"),
            **_vline(gx + third, top + 48 + 20, "column-line-2"),
            "first-column-edge": (gx, top + 20)}


def _probes_vertically_divided(img):
    # row 1 is 14 + (0 + 20 + 14) + 14 = 62 tall; row 2's line sits in the pixel above it, from
    # the row's left edge plus the 1rem margin to its right edge less the margin
    return {"line-row2": (100, 61), "line-row2-above": (100, 60),
            "line-row2-start": (14, 61), "line-row2-before": (13, 61),
            "line-row2-end": (GRID_W - 14 - 1, 61), "line-row2-after": (GRID_W - 14, 61),
            "no-line-row1": (100, 0), "row2-inside": (100, 62)}


def _strips(img, left: float, width: float, kind: str) -> dict:
    """Where a 1-character line must leave its column blank: the darkest pixel of each strip
    of the first column's text row (taken per side, so any ink at all in it is seen)."""
    top, bottom = 14, 34
    x0, x1 = int(left) + 14, int(left + width) - 14   # the column's content box
    if kind == "left":
        return {"blank-right": _darkest(img, (x0 + 40, top, x1, bottom))}
    if kind == "center":
        mid = (x0 + x1) // 2
        return {"blank-left": _darkest(img, (x0, top, mid - 20, bottom)),
                "blank-right": _darkest(img, (mid + 20, top, x1, bottom))}
    return {"blank-left": _darkest(img, (x0, top, x1 - 40, bottom))}


def _probes_left(img):
    return _strips(img, 0, _pct_of(33.33333333, GRID_W), "left")


def _probes_right(img):
    return _strips(img, 0, _pct_of(33.33333333, GRID_W), "right")


def _probes_center(img):
    # a `four column` grid with three columns: the line is centred in the grid
    col = _pct_of(25, GRID_W)
    return _strips(img, int((GRID_W - 3 * col) // 2), col, "center")


def _probes_colored(img):
    third = _pct_of(33.33333333, GRID_W)
    return {"red": (6, 6), "blue": (_edge(third) + 6, 6), "green": (_edge(2 * third) + 6, 6),
            "primary": (6, 60), "red-right-edge": (_edge(third) - 1, 6),
            "blue-left-edge": (_edge(third), 6)}


PROBES = {
    "divided": _probes_divided, "divided-rows": _probes_divided_rows,
    "divided-row": _probes_divided_row,
    "celled": _probes_celled, "internally-celled": _probes_internally,
    "vertically-divided": _probes_vertically_divided,
    "left-aligned": _probes_left, "center-aligned": _probes_center,
    "right-aligned": _probes_right, "colored": _probes_colored,
}


COMPONENT = GridComponent(
    name="grid",
    fomantic_type="collection",
    fomantic_name="grid",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "container", "grid"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL_PX * len(VARIANTS)),
    cell_px=CELL_PX,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    mutations=MUTATIONS,
)
