# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.slider: geometry, value mapping and the module's input rules."""

import unittest
from unittest import mock

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QComboBox, QLineEdit, QListWidget, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from fomantic_qt import slider
from harness import qt_driver
from tests.qt_cleanup import QtCleanup

LABELS = ((0, "0"), (5, "5"), (10, "10"))


def make(**kw):
    qt_driver.app()
    w = slider.Slider(0, 10, 3, 1, width=368, **kw)
    w.resize(w.sizeHint())
    return w


class _KeySpy(QObject):
    """Records the key presses its parent receives. It never consumes one."""

    def __init__(self, parent):
        super().__init__(parent)
        self.keys = []

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.Type.KeyPress:
            self.keys.append(event.key())
        return False


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_the_numbers_chromium_gives(self):
        g = slider.layout(368, 0, 10, 3, margin=0)
        self.assertEqual(g.box.height(), 49.0)                      # 1em + 21 + 1em
        self.assertEqual((g.inner.x(), g.inner.y(), g.inner.width()), (7.0, 14.0, 354.0))
        self.assertAlmostEqual(g.track.y() - g.inner.y(), 7.6875)   # .55em in 1/64 px
        self.assertAlmostEqual(g.track.height(), 5.59375)
        self.assertAlmostEqual(g.fill.width(), 106.203125)          # 354 - 70%
        self.assertAlmostEqual(g.thumb.x(), 7 + 95.6875)            # calc(30% - 10.5px)
        self.assertEqual(g.thumb.width(), 21.0)

    def test_thumb_overhangs_the_ends(self):
        lo = slider.layout(368, 0, 10, 0, margin=0).thumb
        hi = slider.layout(368, 0, 10, 10, margin=0).thumb
        self.assertEqual(lo.x(), 7 - 10.5)
        self.assertEqual(hi.right(), 7 + 354 + 10.5)

    def test_labels_sit_over_the_track_and_ticks_hang_into_it(self):
        g = slider.layout(368, 0, 10, 3, LABELS, margin=0)
        mid = g.labels[1]
        self.assertAlmostEqual(mid.rect.center().x(), 7 + 354 * 0.5)
        self.assertAlmostEqual(mid.rect.bottom(), g.inner.y())      # translateY(-100%)
        self.assertAlmostEqual(mid.rect.height(), 25.59375)
        self.assertEqual((mid.tick.width(), mid.tick.height()), (1.0, 21.0))
        self.assertAlmostEqual(mid.tick.top(), g.inner.y())
        self.assertAlmostEqual(mid.tick.x(), mid.rect.center().x())


class ValueFromPosition(unittest.TestCase):
    def v(self, x, step=1):
        return slider.value_from_position(x, 23.0, 354.0, 0, 10, step)

    def test_rounds_to_the_closest_step_and_halves_go_up(self):
        self.assertEqual(self.v(23 + 354 * 0.34), 3)
        self.assertEqual(self.v(23 + 354 * 0.351), 4)
        self.assertEqual(slider.value_from_position(20.0, 0.0, 40.0, 0, 10, 5), 5)  # 2.5/5 = 0.5 -> 1 step
        self.assertEqual(self.v(23 + 354 * 0.45), 5)

    def test_beyond_the_track_is_an_end_value(self):
        self.assertEqual(self.v(-100), 0)
        self.assertEqual(self.v(23 - 0.01), 0)
        self.assertEqual(self.v(23 + 354 + 0.01), 10)
        self.assertEqual(self.v(10_000), 10)

    def test_step_zero_does_not_round(self):
        self.assertAlmostEqual(self.v(23 + 354 * 0.123, step=0), 1.23)


class Input(QtCleanup):
    def build(self, **kw):
        return self.shown(make(**kw))

    def key(self, w, k):
        QTest.keyClick(w, k)

    def test_arrow_and_page_keys_step_and_clamp_and_home_end_do_nothing(self):
        w = self.build()
        w.setFocus()
        for k, want in ((Qt.Key.Key_Right, 4), (Qt.Key.Key_Up, 5), (Qt.Key.Key_Left, 4),
                        (Qt.Key.Key_Down, 3), (Qt.Key.Key_PageUp, 5), (Qt.Key.Key_PageDown, 3),
                        (Qt.Key.Key_Home, 3), (Qt.Key.Key_End, 3), (Qt.Key.Key_PageDown, 1),
                        (Qt.Key.Key_PageDown, 0), (Qt.Key.Key_Left, 0)):
            self.key(w, k)
            self.assertEqual(w.value(), want, k)

    def test_a_press_neither_moves_nor_focuses_but_the_release_sets_the_value(self):
        w = self.build()
        g = w.layout()
        at = QPoint(round(g.track.right() - 1), round(g.track.center().y()))
        QTest.mousePress(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        self.assertEqual(w.value(), 3)
        self.assertFalse(w.hasFocus())
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        self.assertEqual(w.value(), 10)
        self.assertFalse(w.hasFocus())

    def test_disabled_ignores_everything(self):
        w = self.build()
        w.setEnabled(False)
        self.assertEqual(w.state(), "disabled")
        self.assertFalse(w.isEnabled())
        w.setFocus()
        self.assertFalse(w.hasFocus())

    def test_tab_focuses_it_a_click_does_not(self):
        self.assertEqual(self.build().focusPolicy(), Qt.FocusPolicy.TabFocus)

    def test_the_thumb_is_hovered_only_inside_its_circle(self):
        w = self.build()
        c = w.thumb_rect().center()
        self.assertTrue(w._over_thumb(c))
        corner = w.thumb_rect().topLeft()
        self.assertFalse(w._over_thumb(corner))     # inside the square, outside the circle

    def test_a_hidden_slider_never_takes_a_key_even_after_an_enter(self):
        # Qt can send an enter to a slider that is hidden (a stale under-mouse widget). It must
        # not then hold the application-wide key filter and swallow arrows meant for others.
        w = make()
        self.addCleanup(QApplication.instance().removeEventFilter, w)
        other = QWidget()
        self.addCleanup(other.deleteLater)
        enter = QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5))
        QApplication.sendEvent(w, enter)
        right = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
        with mock.patch.object(slider.Slider, 'underMouse', return_value=True):
            QApplication.sendEvent(other, right)
            self.assertFalse(w.eventFilter(w, right))
        self.assertEqual(w.value(), 3)

    def press_right_on_a_focused(self, focused_cls):
        """A visible slider the pointer is over, without focus, and a `focused_cls` that has
        focus: one Right arrow is pressed on the focused widget. Returns (the slider's value,
        the keys the focused widget received, which widget has focus afterwards)."""
        qt_driver.app()
        win = QWidget()
        layout = QVBoxLayout(win)
        w = slider.Slider(0, 10, 3, 1, width=368)
        layout.addWidget(w)
        focused = focused_cls()
        layout.addWidget(focused)
        spy = _KeySpy(focused)
        focused.installEventFilter(spy)
        self.shown(win)
        focused.setFocus()
        QApplication.processEvents()
        enter = QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5))
        QApplication.sendEvent(w, enter)  # a visible slider now holds the application filter
        try:
            with mock.patch.object(slider.Slider, 'underMouse', return_value=True):
                QTest.keyClick(focused, Qt.Key.Key_Right)
            owner = QApplication.focusWidget()
            name = 'slider' if owner is w else 'focused' if owner is focused else repr(owner)
            return w.value(), spy.keys, name
        finally:
            QApplication.instance().removeEventFilter(w)

    def test_a_focused_text_field_spin_box_combo_or_list_keeps_the_arrow_keys(self):
        for cls in (QLineEdit, QSpinBox, QComboBox, QListWidget):
            with self.subTest(focused=cls.__name__):
                value, keys, owner = self.press_right_on_a_focused(cls)
                self.assertEqual(value, 3)
                self.assertEqual(keys, [Qt.Key.Key_Right.value])
                self.assertEqual(owner, 'focused')

    def test_a_focused_button_leaves_the_arrow_keys_to_the_slider(self):
        # Control: a widget that does not use the arrow keys does not stop the slider taking them.
        value, keys, owner = self.press_right_on_a_focused(QPushButton)
        self.assertEqual(value, 4)
        self.assertEqual(keys, [])
        self.assertEqual(owner, 'slider')


class DragStepOnTheRealDriver(QtCleanup):
    """The `drag` step through harness.qt_driver.ScenarioPage."""

    def page(self):
        from harness.components.slider import COMPONENT
        return qt_driver.ScenarioPage(COMPONENT, {"s": {"specimen": "sl-slider"}})

    def test_drag_follows_the_pointer_in_whole_steps(self):
        p = self.page()
        try:
            p.drag("s", "thumb", 100, 0)       # 100 px of a 354 px track: 2.82 steps from 3
            self.assertEqual(p.observe({"value": ("s",)})["value"]["s"], 6)
            p.drag("s", "thumb", -1000, 0)     # beyond the left end: the minimum
            self.assertEqual(p.observe({"value": ("s",)})["value"]["s"], 0)
            p.drag("s", "thumb", 0, 40)        # only vertical: unchanged
            self.assertEqual(p.observe({"value": ("s",)})["value"]["s"], 0)
        finally:
            p.close()

    def test_a_movement_key_over_the_slider_focuses_it_and_steps(self):
        p = self.page()
        try:
            p.hover("s", "track")
            p.press("Home")
            self.assertEqual(p.observe({"focused": None, "value": ("s",)}),
                             {"focused": None, "value": {"s": 3}})
            p.press("Right")
            self.assertEqual(p.observe({"focused": None, "value": ("s",)}),
                             {"focused": "s", "value": {"s": 4}})
        finally:
            p.close()


if __name__ == "__main__":
    unittest.main()
