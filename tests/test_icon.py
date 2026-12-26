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

    def test_weight_by_css_size(self):
        self.assertEqual(icon.weight_for(14), "regular")
        self.assertEqual(icon.weight_for(23.9), "regular")
        self.assertEqual(icon.weight_for(24), "thin")
        self.assertEqual(icon.weight_for(12, device_pixel_ratio=2), "regular")      # (#101)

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


class IconElementTest(unittest.TestCase):
    """`i.icon`: icon.css's cascade flattened (fomantic_qt.icon.resolve)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_default_box_is_the_layout_unit_floor_of_1_18em(self):
        s = icon.resolve()
        self.assertEqual((s.width, s.height), (16.515625, 14.0))   # 16.52 floored to 1/64
        self.assertEqual(s.margin_right, 3.5)

    def test_sizes_scale_the_font_and_the_box(self):
        self.assertAlmostEqual(icon.resolve(size="mini").box.font_px, 5.6)
        s = icon.resolve(size="big")
        self.assertEqual((s.box.font_px, s.height), (28.0, 28.0))
        self.assertEqual(icon.resolve(size="massive").box.font_px, 112.0)

    def test_circular_is_a_square_with_a_ring_and_padding(self):
        s = icon.resolve(shape="circular")
        self.assertEqual((s.width, s.height), (28.0, 28.0))
        self.assertEqual(s.box.padding, (7.0, 0.0, 7.0, 0.0))
        self.assertEqual(s.box.radius, 7000.0)
        self.assertEqual([sh.css() for sh in s.box.shadows],
                         ["inset 0px 0px 0px 1.4px rgba(0, 0, 0, 0.1)"])

    def test_inverted_circular_drops_the_ring_for_a_dark_disc(self):
        b = icon.resolve(shape="circular", inverted=True).box
        self.assertEqual(b.shadows, [])
        self.assertEqual((b.background.name(), b.color.name()), ("#1b1c1d", "#ffffff"))

    def test_link_opacity_and_disabled(self):
        self.assertEqual(icon.resolve(link=True).box.opacity, 0.8)
        self.assertEqual(icon.resolve(link=True, state="hover").box.opacity, 1.0)
        self.assertEqual(icon.resolve(link=True, disabled=True).box.opacity, 0.45)

    def test_unported_variants_are_refused(self):
        with self.assertRaises(ValueError):
            icon.resolve(size="gigantic")
        with self.assertRaises(ValueError):
            icon.resolve(inverted=True, colour_name="red")

    def test_glyph_matrix_never_prints_negative_zero(self):
        self.assertEqual(icon.glyph_matrix(0), "matrix(1, 0, 0, 1, 0, 0)")
        self.assertEqual(icon.glyph_matrix(90), "matrix(0, 1, -1, 0, 0, 0)")
        self.assertEqual(icon.glyph_matrix(180), "matrix(-1, 0, 0, -1, 0, 0)")

    def test_loading_widget_rotates_with_its_animation(self):
        w = icon.Icon("notched circle", loading=True)
        self.assertEqual(w.transform_css(), "matrix(1, 0, 0, 1, 0, 0)")
        w._spin.pause()
        w._spin.setCurrentTime(500)                   # a quarter of 2 s
        self.assertEqual(w.transform_css(), "matrix(0, 1, -1, 0, 0, 0)")
        self.assertEqual(icon.Icon("search").transform_css(), "none")

    def test_every_gallery_name_has_a_phosphor_glyph(self):
        for name in ("search", "settings", "notched circle", "folder", "file"):
            self.assertTrue(icon.svg_path(name, "regular").is_file())

    def test_mail_and_lock_are_phosphor_envelope_and_lock(self):
        self.assertEqual(icon.PHOSPHOR["mail"], "envelope")
        self.assertEqual(icon.PHOSPHOR["lock"], "lock")
        for name, base in (("mail", "envelope"), ("lock", "lock")):
            for weight, file in (("regular", f"{base}.svg"), ("thin", f"{base}-thin.svg")):
                with self.subTest(name=name, weight=weight):
                    path = icon.svg_path(name, weight)
                    self.assertEqual(path.name, file)
                    self.assertTrue(path.is_file())
                    self.assertIn(b"<svg", path.read_bytes())

    def test_mail_and_lock_advances_are_the_measured_font_awesome_widths(self):
        # measured in Chromium at 1000 px, the same way as every other entry
        self.assertEqual(icon.ADVANCE_EM["mail"], 1.0)
        self.assertEqual(icon.ADVANCE_EM["lock"], 0.875)


if __name__ == "__main__":
    unittest.main()
