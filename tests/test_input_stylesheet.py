# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.input: the editor ignores an application stylesheet (issues #44 and #67).

`Input` paints its box itself and hosts a frameless editor over the text. An application
stylesheet with a `QLineEdit` rule must not draw a second box, move the text or change its font.
The test sets a hostile stylesheet on the application and compares what the widget paints with
what it paints without one: the two pictures must be the same. ``Search`` and the editor that a
``FormField`` makes for itself have the same protection.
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
from fomantic_qt.form_ui import InlineFormField
from fomantic_qt.input import Input
from fomantic_qt.number_input import NumberInput
from fomantic_qt.search import Search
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
                anim = getattr(t, "anim", t)        # (a Search has some bare animations too)
                anim.setCurrentTime(anim.duration())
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


def focus(w):
    w.field.setFocus()
    QApplication.processEvents()


def select_all(w):
    w.field.setText("selected text")
    w.field.selectAll()
    focus(w)


def filled(w):
    w.field.setText("Some text, in the box")
    return w


def disabled(w):
    w.setEnabled(False)
    return w


class SearchTest(Base):
    def test_text_and_placeholder_are_the_same(self):
        self.same(lambda: Search([]))
        self.same(lambda: filled(Search([])))

        def stop_the_ring(w):       # it turns: two pictures would show it at two places
            w._spin.pause()
            w._spin.setCurrentTime(150)
        self.same(lambda: Search([], loading=True, placeholder="x"), stop_the_ring)

    def test_focus_and_selection_are_the_same(self):
        self.same(lambda: Search([]), focus)
        self.same(lambda: Search([]), select_all)

    def test_a_disabled_search_is_the_same(self):
        self.same(lambda: disabled(Search([])))
        self.same(lambda: disabled(filled(Search([]))))


class FormFieldTest(Base):
    def test_the_own_editor_is_the_same(self):
        for cls in (FormField, InlineFormField):
            with self.subTest(cls.__name__):
                self.same(lambda: cls("Name"))
                self.same(lambda: filled(cls("Name")))

    def test_focus_error_and_selection_are_the_same(self):
        self.same(lambda: FormField("Name"), focus)
        self.same(lambda: FormField("Name"), select_all)
        self.same(lambda: filled(FormField("Name", error=True, prompt="Wrong")))
        self.same(lambda: FormField("Name", error=True), focus)

    def test_a_disabled_field_is_the_same(self):
        self.same(lambda: disabled(FormField("Name")))
        self.same(lambda: disabled(filled(FormField("Name", error=True))))

    def test_a_wrapped_control_keeps_its_stylesheet(self):
        edit = QLineEdit()
        edit.setStyleSheet("color: blue;")
        field = FormField("Name", control=edit)
        self.shown(field)
        field.set_error(True)
        field.setEnabled(False)
        QApplication.processEvents()
        self.assertEqual(edit.styleSheet(), "color: blue;")

    def test_a_new_palette_reaches_the_placeholder_of_the_own_editor(self):
        field = FormField("Name")
        self.shown(field)
        QApplication.processEvents()    # (a focus event that waits would rewrite the sheet)
        pal = field.palette()
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#123456"))
        field.setPalette(pal)
        QApplication.processEvents()
        edit = field.field
        self.assertEqual(edit.palette().color(QPalette.ColorRole.PlaceholderText).name(),
                         "#123456")
        self.assertIn("placeholder-text-color: #ff123456", edit.styleSheet())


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
        "search": lambda: Search([]),
        "search, disabled": lambda: disabled(Search([])),
        "own field": lambda: FormField("Name"),
        "own field, error": lambda: FormField("Name", error=True),
        "own field, disabled": lambda: disabled(FormField("Name")),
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
        # the own editor of a field has no placeholder colour of Fomantic: it has Qt's
        inherited = QWidget().palette().color(QPalette.ColorRole.PlaceholderText)
        qt = inherited.name(QColor.NameFormat.HexArgb)
        inherited.setAlphaF(inherited.alphaF() * 0.45)
        faded = inherited.name(QColor.NameFormat.HexArgb)
        want = {"error": (red, "#ffe7bdbc"), "in a field, error": (red, "#ffe7bdbc"),
                "number": (dark, None), "number, error": (red, None), "dropdown": ("#ff000000", None),
                "search": (dark, "#ffbfbfbf"), "search, disabled": (dark, "#ffbfbfbf"),
                "own field": (dark, qt), "own field, error": (red, qt),
                "own field, disabled": ("#64000000", faded)}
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
        for name in ("search", "own field", "own field, error"):
            made[name].field.setText("HHHH")
        QApplication.processEvents()
        self.assertEqual(darkest(made["error"]).getRgb()[:3], (159, 58, 56))
        self.assertGreater(darkest(made["input"]).red(), 25)        # (87 % black on white is 33)

        def of_editor(name):
            img = picture(made[name].field)
            pixels = [img.pixelColor(x, y) for x in range(40) for y in range(img.height())]
            return max(pixels, key=lambda c: (c.alpha(), -c.green() - c.blue())).getRgb()
        self.assertEqual(of_editor("own field, error")[:3], (159, 58, 56))
        for name in ("search", "own field"):
            self.assertEqual(of_editor(name)[:3], (0, 0, 0), name)
            self.assertLess(of_editor(name)[3], 230, name)      # (87 % black is 222)

    def test_the_focus_colours_are_painted_and_polish_nothing(self):
        """A stylesheet for each focus change would lay out the window each time (#54)."""
        made = self.window()
        for name, rest, focus in (("input", 33, 51), ("in a field", 33, 13),
                                  ("search", 33, 51), ("own field", 33, 13)):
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
        for name in ("input", "error", "number", "search", "own field", "own field, error"):
            w = made[name]
            with mock.patch.object(type(w.field), "setStyleSheet") as polish:
                w._restyle()
                w.update()
            self.assertEqual(polish.call_count, 0, name)


if __name__ == "__main__":
    unittest.main()
