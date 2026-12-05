# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt._snap: Chromium's pixel snapping of painted boxes."""

import unittest

from PySide6.QtCore import QRectF

from fomantic_qt._snap import snap, snap_edge


class SnapTest(unittest.TestCase):
    def test_edges_round_half_up(self):
        self.assertEqual([snap_edge(v) for v in (0.0, 0.49, 0.5, 1.5, 107.5156, 2.5)],
                         [0, 0, 1, 2, 108, 3])

    def test_a_fractional_item_fills_whole_columns(self):
        # the horizontal menu's first item: x = 1, width 91.515625 -> columns 1..92
        r = snap(QRectF(1.0, 1.0, 91.515625, 40.0))
        self.assertEqual((r.x(), r.y(), r.width(), r.height()), (1.0, 1.0, 93.0 - 1.0, 40.0))

    def test_a_one_pixel_divider_stays_one_pixel_wide(self):
        # `right: 0` of that item: x = 91.515625 + 1 - 1 = 91.5156 -> column 92
        r = snap(QRectF(91.515625, 1.0, 1.0, 40.0))
        self.assertEqual((r.x(), r.width()), (92.0, 1.0))
        r = snap(QRectF(107.5156, 17.0, 1.0, 40.0))
        self.assertEqual((r.x(), r.width()), (108.0, 1.0))

    def test_whole_pixel_rects_are_unchanged(self):
        r = snap(QRectF(3.0, 4.0, 10.0, 20.0))
        self.assertEqual((r.x(), r.y(), r.width(), r.height()), (3.0, 4.0, 10.0, 20.0))


if __name__ == "__main__":
    unittest.main()
