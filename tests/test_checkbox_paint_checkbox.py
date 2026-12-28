# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``paint_checkbox`` paints the pixels of a ``Checkbox`` without a text, in each state and at each scale
(#102). And ``toggle()`` on the dash does what a click does."""

import unittest

from PySide6.QtCore import QPoint, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from fomantic_qt.checkbox import (INTERACTIONS, Checkbox, CheckState, checkbox_size, paint_checkbox,
                                  paint_toggle, toggle_size)
from tests.qt_cleanup import QtCleanup

VALUES = (CheckState.Unchecked, CheckState.Checked, CheckState.PartiallyChecked)
SCALES = (1.0, 1.25, 1.5, 2.0)


def canvas(scale: float = 1.0) -> QImage:
    img = QImage(round(30 * scale), round(30 * scale), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(scale)
    img.fill(QColor("#ffffff"))
    return img


def painted(value, state="default", rect=QRectF(0, 0, 17, 17), scale=1.0) -> QImage:
    img = canvas(scale)
    p = QPainter(img)
    try:
        paint_checkbox(p, rect, value, state)
    finally:
        p.end()
    return img


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()


class PaintTest(Base):
    def widget(self, value, state, scale, at=0) -> QImage:
        w = self.track(Checkbox(""))
        w.setEnabled(state != "disabled")
        w.setCheckState(value)
        w.interaction = lambda: state       # (no pointer and no focus here)
        w._restyle()
        for t in w.tracks():
            t.jump(t.end)
        w.resize(24, 24)        # (larger than the box: at 1.25, the clip of a widget changes the pixels of its edge)
        img = canvas(scale)
        w.render(img, QPoint(at, at), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img

    def test_the_pixels_are_those_of_the_widget(self):
        for scale in SCALES:
            for value in VALUES:
                for state in INTERACTIONS:
                    with self.subTest(scale=scale, value=value, state=state):
                        self.assertEqual(painted(value, state, scale=scale), self.widget(value, state, scale))

    def test_a_disabled_one_is_as_sharp_as_the_widget_at_each_place(self):
        """The painter begins at a fraction of a device pixel, as for a row of a table at 125 %."""
        for scale in SCALES:
            inside = round(5 * scale), round(5 * scale), round(13 * scale), round(13 * scale)   # (not the clip)
            for value in VALUES:
                with self.subTest(scale=scale, value=value):
                    self.assertEqual(painted(value, "disabled", QRectF(3, 3, 17, 17), scale).copy(*inside),
                                     self.widget(value, "disabled", scale, at=3).copy(*inside))

    def test_the_states_differ(self):
        pictures = [painted(v, s) for v in VALUES for s in ("default", "focus", "disabled")]
        for i, a in enumerate(pictures):
            for b in pictures[i + 1:]:
                self.assertNotEqual(a, b)

    def test_a_bool_is_checked_or_not(self):
        self.assertEqual(painted(True), painted(CheckState.Checked))
        self.assertEqual(painted(False), painted(CheckState.Unchecked))

    def test_the_box_is_in_the_middle_of_a_larger_rect(self):
        self.assertEqual((checkbox_size().width(), checkbox_size().height()), (17.0, 17.0))
        big = painted(CheckState.Checked, rect=QRectF(0, 0, 29, 25))
        self.assertEqual(big.copy(6, 4, 17, 17), painted(CheckState.Checked).copy(0, 0, 17, 17))
        self.assertEqual(big.pixelColor(3, 12).name(), "#ffffff")

    def test_an_unknown_state_is_refused(self):
        with self.assertRaisesRegex(ValueError, "checkbox"):
            painted(True, "pressed")

    def test_the_painter_is_left_as_found(self):
        for paint, size in ((paint_checkbox, checkbox_size()), (paint_toggle, toggle_size())):
            for state in ("default", "disabled"):
                img = canvas()
                p = QPainter(img)
                p.setOpacity(0.7)
                seen = []
                for _ in range(2):
                    seen.append((p.opacity(), p.renderHints(), p.hasClipping(), p.pen(), p.font(), p.transform()))
                    paint(p, QRectF(0, 0, size.width(), size.height()), True, state)
                p.end()
                self.assertEqual(seen[0], seen[1])


class ToggleTest(Base):
    def dash(self):
        w = self.shown(Checkbox("Text"))
        w.setCheckState(CheckState.PartiallyChecked)
        said = []
        w.stateChanged.connect(lambda v: said.append(("state", v)))
        w.toggled.connect(lambda on: said.append(("toggled", on, w.checkState())))
        return w, said

    def test_toggle_on_the_dash_does_what_a_click_does(self):
        def click(w):
            QTest.mouseClick(w, w_button)
        from PySide6.QtCore import Qt
        w_button = Qt.MouseButton.LeftButton
        results = []
        for act in (click, Checkbox.toggle, lambda w: w.setChecked(True)):
            w, said = self.dash()
            act(w)
            results.append((w.checkState(), w.is_checked(), w.is_indeterminate(), said))
        self.assertEqual(results[0], (CheckState.Checked, True, False,
                                      [("state", 2), ("toggled", True, CheckState.Checked)]))
        self.assertEqual(results[1:], [results[0]] * 2)

    def test_the_program_can_give_the_dash_from_each_state(self):
        for before in VALUES:
            w = self.track(Checkbox("Text"))
            w.setCheckState(before)
            w.setCheckState(CheckState.PartiallyChecked)
            self.assertEqual((w.checkState(), w.isChecked()), (CheckState.PartiallyChecked, False))


if __name__ == "__main__":
    unittest.main()
