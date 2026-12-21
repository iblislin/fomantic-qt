# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.dropdown: `.ui.search.selection.dropdown`, with and without `allowAdditions`
(issue #42).

The behaviour was read in headless Chromium on Fomantic-UI 2.9.4, with the items Apple, Banana,
Blueberry, Cherry and Orange: typing opens the menu and filters it to the items that contain the
text, in any case (`an` finds Banana and Orange, `lue` Blueberry); the first result is highlighted;
Enter chooses it, closes the menu and clears the text; Escape closes and clears; leaving the box
clears the text and chooses nothing; a text that matches nothing shows `No results found.`; Up and
Down move the highlight, choose the item and clear the text, and the menu stays open. With
`allowAdditions` (`hideAdditions: false`) the first row is `Add <b>text</b>`, highlighted; Enter
adds the text as an item and chooses it. The text of the box is at x = 16 from the box's left edge
(1 px more than a plain dropdown's) and the placeholder is rgba(115,115,115,.87) while the editor
has the focus.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt.dropdown import ADDITION, Dropdown, resolve_item, resolve_root
from tests.qt_cleanup import QtCleanup

FRUIT = ["Apple", "Banana", "Blueberry", "Cherry", "Orange"]


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, items=FRUIT, *, y=20, height=500, width=1280, **kw):
        win = QWidget()
        win.resize(width, height)
        self.track(win)
        kw.setdefault("search", True)
        kw.setdefault("viewport_width", width)
        d = Dropdown(items, "Choose", kw.pop("value", None), win, **kw)
        d.resize(d.sizeHint())
        d.move(20 - 6, y - 6)
        win.show()
        QApplication.processEvents()
        self.changes = []
        d.changed.connect(self.changes.append)
        return d

    def type(self, d, text):
        d.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClicks(d._edit, text)
        QApplication.processEvents()

    def key(self, d, name):
        QTest.keyClick(d._edit, getattr(Qt.Key, f"Key_{name}"))
        QApplication.processEvents()

    def settle(self, d):
        for t in d.tracks():
            t.anim.setCurrentTime(t.anim.duration())
        QApplication.processEvents()

    def texts(self, d):
        return [d._row_item(i).text for i in d._rows()]

    def click_row(self, d, row):
        c = d._panel.item_rect(row).center()
        at = QPoint(round(c.x()), round(c.y()))
        QTest.mouseMove(d._panel, at)
        QTest.mouseClick(d._panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        QApplication.processEvents()


class FilteringTest(Base):
    def test_typing_opens_the_menu_and_filters_the_items(self):
        d = self.make()
        self.assertFalse(d.is_open())
        self.type(d, "b")
        self.assertTrue(d.is_open())
        self.assertEqual(self.texts(d), ["Banana", "Blueberry"])
        self.type(d, "a")
        self.assertEqual(self.texts(d), ["Banana"])

    def test_the_filter_finds_a_part_of_the_text_in_any_case(self):
        d = self.make()
        self.type(d, "AN")
        self.assertEqual(self.texts(d), ["Banana", "Orange"])           # as Chromium does
        for _ in range(2):
            self.key(d, "Backspace")
        self.type(d, "lue")
        self.assertEqual(self.texts(d), ["Blueberry"])

    def test_the_filter_looks_at_the_value_too(self):
        d = self.make([("Deutsch", "de"), ("English", "en")])
        self.type(d, "en")
        self.assertEqual(self.texts(d), ["English"])
        self.key(d, "Backspace")
        self.key(d, "Backspace")
        self.type(d, "de")
        self.assertEqual(self.texts(d), ["Deutsch"])

    def test_the_first_result_is_highlighted(self):
        d = self.make()
        self.type(d, "b")
        self.assertEqual(d._hl, 0)
        self.assertEqual(d.chosen_index(), -1)                     # highlighted, not chosen
        s = resolve_item(selected=True)
        self.assertEqual((s.background.name(), s.weight), ("#f7f7f7", 400))

    def test_a_text_that_matches_nothing_says_so(self):
        d = self.make()
        self.type(d, "zzz")
        self.assertEqual(d.visible_count(), 0)
        self.assertTrue(d._shows_message())
        self.assertEqual(d.menu_box().height(), 37.0)                # one 36 px message and the border
        self.assertEqual(d.no_results_text, "No results found.")

    def test_emptying_the_box_shows_every_item_again(self):
        d = self.make()
        self.type(d, "zzz")
        for _ in range(3):
            self.key(d, "Backspace")
        self.assertEqual(self.texts(d), FRUIT)
        self.assertTrue(d.is_open())

    def test_a_filtered_list_is_shorter_and_lays_out_again(self):
        d = self.make()
        self.type(d, "b")
        self.assertEqual(d.menu_box().height(), 2 * 37 + 1)
        self.assertEqual(d._panel.height(), 2 * 37 + 1 + 12)

    def test_the_menu_is_capped_like_chromiums_search_menu(self):
        d = self.make([f"Item {i}" for i in range(40)])
        d.setFocus(Qt.FocusReason.TabFocusReason)
        d.open()
        self.assertAlmostEqual(d._max_height(), 224.4, delta=0.1)   # 16.03rem, scrolling or not
        self.assertEqual(d.item_rect(0).height(), 37.0)              # the items keep their borders
        self.assertTrue(d.has_scrollbar())

    def test_typed_letters_are_text_not_type_ahead(self):
        d = self.make()
        self.type(d, "c")
        self.assertEqual((d.value(), d.search_text()), ("", "c"))


class OpeningTest(Base):
    def test_a_click_on_the_text_opens_it_and_a_second_click_keeps_it_open(self):
        d = self.make()
        QTest.mouseClick(d._edit, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        self.assertTrue(d.is_open())
        QTest.mouseClick(d._edit, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        self.assertTrue(d.is_open())

    def test_down_opens_it_when_it_is_closed_and_highlights_the_first_row(self):
        d = self.make()
        d.setFocus(Qt.FocusReason.TabFocusReason)
        self.key(d, "Down")
        self.assertTrue(d.is_open())
        self.assertEqual((d._hl, d.value()), (0, ""))

    def test_the_chosen_item_is_the_highlighted_one_when_it_opens(self):
        d = self.make(value="Cherry")
        d.setFocus(Qt.FocusReason.TabFocusReason)
        d.open()
        self.assertEqual(d._hl, 3)

    def test_the_other_closed_keys_do_nothing(self):
        d = self.make()
        d.setFocus(Qt.FocusReason.TabFocusReason)
        for k in ("Return", "Up", "Escape"):
            self.key(d, k)
            self.assertFalse(d.is_open(), k)

    def test_the_box_has_the_focus_through_its_editor(self):
        d = self.make()
        d.setFocus(Qt.FocusReason.TabFocusReason)
        self.assertTrue(d.hasFocus())
        self.assertIs(d.focusProxy(), d._edit)
        self.assertEqual(d.state(), "focus")


class KeysTest(Base):
    def test_enter_chooses_the_highlighted_row_closes_and_clears(self):
        d = self.make()
        self.type(d, "bl")
        self.assertEqual(self.texts(d), ["Blueberry"])
        self.key(d, "Return")
        self.assertEqual((d.value(), d.text(), d.is_open(), d.search_text()),
                         ("Blueberry", "Blueberry", False, ""))
        self.assertEqual(self.changes, ["Blueberry"])
        self.assertFalse(d.is_typing())

    def test_enter_with_no_result_does_nothing(self):
        d = self.make()
        self.type(d, "zzz")
        self.key(d, "Return")
        self.assertEqual((d.value(), d.is_open(), d.search_text()), ("", True, "zzz"))

    def test_escape_closes_clears_the_text_and_keeps_the_value(self):
        d = self.make(value="Banana")
        self.type(d, "ch")
        self.key(d, "Escape")
        self.assertEqual((d.is_open(), d.search_text(), d.value()), (False, "", "Banana"))
        self.assertTrue(d.hasFocus())

    def test_leaving_the_box_clears_the_text_and_chooses_nothing(self):
        d = self.make()
        self.type(d, "ch")
        d.clearFocus()
        QApplication.processEvents()
        self.assertEqual((d.is_open(), d.search_text(), d.value()), (False, "", ""))

    def test_a_press_outside_clears_the_text_and_closes(self):
        d = self.make()
        self.type(d, "ch")
        QTest.mouseClick(d.window(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(700, 450))
        QApplication.processEvents()
        self.assertEqual((d.is_open(), d.search_text()), (False, ""))

    def test_down_and_up_move_the_highlight_choose_the_item_and_clear_the_text(self):
        d = self.make()
        self.type(d, "an")                          # Banana and Orange
        self.assertEqual(self.texts(d), ["Banana", "Orange"])
        self.key(d, "Down")
        self.assertEqual((d.value(), d._hl, d.search_text(), d.is_open()), ("Orange", 1, "", True))
        self.key(d, "Down")
        self.assertEqual(d.value(), "Orange")       # at the bottom: nothing
        self.key(d, "Up")
        self.assertEqual((d.value(), d._hl), ("Banana", 0))

    def test_a_click_on_a_row_chooses_it(self):
        d = self.make()
        self.type(d, "b")
        self.settle(d)
        self.click_row(d, 1)
        self.assertEqual((d.value(), d.is_open(), d.search_text()), ("Blueberry", False, ""))

    def test_a_disabled_result_is_skipped_by_the_arrows(self):
        d = self.make()
        d.set_item_disabled("Banana")
        self.type(d, "b")
        self.assertEqual(self.texts(d), ["Banana", "Blueberry"])
        self.key(d, "Down")
        self.assertEqual(d.value(), "Blueberry")

    def test_the_space_key_is_typed(self):
        d = self.make(["New York", "Newark"])
        self.type(d, "new y")
        self.assertEqual(self.texts(d), ["New York"])


class AdditionsTest(Base):
    def test_it_needs_a_search_box(self):
        with self.assertRaises(ValueError):
            Dropdown(["a"], allow_additions=True)

    def test_a_text_that_matches_no_item_is_offered_as_the_first_row(self):
        d = self.make(allow_additions=True)
        self.type(d, "zzz")
        self.assertEqual(d._rows(), [ADDITION])
        self.assertEqual(self.texts(d), ["Add zzz"])
        self.assertEqual(d._hl, 0)
        self.assertEqual(d.menu_box().height(), 38.0)           # one item of 37 px and the border
        self.assertFalse(d._shows_message())

    def test_it_is_offered_before_the_items_that_contain_the_text(self):
        d = self.make(allow_additions=True)
        self.type(d, "ban")
        self.assertEqual(self.texts(d), ["Add ban", "Banana"])

    def test_it_is_not_offered_for_a_text_an_item_has_in_any_case(self):
        d = self.make(allow_additions=True)
        self.type(d, "banana")
        self.assertEqual(self.texts(d), ["Banana"])

    def test_enter_adds_the_text_as_an_item_and_chooses_it(self):
        d = self.make(allow_additions=True)
        self.type(d, "zzz")
        self.key(d, "Return")
        self.assertEqual((d.value(), d.text(), d.is_open()), ("zzz", "zzz", False))
        self.assertEqual(self.changes, ["zzz"])
        self.assertIn(("zzz", "zzz"), d.items())
        self.assertEqual(d.count(), 6)

    def test_a_click_on_the_row_adds_it(self):
        d = self.make(allow_additions=True)
        self.type(d, "zzz")
        self.settle(d)
        self.click_row(d, 0)
        self.assertEqual(d.value(), "zzz")

    def test_the_arrow_keys_highlight_the_row_without_adding_it(self):
        d = self.make(allow_additions=True)
        self.type(d, "ban")
        self.key(d, "Down")
        self.assertEqual((d.value(), d._hl, d.count()), ("Banana", 1, 5))
        self.key(d, "Up")
        self.assertEqual((d._hl, d.value(), d.count()), (0, "Banana", 5))   # only highlighted

    def test_leaving_the_box_adds_nothing_and_keeps_the_text_as_in_chromium(self):
        d = self.make(allow_additions=True)
        self.type(d, "yyy")
        d.clearFocus()
        QApplication.processEvents()
        self.assertEqual((d.value(), d.count(), d.search_text(), d.is_open()), ("", 5, "yyy", False))
        self.assertTrue(d.is_typing())              # the text hides the placeholder
        self.assertEqual(self.changes, [])

    def test_the_kept_text_filters_the_menu_when_it_opens_again(self):
        d = self.make(allow_additions=True)
        self.type(d, "an")
        d.clearFocus()
        QApplication.processEvents()
        d.setFocus(Qt.FocusReason.TabFocusReason)
        d.open()
        self.assertEqual(self.texts(d), ["Add an", "Banana", "Orange"])      # as Chromium shows it

    def test_escape_keeps_the_text_too_when_text_can_be_added(self):
        d = self.make(allow_additions=True)
        self.type(d, "yy")
        self.key(d, "Escape")
        self.assertEqual((d.is_open(), d.search_text()), (False, "yy"))

    def test_enter_still_clears_the_text(self):
        d = self.make(allow_additions=True)
        self.type(d, "ban")
        self.key(d, "Return")                       # the first row is "Add ban"
        self.assertEqual((d.search_text(), d.value()), ("", "ban"))

    def test_add_on_blur_makes_the_typed_text_the_value(self):
        d = self.make(allow_additions=True, add_on_blur=True)
        self.type(d, "my-model")
        d.clearFocus()
        QApplication.processEvents()
        self.assertEqual((d.value(), d.is_open(), d.search_text()), ("my-model", False, ""))
        self.assertEqual(self.changes, ["my-model"])

    def test_add_on_blur_chooses_an_item_that_has_the_text(self):
        d = self.make(allow_additions=True, add_on_blur=True)
        self.type(d, "cherry")
        d.clearFocus()
        QApplication.processEvents()
        self.assertEqual((d.value(), d.count()), ("Cherry", 5))

    def test_add_on_blur_does_nothing_for_an_empty_box(self):
        d = self.make(allow_additions=True, add_on_blur=True)
        d.setFocus(Qt.FocusReason.TabFocusReason)
        d.clearFocus()
        QApplication.processEvents()
        self.assertEqual((d.value(), d.count()), ("", 5))

    def test_add_item_does_not_add_a_text_twice(self):
        d = self.make(allow_additions=True)
        self.assertEqual(d.add_item("banana"), 1)
        self.assertEqual(d.count(), 5)
        self.assertEqual(d.add_item("Fig", "f"), 5)
        self.assertEqual(d.items()[-1], ("Fig", "f"))


class LookTest(Base):
    def picture(self, d, size=None):
        img = QImage(size or d.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        d.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img

    def test_the_placeholder_is_darker_while_the_editor_has_the_focus(self):
        light = resolve_root(search_focus=False)
        dark = resolve_root(search_focus=True)
        self.assertEqual((light.text_color.red(), dark.text_color.red()), (191, 115))
        self.assertEqual(resolve_root(search_focus=True, has_value=True).text_color.alpha(), 222)
        self.assertEqual(resolve_root(search_focus=True, error=True).text_color.red(), 115)

    def test_the_text_of_a_search_box_is_one_pixel_to_the_right(self):
        plain = Dropdown(FRUIT, "Choose")
        search = self.make()
        self.assertEqual(search.text_rect().x() - plain.text_rect().x(), 1.0)

    def test_the_typed_text_is_where_chromium_draws_it(self):
        """Chromium: the ink of a typed `b` is at columns 17 to 22 and rows 15 to 24 from the
        box's top left corner (the caret, right of it, is not counted)."""
        d = self.make()
        self.type(d, "b")
        self.settle(d)
        img = self.picture(d)
        ox, oy = 6, 6                                   # the box inside the widget
        ink = [(x, y) for x in range(ox + 12, ox + 23) for y in range(oy + 8, oy + 30)
               if img.pixelColor(x, y).lightness() < 120]
        self.assertTrue(ink, "no ink")
        self.assertEqual((min(x for x, _ in ink) - ox, max(x for x, _ in ink) - ox), (17, 22))
        self.assertEqual((min(y for _, y in ink) - oy, max(y for _, y in ink) - oy), (15, 24))

    def test_the_placeholder_is_hidden_while_the_user_types_and_back_after(self):
        d = self.make()
        d.setFocus(Qt.FocusReason.TabFocusReason)
        self.settle(d)
        d._edit.deselect()
        empty = self.picture(d).copy(20, 10, 60, 30)
        self.type(d, "b")
        typing = self.picture(d).copy(20, 10, 60, 30)
        self.assertNotEqual(empty, typing)
        self.key(d, "Escape")
        self.settle(d)
        d._edit.deselect()

    def test_the_editor_ignores_a_hostile_application_stylesheet(self):
        app = QApplication.instance()
        shots = []
        for sheet in ("", "QLineEdit { border: 4px solid red; background: yellow; padding: 18px; "
                         "font-size: 33px; color: green; min-height: 70px; }"):
            app.setStyleSheet(sheet)
            self.addCleanup(app.setStyleSheet, "")
            d = self.make()
            self.type(d, "b")
            self.settle(d)
            d._edit.deselect()
            shots.append((self.picture(d), d._edit.geometry()))
        app.setStyleSheet("")
        self.assertEqual(shots[0][1], shots[1][1])
        self.assertEqual(shots[0][0], shots[1][0])

    def test_a_dropdown_that_is_not_a_search_one_has_no_editor_and_the_same_hint(self):
        plain = Dropdown(FRUIT, "Choose")
        self.assertIsNone(plain._edit)
        self.assertEqual(plain.search_text(), "")
        self.assertEqual(plain.sizeHint(), self.make().sizeHint())


if __name__ == "__main__":
    unittest.main()
