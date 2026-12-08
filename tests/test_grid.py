# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.grid: `.ui.grid` flattened from grid.css 2.9.4 (and container.css).

The harness compares one viewport (a large monitor); the table-driven tests here pin
the percentages, margins, paddings and shadows against the pinned dist CSS itself, and
the layout tests pin numbers measured in Chromium on the reference.
"""

import re
import unittest

from fomantic_qt import grid
from fomantic_qt.grid import Column, Row
from harness import paths


def rules(css: str) -> list[tuple[str, dict[str, str]]]:
    """[(selector list, {property: value})] of every top-level (non-@media) rule."""
    flat = re.sub(r"@media[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css, flags=re.S)
    flat = re.sub(r"/\*.*?\*/", "", flat, flags=re.S)
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", flat):
        decl = dict(re.findall(r"([\w-]+):\s*([^;]+);", m.group(2)))
        out.append((" ".join(m.group(1).split()), decl))
    return out


def first_decl(css_rules, selector: str, prop: str) -> str:
    for sel, decl in css_rules:
        if selector in [s.strip() for s in sel.split(",")] and prop in decl:
            return decl[prop].replace("!important", "").strip()
    raise AssertionError(f"no rule {selector!r} with {prop}")


def cols(n: int, cls: str = "column"):
    return tuple(Column((str(i + 1),), cls) for i in range(n))


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class GridCssTest(unittest.TestCase):
    """The library's tables against grid.css and container.css, rule by rule."""

    @classmethod
    def setUpClass(cls):
        d = paths.FOMANTIC / "dist" / "components"
        cls.css = (d / "grid.css").read_text()
        cls.rules = rules(cls.css)
        cls.container_css = (d / "container.css").read_text()

    def test_column_count_percentages_equal_the_css(self):
        for n, word in enumerate(grid.NUMBERS):
            sel = f'.ui[class*="{word} column"].grid > .row > .column'
            self.assertEqual(first_decl(self.rules, sel, "width"),
                             f"{grid.COLUMN_PCT[n]}%", word)
            row = f'.ui.grid > [class*="{word} column"].row > .column'
            self.assertEqual(first_decl(self.rules, row, "width"),
                             f"{grid.COLUMN_PCT[n]}%", word)

    def test_wide_percentages_equal_the_css(self):
        for n, word in enumerate(grid.NUMBERS):
            sel = f'.ui.grid > .row > [class*="{word} wide"].column'
            self.assertEqual(first_decl(self.rules, sel, "width"),
                             f"{grid.WIDE_PCT[n]}%", word)

    def test_default_and_only_child_widths(self):
        sel = ".ui.grid > .row > .column"
        self.assertEqual(first_decl(self.rules, sel, "width"), "6.25%")
        self.assertEqual(first_decl(self.rules, ".ui.grid > .row > .column:only-child",
                                    "width"), "100%")
        self.assertEqual(grid.column_style("ui grid", None, "column", True, False).pct, "6.25")
        self.assertEqual(grid.column_style("ui grid", None, "column", True, True).pct, "100")

    def test_gutters_and_spacing_equal_the_css(self):
        sel = ".ui.grid"
        self.assertEqual(first_decl(self.rules, sel, "margin"), "-1rem -1rem")
        s = grid.grid_style("ui grid")
        self.assertEqual((s.margin_top, s.margin_left), (-14.0, -14.0))
        self.assertEqual(first_decl(self.rules, ".ui.relaxed.grid", "margin-left"), "-1.5rem")
        self.assertEqual(grid.grid_style("ui relaxed grid").margin_left, -21.0)
        self.assertEqual(first_decl(self.rules, '.ui[class*="very relaxed"].grid', "margin-left"),
                         "-2.5rem")
        self.assertEqual(grid.grid_style("ui very relaxed grid").margin_left, -35.0)
        self.assertEqual(first_decl(self.rules, ".ui.grid > .row", "padding-top"), "1rem")
        self.assertEqual(grid.row_style("ui grid", "row", True, "normal", "start").padding[0],
                         14.0)
        for g, rule, px_ in (("ui relaxed grid", ".ui.relaxed.grid > .row > .column", 21.0),
                             ("ui very relaxed grid",
                              '.ui[class*="very relaxed"].grid > .row > .column', 35.0)):
            self.assertEqual(first_decl(self.rules, rule, "padding-left"), f"{px_ / 14:g}rem")
            self.assertEqual(grid.column_style(g, "row", "column", False, False).padding[3], px_)

    def test_padded_rules(self):
        self.assertEqual(first_decl(self.rules, ".ui.padded.grid:not(.vertically):not(.horizontally)",
                                    "margin"), "0")
        self.assertEqual(grid.grid_style("ui padded grid").margin_left, 0.0)
        horizontal = grid.grid_style("ui horizontally padded grid")
        self.assertEqual((horizontal.margin_left, horizontal.margin_top), (0.0, -14.0))
        vertical = grid.grid_style("ui vertically padded grid")
        self.assertEqual((vertical.margin_left, vertical.margin_top), (-14.0, 0.0))

    def test_divided_and_celled_shadows_equal_the_css(self):
        divided = first_decl(self.rules, ".ui.grid > .divided.row > .column", "box-shadow")
        self.assertEqual(grid.TOKENS["dividedBorder"].replace("0px", "0"), divided.replace("0px", "0"))
        celled = first_decl(self.rules, ".ui.celled.grid", "box-shadow")
        self.assertEqual(celled, "0 0 0 1px #d4d4d5")
        self.assertEqual(first_decl(self.rules, ".ui.celled.grid > .row", "box-shadow"),
                         "0 -1px 0 0 #d4d4d5")
        self.assertEqual(first_decl(self.rules, ".ui.celled.grid > .row > .column", "box-shadow"),
                         "-1px 0 0 0 #d4d4d5")
        self.assertEqual(first_decl(self.rules, ".ui.celled.grid", "margin"), "1em 0")
        for g, rule, em in (("ui celled grid", ".ui.celled.grid > .row > .column", "1em"),
                            ("ui relaxed celled grid",
                             ".ui.relaxed.celled.grid > .row > .column", "1.5em"),
                            ("ui very relaxed celled grid",
                             '.ui[class*="very relaxed"].celled.grid > .row > .column', "2em")):
            self.assertEqual(first_decl(self.rules, rule, "padding"), em)
            self.assertEqual(grid.column_style(g, "row", "column", False, False).padding[0],
                             float(em[:-2]) * 14)

    def test_vertically_divided_rules(self):
        sel = '.ui[class*="vertically divided"].grid > .row > .column'
        self.assertEqual(first_decl(self.rules, sel, "margin-top"), "1rem")
        self.assertEqual(first_decl(self.rules, sel, "padding-top"), "0")
        s = grid.column_style("ui vertically divided grid", "row", "column", False, False, False)
        self.assertEqual((s.margin_top, s.margin_bottom, s.padding[0]), (14.0, 14.0, 0.0))
        first = grid.column_style("ui vertically divided grid", "row", "column", False, False, True)
        self.assertEqual(first.margin_top, 0.0)       # `.row:first-child > .column`
        self.assertEqual(first_decl(self.rules, '.ui[class*="vertically divided"].grid > .row::before',
                                    "box-shadow"), "0 -1px 0 0 rgba(34, 36, 38, 0.15)")

    def test_alignment_rules(self):
        for word in ("left", "center", "right"):
            sel = f'.ui[class*="{word} aligned"].grid > .row > .column'
            self.assertEqual(first_decl(self.rules, sel, "text-align"), word)
            self.assertEqual(grid.column_style(f"ui {word} aligned grid", "row", "column",
                                               False, False).text_align, word)
        for word, value in (("top", "flex-start"), ("middle", "center"), ("bottom", "flex-end")):
            sel = f'.ui[class*="{word} aligned"].grid > .row > .column'
            self.assertEqual(first_decl(self.rules, sel, "align-self"), value)
            self.assertEqual(grid.column_style(f"ui {word} aligned grid", "row", "column",
                                               False, False).align_self, value)
        self.assertEqual(first_decl(self.rules, '.ui[class*="center aligned"].grid',
                                    "justify-content"), "center")
        self.assertEqual(grid.grid_style("ui center aligned grid").justify, "center")
        self.assertEqual(first_decl(self.rules, ".ui.centered.grid", "justify-content"), "center")
        self.assertEqual(grid.grid_style("ui centered grid").justify, "center")

    def test_centered_grid_turns_column_text_back_to_the_left(self):
        sel = ".ui.centered.grid > .row > .column:not(.aligned):not(.justified)"
        self.assertEqual(first_decl(self.rules, sel, "text-align"), "left")
        s = grid.column_style("ui centered grid", "row", "column", False, False)
        self.assertEqual(s.text_align, "left")

    def test_colours_equal_the_css(self):
        for name in grid.COLOURS:
            sel = f".ui.grid > .{name}.column"
            token = {"primary": "primaryColor", "secondary": "secondaryColor"}.get(name, name)
            self.assertEqual(first_decl(self.rules, sel, "background-color").lower(),
                             grid.TOKENS[token].lower(), name)
            self.assertEqual(first_decl(self.rules, sel, "color"), "#fff")

    def test_equal_width_grows_every_column_but_a_wide_one(self):
        self.assertEqual(first_decl(self.rules, '.ui[class*="equal width"].grid > .row > .column',
                                    "flex-grow"), "1")
        self.assertEqual(first_decl(self.rules, '.ui[class*="equal width"].grid > .row > .wide.column',
                                    "flex-grow"), "0")
        self.assertEqual(grid.column_style("ui equal width grid", "row", "column",
                                           False, False).grow, 1.0)
        self.assertEqual(grid.column_style("ui equal width grid", "row", "five wide column",
                                           False, False).grow, 0.0)

    def test_grid_container_widths_equal_container_css(self):
        css = self.container_css
        for width, bp in ((723, "tablet"), (933, "computer"), (1127, "largeMonitor")):
            vw = {"tablet": 800.0, "computer": 1000.0, "largeMonitor": 1401.0}[bp]
            for cls, extra in (("ui grid container", 2), ("ui relaxed grid container", 3),
                               ("ui very relaxed grid container", 5)):
                sel = (".ui.ui.ui.very.relaxed.grid.container" if "very" in cls
                       else ".ui.ui.ui.relaxed.grid.container" if "relaxed" in cls
                       else ".ui.ui.ui.grid.container")
                found = re.findall(re.escape(sel) + r"\s*\{\s*width:\s*calc\((\d+)px \+ (\d+)rem\)", css)
                self.assertIn((str(width), str(extra)), found, f"{sel} at {bp}")
                s = grid.grid_style(cls, 2000.0, vw)
                self.assertEqual(s.width, width + extra * 14, f"{cls} at {bp}")
                self.assertIsNone(s.margin_left)       # `margin: auto` of `.container`

    def test_grid_container_on_a_mobile_screen_is_auto_with_a_1em_gutter(self):
        s = grid.grid_style("ui grid container", 380.0, 400.0)
        self.assertEqual((s.width, s.margin_left, s.margin_right), (None, 14.0, 14.0))

    def test_unsupported_classes_are_refused(self):
        # the viewport variants are ported (tests/test_grid_responsive.py); what is refused is
        # a word of no variant at all, and a viewport variant together with one grid.css
        # styles on its own and this port does not model with it
        for cls in ("ui reversed grid", "ui compact grid", "ui stretched grid",
                    "ui stackable celled grid", "ui doubling relaxed four column grid",
                    "ui page container grid", "ui stackable page grid",
                    "ui stackable divided grid", "ui mobile reversed vertically divided grid"):
            with self.assertRaises(ValueError, msg=cls):
                grid.grid_style(cls)
        with self.assertRaises(ValueError):
            grid.column_style("ui grid", None, "six wide phone column", True, False)


class GridLayoutTest(unittest.TestCase):
    """Numbers measured in Chromium on the pinned reference (1401 px viewport, a 1369 px cell)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def lay(self, cls, children, **kw):
        gs, box, placed, height = grid.layout(cls, tuple(children), **kw)
        return gs, box, placed, height

    def test_percentages_are_truncated_to_a_layout_unit(self):
        self.assertEqual(grid.pct_of("6.25", 1369), 85.5625)
        self.assertEqual(grid.pct_of("33.33333333", 1369), 456.328125)
        self.assertEqual(grid.pct_of("14.28571429", 1369), 195.5625)
        self.assertEqual(grid.pct_of("25", 1369), 342.25)

    def test_a_default_grid_fills_the_cell_and_its_columns_are_a_sixteenth(self):
        gs, box, placed, h = self.lay("ui grid", cols(3))
        self.assertEqual(box, (0.0, 0.0, 1369.0, 48.0))   # the -1rem margin cancels the padding
        self.assertEqual([(c.x, c.width, c.height) for c in placed],
                         [(0.0, 85.5625, 48.0), (85.5625, 85.5625, 48.0),
                          (171.125, 85.5625, 48.0)])
        self.assertEqual(h, 48.0)

    def test_columns_wrap_when_the_line_is_full(self):
        _, box, placed, h = self.lay("ui two column grid", cols(3))
        self.assertEqual([(c.x, c.y) for c in placed], [(0.0, 0.0), (684.5, 0.0), (0.0, 48.0)])
        self.assertEqual(h, 96.0)
        # the seventh column of a `seven column` grid still fits (7 x 195.5625 < 1369)
        _, _, placed7, _ = self.lay("ui seven column grid", cols(8))
        self.assertEqual(sum(1 for c in placed7 if c.y == 0.0), 7)

    def test_wide_columns_in_a_row(self):
        row = Row((Column(("1",), "nine wide column"), Column(("2",), "nine wide column")), "row")
        _, _, placed, h = self.lay("ui grid", (row,))
        r = placed[0]
        self.assertEqual(r.height, 14 + 40 + 14)           # 9 + 9 > 16: the second wraps
        self.assertEqual([(c.x, c.y, c.width) for c in r.children],
                         [(0.0, 14.0, 770.0625), (0.0, 34.0, 770.0625)])

    def test_equal_width_shares_the_free_space(self):
        _, _, placed, _ = self.lay("ui equal width grid", cols(3))
        self.assertEqual([c.width for c in placed], [456.328125] * 3)
        row = Row(cols(3)[:1] + (Column(("2",), "five wide column"),) + cols(3)[2:], "row")
        _, _, p2, _ = self.lay("ui equal width grid", (row,))
        widths = [c.width for c in p2[0].children]
        self.assertEqual(widths[1], 427.8125)               # 31.25 %, `flex-grow: 0`
        self.assertAlmostEqual(widths[0] + widths[1] + widths[2], 1369.0, delta=0.02)

    def test_celled_grid_is_the_wrappers_width_with_1em_cells(self):
        gs, (x, y, w, h), placed, total = self.lay(
            "ui celled two column grid", (Row(cols(2)), Row(cols(2))))
        self.assertEqual((x, y, w, h, total), (14.0, 28.0, 1341.0, 96.0, 152.0))
        self.assertEqual([c.x for c in placed[0].children], [0.0, 670.5])
        self.assertEqual(placed[0].children[0].style.padding, (14.0, 14.0, 14.0, 14.0))
        self.assertEqual(placed[1].y, 48.0)

    def test_centered_grid_centres_the_line(self):
        _, _, placed, _ = self.lay("ui centered grid", cols(3))
        # 3 x 85.5625 = 256.6875 of 1369: the free 1112.3125 is halved and floored to 1/64
        self.assertEqual(placed[0].x, 556.15625)

    def test_centered_column_has_auto_margins(self):
        row = Row((Column(("1",), "four wide centered column"),), "row")
        _, _, placed, _ = self.lay("ui grid", (row,))
        c = placed[0].children[0]
        self.assertEqual((c.x, c.margin_left, c.margin_right), (513.375, 513.375, 513.375))
        floated = Row((Column(("1",), "four wide left floated column"),
                       Column(("2",), "four wide right floated column")), "row")
        _, _, p2, _ = self.lay("ui grid", (floated,))
        a, b = p2[0].children
        self.assertEqual((a.x, a.margin_right, b.margin_left), (0.0, 342.25, 342.25))
        self.assertEqual(b.x, 1026.75)

    def test_vertical_alignment_places_a_short_column_in_its_line(self):
        tall = Column(("1", "1.2", "1.3"), "column")
        for word, y in (("top", 14.0), ("middle", 34.0), ("bottom", 54.0)):
            row = Row((tall, Column(("2",), "column")), "row")
            _, _, placed, _ = self.lay(f"ui {word} aligned two column grid", (row,))
            short = placed[0].children[1]
            self.assertEqual((short.y, short.height), (y, 20.0), word)
            self.assertEqual(placed[0].children[0].height, 60.0)

    def test_text_alignment_moves_the_line_inside_the_column(self):
        from fomantic_qt._box import text_width
        tw = text_width("1", 14.0, 400)
        for word, want in (("left", 14.0), ("center", 14 + int((684.5 - 28 - tw) * 64 / 2) / 64),
                           ("right", 684.5 - 14 - tw)):
            _, _, placed, _ = self.lay(f"ui {word} aligned two column grid", cols(2))
            self.assertAlmostEqual(placed[0].text_x[0], want, delta=1 / 64, msg=word)

    def test_grid_container_is_centred_in_the_wrapper(self):
        _, (x, y, w, h), placed, total = self.lay("ui three column grid container", cols(3))
        self.assertEqual((x, w), (14.0 + 93.0, 1155.0))
        _, (x2, _, w2, _), _, _ = self.lay("ui very relaxed three column grid container", cols(3))
        self.assertEqual((x2, w2), (14.0 + 72.0, 1197.0))

    def test_vertically_divided_rows(self):
        _, _, placed, h = self.lay("ui vertically divided two column grid",
                                   (Row(cols(2)), Row(cols(2))))
        self.assertEqual([r.height for r in placed], [62.0, 76.0])
        self.assertTrue(placed[0].style.has_line and placed[0].style.line is None)
        self.assertIsNotNone(placed[1].style.line)
        self.assertEqual(h, 138.0)


class GridPaintTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    @staticmethod
    def white(w):
        """The harness page's white backdrop: a bare widget shows the platform's grey."""
        from PySide6.QtGui import QColor, QPalette
        pal = w.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
        w.setPalette(pal)
        w.setAutoFillBackground(True)
        return w

    def image(self, cls, children):
        w = self.white(grid.Grid(tuple(children), cls))
        w.resize(w.sizeHint())
        img = w.grab().toImage()
        return lambda x, y: img.pixelColor(x, y).getRgb()[:3]

    def test_divided_columns_have_a_line_before_every_column_but_the_first(self):
        px_ = self.image("ui divided four column grid", cols(4))
        self.assertEqual(px_(341, 24), (222, 222, 223))       # before the second column
        self.assertEqual(px_(342, 24), (255, 255, 255))
        self.assertEqual(px_(0, 24), (255, 255, 255))         # the first column has none

    def test_celled_grid_has_a_ring_and_row_and_column_lines(self):
        px_ = self.image("ui celled two column grid", (Row(cols(2)), Row(cols(2))))
        self.assertEqual(px_(13, 48), (212, 212, 213))
        self.assertEqual(px_(100, 27), (212, 212, 213))
        self.assertEqual(px_(100, 75), (212, 212, 213))       # above the second row
        self.assertEqual(px_(684, 48), (212, 212, 213))       # before the second column
        self.assertEqual(px_(100, 60), (255, 255, 255))

    def test_coloured_columns_are_filled(self):
        px_ = self.image("ui three column grid",
                         (Column(("1",), "red column"), Column(("2",), "blue column")))
        self.assertEqual(px_(3, 3), (219, 40, 40))
        self.assertEqual(px_(459, 3), (33, 133, 208))

    def test_text_is_inked_where_the_alignment_puts_it(self):
        def ink(cls):
            w = self.white(grid.Grid(tuple(cols(3)), cls))
            w.resize(w.sizeHint())
            img = w.grab().toImage()
            xs = [x for x in range(0, 456) for y in range(14, 34)
                  if img.pixelColor(x, y).getRgb()[0] < 200]
            return min(xs), max(xs)
        left, centre, right = (ink(f"ui {w} aligned three column grid")
                               for w in ("left", "center", "right"))
        self.assertLess(left[1], 30)
        self.assertTrue(200 < centre[0] < 250)
        self.assertGreater(right[0], 400)


if __name__ == "__main__":
    unittest.main()
