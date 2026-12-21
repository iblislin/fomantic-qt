# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.dropdown: a dropdown inside a labeled input (issue #41).

Read in headless Chromium on Fomantic-UI 2.9.4, with `<div class="ui labeled input"><div
class="ui label">http://</div><div class="ui selection dropdown">`: the label is 64.3 px wide
(2 x 11.662 px padding and the text) and 37 px for an icon (`ui icon label`), as tall as the box
(38 px), with the grey fill rgb(232,232,232) and the 4 px radius on its outer corners. The
dropdown follows it at the label's right edge, keeps its 196 px width, and has a square left side
(radius 0 on both left corners) and a transparent left border (`border-left-color: transparent`)
in every state. An open one has the radius `0 4px 0 0`. A `ui right labeled input` mirrors it:
the label after the dropdown, which has a square right side and a transparent right border. The
open menu is as wide as the dropdown and starts at its left edge.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt.dropdown import Dropdown, measure
from tests.qt_cleanup import QtCleanup

FRUIT = ["Apple", "Banana", "Blueberry"]


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, **kw):
        win = QWidget()
        win.resize(700, 500)
        win.setStyleSheet("background: #fff")
        self.track(win)
        d = Dropdown(FRUIT, "Choose", None, win, **kw)
        d.resize(d.sizeHint())
        d.move(14, 14)
        win.show()
        QApplication.processEvents()
        d.clearFocus()
        win.setFocus()
        QApplication.processEvents()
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


class GeometryTest(Base):
    def test_a_text_label_is_on_the_left_and_the_box_follows_it(self):
        d = self.make(label="http://")
        lr, b = d.label_rect(), d.box_rect()
        self.assertEqual((lr.x(), lr.y(), lr.width(), lr.height()), (6.0, 6.0, 64.0, 38.0))
        self.assertEqual((b.x(), b.y(), b.width(), b.height()), (70.0, 6.0, 196.0, 38.0))

    def test_an_icon_label_is_37_px_wide(self):
        d = self.make(label_icon="search")
        self.assertEqual((d.label_rect().width(), d.box_rect().x()), (37.0, 43.0))

    def test_the_label_on_the_right_comes_after_the_box(self):
        d = self.make(label="kg", label_side="right")
        lr, b = d.label_rect(), d.box_rect()
        self.assertEqual((b.x(), b.width()), (6.0, 196.0))
        self.assertEqual((lr.x(), lr.width(), lr.height()), (b.right(), 37.0, 38.0))

    def test_the_size_hint_counts_the_label(self):
        plain = self.make()
        d = self.make(label="http://")
        self.assertEqual(d.sizeHint().width(), plain.sizeHint().width() + 64)
        self.assertEqual(d.sizeHint().height(), plain.sizeHint().height())

    def test_a_wider_widget_gives_the_extra_room_to_the_box(self):
        d = self.make(label="http://")
        d.resize(d.width() + 100, d.height())
        self.assertEqual((d.label_rect().width(), d.box_rect().width()), (64.0, 296.0))

    def test_the_menu_is_as_wide_as_the_box_and_starts_at_its_left_edge(self):
        d = self.make(label="http://")
        d.open()
        self.settle(d)
        m, b = d.menu_box(), d.box_rect()
        self.assertEqual((m.x(), m.width()), (b.x(), b.width()))

    def test_without_a_label_nothing_changes(self):
        d = self.make()
        self.assertIsNone(d.label_rect())
        self.assertEqual((d.label_width(), d.box_rect().x(), d.box_rect().width()), (0.0, 6.0, 196.0))
        self.assertIsNone(d.root_box().side_colors)

    def test_a_label_holds_text_or_an_icon_on_the_left_or_the_right(self):
        with self.assertRaises(ValueError):
            Dropdown(FRUIT, label="a", label_icon="search")
        with self.assertRaises(ValueError):
            Dropdown(FRUIT, label="a", label_side="top")
        with self.assertRaises(ValueError):
            Dropdown(FRUIT, label_icon="no-such-icon")

    def test_a_click_on_the_label_does_nothing(self):
        d = self.make(label="http://")
        QTest.mouseClick(d, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(20, 25))
        QApplication.processEvents()
        self.assertFalse(d.is_open())
        QTest.mouseClick(d, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(150, 25))
        QApplication.processEvents()
        self.assertTrue(d.is_open())


class SetterTest(Base):
    def test_set_label_icon_changes_the_label_in_place(self):
        d = self.make(label="http://")
        d.set_label_icon("search")
        self.assertEqual((d.label_icon, d.label_text, d.label_width(), d.box_rect().x()),
                         ("search", None, 37.0, 43.0))
        self.assertEqual(d.sizeHint().width(), self.make(label_icon="search").sizeHint().width())

    def test_set_label_changes_the_text_and_replaces_an_icon(self):
        d = self.make(label_icon="search")
        d.set_label("http://")
        self.assertEqual((d.label_icon, d.label_text, d.label_width()), (None, "http://", 64.0))

    def test_a_label_can_be_added_and_taken_away(self):
        d = self.make()
        d.set_label("kg")
        self.assertTrue(d.has_label())
        self.assertEqual(d.box_rect().x(), 6.0 + d.label_width())
        d.set_label(None)
        self.assertEqual((d.has_label(), d.box_rect().x(), d.label_width()), (False, 6.0, 0.0))
        d.set_label_icon("search")
        d.set_label_icon(None)
        self.assertFalse(d.has_label())

    def test_a_wrong_icon_name_raises_and_changes_nothing(self):
        d = self.make(label="http://")
        with self.assertRaises(ValueError):
            d.set_label_icon("no-such-icon")
        self.assertEqual((d.label_text, d.label_icon), ("http://", None))

    def test_the_size_hint_and_the_picture_follow(self):
        d = self.make(label="http://")
        before = self.picture(d)
        hint = d.sizeHint().width()
        d.set_label("a longer label")
        self.assertGreater(d.sizeHint().width(), hint)
        d.set_label("http://")
        self.assertEqual(d.sizeHint().width(), hint)
        self.assertEqual(self.picture(d), before)

    def test_an_open_menu_and_the_editor_follow_the_new_width(self):
        d = self.make(label="http://", search=True)
        d.open()
        self.settle(d)
        d.set_label_icon("search")
        self.settle(d)
        m, b = d.menu_box(), d.box_rect()
        self.assertEqual((m.x(), m.width()), (b.x(), b.width()))
        self.assertGreaterEqual(d._edit.geometry().left(), b.left() + 14)


class LookTest(Base):
    def test_the_box_has_square_corners_and_no_border_at_the_label(self):
        d = self.make(label="http://")
        box = d.root_box()
        self.assertEqual(box.radius, (0.0, 4.0, 4.0, 0.0))
        self.assertEqual(box.border_colors[3].alpha(), 0)
        self.assertEqual(box.border_colors[0].alpha(), box.border_colors[1].alpha())     # the others stay

    def test_the_right_label_squares_the_right_side(self):
        d = self.make(label="kg", label_side="right")
        box = d.root_box()
        self.assertEqual(box.radius, (4.0, 0.0, 0.0, 4.0))
        self.assertEqual((box.border_colors[1].alpha(), box.border_colors[3].alpha() > 0), (0, True))

    def test_an_open_box_has_the_radius_0_4_0_0(self):
        d = self.make(label="http://")
        d.open()
        self.settle(d)
        self.assertEqual(d.root_box().radius, (0.0, 4.0, 0.0, 0.0))

    def test_the_seam_stays_clear_in_every_state(self):
        for state in ("focus", "open", "error", "hover"):
            with self.subTest(state):
                d = self.make(label="http://", error=state == "error")
                if state == "focus":
                    d.setFocus(Qt.FocusReason.TabFocusReason)
                elif state == "open":
                    d.open()
                elif state == "hover":
                    d._hovered = True
                self.settle(d)
                self.assertEqual(d.root_box().border_colors[3].alpha(), 0)
                self.assertGreater(d.root_box().border_colors[0].alpha(), 0)

    def test_the_seam_is_painted_as_nothing(self):
        d = self.make(label="http://", error=True)
        d.setFocus(Qt.FocusReason.TabFocusReason)
        self.settle(d)
        img = self.picture(d)
        left = d.box_rect().left()
        for y in (20, 25, 30):                  # the left border column of the box, mid height
            self.assertNotEqual(img.pixelColor(round(left), y).name(), "#e0b4b4")
        self.assertEqual(img.pixelColor(round(left) + 40, 6).name(), "#e0b4b4")   # the top border stays

    def test_the_label_has_chromiums_fill_and_corners(self):
        d = self.make(label="http://")
        img = self.picture(d)
        self.assertEqual(img.pixelColor(10, 25).name(), "#e8e8e8")
        self.assertEqual(img.pixelColor(6, 6).alpha(), 0)          # the outer top left corner is round
        self.assertEqual(img.pixelColor(69, 6).name(), "#e8e8e8")      # the inner corner is square

    def test_the_label_is_not_dimmed_by_a_disabled_dropdown(self):
        d = self.make(label="http://")
        before = self.picture(d).copy(6, 6, 64, 38)
        d.setEnabled(False)
        self.settle(d)
        self.assertEqual(self.picture(d).copy(6, 6, 64, 38), before)

    def test_the_label_text_and_icon_are_drawn(self):
        text = self.picture(self.make(label="http://")).copy(6, 6, 64, 38)
        blank = self.picture(self.make(label=" ")).copy(6, 6, 64, 38)
        self.assertNotEqual(text, blank)
        icon = self.picture(self.make(label_icon="search")).copy(6, 6, 37, 38)
        self.assertTrue(any(icon.pixelColor(x, y).lightness() < 150
                            for x in range(37) for y in range(38)))

    def test_measure_reports_the_label(self):
        m = measure(self.make(label="http://"))
        lab = m["parts"]["label"]
        self.assertEqual((lab["rect"]["x"], lab["rect"]["width"]), (6.0, 64.0))
        self.assertEqual(lab["style"]["backgroundColor"], "rgba(232, 232, 232, 1)")
        self.assertEqual(m["box"]["x"], 70.0)

    def test_a_search_dropdown_keeps_its_editor_on_the_box(self):
        d = self.make(label="http://", search=True)
        er = d._edit.geometry()
        self.assertGreaterEqual(er.left(), d.box_rect().left() + 14)
        self.assertLessEqual(er.right(), d.box_rect().right())


if __name__ == "__main__":
    unittest.main()
