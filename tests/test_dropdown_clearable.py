# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.dropdown: `.ui.clearable.dropdown` (the module's `clearable: true`).

Read in headless Chromium on Fomantic-UI 2.9.4, with the value `Banana` in a 196 x 38 box at
(20, 20): the module adds `<i class="remove icon">`, a 22 px square (12 px font, 11 px of padding)
at x 166.42, y 21, that is the right of the caret's box by 3em of its own font; it has opacity .5
and 1 under the pointer (0.1 s ease), and it is hidden when the value is empty or the dropdown is
disabled. The glyph's ink is an 8.25 px square 11 px and 12.4 px from the icon box's left and top
edges. The text of a box with a value has `margin-right: 1.5em` (21 px). A click on the icon
empties the value and the text; the menu does not open. The module has no key that clears a
single selection: Backspace and Delete change nothing, with a search box too (they edit its text).
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt.dropdown import Dropdown, measure
from tests.qt_cleanup import QtCleanup

FRUIT = ["Apple", "Banana", "Blueberry", "Cherry", "Orange"]


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, items=FRUIT, value="Banana", **kw):
        win = QWidget()
        win.resize(700, 400)
        win.setStyleSheet("background: #fff")
        self.track(win)
        kw.setdefault("clearable", True)
        kw.setdefault("viewport_width", 1280)
        d = Dropdown(items, "Choose", value, win, **kw)
        d.resize(d.sizeHint())
        d.move(14, 14)
        win.show()
        d.clearFocus()
        win.setFocus()
        QApplication.processEvents()
        self.changes = []
        d.changed.connect(self.changes.append)
        return d

    def settle(self, d):
        for t in d.tracks():
            t.anim.setCurrentTime(t.anim.duration())
        QApplication.processEvents()

    def picture(self, d):
        img = QImage(d.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        d.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img

    def move_to(self, d, point):
        ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(point), QPointF(d.mapToGlobal(point)),
                         Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(d, ev)
        self.settle(d)

    def click_at(self, d, pos):
        QTest.mouseClick(d, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(pos.x()), round(pos.y())))
        QApplication.processEvents()

    def dark(self, d, rect):
        img = self.picture(d)
        return sum(255 - img.pixelColor(x, y).lightness()
                   for x in range(int(rect.left()), int(rect.right()) + 1)
                   for y in range(int(rect.top()), int(rect.bottom()) + 1))


class GeometryTest(Base):
    def test_the_icon_box_is_chromiums(self):
        r = self.make().clear_rect()
        o = 6.0                                      # the box inside the widget
        self.assertAlmostEqual(r.x() - o, 146.4286, places=3)       # 166.42 - 20
        self.assertEqual((r.y() - o, r.width(), r.height()), (1.0, 22.0, 22.0))

    def test_the_ink_is_an_8_25_px_square_at_11_and_12_4(self):
        d = self.make()
        r, ink = d.clear_rect(), d.clear_ink_rect()
        self.assertEqual((ink.width(), ink.height()), (8.25, 8.25))
        self.assertEqual((ink.x() - r.x(), ink.y() - r.y()), (11.0, 12.375))

    def test_the_icon_box_overlaps_the_caret_box_by_5_px_as_in_chromium(self):
        d = self.make()        # 188.42 against 183.42 there
        self.assertAlmostEqual(d.clear_rect().right() - d.icon_rects()[0].left(), 5.0, places=3)

    def test_the_text_of_a_box_with_a_value_has_a_1_5em_margin(self):
        long = "x" * 24
        plain = self.make([long], value=long, clearable=False)
        clear = self.make([long], value=long)
        self.assertEqual(clear.sizeHint().width() - plain.sizeHint().width(), 21)
        empty = self.make(FRUIT, value=None)
        self.assertEqual(empty.sizeHint(), self.make(FRUIT, value=None, clearable=False).sizeHint())

    def test_the_ink_is_where_the_picture_has_it(self):
        d = self.make()
        ink = d.clear_ink_rect()
        img = self.picture(d)
        dark = [(x, y) for x in range(int(ink.left()) - 3, int(ink.right()) + 4)
                for y in range(int(ink.top()) - 3, int(ink.bottom()) + 4)
                if img.pixelColor(x, y).lightness() < 235]
        xs, ys = [x for x, _ in dark], [y for _, y in dark]
        self.assertAlmostEqual(min(xs), ink.left(), delta=1.0)
        self.assertAlmostEqual(max(xs) + 1, ink.right(), delta=1.0)
        self.assertAlmostEqual(min(ys), ink.top(), delta=1.0)
        self.assertAlmostEqual(max(ys) + 1, ink.bottom(), delta=1.0)


class ShowTest(Base):
    def test_it_shows_with_a_value_only(self):
        self.assertTrue(self.make().has_clear())
        self.assertFalse(self.make(value=None).has_clear())

    def test_a_dropdown_that_is_not_clearable_has_no_icon(self):
        d = self.make(clearable=False)
        self.assertFalse(d.has_clear())
        before = self.picture(d)
        d.set_clearable(True)
        self.assertTrue(d.has_clear())
        self.assertNotEqual(self.picture(d), before)
        d.set_clearable(False)
        self.assertEqual(self.picture(d), before)

    def test_a_disabled_dropdown_hides_it(self):
        d = self.make()
        d.setEnabled(False)
        self.assertFalse(d.has_clear())

    def test_the_icon_appears_when_a_value_is_chosen(self):
        d = self.make(value=None)
        before = self.picture(d)
        d.set_value("Cherry")
        self.assertTrue(d.has_clear())
        self.assertNotEqual(self.picture(d), before)

    def test_the_icon_is_half_dark_and_full_under_the_pointer(self):
        d = self.make()
        rect = d.clear_ink_rect()
        self.assertEqual(d._clear.value, 0.5)
        rest = self.dark(d, rect)
        c = d.clear_rect().center()
        self.move_to(d, QPoint(round(c.x()), round(c.y())))
        self.assertEqual(d._clear.value, 1.0)
        hover = self.dark(d, rect)
        self.assertGreater(hover, 1.6 * rest)
        self.move_to(d, QPoint(5, 5))
        self.assertEqual(d._clear.value, 0.5)
        self.assertEqual(self.dark(d, rect), rest)

    def test_the_fade_takes_a_tenth_of_a_second(self):
        d = self.make()
        self.assertEqual(d._clear.anim.duration(), 100)

    def test_an_error_dropdown_has_a_red_icon(self):
        d = self.make(error=True)
        ink = d.clear_ink_rect()
        img = self.picture(d)
        reds = [img.pixelColor(x, y) for x in range(int(ink.left()), int(ink.right()))
                for y in range(int(ink.top()), int(ink.bottom()))]
        c = min(reds, key=lambda q: q.lightness())
        self.assertGreater(c.red(), c.green() + 20)

    def test_measure_reports_it(self):
        d = self.make()
        self.assertEqual(measure(d)["parts"]["clear"]["rect"]["width"], 22.0)
        self.assertNotIn("clear", measure(self.make(value=None))["parts"])


class ClearingTest(Base):
    def test_a_click_on_the_icon_empties_the_box_and_does_not_open_the_menu(self):
        d = self.make()
        self.click_at(d, d.clear_rect().center())
        self.assertEqual((d.value(), d.text(), d.is_open(), d.has_clear()), ("", "Choose", False, False))
        self.assertEqual(self.changes, [""])

    def test_a_click_on_the_icon_of_an_open_menu_empties_it_and_leaves_it_open(self):
        d = self.make()
        d.setFocus(Qt.FocusReason.TabFocusReason)
        d.open()
        self.settle(d)
        self.click_at(d, d.clear_rect().center())
        self.assertEqual((d.value(), d.is_open()), ("", True))

    def test_a_click_elsewhere_in_the_box_still_opens_it(self):
        d = self.make()
        self.click_at(d, QPoint(40, 25))
        self.assertTrue(d.is_open())
        self.assertEqual(d.value(), "Banana")

    def test_clear_is_the_method_of_the_same_name(self):
        d = self.make()
        d.clear()
        self.assertEqual((d.value(), self.changes), ("", [""]))
        d.clear()                                           # nothing to clear: no second signal
        self.assertEqual(self.changes, [""])

    def test_clear_works_without_the_clearable_class(self):
        d = self.make(clearable=False)
        d.clear()
        self.assertEqual(d.value(), "")

    def test_the_menu_shows_no_chosen_item_after_it(self):
        d = self.make()
        d.clear()
        self.assertEqual(d.chosen_index(), -1)

    def test_the_text_of_a_search_box_goes_with_it(self):
        d = self.make(search=True)
        d.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClicks(d._edit, "ch")
        d.clear()
        self.assertEqual((d.search_text(), d.value()), ("", ""))

    def test_a_search_box_with_a_value_can_be_emptied_with_the_icon(self):
        d = self.make(search=True)
        self.click_at(d, d.clear_rect().center())
        self.assertEqual((d.value(), d.is_open()), ("", False))

    def test_the_editor_does_not_cover_the_icon(self):
        d = self.make(search=True)
        self.assertLessEqual(d._edit.geometry().right(), d.clear_rect().left() + 1)

    def test_backspace_and_delete_change_nothing_as_in_fomantic(self):
        for search in (False, True):
            with self.subTest(search=search):
                d = self.make(search=search)
                d.setFocus(Qt.FocusReason.TabFocusReason)
                d.open()
                target = d._edit if search else d
                for key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
                    QTest.keyClick(target, key)
                    QApplication.processEvents()
                self.assertEqual(d.value(), "Banana")
                self.assertEqual(self.changes, [])


if __name__ == "__main__":
    unittest.main()
