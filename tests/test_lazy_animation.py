# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A track makes its ``QVariantAnimation`` at the first use (``fomantic_qt._alive.LateAnimation``):
a widget that never moved has none, and nobody can see the difference in one that moves."""

from __future__ import annotations

import gc
import os
import subprocess
import sys
import unittest
import weakref
from unittest import mock

import shiboken6
from PySide6.QtCore import QAbstractAnimation, QCoreApplication, QEvent, QObject
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import LateRun, animation, guard, stage
from fomantic_qt._css import Track
from fomantic_qt._timing import Timing, easing_curve
from fomantic_qt.accordion import Accordion
from fomantic_qt.button import Button
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.form import FormField
from fomantic_qt.input import Input
from fomantic_qt.label import Label
from fomantic_qt.menu import Menu
from fomantic_qt.message import Message
from fomantic_qt.progress import Progress
from fomantic_qt.rating import Rating
from fomantic_qt.table import RowSpec, Span, Table
from harness import paths, qt_driver

RUNNING = QAbstractAnimation.State.Running
STOPPED = QAbstractAnimation.State.Stopped


def tracks_of(w) -> list:
    return w._anims if isinstance(w, Rating) else w.tracks()


def children() -> int:
    """The children of the application when nothing waits for its deletion. A widget that goes asks for
    the deletion of its stage only then: what an earlier test left needs more than one turn."""
    app, count = QCoreApplication.instance(), -1
    while count != len(app.children()):
        count = len(app.children())
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return count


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

    def test_what_changes_at_once_makes_no_animation(self):
        rows = [("a", "b"), ("c", "d")]
        cases = {
            "field": (lambda: FormField("Name"), lambda w: w.set_error(False)),
            "message": (lambda: Message("A header", "a text"), lambda w: (w.hide_now(), w.show_now())),
            "dropdown": (lambda: Dropdown(["a", "b"]), lambda w: w.update()),
            "menu": (lambda: Menu(("a", "b"), "vertical", glide=True), lambda w: w.set_active_index(1)),
            "table": (lambda: Table(("a", "b"), rows), lambda w: (w.set_rows(rows[:1]), w.set_rows(rows)))}
        for name, (make, change) in cases.items():
            with self.subTest(name):
                w = self.drawn(make())
                change(w)
                self.assertFalse(w.grab().isNull())
                self.assertNotIn("_fqt_stage", w.__dict__)

    def test_a_run_calls_both_functions_and_a_dropped_one_is_deleted(self):
        class Owner(QWidget):
            def __init__(self):
                super().__init__()
                self.seen = []

            def step(self, t):
                self.seen.append(float(t))

            def ended(self):
                self.seen.append("done")

        w = Owner()
        run = LateRun(w, Timing("a test", 40, "linear"), w.step, w.ended)
        run.drop()
        run.halt()
        self.assertIsNone(run._anim)
        run.anim.start()
        run.anim.setCurrentTime(10)
        run.anim.setCurrentTime(40)
        self.assertEqual((w.seen[-1], w.seen.count("done")), ("done", 1))
        for got, want in zip(w.seen[-3:-1], (0.25, 1.0), strict=True):
            self.assertAlmostEqual(got, want, 3)        # (the curve is a Bezier curve)
        a = run.anim
        a.start()
        run.drop()
        self.assertEqual(a.state(), STOPPED)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertFalse(shiboken6.isValid(a))

    def test_new_rows_delete_the_animations_of_the_old_ones(self):
        rows = (RowSpec((Span("t", 2),), collapsible=True), ("x", "y"))
        table = self.drawn(Table(("a", "b"), rows))
        groups = [*table._fade.values(), *table._turn.values()]
        cells = [t for row in table._row_tracks for t in row.values()]
        self.assertTrue(groups and cells)
        old = [t.anim for t in (*groups, *cells)]
        table.set_rows(rows)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual([a for a in old if shiboken6.isValid(a)], [])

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

    def test_it_has_the_time_and_the_curve_that_the_track_was_made_with(self):
        w = QWidget()
        for ms, easing in ((1234, "ease-in"), (77, "linear")):
            t = Track(w, "x", 2.0, Timing("a test", ms, easing), lambda: None)
            t.retarget(4.0)
            self.assertEqual((t.anim.duration(), t.anim.easingCurve()), (ms, easing_curve(easing)))
            for at in (0.0, 0.3, 1.0):
                t.anim.setCurrentTime(round(ms * at))
                want = 2 + 2 * easing_curve(easing).valueForProgress(round(ms * at) / ms)
                self.assertAlmostEqual(t.value, want, 6)

    def test_an_error_while_the_owner_lives_is_not_hidden(self):
        w = QWidget()
        t = Track(w, "x", 0.0, Timing("a test", 30, "ease"), lambda: None)
        with mock.patch("fomantic_qt._alive.animation", side_effect=RuntimeError("something else")):
            with self.assertRaisesRegex(RuntimeError, "something else"):
                t.retarget(1.0)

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
                self.made = {n: Track(self, n, 0.0, Timing("a test", 30, "ease"), lambda: None)
                             for n in ("paint", "event", "frame")}
                self.first = animation(self)
                self.first.setStartValue(0.0)
                self.first.setEndValue(1.0)
                self.first.setDuration(20)
                self.first.valueChanged.connect(guard(self, self.frame, sender=self.first))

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
                t = Track(w, "x", 0.0, Timing("a test", 30, "ease"), lambda: None)
                if play:
                    t.retarget(1.0)
                ref = weakref.ref(w)
                del w
                self.assertIsNone(ref())
                if not play:
                    t.retarget(0.5)         # nothing raised

    def test_an_owner_that_is_no_widget(self):
        o = QObject()
        t = Track(o, "x", 0.0, Timing("a test", 30, "ease"), lambda: None)
        t.retarget(1.0)
        t.anim.setCurrentTime(30)
        self.assertEqual(t.value, 1.0)

    def test_halt_makes_none_and_stops_one_that_runs(self):
        w = QWidget()
        t = Track(w, "x", 0.0, Timing("a test", 1000, "ease"), lambda: None)
        t.halt()
        self.assertIsNone(t._anim)
        t.retarget(1.0)
        t.halt()
        self.assertEqual(t.anim.state(), STOPPED)

    def test_what_takes_its_end_at_once_stops_the_track_that_runs(self):
        a = self.drawn(Accordion([("a", "b"), ("c", "d")]))
        i = self.drawn(Input())
        p = self.drawn(Progress(10))
        r = self.drawn(Rating())
        f = self.drawn(FormField("Name"))
        m = self.drawn(Message("A header", "a text"))
        menu = self.drawn(Menu(("a", "b"), "vertical"))
        table = self.drawn(Table(("a", "b"), (RowSpec((Span("t", 2),), collapsible=True), ("x", "y"))))
        shadow = next(t for t in i.tracks() if t.prop == "box-shadow")
        colour = menu.tracks()[0]
        cases = (("accordion", a.tracks(), lambda: a.open(1), lambda: a.open(1, animate=False)),
                 ("input", [shadow], lambda: shadow.retarget(0.5), i.set_in_form),
                 ("progress", [p.track("width")], lambda: p.set_percent(80), p.relayout),
                 ("rating", r._anims, lambda: r.set_rating(3),
                  lambda: [t.settle() for t in r._anims]),
                 ("prompt that comes back", [f._prompt_run],
                  lambda: (f.show_prompt("Wrong"), f.hide_prompt()), lambda: f.show_prompt("Wrong")),
                 ("message that hides", [m._fade_run], m.dismiss, m.hide_now),
                 ("message that comes", [m._fade_run], m.dismiss, m.show_now),
                 ("menu", [colour], lambda: colour.retarget(QColor("#102030")),
                  lambda: menu.set_active_index(1)),
                 ("table", [*table._fade.values(), *table._turn.values()], lambda: table.open_group(0),
                  lambda: table.close_group(0, animate=False)))
        for name, tracks, start, end in cases:
            with self.subTest(name):
                start()
                ran = [t for t in tracks if t._anim is not None and t._anim.state() == RUNNING]
                self.assertTrue(ran)
                end()
                self.assertEqual([t.anim.state() for t in ran], [STOPPED] * len(ran))

    def test_a_jump_makes_none_and_ends_one_that_runs(self):
        for name in ("button", "checkbox"):
            with self.subTest(name):
                t = tracks_of(self.drawn(self.MAKERS[name]()))[0]
                t.jump(QColor("#102030"))
                self.assertIsNone(t._anim)
                t.retarget(QColor("#405060"))
                self.assertEqual(t.anim.state(), RUNNING)
                t.jump(QColor("#708090"))
                self.assertEqual((t.anim.state(), t.value), (STOPPED, QColor("#708090")))


SCENE = """
import faulthandler, gc, resource, sys, weakref
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
faulthandler.enable()
from PySide6.QtCore import QEvent, QEventLoop, QObject, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
import shiboken6
app = QApplication([])
gc.disable()                # the scene says when the collector runs
from fomantic_qt._alive import _Nothing
from fomantic_qt.button import Button
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.input import Input
from fomantic_qt.label import Label

class Window(QWidget):
    pass

def loop(ms):
    run = QEventLoop()
    QTimer.singleShot(ms, run.quit)
    run.exec()

def shown(make):
    window, w = Window(), make()
    QVBoxLayout(window).addWidget(w)
    for part in (w, *w.findChildren(QWidget)):
        part.setFocusPolicy(Qt.FocusPolicy.NoFocus)     # (the focus would start a transition)
    window.show()
    app.processEvents()
    assert not any(t._anim for t in w.tracks())
    return window, w

def play(track):
    colour = isinstance(track.value, QColor)
    track.retarget(QColor(9, 9, 9, 99) if colour else track.value * 0.5 + 0.1)

def rest():
    gc.collect()
    loop(3)                                 # (the clock of the frames belongs to the application)
    return sum(type(c).__name__ != "_Clock" for c in app.children())

shown(lambda: Button("x"))[0].deleteLater()             # (what is made one time only)
base = rest()
"""

EACH_LINE = SCENE + """
from fomantic_qt import frames

def hook(frame, event, arg):
    # (CPython can collect between any two instructions)
    global at
    frame.f_trace_opcodes = True
    if event == "opcode":
        if at == point:
            gc.collect()
        at += 1
    return hook

def once():
    global at
    window, w = shown(lambda: Checkbox("x"))
    window.me = window                      # only this cycle refers to the window
    track, gone = next(t for t in w.tracks() if isinstance(t.value, QColor)), weakref.ref(window)
    del window, w
    at = 0
    sys.settrace(hook)
    play(track)
    sys.settrace(None)
    made = type(track.anim).__name__
    loop(2)                                 # its first frames, if it has some
    return gone() is None, made

point = -1
once()                                      # (the first trace of a process reports no opcode)
rest()
once()
points, rounds = at, []
rest()
for point in range(points):
    for clock in frames._clocks.values():   # Each round starts the clock of the animations. With a clock
        clock._moved.clear()                # that still runs for the round before, the way is shorter: the
        clock._timer.stop()                 # last points do not come.
    rounds.append(once())
print("points", points, "collected", sum(gone for gone, _ in rounds),
      "kinds", len({made for _, made in rounds}))
print("stages left", rest() - base)
print("END")
"""

IN_EVENTS = SCENE + """
T = QEvent.Type
INSIDE = {T.Hide, T.Close, T.DeferredDelete, T.ChildRemoved, T.WindowDeactivate, T.HideToParent,
          T.ActivationChange, T.PlatformSurface}

class First(QObject):
    tracks = []

    def eventFilter(self, obj, event):
        if event.type() in INSIDE and self.tracks:
            play(self.tracks.pop())
        return False

first, plays = First(), 0
app.installEventFilter(first)
for how in ("later", "now", "collected", "destroyed"):
    for make in (lambda: Button("x"), lambda: Checkbox("x"), Input, lambda: Label("x")):
        window, w = shown(make)
        tracks = w.tracks()
        if how == "destroyed":              # a slot of Python in the middle of the destructor
            w.destroyed.connect(lambda *_a, late=tracks: [play(t) for t in late])
        else:
            First.tracks = list(tracks)
        if how == "now":
            shiboken6.delete(window)
        elif how == "collected":
            window.me, window.child = window, w
        else:
            window.deleteLater()
        del window, w
        rest()
        plays += sum(t._anim is not None for t in tracks)
        if how == "destroyed":
            assert all(isinstance(t._anim, _Nothing) for t in tracks)
        First.tracks = tracks = []
print("plays", plays)
print("stages left", rest() - base)
print("END")
"""


class DestroyedTest(unittest.TestCase):
    """The first play comes at the worst time. In a process of its own: the fault would be a crash."""

    def lines(self, scene: str) -> dict[str, str]:
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(paths.ROOT),
               "MALLOC_PERTURB_": "165", "GLIBC_TUNABLES": "glibc.malloc.tcache_count=0"}
        done = subprocess.run([sys.executable, "-c", scene], env=env, timeout=180,
                              capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout.split()[-1:]), (0, ["END"]),
                         done.stdout[-300:] + done.stderr[-3000:])
        self.assertNotIn("Error", done.stderr)
        return dict(ln.rsplit(" ", 1) for ln in done.stdout.splitlines()[:-1])

    def test_the_collector_destroys_the_window_at_each_point_of_the_first_play(self):
        got = self.lines(EACH_LINE)
        (counts, kinds), = [(k.split(), v) for k, v in got.items() if k.startswith("points")]
        self.assertGreater(int(counts[1]), 100)
        self.assertEqual(counts[3], counts[1])      # the control: each point destroyed its window
        self.assertEqual(kinds, "2")                # before the animation was there, and after it
        self.assertEqual(got["stages left"], "0")

    def test_the_first_play_in_an_event_of_the_destruction(self):
        got = self.lines(IN_EVENTS)
        self.assertGreater(int(got["plays"]), 25)
        self.assertEqual(got["stages left"], "0")


if __name__ == "__main__":
    unittest.main()
