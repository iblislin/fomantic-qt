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
from unittest import mock

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QPalette, QRegion
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QVBoxLayout, QWidget

from fomantic_qt.calendar import CalendarField
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.form import FormField
from fomantic_qt.input import Input
from fomantic_qt.number_input import NumberInput
from harness import qt_driver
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


class ColourTest(Base):
    """The colours of an editor that was shown and never had the focus (#66). The tests above
    compare two pictures, and both had lost them."""

    EDITORS = {
        "input": lambda: Input(placeholder="name"),
        "error": lambda: Input(placeholder="name", error=True),
        "disabled": lambda: Input(placeholder="name", disabled=True),
        "in a field": lambda: FormField("Name", control=Input(placeholder="name")),
        "in a field, error": lambda: FormField("Name", error=True,
                                               control=Input(placeholder="name", error=True)),
        "number": lambda: NumberInput(0, 100, 1, 88),
        "number, error": lambda: NumberInput(0, 100, 1, 88, error=True),
        "calendar": lambda: CalendarField(placeholder="a day"),
        "dropdown": lambda: Dropdown(["a", "b"], search=True),
    }

    def window(self):
        """Every editor in one window; a button has the focus."""
        window = QWidget()
        column = QVBoxLayout(window)
        button = QPushButton("OK")
        column.addWidget(button)
        made = {name: make() for name, make in self.EDITORS.items()}
        for w in made.values():
            column.addWidget(w)
        self.addCleanup(qt_driver.dispose, window)
        window.show()
        button.setFocus()
        QApplication.processEvents()
        self.assertIs(QApplication.focusWidget(), button)
        return made

    def assertColours(self, made, when) -> None:
        grey, dark, red = "#debfbfbf", "#de000000", "#ff9f3a38"
        want = {"error": (red, "#ffe7bdbc"), "in a field, error": (red, "#ffe7bdbc"),
                "number": (dark, None), "number, error": (red, None), "dropdown": ("#ff000000", None)}
        for name, w in made.items():
            edit = w.findChild(QLineEdit)
            group = QPalette.ColorGroup.Active if edit.isEnabled() else QPalette.ColorGroup.Disabled
            text, placeholder = (edit.palette().color(group, role).name(QColor.NameFormat.HexArgb)
                                 for role in (QPalette.ColorRole.Text,
                                              QPalette.ColorRole.PlaceholderText))
            wanted = want.get(name, (dark, grey))
            self.assertEqual(text, wanted[0], (name, when))
            if wanted[1] is not None:
                self.assertEqual(placeholder, wanted[1], (name, when))

    def test_they_are_right_before_the_first_focus_and_after_a_new_stylesheet(self):
        app = QApplication.instance()
        self.addCleanup(app.setStyleSheet, "")
        for sheet in ("", "QLabel { color: red; }", HOSTILE):
            app.setStyleSheet(sheet)
            made = self.window()
            self.assertColours(made, f"shown with {sheet[:12]!r}")
            for later in ("", HOSTILE, "QLabel { color: blue; }"):
                app.setStyleSheet(later)
                QApplication.processEvents()
                self.assertColours(made, f"then {later[:12]!r}")

    def test_they_are_painted(self):
        def darkest(w):
            img = picture(w)
            field = w.field_rect().toRect().adjusted(8, 8, -8, -8)
            pixels = [img.pixelColor(x, y) for x in range(field.left(), field.right())
                      for y in range(field.top(), field.bottom())]
            return min(pixels, key=lambda c: c.green() + c.blue())
        made = self.window()
        made["error"].field.setText("HHHH")
        made["input"].field.setText("HHHH")
        QApplication.processEvents()
        self.assertEqual(darkest(made["error"]).getRgb()[:3], (159, 58, 56))
        self.assertGreater(darkest(made["input"]).red(), 25)        # (87 % black on white is 33)

    def test_the_focus_colours_are_painted_and_polish_nothing(self):
        """A stylesheet for each focus change would lay out the window each time (#54)."""
        made = self.window()
        for name, rest, focus in (("input", 33, 51), ("in a field", 33, 13)):
            w = made[name]
            edit = w.findChild(QLineEdit)
            edit.setText("HHHHHHHH")            # (the caret is at the end)

            def darkest():
                QApplication.processEvents()
                img = picture(edit)
                return min(img.pixelColor(x, y).lightness() if img.pixelColor(x, y).alpha() == 255
                           else 255 - img.pixelColor(x, y).alpha()
                           for x in range(0, 40) for y in range(img.height()))
            self.assertAlmostEqual(darkest(), rest, delta=2, msg=name)
            with mock.patch.object(QLineEdit, "setStyleSheet") as polish:
                edit.setFocus()
                self.assertAlmostEqual(darkest(), focus, delta=2, msg=name)
                edit.clearFocus()
                self.assertAlmostEqual(darkest(), rest, delta=2, msg=name)
            self.assertEqual(polish.call_count, 0, name)

    def test_a_restyle_with_the_same_colours_does_not_polish_the_editor_again(self):
        made = self.window()
        for name in ("input", "error", "number"):
            w = made[name]
            with mock.patch.object(type(w.field), "setStyleSheet") as polish:
                w._restyle()
                w.update()
            self.assertEqual(polish.call_count, 0, name)


if __name__ == "__main__":
    unittest.main()
