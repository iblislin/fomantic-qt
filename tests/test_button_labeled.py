# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.button.LabeledButton: Fomantic's `ui labeled button` (a button joined to a
`ui basic label`, button.css 2.9.4). Numbers marked "reference" were measured in the pinned
reference (Chromium with button.css and label.css) on a 14 px page."""

import unittest
from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from fomantic_qt import button
from harness import qt_driver


def _pair(text="Like", label="2,048", **kw):
    qt_driver.app()
    w = button.LabeledButton(text, label, **kw)
    w.resize(w.sizeHint())
    return w


class LayoutTest(unittest.TestCase):
    def test_the_label_overlaps_the_button_by_a_pixel(self):
        w = _pair()
        b, lab = w.button_rect(), w.label_rect()
        # `.ui.labeled.button > .label { margin: 0 0 0 -1px }`
        self.assertEqual(lab.left(), b.right() - 1)
        self.assertEqual(b.left(), 0)

    def test_the_label_is_as_tall_as_the_button(self):
        w = _pair()
        self.assertEqual(w.label_rect().height(), w.button_rect().height())
        self.assertEqual(w.button_rect().height(), 36)
        self.assertEqual(w.height(), 36)

    def test_the_label_is_a_14px_basic_label_wide_for_its_text(self):
        from fomantic_qt import label
        w = _pair()
        plain = label.Label("2,048", basic=True, size="large")
        # reference: the label's border box is the plain label's (padding 0.833em + 1 px border)
        self.assertAlmostEqual(w.label_rect().width(), plain.box_size()[0], delta=1.0)

    def test_width_is_the_button_plus_the_label_less_the_overlap(self):
        w = _pair()
        self.assertAlmostEqual(w.sizeHint().width(),
                               w.button_rect().width() + w.label_rect().width() - 1, delta=1.0)

    def test_the_inner_corners_are_square_the_outer_ones_round(self):
        w = _pair()
        self.assertEqual(w.button.corners, (True, False, False, True))
        self.assertEqual(w.label_widget.corners, (False, True, True, False))

    def test_the_label_text_is_centred_in_its_height(self):
        w = _pair()
        self.assertTrue(w.label_widget.text_centred())

    def test_the_pair_fills_a_wider_widget_with_the_label_at_the_right_edge(self):
        w = _pair()
        w.resize(w.sizeHint().width() + 40, 36)
        self.assertEqual(w.label_rect().right(), w.width())
        self.assertEqual(w.button_rect().width(), w.width() - w.label_rect().width() + 1)


class LeftTest(unittest.TestCase):
    """`ui left labeled button` (#113). Reference: the label's box is -1 to 57.3125, the button's 57.3125 to
    124.3125, so the label overlaps nothing and one pixel of it is outside of the pair."""

    def test_the_label_is_first_and_overlaps_nothing(self):
        w = _pair(label_side="left")
        self.assertEqual((w.label_side(), w.label_rect().left(), w.label_rect().right(), w.button_rect().left()),
                         ("left", 0, 58, 58))
        self.assertEqual((w.width(), w.height()), (58 + 67, 36))
        self.assertEqual(w.width(), _pair().width() + 1)
        self.assertEqual(w.label_widget.geometry(), w.label_rect().toRect())
        self.assertEqual(w.button.geometry(), w.button_rect().toRect())

    def test_the_outer_corners_are_round(self):
        w = _pair(label_side="left")
        self.assertEqual(w.button.corners, (False, True, True, False))
        self.assertEqual(w.label_widget.corners, (True, False, False, True))

    def test_in_a_wider_widget_the_button_takes_the_rest(self):
        w = _pair(label_side="left")
        w.resize(w.sizeHint().width() + 40, 36)
        self.assertEqual((w.label_rect().left(), w.label_rect().width()), (0, 58))
        self.assertEqual((w.button_rect().left(), w.button_rect().right()), (58, w.width()))

    def test_a_new_label_moves_the_button(self):
        w = _pair(label_side="left")
        w.set_label("2,048,000")
        w.resize(w.sizeHint())
        self.assertEqual(w.button.x(), w.label_widget.width())

    def test_the_default_is_the_right_side(self):
        self.assertEqual(_pair().label_side(), "right")
        with self.assertRaises(ValueError):
            _pair(label_side="top")


class ColourTest(unittest.TestCase):
    """The colour of the label (#114): `ui basic orange label`. Reference: the text and the border are
    rgb(242, 113, 28) on white."""

    ORANGE = "#f2711c"

    def colours(self, w):
        box = w.label_widget.style_now().box
        border = w.label_widget.grab().toImage().pixelColor(w.label_widget.width() // 2, 0)
        return box.color.name(), box.border_color.name(), box.background.name(), border.name()

    def test_the_label_takes_a_colour(self):
        for side in ("right", "left"):
            w = _pair(label_side=side, label_colour="orange")
            self.assertEqual(w.label_colour(), "orange")
            self.assertEqual(self.colours(w), (self.ORANGE, self.ORANGE, "#ffffff", self.ORANGE))
            self.assertEqual(w.sizeHint(), _pair(label_side=side).sizeHint())

    def test_the_colour_changes_later_and_the_label_paints_itself_again(self):
        w = _pair()
        w.show()
        qt_driver.app().processEvents()
        usual = self.colours(w)
        with mock.patch.object(w.label_widget, "update") as update:
            w.set_label_colour("orange")
            self.assertGreater(update.call_count, 0)
            self.assertEqual(self.colours(w), (self.ORANGE, self.ORANGE, "#ffffff", self.ORANGE))
            update.reset_mock()
            w.set_label_colour("orange")                # the same value does nothing
            update.assert_not_called()
        with self.assertRaises(ValueError):
            w.set_label_colour("mauve")
        self.assertEqual(w.label_colour(), "orange")
        w.set_label_colour(None)
        self.assertEqual((w.label_colour(), self.colours(w)), (None, usual))
        w.close()

    def test_a_label_changes_its_background_with_the_time_of_the_browser(self):
        from fomantic_qt.label import Label
        qt_driver.app()
        label = Label("New", "red")
        label.set_colour("orange")
        self.assertEqual(label._bg.anim.duration(), 100)        # `transition: background 0.1s ease`
        self.assertNotEqual(label._bg.value.name(), self.ORANGE)
        label._bg.anim.setCurrentTime(100)
        self.assertEqual(label._bg.value.name(), self.ORANGE)


class NoLinkTest(unittest.TestCase):
    def test_a_click_on_a_label_that_is_no_link_does_nothing(self):
        w = _pair(label_link=False)
        w.show()
        clicks = []
        w.clicked.connect(lambda: clicks.append(1))
        QTest.mouseClick(w.label_widget, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [])
        QTest.mouseClick(w.button, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [1])
        w.close()


class BehaviourTest(unittest.TestCase):
    def setUp(self):
        self.w = _pair()
        self.w.show()
        self.clicks = []
        self.w.clicked.connect(lambda: self.clicks.append(1))
        qt_driver.app().processEvents()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()

    def test_a_click_on_the_button_emits_clicked(self):
        b = self.w.button
        QTest.mouseClick(b, Qt.MouseButton.LeftButton, pos=b.rect().center())
        self.assertEqual(self.clicks, [1])

    def test_a_click_on_the_label_emits_clicked_too(self):
        lab = self.w.label_widget
        QTest.mouseClick(lab, Qt.MouseButton.LeftButton, pos=lab.rect().center())
        self.assertEqual(self.clicks, [1])

    def test_only_the_button_takes_the_tab_stop(self):
        self.assertEqual(self.w.focusPolicy(), Qt.FocusPolicy.NoFocus)
        self.assertEqual(self.w.button.focusPolicy(), Qt.FocusPolicy.StrongFocus)

    def test_enter_on_the_focused_button_emits_clicked(self):
        self.w.button.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(self.w.button, Qt.Key.Key_Return)
        self.assertEqual(self.clicks, [1])

    def test_set_text_and_label_resize_the_pair(self):
        before = self.w.sizeHint().width()
        self.w.set_label("2,048,000")
        self.assertGreater(self.w.sizeHint().width(), before)
        self.w.set_text("Like it a lot")
        self.assertGreater(self.w.sizeHint().width(), before + 20)
        self.assertEqual(self.w.text(), "Like it a lot")
        self.assertEqual(self.w.label(), "2,048,000")

    def test_hovering_the_label_leaves_the_button_unhovered(self):
        lab, b = self.w.label_widget, self.w.button
        qt_driver.leave(b)
        QTest.mouseMove(lab, lab.rect().center())
        qt_driver.app().processEvents()
        self.assertFalse(b._hovered)
        qt_driver.enter(b)
        self.assertTrue(b._hovered)


class VariantTest(unittest.TestCase):
    def test_a_primary_labeled_button(self):
        w = _pair(variant="primary")
        self.assertEqual(w.button.variant, "primary")

    def test_an_unknown_variant_is_refused(self):
        with self.assertRaises(ValueError):
            button.LabeledButton("a", "b", variant="mauve")


if __name__ == "__main__":
    unittest.main()
