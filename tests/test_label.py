# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.label: Fomantic's `.ui.label` cascade, flattened (label.css 2.9.4)."""

import unittest

from fomantic_qt import label
from fomantic_qt._css import css_colour


def rgba(c):
    return css_colour(c)


class LabelStyleTest(unittest.TestCase):
    def test_default(self):
        s = label.resolve()
        b = s.box
        self.assertEqual(rgba(b.background), "rgba(232, 232, 232, 1)")
        self.assertEqual(rgba(b.color), "rgba(0, 0, 0, 0.6)")
        self.assertEqual(b.font_px, 12.0)
        self.assertEqual(b.font_weight, 700)
        self.assertAlmostEqual(b.padding[0], 0.5833 * 12, places=4)
        self.assertAlmostEqual(b.padding[1], 0.833 * 12, places=4)
        self.assertEqual(b.border_width, (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(round(b.radius, 3), 4.0)
        self.assertIsNone(s.arrow)
        self.assertEqual(s.margins, (0.0, 0.0, 0.0, 0.0))

    def test_basic_has_border_and_shrinks_padding(self):
        b = label.resolve(basic=True).box
        self.assertEqual(rgba(b.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(b.color), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 1.0))
        self.assertEqual(rgba(b.border_color), "rgba(34, 36, 38, 0.15)")
        self.assertAlmostEqual(b.padding[0], 0.5833 * 12 - 1, places=4)
        self.assertAlmostEqual(b.padding[3], 0.833 * 12 - 1, places=4)

    def test_colour(self):
        b = label.resolve(colour="red").box
        self.assertEqual(rgba(b.background), "rgba(219, 40, 40, 1)")
        self.assertEqual(rgba(b.color), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(b.border_color), "rgba(219, 40, 40, 1)")

    def test_basic_colour(self):
        b = label.resolve(colour="red", basic=True).box
        self.assertEqual(rgba(b.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(b.color), "rgba(219, 40, 40, 1)")
        self.assertEqual(rgba(b.border_color), "rgba(219, 40, 40, 1)")
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 1.0))

    def test_every_colour_known(self):
        for c in label.COLOURS:
            with self.subTest(colour=c):
                self.assertEqual(rgba(label.resolve(colour=c).box.background),
                                 rgba(label.colour(label.TOKENS[c])))
        with self.assertRaises(ValueError):
            label.resolve(colour="mauve")

    def test_sizes_scale_font_and_em_padding(self):
        expected = {"mini": 9, "tiny": 10, "small": 11, "medium": 12, "large": 14,
                    "big": 18, "huge": 20, "massive": 24}
        for size, font_px in expected.items():
            with self.subTest(size=size):
                b = label.resolve(size=size).box
                self.assertAlmostEqual(b.font_px, font_px, places=3)
                self.assertAlmostEqual(b.padding[1], 0.833 * font_px, places=3)

    def test_pointing_above(self):
        s = label.resolve(pointing="above")
        self.assertAlmostEqual(s.margins[0], 12.0, places=3)  # margin-top 1em
        a = s.arrow
        self.assertEqual(a.direction, "above")
        self.assertAlmostEqual(a.size, 0.6666 * 12, places=4)
        self.assertEqual(a.border_width, (1.0, 0.0, 0.0, 1.0))
        self.assertEqual(rgba(a.background), rgba(s.box.background))
        self.assertEqual(rgba(a.border_color), "rgba(0, 0, 0, 0)")  # inherits transparent

    def test_pointing_directions(self):
        cases = {"below": ((0, 0, 12, 0), (0.0, 1.0, 1.0, 0.0)),
                 "left": ((0, 0, 0, 7.9992), (0.0, 0.0, 1.0, 1.0)),
                 "right": ((0, 7.9992, 0, 0), (1.0, 1.0, 0.0, 0.0))}
        for d, (margins, borders) in cases.items():
            with self.subTest(direction=d):
                s = label.resolve(pointing=d)
                for got, want in zip(s.margins, margins):
                    self.assertAlmostEqual(got, want, places=3)
                self.assertEqual(s.arrow.border_width, borders)

    def test_basic_pointing_arrow_takes_the_border(self):
        a = label.resolve(basic=True, pointing="above").arrow
        self.assertEqual(rgba(a.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(a.border_color), "rgba(34, 36, 38, 0.15)")

    def test_link_hover(self):
        b = label.resolve(link=True, state="hover").box
        self.assertEqual(rgba(b.background), "rgba(224, 224, 224, 1)")
        self.assertEqual(rgba(b.color), "rgba(0, 0, 0, 0.8)")
        # a non-link label has no hover style
        self.assertEqual(rgba(label.resolve(state="hover").box.background),
                         "rgba(232, 232, 232, 1)")

    def test_transitions_declared_from_tokens(self):
        self.assertEqual([t["property"] for t in label.TRANSITIONS], ["background"])


class LabelWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_size_includes_padding_text_and_margins(self):
        w = label.Label("Label", pointing="above")
        w.resize(w.sizeHint())
        box = w.box_rect()
        self.assertEqual(box.y(), 12.0)
        self.assertEqual(box.height(), 26.0)  # 2 x 6.9996 + 12 (line-height 1)
        self.assertGreater(box.width(), 2 * 9.996)

    def test_hover_only_on_link(self):
        from harness import qt_driver
        plain, link = label.Label("x"), label.Label("x", link=True)
        for w in (plain, link):
            qt_driver.enter(w)
        self.assertEqual(plain.state(), "default")
        self.assertEqual(link.state(), "hover")


if __name__ == "__main__":
    unittest.main()
