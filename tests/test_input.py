# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.input: `.ui.input` flattened from input.css 2.9.4."""

import unittest

from fomantic_qt import input as fin
from fomantic_qt._css import css_colour as rgba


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


if __name__ == "__main__":
    unittest.main()
