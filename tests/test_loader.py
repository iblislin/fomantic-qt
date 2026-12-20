# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.loader: loader.css's sizes, border widths, positioning and rotation."""

import unittest

from fomantic_qt import loader
from fomantic_qt._css import css_colour as rgba
from tests.qt_cleanup import QtCleanup


class SizeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_the_nine_sizes_are_the_variable_values(self):
        self.assertEqual([loader.px(loader.TOKENS[s]) for s in loader.SIZES],
                         [14, 16, 24, 32, 48, 52, 58, 64])

    def test_plain_loader_is_a_square_of_its_size(self):
        lay = loader.layout("large")
        self.assertEqual((lay.width, lay.height, lay.ring, lay.ring_left), (48, 48, 48, 0))

    def test_text_loader_is_min_width_size_and_padded_by_the_text_distance(self):
        lay = loader.layout("medium", "Saving")
        self.assertEqual(lay.width, 40.0)               # wider than the 32 px minimum
        self.assertEqual(lay.text_top, 43.0)            # 32 + 11 (3.07142857rem)
        self.assertEqual(lay.height, 43.0 + 20.0)       # one 19.999 px line
        self.assertEqual(lay.ring_left, 4.0)            # the ring is centred in the width
        wide = loader.layout("medium", "")
        self.assertEqual(wide.height, 32.0)

    def test_text_loader_min_width_when_the_text_is_short(self):
        lay = loader.layout("massive", "Hi")
        self.assertEqual(lay.width, 64.0)
        self.assertEqual(lay.text_top, 64.0 + 11.0)

    def test_unknown_size_and_context_are_errors(self):
        from PySide6.QtWidgets import QWidget
        host = QWidget()
        with self.assertRaises(ValueError):
            loader.Loader(host, size="colossal")
        with self.assertRaises(ValueError):
            loader.Loader(host, context="page")


class BorderTest(unittest.TestCase):
    def test_border_is_0_2em_floored_to_whole_pixels(self):
        self.assertEqual({s: loader.border_width(s) for s in loader.SIZES},
                         {"mini": 2.0, "tiny": 2.0, "small": 2.0, "medium": 2.0, "large": 3.0,
                          "big": 3.0, "huge": 4.0, "massive": 4.0})


class PlacementTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_a_centred_loader_is_reported_unsnapped_and_painted_from_the_snapped_centre(self):
        lay = loader.layout("medium", "Saving", 21.0)
        reported, painted = loader.origin(lay, 100, 101, False)
        self.assertEqual(reported, (30.0, 50.5 - 32.0))
        self.assertEqual(painted, (30.0, 51 - 32.0))      # 50.5 snaps to 51 before the translate

    def test_inline_is_where_it_was_put(self):
        lay = loader.layout("medium")
        self.assertEqual(loader.origin(lay, 100, 100, True, (3.0, 4.0)), ((3.0, 4.0), (3.0, 4.0)))

    def test_ring_of_a_transformed_loader_snaps_only_its_local_offset(self):
        lay = loader.layout("medium", "Saving")
        r = loader.ring_box(lay, 30.5, 19.0, False)
        self.assertEqual((r.x(), r.y(), r.width()), (30.5 + 4.0, 19.0, 32.0))
        odd = loader.layout("medium", "Loading")          # 47 px wide: 7.5 snaps to 8
        r = loader.ring_box(odd, 26.5, 19.0, False)
        self.assertEqual(r.x(), 26.5 + 8)

    def test_ring_of_an_inline_loader_is_snapped(self):
        lay = loader.layout("medium")
        r = loader.ring_box(lay, 0.4, 0.6, True)
        self.assertEqual((r.x(), r.y(), r.width(), r.height()), (0.0, 1.0, 32.0, 32.0))


class ColourTest(unittest.TestCase):
    def test_default_dimmer_and_inverted_dimmer(self):
        self.assertEqual([rgba(c) for c in loader.colours(None)],
                         ["rgba(0, 0, 0, 0.87)", "rgba(0, 0, 0, 0.1)"])
        self.assertEqual([rgba(c) for c in loader.colours("dimmer")],
                         ["rgba(255, 255, 255, 0.9)", "rgba(255, 255, 255, 0.15)"])
        self.assertEqual([rgba(c) for c in loader.colours("inverted-dimmer")],
                         ["rgba(0, 0, 0, 0.87)", "rgba(0, 0, 0, 0.1)"])


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, **kw):
        from PySide6.QtWidgets import QWidget
        host = QWidget()
        host.resize(100, 100)
        return host, loader.Loader(host, **kw)

    def test_it_turns_once_per_0_6_s_linearly_and_forever(self):
        _, ld = self.make()
        a = ld.animations()[0]
        self.assertEqual((a.duration(), a.loopCount()), (600, -1))
        a.pause()
        for t, deg in ((0, 0.0), (150, 90.0), (300, 180.0), (450, 270.0)):
            a.setCurrentTime(t)
            self.assertAlmostEqual(ld.rotation(), deg, delta=0.1)   # Qt's bezier solver

    def test_it_follows_its_parent_centre(self):
        host, ld = self.make()
        host.show()   # a hidden widget gets its resize event when it is shown
        self.assertEqual((ld.box().x(), ld.box().y()), (34.0, 34.0))
        host.resize(200, 120)
        self.assertEqual((ld.box().x(), ld.box().y()), (84.0, 44.0))

    def test_inactive_is_display_none_and_stops_turning(self):
        _, ld = self.make(active=False)
        self.assertFalse(ld.is_active())
        self.assertFalse(ld.animations()[0].state() == ld.animations()[0].State.Running)
        ld.set_active(True)
        self.assertEqual(ld.animations()[0].state(), ld.animations()[0].State.Running)


class MultiLineTest(QtCleanup):
    """A text of several lines, and ``set_text`` (issue #38)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, text="", **kw):
        from PySide6.QtWidgets import QWidget
        host = QWidget()
        host.resize(300, 200)
        self.shown(host)
        return host, loader.Loader(host, text, **kw)

    def test_a_newline_starts_a_line_and_the_widest_line_sets_the_width(self):
        one = loader.layout("medium", "Reloading the engine")
        three = loader.layout("medium", "Reloading the engine\n4 s\nlast time 6 s")
        self.assertEqual(three.lines, 3)
        self.assertEqual(three.width, one.width)            # the first line is the widest
        self.assertEqual(three.height, one.height + 2 * one.line)
        self.assertEqual(three.text_top, one.text_top)

    def test_a_text_of_one_line_is_as_it_was(self):
        lay = loader.layout("medium", "Saving")
        self.assertEqual((lay.width, lay.text_top, lay.height, lay.lines), (40.0, 43.0, 63.0, 1))

    def test_set_text_changes_the_text_and_the_size_in_place(self):
        host, ld = self.make("one")
        before = ld.sizeHint()
        ld.set_text("one\ntwo\nthree")
        self.assertEqual(ld.text(), "one\ntwo\nthree")
        self.assertEqual(ld.sizeHint().height(), before.height() + 2 * ld.layout().line)
        self.assertIn(ld.geometry().height() - ld.sizeHint().height(), (0, 1))   # whole pixels

    def test_set_text_does_not_restart_the_rotation(self):
        host, ld = self.make("one")
        turn = ld.animations()[0]
        turn.pause()
        turn.setCurrentTime(300)
        ld.set_text("two")
        self.assertIs(ld.animations()[0], turn)
        self.assertEqual(turn.currentTime(), 300)
        turn.resume()
        self.assertEqual(turn.state(), turn.State.Running)

    def test_set_text_with_the_same_text_does_nothing(self):
        host, ld = self.make("one")
        lay = ld.layout()
        ld.set_text("one")
        self.assertIs(ld.layout(), lay)

    def test_set_text_can_add_and_remove_the_text(self):
        host, ld = self.make()
        ring_only = ld.sizeHint()
        ld.set_text("Saving")
        self.assertGreater(ld.sizeHint().height(), ring_only.height())
        ld.set_text("")
        self.assertEqual(ld.sizeHint(), ring_only)

    def test_a_loader_that_centres_itself_stays_centred_after_set_text(self):
        host, ld = self.make("one")
        ld.set_text("one\ntwo\nthree")
        box = ld.box()
        self.assertEqual(round(box.center().x()), 150)
        self.assertLessEqual(abs(box.center().y() - 100), 1.0)

    def test_every_line_is_painted_centred_under_the_ring(self):
        from PySide6.QtGui import QColor
        host, ld = self.make("HHHHHHHHHHHH\nHH\nHHHHHH")
        img = ld.grab().toImage()
        lay = ld.layout()
        ink = []
        for i in range(3):
            top = round(lay.text_top + i * lay.line)
            xs = [x for x in range(img.width()) for y in range(top, top + round(lay.line))
                  if img.pixelColor(x, y).alpha() > 128 and img.pixelColor(x, y).lightness() < 160]
            self.assertTrue(xs, f"no ink in line {i + 1}")
            ink.append((min(xs) + max(xs)) / 2)
        for centre in ink:
            self.assertLessEqual(abs(centre - (ld.box().center().x() - ld.geometry().x())), 3.0, ink)
        self.assertIsInstance(QColor(), QColor)             # (the module imports it for this test)


if __name__ == "__main__":
    unittest.main()
