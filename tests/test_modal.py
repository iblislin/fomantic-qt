# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.modal: modal.css's widths and heights and the modal / dimmer
modules' behaviour with their defaults."""

import sys
import unittest

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt import modal
from fomantic_qt.button import Button

BUTTONS = (("Cancel", "basic", "cancel"), ("OK", "primary", "ok"))


class WidthTest(unittest.TestCase):
    def test_computer_widths_are_the_token_px_values(self):
        self.assertEqual([modal.modal_width(s, 1000, 900) for s in ("mini", "tiny", "small", "medium")],
                         [340, 510, 680, 850])

    def test_wider_windows_use_the_larger_monitor_widths(self):
        self.assertEqual(modal.modal_width("tiny", 1200, 900), 540)
        self.assertEqual(modal.modal_width("tiny", 1919, 900), 540)
        self.assertEqual(modal.modal_width("tiny", 1920, 900), 570)
        self.assertEqual(modal.modal_width("medium", 1500, 900), 900)

    def test_the_breakpoints_sit_on_the_media_queries(self):
        self.assertEqual(modal.modal_width("tiny", 991, 800), 0.88 * 0.6 * 800)   # tablet: 88% x ratio
        self.assertEqual(modal.modal_width("tiny", 992, 800), 510)
        self.assertEqual(modal.modal_width("tiny", 767, 700), 0.95 * 700)         # mobile: 95%
        self.assertEqual(modal.modal_width("tiny", 768, 700), 0.88 * 0.6 * 700)

    def test_unknown_size_is_an_error(self):
        with self.assertRaises(ValueError):
            modal.modal_width("colossal", 1000, 900)


class StyleTest(unittest.TestCase):
    def test_header_size_is_1_3em_for_the_small_sizes_and_20px_by_default(self):
        self.assertAlmostEqual(modal.resolve("tiny").header_px, 18.2)
        self.assertEqual(modal.resolve("medium").header_px, 20.0)
        self.assertAlmostEqual(modal.resolve("tiny").header_line_height, 23.4, places=4)

    def test_actions_are_the_off_white_with_a_border(self):
        s = modal.resolve()
        self.assertEqual(s.action_background.name(), "#f9fafb")
        self.assertEqual((s.header_pad, s.content_pad, s.action_pad), ((17.5, 21.0), 21.0, 14.0))
        self.assertEqual((s.button_distance, s.button_margin_right), (10.5, 3.5))


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def lay(self, size="tiny", text="Are you sure you want to delete this file?"):
        sizes = [Button(t, v).sizeHint() for t, v, _ in BUTTONS]
        return modal.layout(size, 1000, 900, "Delete file", text, sizes)

    def test_heights_use_chromium_layout_units(self):
        lay = self.lay()
        self.assertEqual(lay.header_h, 2 * 17.5 + 23.40625 + 1)     # 1.2857em x 18.2 rounded to 1/64
        self.assertEqual(lay.content_h, 2 * 21 + 19.59375)           # 1.4 x 14 truncated to 1/64
        self.assertEqual(lay.actions_h, 1 + 2 * 14 + 36)
        self.assertEqual(lay.height, 186.0)

    def test_buttons_are_right_aligned_with_the_margins_between_them(self):
        lay = self.lay()
        cancel, ok = lay.buttons
        self.assertEqual(ok.right(), 510 - 14 - 3.5)
        self.assertEqual(cancel.right(), ok.left() - 3.5 - 10.5)
        self.assertEqual(ok.top(), lay.header_h + lay.content_h + 1 + 14)

    def test_long_content_wraps_to_more_lines(self):
        lay = self.lay("mini", "word " * 40)
        self.assertGreater(len(lay.content_lines), 1)
        self.assertEqual(lay.content_h, 42 + len(lay.content_lines) * 19.59375)


class ModalWidgetTest(unittest.TestCase):
    """500 ms fade and scale, focus into the modal, the shortcut once it has scaled in."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        self.win = QWidget()
        self.win.resize(1000, 400)
        pal = self.win.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
        self.win.setPalette(pal)
        self.win.setAutoFillBackground(True)
        self.opener = Button("Open", "default", self.win)
        self.opener.move(10, 10)
        self.opener.resize(self.opener.sizeHint())
        self.modal = modal.Modal(self.win, "Delete file", "Sure?", BUTTONS, "tiny")
        self.opener.clicked.connect(self.modal.show_modal)
        self.win.show()
        self.win.activateWindow()
        QApplication.processEvents()

    def tearDown(self):
        self.win.close()

    def finish(self):
        for a in self.modal.animations():
            a.setCurrentTime(a.duration())
            a.stop()
        QApplication.processEvents()

    def test_defaults_are_the_modules(self):
        self.assertEqual(modal.SETTINGS["duration"], 500)
        self.assertEqual([a.duration() for a in self.modal.animations()], [500, 500])
        self.assertEqual(self.modal.phase(), "hidden")
        self.assertFalse(self.modal.isVisible())

    def test_show_fades_the_dimmer_and_scales_the_box_in(self):
        self.modal.show_modal()
        self.assertEqual((self.modal.phase(), self.modal.state()), ("in", "open"))
        p = self.modal.frame_parts()
        self.assertEqual(p["dimmer"]["opacity"], "0")
        self.assertEqual(p["modal"]["transform"], "matrix(0.8, 0, 0, 0.8, 0, 0)")
        self.assertFalse(self.modal._box.isVisible())      # drawn as one layer meanwhile
        self.assertFalse(self.modal.at_rest())
        self.finish()
        self.assertEqual(self.modal.phase(), "shown")
        self.assertTrue(self.modal._box.isVisible())
        self.assertTrue(self.modal.at_rest())

    def test_the_snapshot_layer_is_transparent_around_the_box(self):
        self.modal.show_modal()
        snap = self.modal._snapshot
        self.assertEqual(snap.pixelColor(2, 2).alpha(), 0)   # the shadow's outset, not a backdrop
        self.assertEqual(snap.size(), self.modal._box.size())

    def test_the_box_is_centred_in_the_dimmer(self):
        self.modal.show_modal()
        g = self.modal.box_geometry()
        self.assertEqual(g.width(), 510)
        self.assertEqual(g.height(), 186)
        self.assertEqual(g.center().x(), 500)
        self.assertEqual(g.center().y(), 200)

    def test_focus_moves_to_the_first_action_once_shown(self):
        self.opener.setFocus()
        self.modal.show_modal()
        self.assertEqual(self.modal.focus_part(), None)      # still the opener while animating
        self.finish()
        self.assertEqual(self.modal.focus_part(), "cancel")
        self.assertIs(QApplication.focusWidget(), self.modal.buttons[0])

    def test_escape_closes_only_once_shown(self):
        self.modal.show_modal()
        QTest.keyClick(self.modal, Qt.Key.Key_Escape)
        self.assertEqual(self.modal.phase(), "in")
        self.finish()
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Escape)
        self.assertEqual(self.modal.phase(), "out")
        self.finish()
        self.assertEqual(self.modal.phase(), "hidden")
        self.assertFalse(self.modal.isVisible())

    def test_focus_returns_to_where_it_was(self):
        self.opener.setFocus()
        self.modal.show_modal()
        self.finish()
        self.modal.hide_modal()
        self.finish()
        self.assertIs(QApplication.focusWidget(), self.opener)

    def test_tab_and_shift_tab_stay_inside_the_modal(self):
        self.modal.show_modal()
        self.finish()
        names = []
        for key, mods in ((Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier),) * 3 + \
                         ((Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier),) * 2:
            QTest.keyClick(QApplication.focusWidget(), key, mods)
            names.append(self.modal.focus_part())
        self.assertEqual(names, ["ok", "cancel", "ok", "cancel", "ok"])

    def test_clicking_the_dimmer_closes_but_clicking_the_box_does_not(self):
        self.modal.show_modal()
        self.finish()
        box = self.modal._box
        QTest.mouseClick(box, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(box.width() // 2, modal.OUTSET + 10))
        self.assertEqual(self.modal.phase(), "shown")
        QTest.mouseClick(self.modal, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(20, 20))
        self.assertEqual(self.modal.phase(), "out")

    def test_a_click_while_animating_in_does_not_close_it(self):
        self.modal.show_modal()
        QTest.mouseClick(self.modal, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(20, 20))
        self.assertEqual(self.modal.phase(), "in")

    def test_pressing_a_non_focusable_part_blurs_the_focused_widget(self):
        self.modal.show_modal()
        self.finish()
        self.assertEqual(self.modal.focus_part(), "cancel")
        box = self.modal._box
        QTest.mouseClick(box, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(box.width() // 2, modal.OUTSET + 10))
        self.assertIsNone(self.modal.focus_part())

    def test_the_dimmer_and_the_box_are_composited_as_one_group(self):
        """At the 125 ms frame (both opacities 0.4085) the box's white over the
        dimmed page is 202 in the browser, not the 181 two successive blends give."""
        self.modal.show_modal()
        for a in self.modal.animations():
            a.pause()
            a.setCurrentTime(125)
        QApplication.processEvents()
        img = self.win.grab().toImage()
        g = self.modal.box_geometry()
        x, y = round(g.center().x() + 0.35 * g.width()), round(g.y() + 0.4 * g.height())
        self.assertAlmostEqual(img.pixelColor(x, y).red(), 202, delta=1)
        self.assertAlmostEqual(img.pixelColor(20, 200).red(), 166, delta=1)   # dimmer alone

    def test_a_box_that_no_layout_sized_yet_paints_without_an_exception(self):
        raised = []
        hooks = sys.excepthook, sys.unraisablehook
        sys.excepthook = lambda kind, value, tb: raised.append(repr(value))
        sys.unraisablehook = lambda a: raised.append(repr(a.exc_value))
        try:
            self.modal._box.resize(100, 30)     # what Qt gives a child before a layout does
            self.assertLess(self.modal._box.box_rect().height(), 0)     # less the shadow's room
            self.modal._box.grab()
        except TypeError as e:                  # (PySide can also raise it here)
            raised.append(repr(e))
        finally:
            sys.excepthook, sys.unraisablehook = hooks
        self.assertEqual(raised, [])


class ButtonSizeTest(unittest.TestCase):
    def test_button_sizes_feed_the_layout(self):
        lay = modal.layout("tiny", 1000, 900, "", "", [QSize(83, 36), QSize(63, 36)])
        self.assertEqual(lay.header_h, 0.0)
        self.assertEqual(lay.buttons[1].width(), 63)


if __name__ == "__main__":
    unittest.main()
