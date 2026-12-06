# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.divider: `.ui.divider` variants flattened from divider.css 2.9.4."""

import base64
import re
import unittest

from fomantic_qt import divider
from fomantic_qt._css import css_colour as rgba
from harness import paths


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class LineImageTest(unittest.TestCase):
    def test_bundled_image_equals_the_dist_css_data_uri(self):
        css = (paths.FOMANTIC / "dist" / "components" / "divider.css").read_text()
        uris = set(re.findall(r'url\("data:image/png;base64,([^"]+)"\)', css))
        self.assertEqual(len(uris), 1, "divider.css no longer embeds exactly one line image")
        self.assertEqual(divider.LINE_IMAGE.read_bytes(), base64.b64decode(uris.pop()))

    def test_css_text_is_the_computed_background_image_form(self):
        css = divider.line_image_css()
        self.assertTrue(css.startswith('url("data:image/png;base64,iVBORw0KGgo'))
        self.assertTrue(css.endswith('")'))


class DividerStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_plain_is_two_rules_around_nothing(self):
        s = divider.resolve("plain")
        b = s.box
        self.assertEqual(b.border_width, (1.0, 0.0, 1.0, 0.0))
        self.assertEqual(rgba(b.border_colors[0]), "rgba(34, 36, 38, 0.15)")
        self.assertEqual(rgba(b.border_colors[2]), "rgba(255, 255, 255, 0.1)")
        self.assertEqual((s.margin_top, s.margin_bottom), (14.0, 14.0))
        self.assertAlmostEqual(s.letter_spacing, 0.7)
        self.assertEqual(divider.layout(s, "plain", 368, 60, "").height, 2.0)

    def test_hidden_keeps_the_space_and_paints_nothing(self):
        s = divider.resolve("hidden")
        self.assertEqual(s.box.border_width, (1.0, 0.0, 1.0, 0.0))
        self.assertEqual({c.alpha() for c in s.box.border_colors}, {0})
        self.assertEqual(s.margin_top, 14.0)

    def test_section_doubles_the_margins(self):
        s = divider.resolve("section")
        self.assertEqual((s.margin_top, s.margin_bottom), (28.0, 28.0))

    def test_horizontal_cells_share_what_the_text_leaves(self):
        s = divider.resolve("horizontal")
        lay = divider.layout(s, "horizontal", 368, 60, "Or")
        self.assertEqual((s.display, lay.height, s.box.border_width), ("table", 14.0,
                                                                        (0.0,) * 4))
        self.assertAlmostEqual(lay.text.width(), 21.40625, places=2)  # "OR" + 2 x 0.7 px
        self.assertAlmostEqual(lay.before.width(), (368 - lay.text.width()) / 2)
        self.assertAlmostEqual(lay.after.x(), lay.before.width() + lay.text.width())

    def test_vertical_lines_sit_above_and_below_the_text(self):
        s = divider.resolve("vertical")
        lay = divider.layout(s, "vertical", 368, 60, "Or")
        self.assertEqual((lay.before.y(), lay.before.height(), lay.before.width()), (0.0, 16.0, 2.0))
        self.assertEqual((lay.after.y(), lay.after.height()), (44.0, 16.0))
        self.assertEqual((lay.text.y(), lay.text.height()), (30.0, 30.0))
        # the layer is rasterised on whole pixels of its own origin: 10.703 rounds to 11
        self.assertAlmostEqual(lay.before.x() - lay.text.x(), 11.0)
        self.assertEqual(s.line_height, 0.0)

    def test_unknown_variant_is_refused(self):
        with self.assertRaises(ValueError):
            divider.resolve("dotted")


if __name__ == "__main__":
    unittest.main()
