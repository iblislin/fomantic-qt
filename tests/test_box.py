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

    def test_a_box_without_a_size_does_not_raise(self):
        """A paintEvent can run before a layout gave the widget a size. The margins then make the
        box negative, and an override of Qt must not raise."""
        from fomantic_qt._box import Shadow, inset_shadow, inset_shadow_full, outer_shadow
        black = QColor(0, 0, 0, 120)
        sizes = [(w, h) for w in (-300, -1, 0, 20) for h in (-300, -1, 0, 20)
                 if min(w, h) <= 0]
        for values in ((0, 2, 10, 0), (0, 0, 0, 1), (0, 0, 4, -3)):
            outer, inset = Shadow(*values, black), Shadow(*values, black, inset=True)
            for w, h in sizes:
                with self.subTest(shadow=outer.css(), size=(w, h)):
                    self.assertEqual(outer_shadow(w, h, 4.0, outer)[0].isNull(), min(w, h) < 0)
                    self.assertTrue(inset_shadow(w, h, 4.0, inset).isNull())
                    self.assertTrue(inset_shadow_full(w, h, 4.0, inset).isNull())
                    for less in (0.0, 0.4):         # 0.4 px and less is 0 px when it is rounded
                        img = QImage(40, 40, QImage.Format.Format_ARGB32_Premultiplied)
                        img.fill(0)
                        p = QPainter(img)
                        paint_box(p, QRectF(10, 10, w + less, h + less),
                                  Box(background=black, color=black, border_width=(1, 0, 2, 1),
                                      border_color=black, radius=4.0, shadows=[outer, inset]))
                        p.end()


class DrawTextTest(unittest.TestCase):
    """draw_text paints a fractional CSS size at that size (Qt's own drawText rounds it to a
    whole pixel), and a whole size exactly as drawText does."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    @staticmethod
    def ink(px_size, exact=True, scale=4):
        import numpy as np
        from PySide6.QtCore import QPointF

        from fomantic_qt._box import draw_text, font
        img = QImage(80 * scale, 30 * scale, QImage.Format.Format_RGB32)
        img.fill(QColor("#ffffff"))
        img.setDevicePixelRatio(scale)
        p = QPainter(img)
        p.setFont(font(px_size, 400))
        p.setPen(QColor("#000000"))
        if exact:
            draw_text(p, QPointF(2, 20), "Text")
        else:
            p.drawText(QPointF(2, 20), "Text")
        p.end()
        g = img.convertToFormat(QImage.Format.Format_Grayscale8)
        a = np.frombuffer(bytes(g.constBits()), np.uint8).reshape(
            g.height(), g.bytesPerLine())[:, :g.width()].astype(int)
        return int((255 - a).sum())

    def test_qt_rounds_a_fractional_size(self):      # the defect draw_text exists for
        self.assertEqual(self.ink(5.6, exact=False), self.ink(6.0, exact=False))

    def test_a_fractional_size_lies_between_its_neighbours(self):
        lo, mid, hi = self.ink(5.0), self.ink(5.6), self.ink(6.0)
        self.assertLess(lo, mid)
        self.assertLess(mid, hi)
        # ink grows with the square of the size: 5.6 px is about 0.6 of the way from 5 to 6
        self.assertAlmostEqual((mid - lo) / (hi - lo), (5.6**2 - 25) / (36 - 25), delta=0.08)

    def test_a_whole_size_is_drawn_by_qt_unchanged(self):
        self.assertEqual(self.ink(14.0), self.ink(14.0, exact=False))

    def test_font_px_reads_back_both_spellings(self):
        from fomantic_qt._box import font, font_px
        self.assertEqual(font_px(font(14.0, 400)), 14.0)
        self.assertAlmostEqual(font_px(font(10.5, 400)), 10.5)


if __name__ == "__main__":
    unittest.main()
