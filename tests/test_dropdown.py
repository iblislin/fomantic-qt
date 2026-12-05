# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.dropdown: the cascade, the geometry and the behaviour of
`.ui.selection.dropdown`.

The behaviour rules are what Fomantic's dropdown module does in the pinned
build (read off the reference in scenarios/dropdown; these pin the Qt widget
without a browser, including the edges the scenarios do not walk).
"""

import unittest

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt import dropdown
from fomantic_qt.dropdown import Dropdown, resolve_item, resolve_menu, resolve_root
from harness import qt_driver

ITEMS = [("One", "1"), ("Two", "2"), ("Three", "3")]


def _alpha(c):
    return round(c.alphaF(), 2)


class CascadeTest(unittest.TestCase):
    def test_border_colour(self):
        names = {(o, f, h): resolve_root(o, f, h).border_color.name(QColor.NameFormat.HexArgb)
                 for o in (False, True) for f in (False, True) for h in (False, True)}
        resting = names[(False, False, False)]
        hover = names[(False, False, True)]
        focus = names[(False, True, False)]
        self.assertEqual(len({resting, hover, focus}), 3)
        self.assertEqual(focus, "#ff96c8da")
        # open and focus share a colour; hover loses to both
        for key, value in names.items():
            if key[0] or key[1]:
                self.assertEqual(value, focus, key)

    def test_raised_shadow_when_open_unless_focused_without_the_pointer(self):
        """`:focus { box-shadow: none }` comes after `.active`, `.active:hover` after both."""
        self.assertFalse(resolve_root(open_=False).shadow)
        self.assertTrue(resolve_root(open_=True).shadow)
        self.assertFalse(resolve_root(open_=True, focus=True).shadow)
        self.assertTrue(resolve_root(open_=True, focus=True, hover=True).shadow)
        self.assertFalse(resolve_root(open_=False, focus=True, hover=True).shadow)

    def test_open_box_loses_its_bottom_corners(self):
        self.assertEqual(resolve_root().radius, (4.0,) * 4)
        self.assertEqual(resolve_root(open_=True).radius, (4.0, 4.0, 0.0, 0.0))

    def test_text_and_icon(self):
        self.assertEqual(_alpha(resolve_root().text_color), 0.87)   # the placeholder's grey
        self.assertEqual(resolve_root().text_color.red(), 191)
        chosen = resolve_root(has_value=True)
        self.assertEqual((chosen.text_color.red(), _alpha(chosen.text_color)), (0, 0.87))
        visible = resolve_root(open_=True, has_value=True)
        self.assertEqual(_alpha(visible.text_color), 0.8)
        # `.visible` does not recolour the placeholder
        self.assertEqual(resolve_root(open_=True).text_color.red(), 191)
        self.assertEqual(resolve_root().icon_opacity, 0.5)
        self.assertEqual(resolve_root(focus=True).icon_opacity, 1.0)
        self.assertEqual(resolve_root(open_=True).icon_opacity, 0.5)
        self.assertEqual(resolve_root(disabled=True).opacity, 0.45)

    def test_menu_follows_the_dropdown_being_open_or_focused(self):
        closed = resolve_menu().border_color
        self.assertEqual(_alpha(closed), 0.15)
        self.assertEqual(resolve_menu(focus=True).border_color.name(), "#96c8da")
        self.assertEqual(resolve_menu(open_=True).border_color.name(), "#96c8da")
        m = resolve_menu()
        self.assertEqual((m.border, m.radius), ((0.0, 1.0, 1.0, 1.0), (0.0, 0.0, 4.0, 4.0)))

    def test_item_states(self):
        rest, hover = resolve_item(), resolve_item(hover=True)
        self.assertEqual((_alpha(rest.background), rest.weight), (0.0, 400))
        self.assertEqual((hover.background.name(), _alpha(hover.color)), ("#f2f2f2", 0.95))
        chosen = resolve_item(chosen=True)
        self.assertEqual((chosen.background.name(), chosen.weight), ("#f7f7f7", 700))
        # `.selected` comes after `:hover`: a hovered chosen item keeps its own look
        both = resolve_item(chosen=True, hover=True)
        self.assertEqual((both.background.name(), both.weight), ("#f7f7f7", 700))
        self.assertEqual(rest.padding, (11.0, 16.0, 11.0, 16.0))


class GeometryTest(unittest.TestCase):
    """What Chromium lays out for the harness's dropdown (196 x 38, menu 112 high)."""

    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_box_and_menu(self):
        self.assertEqual((dropdown.root_width(46.0), dropdown.root_height()), (196.0, 38.0))
        self.assertEqual((dropdown.item_height(), dropdown.menu_height(3)), (37.0, 112.0))

    def test_a_long_text_widens_the_box(self):
        self.assertGreater(dropdown.root_width(200.0), 196.0)

    def test_icon_box(self):
        from PySide6.QtCore import QRectF
        outer, inner, fpx = dropdown.icon_geometry(QRectF(0, 0, 196, 38))
        self.assertEqual(fpx, 12.0)
        self.assertAlmostEqual(outer.x(), 163.4286, places=3)
        self.assertEqual((outer.y(), outer.width()), (1.0, 29.0))
        self.assertAlmostEqual(outer.height(), 36.5714, places=3)
        self.assertEqual((inner.width(), round(inner.x() - outer.x())), (7.0, 11))

    def test_widget_rects_in_widget_coordinates(self):
        d = Dropdown(ITEMS)
        d.resize(d.sizeHint())
        o = float(dropdown.PAINT_OUTSET)
        self.assertEqual((d.box_rect().x(), d.box_rect().width(), d.box_rect().height()),
                         (o, 196.0, 38.0))
        self.assertEqual(d.menu_box().y(), o + 37.0)
        self.assertEqual(d.item_rect(1).y(), o + 37.0 + 37.0)
        self.assertEqual(d.item_rect(0).x(), o + 1.0)
        d.deleteLater()


class BehaviourTest(unittest.TestCase):
    def setUp(self):
        self.app = qt_driver.app()
        self.win = QWidget()
        self.win.setFixedSize(500, 420)
        self.d = Dropdown(ITEMS, parent=self.win)
        self.d.resize(self.d.sizeHint())
        self.d.move(20, 20)
        self.other = Dropdown(ITEMS, parent=self.win)
        self.other.resize(self.other.sizeHint())
        self.other.move(20, 260)
        self.win.show()
        self.win.activateWindow()
        self.app.processEvents()
        fw = QApplication.focusWidget()
        if fw is not None:
            fw.clearFocus()
        for w in self.win.findChildren(QWidget):  # the offscreen pointer outlives a window
            if w.underMouse():
                QApplication.sendEvent(w, QEvent(QEvent.Type.Leave))
        self.app.processEvents()
        self.changes, self.clicks = [], []
        self.d.changed.connect(self.changes.append)
        self.d.clicked.connect(lambda: self.clicks.append(1))

    def tearDown(self):
        qt_driver._discard(self.win)

    def key(self, name, w=None):
        QTest.keyClick(w or QApplication.focusWidget() or self.win,
                       getattr(Qt.Key, f"Key_{name}"))
        self.app.processEvents()

    def settle(self):
        for a in (t.anim for d in (self.d, self.other) for t in d.tracks()):
            a.setCurrentTime(a.duration())
            a.stop()
        self.app.processEvents()

    def click_box(self, d=None):
        d = d or self.d
        c = d.box_rect().center()
        QTest.mouseMove(d, QPoint(round(c.x()), round(c.y())))
        QTest.mouseClick(d, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(c.x()), round(c.y())))
        self.app.processEvents()

    def click_item(self, i):
        panel = self.d._panel
        c = panel.item_rect(i).center()
        at = QPoint(round(c.x()), round(c.y()))
        QTest.mouseMove(panel, at)
        QTest.mouseClick(panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        self.app.processEvents()

    def focus(self):
        self.d.setFocus(Qt.FocusReason.TabFocusReason)
        self.app.processEvents()

    # -- keyboard -------------------------------------------------------------
    def test_closed_space_enter_up_escape_do_nothing_and_down_opens(self):
        self.focus()
        for k in ("Space", "Return", "Up", "Escape"):
            self.key(k)
            self.assertFalse(self.d.is_open(), k)
        self.assertEqual(self.d.value(), "")
        self.key("Down")
        self.assertTrue(self.d.is_open())
        self.assertEqual((self.d.value(), self.d.chosen_index()), ("", -1))  # nothing chosen yet

    def test_open_arrows_move_and_choose(self):
        self.focus()
        self.key("Down")
        self.key("Down")
        self.assertEqual((self.d.value(), self.d.text(), self.d.chosen_index()), ("1", "One", 0))
        self.key("Down")
        self.key("Down")
        self.key("Down")  # at the bottom: nothing
        self.assertEqual(self.d.value(), "3")
        self.key("Up")
        self.assertEqual(self.d.value(), "2")
        self.key("Up")
        self.key("Up")  # at the top: nothing
        self.assertEqual(self.d.value(), "1")
        self.assertEqual(self.changes, ["1", "2", "3", "2", "1"])

    def test_open_up_with_nothing_chosen_chooses_the_first_item(self):
        self.focus()
        self.key("Down")
        self.key("Up")
        self.assertEqual(self.d.value(), "1")

    def test_enter_with_nothing_chosen_does_nothing(self):
        self.focus()
        self.key("Down")
        self.key("Return")
        self.assertTrue(self.d.is_open())
        self.assertTrue(self.d.hasFocus())

    def test_enter_chooses_closes_and_blurs(self):
        self.focus()
        self.key("Down")
        self.key("Down")
        self.key("Return")
        self.assertFalse(self.d.is_open())
        self.assertFalse(self.d.hasFocus())
        self.assertIsNone(QApplication.focusWidget())
        self.assertEqual(self.d.value(), "1")

    def test_escape_closes_and_keeps_focus(self):
        self.focus()
        self.key("Down")
        self.key("Down")
        self.key("Escape")
        self.assertFalse(self.d.is_open())
        self.assertTrue(self.d.hasFocus())
        self.assertEqual(self.d.value(), "1")

    def test_tab_away_closes_the_menu(self):
        self.focus()
        self.key("Down")
        self.assertTrue(self.d.is_open())
        self.key("Tab")
        self.assertFalse(self.d.is_open())
        self.assertTrue(self.other.hasFocus())

    # -- pointer ----------------------------------------------------------------
    def test_a_click_focuses_and_toggles_and_counts(self):
        self.click_box()
        self.assertTrue(self.d.is_open())
        self.assertTrue(self.d.hasFocus())
        self.assertEqual(self.clicks, [1])
        self.settle()
        self.click_box()
        self.assertFalse(self.d.is_open())
        self.assertTrue(self.d.hasFocus())  # the box keeps focus after toggling shut
        self.assertEqual(self.clicks, [1, 1])

    def test_an_item_click_chooses_closes_blurs_and_counts(self):
        self.click_box()
        self.settle()
        self.click_item(1)
        self.assertEqual((self.d.value(), self.d.text()), ("2", "Two"))
        self.assertFalse(self.d.is_open())
        self.assertFalse(self.d.hasFocus())
        self.assertEqual(self.clicks, [1, 1])
        self.assertEqual(self.changes, ["2"])

    def test_reopening_marks_the_chosen_item(self):
        self.click_box()
        self.settle()
        self.click_item(2)
        self.settle()
        self.click_box()
        self.assertEqual(self.d.chosen_index(), 2)

    def test_a_press_elsewhere_closes_and_blurs(self):
        self.click_box()
        self.settle()
        QTest.mouseClick(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(400, 200))
        self.app.processEvents()
        self.assertFalse(self.d.is_open())
        self.assertFalse(self.d.hasFocus())

    def test_a_press_on_another_dropdown_closes_this_one(self):
        self.click_box()
        self.settle()
        self.click_box(self.other)
        self.assertFalse(self.d.is_open())
        self.assertTrue(self.other.is_open())
        self.assertTrue(self.other.hasFocus())

    def test_the_menu_is_part_of_the_dropdown_for_hover(self):
        self.click_box()
        self.settle()
        panel = self.d._panel
        c = panel.item_rect(0).center()
        QTest.mouseMove(panel, QPoint(round(c.x()), round(c.y())))
        self.app.processEvents()
        self.assertTrue(self.d.underMouse())
        self.assertEqual(self.d.state(), "open-item-hover-1")

    # -- states and API ------------------------------------------------------------
    def test_state_names(self):
        self.assertEqual(self.d.state(), "default")
        self.focus()
        self.assertEqual(self.d.state(), "focus")
        self.d.open()
        self.settle()
        self.assertEqual(self.d.state(), "open-focus")
        self.d.close_menu()
        self.assertEqual(self.d.state(), "closing")
        self.settle()
        self.assertEqual(self.d.state(), "focus")

    def test_the_panel_hides_once_the_menu_has_slid_out(self):
        self.d.open()
        self.settle()
        self.assertTrue(self.d._panel.isVisible())
        self.d.close_menu()
        self.assertTrue(self.d._panel.isVisible())  # still sliding out
        self.d._slide.anim.setCurrentTime(self.d._slide.anim.duration())
        self.app.processEvents()
        self.assertFalse(self.d._panel.isVisible())

    def test_set_value_and_unknown_value(self):
        self.d.set_value("3")
        self.assertEqual((self.d.value(), self.d.text(), self.d.chosen_index()), ("3", "Three", 2))
        with self.assertRaises(ValueError):
            self.d.set_value("9")

    def test_the_menu_stays_inside_the_window_it_overlaps_other_widgets_from(self):
        self.d.open()
        self.settle()
        panel = self.d._panel
        self.assertIs(panel.parentWidget(), self.win)
        top = self.d.mapTo(self.win, QPoint(0, 0))
        self.assertEqual(panel.geometry().top(), top.y() + dropdown.PAINT_OUTSET + 37
                         - dropdown.PAINT_OUTSET)


class DisabledTest(unittest.TestCase):
    def setUp(self):
        self.app = qt_driver.app()
        self.win = QWidget()
        self.win.setFixedSize(300, 200)
        self.d = Dropdown(ITEMS, parent=self.win)
        self.d.resize(self.d.sizeHint())
        self.d.setEnabled(False)
        self.win.show()
        self.win.activateWindow()
        self.app.processEvents()

    def tearDown(self):
        qt_driver._discard(self.win)

    def test_disabled_dropdown_is_neither_focusable_nor_openable(self):
        self.assertEqual(self.d.state(), "disabled")
        self.d.setFocus(Qt.FocusReason.TabFocusReason)
        self.assertFalse(self.d.hasFocus())
        c = self.d.box_rect().center()
        QTest.mouseClick(self.d, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(c.x()), round(c.y())))
        self.d.open()
        self.assertFalse(self.d.is_open())
        self.assertEqual(resolve_root(disabled=True).opacity, 0.45)

    def test_disabling_an_open_dropdown_closes_it(self):
        self.d.setEnabled(True)
        self.d.open()
        self.assertTrue(self.d.is_open())
        self.d.setEnabled(False)
        self.assertFalse(self.d.is_open())


class ConstructionTest(unittest.TestCase):
    def setUp(self):
        qt_driver.app()

    def test_needs_an_item(self):
        with self.assertRaises(ValueError):
            Dropdown([])

    def test_plain_strings_are_text_and_value(self):
        d = Dropdown(["a", "b"], value="b")
        self.assertEqual((d.value(), d.text()), ("b", "b"))
        d.deleteLater()


if __name__ == "__main__":
    unittest.main()
