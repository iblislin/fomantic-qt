# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.nag: the cascade, the box geometry and the module's show / hide / dismiss rules."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from fomantic_qt import nag
from fomantic_qt._css import css_colour
from harness import qt_driver
from tests.qt_cleanup import QtCleanup


def make(**kw):
    qt_driver.app()
    w = nag.Nag("We use cookies", **kw)
    w.resize(w.sizeHint())
    w.show()
    return w


def finish(w):
    """Jump every animation to its end, round after round (an end can start the next one)."""
    for _ in range(6):
        for a in w.tracks():
            if a.state().name == "Running":
                a.setCurrentTime(a.duration())


def point(r):
    c = r.center()
    return QPoint(round(c.x()), round(c.y()))


def click(w, rect):
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point(rect))


class Cascade(unittest.TestCase):
    def test_default_colours_and_opacity(self):
        s = nag.resolve()
        self.assertEqual((css_colour(s.background), css_colour(s.color), s.opacity),
                         ("rgba(144, 144, 144, 1)", "rgba(0, 0, 0, 0.87)", 0.95))
        self.assertEqual((css_colour(s.title_color), s.close_opacity), ("rgba(255, 255, 255, 1)",
                                                                       0.4))

    def test_hover_raises_the_opacity_and_keeps_the_background(self):
        s = nag.resolve(hover=True)
        self.assertEqual(s.opacity, 1.0)
        self.assertEqual(css_colour(s.background), "rgba(144, 144, 144, 1)")
        self.assertEqual(nag.resolve(close_hover=True).close_opacity, 1.0)

    def test_inverted_and_colours(self):
        s = nag.resolve(inverted=True)
        self.assertEqual(css_colour(s.background), "rgba(243, 244, 245, 1)")
        self.assertEqual(css_colour(s.title_color), "rgba(0, 0, 0, 0.6)")
        self.assertEqual(css_colour(s.close_color), "rgba(0, 0, 0, 0.6)")
        self.assertEqual(nag.resolve(colour_name="red").background.name(), "#db2828")
        self.assertEqual(nag.resolve(colour_name="red", inverted=True).background.name(),
                         "#ff695e")

    def test_a_black_nag_is_very_dark(self):
        """`@isVeryDark`: the root text turns light, and an inverted black nag keeps a white
        title (`.ui.inverted.black.nag .title`), which no other colour does."""
        self.assertEqual(css_colour(nag.resolve(colour_name="black").color),
                         "rgba(255, 255, 255, 0.9)")
        s = nag.resolve(colour_name="black", inverted=True)
        self.assertEqual((s.background.name(), s.title_color.name()), ("#545454", "#ffffff"))
        self.assertEqual(css_colour(nag.resolve(colour_name="red", inverted=True).title_color),
                         "rgba(0, 0, 0, 0.6)")


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_the_numbers_chromium_gives(self):
        w = nag.Nag("We use cookies", width=368)
        finish(w)
        self.assertEqual(w.full_height(), 41.0)          # 10.5 + 20 + 10.5
        self.assertEqual(w.padding(), (10.5, 14.0, 10.5, 14.0))
        c = w.close_rect()
        self.assertEqual((c.width(), c.height(), c.y() - w.box_rect().y()), (16.52, 14.0, 13.5))
        self.assertAlmostEqual(c.right(), w.box_rect().right() - 14.0)

    def test_the_line_height_is_the_pages_length_not_the_nags_em(self):
        """`line-height: 1.4285em` computed to 20 px on body; a mini nag inherits 20 px, a huge
        one sets the unitless 1."""
        self.assertEqual(nag.line_height("mini"), 20.0)
        self.assertEqual(nag.line_height("huge"), nag.font_px("huge"))
        self.assertEqual(nag.line_height("massive"), nag.font_px("massive"))

    def test_the_title_is_centred_with_its_margins(self):
        w = nag.Nag("We use cookies", width=368)
        t, b = w.title_rect(), w.box_rect()
        left = t.x() - 7 - (b.x() + 14)
        right = (b.right() - 14) - (t.right() + 7)
        self.assertAlmostEqual(left, right)

    def test_a_slide_shrinks_the_height_and_the_padding_with_it(self):
        w = make()
        finish(w)
        w.hide_nag()
        w.tracks()[0].pause()
        w.tracks()[0].setCurrentTime(250)   # easeOutQuad(0.5) = 0.75; hiding shows 1 - 0.75
        self.assertAlmostEqual(w.current_height(), 41.0 * 0.25)
        w.close()

    def test_a_fade_keeps_the_height(self):
        w = make(animation="fade")
        w.tracks()[0].pause()
        w.tracks()[0].setCurrentTime(100)   # easeOutQuad(0.2) = 0.36
        self.assertEqual(w.current_height(), 41.0)
        self.assertAlmostEqual(float(nag.measure(w)["style"]["opacity"]), 0.95 * 0.36, places=3)
        w.close()


class Module(QtCleanup, unittest.TestCase):
    def test_creating_a_nag_slides_it_in(self):
        w = make()
        self.assertTrue(w.is_displayed())
        self.assertTrue(w.is_animating())
        self.assertEqual(w.current_height(), 0.0)    # displayed from the first frame, zero tall
        finish(w)
        self.assertEqual((w.is_animating(), w.current_height()), (False, 41.0))
        w.close()

    def test_the_slide_is_500ms_easeoutquad(self):
        w = make()
        a = w.tracks()[0]
        self.assertEqual(a.duration(), 500)
        a.pause()
        a.setCurrentTime(250)
        self.assertAlmostEqual(w.current_height() / 41.0, 0.75)
        w.close()

    def test_close_hides_stores_and_is_not_a_click(self):
        w = make()
        finish(w)
        clicks, dismissed = [], []
        w.clicked.connect(lambda: clicks.append(1))
        w.dismissed.connect(lambda: dismissed.append(1))
        click(w, w.close_rect())
        self.assertEqual((clicks, dismissed, w.stored()), ([], [1], "dismiss"))
        self.assertTrue(w.is_displayed())            # still sliding up
        finish(w)
        self.assertFalse(w.is_displayed())
        w.close()

    def test_a_click_elsewhere_is_a_click(self):
        w = make()
        finish(w)
        clicks = []
        w.clicked.connect(lambda: clicks.append(1))
        click(w, w.title_rect())
        self.assertEqual((clicks, w.is_displayed(), w.stored()), ([1], True, None))
        w.close()

    def test_press_on_close_release_elsewhere_is_nothing(self):
        w = make()
        finish(w)
        QTest.mousePress(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         point(w.close_rect()))
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           point(w.title_rect()))
        self.assertEqual((w.stored(), w.is_animating()), (None, False))
        w.close()

    def test_a_stored_nag_does_not_show_again_until_cleared(self):
        store = nag.MemoryStorage()
        w = make(storage=store)
        finish(w)
        w.dismiss()
        finish(w)
        w.show_nag()
        self.assertFalse(w.is_displayed())
        again = make(storage=store)                  # a new nag over the same store
        self.assertFalse(again.is_displayed())
        w.clear()
        w.show_nag()
        self.assertTrue(w.is_displayed())
        w.close()
        again.close()

    def test_persist_ignores_the_stored_value(self):
        w = make(persist=True)
        finish(w)
        w.dismiss()
        finish(w)
        w.show_nag()
        self.assertTrue(w.is_displayed())
        w.close()

    def test_nothing_reaches_a_real_settings_store_by_default(self):
        w = make()
        self.assertIsInstance(w._storage, nag.MemoryStorage)
        w.dismiss()
        self.assertEqual(w._storage.items.get("nag"), "dismiss")
        w.close()

    def test_the_dismissal_expires(self):
        clock = [1000.0]
        store = nag.MemoryStorage()
        w = make(storage=store, now=lambda: clock[0], expires=1)
        finish(w)
        w.dismiss()
        self.assertEqual(w.stored(), "dismiss")
        clock[0] += 86400 + 1
        self.assertIsNone(w.stored())
        self.assertEqual(store.items, {})            # an expired value is removed
        w.close()

    def test_a_hide_during_a_show_waits_for_it(self):
        w = make()
        w.hide_nag()
        self.assertEqual(w.state(), "showing")
        a = w.tracks()[0]
        a.setCurrentTime(a.duration())
        self.assertEqual(w.state(), "hiding")        # the queued slide up has begun
        a.setCurrentTime(a.duration())
        self.assertFalse(w.is_displayed())
        w.close()

    def test_a_show_is_ignored_while_displayed(self):
        w = make()
        a = w.tracks()[0]
        a.pause()
        a.setCurrentTime(100)
        before = w.current_height()
        w.show_nag()
        self.assertEqual(w.current_height(), before)
        w.close()

    def test_display_time_hides_after_that_long(self):
        qt_driver.app()
        from PySide6.QtWidgets import QApplication
        w = make(display_time=30)
        finish(w)
        QTest.qWait(80)
        QApplication.processEvents()
        self.assertTrue(w.is_animating() or not w.is_displayed())
        w.close()

    def test_hover_and_the_close_icons_opacity_fade(self):
        w = make()
        finish(w)
        w.hover_close()
        self.assertEqual(w.state(), "close-hover")
        a = w.tracks()[1]
        self.assertEqual(a.duration(), 200)
        a.pause()
        a.setCurrentTime(a.duration())
        self.assertAlmostEqual(w.style_now().close_opacity, 1.0)
        w.close()

    def test_a_nag_takes_no_focus(self):
        w = make()
        self.assertEqual(w.focusPolicy(), Qt.FocusPolicy.NoFocus)
        w.close()

    def test_unknown_options_are_refused(self):
        qt_driver.app()
        for kw in ({"colour_name": "mauve"}, {"size": "gigantic"}, {"animation": "spin"}):
            with self.assertRaises(ValueError):
                nag.Nag(**kw)


if __name__ == "__main__":
    unittest.main()
