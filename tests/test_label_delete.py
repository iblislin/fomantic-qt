# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.label: the `.delete.icon` of a removable label (label.css 2.9.4:
``.ui.label > .delete.icon { cursor: pointer; font-size: 0.92857143em; opacity: 0.5 }``,
``:hover { opacity: 1 }``, ``.ui.label:not(.icon) > .delete.icon { margin: 0 0 0 0.5em }``)."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from fomantic_qt import label
from harness import qt_driver

ICON_EM = 0.92857143   # the icon's font size, in em of the label


def _label(text="Label", **kw):
    qt_driver.app()
    w = label.Label(text, **kw)
    w.resize(w.sizeHint())
    return w


class DeleteLayoutTest(unittest.TestCase):
    # measured in the pinned reference (Chromium, label.css + icon.css) at each label size:
    # size -> (label font px, icon width, icon top below the line's top, label height - plain)
    MEASURED = {"mini": (9, 6, 0.985, 0.343), "tiny": (10, 6, 0.995, 0.281),
                "small": (11, 7, 0.99, 0.203), "medium": (12, 8, -0.015, 0.0),
                "large": (14, 9, 0.99, 0.0), "big": (18, 11, 1.985, 0.703),
                "huge": (20, 13, 1.99, 0.563), "massive": (24, 15, 1.985, 0.281)}

    def test_the_icon_matches_the_reference_at_every_size(self):
        for size, (px, width, top, taller) in self.MEASURED.items():
            with self.subTest(size=size):
                plain, removable = _label(size=size), _label(size=size, delete=True)
                r = removable.delete_rect()
                self.assertEqual(r.width(), width)        # `width: auto`: the glyph's advance
                self.assertAlmostEqual(r.height(), px * ICON_EM, delta=0.01)
                pad = removable.style_now().box.padding[0]
                self.assertAlmostEqual(r.y() - pad, top, delta=0.1)
                self.assertAlmostEqual(removable.box_size()[1] - plain.box_size()[1], taller,
                                       delta=0.1)

    def test_a_delete_label_is_wider_by_the_gap_and_the_glyph(self):
        plain, removable = _label(), _label(delete=True)
        em = 12.0 * ICON_EM
        self.assertAlmostEqual(removable.box_size()[0] - plain.box_size()[0], 0.5 * em + 8,
                               delta=0.05)

    def test_no_delete_means_no_icon(self):
        w = _label()
        self.assertIsNone(w.delete_rect())

    def test_icon_is_one_em_tall_at_the_right_padding(self):
        w = _label(delete=True)
        r = w.delete_rect()
        em = 12.0 * ICON_EM
        self.assertEqual(r.width(), 8)
        self.assertAlmostEqual(r.height(), em, delta=0.05)
        # the icon ends where the right padding (0.833em = 9.996 px) begins; the widget's width
        # is the box's whole-pixel size, so the gap is that plus the rounding
        self.assertAlmostEqual(w.box_rect().right() - r.right(), 9.996, delta=0.5)

    def test_icon_follows_a_pointing_margin(self):
        w = _label(delete=True, pointing="left")
        self.assertGreaterEqual(w.delete_rect().left(), w.box_rect().left())
        self.assertLessEqual(w.delete_rect().right(), w.box_rect().right())


class DeleteBehaviourTest(unittest.TestCase):
    def setUp(self):
        self.w = _label(delete=True)
        self.w.show()
        self.clicks = []
        self.w.deleteClicked.connect(lambda: self.clicks.append(1))
        qt_driver.app().processEvents()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()

    def _centre(self):
        return self.w.delete_rect().center().toPoint()

    def test_opacity_is_half_and_one_while_hovered(self):
        self.assertEqual(self.w.delete_opacity(), 0.5)
        QTest.mouseMove(self.w, self._centre())
        qt_driver.app().processEvents()
        self.assertEqual(self.w.delete_opacity(), 1.0)
        QTest.mouseMove(self.w, QPoint(3, 3))
        qt_driver.app().processEvents()
        self.assertEqual(self.w.delete_opacity(), 0.5)

    def test_hovering_the_text_does_not_light_the_icon(self):
        QTest.mouseMove(self.w, QPoint(12, self.w.height() // 2))
        qt_driver.app().processEvents()
        self.assertEqual(self.w.delete_opacity(), 0.5)

    def test_clicking_the_icon_emits_deleteClicked(self):
        QTest.mouseClick(self.w, Qt.MouseButton.LeftButton, pos=self._centre())
        self.assertEqual(self.clicks, [1])

    def test_clicking_the_text_does_not(self):
        QTest.mouseClick(self.w, Qt.MouseButton.LeftButton, pos=QPoint(12, self.w.height() // 2))
        self.assertEqual(self.clicks, [])

    def test_pressing_on_the_icon_and_releasing_elsewhere_does_not(self):
        QTest.mousePress(self.w, Qt.MouseButton.LeftButton, pos=self._centre())
        QTest.mouseRelease(self.w, Qt.MouseButton.LeftButton, pos=QPoint(12, 10))
        self.assertEqual(self.clicks, [])

    def test_a_label_without_delete_ignores_clicks(self):
        w = _label()
        got = []
        w.deleteClicked.connect(lambda: got.append(1))
        w.show()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=QPoint(w.width() - 12, w.height() // 2))
        w.close()
        self.assertEqual(got, [])

    def test_the_cursor_over_the_icon_is_a_pointer(self):
        QTest.mouseMove(self.w, self._centre())
        qt_driver.app().processEvents()
        self.assertEqual(self.w.cursor().shape(), Qt.CursorShape.PointingHandCursor)
        QTest.mouseMove(self.w, QPoint(3, 3))
        qt_driver.app().processEvents()
        self.assertEqual(self.w.cursor().shape(), Qt.CursorShape.ArrowCursor)


if __name__ == "__main__":
    unittest.main()
