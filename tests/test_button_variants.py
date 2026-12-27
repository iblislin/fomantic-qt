# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.button: the `loading` state and the `icon` / `labeled icon` buttons (button.css
2.9.4). Numbers marked "reference" were measured in the pinned reference (Chromium with
button.css, icon.css and loader.css) on a 14 px page."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from fomantic_qt import button
from harness import qt_driver


def _button(text="Label", variant="default", **kw):
    qt_driver.app()
    b = button.Button(text, variant, **kw)
    b.resize(b.sizeHint())
    return b


def _image(b):
    from PySide6.QtWidgets import QWidget
    img = QImage(b.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(255, 255, 255))
    b.render(img, QPoint(0, 0), b.rect(), QWidget.RenderFlag.DrawChildren)
    return img


class LoadingTest(unittest.TestCase):
    def test_a_button_is_not_loading_by_default(self):
        b = _button()
        self.assertFalse(b.is_loading())
        self.assertEqual(b.animations_running(), 0)

    def test_set_loading_turns_the_spinner_on_and_off(self):
        b = _button("Loading")
        b.set_loading(True)
        self.assertTrue(b.is_loading())
        self.assertEqual(b.animations_running(), 1)
        b.set_loading(False)
        self.assertFalse(b.is_loading())
        self.assertEqual(b.animations_running(), 0)

    def test_loading_does_not_resize_the_button(self):
        b = _button("Loading")
        before = b.sizeHint()
        b.set_loading(True)
        self.assertEqual(b.sizeHint(), before)

    def test_the_text_is_not_painted_while_loading(self):
        b = _button("Loading")
        plain = _image(b)
        b.set_loading(True)
        b.spinner_jump(0.0)
        loading = _image(b)
        # a column through the first letter: ink without loading, only the background with
        x = 25
        ys = range(8, b.height() - 8)
        self.assertTrue(any(plain.pixelColor(x, y) != plain.pixelColor(2, y) for y in ys))
        self.assertTrue(all(loading.pixelColor(2, y) == loading.pixelColor(x - 20, y)
                            for y in ys))

    def test_a_ring_and_a_quarter_arc_are_painted_at_the_centre(self):
        b = _button("Loading")
        b.set_loading(True)
        b.spinner_jump(0.0)
        img = _image(b)
        cx, cy = b.width() / 2, b.height() / 2
        bg = QColor(img.pixelColor(3, 3))
        # the top of the ring (arc at turn 0: white) and the bottom (the track: darker than the
        # background)
        top = img.pixelColor(int(cx), int(cy - 8))
        bottom = img.pixelColor(int(cx), int(cy + 8))
        self.assertGreater(top.red(), bg.red())
        self.assertLess(bottom.red(), bg.red())

    def test_colours_follow_the_variant(self):
        # reference: the arc is white for a basic button too (loader.css outranks button.css's
        # #767676); only a basic button's ring is fainter
        for variant, track, arc in (("default", "rgba(0, 0, 0, 0.15)", "#ffffff"),
                                    ("primary", "rgba(0, 0, 0, 0.15)", "#ffffff"),
                                    ("basic", "rgba(0, 0, 0, 0.1)", "#ffffff")):
            with self.subTest(variant=variant):
                b = _button(variant=variant)
                b.set_loading(True)
                t, a = b.loading_colours()
                self.assertEqual((t.name(QColor.NameFormat.HexArgb), a.name()),
                                 (button.colour(track).name(QColor.NameFormat.HexArgb), arc))

    def test_the_arc_turns_once_in_600_ms_clockwise(self):
        b = _button()
        b.set_loading(True)
        self.assertEqual(b.spinner_duration_ms(), 600)
        b.spinner_jump(0.25)
        self.assertEqual(b.spinner_rotation(), 90.0)

    def test_loading_still_clicks_and_keeps_focus(self):
        # `pointer-events: auto` and no `disabled`: Fomantic leaves click handling to the page
        b = _button()
        b.show()
        got = []
        b.clicked.connect(lambda: got.append(1))
        b.set_loading(True)
        self.assertTrue(b.isEnabled())
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)
        b.close()
        self.assertEqual(got, [1])

    def test_loading_colours_change_at_once_not_over_100_ms(self):
        # `transition: all 0s linear, opacity 0.1s ease`
        b = _button()
        b.set_loading(True)
        qt_driver.enter(b)
        self.assertEqual(b._bg.value.name(), b.style_now().background.name())

    def test_loading_hides_a_labeled_icons_overlay(self):
        b = _button("Go", icon="heart", labeled=True)
        self.assertTrue(b.icon_background().alpha() > 0)
        b.set_loading(True)
        self.assertEqual(b.icon_background().alpha(), 0)


class IconTest(unittest.TestCase):
    def test_icon_only_button(self):
        b = _button("", icon="heart")
        # reference: `ui icon button` 38.515625 x 36 (padding 11 round a 1.18em x 1em icon)
        self.assertAlmostEqual(b.box_size()[0], 38.5156, delta=0.05)
        self.assertEqual(b.box_size()[1], 36)
        r = b.icon_rect()
        self.assertAlmostEqual(r.width(), 1.18 * 14, delta=0.05)
        self.assertEqual((r.x(), r.y(), r.height()), (11, 11, 14))
        self.assertEqual(b.icon_opacity(), 0.9)

    def test_inline_icon_left(self):
        b = _button("Inline", icon="heart")
        # reference: 95.515625 x 36; the icon starts 3 px left of the padding (margin -0.2142em)
        # and the text 6 px after the icon (margin 0.4285em)
        self.assertAlmostEqual(b.box_size()[0], 95.5156, delta=1.0)
        r = b.icon_rect()
        self.assertAlmostEqual(r.x(), 21 - 3, delta=0.01)
        self.assertAlmostEqual(b.text_x(), 21 - 3 + 1.18 * 14 + 6, delta=0.01)
        self.assertEqual(b.icon_opacity(), 0.8)

    def test_inline_icon_right(self):
        b = _button("Inline", icon="heart", icon_side="right")
        r = b.icon_rect()
        self.assertAlmostEqual(b.text_x(), 21, delta=0.01)
        self.assertGreater(r.x(), b.text_x())
        # text, then margin 6, the icon, then margin -3 and the padding
        self.assertAlmostEqual(b.box_size()[0] - r.right(), 21 - 3, delta=0.6)

    def test_labeled_icon_left(self):
        b = _button("Labeled", icon="heart", labeled=True)
        # reference: `ui labeled icon button` 125 x 36 with a 36 px square icon at the left
        self.assertAlmostEqual(b.box_size()[0], 125, delta=1.0)
        r = b.icon_rect()
        self.assertEqual((r.x(), r.y(), r.width(), r.height()), (0, 0, 36, 36))
        self.assertAlmostEqual(b.text_x(), 57, delta=0.01)
        # a `labeled icon` button is an `icon` button: `.ui.icon.button > .icon` (0.9) applies
        self.assertEqual(b.icon_opacity(), 0.9)
        self.assertEqual(b.padding(), (11, 21, 11, 57))

    def test_labeled_icon_right(self):
        b = _button("Labeled", icon="heart", labeled=True, icon_side="right")
        r = b.icon_rect()
        self.assertAlmostEqual(r.x(), b.box_size()[0] - 36, delta=0.01)
        self.assertEqual((r.y(), r.width(), r.height()), (0, 36, 36))
        self.assertAlmostEqual(b.text_x(), 21, delta=0.01)

    def test_labeled_icon_background_is_a_5_percent_overlay(self):
        b = _button("Labeled", icon="heart", labeled=True)
        c = b.icon_background()
        self.assertEqual((c.red(), c.green(), c.blue(), round(c.alphaF(), 2)), (0, 0, 0, 0.05))

    def test_no_icon_means_no_icon_rect(self):
        self.assertIsNone(_button("Plain").icon_rect())

    def test_unknown_icon_and_misuse_are_refused(self):
        with self.assertRaises(ValueError):
            button.Button("x", icon="no-such-icon")
        with self.assertRaises(ValueError):
            button.Button("x", icon="heart", icon_side="top")
        button.Button("x", labeled=True)        # not an error since #100: the icon can come later

    def test_a_plain_button_is_unchanged(self):
        b = _button("Default")
        self.assertEqual(b.sizeHint().height(), 36)
        self.assertEqual(b.text_x(), 21)


if __name__ == "__main__":
    unittest.main()
