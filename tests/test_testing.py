# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.testing`` (#84): each count for a known interaction, and nothing left behind."""

import ast
import re
import sys
import threading
import time
import unittest

from PySide6.QtCore import QAbstractAnimation, QRect, QVariantAnimation
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from fomantic_qt import testing
from fomantic_qt.testing import FrameClock, WorkCounter
from harness import paths
from tests.qt_cleanup import QtCleanup
from tests.test_alive import run

app = QApplication.instance() or QApplication([])


class Model:
    def refresh(self, rows=1):
        return rows * 2


class Base(QtCleanup):
    def setUp(self):
        self.window = QWidget()
        self.window.setObjectName("window")
        self.label = QLabel("text", self.window)
        self.label.setObjectName("label")
        QVBoxLayout(self.window).addWidget(self.label)
        self.window.resize(200, 100)
        self.shown(self.window)
        self.settle()

    def settle(self):
        for _ in range(3):
            app.processEvents()

    def counted(self, act, methods=None):
        self.settle()
        with WorkCounter(app, methods) as work:
            act()
            self.settle()
        return work


class CountTest(Base):
    def test_a_paint_of_a_part_counts_fewer_pixels_than_one_of_the_whole(self):
        whole = self.counted(self.window.update)
        part = self.counted(lambda: self.window.update(QRect(0, 0, 10, 10)))
        self.assertEqual(whole.counts["paints", "QWidget#window"], 1)
        self.assertEqual(whole.counts["updates", "QWidget#window"], 1)
        self.assertEqual(whole.counts["painted_px", "QWidget#window"], 200 * 100)
        self.assertEqual(part.counts["paints", "QWidget#window"], 1)
        self.assertEqual(part.counts["painted_px", "QWidget#window"], 10 * 10)

    def test_layouts_that_wait_are_one(self):
        def twice():
            self.label.updateGeometry()
            self.label.updateGeometry()
        self.assertEqual(self.counted(twice).total("layouts"), 1)
        self.assertEqual(self.counted(self.label.updateGeometry).total("layouts"), 1)

    def test_a_resize_counts_each_widget_that_gets_a_new_size(self):
        work = self.counted(lambda: self.window.resize(240, 120))
        self.assertEqual(work.total("resizes"), 2)
        self.assertEqual(work.counts["resizes", "QLabel#label"], 1)

    def test_a_new_style_and_a_first_polish_are_polishes(self):
        work = self.counted(lambda: self.label.setStyleSheet("color: red"))
        self.assertEqual(work.counts["polishes", "QLabel#label"], 1)
        fresh = self.track(QWidget())
        with WorkCounter(app) as work:
            fresh.ensurePolished()
        self.assertEqual(work.totals(), {"polishes": 1})

    def test_nothing_happens_and_nothing_counts(self):
        self.assertEqual(self.counted(lambda: None).totals(), {})

    def test_the_calls_of_a_method_and_an_amount(self):
        model = Model()
        plain = self.counted(lambda: (model.refresh(), model.refresh(3)), {"refreshes": [(Model, "refresh")]})
        self.assertEqual(plain.counts["refreshes", "Model.refresh"], 2)
        rows = self.counted(lambda: (model.refresh(), model.refresh(3)),
                            {"rows": [(Model, "refresh", lambda _self, rows=1: rows)]})
        self.assertEqual(rows.total("rows"), 4)

    def test_a_call_of_a_worker_thread_does_not_count(self):
        model, results = Model(), []

        def act():
            thread = threading.Thread(target=lambda: results.append(model.refresh(5)))
            thread.start()
            thread.join()
            model.refresh()
        work = self.counted(act, {"refreshes": [(Model, "refresh")]})
        self.assertEqual(results, [10])                     # the control: the thread did call
        self.assertEqual(work.total("refreshes"), 1)

    def test_the_message_names_the_biggest_first(self):
        work = WorkCounter(app)
        work.counts.update({("paints", "A"): 1, ("paints", "C"): 3, ("paints", "B"): 3, ("paints", "D"): 0})
        self.assertEqual(work.biggest("paints", 2), [("B", 3), ("C", 3)])
        self.assertEqual(work.message("paints"), "7 paints, most from B (3), C (3), A (1)")

    def test_two_counters_one_after_the_other_do_not_mix(self):
        methods = {"texts": [(QLabel, "setText")]}
        first = self.counted(lambda: self.label.setText("one"), methods)
        kept = dict(first.counts)
        second = self.counted(lambda: (self.label.setText("two"), self.window.resize(240, 120)), methods)
        self.assertEqual(dict(first.counts), kept)
        self.assertEqual(first.total("texts"), 1)
        self.assertEqual(first.total("resizes"), 0)
        self.assertEqual(second.total("texts"), 1)
        self.assertEqual(second.total("resizes"), 2)


class LeftBehindTest(Base):
    METHODS = {"texts": [(QLabel, "setText")], "refreshes": [(Model, "refresh")]}

    def check(self, fail: bool):
        originals = QLabel.setText, Model.refresh
        model = Model()
        work = WorkCounter(app, self.METHODS)
        try:
            with work:
                self.assertIsNot(QLabel.setText, originals[0])         # the control: it was patched
                self.label.setText("inside")
                self.settle()
                if fail:
                    raise KeyError("inside the block")
        except KeyError:
            self.assertTrue(fail)
        self.assertEqual((QLabel.setText, Model.refresh), originals)
        kept = dict(work.counts)
        self.assertEqual(work.total("texts"), 1)
        self.label.setText("after")
        model.refresh()
        self.window.update()
        self.window.resize(260, 140)
        self.settle()
        self.assertEqual(dict(work.counts), kept)

    def test_nothing_is_left_after_the_block(self):
        self.check(fail=False)

    def test_nothing_is_left_after_an_exception(self):
        self.check(fail=True)

    def test_a_wrong_method_name_leaves_no_patch(self):
        original = QLabel.setText
        with self.assertRaises(AttributeError):
            with WorkCounter(app, {"texts": [(QLabel, "setText"), (QLabel, "noSuchMethod")]}):
                pass
        self.assertIs(QLabel.setText, original)


class FrameClockTest(Base):
    def frames(self, ms: int, delay: float = 0.0):
        """The frames and the values of an animation of 200 ms; ``delay`` makes each frame slow."""
        animation, values = QVariantAnimation(), []
        animation.setStartValue(0)
        animation.setEndValue(200)
        animation.setDuration(ms)
        animation.valueChanged.connect(lambda value: (values.append(value), time.sleep(delay)))
        with FrameClock(app) as clock:
            animation.start()
            self.assertEqual(animation.state(), QAbstractAnimation.State.Running)
            time.sleep(delay)
            count = clock.run()
        self.assertEqual(animation.state(), QAbstractAnimation.State.Stopped)
        return count, values, clock.now_ms

    def test_two_runs_give_the_same_frames_also_when_one_is_slow(self):
        fast, slow = self.frames(200), self.frames(200, delay=0.04)
        self.assertEqual(fast, slow)
        self.assertEqual((fast[0], fast[2]), (13, 13 * 16))
        self.assertEqual(fast[1][-2:], [192, 200])

    def test_it_stands_still_without_a_frame(self):
        animation = QVariantAnimation()
        animation.setStartValue(0)
        animation.setEndValue(1)
        animation.setDuration(20)
        with FrameClock(app) as clock:
            animation.start()
            time.sleep(0.06)
            clock.settle()
            self.assertEqual(animation.currentTime(), 0)
            clock.frame(5)
            self.assertEqual(animation.currentTime(), 5)
            clock.run()

    def test_an_endless_animation_does_not_hold_run(self):
        animation = QVariantAnimation()
        animation.setStartValue(0)
        animation.setEndValue(1)
        animation.setDuration(100)
        animation.setLoopCount(-1)
        with FrameClock(app) as clock:
            animation.start()
            self.assertEqual(clock.run(), 0)
            animation.stop()

    def test_an_animation_longer_than_the_limit_fails(self):
        animation = QVariantAnimation()
        animation.setStartValue(0)
        animation.setEndValue(1)
        animation.setDuration(1000)
        with FrameClock(app) as clock:
            animation.start()
            with self.assertRaisesRegex(AssertionError, "within 3 frames"):
                clock.run(limit=3)
            animation.stop()

    def test_the_methods_of_qt_come_back(self):
        def methods():
            return [getattr(cls, name) for cls in (QAbstractAnimation, QVariantAnimation)
                    for name in ("start", "state")]
        original = methods()
        with self.assertRaises(KeyError):
            with FrameClock(app):
                self.assertNotEqual(methods(), original)        # the control
                raise KeyError("inside the block")
        self.assertEqual(methods(), original)


class ModuleTest(unittest.TestCase):
    def test_the_package_does_not_load_it(self):
        done = run("import sys\nimport fomantic_qt\n"
                   "print('fomantic_qt' in sys.modules, 'fomantic_qt.testing' in sys.modules)\n"
                   "import fomantic_qt.testing\nprint('fomantic_qt.testing' in sys.modules)\n")
        self.assertEqual((done.returncode, done.stdout.split()), (0, ["True", "False", "True"]),
                         done.stderr[-2000:])

    def test_it_imports_only_pyside_and_the_standard_library(self):
        tree = ast.parse((paths.ROOT / "fomantic_qt" / "testing.py").read_text(encoding="utf-8"))
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0, "a relative import is one of this package")
                found.add(node.module.split(".")[0])
        self.assertIn("PySide6", found)                     # the control: the imports are read
        self.assertEqual(found - {"PySide6"} - set(sys.stdlib_module_names), set())

    def test_its_public_names(self):
        self.assertEqual(testing.__all__, ["FrameClock", "WorkCounter"])


class DocumentationTest(unittest.TestCase):
    def test_the_example_runs_and_prints_what_the_page_says(self):
        page = (paths.ROOT / "docs" / "testing.md").read_text(encoding="utf-8")
        example = re.search(r"```python\n(.*?)```", page, re.DOTALL).group(1)
        output = re.search(r"```text\n(.*?)```", page, re.DOTALL).group(1)
        done = run(example)
        self.assertEqual((done.returncode, done.stdout), (0, output), done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
