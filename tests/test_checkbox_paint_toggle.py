# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.checkbox.paint_toggle: the toggle's lane and knob as a painter function (for item
delegates). It must paint exactly the pixels a ``Checkbox(variant="toggle")`` paints for its lane and
knob, in every state, because the widget now draws through it."""

import unittest

from harness import qt_driver

INTERACTIONS = ("default", "hover", "focus", "active", "disabled")


def _state_name(checked: bool, interaction: str) -> str:
    """The checkbox cascade's composite state for a checked flag and an interaction."""
    value = "checked" if checked else ""
    if not value:
        return interaction
    return value if interaction == "default" else f"{value}-{interaction}"


def _paint(checked, interaction, rect=None, size=(60, 30)):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter

    from fomantic_qt.checkbox import paint_toggle
    img = QImage(*size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(255, 255, 255, 255))
    p = QPainter(img)
    try:
        paint_toggle(p, rect if rect is not None else QRectF(0, 0, 49, 21), checked, interaction)
    finally:
        p.end()
    return img


def _widget_image(checked, interaction, size=(60, 30)):
    """What a text-less toggle Checkbox paints in the same state, on white."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QColor, QImage, QRegion
    from PySide6.QtWidgets import QWidget

    from fomantic_qt.checkbox import CheckState, Checkbox
    qt_driver.app()
    w = Checkbox("", "toggle")
    w.setEnabled(interaction != "disabled")
    w.setCheckState(CheckState.Checked if checked else CheckState.Unchecked)
    # the state is set directly: a unit test has no pointer to hover or press with
    w._hovered = interaction in ("hover", "active")
    w.interaction = lambda: interaction
    w._restyle()
    for t in w.tracks():
        t.jump(t.end)
    t, _, _, left = w.margins()     # the ink margin (#45): the lane starts at (left, t) in the widget
    w.resize(size[0] + left, size[1] + t)
    img = QImage(*size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(255, 255, 255, 255))
    # no window background: the image is already white
    w.render(img, QPoint(-left, -t), QRegion(), QWidget.RenderFlag.DrawChildren)
    w.deleteLater()
    return img


class PaintToggleTest(unittest.TestCase):
    def test_matches_the_widget_in_every_state(self):
        for checked in (False, True):
            for interaction in INTERACTIONS:
                with self.subTest(checked=checked, state=interaction):
                    a = _paint(checked, interaction)
                    b = _widget_image(checked, interaction)
                    self.assertEqual(a, b)

    def test_checked_and_unchecked_differ(self):
        self.assertNotEqual(_paint(False, "default"), _paint(True, "default"))

    def test_lane_colour_follows_state(self):
        # inside the lane, clear of the knob in both positions
        probe = (25, 10)
        on = _paint(True, "default").pixelColor(*probe)
        self.assertEqual((on.red(), on.green(), on.blue()), (0x21, 0x85, 0xd0))
        focus = _paint(True, "focus").pixelColor(*probe)
        self.assertEqual((focus.red(), focus.green(), focus.blue()), (0x0d, 0x71, 0xbb))

    def test_disabled_is_half_opaque_as_one_group(self):
        # the knob is not see-through to the lane: the whole toggle is faded together
        on = _paint(True, "default").pixelColor(40, 10)       # knob centre, white-ish
        off = _paint(True, "disabled").pixelColor(40, 10)
        self.assertGreater(off.red(), on.red())
        self.assertGreater(off.green(), 0xc0)

    def test_unknown_state_is_refused(self):
        with self.assertRaises(ValueError):
            _paint(False, "pressed")

    def test_a_larger_rect_centres_the_lane(self):
        from PySide6.QtCore import QRectF
        big = _paint(True, "default", QRectF(0, 0, 59, 29), size=(60, 30))
        # the 49 x 21 lane sits 5 px in and 4 px down: its centre column is blue, the margin is white
        self.assertEqual(big.pixelColor(30, 15).blue(), 0xd0)
        self.assertEqual(big.pixelColor(2, 15).rgb(), 0xffffffff)
        self.assertEqual(big.pixelColor(30, 2).rgb(), 0xffffffff)

    def test_painter_state_is_left_alone(self):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QImage, QPainter

        from fomantic_qt.checkbox import paint_toggle
        img = QImage(60, 30, QImage.Format.Format_ARGB32_Premultiplied)
        p = QPainter(img)
        before = (p.opacity(), p.renderHints(), p.hasClipping())
        paint_toggle(p, QRectF(0, 0, 49, 21), True, "disabled")
        after = (p.opacity(), p.renderHints(), p.hasClipping())
        p.end()
        self.assertEqual(after, before)

    def test_toggle_size_is_the_lane(self):
        from fomantic_qt.checkbox import toggle_size
        s = toggle_size()
        self.assertEqual((s.width(), s.height()), (49.0, 21.0))


if __name__ == "__main__":
    unittest.main()
