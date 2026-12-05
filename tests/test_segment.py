# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.segment: `.ui.segment` variants flattened from segment.css 2.9.4."""

import unittest

from fomantic_qt import segment
from fomantic_qt._css import css_colour as rgba


class SegmentStyleTest(unittest.TestCase):
    def test_default(self):
        s = segment.resolve()
        b = s.box
        self.assertEqual(rgba(b.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(b.color), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(b.padding, (14.0, 14.0, 14.0, 14.0))
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 1.0))
        self.assertEqual([rgba(c) for c in b.border_colors],
                         ["rgba(34, 36, 38, 0.15)"] * 4)
        self.assertEqual(round(b.radius, 3), 4.0)
        self.assertEqual([sh.css() for sh in b.shadows],
                         ["0px 1px 2px 0px rgba(34, 36, 38, 0.15)"])
        self.assertIsNone(s.page)

    def test_raised_shadows(self):
        self.assertEqual([sh.css() for sh in segment.resolve("raised").box.shadows],
                         ["0px 2px 4px 0px rgba(34, 36, 38, 0.12)",
                          "0px 2px 10px 0px rgba(34, 36, 38, 0.15)"])

    def test_basic_is_bare(self):
        b = segment.resolve("basic").box
        self.assertEqual(b.background.alpha(), 0)
        self.assertEqual(b.shadows, [])
        self.assertEqual(b.border_width, (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(b.radius, 0.0)
        # `border: none` leaves the colour at currentColor
        self.assertEqual({rgba(c) for c in b.border_colors}, {"rgba(0, 0, 0, 0.87)"})

    def test_padded(self):
        self.assertEqual(segment.resolve("padded").box.padding, (21.0, 21.0, 21.0, 21.0))

    def test_stacked_adds_bottom_padding_and_a_page(self):
        s = segment.resolve("stacked")
        self.assertAlmostEqual(s.box.padding[2], 19.6, places=4)
        self.assertEqual(s.page.height, 6.0)
        self.assertEqual(s.page.offset, 3.0)  # bottom: -3px
        self.assertEqual(rgba(s.page.background), "rgba(0, 0, 0, 0.03)")
        self.assertEqual(rgba(s.page.border_color), "rgba(34, 36, 38, 0.15)")

    def test_vertical_first_child_has_no_border(self):
        b = segment.resolve("vertical", first=True).box
        self.assertEqual(b.padding, (14.0, 0.0, 14.0, 0.0))
        self.assertEqual(b.border_width, (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(b.background.alpha(), 0)
        self.assertEqual(b.shadows, [])

    def test_vertical_later_child_has_a_top_border(self):
        b = segment.resolve("vertical", first=False).box
        self.assertEqual(b.border_width, (1.0, 0.0, 0.0, 0.0))
        self.assertEqual(rgba(b.border_colors[0]), "rgba(34, 36, 38, 0.15)")
        self.assertEqual(rgba(b.border_colors[1]), "rgba(0, 0, 0, 0.87)")

    def test_unknown_variant(self):
        with self.assertRaises(ValueError):
            segment.resolve("piled")


class SegmentWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_height_is_padding_line_and_borders(self):
        w = segment.Segment("Segment")
        self.assertEqual(w.box_height(), 50.0)  # 1 + 14 + 20 + 14 + 1
        w2 = segment.Segment("Segment", "stacked")
        self.assertAlmostEqual(w2.box_height(), 55.6, places=3)


if __name__ == "__main__":
    unittest.main()
