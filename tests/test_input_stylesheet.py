# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.input: the editor ignores an application stylesheet (issue #44).

`Input` paints its box itself and hosts a frameless editor over the text. An application
stylesheet with a `QLineEdit` rule must not draw a second box, move the text or change its font.
The test sets a hostile stylesheet on the application and compares what the widget paints with
what it paints without one: the two pictures must be the same.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt.input import Input
from fomantic_qt.number_input import NumberInput
from tests.qt_cleanup import QtCleanup

HOSTILE = """
QLineEdit, QAbstractSpinBox, QSpinBox, QDoubleSpinBox {
    border: 4px solid #ff0000; border-radius: 12px; background: #ffff00; padding: 18px;
    margin: 6px; min-height: 70px; min-width: 300px; color: #00aa00; font-size: 33px;
    font-family: "DejaVu Serif"; font-weight: 900; font-style: italic;
    selection-background-color: #ff00ff; selection-color: #00ffff;
}
QLineEdit:focus, QAbstractSpinBox:focus { border: 4px dashed #0000ff; background: #ffcc00; }
QLineEdit:hover { background: #00ffff; }
QLineEdit:disabled { color: #888888; background: #cccccc; }
QLineEdit[readOnly="true"] { background: #eeeeee; }
"""


def picture(w):
    img = QImage(w.size(), QImage.Format.Format_ARGB32)
    img.fill(0)
    w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
    return img


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def pictures(self, make, prepare=None):
        """(without, with) an application stylesheet: what `make()` paints in each."""
        app = QApplication.instance()
        out = []
        for sheet in ("", HOSTILE):
            app.setStyleSheet(sheet)
            self.addCleanup(app.setStyleSheet, "")
            w = make()
            w.resize(w.sizeHint())
            self.shown(w)
            if prepare is not None:
                prepare(w)
            QApplication.processEvents()
            for t in w.tracks():        # the colour transitions end, so the picture does not depend on timing
                t.anim.setCurrentTime(t.anim.duration())
            QApplication.processEvents()
            out.append((picture(w), w))
        app.setStyleSheet("")
        return out

    def same(self, make, prepare=None):
        (plain, a), (hostile, b) = self.pictures(make, prepare)
        self.assertEqual(a.size(), b.size())
        self.assertEqual(a.field.geometry(), b.field.geometry())
        self.assertEqual(plain, hostile)


class InputTest(Base):
    def test_a_filled_input_paints_the_same_under_a_hostile_stylesheet(self):
        def make():
            w = Input(placeholder="name")
            w.field.setText("Some text, in the box")
            return w
        self.same(make)

    def test_the_placeholder_is_the_same(self):
        self.same(lambda: Input(placeholder="you@example.com"))

    def test_focus_hover_and_error_are_the_same(self):
        def prepare(w):
            w.field.setFocus()
            QApplication.processEvents()
        self.same(lambda: Input(placeholder="x"), prepare)
        self.same(lambda: Input(placeholder="x", error=True), prepare)

    def test_a_disabled_input_is_the_same(self):
        self.same(lambda: Input(placeholder="x", disabled=True))

    def test_a_labeled_input_with_an_icon_is_the_same(self):
        self.same(lambda: Input(placeholder="x", icon="search", label="http://"))

    def test_the_selection_colours_are_the_application_palette_not_the_stylesheet(self):
        def prepare(w):
            w.field.setText("selected text")
            w.field.selectAll()
            w.field.setFocus()
            QApplication.processEvents()
        self.same(lambda: Input(), prepare)

    def test_the_editor_keeps_its_font_whatever_the_stylesheet_says(self):
        (_, a), (_, b) = self.pictures(lambda: Input(placeholder="x"))
        self.assertEqual(a.field.font().pixelSize(), 14)
        self.assertEqual(b.field.fontInfo().pixelSize(), a.field.fontInfo().pixelSize())
        self.assertEqual(b.field.fontInfo().family(), a.field.fontInfo().family())
        self.assertEqual(b.field.minimumSizeHint(), a.field.minimumSizeHint())

    def test_the_control_the_hostile_stylesheet_does_restyle_a_plain_line_edit(self):
        """Without this the tests above could pass on a stylesheet that matches nothing."""
        from PySide6.QtWidgets import QLineEdit
        app = QApplication.instance()
        shots = []
        for sheet in ("", HOSTILE):
            app.setStyleSheet(sheet)
            self.addCleanup(app.setStyleSheet, "")
            edit = QLineEdit("text")
            self.shown(edit)
            QApplication.processEvents()
            shots.append((picture(edit), edit.sizeHint()))
        app.setStyleSheet("")
        self.assertNotEqual(shots[0][1], shots[1][1])


class NumberInputTest(Base):
    def test_a_number_input_is_the_same(self):
        def make():
            w = NumberInput(placeholder="n")
            w.field.setValue(42)
            return w
        self.same(make)

    def test_a_number_input_with_focus_is_the_same(self):
        def prepare(w):
            w.field.setFocus()
            QApplication.processEvents()
        self.same(lambda: NumberInput(placeholder="n"), prepare)


if __name__ == "__main__":
    unittest.main()
