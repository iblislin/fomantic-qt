# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt._box: box painting primitives, checked on rendered pixels."""

import unittest

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter

from fomantic_qt._box import Box, paint_box


def render(box: Box, w=40, h=20) -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    paint_box(p, QRectF(0, 0, w, h), box)
    p.end()
    return img


def px(img, x, y):
    c = img.pixelColor(x, y)
    return (c.red(), c.green(), c.blue())


class BoxPaintTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_per_side_colours_with_a_transparent_side(self):
        # labeled input: the left border is transparent, the others grey
        red, clear = QColor(255, 0, 0), QColor(0, 0, 0, 0)
        box = Box(background=QColor("#ffffff"), color=red, border_width=(1, 1, 1, 1),
                  border_color=red, side_colors=(red, red, red, clear))
        img = render(box)
        self.assertEqual(px(img, 0, 10), (255, 255, 255))   # left: transparent
        self.assertEqual(px(img, 20, 0), (255, 0, 0))       # top
        self.assertEqual(px(img, 39, 10), (255, 0, 0))      # right
        self.assertEqual(px(img, 20, 19), (255, 0, 0))      # bottom

    def test_per_corner_radius(self):
        black = QColor(0, 0, 0)
        box = Box(background=black, color=black, radius=(0.0, 8.0, 8.0, 0.0))
        img = render(box)
        self.assertEqual(px(img, 0, 0), (0, 0, 0))          # square top-left
        self.assertEqual(px(img, 39, 0), (255, 255, 255))   # rounded top-right
        self.assertEqual(px(img, 39, 19), (255, 255, 255))  # rounded bottom-right
        self.assertEqual(px(img, 0, 19), (0, 0, 0))         # square bottom-left
        self.assertEqual(box.css()["borderTopLeftRadius"], "0px")


if __name__ == "__main__":
    unittest.main()
