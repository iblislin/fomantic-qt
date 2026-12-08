# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in: `.ui.grid` at several viewport widths (issue #4).

The viewport rules of grid.css, each variant rendered once per width of ``WIDTHS``: the
browser's viewport is resized to the width and the Qt grid is laid out at the same one. The
widths sit on both sides of every media query edge of grid.css (767 / 768, 991 / 992,
1199 / 1200 and 1919 / 1920), plus 375, 1024 and 1440, so a failing row names the width and
the edge it sits next to (``grid-stackable-w768``).

Variants (``SPECS``): `stackable` (below 768 px each column is as wide as the grid and padded
1rem all round), `doubling` (on a tablet and a mobile screen a grid of N columns shows fewer per
line; a `doubling` row; `doubling stackable`), `mobile` / `tablet` / `computer reversed` (a
row-reverse flex line, the grid's and a row's own, with `divided` lines moved to the other
side), `stackable mobile reversed` and `tablet vertically reversed` (column-reverse), the
`<device> only` columns, rows and grid (display: none, with grid.css's own exceptions), the
`page` grid (side padding by device), the `N wide <device>` columns (width by device, the
cascade of the overlapping `computer` / `large screen` / `widescreen` queries included) and
the three `ui grid container` widths.

Own markup, parts and probes are those of ``harness.components.grid`` (every column's, row's and
the grid's border box, first line of text and declared style); a `display: none` box is
compared as the rect (0, 0, 0, 0) a browser reports for it. The coloured specimens add pixel
probes at the places the CSS puts their columns.
"""

from __future__ import annotations

import functools

from harness.component import Mutation, Specimen, at_widths
from harness.components import grid as base
from harness.components.grid import (PAGE_PAD, WRAPPER_PAD, WRAPPER_STYLE, C, GridComponent, R,
                                     _n)

# Both sides of every media query edge of grid.css, and a width inside each range
WIDTHS = (375, 767, 768, 991, 992, 1024, 1199, 1200, 1440, 1919, 1920)
SLACK_PX = 48

_DEVICE_WIDE = ("sixteen wide mobile eight wide tablet four wide computer "
                "six wide large screen two wide widescreen")
_DEVICE_WIDE_B = ("sixteen wide mobile eight wide tablet twelve wide computer "
                  "ten wide large screen fourteen wide widescreen")

SPECS: dict[str, tuple[str, list]] = {
    "stackable": ("ui stackable three column grid", _n(4)),
    "stackable-rows": ("ui stackable grid", [R([C("four wide"), C("twelve wide")]),
                                              R(_n(3), "three column"), R([C("sixteen wide")])]),
    "doubling-two": ("ui doubling two column grid", _n(4)),
    "doubling-four": ("ui doubling four column grid", _n(5)),
    "doubling-eight": ("ui doubling eight column grid", _n(9)),
    "doubling-rows": ("ui doubling four column grid", [R(_n(4)), R(_n(4))]),
    "doubling-row": ("ui grid", [R(_n(6), "six column doubling")]),
    "doubling-stackable": ("ui doubling stackable four column grid", _n(5)),
    "reversed-mobile": ("ui mobile reversed three column grid", _n(4)),
    "reversed-tablet": ("ui tablet reversed three column grid", _n(4)),
    "reversed-computer": ("ui computer reversed three column grid", _n(4)),
    "reversed-rows": ("ui mobile reversed grid", [R(_n(3), "three column"),
                                                   R(_n(2), "two column")]),
    "reversed-row": ("ui grid", [R(_n(3), "three column tablet reversed")]),
    "reversed-divided": ("ui mobile reversed divided three column grid", _n(3)),
    "reversed-stackable": ("ui stackable mobile reversed three column grid", _n(3)),
    "reversed-vertically": ("ui tablet vertically reversed two column grid", _n(3)),
    "only-columns": ("ui grid", [R([C("mobile only four wide"), C("tablet only four wide"),
                                    C("computer only four wide"),
                                    C("large screen only four wide"),
                                    C("widescreen only four wide")])]),
    # (a plain row first: a grid with every row hidden is a box with no height, which has no
    # image to compare)
    "only-rows": ("ui grid", [R(_n(2), "two column"), R(_n(2), "computer only two column"),
                              R(_n(2), "mobile only two column")]),
    "only-grid": ("ui tablet only three column grid", _n(3)),
    "page": ("ui page three column grid", _n(3)),
    "wide-device": ("ui grid", [R([C(_DEVICE_WIDE), C(_DEVICE_WIDE_B)])]),
    "container": ("ui three column grid container", _n(3)),
    "container-relaxed": ("ui relaxed three column grid container", _n(3)),
    "container-very-relaxed": ("ui very relaxed three column grid container", _n(3)),
    "colored-stackable": ("ui stackable three column grid",
                          [C("red"), C("blue"), C("green")]),
    "colored-reversed": ("ui mobile reversed three column grid",
                         [C("red"), C("blue"), C("green")]),
}
VARIANTS = tuple(SPECS)
MARKUP = "\n".join(base.spec_html(v, SPECS) for v in VARIANTS)


def _grid_w(width: int) -> int:
    """The gallery cell's width at a viewport width: the page's padding on both sides."""
    return width - 2 * PAGE_PAD


@functools.lru_cache(maxsize=None)
def _cell(spec: Specimen, width: int) -> int:
    """A cell tall enough for the variant at EVERY width: the page holds all the specimens at
    once and the viewport is resized under all of them (a stacked grid is tallest at 375 px)."""
    from fomantic_qt.grid import layout
    from harness import qt_driver
    qt_driver.app()   # measuring text needs the application, and the plan is made before it
    cls, children = base.spec_model(spec.variant, SPECS)
    return int(max(layout(cls, children, available_width=_grid_w(w), viewport_width=w,
                          padding=WRAPPER_PAD)[3] for w in WIDTHS)) + SLACK_PX


# -- pixel probes of the coloured specimens ---------------------------------------------------
# The columns' places come from the CSS numbers (a percentage of the grid's width, a stacked
# column's 14 + 20 + 14 px), not from the library.

RED, BLUE, GREEN = (219, 40, 40), (33, 133, 208), (33, 186, 69)


def _colored_probes(variant: str, width: int, img) -> dict:
    gw = _grid_w(width)               # the grid fills the gallery cell (its -1rem margin)
    third = base._pct_of(33.33333333, gw)
    stacked = variant == "colored-stackable" and width <= 767
    reversed_ = variant == "colored-reversed" and width <= 767
    pts = {}
    for k, name in enumerate(("red", "blue", "green")):
        if stacked:                   # 100% wide, one above the other, 48 px tall
            x, y = 6, 6 + 48 * k
        elif reversed_:               # row-reverse: the first column is the rightmost
            free = gw - 3 * third
            x, y = base._edge(free + (2 - k) * third) + 6, 6
        else:
            x, y = base._edge(k * third) + 6, 6
        pts[name] = (x, y)
    if reversed_:                     # nothing is painted left of the packed columns
        pts["free-left"] = (0, 6) if gw - 3 * third >= 1 else (0, 40)
    return pts


# -- mutations: each edits the live library before any widget is built -----

def _edge(token: str, value: str):
    def apply() -> str:
        from fomantic_qt import grid
        old = grid.TOKENS[token]
        grid.TOKENS[token] = value
        return f"grid.TOKENS[{token!r}]: {old} -> {value}"
    return apply


def _doubling_four() -> str:
    from fomantic_qt import grid
    table = list(grid.DOUBLING_TABLET)
    table[3] = "25"
    grid.DOUBLING_TABLET = tuple(table)
    return "DOUBLING_TABLET: a four column grid keeps 4 columns on a tablet"


def _reverse_ignored() -> str:
    from fomantic_qt import grid
    grid.reversed_direction = lambda cls, vw, node: "row"
    return "reversed_direction: every `reversed` grid and row lays out as `row`"


def _only_exception() -> str:
    from fomantic_qt import grid
    hidden = dict(grid.ONLY_HIDDEN)
    hidden["tablet"] = tuple(p for p in hidden["tablet"] if p[0] != "large screen")
    grid.ONLY_HIDDEN = hidden
    return "ONLY_HIDDEN: a `large screen only` element is shown on a tablet"


def _wide_device_ignored() -> str:
    from fomantic_qt import grid
    grid.wide_device_applies = lambda device, vw: False
    return "wide_device_applies: no `N wide <device>` rule is ever in force"


def _stack_keeps_gutter() -> str:
    """A cascade bug: a stacked column keeps its 100% width but not the stackable padding."""
    from fomantic_qt import grid
    original = grid.column_style

    def column_style(*a, **kw):
        s = original(*a, **kw)
        s.padding = (s.padding[0], 0.0, s.padding[2], 0.0)
        return s
    grid.column_style = column_style
    return "column_style: a column has no side padding"


def _paint_stacked_offset() -> str:
    """Paint-only bug: every coloured column is painted 12 px too far left."""
    from fomantic_qt import grid
    original = grid.Grid._paint_column

    def paint(self, p, c, ox, oy):
        original(self, p, c, ox - 12, oy)
    grid.Grid._paint_column = paint
    return "Grid._paint_column: every column is painted 12 px too far left"


MUTATIONS = (
    Mutation("token-edge", 1, _edge("largestMobileScreen", "768.98px")),
    Mutation("stackable-edge-up", 2, _edge("largestMobileScreen", "768.98px"),
             "768 px is laid out as a mobile screen: only the w768 rows see it"),
    Mutation("stackable-edge-down", 2, _edge("largestMobileScreen", "766.98px"),
             "767 px is laid out as a tablet: only the w767 rows see it"),
    Mutation("tablet-edge-up", 2, _edge("largestTabletScreen", "992.98px"),
             "992 px is laid out as a tablet: only the w992 rows see it"),
    Mutation("computer-edge-up", 2, _edge("largestSmallMonitor", "1200.98px"),
             "1200 px is laid out as a small monitor: only the w1200 rows see it"),
    Mutation("widescreen-edge-up", 2, _edge("largestLargeMonitor", "1920.98px"),
             "1920 px is laid out as a large screen: only the w1920 rows see it"),
    Mutation("page-gutter", 2, _edge("computerGutter", "4%"),
             "the page grid's side padding is 4% between 992 and 1199"),
    Mutation("doubling-four", 2, _doubling_four,
             "a four column doubling grid keeps four columns on a tablet"),
    Mutation("reverse-ignored", 2, _reverse_ignored, "a cascade bug no token reveals"),
    Mutation("only-exception", 2, _only_exception, "a cascade bug no token reveals"),
    Mutation("wide-device", 2, _wide_device_ignored, "a cascade bug no token reveals"),
    Mutation("stack-padding", 2, _stack_keeps_gutter, "a cascade bug no token reveals"),
    Mutation("paint-offset", 2, _paint_stacked_offset,
             "declared values and rects are right: only the pixel probes see it"),
)


class GridResponsiveComponent(GridComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        base_specs = [Specimen(id=f"grid-{v}", variant=v, tag="div", classes="",
                               inner_html=base.spec_html(v, SPECS), text="",
                               states=("default",), attrs={"style": WRAPPER_STYLE})
                      for v in VARIANTS]
        return at_widths(base_specs, WIDTHS, _cell)

    def probe_points_for(self, specimen_id, img, style):
        stem, _, width = specimen_id.removeprefix("grid-").rpartition("-w")
        w, h = img.size
        pts = {"top-left": (0, 0), "bottom-right": (w - 1, h - 1)}
        if stem.startswith("colored-"):
            pts.update(_colored_probes(stem, int(width), img))
        return pts

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.grid import Grid
        cls, children = base.spec_model(specimen.variant, SPECS)
        w = Grid(children, cls, available_width=_grid_w(specimen.viewport_w),
                 viewport_width=specimen.viewport_w, padding=WRAPPER_PAD, parent=parent)
        w.resize(w.sizeHint())
        return w


COMPONENT = GridResponsiveComponent(
    name="grid-responsive",
    fomantic_type="collection",
    fomantic_name="grid",
    markup=MARKUP,
    wanted=base.WANTED,
    css=base.COMPONENT.css,
    viewport=(max(WIDTHS), 900),
    cell_px=base.CELL_PX,
    page_pad_px=PAGE_PAD,
    token_specs=base.TOKEN_SPECS,
    parts=base.PARTS,
    mutations=MUTATIONS,
    lazy_page=True,
)
