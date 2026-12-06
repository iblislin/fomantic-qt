# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt._len: CSS lengths as Chromium computes and lays them out."""

import unittest

from fomantic_qt import _len


class LengthTest(unittest.TestCase):
    def test_px_em_rem_and_zero(self):
        self.assertEqual(_len.length("0"), 0.0)
        self.assertEqual(_len.length("12px"), 12.0)
        self.assertEqual(_len.length("2em", 14.0), 28.0)
        self.assertEqual(_len.length("1rem"), 14.0)
        self.assertEqual(_len.length("0.5em", 24.0), 12.0)

    def test_a_layout_length_is_a_layout_unit_but_a_computed_one_is_not(self):
        """Chromium floors a layout length to 1/64 px and reports the float32 product."""
        self.assertEqual(_len.length("1.14285714em", 24.0), 27.421875)
        self.assertAlmostEqual(_len.computed("1.14285714em", 24.0), 27.4286, places=4)
        self.assertEqual(_len.length("0.6em", 14.0), 8.390625)          # 8.4, laid out as 8.390625

    def test_a_whole_number_of_pixels_stays_whole(self):
        self.assertEqual(_len.length("-1.5em", 14.0), -21.0)
        self.assertEqual(_len.length("0.21428571rem"), 3.0)

    def test_box_shorthands(self):
        self.assertEqual(_len.box4("1em"), (14.0,) * 4)
        self.assertEqual(_len.box4("1em 2em"), (14.0, 28.0, 14.0, 28.0))
        self.assertEqual(_len.box4("0 1rem 0"), (0.0, 14.0, 0.0, 14.0))
        self.assertEqual(_len.box4("1px 2px 3px 4px"), (1.0, 2.0, 3.0, 4.0))

    def test_layout_unit_floor(self):
        self.assertEqual(_len.lu(1 / 64), 1 / 64)
        self.assertEqual(_len.lu(0.999 / 64), 0.0)


if __name__ == "__main__":
    unittest.main()
