# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.dropdown: a scrolling menu with a maximum height, and the menu that opens upward
when there is no room below (issue #40).

The reference values were read in headless Chromium (with its scroll bars shown) on Fomantic-UI
2.9.4 at a 14 px root. A `.scrolling` selection dropdown of 101 items in a window 1280 px wide: the
box is 196 x 38, the menu 194 x 224.39 at (20, 57) (`max-height: 16.02857143rem`, 2 px narrower than
the box), its items 182 x 36 with no top border (the 10 px scroll bar takes the rest of the 192 px),
and on a reopen the chosen item, number 50, is at the top (scrollTop 1800 = 50 x 36). An `upward`
dropdown of 6 items with its box at y = 320 in a window 420 px high: the menu is 196 x 223 at y = 98,
its items 194 x 37, with the radii and the shadow below.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QRegion, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt.dropdown import (EXTRA_TOKENS, Dropdown, item_height, length, menu_height,
                                  resolve_menu, resolve_root)
from tests.qt_cleanup import QtCleanup

LANGS = [(f"Language {i:03d}", f"l{i}") for i in range(101)]


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, items=LANGS, *, width=1280, height=420, y=20, value=None, **kw):
        win = QWidget()
        win.resize(width, height)
        self.track(win)
        kw.setdefault("viewport_width", width)     # the tier follows this, not the offscreen screen
        d = Dropdown(items, "Choose", value, win, **kw)
        d.move(20 - 6, y - 6)
        win.show()
        QApplication.processEvents()
        self.changes = []
        d.changed.connect(self.changes.append)
        return d

    def where(self, d, rect):
        """``rect`` (in the dropdown's coordinates) as (x, y, width, height) in the window's."""
        o = d.mapTo(d.window(), QPoint(0, 0))
        return (o.x() + rect.x(), o.y() + rect.y(), rect.width(), rect.height())

    def settle(self, d):
        for t in d.tracks():
            t.anim.setCurrentTime(t.anim.duration())
        QApplication.processEvents()

    def open(self, d):
        d.setFocus(Qt.FocusReason.TabFocusReason)
        d.open()
        self.settle(d)

    def key(self, d, name):
        QTest.keyClick(d, getattr(Qt.Key, f"Key_{name}"))
        QApplication.processEvents()

    def wheel(self, d, notches):
        panel = d._panel
        c = panel.viewport().center()
        event = QWheelEvent(c, panel.mapToGlobal(c), QPoint(0, 0), QPoint(0, round(120 * notches)),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                            Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(panel, event)
        QApplication.processEvents()

    def click_row(self, d, row):
        c = d._panel.item_rect(row).center()
        at = QPoint(round(c.x()), round(c.y()))
        QTest.mouseMove(d._panel, at)
        QTest.mouseClick(d._panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        QApplication.processEvents()


class MaxHeightTest(Base):
    def test_the_viewport_width_picks_fomantics_tier(self):
        for width, rem in ((500, 8.01428571), (767, 8.01428571), (768, 10.68571429),
                           (800, 10.68571429), (991, 10.68571429), (992, 16.02857143),
                           (1280, 16.02857143), (1919, 16.02857143), (1920, 21.37142857)):
            with self.subTest(width=width):
                d = self.make(width=width, height=800, scrolling=True)
                self.assertAlmostEqual(d._max_height(), rem * 14, delta=0.01)

    def test_without_a_viewport_width_the_screen_picks_the_tier_not_the_window(self):
        # Chromium: a `.ui.selection.scrolling.dropdown` takes the selection rule's max-height
        # (16.03rem from 992 px), which beats `.ui.scrolling.dropdown .menu` (20.57rem)
        screen = QApplication.primaryScreen().geometry().width()
        tier = ("Wide" if screen >= 1920 else "Computer" if screen >= 992 else "Tablet"
                if screen >= 768 else "Mobile")
        want = length(EXTRA_TOKENS[f"menuMaxHeight{tier}"])
        for window in (300, 1280, 2400):
            with self.subTest(window=window):
                d = self.make(width=window, height=800, scrolling=True, viewport_width=None)
                self.assertEqual(d._viewport_width(), float(screen))
                self.assertAlmostEqual(d._max_height(), want, delta=0.01)

    def test_a_wide_screen_shows_eight_rows(self):
        d = self.make(width=1920, height=900, scrolling=True)
        self.open(d)
        self.assertAlmostEqual(d.menu_box().height(), 21.37142857 * 14, delta=0.01)    # 299.2 px
        self.assertEqual(int(d.viewport_height() // 37), 8)

    def test_set_viewport_width_changes_the_open_menu(self):
        d = self.make(width=1280, height=900, scrolling=True)
        self.open(d)
        before = d.menu_box().height()
        d.set_viewport_width(1920)
        self.assertGreater(d.menu_box().height(), before)
        d.set_viewport_width(None)
        self.assertEqual(d._viewport_width(), float(QApplication.primaryScreen().geometry().width()))

    def test_a_menu_of_101_items_is_chromiums_box(self):
        d = self.make(scrolling=True)
        self.open(d)
        x, y, w, h = self.where(d, d.menu_box())
        self.assertEqual((x, y, w), (20.0, 57.0, 194.0))
        self.assertAlmostEqual(h, 224.39, delta=0.1)
        self.assertEqual(self.where(d, d.item_rect(0)), (21.0, 57.0, 182.0, 36.0))
        self.assertEqual(self.where(d, d.item_rect(1))[1], 93.0)

    def test_the_default_menu_is_as_tall_as_its_items(self):
        d = self.make(LANGS[:6])
        self.assertEqual(d.menu_box().height(), 6 * 37 + 1)
        self.assertEqual(d.menu_box().width(), 196.0)
        self.open(d)
        self.assertEqual((d.max_scroll(), d.item_rect(0).width()), (0.0, 194.0))
        self.assertIsNone(d._max_height())

    def test_a_menu_that_fits_has_no_scroll_bar_and_full_width_items(self):
        d = self.make(LANGS[:4], scrolling=True)
        self.open(d)
        self.assertFalse(d.has_scrollbar())
        self.assertEqual(d.item_rect(0).width(), 192.0)
        self.assertEqual(d.menu_box().height(), 4 * 36 + 1)

    def test_the_items_of_a_scrolling_dropdown_have_no_top_border(self):
        self.assertEqual(item_height(True), 36.0)
        self.assertEqual(item_height(False), 37.0)
        self.assertEqual(menu_height(3, True), 3 * 36 + 1)

    def test_max_menu_height_sets_the_cap_by_itself(self):
        d = self.make(max_menu_height=150)
        self.open(d)
        self.assertEqual(d.menu_box().height(), 150.0)
        self.assertTrue(d.has_scrollbar())

    def test_the_scroll_bar_takes_10_px_and_follows_the_site_css(self):
        d = self.make(LANGS[:30], scrolling=True)
        self.open(d)
        self.assertEqual(d.scrollbar_width(), 10.0)
        panel = d._panel
        track, thumb = panel.track_rect(), panel.thumb_rect()
        self.assertEqual(track.width(), 10.0)
        self.assertAlmostEqual(track.height(), d.viewport_height(), delta=0.5)
        self.assertAlmostEqual(thumb.height() / track.height(), d.viewport_height() / d.content_height(),
                               delta=0.01)
        self.assertEqual(EXTRA_TOKENS["scrollbarTrack"], "rgba(0, 0, 0, 0.1)")
        self.assertEqual(EXTRA_TOKENS["scrollbarThumb"], "rgba(0, 0, 0, 0.25)")


class ScrollingTest(Base):
    def test_a_reopen_scrolls_the_chosen_item_to_the_top_as_chromium_does(self):
        d = self.make(scrolling=True, value="l50")
        self.open(d)
        self.assertEqual(d.scroll_offset(), 1800.0)
        self.assertEqual(self.where(d, d.item_rect(50))[1], 57.0)

    def test_the_last_items_scroll_only_as_far_as_the_end(self):
        d = self.make(scrolling=True, value="l100")
        self.open(d)
        self.assertEqual(d.scroll_offset(), d.max_scroll())
        self.assertLessEqual(d.item_rect(100).bottom(), d.menu_box().bottom())

    def test_the_wheel_scrolls_100_px_a_notch_and_stops_at_the_ends(self):
        d = self.make(scrolling=True)
        self.open(d)
        self.wheel(d, -1)
        self.assertEqual(d.scroll_offset(), 100.0)
        self.wheel(d, 2)
        self.assertEqual(d.scroll_offset(), 0.0)
        self.wheel(d, 1)
        self.assertEqual(d.scroll_offset(), 0.0)
        self.wheel(d, -1000)
        self.assertEqual(d.scroll_offset(), d.max_scroll())

    def test_the_arrow_keys_keep_the_chosen_item_in_view(self):
        d = self.make(scrolling=True)
        self.open(d)
        for _ in range(12):
            self.key(d, "Down")
        r = d.item_rect(11)
        self.assertEqual(d.value(), "l11")
        self.assertGreaterEqual(r.top(), d.menu_box().top())
        self.assertLessEqual(r.bottom(), d.menu_box().bottom() + 0.5)
        self.assertGreater(d.scroll_offset(), 0.0)
        before = d.scroll_offset()
        for _ in range(3):
            self.key(d, "Up")
        self.assertEqual(d.scroll_offset(), before)        # still in view: no scroll
        for _ in range(9):
            self.key(d, "Up")
        self.assertEqual(d.value(), "l0")
        self.assertEqual(d.scroll_offset(), 0.0)

    def test_a_click_chooses_the_item_under_the_pointer_after_scrolling(self):
        d = self.make(scrolling=True)
        self.open(d)
        self.wheel(d, -3)                                   # 300 px: item 8 is at the top
        self.click_row(d, 10)
        self.assertEqual(d.value(), "l10")
        self.assertFalse(d.is_open())

    def test_the_hover_follows_the_pointer_in_a_scrolled_menu(self):
        d = self.make(scrolling=True)
        self.open(d)
        self.wheel(d, -3)
        c = d._panel.item_rect(10).center()
        QTest.mouseMove(d._panel, QPoint(round(c.x()), round(c.y())))
        QTest.mouseMove(d._panel, QPoint(round(c.x()) + 1, round(c.y())))
        self.assertEqual(d._panel.hover, 10)

    def test_the_thumb_is_dragged_and_the_track_pages(self):
        d = self.make(scrolling=True)
        self.open(d)
        panel = d._panel
        thumb = panel.thumb_rect()
        start = QPoint(round(thumb.center().x()), round(thumb.center().y()))
        QTest.mousePress(panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        QTest.mouseMove(panel, start + QPoint(0, 40))
        QTest.mouseRelease(panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           start + QPoint(0, 40))
        self.assertGreater(d.scroll_offset(), 0.0)
        self.assertTrue(d.is_open())                        # a drag does not choose
        before = d.scroll_offset()
        t = panel.track_rect()
        below = QPoint(round(t.center().x()), round(t.bottom()) - 3)
        QTest.mouseClick(panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, below)
        self.assertAlmostEqual(d.scroll_offset(), before + d.viewport_height(), delta=1.0)

    def test_set_items_shortens_the_scroll_range(self):
        d = self.make(scrolling=True, value="l90")
        self.open(d)
        d.set_items(LANGS[:20], "l15")
        self.assertLessEqual(d.scroll_offset(), d.max_scroll())

    def test_the_menu_paints_the_scroll_bar_and_the_items_stop_before_it(self):
        d = self.make(scrolling=True)
        self.open(d)
        img = QImage(d._panel.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        d._panel.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        t = d._panel.track_rect()
        track = img.pixelColor(round(t.center().x()), round(t.bottom()) - 4)
        self.assertAlmostEqual(track.red(), 230, delta=1)                  # rgba(0,0,0,.1) over white
        thumb = d._panel.thumb_rect()
        c = img.pixelColor(round(thumb.center().x()), round(thumb.center().y()))
        self.assertLess(c.red(), track.red())                              # the thumb is darker


class UpwardTest(Base):
    ITEMS = [(f"Item {i}", str(i)) for i in range(6)]

    def test_it_opens_upward_when_it_does_not_fit_below_as_chromium_does(self):
        d = self.make(self.ITEMS, y=320)
        self.open(d)
        self.assertTrue(d.is_upward())
        self.assertEqual(self.where(d, d.menu_box()), (20.0, 98.0, 196.0, 223.0))
        self.assertEqual(self.where(d, d.item_rect(0)), (21.0, 99.0, 194.0, 37.0))
        self.assertEqual(d.state(), "open-focus")

    def test_it_opens_downward_when_it_fits(self):
        d = self.make(self.ITEMS, y=100)
        self.open(d)
        self.assertFalse(d.is_upward())
        self.assertEqual(self.where(d, d.menu_box())[1], 57.0 + 80.0)

    def test_the_side_is_decided_at_each_open(self):
        d = self.make(self.ITEMS, y=320)
        self.open(d)
        self.assertTrue(d.is_upward())
        d.close_menu()
        self.settle(d)
        d.move(20 - 6, 100 - 6)
        self.open(d)
        self.assertFalse(d.is_upward())

    def test_the_radii_the_borders_and_the_shadows_flip(self):
        up, down = resolve_menu(open_=True, upward=True), resolve_menu(open_=True)
        self.assertEqual((up.radius, up.border), ((4.0, 4.0, 0.0, 0.0), (1.0, 1.0, 0.0, 1.0)))
        self.assertEqual((down.radius, down.border), ((0.0, 0.0, 4.0, 4.0), (0.0, 1.0, 1.0, 1.0)))
        self.assertEqual((up.shadow.y, up.shadow.blur, round(up.shadow.colour.alphaF(), 2)),
                         (-2.0, 3.0, 0.08))
        self.assertEqual(resolve_root(open_=True, upward=True).radius, (0.0, 0.0, 4.0, 4.0))
        self.assertEqual(resolve_root(open_=True).radius, (4.0, 4.0, 0.0, 0.0))

    def test_an_open_upward_box_has_the_upward_shadow(self):
        d = self.make(self.ITEMS, y=320)
        d.clearFocus()
        d.open()                                            # open without the focus: the raised shadow
        self.settle(d)
        [shadow] = d.current_shadows()
        self.assertEqual((shadow.y, shadow.blur, round(shadow.colour.alphaF(), 2)), (0.0, 3.0, 0.08))
        d._hovered = True                                   # `.upward.active:hover`: .05
        d._restyle()
        self.settle(d)
        self.assertEqual(round(d.current_shadows()[0].colour.alphaF(), 2), 0.05)

    def test_the_box_is_not_covered_by_the_menu(self):
        d = self.make(self.ITEMS, y=320)
        self.open(d)
        self.assertLessEqual(d.menu_box().bottom(), d.box_rect().top() + 1.0)
        self.assertGreater(d.menu_box().height(), 0.0)

    def test_a_menu_that_fits_neither_side_is_kept_inside_the_window(self):
        d = self.make(LANGS, y=100, height=300)             # 101 items, 300 px: room below 162, above 101
        self.open(d)
        win = d.window()
        _, top, _, height = self.where(d, d.menu_box())
        bottom = top + height
        self.assertGreaterEqual(top, 0.0)
        self.assertLessEqual(bottom, win.height())
        self.assertFalse(d.is_upward())                     # there is more room below
        self.assertTrue(d.has_scrollbar())                  # so the menu scrolls, though not `scrolling`

    def test_it_goes_where_there_is_more_room_when_neither_side_fits(self):
        d = self.make(LANGS, y=240, height=300)
        self.open(d)
        self.assertTrue(d.is_upward())
        self.assertGreaterEqual(self.where(d, d.menu_box())[1], 0.0)

    def test_an_explicit_side_with_no_room_at_all_gives_way_to_the_other(self):
        d = self.make(self.ITEMS, y=20, direction="upward")     # 21 px above: not even one item
        self.open(d)
        self.assertFalse(d.is_upward())
        self.assertGreaterEqual(self.where(d, d.menu_box())[1], 0.0)

    def test_an_explicit_direction_is_kept(self):
        d = self.make(self.ITEMS, y=320, direction="downward")
        self.open(d)
        self.assertFalse(d.is_upward())
        _, top, _, height = self.where(d, d.menu_box())
        self.assertLessEqual(top + height, 420.0)               # kept inside the window
        d2 = self.make(self.ITEMS, y=200, direction="upward")
        self.open(d2)
        self.assertTrue(d2.is_upward())
        self.assertGreaterEqual(self.where(d2, d2.menu_box())[1], 0.0)

    def test_an_unknown_direction_is_an_error(self):
        with self.assertRaises(ValueError):
            Dropdown([("a", "a")], direction="sideways")

    def test_the_keys_and_the_clicks_work_in_an_upward_menu(self):
        d = self.make(self.ITEMS, y=320)
        self.open(d)
        self.key(d, "Down")
        self.key(d, "Down")
        self.assertEqual(d.value(), "1")
        self.click_row(d, 4)
        self.assertEqual((d.value(), d.is_open()), ("4", False))

    def test_a_menu_with_the_default_downward_room_is_unchanged(self):
        d = self.make(self.ITEMS, y=20)
        self.open(d)
        _, y, _, h = self.where(d, d.menu_box())
        self.assertEqual((y, h), (57.0, 6 * 37 + 1))


class LengthTest(unittest.TestCase):
    def test_length_reads_the_tier_tokens(self):
        self.assertAlmostEqual(length(EXTRA_TOKENS["menuMaxHeightComputer"]), 224.4, delta=0.01)


if __name__ == "__main__":
    unittest.main()
