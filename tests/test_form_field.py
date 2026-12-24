# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form: `.ui.form .field` flattened from form.css 2.9.4."""

import unittest

from PySide6.QtWidgets import QApplication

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


class WrappedControlTest(unittest.TestCase):
    """``FormField(label, control=...)``: the field around any widget."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_an_input_fills_the_field_under_the_label(self):
        from fomantic_qt.input import Input
        c = Input()
        w = form.FormField("Name", width=368, control=c)
        self.assertIs(c.parent(), w)
        self.assertEqual((w.input_rect().x(), w.input_rect().y()), (0.0, 24.0))
        self.assertEqual((w.input_rect().width(), w.input_rect().height()), (368.0, 38.0))
        self.assertEqual(c.geometry().getRect(), (0, 24, 368, 38))
        self.assertTrue(c.fluid and c.in_form)             # `.ui.form .field .ui.input`
        self.assertEqual(w.sizeHint().height(), 62)

    def test_a_control_that_cannot_stretch_keeps_its_size_hint(self):
        from PySide6.QtWidgets import QCheckBox
        c = QCheckBox("Enable")
        w = form.FormField("Name", width=368, control=c)
        hint = c.sizeHint()
        self.assertEqual(c.geometry().getRect(), (0, 24, hint.width(), hint.height()))
        self.assertEqual(w.input_rect().height(), float(hint.height()))
        self.assertEqual(w.sizeHint().height(), 24 + hint.height())

    def test_a_control_wider_than_the_field_is_held_to_it(self):
        from PySide6.QtWidgets import QCheckBox
        c = QCheckBox("a long label " * 20)
        w = form.FormField("Name", width=200, control=c)
        self.assertEqual((c.geometry().width(), c.parentWidget()), (200, w))

    def test_the_prompt_sits_under_the_control(self):
        from fomantic_qt.input import Input
        w = form.FormField("Name", error=True, prompt="Please enter a value", width=368,
                           control=Input())
        self.assertEqual(w.prompt_rect().y(), 74.0)        # 24 + 38 + 12
        self.assertEqual(w.sizeHint().height(), 100)

    def test_error_reaches_the_control(self):
        from fomantic_qt.input import Input
        c = Input()
        w = form.FormField("Name", width=368, control=c)
        self.assertFalse(c.error)
        w.set_error(True, "Bad")
        self.assertTrue(c.error)
        self.assertEqual(w.prompt_text, "Bad")
        w.set_error(False)
        self.assertFalse(c.error)
        constructed = form.FormField("Name", error=True, prompt="Bad", control=Input())
        self.assertTrue(constructed.control.error)

    def test_a_control_without_set_error_is_left_alone(self):
        from PySide6.QtWidgets import QCheckBox
        w = form.FormField("Name", error=True, prompt="Bad", control=QCheckBox("x"))
        w.set_error(False)                                  # no AttributeError

    def test_value_and_focus_are_the_controls(self):
        from fomantic_qt.input import Input
        from fomantic_qt.number_input import NumberInput
        c = Input()
        w = form.FormField("Name", control=c)
        self.addCleanup(w.close)        # left open, it takes the hover of later tests
        w.show()
        self.assertIs(w.focusProxy(), c)
        self.assertIs(w.field, c)
        c.field.setText("Ada")
        self.assertEqual(w.value(), "Ada")
        n = form.FormField("Age", control=NumberInput(0, 100, 1, 30))
        self.assertEqual(n.value(), 30)

    def test_a_labeled_control_leaves_the_label_its_room(self):
        from fomantic_qt.number_input import NumberInput
        c = NumberInput(0, 100, 1, 30, unit="sec")
        w = form.FormField("Name", width=368, control=c)
        self.assertIs(c.parentWidget(), w)
        self.assertEqual(c.field_rect().width(), 368 - c.label_width())
        self.assertEqual(c.label_rect().right(), 368.0)

    def test_the_input_in_a_form_fades_its_text_colour(self):
        from fomantic_qt.input import Input
        c = Input()
        w = form.FormField("Name", control=c)
        self.addCleanup(w.close)        # left open, it takes the hover of later tests
        w.show()
        self.assertEqual([t.prop for t in w.tracks()], ["color", "border-color"])
        c.field.setFocus()
        QApplication.processEvents()
        self.assertEqual(c.state(), "focus")
        track = c._track("color")
        self.assertEqual(track.end.alpha(), round(0.95 * 255))   # form.css: .95, not .8
        self.assertEqual(track.anim.duration(), 100)
        self.assertEqual([t.prop for t in Input().tracks()], ["box-shadow", "border-color"])

    def test_the_own_text_input_still_works(self):
        from PySide6.QtWidgets import QLineEdit
        w = form.FormField("Name")
        self.assertIsNone(w.control)
        self.assertIsInstance(w.field, QLineEdit)
        self.assertEqual([t.prop for t in w.tracks()], ["color", "border-color"])


if __name__ == "__main__":
    unittest.main()
