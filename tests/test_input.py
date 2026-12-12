# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.input: `.ui.input` flattened from input.css 2.9.4."""

import unittest

from PySide6.QtWidgets import QApplication

from fomantic_qt import input as fin
from fomantic_qt._css import css_colour as rgba
from tests.qt_cleanup import QtCleanup


class FieldStyleTest(unittest.TestCase):
    def test_default(self):
        s = fin.resolve()
        f = s.field
        self.assertEqual(rgba(f.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(f.color), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(f.padding, (9.5, 14.0, 9.5, 14.0))
        self.assertEqual(f.border_width, (1.0, 1.0, 1.0, 1.0))
        self.assertEqual({rgba(c) for c in f.border_colors}, {"rgba(34, 36, 38, 0.15)"})
        self.assertEqual(f.radius, 4.0)
        self.assertEqual((f.font_px, f.font_weight), (14.0, 400))
        self.assertEqual(s.line_height, 17.0)
        self.assertEqual(s.root.opacity, 1.0)
        self.assertIsNone(s.icon_opacity)
        self.assertIsNone(s.label)

    def test_focus(self):
        f = fin.resolve(state="focus").field
        self.assertEqual({rgba(c) for c in f.border_colors}, {"rgba(133, 183, 217, 1)"})
        self.assertEqual(rgba(f.color), "rgba(0, 0, 0, 0.8)")

    def test_error_wins_over_focus(self):
        for state in ("default", "focus"):
            with self.subTest(state=state):
                f = fin.resolve(state=state, error=True).field
                self.assertEqual(rgba(f.background), "rgba(255, 246, 246, 1)")
                self.assertEqual({rgba(c) for c in f.border_colors},
                                 {"rgba(224, 180, 180, 1)"})
                self.assertEqual(rgba(f.color), "rgba(159, 58, 56, 1)")

    def test_disabled_fades_the_whole_input(self):
        self.assertEqual(fin.resolve(state="disabled").root.opacity, 0.45)

    def test_icon_reserves_padding_and_fades_until_focus(self):
        s = fin.resolve(icon="search")
        self.assertAlmostEqual(s.field.padding[1], 37.4, places=4)
        self.assertEqual(s.icon_opacity, 0.5)
        self.assertEqual(fin.resolve(icon="search", state="focus").icon_opacity, 1.0)

    def test_labeled(self):
        s = fin.resolve(label=True)
        self.assertEqual(s.field.radius, (0.0, 4.0, 4.0, 0.0))
        self.assertEqual(s.field.border_colors[3].alpha(), 0)  # left border transparent
        lab = s.label
        self.assertEqual((lab.font_px, lab.font_weight), (14.0, 700))
        self.assertAlmostEqual(lab.padding[0], 11.0, places=4)
        self.assertAlmostEqual(lab.padding[1], 0.833 * 14, places=3)
        self.assertEqual(lab.radius, (4.0, 0.0, 0.0, 4.0))
        self.assertEqual(rgba(lab.background), "rgba(232, 232, 232, 1)")
        focus = fin.resolve(label=True, state="focus").field
        self.assertEqual(rgba(focus.border_colors[3]), "rgba(133, 183, 217, 1)")

    def test_right_labeled_mirrors_the_left_one(self):
        s = fin.resolve(label=True, label_side="right")
        self.assertEqual(s.field.radius, (4.0, 0.0, 0.0, 4.0))
        self.assertEqual(s.field.border_colors[1].alpha(), 0)   # right border transparent
        self.assertEqual(rgba(s.field.border_colors[3]), "rgba(34, 36, 38, 0.15)")
        self.assertEqual(s.label.radius, (0.0, 4.0, 4.0, 0.0))
        self.assertEqual(rgba(s.label.background), "rgba(232, 232, 232, 1)")
        # `!important`: the seam takes the focus colour on focus, and wins over error
        focus = fin.resolve(label=True, label_side="right", state="focus").field
        self.assertEqual(rgba(focus.border_colors[1]), "rgba(133, 183, 217, 1)")
        err = fin.resolve(label=True, label_side="right", error=True).field
        self.assertEqual(err.border_colors[1].alpha(), 0)

    def test_in_form_colours_the_focused_text_as_form_css_does(self):
        # `.ui.form input:focus` colours the text .95; input.css alone says .8. Error wins.
        self.assertEqual(rgba(fin.resolve(state="focus", in_form=True).field.color),
                         "rgba(0, 0, 0, 0.95)")
        self.assertEqual(rgba(fin.resolve(state="focus").field.color), "rgba(0, 0, 0, 0.8)")
        self.assertEqual(rgba(fin.resolve(state="default", in_form=True).field.color),
                         "rgba(0, 0, 0, 0.87)")
        self.assertEqual(rgba(fin.resolve(state="focus", error=True, in_form=True).field.color),
                         "rgba(159, 58, 56, 1)")

    def test_unknown_label_side_is_refused(self):
        with self.assertRaises(ValueError):
            fin.resolve(label=True, label_side="top")

    def test_intrinsic_width_of_size_20(self):
        from harness import qt_driver
        qt_driver.app()
        # Chromium: 20 x round(OS/2 xAvgCharWidth) + round(head bbox width)
        # - round(xAvgCharWidth) = 20 x 8 + 19 - 8 for Lato Regular at 14 px.
        self.assertEqual(fin.intrinsic_width(14.0), 171.0)


class InputWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_sizes(self):
        self.assertEqual(fin.Input().sizeHint().width(), 201)   # 1 + 14 + 171 + 14 + 1
        self.assertEqual(fin.Input().sizeHint().height(), 38)   # 1 + 9.5 + 17 + 9.5 + 1
        self.assertEqual(fin.Input(icon="search").sizeHint().width(), 224)

    def test_right_label_follows_the_field(self):
        w = fin.Input(label="sec", label_side="right")
        fr, lr = w.field_rect(), w.label_rect()
        self.assertEqual(fr.x(), 0.0)
        self.assertEqual(lr.x(), fr.right())
        self.assertEqual(lr.height(), fr.height())
        self.assertEqual(w.sizeHint().width(), round(fr.width() + lr.width()))
        left = fin.Input(label="sec")
        self.assertEqual(left.label_rect().x(), 0.0)
        self.assertEqual(left.field_rect().x(), left.label_width())
        self.assertEqual(left.sizeHint(), w.sizeHint())

    def test_icon_label_is_as_wide_as_its_glyph_plus_padding(self):
        from fomantic_qt import icon
        w = fin.Input(label_icon="search")
        b = w.style_now().label
        want = round(b.padding[3] + icon.ADVANCE_EM["search"] * 14.0 + b.padding[1])
        self.assertEqual(w.label_width(), want)
        ir = w.label_icon_rect()
        self.assertEqual(ir.height(), 14.0)
        self.assertAlmostEqual(ir.center().x(), w.label_rect().center().x(), delta=0.5)

    def test_mail_and_lock_icon_labels_use_their_own_advance(self):
        from fomantic_qt import icon
        for name in ("mail", "lock"):
            with self.subTest(name=name):
                w = fin.Input(label_icon=name)
                b = w.style_now().label
                want = round(b.padding[3] + icon.ADVANCE_EM[name] * 14.0 + b.padding[1])
                self.assertEqual(w.label_width(), want)
        self.assertGreater(fin.Input(label_icon="mail").label_width(),
                           fin.Input(label_icon="lock").label_width())

    def test_a_label_holds_text_or_an_icon(self):
        with self.assertRaises(ValueError):
            fin.Input(label="x", label_icon="search")
        with self.assertRaises(ValueError):
            fin.Input(label_icon="no-such-icon")

    def test_fluid_input_takes_the_width_less_the_label(self):
        w = fin.Input(label="sec", label_side="right", fluid=True)
        w.resize(400, w.sizeHint().height())
        self.assertEqual(w.field_rect().width(), 400 - w.label_width())
        self.assertEqual(w.label_rect().right(), 400.0)
        self.assertEqual(w.sizeHint().width(), fin.Input(label="sec", label_side="right"
                                                         ).sizeHint().width())
        w.resize(100, w.sizeHint().height())
        self.assertEqual(w.field_rect().width(), 100 - w.label_width())
        plain = fin.Input()
        plain.resize(400, 38)
        self.assertEqual(plain.field_rect().width(), 201.0)       # not fluid: size=20 width

    def test_in_form_swaps_the_box_shadow_transition_for_the_forms_color_one(self):
        w = fin.Input()
        self.assertEqual([t.prop for t in w.tracks()], ["box-shadow", "border-color"])
        self.assertEqual([d["property"] for d in fin.declared_transitions(w)],
                         ["box-shadow", "border-color"])
        w.set_in_form(True)
        self.assertEqual([t.prop for t in w.tracks()], ["color", "border-color"])
        self.assertEqual([d["property"] for d in fin.declared_transitions(w)],
                         ["color", "border-color"])
        w.set_in_form(False)
        self.assertEqual([t.prop for t in w.tracks()], ["box-shadow", "border-color"])

    def test_set_error_restyles(self):
        w = fin.Input()
        w.set_error(True)
        self.assertTrue(w.style_now().field.background.red() == 255
                        and w.style_now().field.background.green() == 246)
        w.set_error(False)
        self.assertEqual(w.style_now().field.background.green(), 255)

    def test_focus_proxy_and_value(self):
        w = fin.Input()
        w.setFocus()
        self.assertIs(w.focusProxy(), w.field)
        w.field.setText("abc")
        self.assertEqual(w.value(), "abc")

    def test_disabled_input_cannot_take_focus(self):
        w = fin.Input(disabled=True)
        self.assertFalse(w.field.isEnabled())
        self.assertEqual(w.state(), "disabled")


class PlaceholderTest(QtCleanup):
    """input.css 'Placeholder' rules: grey, darker while focused, and the error pair."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    @staticmethod
    def placeholder_colours(widget):
        from PySide6.QtGui import QPalette
        role = QPalette.ColorRole.PlaceholderText
        out = set()
        for editor in widget._focus_sources():
            pal = editor.palette()
            out |= {rgba(pal.color(group, role)) for group in (
                QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive,
                QPalette.ColorGroup.Disabled)}
        return out

    def test_placeholder_text_is_set_on_the_editor_and_by_the_setter(self):
        w = fin.Input(placeholder="you@example.com")
        self.assertEqual(w.field.placeholderText(), "you@example.com")
        self.assertEqual(w.placeholder(), "you@example.com")
        w.set_placeholder("At least 8 characters")
        self.assertEqual(w.field.placeholderText(), "At least 8 characters")
        w.set_placeholder(None)
        self.assertEqual(w.field.placeholderText(), "")
        self.assertEqual(fin.Input().placeholder(), "")

    def test_default_colour(self):
        self.assertEqual(self.placeholder_colours(fin.Input(placeholder="x")),
                         {"rgba(191, 191, 191, 0.87)"})

    def test_focus_darkens_it(self):
        w = fin.Input(placeholder="x")
        self.shown(w)
        w.field.setFocus()
        QApplication.processEvents()
        self.assertEqual(w.state(), "focus")
        self.assertEqual(self.placeholder_colours(w), {"rgba(115, 115, 115, 0.87)"})
        w.field.clearFocus()
        QApplication.processEvents()
        self.assertEqual(self.placeholder_colours(w), {"rgba(191, 191, 191, 0.87)"})

    def test_error_pair_and_set_error_retints(self):
        w = fin.Input(placeholder="x")
        self.shown(w)
        w.set_error(True)
        self.assertEqual(self.placeholder_colours(w), {"rgba(231, 189, 188, 1)"})
        w.field.setFocus()
        QApplication.processEvents()
        self.assertEqual(self.placeholder_colours(w), {"rgba(218, 151, 150, 1)"})
        w.set_error(False)
        self.assertEqual(self.placeholder_colours(w), {"rgba(115, 115, 115, 0.87)"})

    def test_disabled_keeps_the_default_colour_and_error_still_wins(self):
        self.assertEqual(self.placeholder_colours(fin.Input(placeholder="x", disabled=True)),
                         {"rgba(191, 191, 191, 0.87)"})
        self.assertEqual(
            self.placeholder_colours(fin.Input(placeholder="x", disabled=True, error=True)),
            {"rgba(231, 189, 188, 1)"})

    def test_number_input_places_it_on_its_inner_line_edit(self):
        from fomantic_qt.number_input import NumberInput
        w = NumberInput(placeholder="n")
        self.assertEqual(w.field.lineEdit().placeholderText(), "n")
        self.assertEqual(w.placeholder(), "n")
        self.assertEqual(self.placeholder_colours(w), {"rgba(191, 191, 191, 0.87)"})


if __name__ == "__main__":
    unittest.main()
