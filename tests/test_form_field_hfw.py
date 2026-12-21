# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form.FormField: a control whose height depends on its width (issue #48).

A control such as a row of action buttons wraps under the input when the row is narrow, so its
height is ``heightForWidth(width)``, not its size hint's. The field uses it for the control's box
(``input_rect()``, the control's geometry), for ``sizeHint()`` and for its own ``heightForWidth()``,
and has height for width itself.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication, QSizePolicy, QVBoxLayout, QWidget

from fomantic_qt import form


class Wrapping(QWidget):
    """A control as tall as one row (38 px) from 300 px wide, and two rows (80 px) below that."""

    def __init__(self, expanding=True, parent=None):
        super().__init__(parent)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding if expanding
                             else QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.asked = []

    def sizeHint(self):
        return QSize(300, 38)

    def minimumSizeHint(self):
        return QSize(120, 38)

    def heightForWidth(self, width):
        self.asked.append(width)
        return 38 if width >= 300 else 80


class Plain(QWidget):
    def sizeHint(self):
        return QSize(300, 38)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()


class FieldHeightTest(Base):
    def test_a_fixed_field_uses_the_control_height_at_its_width(self):
        c = Wrapping()
        w = form.FormField("Name", width=368, control=c)
        self.assertEqual(w.input_rect().height(), 38.0)
        self.assertEqual(w.sizeHint().height(), 24 + 38)
        narrow = form.FormField("Name", width=200, control=Wrapping())
        self.assertEqual(narrow.input_rect().height(), 80.0)
        self.assertEqual(narrow.sizeHint().height(), 24 + 80)
        self.assertEqual(narrow.control.geometry().getRect(), (0, 24, 200, 80))

    def test_a_field_that_follows_its_layout_has_the_height_at_each_width(self):
        w = form.FormField("Name", width=None, control=Wrapping())
        self.assertTrue(w.hasHeightForWidth())
        self.assertEqual(w.heightForWidth(400), 24 + 38)
        self.assertEqual(w.heightForWidth(300), 24 + 38)
        self.assertEqual(w.heightForWidth(299), 24 + 80)
        self.assertEqual(w.heightForWidth(250), 24 + 80)

    def test_the_label_and_the_control_both_count(self):
        w = form.FormField("A label that is long enough to wrap in a narrow field of text",
                           width=None, control=Wrapping())
        narrow, wide = w.heightForWidth(250), w.heightForWidth(600)
        labels = len(w._label_lines_in(250)) - len(w._label_lines_in(600))
        self.assertEqual(narrow - wide, labels * 20 + (80 - 38))

    def test_a_prompt_follows_the_taller_control(self):
        w = form.FormField("Name", width=200, control=Wrapping(), error=True, prompt="Bad")
        self.assertEqual(w.prompt_rect().y(), 24 + 80 + 12.0)
        self.assertEqual(w.sizeHint().height(), round(w.prompt_rect().bottom()))

    def test_it_reports_height_for_width_even_with_a_fixed_width(self):
        self.assertTrue(form.FormField("Name", width=368, control=Wrapping()).hasHeightForWidth())
        self.assertFalse(form.FormField("Name", width=368, control=Plain()).hasHeightForWidth())
        self.assertFalse(form.FormField("Name", width=368).hasHeightForWidth())

    def test_a_fixed_field_gives_the_same_height_at_any_width(self):
        w = form.FormField("Name", width=200, control=Wrapping())
        self.assertEqual({w.heightForWidth(x) for x in (100, 200, 900)}, {24 + 80})

    def test_a_control_that_does_not_stretch_gets_the_width_of_its_hint(self):
        c = Wrapping(expanding=False)
        w = form.FormField("Name", width=368, control=c)
        self.assertEqual(c.geometry().width(), 300)
        self.assertEqual(c.geometry().height(), 38)
        small = form.FormField("Name", width=250, control=Wrapping(expanding=False))
        self.assertEqual(small.control.geometry().getRect(), (0, 24, 250, 80))   # held to the field

    def test_the_control_is_asked_for_the_width_it_gets(self):
        c = Wrapping()
        form.FormField("Name", width=222, control=c)
        self.assertIn(222, c.asked)

    def test_the_field_can_be_as_narrow_as_the_control_minimum(self):
        w = form.FormField("Name", width=None, control=Wrapping())
        self.assertEqual(w.min_layout_width(), 120.0)
        self.assertEqual(w.minimumSizeHint().width(), 120)
        self.assertEqual(w.sizeHint().width(), 300)          # the one-row width
        plain = form.FormField("Name", width=None, control=Plain())
        self.assertEqual(plain.min_layout_width(), 300.0)    # as before: a layout does not squeeze it

    def test_a_control_without_height_for_width_is_as_before(self):
        w = form.FormField("Name", width=368, control=Plain())
        self.assertEqual((w.input_rect().height(), w.sizeHint().height()), (38.0, 62))
        self.assertEqual(w.heightForWidth(368), 62)

    def test_a_negative_answer_falls_back_to_the_size_hint(self):
        class Unknown(Wrapping):
            def heightForWidth(self, width):
                return -1
        w = form.FormField("Name", width=200, control=Unknown())
        self.assertEqual(w.input_rect().height(), 38.0)


class InLayoutTest(Base):
    def test_a_layout_gives_the_field_the_height_of_its_width(self):
        host = QWidget()
        lay = QVBoxLayout(host)
        field = form.FormField("Name", width=None, control=Wrapping())
        lay.addWidget(field)
        lay.setContentsMargins(0, 0, 0, 0)
        host.show()
        self.addCleanup(host.deleteLater)
        # the layout asks the field: its height at 250 and at 400 px
        self.assertTrue(lay.hasHeightForWidth())
        self.assertEqual((lay.heightForWidth(250), lay.heightForWidth(400)), (24 + 80, 24 + 38))
        host.resize(250, lay.heightForWidth(250))
        QApplication.processEvents()
        self.assertEqual((field.width(), field.height()), (250, 24 + 80))
        self.assertEqual(field.control.geometry().getRect(), (0, 24, 250, 80))
        host.resize(400, lay.heightForWidth(400))
        QApplication.processEvents()
        self.assertEqual((field.width(), field.height()), (400, 24 + 38))
        self.assertEqual(field.control.geometry().getRect(), (0, 24, 400, 38))


if __name__ == "__main__":
    unittest.main()
