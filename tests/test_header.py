# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.header: `.ui.header` variants flattened from header.css 2.9.4."""

import unittest

from fomantic_qt import header
from fomantic_qt._css import css_colour as rgba


class HeaderStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_page_headers_take_the_site_sizes(self):
        self.assertEqual([header.resolve(t).font_px for t in header.TAGS],
                         [28.0, 24.0, 18.0, 15.0, 14.0])

    def test_content_sizes_are_em_of_the_context(self):
        self.assertEqual(header.resolve(size="huge").font_px, 28.0)
        self.assertEqual(header.resolve(size="tiny").font_px, 14.0)
        self.assertEqual(header.resolve(size="huge", context_px=10).font_px, 20.0)
        self.assertAlmostEqual(header.resolve(size="massive").font_px, 32.0, places=4)

    def test_first_child_margins_and_line_height(self):
        s = header.resolve("h1")
        self.assertAlmostEqual(s.margin_top, -4.0, places=4)
        self.assertEqual(s.margin_bottom, 0.0)
        self.assertEqual(s.line_height, 36.0)
        # a fractional line height is kept to 1/64 px for layout, whole for `line-height`
        h3 = header.resolve("h3")
        self.assertEqual(h3.line_height, 23.140625)
        self.assertAlmostEqual(h3.line_height_css, 23.1428572, places=5)

    def test_dividing_adds_padding_and_a_bottom_rule_only(self):
        b = header.resolve("h3", dividing=True).box
        self.assertEqual(b.padding, (0.0, 0.0, 3.0, 0.0))
        self.assertEqual(b.border_width, (0.0, 0.0, 1.0, 0.0))
        self.assertEqual(rgba(b.border_colors[2]), "rgba(34, 36, 38, 0.15)")
        # `border: none` leaves the other sides at currentColor
        self.assertEqual(rgba(b.border_colors[0]), "rgba(0, 0, 0, 0.87)")

    def test_standalone_sub_header_is_small_bold_uppercase(self):
        s = header.resolve(sub=True)
        self.assertAlmostEqual(s.font_px, 12.0, places=4)
        self.assertEqual((s.text_transform, s.box.font_weight), ("uppercase", 700))
        self.assertEqual(s.margin_bottom, 2.0)

    def test_disabled_dims_the_whole_header(self):
        self.assertEqual(header.resolve(disabled=True).box.opacity, 0.45)

    def test_unknown_variants_are_refused(self):
        with self.assertRaises(ValueError):
            header.resolve("h6")
        with self.assertRaises(ValueError):
            header.resolve(size="gigantic")


class HeaderLayoutTest(unittest.TestCase):
    """Numbers measured in Chromium on the pinned reference (header.css + icon.css)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_plain_header_is_one_line_tall(self):
        lay = header.layout(header.resolve("h1"), 368.0, "Header", None, None)
        self.assertEqual((lay.width, lay.height), (368.0, 36.0))

    def test_dividing_header_adds_padding_and_rule(self):
        lay = header.layout(header.resolve("h1", dividing=True), 368.0, "Header", None, None)
        self.assertEqual(lay.height, 40.0)

    def test_icon_header_is_a_two_cell_table(self):
        s = header.resolve("h2")
        lay = header.layout(s, 368.0, "Account Settings", "settings", "Manage your preferences")
        # the gear glyph's 1.25em advance (45 px at 36 px) beats the 1.18em width token
        self.assertEqual((lay.icon.width(), lay.content.x(), lay.height), (45.0, 45.0, 50.0625))
        self.assertEqual((lay.sub.x(), lay.sub.y(), lay.sub.width()), (55.5, 30.859375, 185.0))
        # the icon is taller than the one text line, so the row is the icon's
        tall = header.layout(s, 368.0, "Account Settings", "settings", None)
        self.assertEqual(tall.height, 36.0)
        self.assertAlmostEqual(tall.text.y(), (36.0 - 30.859375) / 2)

    def test_glyph_narrower_than_the_width_token_keeps_the_token(self):
        s = header.resolve("h2")
        lay = header.layout(s, 368.0, "x", "folder", None)
        # the folder glyph's 1.0em advance (36 px) is narrower: 1.18 x 36 = 42.48,
        # floored to 1/64 px, wins
        self.assertEqual(lay.icon.width(), 42.46875)

    def test_sub_header_needs_an_icon_header(self):
        with self.assertRaises(ValueError):
            header.Header("x", tag="h2", sub_text="y")


CJK = "還沒有任何逐字稿"


def ink(widget) -> int:
    """How much dark the widget paints on white: the sum of 255 - red over its pixels."""
    from PySide6.QtGui import QColor, QImage
    widget.resize(widget.sizeHint())
    img = QImage(widget.size(), QImage.Format.Format_ARGB32)
    img.fill(QColor("white"))
    widget.render(img)
    return sum(255 - img.pixelColor(x, y).red()
               for y in range(img.height()) for x in range(img.width()))


class BoldCjkTest(unittest.TestCase):
    """A bold header's CJK text is painted bold.

    The system's CJK fallback font may have no Bold face, and Qt then synthesises one, but only
    for text drawn at a size it rasterises as glyphs. ``_box.draw_text`` draws a fractional size
    at 1000 px and scales it down, so a header whose size came out of an em token as 18.00000006
    was painted regular weight (a Latin header was bold: Lato has a Bold face)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def regular(self):
        from unittest import mock
        original = header.resolve

        def resolve(*args, **kwargs):
            s = original(*args, **kwargs)
            s.box.font_weight = 400
            return s
        return mock.patch.object(header, "resolve", resolve)

    def assert_bolder(self, make):
        widget = make()
        bold = ink(widget)
        widget.deleteLater()
        with self.regular():
            plain_widget = make()
            plain = ink(plain_widget)
            plain_widget.deleteLater()
        self.assertGreater(bold, 1.3 * plain, (bold, plain))

    def test_a_header_with_no_tag_is_bold(self):
        # `.ui.header` alone is 1.28571429em: 18.00000006 px
        self.assert_bolder(lambda: header.Header(CJK, width=None))

    def test_the_sizes_are_bold(self):
        for size in header.SIZES:
            with self.subTest(size=size):
                self.assert_bolder(lambda: header.Header(CJK, size=size, width=None))

    def test_a_page_header_is_bold(self):
        self.assert_bolder(lambda: header.Header(CJK, tag="h3", width=None))

    def test_an_icon_header_is_bold(self):
        self.assert_bolder(lambda: header.IconHeader(CJK))

    def test_the_sizes_are_whole_pixels(self):
        for size in header.SIZES:
            self.assertEqual(header.resolve(size=size).font_px,
                             round(header.resolve(size=size).font_px))
        self.assertEqual(header.resolve().font_px, 18.0)


if __name__ == "__main__":
    unittest.main()
