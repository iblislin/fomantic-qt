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

    def test_top_attached(self):
        # `.ui.attached.segment:not(.basic) { border: 1px solid @solidBorderColor }`,
        # `.ui.segment[class*="top attached"] { border-radius: r r 0 0 }`
        b = segment.resolve(attached="top").box
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 1.0))
        self.assertEqual({rgba(c) for c in b.border_colors}, {"rgba(212, 212, 213, 1)"})
        self.assertEqual(b.radius, (4.0, 4.0, 0.0, 0.0))
        self.assertEqual(b.shadows, [])         # `.ui.attached.segment { box-shadow: none }`
        self.assertEqual(b.padding, (14.0, 14.0, 14.0, 14.0))

    def test_bottom_attached(self):
        b = segment.resolve(attached="bottom").box
        self.assertEqual(b.radius, (0.0, 0.0, 4.0, 4.0))
        self.assertEqual([sh.css() for sh in b.shadows],
                         ["0px 2px 1px -1px rgba(34, 36, 38, 0.15)"])    # @bottomShadow

    def test_a_segment_after_an_attached_element_drops_its_top_border(self):
        # `.ui.attached + .ui.attached.segment:not(.top) { border-top: none }`
        b = segment.resolve(attached="bottom", follows_attached=True).box
        self.assertEqual(b.border_width, (0.0, 1.0, 1.0, 1.0))
        # a top attached segment is the `:not(.top)` exception
        top = segment.resolve(attached="top", follows_attached=True).box
        self.assertEqual(top.border_width, (1.0, 1.0, 1.0, 1.0))

    def test_attached_overhangs_its_container_by_a_border(self):
        # `margin: 0 -1px; width: calc(100% + 2px)`
        self.assertEqual(segment.resolve(attached="top").overhang, 1.0)
        self.assertEqual(segment.resolve().overhang, 0.0)

    def test_attached_is_the_default_variant_only(self):
        with self.assertRaises(ValueError):
            segment.resolve("raised", attached="top")
        with self.assertRaises(ValueError):
            segment.resolve(attached="left")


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

    def test_attached_box_overhangs_the_widget_rect_less_than_a_plain_one(self):
        w = segment.Segment(attached="top", width=None)
        w.resize(400, 120)
        self.assertEqual(w.margins, (18.0, 17.0, 18.0, 17.0))
        self.assertEqual(w.box_rect().width(), 366.0)     # 400 - 2 * 17: the container + 2 px
        plain = segment.Segment(width=None)
        plain.resize(400, 120)
        self.assertEqual(plain.box_rect().width(), 364.0)

    def test_a_segment_holds_a_child_layout(self):
        from PySide6.QtCore import QRect
        from PySide6.QtWidgets import QWidget
        w = segment.Segment(attached="bottom", width=300)
        child = QWidget()
        child.setFixedHeight(30)
        w.content_layout.addWidget(child)
        # outset 18 + border 1 + padding 14 above and below the 30 px child
        self.assertEqual(w.sizeHint().height(), 18 + 1 + 14 + 30 + 14 + 1 + 18)
        self.assertEqual(w.sizeHint().width(), 300 + 2 * 17)
        w.resize(w.sizeHint())
        w.layout().activate()
        # x: outset 17 (attached) + border 1 + padding 14; width: 300 less both
        self.assertEqual(child.geometry(), QRect(32, 33, 300 - 2 - 28, 30))

    def test_the_child_layout_follows_the_borders_of_a_vertical_segment(self):
        from PySide6.QtCore import QRect
        from PySide6.QtWidgets import QWidget
        w = segment.Segment(variant="vertical", width=300, first=False)
        child = QWidget()
        child.setFixedHeight(10)
        w.content_layout.addWidget(child)
        w.resize(w.sizeHint())
        w.layout().activate()
        # a later vertical segment has a 1 px top border and no horizontal padding
        self.assertEqual(child.geometry(), QRect(18, 18 + 1 + 14, 300, 10))

    def test_text_segments_keep_their_size(self):
        w = segment.Segment("Segment", width=300)
        self.assertEqual(w.sizeHint().height(), 50 + 36)


if __name__ == "__main__":
    unittest.main()
