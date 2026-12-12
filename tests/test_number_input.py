# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.number_input: `.ui.input` over `<input type="number">`, backed by a spin box."""

import unittest

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QSpinBox, QVBoxLayout, QWidget

from fomantic_qt import number_input as ni
from tests.qt_cleanup import QtCleanup


def wheel(widget, delta=120):
    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, delta),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                        Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)
    return event


class LengthOfNumberTest(unittest.TestCase):
    def test_characters_of_the_decimal_text(self):
        # Blink's LengthOfNumber: the length of Decimal::toString()
        for number, chars in ((0, 1), (100, 3), (-5, 2), (0.1, 3), (2 ** 31 - 1, 10),
                              (0.25, 4), (1e-3, 5), (30.0, 2)):
            with self.subTest(number=number):
                self.assertEqual(ni.length_of_number(number), chars)


class NumberInputTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_width_counts_the_longest_of_min_max_step_plus_the_spin_button(self):
        # Chromium, min 0 max 100 step 1: size 3 -> 8 x 3 + 19 - 8 = 35, + 15 px spin button,
        # + 2 x 14 padding + 2 x 1 border = 80 (measured in the harness)
        w = ni.NumberInput(0, 100, 1, 30)
        self.assertEqual(w.sizeHint().width(), 80)
        self.assertEqual(w.sizeHint().height(), 38)
        wide = ni.NumberInput(0, 2 ** 31 - 1, 1, 30)          # size 10: 8 x 10 + 11 + 15 + 30
        self.assertEqual(wide.sizeHint().width(), 136)
        # "-10", "5" and "0.25": the longest is 4 characters
        self.assertEqual(ni.NumberInput(-10, 5, 0.25, decimals=2).field_size()[0],
                         2 + 28 + (8 * 4 + 19 - 8) + 15)

    def test_text_area_leaves_the_spin_button_out(self):
        w = ni.NumberInput(0, 100, 1, 30)
        fr, tr = w.field_rect(), w.text_rect()
        self.assertEqual(tr.right(), fr.right() - 1 - 14 - 15)
        self.assertEqual(w.spin_rect().left(), tr.right())
        self.assertEqual((w.spin_rect().width(), w.spin_rect().height()), (15, 16))

    def test_value_text_sits_where_chromium_paints_it(self):
        # Chromium's screenshot of `<input type=number value=30>` (harness, default state): the
        # ink of "30" spans columns 16-30 and rows 15-24 of the 80 x 38 box. The probes of the
        # harness compare an ink pixel's colour inside a box, so a shift of a pixel or two
        # is pinned here (it was a row high while the editor's top edge was rounded to even).
        from PySide6.QtGui import qGray
        w = ni.NumberInput(0, 100, 1, 30)
        w.resize(w.sizeHint())
        self.shown(w)
        img = w.grab().toImage()
        ink = [(x, y) for x in range(5, 48) for y in range(5, 33)
               if qGray(img.pixel(x, y)) < 150]
        xs, ys = [p[0] for p in ink], [p[1] for p in ink]
        self.assertEqual((min(xs), max(xs), min(ys), max(ys)), (16, 30, 15, 24))

    def test_unit_is_a_right_label(self):
        w = ni.NumberInput(0, 100, 1, 30, unit="sec")
        self.assertEqual((w.label_text, w.label_side), ("sec", "right"))
        self.assertEqual(w.field_rect().x(), 0.0)
        self.assertEqual(w.label_rect().x(), w.field_rect().right())

    def test_integer_and_decimal_editors(self):
        i = ni.NumberInput(0, 10, 2, 4)
        self.assertIsInstance(i.field, QSpinBox)
        self.assertEqual((i.value(), i.text(), i.step()), (4, "4", 2))
        d = ni.NumberInput(0.0, 1.0, 0.1, 0.5, decimals=2)
        self.assertIsInstance(d.field, QDoubleSpinBox)
        self.assertEqual((d.value(), d.text()), (0.5, "0.50"))
        self.assertIsInstance(d.value(), float)

    def test_keys_step_the_value_and_signal(self):
        w = ni.NumberInput(0, 100, 1, 30)
        seen = []
        w.valueChanged.connect(seen.append)
        self.shown(w)
        w.field.setFocus()
        QTest.keyClick(w.field, Qt.Key.Key_Up)
        QTest.keyClick(w.field, Qt.Key.Key_Up)
        QTest.keyClick(w.field, Qt.Key.Key_Down)
        self.assertEqual((w.value(), seen), (31, [31, 32, 31]))
        QTest.keyClick(w.field, Qt.Key.Key_PageUp)             # ten steps
        self.assertEqual(w.value(), 41)

    def test_typing_accepts_digits_within_the_range_only(self):
        w = ni.NumberInput(0, 100, 1, 3)
        self.shown(w)
        w.field.setFocus()
        w.field.lineEdit().selectAll()
        QTest.keyClicks(w.field.lineEdit(), "x7a")
        self.assertEqual(w.text(), "7")
        QTest.keyClicks(w.field.lineEdit(), "5")                # 75, in range
        self.assertEqual(w.value(), 75)
        QTest.keyClicks(w.field.lineEdit(), "5")                # 755 is out of range: refused
        self.assertEqual(w.value(), 75)

    def test_wheel_steps_only_while_focused(self):
        host = QWidget()
        lay = QVBoxLayout(host)
        w = ni.NumberInput(0, 100, 1, 30)
        lay.addWidget(w)
        self.shown(host)
        self.assertFalse(w.field.hasFocus())
        ev = wheel(w.field)
        self.assertEqual(w.value(), 30)                         # unfocused: the page scrolls
        self.assertFalse(ev.isAccepted())
        w.field.setFocus()
        QApplication.processEvents()
        self.assertTrue(w.field.hasFocus())
        ev = wheel(w.field)
        self.assertEqual(w.value(), 31)                         # focused: it steps
        self.assertTrue(ev.isAccepted())

    def test_spin_button_shows_on_focus_and_steps_on_click(self):
        w = ni.NumberInput(0, 100, 1, 30)
        self.shown(w)
        self.assertFalse(w.spin_visible())
        w.field.setFocus()
        QApplication.processEvents()
        self.assertTrue(w.spin_visible())
        r = w.spin_rect()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(int(r.center().x()), int(r.top()) + 3))
        self.assertEqual(w.value(), 31)                         # top half: up
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(int(r.center().x()), int(r.bottom()) - 3))
        self.assertEqual(w.value(), 30)                         # bottom half: down

    def test_disabled_input_shows_no_spin_button(self):
        w = ni.NumberInput(0, 100, 1, 30, disabled=True)
        self.shown(w)
        self.assertFalse(w.spin_visible())

    def test_focus_restyles_the_box(self):
        w = ni.NumberInput(0, 100, 1, 30)
        self.shown(w)
        self.assertEqual(w.state(), "default")
        w.field.setFocus()
        QApplication.processEvents()
        self.assertEqual(w.state(), "focus")
        self.assertIs(w.focusProxy(), w.field)

    def test_focus_on_the_inner_line_edit_restyles_too(self):
        w = ni.NumberInput(0, 100, 1, 30)
        self.shown(w)
        w.field.lineEdit().setFocus()
        QApplication.processEvents()
        self.assertEqual(w.state(), "focus")
        self.assertEqual(w.field.lineEdit().palette().color(
            w.field.lineEdit().palette().ColorRole.Text).alpha(), round(0.8 * 255))

    def test_error_can_be_set_later(self):
        w = ni.NumberInput(0, 100, 1, 30)
        w.set_error(True)
        self.assertEqual(w.style_now().field.background.green(), 246)


if __name__ == "__main__":
    unittest.main()
