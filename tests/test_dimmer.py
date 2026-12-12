# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.dimmer: the dimmer module's fade, its `dimmed` bookkeeping and the hover trigger."""

import unittest

from PySide6.QtCore import QPoint, QRectF

from fomantic_qt import dimmer, modal
from fomantic_qt._css import css_colour as rgba
from tests.qt_cleanup import QtCleanup


def finish(d: dimmer.Dimmer) -> None:
    """Let the running fade reach its end (what wait_animation does in tier 4)."""
    a = d.animations()[0]
    a.setCurrentTime(a.duration())


class TokensTest(unittest.TestCase):
    def test_modal_reads_its_dimmer_values_from_here(self):
        self.assertEqual(modal.DIMMER, {"backgroundColor": dimmer.TOKENS["backgroundColor"],
                                        "padding": dimmer.TOKENS["padding"]})

    def test_default_and_inverted_colours(self):
        self.assertEqual(rgba(dimmer.colour(dimmer.TOKENS["backgroundColor"])),
                         "rgba(0, 0, 0, 0.85)")
        self.assertEqual(rgba(dimmer.colour(dimmer.TOKENS["invertedBackgroundColor"])),
                         "rgba(255, 255, 255, 0.85)")


class FadeTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        from PySide6.QtWidgets import QWidget
        self.host = self.track(QWidget())
        self.host.resize(200, 100)
        self.d = dimmer.Dimmer(self.host, "Loading")
        self.d.set_area(QRectF(1, 1, 198, 98))

    def test_starts_hidden_and_not_dimmed(self):
        self.assertEqual((self.d.phase(), self.d.state(), self.d.dimmed()),
                         ("hidden", "inactive", False))
        self.assertTrue(self.d.isHidden())

    def test_show_fades_in_over_500_ms_with_ease_between_the_keyframes(self):
        self.d.show_dimmer()
        self.assertEqual((self.d.phase(), self.d.dimmed(), self.d.opacity()), ("in", True, 0.0))
        a = self.d.animations()[0]
        self.assertEqual(a.duration(), 500)
        a.pause()
        a.setCurrentTime(125)
        self.assertAlmostEqual(self.d.opacity(), 0.4085, places=3)   # ease(0.25)
        finish(self.d)
        self.assertEqual((self.d.phase(), self.d.opacity()), ("shown", 1.0))

    def test_hide_fades_out_and_stays_dimmed_until_it_has_finished(self):
        self.d.show_dimmer()
        finish(self.d)
        self.d.hide_dimmer()
        self.assertEqual((self.d.phase(), self.d.dimmed(), self.d.opacity()), ("out", True, 1.0))
        a = self.d.animations()[0]
        a.pause()
        a.setCurrentTime(250)
        self.assertAlmostEqual(self.d.opacity(), 1 - 0.8024, places=3)
        finish(self.d)
        self.assertEqual((self.d.phase(), self.d.dimmed(), self.d.opacity()),
                         ("hidden", False, 0.0))
        self.assertTrue(self.d.isHidden())

    def test_a_second_show_while_fading_in_is_ignored(self):
        self.d.show_dimmer()
        a = self.d.animations()[0]
        a.pause()
        a.setCurrentTime(200)
        before = self.d.opacity()
        self.d.show_dimmer()
        self.assertEqual((self.d.phase(), self.d.opacity()), ("in", before))

    def test_hide_during_the_fade_in_completes_it_first(self):
        self.d.show_dimmer()
        self.d.hide_dimmer()
        self.assertEqual((self.d.phase(), self.d.opacity()), ("out", 1.0))

    def test_show_during_the_fade_out_completes_it_first(self):
        self.d.show_dimmer()
        finish(self.d)
        self.d.hide_dimmer()
        self.d.show_dimmer()
        self.assertEqual((self.d.phase(), self.d.opacity(), self.d.dimmed()), ("in", 0.0, True))

    def test_hide_while_hidden_or_fading_out_does_nothing(self):
        self.d.hide_dimmer()
        self.assertEqual(self.d.phase(), "hidden")
        self.d.show_dimmer()
        finish(self.d)
        self.d.hide_dimmer()
        a = self.d.animations()[0]
        a.pause()
        a.setCurrentTime(100)
        before = self.d.opacity()
        self.d.hide_dimmer()
        self.assertEqual((self.d.phase(), self.d.opacity()), ("out", before))

    def test_content_is_centred_in_both_directions(self):
        c = self.d.content_rect()
        self.assertAlmostEqual(c.center().x(), 99.0)
        self.assertAlmostEqual(c.center().y(), 49.0)
        self.assertEqual(c.height(), 14.0)   # `line-height: 1` at 14 px

    def test_inverted_uses_the_white_background_and_black_content(self):
        inv = dimmer.Dimmer(self.host, "x", inverted=True)
        self.assertEqual(rgba(inv.background()), "rgba(255, 255, 255, 0.85)")
        self.assertEqual(rgba(inv.content_colour()), "rgba(0, 0, 0, 1)")
        self.assertEqual(rgba(self.d.content_colour()), "rgba(255, 255, 255, 1)")

    def test_unknown_trigger_is_an_error(self):
        with self.assertRaises(ValueError):
            dimmer.Dimmer(self.host, on="click")


class HoverTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_the_pointer_inside_the_border_box_shows_and_leaving_hides(self):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        w = dimmer.DimmableSegment("Text", "Loading", width=200)
        w.resize(w.sizeHint())
        self.shown(w)
        QApplication.processEvents()
        c = w.box_rect().center().toPoint()
        QTest.mouseMove(w, c)
        QApplication.processEvents()
        self.assertEqual(w.dimmer.phase(), "in")
        QTest.mouseMove(w, QPoint(2, 2))        # inside the widget, in the outset margin
        QApplication.processEvents()
        self.assertEqual(w.dimmer.phase(), "out")
        w.close()

    def test_the_outset_margin_is_not_the_segment(self):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        w = dimmer.DimmableSegment("Text", "Loading", width=200)
        w.resize(w.sizeHint())
        self.shown(w)
        QApplication.processEvents()
        QTest.mouseMove(w, QPoint(2, 2))
        QApplication.processEvents()
        self.assertEqual(w.dimmer.phase(), "hidden")
        w.close()

    def test_dimmer_covers_the_padding_box_with_the_segment_radius(self):
        w = self.track(dimmer.DimmableSegment("Text", "Loading", width=200))
        w.resize(w.sizeHint())
        box = w.box_rect()
        r = w.dimmer_rect()
        self.assertEqual((r.x() - box.x(), r.y() - box.y()), (1.0, 1.0))
        self.assertEqual((r.width(), r.height()), (box.width() - 2, box.height() - 2))
        self.assertEqual(w.dimmer._radius, 4.0)


if __name__ == "__main__":
    unittest.main()
