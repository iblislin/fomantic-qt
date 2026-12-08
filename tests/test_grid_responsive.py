# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.grid's viewport rules (issue #4) against the pinned grid.css, media block by
media block, and the layouts they give (the numbers are the ones Chromium measured in the
harness's grid-responsive component)."""

import re
import unittest

from fomantic_qt import grid
from fomantic_qt.grid import Column, Row
from harness import paths
from tests.test_container import media_blocks

HAVE_REFERENCE = paths.FOMANTIC.exists()


def bounds(cond: str) -> tuple[float, float]:
    lo = re.search(r"min-width:\s*([\d.]+)px", cond)
    hi = re.search(r"max-width:\s*([\d.]+)px", cond)
    return (float(lo.group(1)) if lo else 0.0, float(hi.group(1)) if hi else 1e9)


def cols(n: int, cls: str = "column"):
    return tuple(Column((str(i + 1),), cls) for i in range(n))


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class GridMediaQueriesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        css = (paths.FOMANTIC / "dist" / "components" / "grid.css").read_text()
        cls.blocks = media_blocks(css)

    def block(self, contains: str, lo: float):
        """The media block that holds ``contains`` and starts at ``lo`` px."""
        found = [(c, b) for c, b in self.blocks if contains in b and bounds(c)[0] == lo]
        self.assertEqual(len(found), 1, f"{contains!r} at {lo}: {[c for c, _ in found]}")
        return found[0]

    def test_the_five_devices_start_where_grid_css_starts_them(self):
        edges = {"mobile": 0.0, "tablet": 768.0, "computer": 992.0, "large screen": 1200.0,
                 "widescreen": 1920.0}
        for device, lo in edges.items():
            self.assertEqual(grid.bucket(lo), device)
            if lo:
                self.assertEqual(grid.bucket(lo - 1), list(edges)[list(edges).index(device) - 1])
        self.assertEqual(grid.bucket(767.98), "mobile")
        self.assertEqual(grid.bucket(991.98), "tablet")
        self.assertEqual(grid.bucket(1199.98), "computer")
        self.assertEqual(grid.bucket(1919.98), "large screen")

    def test_page_grid_padding_by_device(self):
        want = {0.0: "0", 768.0: "2em", 992.0: "3%", 1200.0: "15%", 1920.0: "23%"}
        for lo, gutter in want.items():
            cond, body = self.block(".ui.page.grid", lo)
            self.assertIn(f"padding-left: {gutter}" if gutter != "0" else "padding-left: 0",
                          body)
            device = grid.bucket(lo)
            self.assertEqual(grid.page_gutter(device, 1000.0),
                             {"0": 0.0, "2em": 28.0, "3%": 30.0, "15%": 150.0,
                              "23%": 230.0}[gutter], device)

    def test_doubling_widths_equal_the_css(self):
        for lo, table, selector in ((768.0, grid.DOUBLING_TABLET,
                                     r'\.ui\[class\*="(\w+) column"\]\.doubling\.grid > \.row > '
                                     r"\.column,"),
                                    (0.0, grid.DOUBLING_MOBILE,
                                     r'\.ui\[class\*="(\w+) column"\]\.doubling:not\(\.stackable\)'
                                     r"\.grid > \.row > \.column,")):
            cond, body = [(c, b) for c, b in self.blocks
                          if "doubling" in b and "width:" in b and bounds(c)[0] == lo][0]
            found = {}
            for m in re.finditer(selector + r"[^{]*\{\s*width:\s*([\d.]+)% !important", body):
                found[m.group(1)] = m.group(2)
            self.assertEqual(len(found), 15, cond)       # `one column` has no rule
            for n, word in enumerate(grid.NUMBERS):
                self.assertEqual(table[n], found.get(word), f"{word} at {lo}")

    def test_only_hides_exactly_what_the_css_hides(self):
        for cond, body in self.blocks:
            if "only" not in body or "display: none" not in body:
                continue
            device = grid.bucket(bounds(cond)[0])
            found = set(re.findall(
                r'\.ui\.ui\.ui\[class\*="([a-z ]+) only"\]\.grid:not\(\.(\w+)\)', body))
            self.assertTrue(found, cond)
            self.assertEqual(set(grid.ONLY_HIDDEN[device]), found, device)

    def test_wide_device_blocks_have_the_css_bounds(self):
        for device in grid.DEVICES:
            word = f"one wide {device}"
            found = [(c, b) for c, b in self.blocks if f'"{word}"' in b]
            self.assertEqual(len(found), 1, word)
            lo, hi = bounds(found[0][0])
            for vw, want in ((lo - 0.02, False), (lo, True), (hi, True), (hi + 0.02, False)):
                if vw < 0 or hi == 1e9 and vw > hi:
                    continue
                self.assertEqual(grid.wide_device_applies(device, vw), want,
                                 f"{device} at {vw} ({found[0][0]})")

    def test_reversed_blocks_have_the_css_bounds(self):
        for device in ("mobile", "tablet", "computer"):
            found = [(c, b) for c, b in self.blocks if f'[class*="{device} reversed"].grid' in b]
            self.assertEqual(len(found), 1, device)
            lo, hi = bounds(found[0][0])
            self.assertTrue(grid.reversed_applies(device, lo))
            if hi != 1e9:
                self.assertTrue(grid.reversed_applies(device, hi))
                self.assertFalse(grid.reversed_applies(device, hi + 0.02))
            else:
                self.assertTrue(grid.reversed_applies(device, 5000.0))
            if lo:
                self.assertFalse(grid.reversed_applies(device, lo - 0.02))

    def test_stackable_is_the_mobile_query(self):
        cond, body = self.block(".ui.stackable.grid", 0.0)
        self.assertEqual(bounds(cond), (0.0, 767.98))
        self.assertIn("width: 100% !important", body)
        self.assertIn("padding: 1rem 1rem", body)


class GridViewportRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def lay(self, cls, children, vw, **kw):
        return grid.layout(cls, tuple(children), available_width=vw - 32, viewport_width=vw, **kw)

    def test_a_stackable_column_is_the_grid_wide_on_a_mobile_screen_only(self):
        for vw, stacked in ((375, True), (767, True), (768, False), (1024, False)):
            _, (x, y, w, h), placed, _ = self.lay("ui stackable three column grid", cols(3), vw)
            if stacked:
                self.assertEqual([(c.x, c.y, c.width) for c in placed],
                                 [(0.0, 0.0, w), (0.0, 48.0, w), (0.0, 96.0, w)], vw)
                self.assertEqual(h, 144.0)
                self.assertEqual(placed[0].style.padding, (14.0, 14.0, 14.0, 14.0))
            else:
                self.assertEqual([c.y for c in placed], [0.0, 0.0, 0.0], vw)

    def test_stackable_rows_have_no_spacing_of_their_own(self):
        _, _, placed, _ = self.lay("ui stackable grid", (Row(cols(2)), Row(cols(2))), 375)
        for row in placed:
            self.assertEqual(row.style.padding, (0.0, 0.0, 0.0, 0.0))
            self.assertEqual([c.style.padding for c in row.children], [(14.0,) * 4] * 2)
        self.assertEqual([r.height for r in placed], [96.0, 96.0])

    def test_doubling_columns_per_line(self):
        def per_line(vw):
            _, _, placed, _ = self.lay("ui doubling four column grid", cols(5), vw)
            return sum(1 for c in placed if c.y == 0.0)
        self.assertEqual([per_line(w) for w in (375, 767, 768, 991, 992)], [2, 2, 2, 2, 4])

    def test_doubling_and_stackable_on_a_mobile_screen_is_stacked(self):
        _, _, placed, _ = self.lay("ui doubling stackable four column grid", cols(3), 375)
        self.assertEqual([c.y for c in placed], [0.0, 48.0, 96.0])
        _, _, placed, _ = self.lay("ui doubling stackable four column grid", cols(3), 800)
        self.assertEqual([c.y for c in placed], [0.0, 0.0, 48.0])    # a tablet doubles it

    def test_a_row_reverse_line_is_filled_from_the_right(self):
        _, (_, _, gw, _), placed, _ = self.lay("ui mobile reversed three column grid", cols(4),
                                               375)
        third = grid.pct_of("33.33333333", gw)
        free = gw - 3 * third
        self.assertEqual([c.x for c in placed[:3]],
                         [free + 2 * third, free + third, free])
        self.assertEqual((placed[3].x, placed[3].y), (free + 2 * third, 48.0))
        _, (_, _, gw2, _), placed, _ = self.lay("ui mobile reversed three column grid", cols(4),
                                                768)
        third2 = grid.pct_of("33.33333333", gw2)
        self.assertEqual([c.x for c in placed[:3]], [0.0, third2, 2 * third2])  # not on a tablet

    def test_reversed_divided_lines_sit_on_every_column_but_the_last(self):
        for vw, lines in ((375, [True, True, False]), (768, [False, True, True])):
            _, _, placed, _ = self.lay("ui mobile reversed divided three column grid", cols(3), vw)
            self.assertEqual([bool(c.style.shadows) for c in placed], lines, vw)

    def test_column_reverse_stacks_the_last_column_on_top(self):
        _, _, placed, _ = self.lay("ui stackable mobile reversed three column grid", cols(3), 375)
        self.assertEqual([c.y for c in placed], [96.0, 48.0, 0.0])
        _, _, placed, _ = self.lay("ui stackable mobile reversed three column grid", cols(3), 800)
        self.assertEqual([c.y for c in placed], [0.0, 0.0, 0.0])

    def test_only_columns_leave_the_line_and_keep_a_collapsed_box(self):
        row = Row((Column(("1",), "tablet only four wide column"),
                   Column(("2",), "mobile only four wide column"),
                   Column(("3",), "four wide column")))
        _, _, placed, _ = self.lay("ui grid", (row,), 800)
        cols_ = placed[0].children
        self.assertTrue(cols_[1].collapsed and cols_[1].style.hidden)
        self.assertFalse(cols_[0].collapsed)
        self.assertEqual(cols_[2].x, cols_[0].width)       # the hidden one took no room

    def test_a_hidden_grid_is_only_its_containing_block(self):
        gs, box, placed, total = self.lay("ui tablet only grid", cols(2), 375)
        self.assertTrue(gs.hidden)
        self.assertEqual((box[2], box[3], total), (0.0, 0.0, 28.0))
        self.assertTrue(all(c.collapsed for c in placed))

    def test_large_screen_only_is_never_kept_by_its_own_name(self):
        # grid.css's `:not(.mobile)` exceptions: only a `mobile` class keeps it off the list
        for vw in (800, 1000):
            self.assertTrue(grid.only_hidden("large screen only column", vw), vw)
            self.assertFalse(grid.only_hidden("large screen only mobile column", vw), vw)
        self.assertFalse(grid.only_hidden("large screen only column", 1400))
        self.assertTrue(grid.only_hidden("widescreen only column", 1400))

    def test_a_page_grid_pads_by_device_and_lays_the_columns_inside(self):
        for vw, pad in ((375, 0.0), (800, 28.0), (1000, grid.pct_of("3", 1000 - 32 - 28)),
                        (1440, grid.pct_of("15", 1440 - 32 - 28))):
            gs, (x, _, w, _), placed, _ = self.lay("ui page three column grid", cols(3), vw)
            self.assertEqual((gs.pad_left, gs.pad_right), (pad, pad), vw)
            self.assertEqual(placed[0].x, pad)
            self.assertEqual(placed[0].width, grid.pct_of("33.33333333", w - 2 * pad))

    def test_wide_columns_by_device_override_each_other_in_the_css_order(self):
        cls = "sixteen wide mobile eight wide tablet four wide computer six wide large screen"
        for vw, pct in ((375, "100"), (800, "50"), (1000, "25"), (1440, "37.5")):
            st = grid.column_style("ui grid", "row", f"{cls} column", True, False,
                                   viewport_width=vw)
            self.assertEqual(st.pct, pct, vw)

    def test_the_old_single_viewport_is_the_large_monitor(self):
        # what the existing grid component compares (1401 px): nothing here changes it
        _, _, placed, _ = self.lay("ui stackable three column grid", cols(3), 1401)
        self.assertEqual([c.y for c in placed], [0.0, 0.0, 0.0])

    def test_unported_combinations_are_refused(self):
        for cls in ("ui reversed grid", "ui stackable celled grid", "ui page stackable grid",
                    "ui doubling relaxed four column grid", "ui stackable divided grid"):
            with self.assertRaises(ValueError, msg=cls):
                grid.grid_style(cls)


if __name__ == "__main__":
    unittest.main()
