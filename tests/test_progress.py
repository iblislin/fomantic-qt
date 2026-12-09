# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.progress: `.ui.progress` (progress.css 2.9.4 + the progress
module's default text and autoSuccess)."""

import unittest

from fomantic_qt import progress
from fomantic_qt._css import css_colour as rgba


class ProgressStyleTest(unittest.TestCase):
    def test_default(self):
        s = progress.resolve()
        self.assertEqual(rgba(s.track.background), "rgba(0, 0, 0, 0.1)")
        self.assertEqual(s.track.radius, 4.0)
        self.assertEqual(rgba(s.bar.background), "rgba(136, 136, 136, 1)")
        self.assertEqual(s.bar_height, 24.5)
        self.assertEqual(s.min_bar_width, 35.0)
        self.assertEqual((s.percent_font_px, s.percent_weight), (13.0, 700))
        self.assertEqual(rgba(s.percent_color), "rgba(255, 255, 255, 0.7)")
        self.assertAlmostEqual(s.percent_right, 6.5, places=4)   # 0.5em of 13 px
        self.assertEqual(rgba(s.label.color), "rgba(0, 0, 0, 0.87)")
        self.assertAlmostEqual(s.label_offset, 2.8, places=4)
        self.assertIsNone(s.sheen)

    def test_success_and_error(self):
        ok = progress.resolve(state="success")
        self.assertEqual(rgba(ok.bar.background), "rgba(33, 186, 69, 1)")
        self.assertEqual(rgba(ok.label.color), "rgba(26, 83, 27, 1)")
        err = progress.resolve(state="error")
        self.assertEqual(rgba(err.bar.background), "rgba(219, 40, 40, 1)")
        self.assertEqual(rgba(err.label.color), "rgba(145, 45, 43, 1)")

    def test_active_sheen_and_states_stop_it(self):
        s = progress.resolve(active=True)
        self.assertEqual(s.sheen.duration_ms, 2000.0)
        self.assertEqual(s.sheen.max_opacity, 0.3)
        self.assertEqual(rgba(s.sheen.colour), "rgba(255, 255, 255, 1)")
        # `.ui.ui.progress.success .bar::after { animation: none }`
        self.assertIsNone(progress.resolve(active=True, state="success").sheen)

    def test_sheen_keyframes(self):
        sh = progress.resolve(active=True).sheen
        self.assertEqual(sh.at(0.0), (0.3, 0.0))     # (opacity, horizontal scale)
        self.assertEqual(sh.at(1.0), (0.0, 1.0))
        o, sc = sh.at(0.5)
        self.assertAlmostEqual(o, 0.15)
        self.assertAlmostEqual(sc, 0.5)

    def test_tiny_scales_every_em_to_the_12px_size(self):
        # `.ui.tiny.progress { font-size: @tiny }` and `.bar { height: @tinyBarHeight }`:
        # 0.5em of 12 px; the percentage text (0.92857em) and its offset follow the 12 px.
        s = progress.resolve(size="tiny")
        self.assertEqual(s.bar_height, 6.0)
        self.assertEqual(s.track.font_px, 12.0)
        self.assertEqual(s.label.font_px, 12.0)
        self.assertAlmostEqual(s.percent_font_px, 13.0 * 12 / 14, places=4)
        self.assertAlmostEqual(s.percent_right, 0.5 * 13.0 * 12 / 14, places=4)
        self.assertAlmostEqual(s.label_offset, 2.4, places=4)    # 0.2em of 12 px
        self.assertEqual(s.track.radius, 4.0)                    # @defaultBorderRadius is rem
        self.assertEqual(s.line_height, 19.999)                  # inherited as a length

    def test_default_size_is_unchanged(self):
        self.assertEqual(progress.resolve().bar_height, progress.resolve(size="default").bar_height)

    def test_unknown_size(self):
        with self.assertRaises(ValueError):
            progress.resolve(size="gigantic")

    def test_bar_width(self):
        self.assertAlmostEqual(progress.bar_width(368.0, 40.0, 35.0), 147.2)
        self.assertEqual(progress.bar_width(368.0, 2.0, 35.0), 35.0)  # min-width
        self.assertEqual(progress.bar_width(368.0, 150.0, 35.0), 368.0)


class ProgressWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_percent_text_and_auto_success(self):
        w = progress.Progress(40, "Uploading files", width=368)
        self.assertEqual(w.percent_text(), "40%")
        self.assertEqual(w.state(), "default")
        w.set_percent(100)
        self.assertEqual(w.state(), "success")
        self.assertEqual(w.percent_text(), "100%")

    def test_auto_success_can_be_off(self):
        w = progress.Progress(40, width=368, auto_success=False)
        w.set_percent(100)
        self.assertEqual(w.state(), "default")

    def test_set_percent_animates_the_width(self):
        w = progress.Progress(40, width=368)
        w.set_percent(60)
        width = w.track("width")
        self.assertEqual(width.anim.duration(), 100)
        width.anim.setCurrentTime(width.anim.duration())
        self.assertAlmostEqual(width.value, 368 * 0.6)

    def test_tiny_bar_is_six_px_tall_and_has_no_minimum_width(self):
        w = progress.Progress(2, width=200, size="tiny", show_percent=False)
        w.resize(w.sizeHint())
        self.assertEqual(w.height(), 6)
        self.assertEqual(w.box_rect().height(), 6.0)
        self.assertEqual(w.bar_rect().width(), 4.0)     # 2 % of 200; an empty bar has no min-width
        self.assertEqual(w.sizeHint().height(), 6)

    def test_percent_text_bar_keeps_its_minimum_width(self):
        w = progress.Progress(2, width=200)
        self.assertEqual(w.bar_rect().width(), 35.0)

    def test_tiny_with_percent_text_keeps_the_scaled_minimum(self):
        w = progress.Progress(2, width=200, size="tiny")
        self.assertEqual(w.bar_rect().width(), 30.0)    # 2.5em of 12 px

    def test_layout(self):
        w = progress.Progress(40, "Uploading files", width=368)
        w.resize(w.sizeHint())
        self.assertEqual(w.box_rect().height(), 25.0)      # 24.5 snapped as Chromium paints
        self.assertAlmostEqual(w.label_rect().top(), 27.3, places=3)


if __name__ == "__main__":
    unittest.main()
