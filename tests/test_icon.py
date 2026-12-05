# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.icon: Fomantic icon names drawn with Phosphor glyphs."""

import unittest

from PySide6.QtGui import QColor

from fomantic_qt import icon


class IconTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_weight_by_physical_size(self):
        self.assertEqual(icon.weight_for(14), "regular")
        self.assertEqual(icon.weight_for(23.9), "regular")
        self.assertEqual(icon.weight_for(24), "thin")
        self.assertEqual(icon.weight_for(12, device_pixel_ratio=2), "thin")

    def test_files_exist_for_every_mapped_name_and_weight(self):
        for name in icon.PHOSPHOR:
            for weight in ("regular", "thin"):
                with self.subTest(name=name, weight=weight):
                    self.assertTrue(icon.svg_path(name, weight).is_file())

    def test_unknown_name(self):
        with self.assertRaises(KeyError):
            icon.svg_path("no-such-icon", "regular")

    def test_render_uses_the_colour_and_leaves_the_rest_clear(self):
        img = icon.render("search", 14, QColor(255, 0, 0))
        self.assertEqual((img.width(), img.height()), (14, 14))
        alphas = [img.pixelColor(x, y).alpha() for x in range(14) for y in range(14)]
        self.assertGreater(max(alphas), 200)       # some glyph pixels are solid
        self.assertEqual(min(alphas), 0)           # and some are clear
        # strokes are under 1 px wide at 14 px, so few pixels are fully opaque:
        # check the hue of every clearly covered pixel
        inked = [img.pixelColor(x, y) for x in range(14) for y in range(14)
                 if img.pixelColor(x, y).alpha() > 100]
        self.assertTrue(inked)
        for c in inked:
            self.assertGreaterEqual(c.red(), 250)
            self.assertLessEqual(max(c.green(), c.blue()), 5)


if __name__ == "__main__":
    unittest.main()
