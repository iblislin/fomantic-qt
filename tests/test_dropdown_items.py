# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.dropdown: per-item disabled state and tooltip, set_items, hidden items, the error
state and type-ahead (issue #43).

The reference values were read in headless Chromium on Fomantic-UI 2.9.4: an error dropdown has
the fill #fff6f6, the border #e0b4b4 and the text #9f3a38 in every state; the menu keeps the
visible or focus border when the dropdown is open or focused; the items are #9f3a38 with the
hover fill #fbe7e7 and the chosen fill #fdcfcf; an open box with a value keeps its visible text
colour. A `.disabled.item` has opacity 0.45 and `pointer-events: none`, and the letter keys walk
the items as `selectedLetter` does (b, b, b over Banana, Blueberry gives Banana, Blueberry,
Banana).
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt.dropdown import (Dropdown, DropdownItem, resolve_item, resolve_menu,
                                  resolve_root)
from tests.qt_cleanup import QtCleanup

FRUIT = [("Apple", "a"), ("Banana", "b"), ("Blueberry", "bb"), ("Cherry", "c"), ("Date", "d")]


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, items=None, **kw):
        win = QWidget()
        win.resize(500, 400)
        self.track(win)
        d = Dropdown(items or FRUIT, "Choose", None, win, **kw)
        d.move(20, 20)
        win.show()
        QApplication.processEvents()
        self.changes = []
        d.changed.connect(self.changes.append)
        return d

    def settle(self, d):
        for t in d.tracks():
            t.anim.setCurrentTime(t.anim.duration())
        QApplication.processEvents()

    def key(self, d, name, text=""):
        if text:
            QTest.keyClick(d, text)
        else:
            QTest.keyClick(d, getattr(Qt.Key, f"Key_{name}"))
        QApplication.processEvents()

    def open(self, d):
        d.setFocus(Qt.FocusReason.TabFocusReason)
        d.open()
        self.settle(d)

    def at(self, d, row):
        c = d._panel.item_rect(row).center()
        return QPoint(round(c.x()), round(c.y()))

    def hover(self, d, row):
        QTest.mouseMove(d._panel, self.at(d, row))
        QTest.mouseMove(d._panel, self.at(d, row) + QPoint(1, 0))
        QApplication.processEvents()

    def click_row(self, d, row):
        QTest.mouseClick(d._panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         self.at(d, row))
        QApplication.processEvents()


class DisabledItemTest(Base):
    def test_a_disabled_item_is_faded_and_never_hovered(self):
        s = resolve_item(disabled=True)
        self.assertEqual(s.opacity, 0.45)
        self.assertEqual(resolve_item(hover=True, disabled=True).background.alpha(), 0)
        self.assertEqual(resolve_item().opacity, 1.0)

    def test_items_can_be_given_as_disabled_from_the_start(self):
        d = self.make([DropdownItem("One", "1"), DropdownItem("Two", "2", disabled=True,
                                                               tooltip="Needs a GPU")])
        self.assertTrue(d.item("2").disabled)
        self.assertEqual(d.item("2").tooltip, "Needs a GPU")
        self.assertEqual(d.items(), [("One", "1"), ("Two", "2")])

    def test_the_arrow_keys_skip_a_disabled_item(self):
        d = self.make(FRUIT)
        d.set_item_disabled("b", True)
        d.set_item_disabled("bb")
        self.open(d)
        self.key(d, "Down")
        self.assertEqual(d.value(), "a")
        self.key(d, "Down")
        self.assertEqual(d.value(), "c")            # Banana and Blueberry are skipped
        self.key(d, "Up")
        self.assertEqual(d.value(), "a")
        self.key(d, "Up")
        self.assertEqual(d.value(), "a")            # nothing before it: nothing happens

    def test_a_click_on_a_disabled_item_does_nothing_and_the_menu_stays_open(self):
        d = self.make(FRUIT)
        d.set_item_disabled("b", True)
        self.open(d)
        self.click_row(d, 1)
        self.assertTrue(d.is_open())
        self.assertEqual((d.value(), self.changes), ("", []))
        self.click_row(d, 0)                        # an enabled one still works
        self.assertEqual(d.value(), "a")
        self.assertFalse(d.is_open())

    def test_a_disabled_item_does_not_show_the_hover(self):
        d = self.make(FRUIT)
        d.set_item_disabled("b", True)
        self.open(d)
        self.hover(d, 1)
        self.assertEqual(d._panel.hover, -1)
        self.hover(d, 0)
        self.assertEqual(d._panel.hover, 0)

    def test_the_tooltip_says_why_and_follows_the_item_under_the_pointer(self):
        d = self.make(FRUIT)
        d.set_item_disabled("b", True, "Install the model first")
        d.set_item_tooltip("c", "Slower")
        self.open(d)
        self.hover(d, 1)
        self.assertEqual(d._panel.toolTip(), "Install the model first")   # over the disabled item
        self.hover(d, 2)
        self.assertEqual(d._panel.toolTip(), "")                           # Blueberry has none
        self.hover(d, 3)
        self.assertEqual(d._panel.toolTip(), "Slower")

    def test_a_disabled_item_is_painted_faded(self):
        d = self.make(FRUIT)
        d.set_item_disabled("b", True)
        self.open(d)
        img = QImage(d._panel.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        d._panel.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)

        def darkest(row):
            r = d._panel.item_rect(row)
            return min(img.pixelColor(x, y).lightness()
                       for x in range(int(r.left()), int(r.left()) + 80)
                       for y in range(int(r.top()), int(r.bottom())))
        self.assertGreater(darkest(1), darkest(0) + 40)       # the text of a faded item is lighter

    def test_enabling_it_again_restores_it(self):
        d = self.make(FRUIT)
        d.set_item_disabled("b", True)
        d.set_item_disabled("b", False)
        self.assertFalse(d.item("b").disabled)
        self.open(d)
        self.key(d, "Down")
        self.key(d, "Down")
        self.assertEqual(d.value(), "b")


class HiddenItemTest(Base):
    def test_a_hidden_item_is_not_in_the_menu(self):
        d = self.make(FRUIT)
        before = d.menu_box().height()
        d.set_item_hidden("bb")
        self.assertEqual(d.visible_count(), 4)
        self.assertEqual(d.count(), 5)
        self.assertEqual(d.menu_box().height(), before - 37)
        self.assertTrue(d.item_rect(2).isEmpty())
        self.open(d)
        self.assertEqual(d._panel.height(), round(d.menu_box().height()) + 12)

    def test_the_keys_and_the_clicks_follow_the_rows(self):
        d = self.make(FRUIT)
        d.set_item_hidden("b")
        self.open(d)
        self.key(d, "Down")
        self.key(d, "Down")
        self.assertEqual(d.value(), "bb")           # Banana is hidden
        self.click_row(d, 3)                        # the rows are Apple, Blueberry, Cherry, Date
        self.assertEqual(d.value(), "d")

    def test_a_hidden_item_that_is_chosen_keeps_its_text(self):
        d = self.make(FRUIT)
        d.set_value("c")
        d.set_item_hidden("c")
        self.assertEqual((d.value(), d.text()), ("c", "Cherry"))

    def test_an_item_comes_back(self):
        d = self.make(FRUIT)
        d.set_item_hidden("c")
        d.set_item_hidden("c", False)
        self.assertEqual(d.visible_count(), 5)
        self.assertFalse(d.item_rect(3).isEmpty())


class SetItemsTest(Base):
    def test_the_items_are_replaced_in_the_widget_that_exists(self):
        d = self.make(FRUIT)
        d.set_value("c")
        self.open(d)
        panel = d._panel
        d.set_items([("Cherry", "c"), ("Fig", "f")])
        self.assertIs(d._panel, panel)
        self.assertEqual(d.items(), [("Cherry", "c"), ("Fig", "f")])
        self.assertEqual((d.value(), d.chosen_index()), ("c", 0))   # the value stays
        self.assertEqual(d.menu_box().height(), 2 * 37 + 1)
        self.assertEqual(panel.height(), 2 * 37 + 1 + 12)           # an open menu is laid out again
        self.assertEqual(self.changes, ["c"])                        # only the value set above

    def test_a_value_that_is_gone_clears_the_choice_and_says_so(self):
        d = self.make(FRUIT)
        d.set_value("c")
        self.changes.clear()
        d.set_items([("Fig", "f")])
        self.assertEqual((d.value(), d.chosen_index(), d.text()), ("", -1, "Choose"))
        self.assertEqual(self.changes, [""])

    def test_a_value_can_be_chosen_with_the_new_items(self):
        d = self.make(FRUIT)
        self.changes.clear()
        d.set_items([("Fig", "f"), ("Lime", "l")], value="l")
        self.assertEqual((d.value(), self.changes), ("l", ["l"]))
        with self.assertRaises(ValueError):
            d.set_items([("Fig", "f")], value="zzz")

    def test_the_items_can_be_empty_and_the_size_hint_follows_the_text(self):
        d = self.make(FRUIT)
        d.set_items([])
        self.assertEqual((d.count(), d.visible_count()), (0, 0))
        d.set_items([("A very long item text, longer than the minimum width of the box", "x")], "x")
        self.assertGreater(d.sizeHint().width(), 300)

    def test_the_flags_come_with_the_new_items(self):
        d = self.make(FRUIT)
        d.set_items([DropdownItem("One", "1", disabled=True, tooltip="no"),
                     DropdownItem("Two", "2", hidden=True), ("Three", "3")])
        self.assertTrue(d.item("1").disabled)
        self.assertEqual(d.visible_count(), 2)

    def test_the_constructor_still_wants_an_item(self):
        with self.assertRaises(ValueError):
            Dropdown([])


class ErrorTest(Base):
    def test_the_error_colours_are_the_ones_chromium_reads(self):
        for state in (dict(), dict(focus=True), dict(hover=True), dict(open_=True)):
            r = resolve_root(error=True, **state)
            self.assertEqual(r.background.name(), "#fff6f6", state)
            self.assertEqual(r.border_color.name(), "#e0b4b4", state)
            self.assertEqual(r.icon_color.name(), "#9f3a38", state)
            self.assertEqual(r.text_color.name(), "#9f3a38", state)
        self.assertEqual(resolve_root(error=True, has_value=True).text_color.name(), "#9f3a38")
        # open with a value: the more specific `.visible > .text:not(.default)` rule wins
        open_text = resolve_root(error=True, open_=True, has_value=True).text_color
        self.assertEqual((open_text.red(), round(open_text.alphaF(), 1)), (0, 0.8))

    def test_the_normal_colours_are_untouched(self):
        r = resolve_root()
        self.assertEqual((r.background.name(), r.icon_color.name()), ("#ffffff", "#000000"))

    def test_the_menu_border_is_the_error_one_until_the_box_is_open_or_focused(self):
        self.assertEqual(resolve_menu(error=True).border_color.name(), "#e0b4b4")
        self.assertEqual(resolve_menu(focus=True, error=True).border_color.name(), "#96c8da")
        self.assertEqual(resolve_menu(open_=True, error=True).border_color.name(), "#96c8da")

    def test_the_items_of_an_error_dropdown(self):
        plain = resolve_item()
        e = resolve_item(error=True)
        self.assertEqual((e.color.name(), plain.color.alpha()), ("#9f3a38", 222))
        self.assertEqual(resolve_item(hover=True, error=True).background.name(), "#fbe7e7")
        chosen = resolve_item(chosen=True, error=True)
        self.assertEqual((chosen.background.name(), chosen.color.name(), chosen.weight),
                         ("#fdcfcf", "#9f3a38", 700))

    def test_set_error_changes_the_painted_box(self):
        d = self.make(FRUIT)
        self.settle(d)

        def corner():
            img = QImage(d.size(), QImage.Format.Format_ARGB32)
            img.fill(0)
            d.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
            return img.pixelColor(30, 20).name()
        normal = corner()
        d.set_error(True)
        self.settle(d)
        self.assertTrue(d.error)
        self.assertEqual((normal, corner()), ("#ffffff", "#fff6f6"))
        d.set_error(False)
        self.settle(d)
        self.assertEqual(corner(), "#ffffff")

    def test_the_constructor_takes_error(self):
        self.assertTrue(self.make(FRUIT, error=True).error)

    def test_an_open_error_menu_paints_its_items_red(self):
        d = self.make(FRUIT, error=True)
        d.set_value("b")
        self.open(d)
        img = QImage(d._panel.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        d._panel.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        r = d._panel.item_rect(1)
        self.assertEqual(img.pixelColor(int(r.right()) - 8, int(r.top()) + 12).name(), "#fdcfcf")


class TypeAheadTest(Base):
    ITEMS = [("Apple", "a"), ("Banana", "b"), ("Blueberry", "bb"), ("Cherry", "c"), ("Date", "d")]

    def test_the_letters_walk_the_items_that_start_with_them_as_chromium_does(self):
        d = self.make(self.ITEMS)
        d.setFocus(Qt.FocusReason.TabFocusReason)
        seen = []
        for _ in range(3):
            self.key(d, "B", "b")
            seen.append(d.text())
        self.assertEqual(seen, ["Banana", "Blueberry", "Banana"])       # a wrap to the first
        self.key(d, "X", "x")
        self.assertEqual(d.text(), "Banana")                            # no item: nothing happens

    def test_it_chooses_while_closed_and_emits_changed(self):
        d = self.make(self.ITEMS)
        d.setFocus(Qt.FocusReason.TabFocusReason)
        self.key(d, "C", "c")
        self.assertEqual((d.value(), d.is_open(), self.changes), ("c", False, ["c"]))

    def test_it_chooses_while_open_too(self):
        d = self.make(self.ITEMS)
        self.open(d)
        self.key(d, "D", "d")
        self.assertEqual((d.value(), d.is_open()), ("d", True))

    def test_it_ignores_case_and_the_disabled_items(self):
        d = self.make(self.ITEMS)
        d.set_item_disabled("b", True)
        d.setFocus(Qt.FocusReason.TabFocusReason)
        self.key(d, "B", "B")
        self.assertEqual(d.value(), "bb")

    def test_it_skips_a_hidden_item_and_ignores_keys_with_modifiers(self):
        d = self.make(self.ITEMS)
        d.set_item_hidden("a")
        d.setFocus(Qt.FocusReason.TabFocusReason)
        self.key(d, "A", "a")
        self.assertEqual(d.value(), "")
        QTest.keyClick(d, "c", Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(d.value(), "")
        QTest.keyClick(d, "c")
        self.assertEqual(d.value(), "c")

    def test_the_other_keys_still_work(self):
        d = self.make(self.ITEMS)
        d.setFocus(Qt.FocusReason.TabFocusReason)
        self.key(d, "Down")
        self.assertTrue(d.is_open())
        self.key(d, "Space")
        self.assertTrue(d.is_open())


if __name__ == "__main__":
    unittest.main()
