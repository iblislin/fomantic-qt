# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.text: `span.ui.text` variants flattened from text.css 2.9.4."""

import re
import unittest

from fomantic_qt import text
from fomantic_qt._css import css_colour as rgba
from harness import paths


class TextCssTest(unittest.TestCase):
    """The library's table against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "text.css").read_text()

    def _decl(self, selector: str, prop: str) -> str:
        m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", self.css)
        self.assertIsNotNone(m, selector)
        found = re.search(rf"{prop}:\s*([^;]+);", m.group(1))
        self.assertIsNotNone(found, f"{selector} {{ {prop} }}")
        return found.group(1).strip()

    def test_every_colour_rule_equals_the_library(self):
        for name in text.COLOURS:
            for inverted in (False, True):
                sel = f"span.ui.{'inverted.' if inverted else ''}{name}.text"
                self.assertEqual(
                    rgba(text.resolve(name, inverted).color),
                    rgba(text.colour(self._decl(sel, "color"))), sel)

    def test_every_state_rule_equals_the_library(self):
        for state in text.STATES:
            self.assertEqual(rgba(text.resolve(state=state).color),
                             rgba(text.colour(self._decl(f"span.ui.{state}.text", "color"))))

    def test_every_size_rule_equals_the_library(self):
        for size in text.SIZES:
            em = float(self._decl(f"span.ui.{size}.text", "font-size")[:-2])
            self.assertAlmostEqual(text.resolve(size=size).font_px, em * 14.0, places=6, msg=size)

    def test_disabled_and_line_height_rules(self):
        self.assertEqual(float(self._decl("span.ui.disabled.text", "opacity")),
                         text.resolve(disabled=True).opacity)
        self.assertEqual(self._decl("span.ui.text", "line-height"), "1")


class TextStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_plain_text_inherits_the_page(self):
        s = text.resolve()
        self.assertEqual((s.font_px, s.line_height, s.opacity, s.font_weight),
                         (14.0, 14.0, 1.0, 400))
        self.assertEqual(rgba(s.color), "rgba(0, 0, 0, 0.87)")

    def test_sizes_are_em_of_the_context(self):
        self.assertEqual([text.resolve(size=s).font_px for s in text.SIZES],
                         [5.6, 7.0, 10.5, 14.0, 21.0, 28.0, 56.0, 112.0])
        self.assertEqual(text.resolve(size="big", context_px=20).font_px, 40.0)
        self.assertEqual(text.resolve(size="massive").line_height, 112.0)

    def test_inverted_uses_the_light_colour(self):
        self.assertEqual(rgba(text.resolve("red").color), "rgba(219, 40, 40, 1)")
        self.assertEqual(rgba(text.resolve("red", inverted=True).color), "rgba(255, 105, 94, 1)")
        self.assertEqual(rgba(text.resolve("primary", inverted=True).color),
                         "rgba(84, 200, 255, 1)")

    def test_a_state_wins_over_a_colour(self):
        # text.css declares the states after the colours, at the same specificity
        self.assertEqual(rgba(text.resolve("blue", state="error").color), "rgba(219, 40, 40, 1)")

    def test_disabled_dims_only_the_opacity(self):
        s = text.resolve("red", disabled=True)
        self.assertEqual((s.opacity, rgba(s.color)), (0.45, "rgba(219, 40, 40, 1)"))

    def test_unknown_variants_are_refused(self):
        for kw in ({"colour_name": "mauve"}, {"state": "fatal"}, {"size": "gigantic"}):
            with self.assertRaises(ValueError, msg=kw):
                text.resolve(**kw)


class TextLayoutTest(unittest.TestCase):
    """Numbers measured in Chromium on the pinned reference (text.css + site.css)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_inline_box_height_is_rounded_hhea_ascent_plus_descent(self):
        # Chromium's `getBoundingClientRect` heights of "Text", per size
        self.assertEqual([sum(text.inline_box(px)) for px in (5.6, 7, 10.5, 14, 21, 28, 56, 112)],
                         [7, 8, 12, 17, 25, 34, 67, 135])
        self.assertEqual(text.inline_box(112), (111, 24))

    def test_box_is_the_inline_box_of_the_text(self):
        lay = text.layout(text.resolve(), "Text")
        self.assertEqual((lay.width, lay.height, lay.ascent), (25.0, 17.0, 14))
        big = text.layout(text.resolve(size="massive"), "Text")
        self.assertEqual((round(big.width), big.height), (206, 135))

    def test_widget_is_as_big_as_its_box(self):
        w = text.Text("Text", size="big")
        self.assertEqual((w.sizeHint().width(), w.sizeHint().height()), (53, 34))
        self.assertEqual(w.box_dict()["height"], 34.0)
        self.assertEqual(w.state(), "default")
        self.assertEqual(text.Text("Text", disabled=True).state(), "disabled")


if __name__ == "__main__":
    unittest.main()
