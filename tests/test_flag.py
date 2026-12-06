# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.flag: `i.flag` drawn with the bundled Noto Color Emoji flag bitmaps."""

import re
import struct
import unittest

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QRegion
from PySide6.QtWidgets import QWidget

from fomantic_qt import flag
from fomantic_qt._noto_names import FLAG_CLASSES, FLAG_CODES, twemoji_flag_file
from harness import paths


def drawn(widget) -> QImage:
    """The widget on a clear image (no window background)."""
    img = QImage(widget.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    widget.render(img, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    return img


def count(img: QImage, test) -> int:
    return sum(1 for y in range(img.height()) for x in range(img.width())
               if img.pixelColor(x, y).alpha() > 200 and test(img.pixelColor(x, y)))


class FlagCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()


class FlagNamesTest(FlagCase):
    def test_every_class_list_selects_the_flag_fomantic_css_names(self):
        css = (paths.FOMANTIC / "dist" / "components" / "flag.css").read_text()
        for name, code in FLAG_CLASSES.items():
            with self.subTest(name=name):
                selector = "i.flag." + name.replace(" ", ".") + "::before"
                m = re.search(re.escape(selector) + r'(?:,[^{]*)?\s*\{\s*background-image:\s*url\('
                              r'"[^"]*/([0-9a-f-]+)\.svg"\)', css)
                self.assertIsNotNone(m, f"flag.css has no rule for {selector}")
                self.assertEqual(m.group(1), twemoji_flag_file(code))

    def test_twemoji_file_stem_is_the_pair_of_regional_indicators(self):
        self.assertEqual(twemoji_flag_file("tw"), "1f1f9-1f1fc")
        self.assertEqual(twemoji_flag_file("us"), "1f1fa-1f1f8")

    def test_aliases_are_the_codes_bundled(self):
        self.assertEqual(set(FLAG_CLASSES.values()), set(FLAG_CODES))
        self.assertEqual(flag.flag_code("united kingdom"), "gb")
        self.assertEqual(flag.flag_code("uk"), "gb")

    def test_unknown_flag_and_size_are_errors(self):
        with self.assertRaises(ValueError):
            flag.Flag("atlantis")
        with self.assertRaises(ValueError):
            flag.resolve("mini")


class FlagBitmapsTest(FlagCase):
    def test_every_code_has_an_unmodified_png_of_the_strike_size(self):
        for code in FLAG_CODES:
            with self.subTest(code=code):
                data = (flag.FLAG_DIR / f"{code}.png").read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", data[16:24]), (136, 128))

    def test_no_stray_files_beside_the_bitmaps_and_the_two_licences(self):
        names = {p.name for p in flag.FLAG_DIR.iterdir()}
        self.assertEqual(names, {f"{c}.png" for c in FLAG_CODES}
                         | {"LICENSE_NotoColorEmoji.txt", "LICENSE_region-flags.txt"})


class FlagBoxTest(FlagCase):
    def test_element_and_before_box_by_size(self):
        # measured in the reference browser: size -> (font px, width, height)
        want = {None: (14, 21, 17), "small": (21, 35, 25), "medium": (42, 70, 50),
                "large": (84, 140, 101), "big": (105, 175, 126), "huge": (126, 203, 151),
                "massive": (168, 273, 202)}
        for size, (fs, w, h) in want.items():
            with self.subTest(size=size):
                s = flag.resolve(size)
                self.assertEqual((s.font_px, s.width, s.height), (fs, w, h))
                self.assertEqual((s.glyph_width, s.glyph_height), (w, fs))
                self.assertEqual(s.vertical_align, "baseline" if size is None else "middle")

    def test_a_flag_has_no_disabled_or_loading_form(self):
        w = flag.Flag("tw")
        self.assertEqual((w.state(), w.animations(), w.transform_css()), ("default", [], "none"))
        self.assertEqual(w.sizeHint().width(), 21)


class FlagPaintTest(FlagCase):
    def test_a_flag_keeps_its_own_colours_whatever_the_text_colour(self):
        w = flag.Flag("tw", size="massive")
        w.resize(w.sizeHint())
        img = drawn(w)
        red = count(img, lambda c: c.red() > 180 and c.green() < 60 and c.blue() < 60)
        blue = count(img, lambda c: c.blue() > 100 and c.red() < 60)
        white = count(img, lambda c: min(c.red(), c.green(), c.blue()) > 220)
        self.assertGreater(red, 3000)     # the field
        self.assertGreater(blue, 800)     # the canton
        self.assertGreater(white, 100)    # the sun

    def test_the_flag_is_centred_in_the_before_box_and_fits_its_height(self):
        w = flag.Flag("jp", size="large")
        w.resize(w.sizeHint())
        img = drawn(w)
        xs = [x for y in range(img.height()) for x in range(img.width())
              if img.pixelColor(x, y).alpha() > 128]
        ys = [y for y in range(img.height()) for x in range(img.width())
              if img.pixelColor(x, y).alpha() > 128]
        box = w.glyph_rect()
        self.assertGreaterEqual(min(ys), box.top() - 1)
        self.assertLessEqual(max(ys), box.bottom() + 1)
        self.assertAlmostEqual((min(xs) + max(xs)) / 2, box.center().x(), delta=2)
        self.assertAlmostEqual((min(ys) + max(ys)) / 2, box.center().y(), delta=2)
        # a 136 x 128 bitmap (with a transparent margin round the waved flag) fitted into the
        # 84 px line height: the flag itself is a little narrower than the box
        self.assertTrue(70 <= max(xs) - min(xs) + 1 <= 85, (min(xs), max(xs)))
        self.assertTrue(50 <= max(ys) - min(ys) + 1 <= 85, (min(ys), max(ys)))

    def test_different_flags_paint_different_pictures(self):
        def mean(code):
            w = flag.Flag(code, size="big")
            w.resize(w.sizeHint())
            img = drawn(w)
            px = [img.pixelColor(x, y) for y in range(img.height()) for x in range(img.width())
                  if img.pixelColor(x, y).alpha() > 200]
            return tuple(round(sum(getattr(c, ch)() for c in px) / len(px))
                         for ch in ("red", "green", "blue"))
        means = {code: mean(code) for code in FLAG_CODES}
        self.assertEqual(len(set(means.values())), len(FLAG_CODES), means)


if __name__ == "__main__":
    unittest.main()
