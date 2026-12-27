# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.button: what a button needs after it exists (issue #39).

``set_icon`` on a button that exists, the ``red`` variant (`.ui.red.button`), ``.active`` on a
primary or red button, a circular button (`.ui.circular.button`) and a menu attached to a button.
Each one leaves the default button as it was: ``test_button_variants.py`` and the harness keep
testing that. The reference values are Fomantic-UI 2.9.4's button.css.
"""

from __future__ import annotations

import unittest
from unittest import mock

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QImage, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMenu, QWidget

from fomantic_qt import button as button_module
from fomantic_qt.button import Button, resolve_style
from tests.qt_cleanup import QtCleanup


def settle(b):
    """Finish the colour transitions: the pixel a test reads is the end value."""
    for track in b.tracks():
        track.anim.setCurrentTime(track.anim.duration())
    QApplication.processEvents()


def picture(b):
    """The button on a transparent background (``grab`` fills a window with its own colour)."""
    img = QImage(b.size(), QImage.Format.Format_ARGB32)
    img.fill(0)
    b.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
    return img


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def button(self, *args, **kw):
        b = Button(*args, **kw)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)         # the first window would take the focus
        b.resize(b.sizeHint())
        self.shown(b)
        QApplication.processEvents()
        return b

    def bg(self, b):
        settle(b)
        return picture(b).pixelColor(3, b.height() // 2).name()


class RedTest(Base):
    """`.ui.red.button`: #db2828, hover #d01919, focus #ca1010, down #b21e1e, white text."""

    def test_the_four_states_are_fomantics(self):
        got = {s: resolve_style("red", s).background.name()
               for s in ("default", "hover", "focus", "active")}
        self.assertEqual(got, {"default": "#db2828", "hover": "#d01919", "focus": "#ca1010",
                               "active": "#b21e1e"})
        for state in ("default", "hover", "focus", "active", "disabled"):
            style = resolve_style("red", state)
            self.assertEqual(style.color.name(), "#ffffff", state)
            self.assertEqual(style.shadows, [], state)

    def test_a_disabled_red_button_is_red_and_faded(self):
        style = resolve_style("red", "disabled")
        self.assertEqual((style.background.name(), style.opacity), ("#db2828", 0.45))

    def test_a_red_button_paints_red(self):
        b = self.button("Delete", "red")
        self.assertEqual(self.bg(b), "#db2828")
        b.setEnabled(False)
        self.assertEqual(b.state(), "disabled")

    def test_hover_and_press_follow_the_state(self):
        from harness import qt_driver
        b = self.button("Delete", "red")
        qt_driver.enter(b)
        self.assertEqual(b.state(), "hover")
        self.assertEqual(self.bg(b), "#d01919")
        QTest.mousePress(b, Qt.MouseButton.LeftButton)
        self.assertEqual(b.state(), "active")
        self.assertEqual(self.bg(b), "#b21e1e")
        QTest.mouseRelease(b, Qt.MouseButton.LeftButton)

    def test_it_is_a_variant_like_primary_in_size(self):
        self.assertEqual(Button("Delete", "red").sizeHint(), Button("Delete", "primary").sizeHint())

    def test_an_unknown_variant_is_still_an_error(self):
        with self.assertRaises(ValueError):
            Button("x", "purple")
        self.assertIn("red", button_module.VARIANTS)


class ActiveTest(Base):
    """`.ui.primary.active.button` is #1279c6 whatever the state: the rule comes after the hover,
    focus and down rules and has the same specificity."""

    def test_an_active_primary_button_is_the_chosen_colour_in_every_state(self):
        for state in ("default", "hover", "focus", "active"):
            style = resolve_style("primary", state, True)
            self.assertEqual(style.background.name(), "#1279c6", state)
            self.assertEqual(style.color.name(), "#ffffff", state)

    def test_an_active_red_button_is_d41515_in_every_state(self):
        for state in ("default", "hover", "focus", "active"):
            self.assertEqual(resolve_style("red", state, True).background.name(), "#d41515", state)

    def test_an_active_button_that_is_disabled_keeps_its_colour_and_fades(self):
        style = resolve_style("primary", "disabled", True)
        self.assertEqual((style.background.name(), style.opacity), ("#1279c6", 0.45))

    def test_the_inactive_colours_are_as_before(self):
        self.assertEqual(resolve_style("primary", "default").background.name(), "#2185d0")
        self.assertEqual(resolve_style("primary", "hover", False).background.name(), "#1678c2")
        self.assertEqual(resolve_style("default", "default", True).background.name(), "#c0c1c2")

    def test_an_active_basic_button_is_still_not_implemented(self):
        with self.assertRaises(ValueError):
            resolve_style("basic", "default", True)

    def test_a_focused_active_button_keeps_the_chosen_colour_as_in_chromium(self):
        """Chromium, keyboard focus on `.ui.primary.active.button`: still rgb(18, 121, 198); on
        `.ui.red.active.button`: still rgb(212, 21, 21). A plain primary button turns #0d71bb. The
        active rule comes after the focus rule with the same specificity, so nothing new is
        exposed for the focus look of an active button."""
        from harness import qt_driver
        for variant, chosen, focused in (("primary", "#1279c6", "#0d71bb"), ("red", "#d41515", "#ca1010")):
            with self.subTest(variant):
                b = self.button("Chosen", variant)
                b.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                b.activateWindow()
                qt_driver.focus(b)
                QApplication.processEvents()
                self.assertEqual(b.state(), "focus")
                self.assertEqual(self.bg(b), focused)                    # control: focus is seen
                b.set_active(True)
                self.assertEqual(b.state(), "focus")
                self.assertEqual(self.bg(b), chosen)
                self.assertEqual(resolve_style(variant, "focus", True).background.name(), chosen)

    def test_set_active_changes_the_painted_button_and_back(self):
        b = self.button("Chosen", "primary")
        self.assertEqual(self.bg(b), "#2185d0")
        b.set_active(True)
        self.assertEqual(self.bg(b), "#1279c6")
        b.set_active(False)
        self.assertEqual(self.bg(b), "#2185d0")

    def test_a_pressed_active_button_keeps_the_chosen_colour(self):
        b = self.button("Chosen", "primary")
        b.set_active(True)
        QTest.mousePress(b, Qt.MouseButton.LeftButton)
        self.assertEqual(self.bg(b), "#1279c6")
        QTest.mouseRelease(b, Qt.MouseButton.LeftButton)


class SetIconTest(Base):
    def test_an_icon_added_to_a_button_makes_the_button_a_new_one_with_the_icon(self):
        b = self.button("Go", "primary")
        plain_width = b.sizeHint().width()
        b.set_icon("heart")
        b.resize(b.sizeHint())
        fresh = self.button("Go", "primary", icon="heart")
        self.assertEqual(b.icon_name(), "heart")
        self.assertEqual(b.sizeHint(), fresh.sizeHint())
        self.assertGreater(b.sizeHint().width(), plain_width)
        self.assertEqual(b.icon_rect(), fresh.icon_rect())
        self.assertEqual(b.text_x(), fresh.text_x())
        settle(b)
        settle(fresh)
        self.assertEqual(picture(b), picture(fresh))

    def test_an_icon_removed_gives_the_plain_button_back(self):
        b = self.button("Go", icon="heart")
        b.set_icon(None)
        b.resize(b.sizeHint())
        plain = self.button("Go")
        self.assertIsNone(b.icon_name())
        self.assertIsNone(b.icon_rect())
        self.assertEqual(b.sizeHint(), plain.sizeHint())
        settle(b)
        settle(plain)
        self.assertEqual(picture(b), picture(plain))

    def test_an_icon_only_button_can_change_its_icon(self):
        b = self.button("", icon="heart")
        hint = b.sizeHint()
        b.set_icon("close")
        self.assertEqual((b.icon_name(), b.sizeHint()), ("close", hint))
        settle(b)
        fresh = self.button("", icon="close")
        settle(fresh)
        self.assertEqual(picture(b), picture(fresh))

    def test_a_labeled_button_that_loses_its_icon_is_labeled_again_with_one(self):
        b = self.button("Go", icon="heart", labeled=True)
        labeled = b.sizeHint()
        b.set_icon(None)
        self.assertLess(b.sizeHint().width(), labeled.width())
        b.set_icon("heart")
        self.assertEqual(b.sizeHint(), labeled)
        self.assertGreater(b.icon_background().alpha(), 0)

    def same_as_new(self, b, *args, **kw):
        """``b`` has the size, the parts and the pixels of a button made with these arguments."""
        fresh = self.button(*args, **kw)
        self.assertEqual(b.sizeHint(), fresh.sizeHint())
        b.resize(b.sizeHint())
        self.assertEqual((b.icon_rect(), b.text_x(), b.padding(), b.icon_opacity()),
                         (fresh.icon_rect(), fresh.text_x(), fresh.padding(), fresh.icon_opacity()))
        settle(b)
        settle(fresh)
        self.assertEqual(picture(b), picture(fresh))

    def test_a_text_after_the_icon_gives_the_labeled_form(self):                        # (#100)
        for side in ("left", "right"):
            with self.subTest(side=side):
                b = self.button("", icon="heart", labeled=True, icon_side=side)
                self.same_as_new(b, "", icon="heart", icon_side=side)
                b.setText("Go")
                self.same_as_new(b, "Go", icon="heart", labeled=True, icon_side=side)
                self.assertGreater(b.icon_background().alpha(), 0)

    def test_a_text_that_goes_and_comes_back_leaves_the_labeled_form(self):             # (#100)
        b = self.button("Go", icon="heart", labeled=True)
        b.setText("")
        self.same_as_new(b, "", icon="heart")
        b.setText("Go")
        self.same_as_new(b, "Go", icon="heart", labeled=True)

    def test_a_labeled_button_may_get_its_icon_later(self):                             # (#100)
        b = self.button("Go", labeled=True)
        self.same_as_new(b, "Go")
        b.set_icon("heart")
        self.same_as_new(b, "Go", icon="heart", labeled=True)
        b.set_icon(None)
        b.setText("")
        b.set_icon("heart")
        self.same_as_new(b, "", icon="heart")

    def test_the_layout_follows_a_text_after_the_icon(self):                            # (#100)
        host = QWidget()
        lay = QHBoxLayout(host)
        b = Button("", icon="heart", labeled=True)
        lay.addWidget(b)
        lay.addStretch(1)
        self.shown(host)
        b.setText("Go")
        QApplication.processEvents()
        lay.activate()
        self.assertEqual(b.width(), self.button("Go", icon="heart", labeled=True).sizeHint().width())

    def test_the_variant_state_and_checked_state_stay(self):
        b = self.button("Go", "red")
        b.set_active(True)
        b.setEnabled(False)
        b.set_icon("heart")
        self.assertEqual((b.variant, b.active, b.state()), ("red", True, "disabled"))

    def test_an_unknown_icon_is_an_error_and_changes_nothing(self):
        b = self.button("Go", icon="heart")
        hint = b.sizeHint()
        with self.assertRaises(ValueError):
            b.set_icon("no such icon")
        self.assertEqual((b.icon_name(), b.sizeHint()), ("heart", hint))

    def test_the_layout_that_holds_the_button_follows(self):
        host = QWidget()
        lay = QHBoxLayout(host)
        b = Button("Go")
        lay.addWidget(b)
        lay.addStretch(1)
        self.shown(host)
        lay.activate()
        before = b.width()
        b.set_icon("heart")
        QApplication.processEvents()
        lay.activate()
        self.assertGreater(b.width(), before)
        self.assertEqual(b.width(), b.sizeHint().width())

    def test_the_same_icon_changes_nothing(self):
        b = self.button("Go", icon="heart")
        with mock.patch.object(b, "updateGeometry") as ug:
            b.set_icon("heart")
        ug.assert_not_called()


class CircularTest(Base):
    """`.ui.circular.button`: `border-radius: 10em; min-width: 2.5em`, the icon 1em wide."""

    def test_an_icon_button_is_a_circle_of_2_5_em(self):
        b = self.button("", icon="heart", circular=True)
        w, h = b.box_size()
        self.assertEqual((w, h), (36.0, 36.0))          # 11 + 1em icon + 11 (2.57em, over the 2.5em minimum)
        self.assertEqual(b.icon_rect().width(), 14.0)
        self.assertTrue(b.is_circular())
        self.assertAlmostEqual(b.corner_radius(0), 18.0, delta=0.01)

    def test_the_corners_are_transparent_and_the_middle_is_not(self):
        b = self.button("", "red", icon="close", circular=True)
        img = picture(b)
        self.assertEqual(img.pixelColor(1, 1).alpha(), 0)
        self.assertEqual(img.pixelColor(b.width() - 2, b.height() - 2).alpha(), 0)
        self.assertGreater(img.pixelColor(b.width() // 2, 3).alpha(), 200)
        flat = self.button("", "red", icon="close")
        self.assertGreater(picture(flat).pixelColor(1, 1).alpha(), 200)       # a 4 px radius: filled here

    def test_a_button_with_text_is_a_pill(self):
        b = self.button("Pill", "primary", circular=True)
        self.assertAlmostEqual(b.corner_radius(0), b.height() / 2, delta=0.01)
        self.assertEqual(picture(b).pixelColor(1, 1).alpha(), 0)
        self.assertEqual(b.sizeHint().width(), Button("Pill", "primary").sizeHint().width())

    def test_a_circular_button_is_never_narrower_than_2_5_em(self):
        b = self.button("A", "primary", circular=True)
        self.assertEqual(b.box_size()[0], 42.0 + b._text_width())      # 21 + text + 21 is over 35
        for b2 in (self.button("", icon="heart", circular=True), self.button("", "red", circular=True)):
            self.assertGreaterEqual(b2.box_size()[0], 35.0)             # never under 2.5em

    def test_a_circular_button_that_is_not_circular_is_the_default_button(self):
        self.assertEqual(Button("Go", icon="heart").sizeHint(),
                         Button("Go", icon="heart", circular=False).sizeHint())
        b = Button("", icon="heart")
        self.assertAlmostEqual(b.box_size()[0], 38.5156, delta=0.05)         # the 1.18em icon, as before
        self.assertEqual(b.corner_radius(0), 4.0)

    def test_set_circular_changes_the_button_in_place(self):
        b = self.button("", "red", icon="close")
        b.set_circular(True)
        b.resize(b.sizeHint())
        self.assertEqual(b.sizeHint(), self.button("", "red", icon="close", circular=True).sizeHint())
        b.set_circular(False)
        self.assertEqual(b.corner_radius(0), 4.0)

    def test_a_circular_button_in_a_group_keeps_its_circle(self):
        b = self.button("", icon="heart", circular=True)
        b.set_corners((True, False, False, True))
        self.assertAlmostEqual(b.corner_radius(1), 18.0, delta=0.01)


class MenuTest(Base):
    def menu(self, *names):
        menu = QMenu()
        for name in names or ("One", "Two"):
            menu.addAction(QAction(name, menu))
        self.track(menu)
        return menu

    def test_the_caret_box_is_1_em_of_its_font_as_in_chromium(self):
        """Chromium, `.ui.dropdown.button` at a 14 px root: 99 x 36 against 75 x 36 for the plain
        button; the icon's box is 12 x 12 at (66, 12) (`Dropdown` font, 1em advance, margin-left
        1em of 12 px); the text gap is 12 px and the right padding 21 px."""
        plain = self.button("More")
        b = self.button("More")
        b.set_menu(self.menu())
        b.resize(b.sizeHint())
        self.assertEqual(b.box_size(), (plain.box_size()[0] + 24.0, 36.0))
        box = b._fitted().menu
        self.assertEqual((box.x(), box.y(), box.width(), box.height()), (66.0, 12.0, 12.0, 12.0))
        self.assertEqual(b.box_size()[0] - box.right(), 21.0)

    def test_the_caret_is_a_solid_triangle_where_chromium_draws_it(self):
        """The ink of the `Dropdown` glyph, measured in Chromium at 8x relative to its box: x 2.5
        to 9.4, y 4.1 to 8.0, a flat top and sides at about 45 degrees, apex at the middle."""
        b = self.button("More")
        b.set_menu(self.menu())
        b.resize(b.sizeHint())
        settle(b)
        scale = 8
        img = QImage(b.width() * scale, b.height() * scale, QImage.Format.Format_ARGB32)
        img.setDevicePixelRatio(scale)
        img.fill(0)
        b.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        box = b._fitted().menu
        bg = img.pixelColor(2 * scale, 2 * scale)

        def ink(x, y):
            c = img.pixelColor(round((box.x() + x) * scale), round((box.y() + y) * scale))
            return abs(c.red() - bg.red()) + abs(c.green() - bg.green()) > 30

        cols = [x / 8 for x in range(0, 96) if any(ink(x / 8, y / 8) for y in range(0, 96))]
        rows = [y / 8 for y in range(0, 96) if any(ink(x / 8, y / 8) for x in range(0, 96))]
        self.assertAlmostEqual(min(cols), 2.5, delta=0.3)
        self.assertAlmostEqual(max(cols) + 1 / 8, 9.4, delta=0.3)
        self.assertAlmostEqual(min(rows), 4.1, delta=0.3)
        self.assertAlmostEqual(max(rows) + 1 / 8, 8.0, delta=0.3)
        # a triangle: wide at the top and narrow at the bottom, centred under the middle
        top = [x for x in range(0, 96) if ink(x / 8, 4.6)]
        low = [x for x in range(0, 96) if ink(x / 8, 7.4)]
        self.assertGreater(len(top), 2.5 * len(low))
        self.assertAlmostEqual((min(low) + max(low)) / 16, 6.0, delta=0.3)
        # the colour is `rgba(0,0,0,.6)` at .8 opacity over #e0e1e2: Chromium reads (117, 117, 118)
        mid = img.pixelColor(round((box.x() + 6) * scale), round((box.y() + 5.5) * scale))
        self.assertEqual((mid.red(), mid.green(), mid.blue()), (117, 117, 118))

    def test_the_menu_is_read_back_and_removed(self):
        menu = self.menu()
        b = self.button("More")
        before = b.sizeHint()
        b.set_menu(menu)
        self.assertIs(b.menu(), menu)
        b.set_menu(None)
        self.assertIsNone(b.menu())
        self.assertEqual(b.sizeHint(), before)

    def test_a_press_opens_the_menu_under_the_button(self):
        menu = self.menu()
        b = self.button("More")
        b.set_menu(menu)
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        self.assertTrue(menu.isVisible())
        corner = b.mapToGlobal(QPoint(0, b.height()))
        self.assertEqual((menu.x(), menu.y()), (corner.x(), corner.y()))
        menu.hide()

    def test_the_keyboard_opens_it_too(self):
        menu = self.menu()
        b = self.button("More")
        b.set_menu(menu)
        b.click()
        QApplication.processEvents()
        self.assertTrue(menu.isVisible())
        menu.hide()

    def test_the_button_is_not_held_down_while_the_menu_is_open(self):
        menu = self.menu()
        b = self.button("More")
        b.set_menu(menu)
        QTest.mousePress(b, Qt.MouseButton.LeftButton)
        self.assertFalse(b.isDown())
        menu.hide()

    def test_the_press_that_closes_the_menu_does_not_open_it_again(self):
        menu = self.menu()
        b = self.button("More")
        b.set_menu(menu)
        now = [100.0]
        with mock.patch.object(button_module.time, "monotonic", lambda: now[0]):
            b.click()
            self.assertTrue(menu.isVisible())
            menu.hide()                              # the click outside the menu closes it
            now[0] += 0.05
            b.click()                                # ... and is replayed to the button
            self.assertFalse(menu.isVisible())
            now[0] += 1.0
            b.click()                                # a later click opens it again
            self.assertTrue(menu.isVisible())
        menu.hide()

    def test_a_mouse_press_opens_the_menu_and_the_release_belongs_to_the_menu(self):
        """As `QPushButton` with a menu: the menu takes the release, so there is no `clicked`;
        the keyboard (Space, Enter) still clicks."""
        b = self.button("More")
        b.set_menu(self.menu())
        got = []
        pressed = []
        b.clicked.connect(lambda: got.append(1))
        b.pressed.connect(lambda: pressed.append(1))
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)
        self.assertEqual((pressed, got), ([1], []))
        b.menu().hide()
        b.click()
        self.assertEqual(got, [1])
        b.menu().hide()

    def test_a_button_without_a_menu_opens_nothing_and_is_as_before(self):
        b = self.button("More")
        hint = b.sizeHint()
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)
        self.assertEqual((b.menu(), b.sizeHint()), (None, hint))

    def test_a_detached_menu_no_longer_moves_the_button(self):
        menu = self.menu()
        b = self.button("More")
        b.set_menu(menu)
        b.set_menu(None)
        menu.popup(QPoint(0, 0))
        menu.hide()                                  # the old signal is disconnected: no error
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)
        self.assertFalse(menu.isVisible())


if __name__ == "__main__":
    unittest.main()
