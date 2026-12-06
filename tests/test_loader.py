# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.loader: loader.css's sizes, border widths, positioning and rotation."""

import unittest

from fomantic_qt import loader
from fomantic_qt._css import css_colour as rgba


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


if __name__ == "__main__":
    unittest.main()
