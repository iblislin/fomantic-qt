# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.flyout: flyout.css's heights, widths and the flyout module's lifecycle, focus,
keys and clickaway with their defaults."""

import unittest

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt import _pushable, flyout
from fomantic_qt.button import Button
from fomantic_qt.flyout import FlyoutContext

BUTTONS = (("Cancel", "basic", "cancel"), ("OK", "primary", "ok"))


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def lay(self, direction="left", ctx=(480, 260), text="Flyout content."):
        sizes = [Button(t, v).sizeHint() for t, v, _ in BUTTONS]
        return flyout.layout(direction, ctx[0], ctx[1], "", "Flyout", text, sizes, True)

    def test_heights_use_chromium_layout_units(self):
        lay = self.lay("top")
        self.assertEqual(lay.header_h, 2 * 17.5 + 23.140625 + 1)     # 1.2857em x 18, to 1/64
        self.assertEqual(lay.content_h, 2 * 21 + 19.59375)            # 1.4 x 14 truncated to 1/64
        self.assertEqual(lay.actions_h, 1 + 2 * 14 + 36)
        self.assertEqual(lay.height, lay.natural_height)

    def test_a_left_flyout_is_400_wide_and_as_high_as_its_context_with_stretched_content(self):
        lay = self.lay("left")
        self.assertEqual((lay.width, lay.height), (400, 260))
        self.assertEqual(lay.header_h + lay.content_h + lay.actions_h, 260)
        self.assertEqual(lay.buttons[1].top(), 260 - 65 + 1 + 14)

    def test_a_top_flyout_is_as_wide_as_its_context_and_as_high_as_its_blocks(self):
        lay = self.lay("bottom")
        self.assertEqual(lay.width, 480)
        self.assertLess(lay.height, 260)

    def test_buttons_are_right_aligned_with_the_margins_between_them(self):
        lay = self.lay("left")
        cancel, ok = lay.buttons
        self.assertEqual(ok.right(), 400 - 14 - 3.5)
        self.assertEqual(cancel.right(), ok.left() - 3.5 - 10.5)

    def test_the_close_icon_sits_at_the_top_right_in_a_square_hitbox(self):
        c = self.lay("left").close
        self.assertEqual((c.x(), c.y(), c.width(), c.height()), (400 - 21 - 31.5, 17.5, 31.5, 31.5))

    def test_no_title_no_header_and_no_buttons_no_actions(self):
        lay = flyout.layout("top", 480, 260, "", "", "x", [], False)
        self.assertEqual((lay.header_h, lay.actions_h, lay.close), (0.0, 0.0, None))

    def test_long_content_wraps_to_more_lines(self):
        lay = self.lay("top", text="word " * 60)
        self.assertGreater(len(lay.content_lines), 1)
        self.assertEqual(lay.content_h, 42 + len(lay.content_lines) * 19.59375)

    def test_variation_widths(self):
        sizes = [Button(t, v).sizeHint() for t, v, _ in BUTTONS]
        w = {k: flyout.layout("left", 900, 260, k, "T", "x", sizes, False).width
             for k in flyout.WIDTHS}
        self.assertEqual(w, {"": 400, "thin": 200, "very thin": 120, "wide": 600, "very wide": 800})

    def test_unknown_width_is_an_error(self):
        with self.assertRaises(ValueError):
            flyout.Flyout(width="huge")


class FlyoutWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        self.win = QWidget()
        self.win.resize(480, 260)
        self.ctx = FlyoutContext(self.win, "left", "Flyout", "Flyout content.", BUTTONS)
        self.ctx.resize(480, 260)
        self.opener = Button("Open", "default", self.ctx.pusher)
        self.opener.move(16, 16)
        self.opener.resize(self.opener.sizeHint())
        self.opener.clicked.connect(self.ctx.toggle_flyout)
        self.win.show()
        self.win.activateWindow()
        QApplication.processEvents()

    def tearDown(self):
        self.win.close()

    def finish(self):
        for a in self.ctx.animations():
            a.setCurrentTime(a.duration())
            a.stop()
        QApplication.processEvents()

    def click(self, widget, at):
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)

    def test_defaults_are_the_modules(self):
        self.assertEqual((flyout.SETTINGS["duration"], flyout.SETTINGS["closable"],
                          flyout.SETTINGS["autofocus"], flyout.SETTINGS["restoreFocus"]),
                         (500, True, True, True))
        self.assertEqual(self.ctx.transition, "overlay")        # the flyout never pushes the page

    def test_the_flyout_slides_over_a_page_that_stays_put(self):
        self.ctx.show_flyout()
        a = self.ctx.animations()[0]
        a.pause()
        a.setCurrentTime(250)
        q = self.ctx.progress()
        self.assertAlmostEqual(self.ctx.panel_box().x(), -400 * (1 - q))
        self.assertEqual(self.ctx.pusher_transform(), "none")    # `transform: none !important`
        self.assertEqual(self.ctx.pusher_box().x(), 0)
        self.finish()
        self.assertEqual(self.ctx.pusher_transform(), "none")

    def test_focus_moves_to_the_first_action_once_shown_and_back_when_hidden(self):
        self.opener.setFocus()
        self.ctx.show_flyout()
        self.assertEqual(self.ctx.focus_part(), None)
        self.finish()
        self.assertEqual(self.ctx.focus_part(), "cancel")
        self.assertIs(QApplication.focusWidget(), self.ctx.flyout.buttons[0])
        self.ctx.hide_flyout()
        self.finish()
        self.assertIs(QApplication.focusWidget(), self.opener)

    def test_escape_hides_only_once_shown(self):
        self.ctx.show_flyout()
        QTest.keyClick(self.ctx, Qt.Key.Key_Escape)
        self.assertEqual(self.ctx.phase(), "in")
        self.finish()
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Escape)
        self.assertEqual(self.ctx.phase(), "out")
        self.finish()
        self.assertEqual(self.ctx.phase(), "hidden")

    def test_tab_and_shift_tab_stay_inside_the_flyout(self):
        self.ctx.show_flyout()
        self.finish()
        names = []
        for key, mods in ((Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier),) * 3 + \
                         ((Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier),) * 2:
            QTest.keyClick(QApplication.focusWidget(), key, mods)
            names.append(self.ctx.focus_part())
        self.assertEqual(names, ["ok", "cancel", "ok", "cancel", "ok"])

    def test_the_close_icon_and_the_actions_hide_it(self):
        self.ctx.show_flyout()
        self.finish()
        c = self.ctx.flyout.close_rect().center()
        self.click(self.ctx.flyout, QPoint(round(c.x()), round(c.y())))
        self.assertEqual(self.ctx.phase(), "out")
        self.finish()
        self.ctx.show_flyout()
        self.finish()
        self.ctx.flyout.buttons[1].click()
        self.assertEqual(self.ctx.phase(), "out")

    def test_the_header_is_not_a_close_target_but_the_page_is(self):
        self.ctx.show_flyout()
        self.finish()
        self.click(self.ctx.flyout, QPoint(_pushable.OUTSET + 150, _pushable.OUTSET + 50))
        self.assertEqual(self.ctx.phase(), "shown")
        self.click(self.ctx._dim, QPoint(440, 100))
        self.assertEqual(self.ctx.phase(), "out")

    def test_pressing_the_flyout_blurs_the_focused_action(self):
        self.ctx.show_flyout()
        self.finish()
        self.assertEqual(self.ctx.focus_part(), "cancel")
        self.click(self.ctx.flyout, QPoint(_pushable.OUTSET + 150, _pushable.OUTSET + 50))
        self.assertIsNone(self.ctx.focus_part())

    def test_the_close_icon_is_dimmer_until_hovered_and_has_no_transition(self):
        self.ctx.show_flyout()
        self.finish()
        self.assertEqual(self.ctx.flyout.close_opacity(), 0.8)
        self.ctx.flyout.set_close_hover(True)
        self.assertEqual((self.ctx.flyout.close_opacity(), self.ctx.state()), (1.0, "close-hover"))
        self.assertEqual([d["part"] for d in flyout.declared_transitions(self.ctx)],
                         ["pusher", "dimmer"])

    def test_keyboard_shortcuts_off_leaves_escape_alone(self):
        old = flyout.SETTINGS["keyboardShortcuts"]
        flyout.SETTINGS["keyboardShortcuts"] = False
        try:
            self.ctx.show_flyout()
            self.finish()
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Escape)
            self.assertEqual(self.ctx.phase(), "shown")
        finally:
            flyout.SETTINGS["keyboardShortcuts"] = old

    def test_a_flyout_without_actions_takes_the_focus_itself(self):
        ctx = FlyoutContext(self.win, "right", "Flyout", "x", (), False)
        ctx.resize(480, 260)
        ctx.show()
        ctx.show_flyout()
        for a in ctx.animations():
            a.setCurrentTime(a.duration())
            a.stop()
        QApplication.processEvents()
        self.assertIs(QApplication.focusWidget(), ctx.flyout)
        self.assertEqual(ctx.focus_part(), "flyout")


class SizeTest(unittest.TestCase):
    def test_sizes_feed_the_layout(self):
        lay = flyout.layout("top", 480, 260, "", "", "", [QSize(83, 36), QSize(63, 36)], False)
        self.assertEqual(lay.header_h, 0.0)
        self.assertEqual(lay.buttons[1].width(), 63)


if __name__ == "__main__":
    unittest.main()
