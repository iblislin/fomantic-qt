# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form.FormField: a field without a label (issue #46).

Fomantic's `.ui.form .field > .ui.checkbox` has no `<label>`: nothing sits above the control and
no `margin-bottom` of a label separates them. ``label=None`` is that field; ``label=""`` is still
a label that is empty, with its line and its gap (the earlier pixels).
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QWidget

from fomantic_qt import form


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def picture(self, w):
        w.resize(w.sizeHint())
        img = QImage(w.size(), QImage.Format.Format_ARGB32)
        img.fill(0xffffffff)
        w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img


class NoLabelTest(Base):
    def test_the_label_block_and_the_gap_are_gone(self):
        w = form.FormField(None, width=368)
        self.assertFalse(w.has_label())
        self.assertEqual(w.label_lines(), [])
        self.assertTrue(w.label_rect().isEmpty())
        self.assertEqual(w.input_rect().y(), 0.0)
        self.assertEqual((w.input_rect().height(), w.sizeHint().height()), (38.0, 38))

    def test_an_empty_label_is_still_a_line_with_its_gap(self):
        w = form.FormField("", width=368)
        self.assertTrue(w.has_label())
        self.assertEqual(w.label_lines(), [""])
        self.assertEqual((w.label_rect().height(), w.input_rect().y()), (20.0, 24.0))
        self.assertEqual(w.sizeHint().height(), 62)
        self.assertEqual(form.FormField(width=368).input_rect().y(), 24.0)      # the default

    def test_the_field_is_exactly_as_tall_as_its_control_and_prompt(self):
        w = form.FormField(None, error=True, prompt="Please enter a value", width=368)
        self.assertEqual(w.prompt_rect().y(), 50.0)        # 38 + the pointing label's 12
        self.assertEqual(w.sizeHint().height(), 76)

    def test_a_wrapped_control_starts_at_the_top(self):
        from PySide6.QtWidgets import QCheckBox
        c = QCheckBox("Enable")
        w = form.FormField(None, width=368, control=c)
        hint = c.sizeHint()
        self.assertEqual(c.geometry().getRect(), (0, 0, hint.width(), hint.height()))
        self.assertEqual(w.sizeHint().height(), hint.height())

    def test_a_fluid_input_control_fills_the_top_row(self):
        from fomantic_qt.input import Input
        c = Input()
        w = form.FormField(None, width=368, control=c)
        self.assertEqual(c.geometry().getRect(), (0, 0, 368, 38))

    def test_the_required_mark_needs_a_label(self):
        w = form.FormField(None, required=True, width=368)
        self.assertEqual(w._required_extent(), 0.0)
        plain = form.FormField(None, width=368)
        self.assertEqual(self.picture(w), self.picture(plain))

    def test_the_input_is_painted_at_the_top_edge(self):
        w = form.FormField(None, width=368)
        img = self.picture(w)
        self.assertNotEqual(img.pixelColor(100, 0).rgb(), 0xffffffff)         # the border row
        labelled = self.picture(form.FormField("", width=368))
        self.assertEqual(labelled.pixelColor(100, 0).rgb(), 0xffffffff)       # an empty label above it

    def test_the_natural_width_is_the_controls(self):
        w = form.FormField(None, width=None)
        self.assertEqual(w.natural_width(), w._input_width())
        self.assertEqual(w.min_layout_width(), w._input_width())
        self.assertEqual(w.sizeHint().height(), 38)

    def test_a_field_that_follows_its_layout_keeps_no_label_height(self):
        w = form.FormField(None, width=None)
        self.assertTrue(w.hasHeightForWidth())
        for width in (200, 300, 500):
            self.assertEqual(w.heightForWidth(width), 38)

    def test_error_and_focus_still_work(self):
        w = form.FormField(None, width=368)
        w.set_error(True, "Bad")
        self.assertEqual(w.prompt_rect().y(), 50.0)
        w.set_error(False)
        self.assertIsNone(w.prompt_rect())


if __name__ == "__main__":
    unittest.main()
