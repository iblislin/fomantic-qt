# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.progress: `.ui.progress` (progress.css 2.9.4 + the progress
module's default text and autoSuccess)."""

import re
import unittest
from unittest import mock

from PySide6.QtCore import QAbstractAnimation

from fomantic_qt import progress
from fomantic_qt._css import css_colour as rgba
from harness import paths


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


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

    def test_an_application_starts_and_stops_the_sheen_by_the_old_name(self):
        """The way of 0.14.1: set ``active``, then ``_sync_sheen()`` (there is no public call)."""
        w = progress.Progress(40, active=False)
        running = QAbstractAnimation.State.Running
        for active in (True, False):
            w.active = active
            w._sync_sheen()
            self.assertEqual(w.sheen_animation().state() == running, active)

    def test_set_active_starts_and_stops_the_sheen(self):
        running = QAbstractAnimation.State.Running
        w = progress.Progress(40)
        self.assertIsNone(w.sheen_values())
        w.set_active(True)
        self.assertEqual((w.active, w.sheen_animation().state()), (True, running))
        self.assertIsNotNone(w.sheen_values())
        w.sheen_animation().pause()
        w.sheen_animation().setCurrentTime(500)
        w.set_active(True)                              # the same again: it goes on
        self.assertEqual(w.sheen_animation().currentTime(), 500)
        w.set_state("error")
        self.assertNotEqual(w.sheen_animation().state(), running)
        w.set_state("default")
        self.assertEqual(w.sheen_animation().state(), running)
        with mock.patch.object(progress.Progress, "update") as update:
            w.set_active(False)
            self.assertEqual(update.call_count, 1)      # (the last frame of the sheen goes)
        self.assertNotEqual(w.sheen_animation().state(), running)
        self.assertIsNone(w.sheen_values())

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


class ProgressColourTest(unittest.TestCase):
    """The 15 bar colours (#25), against the pinned dist CSS rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "progress.css").read_text()
        from harness import qt_driver
        qt_driver.app()

    def test_the_colours_are_the_ones_of_the_css_in_its_order(self):
        listed = re.findall(r"(?m)^\.ui\.([a-z]+)\.progress \.bar,$", self.css)
        self.assertEqual(len(listed), 15)                         # the control: it found them
        self.assertEqual(tuple(listed), progress.COLOURS)

    def test_every_colour_is_the_background_the_css_gives_its_bar(self):
        for name in progress.COLOURS:
            with self.subTest(colour=name):
                want = decl(self.css, f".ui.progress .{name}.bar", "background-color")
                self.assertEqual(rgba(progress.resolve(color=name).bar.background),
                                 rgba(progress.colour(want)))
                # the root-class form is in the same rule as the one the table was read from
                self.assertRegex(self.css, rf"(?m)^\.ui\.{name}\.progress \.bar,\n"
                                           rf"\.ui\.progress \.{name}\.bar \{{")

    def test_a_colour_changes_nothing_but_the_bar_background(self):
        plain = progress.resolve()
        for name in progress.COLOURS:
            s = progress.resolve(color=name)
            self.assertNotEqual(rgba(s.bar.background), rgba(plain.bar.background), name)
            s.bar.background = plain.bar.background
            self.assertEqual(s, plain, name)

    def test_no_colour_is_the_plain_bar(self):
        self.assertEqual(progress.resolve(color=None), progress.resolve())
        self.assertEqual(rgba(progress.resolve().bar.background), "rgba(136, 136, 136, 1)")

    def test_success_and_error_win_over_a_colour(self):
        # `.ui.ui.progress.success .bar` has more classes than `.ui.primary.progress .bar`
        ok, err = progress.resolve("success", color="primary"), progress.resolve("error", color="blue")
        self.assertEqual(rgba(ok.bar.background), "rgba(33, 186, 69, 1)")
        self.assertEqual(rgba(err.bar.background), "rgba(219, 40, 40, 1)")
        self.assertEqual(ok, progress.resolve("success"))
        self.assertEqual(err, progress.resolve("error"))

    def test_the_sheen_runs_with_a_colour_and_stops_with_success(self):
        self.assertIsNotNone(progress.resolve(active=True, color="teal").sheen)
        self.assertIsNone(progress.resolve("success", active=True, color="teal").sheen)

    def test_an_unknown_colour_is_an_error(self):
        with self.assertRaises(ValueError):
            progress.resolve(color="mauve")
        with self.assertRaises(ValueError):
            progress.Progress(color="mauve")
        with self.assertRaises(ValueError):
            progress.Progress().set_color("mauve")

    def test_the_widget_takes_the_colour(self):
        w = progress.Progress(40, "x", width=300, color="primary")
        self.assertEqual(w.color(), "primary")
        self.assertEqual(rgba(w.style_now().bar.background), "rgba(33, 133, 208, 1)")
        self.assertEqual(rgba(w.track("background-color").value), "rgba(33, 133, 208, 1)")
        self.assertIsNone(progress.Progress().color())

    def test_a_colour_with_the_sheen_and_the_width_transition(self):
        w = progress.Progress(40, width=300, color="red", active=True)
        self.assertEqual(w.sheen_animation().state(), QAbstractAnimation.State.Running)
        w.set_percent(60)
        width = w.track("width")
        self.assertEqual(width.anim.duration(), 100)
        width.anim.setCurrentTime(100)
        self.assertAlmostEqual(width.value, 180.0)

    def test_the_background_transitions_when_the_state_or_the_colour_changes(self):
        w = progress.Progress(40, width=300, color="primary", auto_success=False)
        track = w.track("background-color")
        self.assertEqual(track.anim.duration(), 100)
        w.set_state("success")                           # primary -> success animates
        self.assertEqual(track.anim.state(), QAbstractAnimation.State.Running)
        self.assertEqual(rgba(track.end), "rgba(33, 186, 69, 1)")
        track.anim.setCurrentTime(100)
        self.assertEqual(rgba(track.value), "rgba(33, 186, 69, 1)")
        w.set_color("red")                               # a colour under success: no change
        self.assertEqual(rgba(track.end), "rgba(33, 186, 69, 1)")
        w.set_state("default")                           # success -> red animates
        self.assertEqual(rgba(track.end), "rgba(219, 40, 40, 1)")
        w.set_color(None)
        self.assertEqual(rgba(track.end), "rgba(136, 136, 136, 1)")


if __name__ == "__main__":
    unittest.main()
