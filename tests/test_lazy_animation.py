# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A track makes its ``QVariantAnimation`` at the first use (``fomantic_qt._alive.LateAnimation``):
a widget that never moved has none, and nobody can see the difference in one that moves."""

from __future__ import annotations

import gc
import unittest
import weakref

import shiboken6
from PySide6.QtCore import QAbstractAnimation, QCoreApplication, QEvent, QObject
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import animation, guard, stage
from fomantic_qt._css import Track
from fomantic_qt.button import Button
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.input import Input
from fomantic_qt.label import Label
from fomantic_qt.rating import Rating
from harness import qt_driver

RUNNING = QAbstractAnimation.State.Running
STOPPED = QAbstractAnimation.State.Stopped


def tracks_of(w) -> list:
    return w._anims if isinstance(w, Rating) else w.tracks()


def children() -> int:
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return len(QCoreApplication.instance().children())


class LazyTest(unittest.TestCase):
    MAKERS = {"button": lambda: Button("One"), "checkbox": lambda: Checkbox("One"),
              "rating": Rating, "label": lambda: Label("One"), "input": Input}

    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def drawn(self, w):
        """Painted, but in no window that gives it the focus (that would start a transition)."""
        self.addCleanup(lambda: shiboken6.isValid(w) and shiboken6.delete(w))
        self.assertFalse(w.grab().isNull())
        return w

    def test_a_widget_that_never_moved_has_no_animation(self):
        for name, make in self.MAKERS.items():
            with self.subTest(name):
                w = self.drawn(make())
                w.resize(w.width() + 20, w.height())
                w.repaint()
                self.assertTrue(tracks_of(w))
                self.assertEqual([t for t in tracks_of(w) if t._anim is not None], [])

    def test_the_first_use_makes_it_once_and_on_the_stage(self):
        for name, make in self.MAKERS.items():
            with self.subTest(name):
                w = self.drawn(make())
                for t in tracks_of(w):
                    a = t.anim
                    self.assertIs(t.anim, a)
                    self.assertIs(a.parent(), stage(w))
                    self.assertEqual((a.startValue(), a.endValue(), a.state()), (0.0, 1.0, STOPPED))
                    self.assertGreater(a.duration(), 0)

    def test_the_first_play_is_that_of_an_animation_made_before(self):
        """The same state, times, values and pixels as with an animation that was there."""
        early, late = self.drawn(Button("One")), self.drawn(Button("One"))
        for t in early.tracks():
            self.assertIsNotNone(t.anim)
        for a, b in zip(early.tracks(), late.tracks()):
            self.assertIsNone(b._anim)
            for t in (a, b):
                t.retarget(QColor("#102030") if isinstance(t.value, QColor) else 0.4)
                self.assertEqual((t.anim.state(), t.anim.currentTime()), (RUNNING, 0))
                t.anim.pause()
            self.assertEqual((a.anim.duration(), a.anim.easingCurve()),
                             (b.anim.duration(), b.anim.easingCurve()))
        for at in (0, 17, 40, 99, 1000):
            for w in (early, late):
                for t in w.tracks():
                    t.anim.setCurrentTime(min(at, t.anim.duration()))
            self.assertEqual([t.value for t in early.tracks()], [t.value for t in late.tracks()])
            self.assertEqual(early.grab().toImage(), late.grab().toImage())

    def test_it_can_be_made_in_a_paint_in_an_event_and_in_a_frame(self):
        class Box(QWidget):
            def __init__(self):
                super().__init__()
                self.made = {n: Track(self, n, 0.0, 30, "ease", lambda: None)
                             for n in ("paint", "event", "frame")}
                self.first = animation(self)
                self.first.setStartValue(0.0)
                self.first.setEndValue(1.0)
                self.first.setDuration(20)
                self.first.valueChanged.connect(guard(self, self.frame))

            def frame(self, _value):
                self.made["frame"].retarget(1.0)

            def paintEvent(self, _event):  # noqa: N802
                self.made["paint"].retarget(1.0)

            def resizeEvent(self, _event):  # noqa: N802
                self.made["event"].retarget(1.0)

        w = Box()
        self.addCleanup(shiboken6.delete, w)
        w.show()
        w.first.start()
        for _ in range(100):
            if all(t.value == 1.0 for t in w.made.values()):
                break
            QTest.qWait(20)
        self.assertEqual({n: t.value for n, t in w.made.items()}, dict.fromkeys(w.made, 1.0))

    def test_a_destroyed_owner_gets_an_animation_that_does_nothing(self):
        for name, make in self.MAKERS.items():
            with self.subTest(name):
                w = make()
                tracks = tracks_of(w)
                shiboken6.delete(w)
                before = children()
                for t in tracks:
                    t.anim.stop()
                    t.anim.setCurrentTime(0)
                    t.anim.start()
                    self.assertEqual(t.anim.state(), STOPPED)
                self.assertEqual(children(), before)

    def test_a_track_does_not_keep_its_owner(self):
        gc.disable()
        self.addCleanup(gc.enable)
        for play in (False, True):
            with self.subTest(play):
                w = QWidget()
                t = Track(w, "x", 0.0, 30, "ease", lambda: None)
                if play:
                    t.retarget(1.0)
                ref = weakref.ref(w)
                del w
                self.assertIsNone(ref())
                if not play:
                    t.retarget(0.5)         # nothing raised

    def test_an_owner_that_is_no_widget(self):
        o = QObject()
        t = Track(o, "x", 0.0, 30, "ease", lambda: None)
        t.retarget(1.0)
        t.anim.setCurrentTime(30)
        self.assertEqual(t.value, 1.0)

    def test_halt_makes_none_and_stops_one_that_runs(self):
        w = QWidget()
        t = Track(w, "x", 0.0, 1000, "ease", lambda: None)
        t.halt()
        self.assertIsNone(t._anim)
        t.retarget(1.0)
        t.halt()
        self.assertEqual(t.anim.state(), STOPPED)


if __name__ == "__main__":
    unittest.main()
