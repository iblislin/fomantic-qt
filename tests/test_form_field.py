# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form: `.ui.form .field` flattened from form.css 2.9.4."""

import unittest

from fomantic_qt import form
from fomantic_qt._css import css_colour as rgba


class FieldStyleTest(unittest.TestCase):
    def test_default(self):
        s = form.resolve()
        self.assertEqual((s.label.font_px, s.label.font_weight), (13.0, 700))
        self.assertEqual(rgba(s.label.color), "rgba(0, 0, 0, 0.87)")
        i = s.input
        self.assertEqual(rgba(i.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(i.color), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(i.padding, (9.5, 14.0, 9.5, 14.0))
        self.assertEqual(rgba(i.border_color), "rgba(34, 36, 38, 0.15)")
        self.assertEqual(s.label_gap, 4.0)
        self.assertIsNone(s.required)
        self.assertIsNone(s.prompt)

    def test_focus(self):
        i = form.resolve(state="focus").input
        self.assertEqual(rgba(i.border_color), "rgba(133, 183, 217, 1)")
        self.assertEqual(rgba(i.color), "rgba(0, 0, 0, 0.95)")

    def test_error_and_error_focus(self):
        for state in ("default", "focus"):
            with self.subTest(state=state):
                s = form.resolve(state=state, error=True)
                self.assertEqual(rgba(s.label.color), "rgba(159, 58, 56, 1)")
                self.assertEqual(rgba(s.input.background), "rgba(255, 246, 246, 1)")
                self.assertEqual(rgba(s.input.border_color), "rgba(224, 180, 180, 1)")
                self.assertEqual(rgba(s.input.color), "rgba(159, 58, 56, 1)")

    def test_required_mark(self):
        r = form.resolve(required=True).required
        self.assertEqual(r.text, "*")
        self.assertEqual(rgba(r.color), "rgba(219, 40, 40, 1)")
        self.assertAlmostEqual(r.margin_top, -2.6, places=4)   # -0.2em of 13 px
        self.assertAlmostEqual(r.margin_left, 2.6, places=4)

    def test_prompt_is_a_basic_red_pointing_label_with_form_colours(self):
        p = form.resolve(error=True, prompt=True).prompt
        self.assertEqual(rgba(p.box.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(p.box.border_color), "rgba(224, 180, 180, 1)")
        self.assertEqual(rgba(p.box.color), "rgba(159, 58, 56, 1)")
        self.assertEqual(p.box.border_width, (1.0, 1.0, 1.0, 1.0))
        self.assertEqual(p.arrow.direction, "above")
        self.assertEqual(rgba(p.arrow.border_color), "rgba(224, 180, 180, 1)")
        self.assertEqual(rgba(p.arrow.background), "rgba(255, 255, 255, 1)")
        self.assertAlmostEqual(p.margins[0], 12.0, places=3)


class FieldWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_layout(self):
        w = form.FormField("Name", width=368)
        self.assertEqual(w.input_rect().y(), 24.0)       # label line 20 + 4
        self.assertEqual(w.input_rect().height(), 38.0)
        self.assertEqual(w.sizeHint().height(), 62)
        e = form.FormField("Name", error=True, prompt="Please enter a value", width=368)
        pr = e.prompt_rect()
        self.assertEqual(pr.y(), 74.0)                    # 62 + 1em pointing margin
        self.assertEqual(e.sizeHint().height(), 100)

    def test_value_and_focus_proxy(self):
        w = form.FormField("Name")
        self.assertIs(w.focusProxy(), w.field)
        w.field.setText("x")
        self.assertEqual(w.value(), "x")


if __name__ == "__main__":
    unittest.main()
