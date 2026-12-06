# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.rating: the module's class bookkeeping, rating.css's cascade and the painting."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest

from fomantic_qt import rating
from fomantic_qt._css import css_colour
from harness import qt_driver
from tests.qt_cleanup import QtCleanup


def make(**kw):
    qt_driver.app()
    kw.setdefault("max_rating", 5)
    w = rating.Rating(**kw)
    pal = w.palette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
    w.setPalette(pal)
    w.setAutoFillBackground(True)
    w.resize(w.sizeHint())
    w.show()
    return w


def centre(w, i):
    c = w.icon_rect(i).center()
    return QPoint(round(c.x()), round(c.y()))


def finish(w):
    for a in w.tracks():
        a.setCurrentTime(a.duration())
        a.stop()


class ClassBookkeeping(unittest.TestCase):
    def test_whole_ratings_mark_the_first_n_icons(self):
        self.assertEqual(rating.classes_for(3, 5), ([True] * 3 + [False] * 2, -1, 0.0))
        self.assertEqual(rating.classes_for(0, 3), ([False] * 3, -1, 0.0))

    def test_a_fraction_makes_the_next_icon_partial_and_active(self):
        active, partial, full = rating.classes_for(2.5, 5)
        self.assertEqual((active, partial, full), ([True] * 3 + [False] * 2, 2, 0.5))

    def test_up_to_one_the_first_icon_is_the_partial_one(self):
        self.assertEqual(rating.classes_for(0.5, 3), ([True, False, False], 0, 0.5))
        self.assertEqual(rating.classes_for(1, 3), ([True, False, False], -1, 0.0))

    def test_the_module_marks_nothing_beyond_the_last_icon(self):
        # `$icon.eq(6)` is empty for a 5-icon rating: not even the earlier icons are marked
        self.assertEqual(rating.classes_for(7, 5), ([False] * 5, -1, 0.0))
        # a fraction after the last icon has no icon to be partial
        self.assertEqual(rating.classes_for(4.5, 4), ([True] * 4, -1, 0.0))

    def test_a_negative_rating_marks_nothing(self):
        self.assertEqual(rating.classes_for(-1, 3), ([False] * 3, -1, 0.0))


class Cascade(unittest.TestCase):
    def rgba(self, c):
        return css_colour(c)

    def test_inactive_active_and_selected_colours(self):
        self.assertEqual(self.rgba(rating.resolve_icon().color), "rgba(0, 0, 0, 0.15)")
        self.assertEqual(self.rgba(rating.resolve_icon(active=True).color), "rgba(0, 0, 0, 0.85)")
        self.assertEqual(self.rgba(rating.resolve_icon(selected=True).color),
                         "rgba(0, 0, 0, 0.87)")
        # `.selected` beats `.active` (same colour wins later, with more classes)
        self.assertEqual(self.rgba(rating.resolve_icon(active=True, selected=True).color),
                         "rgba(0, 0, 0, 0.87)")

    def test_a_partial_icon_is_a_gradient_clipped_to_the_glyph(self):
        s = rating.resolve_icon(active=True, partial=True, full=0.5)
        self.assertTrue(s.clip_text)
        self.assertEqual(s.color.alpha(), 0)
        self.assertEqual(s.gradient_css(),
                         "linear-gradient(to right, rgba(0, 0, 0, 0.85) 0%, rgba(0, 0, 0, 0.85) "
                         "50%, rgba(0, 0, 0, 0.15) 50%, rgba(0, 0, 0, 0.15) 100%)")

    def test_a_selected_partial_icon_in_the_default_colour_is_invisible(self):
        """Measured in Chromium: `.ui.ui.ui.rating .icon.partial.active` (specificity 7) wins
        `color` and `background-clip` over `.selected.partial.active` (6), while the selected
        rule's `background: transparent` removes the gradient it would clip to."""
        s = rating.resolve_icon(active=True, partial=True, selected=True, full=0.5)
        self.assertTrue(s.clip_text)
        self.assertEqual(s.color.alpha(), 0)
        self.assertIsNone(s.gradient)

    def test_a_coloured_active_icon_has_the_four_offset_text_shadow(self):
        s = rating.resolve_icon(active=True, colour_name="yellow")
        self.assertEqual(s.color.name(), "#ffe21f")
        self.assertEqual(s.shadow_css(), "rgb(251, 189, 8) 0px -1px 0px, rgb(251, 189, 8) -1px "
                         "0px 0px, rgb(251, 189, 8) 0px 1px 0px, rgb(251, 189, 8) 1px 0px 0px")

    def test_a_coloured_selected_partial_icon_is_solid_again(self):
        s = rating.resolve_icon(active=True, partial=True, selected=True, colour_name="red",
                                full=0.5)
        self.assertFalse(s.clip_text)
        self.assertEqual(s.color.name(), "#ff392b")
        self.assertIsNone(s.gradient)
        self.assertEqual(s.stroke_width, 0.0)

    def test_a_coloured_partial_icon_gets_the_text_stroke(self):
        s = rating.resolve_icon(active=True, partial=True, colour_name="blue", full=0.25)
        self.assertEqual((s.stroke_width, s.stroke_color.name()), (0.78, "#2185d0"))
        self.assertEqual(s.shadows, ())

    def test_every_colour_variant_has_its_four_site_colours(self):
        for name in rating.COLOURS:
            for token in rating._site_names(name):
                self.assertIn(token, rating.TOKENS, name)


class Layout(unittest.TestCase):
    def test_icons_are_one_and_a_quarter_em_wide_and_one_em_tall(self):
        self.assertEqual(rating.icon_width(14.0), 17.5)
        w = make(max_rating=5)
        self.assertEqual(w.box_size(), (87.5, 14.0))
        self.assertEqual(rating.font_px("massive"), 28.0)
        self.assertEqual(rating.Rating(max_rating=3, size="massive").box_size(), (105.0, 28.0))
        w.close()

    def test_only_the_ported_glyphs_colours_and_sizes(self):
        qt_driver.app()
        with self.assertRaises(ValueError):
            rating.Rating(icon="circle")
        with self.assertRaises(ValueError):
            rating.Rating(colour_name="mauve")
        with self.assertRaises(ValueError):
            rating.Rating(size="gigantic")


class Painting(QtCleanup, unittest.TestCase):
    def pixel(self, w, i, fx=0.5, fy=0.5):
        img = w.grab().toImage()
        r = w.glyph_rect(i)
        return QColor(img.pixel(round(r.x() + r.width() * fx), round(r.y() + r.height() * fy)))

    def test_the_glyph_interior_has_the_icons_colour(self):
        w = make(rating=2, max_rating=3)
        finish(w)
        self.assertEqual(self.pixel(w, 0).getRgb()[:3], (38, 38, 38))   # 0.85 black on white...
        self.assertEqual(self.pixel(w, 2).getRgb()[:3], (217, 217, 217))  # ...and 0.15
        w.close()

    def test_a_partial_icon_is_filled_up_to_its_fraction(self):
        w = make(rating=1.5, max_rating=3)
        finish(w)
        left = self.pixel(w, 1, 0.38, 0.45).getRgb()[:3]
        right = self.pixel(w, 1, 0.62, 0.45).getRgb()[:3]
        self.assertEqual((left, right), ((38, 38, 38), (217, 217, 217)))
        w.close()

    def test_the_corners_of_an_icon_are_not_painted(self):
        w = make(rating=3, max_rating=3)
        finish(w)
        self.assertEqual(self.pixel(w, 0, 0.0, 0.0).getRgb()[:3], (255, 255, 255))
        w.close()


class Behaviour(QtCleanup, unittest.TestCase):
    def test_the_initial_rating_does_not_fire_rated(self):
        qt_driver.app()
        got = []
        w = rating.Rating(max_rating=4, rating=2)
        w.rated.connect(got.append)
        self.assertEqual((w.rating(), got), (2, []))
        w.set_rating(3)
        self.assertEqual(got, [3])

    def test_hovering_marks_the_icon_and_those_before_it(self):
        w = make(rating=1)
        QTest.mouseMove(w, centre(w, 2))
        self.assertEqual((w.selected_count(), w.rating(), w.state()), (3, 1, "hover-3"))
        QTest.mouseMove(w, centre(w, 4))
        self.assertEqual(w.selected_count(), 5)
        QTest.mouseMove(w, centre(w, 0))
        self.assertEqual(w.selected_count(), 1)
        w.close()

    def test_leaving_clears_the_marks(self):
        w = make(rating=1)
        w.hover_icon(2)
        qt_driver.leave(w)
        self.assertEqual((w.selected_count(), w.state()), (0, "default"))
        w.close()

    def test_a_click_rates_clears_the_marks_and_counts(self):
        w = make(rating=1, max_rating=4)
        got, clicks = [], []
        w.rated.connect(got.append)
        w.clicked.connect(lambda: clicks.append(1))
        QTest.mouseMove(w, centre(w, 2))
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(w, 2))
        self.assertEqual((w.rating(), w.selected_count(), got, clicks), (3, 0, [3], [1]))
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(w, 2))
        self.assertEqual((w.rating(), got), (3, [3, 3]))   # not clearable: rated again
        w.close()

    def test_clicking_the_rating_clears_it_when_clearable(self):
        w = make(rating=2, clearable=True)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(w, 1))
        self.assertEqual(w.rating(), 0)
        w.close()

    def test_a_single_icon_is_clearable_by_default(self):
        w = make(max_rating=1, icon="heart")
        self.assertTrue(w.can_clear())
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(w, 0))
        self.assertEqual(w.rating(), 1)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(w, 0))
        self.assertEqual(w.rating(), 0)
        w.close()

    def test_a_press_on_one_icon_and_release_on_another_is_no_click(self):
        w = make(rating=1)
        QTest.mousePress(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(w, 1))
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           centre(w, 3))
        self.assertEqual(w.rating(), 1)
        w.close()

    def test_a_disabled_rating_ignores_the_pointer(self):
        w = make(rating=1, disabled=True)
        QTest.mouseMove(w, centre(w, 3))
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(w, 3))
        self.assertEqual((w.rating(), w.selected_count()), (1, 0))
        w.enable()
        QTest.mouseMove(w, centre(w, 1))
        QTest.mouseMove(w, centre(w, 3))
        self.assertEqual(w.selected_count(), 4)
        w.disable()
        self.assertEqual(w.selected_count(), 0)
        w.close()

    def test_a_qt_disabled_widget_is_disabled_too(self):
        w = make(rating=1)
        w.setEnabled(False)
        self.assertTrue(w.is_disabled())
        w.close()

    def test_the_module_has_no_keyboard_handling(self):
        w = make(rating=1)
        self.assertEqual(w.focusPolicy(), Qt.FocusPolicy.NoFocus)
        w.setFocus()
        QTest.keyClick(w, Qt.Key.Key_Right)
        QTest.keyClick(w, Qt.Key.Key_Return)
        self.assertEqual((w.hasFocus(), w.rating()), (False, 1))
        w.close()

    def test_a_hover_fades_the_colour_over_100ms(self):
        w = make(rating=0, max_rating=2)
        finish(w)
        w.hover_icon(1)
        a = w.tracks()[0]
        self.assertEqual(a.duration(), 100)
        a.pause()
        a.setCurrentTime(0)
        self.assertEqual(round(w.style_of(0).color.alphaF(), 2), 0.15)
        a.setCurrentTime(100)
        self.assertEqual(round(w.style_of(0).color.alphaF(), 2), 0.87)
        w.close()

    def test_the_gradient_and_the_stroke_change_at_once_not_over_time(self):
        a = rating.resolve_icon(active=True, partial=True, colour_name="blue", full=0.5)
        b = rating.resolve_icon(active=True, partial=True, selected=True, colour_name="blue",
                                full=0.5)
        m = rating.mix_style(a, b, 0.0)
        self.assertEqual((m.gradient, m.stroke_width, m.clip_text), (None, 0.0, False))
        self.assertEqual(m.color.alpha(), 0)   # the colour starts from the old value


if __name__ == "__main__":
    unittest.main()
