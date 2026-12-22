# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.contrib.striped_progress (#57): the core's bar with moving diagonal stripes.

Not a port of a Fomantic module (it has no striped bar), so these tests are its whole acceptance."""

from __future__ import annotations

import unittest
from unittest import mock

from PySide6.QtCore import QAbstractAnimation, QPoint, Qt
from PySide6.QtGui import QGuiApplication, QImage, QRegion
from PySide6.QtWidgets import QWidget

from fomantic_qt import progress
from fomantic_qt.contrib import striped_progress as sp
from fomantic_qt.contrib.striped_progress import StripedProgress
from fomantic_qt.progress import SHEEN_FRAME_MS, Progress
from harness import qt_driver

Running, Stopped = QAbstractAnimation.State.Running, QAbstractAnimation.State.Stopped
SCALES = (1.0, 1.25, 1.5, 2.0)


def render(w: QWidget, scale: float = 1.0) -> QImage:
    img = QImage(round(w.width() * scale), round(w.height() * scale),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(scale)
    img.fill(0xffffffff)
    w.render(img, QPoint(), QRegion(w.rect()), QWidget.RenderFlag.DrawChildren)
    return img


def finish(w: Progress) -> None:
    for name in ("width", "background-color"):
        w.track(name).anim.setCurrentTime(100)


class Counting(StripedProgress):
    """Keeps the regions it asks to repaint."""

    def __init__(self, *args, **kw):
        self.asked: list[QRegion] = []
        super().__init__(*args, **kw)

    def update(self, *args) -> None:
        self.asked.append(QRegion(args[0]) if args else QRegion(self.rect()))
        super().update(*args)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def track(self, w):
        self.addCleanup(qt_driver.dispose, w)
        w.resize(w.sizeHint())
        return w

    def held(self, *args, cls=StripedProgress, **kw):
        """A bar whose clock only the test moves."""
        w = self.track(cls(*args, **kw))
        w.loop_animation().pause()
        w.loop_animation().setCurrentTime(0)
        return w

    def runs(self, img: QImage, x0: int, x1: int, y: int) -> list[int]:
        """The lengths of the runs of one colour in a row, without the anti-aliased pixels."""
        out, last = [], None
        for x in range(x0, x1):
            c = img.pixel(x, y)
            if c == last:
                out[-1] += 1
            else:
                out.append(1)
            last = c
        return [n for n in out if n > 3]


class LookTest(Base):
    def test_everything_but_the_stripes_is_the_cores(self):
        for kw in ({}, {"color": "primary"}, {"size": "tiny", "show_percent": False},
                   {"label": "Please wait", "color": "red"}):
            w, core = self.held(60, **kw), self.track(Progress(60, **kw))
            self.assertEqual(w.sizeHint(), core.sizeHint())
            self.assertEqual(w.bar_rect(), core.bar_rect())
            self.assertNotEqual(render(w), render(core))
            with mock.patch.object(StripedProgress, "has_stripes", return_value=False):
                self.assertEqual(render(w), render(core), kw)

    def test_a_stripe_and_its_gap_are_one_em_each_and_lean_to_the_right(self):
        for scale in SCALES:
            for size, em in (("default", 14), ("tiny", 12)):
                w = self.held(100, auto_success=False, size=size, show_percent=False)
                img, y = render(w, scale), 3
                inner = self.runs(img, round(20 * scale), round(280 * scale), y)[1:-1]
                self.assertGreater(len(inner), 10)
                for n in inner:             # (one or two pixels of a run are anti-aliased)
                    self.assertAlmostEqual(n, em * scale, delta=2.1)
                # 45 degrees: the row above is the same row, one pixel further to the right
                here = [img.pixel(x, y) for x in range(40, 200)]
                above = [img.pixel(x + 1, y - 1) for x in range(40, 200)]
                self.assertEqual(here, above, (scale, size))

    def test_the_paint_is_the_sheens(self):
        w = self.held(100, auto_success=False, show_percent=False, color="blue")
        img = render(w)
        colours = {img.pixelColor(x, 12).getRgb()[:3] for x in range(20, 280)}
        self.assertIn((33, 133, 208), colours)                      # the bar's own blue
        lighter = tuple(round(c + (255 - c) * 0.3) for c in (33, 133, 208))
        self.assertTrue(any(all(abs(a - b) <= 1 for a, b in zip(c, lighter)) for c in colours),
                        (lighter, colours))

    def test_there_is_no_sheen(self):
        self.assertIsNone(self.held(50, active=True).sheen_values())

    def test_the_success_and_error_states_have_no_stripes(self):
        for state in ("success", "error"):
            w = self.track(StripedProgress(100, state=state))
            self.assertEqual(render(w), render(self.track(Progress(100, state=state))))
            self.assertEqual(w.loop_animation().state(), Stopped)

    def test_the_text_is_over_the_stripes(self):
        """The text pixels move with nothing: they are the same over a stripe and over a gap only
        when they are drawn after it; a stripe over the text would make it lighter."""
        w = self.held(indeterminate=True, text="Installing", color="blue")
        with mock.patch.object(StripedProgress, "_paint_stripes") as paint:
            order = []
            paint.side_effect = lambda *a: order.append("stripes")
            with mock.patch.object(StripedProgress, "_paint_text",
                                   side_effect=lambda *a: order.append("text")):
                render(w)
        self.assertEqual(order, ["stripes", "text"])


class MoveTest(Base):
    def test_they_move_to_the_right_by_whole_device_pixels(self):
        w = self.held(100, auto_success=False, show_percent=False)
        for scale in SCALES:
            w.loop_animation().setCurrentTime(0)
            first = render(w, scale)
            w.loop_animation().setCurrentTime(400)
            step = w.stripe_offset(scale)
            self.assertGreater(step, 5)
            later, y = render(w, scale), round(12 * scale)
            row = range(round(40 * scale), round(200 * scale))
            self.assertEqual([later.pixel(x + step, y) for x in row],
                             [first.pixel(x, y) for x in row], scale)

    def test_a_round_ends_where_it_began(self):
        for speed, ms in (("default", 2000), ("slow", 4000), ("fast", 1000)):
            w = self.held(50, speed=speed)
            self.assertEqual(w.loop_animation().duration(), ms)
            offsets = []
            for t in range(0, ms, ms // 100):
                w.loop_animation().setCurrentTime(t)
                offsets.append(w.stripe_offset())
            turns = sum(b < a for a, b in zip(offsets, offsets[1:]))
            self.assertEqual(turns, sp.ROUND_PERIODS - 1)
            self.assertGreaterEqual(offsets[-1], w.stripe_period() - 2)
            self.assertEqual(offsets[0], 0)

    def test_another_speed_or_state_does_not_make_them_jump(self):
        w = self.held(50)
        w.loop_animation().setCurrentTime(700)
        before = w.stripe_offset()
        w.set_indeterminate(True, "fast")
        self.assertAlmostEqual(w.stripe_offset(), before, delta=1)
        w.set_active(False)
        self.assertEqual(w.loop_animation().state(), Stopped)
        self.assertAlmostEqual(w.stripe_offset(), before, delta=1)
        w.set_active(True)
        self.assertEqual(w.loop_animation().state(), Running)
        self.assertAlmostEqual(w.stripe_offset(), before, delta=1)

    def test_the_old_private_name_reaches_the_stripes_too(self):
        w = self.held(50)
        w.active = False
        w._sync_sheen()
        self.assertEqual(w.loop_animation().state(), Stopped)

    def test_with_reduced_motion_they_stand_still_and_follow_the_setting(self):
        w = self.track(StripedProgress(50))
        signal = QGuiApplication.styleHints()
        changed = signal.accessibility().motionPreferenceChanged
        with mock.patch.object(sp, "reduced_motion", return_value=True), \
                mock.patch.object(progress, "reduced_motion", return_value=True):
            still = self.track(StripedProgress(50))
            self.assertEqual(still.loop_animation().state(), Stopped)
            self.assertNotEqual(render(still), render(self.track(Progress(50))))    # (stripes)
            changed.emit(Qt.MotionPreference.ReducedMotion)
            self.assertEqual(w.loop_animation().state(), Stopped)
        changed.emit(Qt.MotionPreference.NoPreference)
        self.assertEqual(w.loop_animation().state(), Running)

    def test_a_still_bar_with_no_percentage_is_the_cores_block_and_not_a_full_track(self):
        changed = QGuiApplication.styleHints()
        signal = changed.accessibility().motionPreferenceChanged
        w = self.track(StripedProgress(50, indeterminate=True, color="blue"))
        moving = w.style_now().bar.background.getRgb()
        with mock.patch.object(sp, "reduced_motion", return_value=True), \
                mock.patch.object(progress, "reduced_motion", return_value=True):
            signal.emit(Qt.MotionPreference.ReducedMotion)
            finish(w)
            made = self.track(StripedProgress(50, indeterminate=True, color="blue"))
            core = render(self.track(Progress(50, indeterminate=True, color="blue")))
            for still in (made, w):
                self.assertEqual(still.loop_animation().state(), Stopped)
                img, y = render(still), 12
                for x in (*range(0, 73), *range(227, 300)):     # the ends are the core's: empty
                    self.assertEqual(img.pixel(x, y), core.pixel(x, y), x)
                self.assertEqual(img.pixel(20, y), img.pixel(280, y))
                block = [img.pixel(x, y) for x in range(78, 222)]
                blue = core.pixel(150, y)
                self.assertGreater(block.count(blue), 50)       # the block, and its stripes
                self.assertGreater(sum(c != blue for c in block), 50)
            for state in ("success", "error"):                  # it is over: the whole bar
                made.set_state(state)
                finish(made)
                img = render(made)
                done = render(self.track(Progress(100, state=state))).pixel(50, 12)
                self.assertEqual({img.pixel(x, 12) for x in range(5, 295)}, {done})
        signal.emit(Qt.MotionPreference.NoPreference)
        finish(w)
        self.assertEqual(w.loop_animation().state(), Running)
        self.assertEqual(w.track("background-color").value.getRgb(), moving)

    def test_a_repaint_between_two_frames_draws_the_frame_that_was_asked_for(self):
        w = self.track(StripedProgress(50))
        clock = w.loop_animation()              # (runs, but no event loop moves it)
        self.assertEqual(clock.state(), Running)
        clock.setCurrentTime(10 * SHEEN_FRAME_MS)
        shown = w.stripe_offset(2.0)
        clock.setCurrentTime(10 * SHEEN_FRAME_MS + 30)          # a tick that is no new frame
        self.assertEqual(w.stripe_offset(2.0), shown)
        clock.setCurrentTime(12 * SHEEN_FRAME_MS)
        self.assertGreater(w.stripe_offset(2.0), shown)


class IndeterminateTest(Base):
    def test_the_bar_covers_the_track_and_claims_no_percentage(self):
        w = self.held(40, indeterminate=True)
        self.assertEqual((w.bar_rect().width(), w.percent_text()), (300.0, ""))
        w.set_percent(70)
        w.set_indeterminate(False)
        finish(w)
        self.assertEqual((w.bar_rect().width(), w.percent_text()), (210.0, "70%"))

    def test_the_names_of_the_core_animations_are_an_error(self):
        w = self.held(40)
        for call in (lambda: StripedProgress(indeterminate="sliding"),
                     lambda: w.set_indeterminate("sliding"), lambda: StripedProgress(speed="no")):
            with self.assertRaises(ValueError):
                call()
        self.assertIsNone(w.indeterminate())


class CostTest(Base):
    def frames(self, w, ms: int) -> int:
        w.asked.clear()
        for t in range(0, ms, 8):               # a fast screen's ticks
            w.loop_animation().setCurrentTime(t)
        return len(w.asked)

    def test_a_frame_that_moves_no_pixel_asks_for_no_repaint(self):
        for speed, ms, most in (("slow", 4000, 57), ("default", 2000, 57), ("fast", 1000, 31)):
            w = self.held(50, cls=Counting, speed=speed)
            frames = self.frames(w, ms)
            self.assertLessEqual(frames, most, speed)       # 56 px in a round, 30 frames a second
            self.assertLessEqual(frames, ms // SHEEN_FRAME_MS + 1)
            self.assertGreater(frames, 25)

    def test_a_frame_repaints_the_bar_and_not_the_label_or_the_track(self):
        w = self.held(50, "A label", cls=Counting)
        self.frames(w, 2000)
        self.assertEqual({r.boundingRect().getRect() for r in w.asked},
                         {(0, 0, 150, w.box_rect().toRect().height())})

    def test_the_stripes_are_drawn_once(self):
        sp._tile.cache_clear()
        for kw in ({}, {"color": "red"}, {"indeterminate": True}):
            w = self.held(50, **kw)
            for t in range(0, 2000, 100):
                w.loop_animation().setCurrentTime(t)
                render(w)
        self.assertEqual(sp._tile.cache_info().misses, 1)


if __name__ == "__main__":
    unittest.main()
