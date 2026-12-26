# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The clock of tier 4's Qt side (harness/qt_clock.py): only the steps of a scenario move it."""

from __future__ import annotations

import ast
import re
import time
import unittest
from unittest import mock

from PySide6.QtCore import (QAbstractAnimation, QObject, QSequentialAnimationGroup, QTimer,
                            QVariantAnimation)

from harness import paths, qt_clock, qt_driver, registry, tier4_scenarios as t4
from tests.test_animation_teardown import ANIMATIONS, name_of

HAVE_REFERENCE = (paths.FOMANTIC / "dist").exists()
State = QAbstractAnimation.State


def real_time(ms: float) -> None:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        qt_driver.app().processEvents()
        time.sleep(0.001)


class ClockTest(unittest.TestCase):
    def setUp(self):
        self.owner = QObject(qt_driver.app())
        self.addCleanup(self.owner.deleteLater)
        self.clock = qt_clock.Clock()
        self.clock.install()
        self.addCleanup(self.clock.uninstall)
        self.log = []

    def note(self, what):
        return lambda *_: self.log.append((what, self.clock.now))

    def animation(self, ms, parent=None) -> QVariantAnimation:
        a = QVariantAnimation(parent or self.owner)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setDuration(ms)
        a.finished.connect(self.note("end"))
        return a

    def timer(self, ms, single=True, what="timer") -> QTimer:
        t = QTimer(self.owner)
        t.setSingleShot(single)
        t.setInterval(ms)
        t.timeout.connect(self.note(what))
        return t

    def test_real_time_moves_nothing(self):
        a, t = self.animation(30), self.timer(30)
        a.start()
        t.start()
        QTimer.singleShot(30, self.note("shot"))
        real_time(120)
        self.assertEqual((self.log, a.currentTime(), a.state()), ([], 0, State.Running))
        self.assertTrue(t.isActive())
        self.assertEqual(t.remainingTime(), 30)
        self.clock.advance(29)
        self.assertEqual((self.log, t.remainingTime()), ([], 1))
        self.clock.advance(1)
        self.assertEqual(sorted(self.log), [("end", 30), ("shot", 30), ("timer", 30)])
        self.assertFalse(t.isActive())

    def test_a_chain_has_no_delay_between_its_parts(self):
        """The search: a delay of 200 ms, then a scale of 200 ms, over at 400 ms exactly."""
        a, t = self.animation(200), self.timer(200)
        t.timeout.connect(a.start)
        t.start()
        self.clock.advance(399)
        self.assertEqual((self.log, a.currentTime()), ([("timer", 200)], 199))
        self.clock.advance(1)
        self.assertEqual(self.log[-1], ("end", 400))

    def test_a_timer_that_starts_again_or_stops(self):
        t = self.timer(50)
        t.start()
        self.clock.advance(40)
        t.start(60)             # clearTimeout + setTimeout
        self.clock.advance(59)
        self.assertEqual(self.log, [])
        self.clock.advance(1)
        self.assertEqual(self.log, [("timer", 100)])
        t.start()
        t.stop()
        self.clock.advance(200)
        self.assertEqual(len(self.log), 1)

    def test_a_timer_that_repeats(self):
        t = self.timer(30, single=False)
        t.start()
        self.clock.advance(100)
        self.assertEqual(self.log, [("timer", 30), ("timer", 60), ("timer", 90)])

    def test_one_moment_keeps_the_order_of_the_starts(self):
        second = self.timer(20, what="second")
        first = self.timer(20, what="first")
        first.timeout.connect(second.stop)
        first.start()
        second.start()
        self.clock.advance(50)
        self.assertEqual(self.log, [("first", 20)])

    def test_the_context_of_a_single_shot(self):
        gone, there = QObject(), QObject(self.owner)
        QTimer.singleShot(10, gone, self.note("gone"))
        QTimer.singleShot(10, there, self.note("there"))
        gone.deleteLater()
        self.clock.advance(20)
        self.assertEqual(self.log, [("there", 10)])

    def test_zero_is_the_next_turn_of_the_event_loop(self):
        QTimer.singleShot(0, self.note("shot"))
        self.timer(0).start()
        real_time(5)
        self.assertEqual(sorted(self.log), [("shot", 0), ("timer", 0)])

    def test_backward_paused_endless_and_a_group(self):
        back = self.animation(50)
        back.setDirection(QAbstractAnimation.Direction.Backward)
        back.start()
        paused = self.animation(50)
        paused.start()
        paused.pause()
        endless = self.animation(40)
        endless.setLoopCount(-1)
        endless.start()
        group = QSequentialAnimationGroup(self.owner)
        parts = [self.animation(30, group), self.animation(30, group)]
        for a in parts:
            group.addAnimation(a)
        group.start()
        self.clock.advance(50)
        self.assertEqual((back.state(), paused.currentTime()), (State.Stopped, 0))
        self.assertEqual((endless.currentTime(), endless.currentLoop()), (50, 1))
        self.assertEqual([a.currentTime() for a in parts], [30, 20])
        self.clock.advance(10)
        self.assertEqual(group.state(), State.Stopped)

    def test_time_that_cannot_move_is_an_error(self):
        with mock.patch.object(self.clock, "_next_step", return_value=0.0), \
                self.assertRaisesRegex(RuntimeError, "time stands still at 0 ms"):
            self.clock.advance(10)

    def test_an_unknown_single_shot_is_an_error(self):
        with self.assertRaisesRegex(TypeError, "singleShot"):
            QTimer.singleShot(10, "slot")

    def test_only_one_at_a_time(self):
        with self.assertRaisesRegex(RuntimeError, "installed already"):
            qt_clock.Clock().install()

    def test_afterwards_real_time_is_back(self):
        started = self.animation(40)
        started.start()
        qt_driver.app().processEvents()
        self.clock.uninstall()
        self.assertEqual({f"{getattr(QTimer, n)!r}"[:7] for n in ("start", "stop", "isActive")},
                         {"<method"})
        later, t = self.animation(40), self.timer(40)
        later.start()
        t.start()
        end = time.monotonic() + 20
        while len(self.log) < 3 and time.monotonic() < end:
            real_time(5)
        self.assertEqual(sorted(w for w, _ in self.log), ["end", "end", "timer"])


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class ScenariosTest(unittest.TestCase):
    """The Qt side of real scenarios (without a deviation) against their `expect`."""

    def failed(self, component: str, name: str, stop_s: float = 0) -> list[int]:
        comp = registry.discover()[component]
        path = paths.ROOT / "scenarios" / component / f"{name}.yaml"
        sc = t4.load(path)
        steps = t4.prepare(comp, sc, path.name)
        page = qt_driver.ScenarioPage(comp, sc["fixture"])
        turn = page.clock.turn
        if stop_s:
            page.clock.turn = lambda: (time.sleep(stop_s), turn())
        try:
            seen = {o["step"]: o["state"] for o in t4.run_steps(page, steps)}
        finally:
            page.close()
        return [st.index for st in steps if st.op == "expect" and seen[st.index] != st.arg]

    def test_a_busy_machine_changes_nothing(self):
        """The thread stops for 20 ms at each turn: a wait of 450 ms takes more than 900 ms."""
        for name in (("search", "typing"), ("popup", "hover-delays"), ("transition", "fade-toggle")):
            with self.subTest(name):
                self.assertEqual(self.failed(*name, stop_s=0.02), [])

    def test_a_delay_that_is_too_long_or_missing_still_fails(self):
        start = qt_clock.Clock._start
        for factor in (2, 0.01):
            def wrong(clock, timer, *ms, factor=factor):
                start(clock, timer, *[max(1, round(m * factor)) for m in ms])
            for name in (("search", "typing"), ("popup", "hover-delays")):
                with self.subTest(name, factor=factor), \
                        mock.patch.object(qt_clock.Clock, "_start", wrong):
                    self.assertNotEqual(self.failed(*name), [])


class NoOtherTimeTest(unittest.TestCase):
    """A time that the clock cannot move would make "not yet" true for ever."""

    # Each is out of the reach of tier 4: a menu of Qt (no scenario), the days of a nag's
    # expiration (a parameter), and contrib (no tier 4). ``frames`` has the clock of the animations,
    # which ``Clock`` holds (frames._hold).
    KNOWN = {"button.py": 2, "nag.py": 1, "contrib/download.py": 1, "frames.py": 1}
    OTHER = re.compile(r"\btime\.(?:time|monotonic|perf_counter)|QElapsedTimer|QBasicTimer|"
                       r"QDeadlineTimer|\.startTimer\(|def timerEvent|QTimeLine|QPropertyAnimation|"
                       r"threading\.Timer")

    def test_the_library_has_no_other(self):
        root = paths.ROOT / "fomantic_qt"
        found = {}
        for path in sorted(root.rglob("*.py")):
            n = sum(bool(self.OTHER.search(line)) for line in path.read_text().splitlines())
            if n:
                found[path.relative_to(root).as_posix()] = n
        self.assertEqual(found, self.KNOWN)

    @staticmethod
    def off_stage(text: str) -> list[str]:
        """The animation classes of this source that do not give ``stage(...)`` to Qt as parent."""
        out = []
        for c in ast.walk(ast.parse(text)):
            if isinstance(c, ast.ClassDef) and ANIMATIONS & {name_of(b) for b in c.bases}:
                parents = [name_of(n.args[-1]) if n.args else "" for n in ast.walk(c)
                           if isinstance(n, ast.Call) and name_of(n) == "__init__"]
                if parents != ["stage"]:
                    out.append(c.name)
        return out

    def test_each_animation_class_is_on_the_stage(self):
        """``Clock.animations`` looks below the application, where the stages are: an animation with
        another parent would stand still without a word. ``ScanTest`` in test_animation_teardown.py
        looks at the calls of Qt's own classes, this one at the classes made from them."""
        found = {name for path in (paths.ROOT / "fomantic_qt").rglob("*.py")
                 for name in self.off_stage(path.read_text())}
        # The first never runs. The others take their parent from the call, where ScanTest looks at it.
        self.assertEqual(found, {"_Nothing", "FrameAnimation", "FrameSequence"})
        head = "class A(QVariantAnimation):\n    def __init__(self, w):\n        super().__init__"
        self.assertEqual(self.off_stage(head + "(w)"), ["A"])
        self.assertEqual(self.off_stage(head + "()"), ["A"])
        self.assertEqual(self.off_stage(head + "(stage(w))"), [])


if __name__ == "__main__":
    unittest.main()
