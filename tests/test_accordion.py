# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.accordion: the module's open / close rules and the geometry."""

import unittest

from fomantic_qt import accordion
from fomantic_qt._css import css_colour
from harness import qt_driver

ITEMS = (("One", "first"), ("Two", "second"), ("Three", "third"))


def build(variant="accordion", **kw):
    qt_driver.app()
    w = accordion.Accordion(ITEMS, variant, width=400, **kw)
    w.resize(w.sizeHint())
    return w


def settle(w):
    for a in w.animations():
        a.setCurrentTime(a.duration())
        a.stop()


class OpenClose(unittest.TestCase):
    def test_title_is_active_at_once_content_only_when_the_slide_ends(self):
        w = build()
        w.open(0)
        self.assertTrue(w.title_active(0))
        self.assertFalse(w.content_active(0))
        self.assertTrue(w.content_shown(0))
        settle(w)
        self.assertTrue(w.content_active(0))

    def test_close_removes_title_active_at_once_content_active_at_the_end(self):
        w = build()
        w.open(0)
        settle(w)
        w.close(0)
        self.assertFalse(w.title_active(0))
        self.assertTrue(w.content_active(0))
        self.assertTrue(w.content_shown(0))
        settle(w)
        self.assertFalse(w.content_active(0))
        self.assertFalse(w.content_shown(0))

    def test_exclusive_closes_the_other_open_item(self):
        w = build()
        w.open(0)
        settle(w)
        w.open(1)
        self.assertEqual(w.open_titles(), [1])
        self.assertEqual(w.shown_contents(), [0, 1])  # 0 is sliding up
        settle(w)
        self.assertEqual(w.shown_contents(), [1])

    def test_not_exclusive_keeps_both_open(self):
        w = build(exclusive=False)
        w.open(0)
        w.open(1)
        settle(w)
        self.assertEqual(w.open_titles(), [0, 1])

    def test_toggle_in_the_middle_of_a_slide_down_closes_it(self):
        w = build()
        w.open(0)
        w.toggle(0)   # isOpening: the module closes it
        self.assertFalse(w.title_active(0))
        self.assertEqual(w.phase(0), "closing")

    def test_toggle_in_the_middle_of_a_slide_up_does_nothing(self):
        w = build()
        w.open(0)
        settle(w)
        w.close(0)
        w.toggle(0)   # "already open, skipping" (the module's isOpen)
        self.assertEqual(w.phase(0), "closing")

    def test_a_title_is_not_focusable(self):
        from PySide6.QtCore import Qt
        self.assertEqual(build().focusPolicy(), Qt.FocusPolicy.NoFocus)


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()  # layout() measures text

    def heights(self, variant, slide):
        g = accordion.layout(variant, ["a", "b"], [slide, None], 400)
        return g.items[0].content, g.box.height()

    def test_content_height_scales_with_the_slide_factor(self):
        full, total = self.heights("accordion", 1.0)
        half, total_half = self.heights("accordion", 0.5)
        self.assertAlmostEqual(full.height(), 7 + 20 + 14)      # padding .5em, line, 1em
        self.assertAlmostEqual(half.height(), full.height() / 2)
        self.assertAlmostEqual(total - total_half, full.height() / 2)

    def test_last_plain_content_has_no_bottom_padding_styled_keeps_it(self):
        self.assertEqual(accordion.content_padding("accordion", True)[2], 0.0)
        self.assertEqual(accordion.content_padding("accordion", False)[2], 14.0)
        self.assertEqual(accordion.content_padding("styled", True)[2], 21.0)

    def test_closed_content_has_no_rect(self):
        g = accordion.layout("styled", ["a", "b"], [None, None], 400)
        self.assertIsNone(g.items[0].content)
        self.assertEqual(g.box.height(), 36 + 37)  # 1px border on the second title

    def test_styled_width_is_the_token_not_the_container(self):
        self.assertEqual(accordion.box_width("styled", 400), 600.0)
        self.assertEqual(accordion.box_width("accordion", 400), 400)

    def test_icon_bounds_turn_with_the_title(self):
        from PySide6.QtCore import QRectF
        r = accordion.rotated_bounds(QRectF(16, 23, 17.5, 14), 1.0)
        self.assertAlmostEqual(r.width(), 14.0)
        self.assertAlmostEqual(r.height(), 17.5)
        self.assertEqual(accordion.transform_css(0.0), "none")
        self.assertEqual(accordion.transform_css(1.0), "matrix(0, 1, -1, 0, 0, 0)")


class Cascade(unittest.TestCase):
    def test_active_wins_over_hover_on_a_styled_title(self):
        def css(active, hover):
            return css_colour(accordion.resolve_title("styled", 0, active, hover).color)
        self.assertEqual(css(True, True), "rgba(0, 0, 0, 0.95)")
        self.assertEqual(css(False, True), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(css(False, False), "rgba(0, 0, 0, 0.4)")

    def test_plain_titles_do_not_react_to_hover_or_active(self):
        base = accordion.resolve_title("accordion", 0, False, False).color.rgba()
        self.assertEqual(accordion.resolve_title("accordion", 0, True, True).color.rgba(), base)

    def test_first_styled_title_has_no_separator(self):
        self.assertEqual(accordion.resolve_title("styled", 0, False, False).border_top, 0.0)
        self.assertEqual(accordion.resolve_title("styled", 1, False, False).border_top, 1.0)


if __name__ == "__main__":
    unittest.main()
