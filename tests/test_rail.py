# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.rail: `.ui.rail` flattened from rail.css 2.9.4."""

import re
import unittest

from PySide6.QtCore import QRectF

from fomantic_qt import rail as rl
from harness import paths
from harness.components import rail as hr


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class RailCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "rail.css").read_text()

    def test_base_and_side_rules(self):
        self.assertEqual(decl(self.css, ".ui.rail", "width"), rl.TOKENS["width"])
        self.assertEqual(decl(self.css, ".ui.rail", "height"), rl.TOKENS["height"])
        self.assertEqual(decl(self.css, ".ui.left.rail", "right"), "100%")
        self.assertEqual(decl(self.css, ".ui.left.rail", "padding"), "0 2rem 0 0")
        self.assertEqual(decl(self.css, ".ui.right.rail", "left"), "100%")
        self.assertEqual(decl(self.css, ".ui.right.rail", "margin"), "0 0 0 2rem")
        self.assertEqual(rl.TOKENS["splitDistance"], "2rem")

    def test_internal_rules(self):
        self.assertEqual(decl(self.css, ".ui.left.internal.rail", "left"), "0")
        self.assertEqual(decl(self.css, ".ui.left.internal.rail", "padding"), "0 0 0 2rem")
        self.assertEqual(decl(self.css, ".ui.right.internal.rail", "right"), "0")
        self.assertEqual(decl(self.css, ".ui.right.internal.rail", "margin"), "0 2rem 0 0")

    def test_dividing_rules(self):
        self.assertEqual(decl(self.css, ".ui.dividing.rail", "width"),
                         rl.TOKENS["dividingWidth"])
        self.assertEqual(decl(self.css, ".ui.left.dividing.rail", "padding"), "0 2.5rem 0 0")
        self.assertEqual(decl(self.css, ".ui.left.dividing.rail", "border-right"),
                         rl.TOKENS["dividingBorder"])
        self.assertEqual(decl(self.css, ".ui.right.dividing.rail", "border-left"),
                         rl.TOKENS["dividingBorder"])
        self.assertEqual(rl.TOKENS["splitDividingDistance"], "2.5rem")

    def test_close_rules(self):
        self.assertEqual(decl(self.css, ".ui.close.rail", "width"), rl.TOKENS["closeWidth"])
        self.assertEqual(decl(self.css, ".ui.close.left.rail", "padding"), "0 1em 0 0")
        self.assertEqual(decl(self.css, ".ui.very.close.rail", "width"),
                         rl.TOKENS["veryCloseWidth"])
        self.assertEqual(decl(self.css, ".ui.very.close.right.rail", "margin"), "0 0 0 0.5em")
        self.assertEqual(rl.TOKENS["splitCloseDistance"], "1em")
        self.assertEqual(rl.TOKENS["splitVeryCloseDistance"], "0.5em")

    def test_attached_and_size_rules(self):
        self.assertIn(".ui.attached.left.rail,\n.ui.attached.right.rail {\n  padding: 0;\n"
                      "  margin: 0;", self.css)
        for size in rl.SIZES:
            self.assertEqual(decl(self.css, f".ui.{size}.rail", "font-size"), rl.TOKENS[size])
        with self.assertRaises(ValueError):
            rl.RailSpec("left", size="gigantic")


class ResolveTest(unittest.TestCase):
    def r(self, **kw):
        return rl.resolve(rl.RailSpec(kw.pop("side", "left"), **kw))

    def test_defaults(self):
        left, right = self.r(), self.r(side="right")
        self.assertEqual((left.width, left.padding, left.margin), (300.0, (0.0, 28.0),
                                                                    (0.0, 28.0)))
        self.assertEqual((right.padding, right.margin), ((28.0, 0.0), (28.0, 0.0)))
        self.assertFalse(left.inside)

    def test_internal_puts_the_gap_on_the_segment_side(self):
        self.assertEqual(self.r(internal=True).padding, (28.0, 0.0))
        self.assertEqual(self.r(side="right", internal=True).margin, (0.0, 28.0))
        self.assertTrue(self.r(internal=True).inside)

    def test_dividing(self):
        s = self.r(dividing=True)
        self.assertEqual((s.width, s.padding, s.border), (302.5, (0.0, 35.0), (0.0, 1.0)))
        self.assertEqual(self.r(side="right", dividing=True).border, (1.0, 0.0))

    def test_close_and_very_close(self):
        self.assertEqual((self.r(close=True).width, self.r(close=True).padding),
                         (314.0, (0.0, 14.0)))
        v = self.r(close=True, very_close=True)
        self.assertEqual((v.width, v.padding), (307.0, (0.0, 7.0)))
        with self.assertRaises(ValueError):
            self.r(very_close=True)

    def test_a_size_scales_the_em_gaps_only(self):
        big = self.r(close=True, size="massive")
        self.assertEqual((big.font_px, big.width, big.padding), (24.0, 324.0, (0.0, 24.0)))
        self.assertEqual(self.r(size="massive").padding, (0.0, 28.0))       # a rem gap

    def test_later_rules_win_as_they_are_written(self):
        """close comes after dividing in rail.css; attached comes last of all."""
        s = self.r(dividing=True, close=True)
        self.assertEqual((s.width, s.padding, s.border), (314.0, (0.0, 14.0), (0.0, 1.0)))
        a = self.r(close=True, attached=True)
        self.assertEqual((a.padding, a.margin, a.width), ((0.0, 0.0), (0.0, 0.0), 314.0))


class LayoutTest(unittest.TestCase):
    """The rails' boxes against what Chromium reported (getBoundingClientRect), for a 256 px
    segment at x = 332 whose top border is at y = 8 (the scene's own origin at (0, 0))."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def scene(self, name, pad=(8.0, 332.0, 8.0, 332.0)):
        return rl.RailScene(hr._specs(name), width=920.0, pad=pad)

    def test_the_default_rails(self):
        s = self.scene("default")
        self.assertEqual(s.segment_rect.getRect(), (332.0, 8.0, 256.0, 50.0))
        left, right = s.layouts
        self.assertEqual(left.rect.getRect(), (5.0, 9.0, 300.0, 48.0))
        self.assertEqual(right.rect.getRect(), (615.0, 9.0, 300.0, 48.0))
        self.assertEqual(left.segment.getRect(), (5.0, 9.0, 272.0, 50.0))
        self.assertEqual(right.segment.getRect(), (643.0, 9.0, 272.0, 50.0))

    def test_internal_rails_sit_inside_the_padding_box(self):
        left, right = self.scene("internal").layouts
        self.assertEqual(left.rect.getRect(), (361.0, 9.0, 300.0, 48.0))
        self.assertEqual(left.segment.getRect(), (389.0, 9.0, 272.0, 50.0))
        self.assertEqual(right.rect.right(), 587.0 - 28.0)

    def test_the_dividing_rail_counts_its_rule(self):
        _, right = self.scene("dividing").layouts
        self.assertEqual(right.rect.getRect(), (622.0, 9.0, 302.5, 48.0))
        self.assertEqual(right.segment.getRect(), (658.0, 9.0, 266.5, 50.0))

    def test_close_rails(self):
        left, right = self.scene("close").layouts
        self.assertEqual(left.rect.getRect(), (5.0, 9.0, 314.0, 48.0))
        self.assertEqual(left.segment.width(), 300.0)
        self.assertEqual(right.rect.getRect(), (594.0, 9.0, 307.0, 48.0))
        self.assertEqual(right.segment.getRect(), (601.0, 9.0, 300.0, 50.0))

    def test_attached_rails_touch_the_padding_box(self):
        left, right = self.scene("attached").layouts
        self.assertEqual(left.rect.right(), 333.0)
        self.assertEqual(right.rect.left(), 587.0)

    def test_a_rail_is_as_high_as_the_padding_box(self):
        s = self.scene("default")
        self.assertEqual(s.padding_box, QRectF(333.0, 9.0, 254.0, 48.0))
        self.assertEqual(s.layouts[0].rect.height(), 48.0)
        self.assertEqual((s.width(), s.height()), (920, 66))

    def test_the_rule_is_the_inner_edge_pixel(self):
        s = rl.resolve(rl.RailSpec("left", dividing=True))
        (r,) = rl.rule_rects(s, QRectF(10.0, 0.0, 302.0, 48.0))
        self.assertEqual(r.getRect(), (311.0, 0.0, 1.0, 48.0))
        right = rl.resolve(rl.RailSpec("right", dividing=True))
        (r,) = rl.rule_rects(right, QRectF(10.0, 0.0, 302.0, 48.0))
        self.assertEqual(r.getRect(), (10.0, 0.0, 1.0, 48.0))
        self.assertEqual(rl.rule_rects(rl.resolve(rl.RailSpec("left")), QRectF(0, 0, 9, 9)), [])


class HarnessMarkupTest(unittest.TestCase):
    def test_the_classes_follow_the_specs(self):
        left, right = hr._specs("close")
        self.assertEqual(hr.rail_classes(left), "ui close left rail")
        self.assertEqual(hr.rail_classes(right), "ui very close right rail")
        self.assertEqual(hr.rail_classes(hr._specs("sizes")[0]), "ui massive close left rail")

    def test_every_variant_has_two_rails_and_fits_the_page(self):
        from harness import qt_driver
        qt_driver.app()
        for v in hr.VARIANTS:
            self.assertEqual(hr.inner_html(v).count('class="ui'), 1 + 2 * 2, v)
            s = rl.RailScene(**hr._scene_kwargs(v))
            for lay in s.layouts:
                self.assertGreaterEqual(lay.rect.left(), 0.0, v)
                self.assertLessEqual(lay.rect.right(), s.width(), v)
            self.assertLess(s.height(), hr.CELL, v)


if __name__ == "__main__":
    unittest.main()
