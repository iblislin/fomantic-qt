# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.frames: the screen sets the frame rate (#89).

The time is the test's (tests/frame_time.py), and so is the rate of the screen: offscreen there is no
real one. The gaps between the frames are looked at one by one: an average hides gaps of 31 and 47 ms
by turns."""

import gc
import math
import unittest
import weakref

from PySide6.QtCore import QAbstractAnimation, QEvent, QEventLoop, QPauseAnimation, QTimer
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from fomantic_qt import frames
from fomantic_qt._alive import stage
from fomantic_qt.frames import FrameAnimation, frame_rate, screen_rate
from fomantic_qt.testing import FrameClock
from harness import qt_driver
from tests.frame_time import FrameTime, on_screen

State = QAbstractAnimation.State
MS = 0.001


class RateTest(unittest.TestCase):
    def test_the_rate_of_the_screen_by_a_whole_number_and_at_most_ninety(self):
        for refresh, want in ((60, 60), (59.94, 60), (75, 75), (90, 90), (100, 50), (120, 60),
                              (143.98, 72), (144, 72), (165, 82.5), (240, 80), (360, 90), (30, 30),
                              (500, 500 / 6)):
            self.assertEqual(frame_rate(refresh), want, refresh)

    def test_a_screen_that_says_nothing_or_nonsense_has_sixty(self):
        for refresh in (None, 0, -1, 1, 29, 501, 10000, math.nan, math.inf):
            self.assertEqual(frame_rate(refresh), 60, refresh)
        self.assertEqual(screen_rate(None), 60)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def setUp(self):
        self.widget = QWidget()
        self.addCleanup(qt_driver.dispose, self.widget)
        self.screen = on_screen(self.widget, 60)

    def animation(self, ms=1000, loops=1, soft=None) -> FrameAnimation:
        a = FrameAnimation(self.widget, stage(self.widget))
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setDuration(ms)
        a.setLoopCount(loops)
        a.set_soft_rate(soft)
        return a

    def frames_of(self, a, time) -> list[float]:
        at = []
        a.valueChanged.connect(lambda _v: at.append(time.now))
        return at


class GapsTest(Base):
    def gaps(self, refresh: float, soft=None, late=lambda _n: 0.0) -> list[float]:
        time = FrameTime(self, late)
        on_screen(self.widget, refresh)
        a = self.animation(700, loops=-1, soft=soft)
        a.start()
        at = self.frames_of(a, time)
        time.run(2.0)
        self.assertAlmostEqual(a.currentTime(), (at[-1] - at[0] + frames._clock(
            frame_rate(refresh)).period) * 1000, delta=1.1)         # (its own time is the real time)
        a.stop()
        return [b - a for a, b in zip(at, at[1:])]

    def test_the_gaps_are_even_and_fit_the_screen(self):
        for refresh, rate in ((60, 60), (75, 75), (144, 72), (165, 82.5), (240, 80)):
            with self.subTest(refresh=refresh):
                gaps = self.gaps(refresh)
                self.assertAlmostEqual(len(gaps), 2 * rate, delta=2)
                # a timer has whole milliseconds: at most one of them beside the exact gap ...
                self.assertLess(max(abs(g - 1 / rate) for g in gaps), 1.0 * MS)
                # ... and the errors do not add up: over the whole run not even one
                self.assertLess(abs(sum(gaps) - len(gaps) / rate), 1.0 * MS)

    def test_a_soft_effect_has_the_rate_by_a_whole_number(self):
        for refresh, rate in ((60, 30), (75, 37.5), (144, 36), (165, 27.5), (360, 30)):
            with self.subTest(refresh=refresh):
                gaps = self.gaps(refresh, soft=30)
                self.assertAlmostEqual(len(gaps), 2 * rate, delta=2)
                self.assertLess(max(abs(g - 1 / rate) for g in gaps), 1.0 * MS)

    def test_a_late_tick_moves_no_later_one(self):
        """Each seventh tick comes 6 ms late: the next one is at its place again."""
        gaps = self.gaps(60, late=lambda n: 6 * MS if n % 7 == 6 else 0.0)
        self.assertAlmostEqual(len(gaps), 120, delta=2)
        self.assertLess(abs(sum(gaps) - len(gaps) / 60), 7 * MS)
        self.assertGreater(max(gaps), 21 * MS)          # (the control: they were late)

    def test_a_slow_computer_leaves_frames_out_and_ends_in_time(self):
        time = FrameTime(self, late=lambda _n: 50 * MS)
        a = self.animation(400)
        at, ends = self.frames_of(a, time), []
        a.finished.connect(lambda: ends.append(time.now))
        began = time.now
        a.start()
        time.run(2.0)
        self.assertEqual(len(ends), 1)
        self.assertLess(ends[0] - began, 0.4 + 2 * 0.07)
        self.assertLess(len(at), 10)                    # 24 on a computer that keeps up


class ClockTest(Base):
    def test_nothing_ticks_when_nothing_runs(self):
        time = FrameTime(self)
        a, b = self.animation(100), self.animation(100)
        self.assertEqual(frames._clocks, {})            # not even a timer
        a.start()
        b.start()
        self.assertEqual(len(frames._clocks), 1)        # one for both
        clock = frames._clocks[60.0]
        time.run(0.05)
        b.pause()
        self.assertTrue(clock.running())
        time.run(1.0)                                   # a ends
        self.assertFalse(clock.running())
        n = len(time.ticks)
        time.run(1.0)
        self.assertEqual(len(time.ticks), n)
        b.resume()
        self.assertTrue(clock.running())
        b.stop()
        self.assertFalse(clock.running())

    def test_it_follows_the_widget_to_another_screen(self):
        time = FrameTime(self)
        a = self.animation(10000)
        at = self.frames_of(a, time)
        a.start()
        time.run(0.5)
        for refresh, rate in ((144, 72), (60, 60)):
            before = a.currentTime()
            self.screen.rate = refresh                  # (the same way for a new mode of the screen)
            time.run(0.1)                               # the way over
            self.assertEqual(a.rate(), rate)
            self.assertLess(abs(a.currentTime() - before - 100), 1000 / 60 + 1)     # no jump
            at.clear()
            time.run(1.0)
            self.assertAlmostEqual(len(at), rate, delta=1)
            self.assertLess(max(abs(q - p - 1 / rate) for p, q in zip(at, at[1:])), 1.0 * MS)
            self.assertEqual([c.rate for c in frames._clocks.values() if c.running()], [rate])

    def test_a_slot_that_took_long_before_the_first_frame_costs_no_movement(self):
        time = FrameTime(self)
        a = self.animation(200)
        a.start()
        time.run(0)                                     # (its timer counts from here)
        time.now += 0.15                                # the slot that started it goes on
        time.run(0.01)
        self.assertEqual((len(time.ticks), a.currentTime()), (1, 17))

    def test_one_that_is_destroyed_or_dropped_leaves_the_clock(self):
        time = FrameTime(self)
        owner = QWidget()
        kept, dropped = self.animation(1000), FrameAnimation(owner, stage(owner))
        dropped.setDuration(1000)
        gone = weakref.ref(dropped)
        kept.start()
        dropped.start()
        del dropped
        qt_driver.dispose(owner)
        del owner
        gc.collect()
        qt_driver.app().sendPostedEvents(None, QEvent.Type.DeferredDelete)      # (the stage)
        self.assertFalse(gone() is not None and isValid(gone()))
        time.run(0.5)
        self.assertGreater(kept.currentTime(), 450)
        self.assertEqual(len(frames._clocks[60.0]._moved), 1)

    def test_an_error_in_a_slot_does_not_stop_the_clock(self):
        time = FrameTime(self)
        a, b = self.animation(1000), self.animation(1000)
        a._advance = lambda *_: 1 / 0
        a.start()
        b.start()
        with self.assertRaises(ZeroDivisionError):
            time.run(0.05)
        self.assertTrue(frames._clocks[60.0].running())
        a.stop()

    def test_it_moves_in_the_real_event_loop(self):
        a = self.animation(120)
        values, loop = [], QEventLoop()
        a.valueChanged.connect(values.append)
        a.finished.connect(loop.quit)
        QTimer.singleShot(20000, loop.quit)
        a.start()
        loop.exec()
        self.assertEqual((a.state(), values[-1]), (State.Stopped, 1.0))
        self.assertGreater(len(values), 1)


class LikeQtTest(Base):
    """What the callers of a ``QVariantAnimation`` rely on."""

    def test_the_states(self):
        time = FrameTime(self)
        a, seen = self.animation(100), []
        a.finished.connect(lambda: seen.append((a.state(), a.currentTime())))
        self.assertEqual(a.state(), State.Stopped)
        a.start()
        self.assertEqual(a.state(), State.Running)
        time.run(0.05)
        a.pause()
        at = a.currentTime()
        time.run(1.0)
        self.assertEqual((a.state(), a.currentTime()), (State.Paused, at))
        a.setPaused(False)
        self.assertEqual(a.state(), State.Running)
        a.start()                                       # (it runs: nothing)
        self.assertEqual(a.currentTime(), at)
        time.run(1.0)
        self.assertEqual(seen, [(State.Stopped, 100)])
        a.start()
        self.assertEqual(a.currentTime(), 0)
        a.stop()
        self.assertEqual((a.state(), len(seen)), (State.Stopped, 1))
        a.resume()                                      # (one that is stopped: nothing)
        self.assertEqual(a.state(), State.Stopped)

    def test_no_duration_ends_at_once(self):
        FrameTime(self)
        a, seen = self.animation(0), []
        a.finished.connect(lambda: seen.append(a.state()))
        a.start()
        self.assertEqual((seen, a.state()), ([State.Stopped], State.Stopped))
        self.assertFalse(any(c.running() for c in frames._clocks.values()))

    def test_a_seek_while_it_runs_goes_on_from_there(self):
        time = FrameTime(self)
        a = self.animation(1000)
        a.start()
        time.run(0.1)
        a.setCurrentTime(500)
        self.assertEqual((a.currentTime(), a.state()), (500, State.Running))
        time.run(0.1)
        self.assertLess(abs(a.currentTime() - 600), 18)
        a.setCurrentTime(1000)
        self.assertEqual(a.state(), State.Stopped)

    def test_a_slot_may_stop_it_or_start_it_again(self):
        time = FrameTime(self)
        a, b, ends = self.animation(50), self.animation(1000), []

        def again():
            ends.append(time.now)
            if len(ends) < 3:
                a.start()
        a.finished.connect(again)
        a.valueChanged.connect(lambda _v: b.stop() if len(ends) == 1 else None)
        a.start()
        b.start()
        time.run(1.0)
        self.assertEqual((len(ends), a.state(), b.state()), (3, State.Stopped, State.Stopped))
        self.assertLess(b.currentTime(), 120)

    def test_loops(self):
        time = FrameTime(self)
        a = self.animation(100, loops=3)
        a.start()
        time.run(0.25)
        self.assertEqual((a.currentLoop(), a.state()), (2, State.Running))
        a.pause()
        a.resume()
        time.run(1.0)
        self.assertEqual((a.currentTime(), a.state()), (300, State.Stopped))


    def test_backward(self):
        time = FrameTime(self)
        a = self.animation(200)
        a.setDirection(QAbstractAnimation.Direction.Backward)
        a.start()
        time.run(0.1)
        self.assertLess(abs(a.currentTime() - 100), 18)
        time.run(0.2)
        self.assertEqual((a.currentTime(), a.state()), (0, State.Stopped))

    def test_an_endless_one_that_runs_for_weeks(self):
        time = FrameTime(self)
        a = self.animation(1000, loops=-1)
        a.start()
        a.setCurrentTime(2 ** 30 - 50)                  # (12 days)
        time.run(0.2)
        self.assertEqual(a.state(), State.Running)
        self.assertLess(a.currentTime(), 1200)
        self.assertLess(abs(a.currentTime() - (2 ** 30 + 150) % 1000), 18)      # no jump
        a.stop()

    def test_a_sequence_moves_its_members(self):
        time = FrameTime(self)
        on_screen(self.widget, 144)
        group = frames.FrameSequence(self.widget, stage(self.widget))
        a, wait, ends = self.animation(200), QPauseAnimation(100, stage(self.widget)), []
        group.addAnimation(wait)
        group.addAnimation(a)
        group.finished.connect(lambda: ends.append(time.now))
        at, began = self.frames_of(a, time), time.now
        group.start()
        time.run(0.09)
        self.assertEqual((a.currentTime(), group.state()), (0, State.Running))
        time.run(1.0)
        self.assertEqual((a.currentTime(), group.state()), (200, State.Stopped))
        self.assertLess(abs(ends[0] - began - 0.3), 0.015)
        moving = [t for t in at if t - began > 0.12]
        self.assertGreater(len(moving), 10)
        self.assertLess(max(abs(q - p - 1 / 72) for p, q in zip(moving, moving[1:])), 1.0 * MS)
        self.assertFalse(any(c.running() for c in frames._clocks.values()))


class HeldTest(Base):
    def test_the_clock_of_the_tests_moves_it_and_real_time_does_not(self):
        app, a = qt_driver.app(), self.animation(160)
        with FrameClock(app) as clock:
            a.start()
            self.assertEqual(a.state(), State.Running)
            self.assertFalse(any(c.running() for c in frames._clocks.values()))
            self.assertEqual(clock.run(), 10)
        self.assertEqual(a.state(), State.Stopped)

    def test_one_that_runs_already_waits_and_goes_on_after_it(self):
        a = self.animation(10000)
        a.start()
        clock = frames._clocks[60.0]
        self.assertTrue(clock.running())
        with FrameClock(qt_driver.app()):
            self.assertFalse(clock.running())
        self.assertTrue(clock.running())
        a.stop()


if __name__ == "__main__":
    unittest.main()
