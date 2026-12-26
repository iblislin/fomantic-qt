# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A component goes with its last reference (#77): see ``tests/last_reference.py``. And because it does, a
part that asks for its own removal in its signal must live until Qt is through with the event
(``TakenAwayTest``): a switch or an editor in a row of a table, whose slot fills the table again."""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = pathlib.Path(__file__).with_name("last_reference.py")
ENV = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "MALLOC_PERTURB_": "165"}

# What a reference cycle still keeps, and why.
KEPT = {
    "popup, alone": "Popup refers to its target, and here the target is the window itself",
    "popup on click, alone": "as above, and the target refers to its popup",
    "state, alone": "State.button is public, and an application can hold only the State",
    "state, in a window": "as above: the wrapper of the button stays, the window goes",
    "transition, alone": "an application can hold only the Transition of a widget",
    "transition, in a window": "as above",
}


class LastReferenceTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        def part(i: int):
            return subprocess.run([sys.executable, str(SCRIPT), "part", str(i), "6"], env=ENV, capture_output=True,
                                  text=True, timeout=600)
        with ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
            done = list(pool.map(part, range(6)))
        for one in done:
            if one.returncode:
                raise AssertionError(f"exit status {one.returncode}: {one.stderr[-3000:]}")
        cls.errors = [line for one in done for line in one.stderr.splitlines() if "Error" in line]
        found = [json.loads(one.stdout.splitlines()[-1]) for one in done]
        cls.found = {"scenes": sum(f["scenes"] for f in found),
                     **{kind: [n for f in found for n in f[kind]] for kind in ("stay", "leak")}}

    def of(self, kind: str) -> tuple[set[str], set[str]]:
        """(the components, the controls)."""
        names = set(self.found[kind])
        controls = {n for n in names if n.startswith("control")}
        return names - controls, controls

    def test_a_component_goes_with_its_last_reference(self):
        self.assertGreater(self.found["scenes"], 120)
        stay, controls = self.of("stay")
        self.assertEqual(controls, {f"control: a {what}, {way}" for what in ("cycle", "leak")
                                    for way in ("alone", "in a window")})
        self.assertEqual(stay, set(KEPT))

    def test_no_component_leaks(self):
        leaks, controls = self.of("leak")
        self.assertEqual(controls, {"control: a leak, alone", "control: a leak, in a window"})
        self.assertEqual(leaks, set())

    def test_nothing_raises_while_it_goes(self):
        self.assertEqual(self.errors, [])


TAKE = """
import gc, os, sys, weakref
sys.path.insert(0, ROOT)
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QVBoxLayout, QWidget
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.form import FormField
from fomantic_qt.message import Message
from fomantic_qt.modal import Modal
from fomantic_qt.popup import Popup
from fomantic_qt.segment import Segment
from fomantic_qt.table import Table
app = QApplication([])
place, kind, way = sys.argv[1:4]
asks = sys.argv[4:] == ["asks"]
window = QWidget()
window.resize(500, 400)
box = QVBoxLayout(window)

def part(take):
    if kind == "switch":
        made = Checkbox("x", "toggle")
        made.toggled.connect(take)
    elif kind == "editor":
        made = QLineEdit()
        made.textEdited.connect(take)
    else:
        made = QPushButton("x")
        made.clicked.connect(take)
    parts.append(weakref.ref(made))
    return made

parts, taken = [], []
wait = 1
if place == "table":                    # each row has a switch; a click on one fills the table again
    def rows(n):
        return [(str(i), part(take)) for i in range(n)]
    def take(*_):
        taken.append(1)
        table.set_headers(("word", "on"), rows=rows(len(taken) % 3 + 1))
    table = Table(("word", "on"), rows(3))
    box.addWidget(table)
    put = None
elif place == "message":
    host = Message("A header", "a text")
    box.addWidget(host)
    put = lambda made: host.set_content(made)
    away = lambda: host.set_content(None)
elif place == "form field":
    host = FormField("Name")
    box.addWidget(host)
    put = lambda made: host.add_label_widget(made)
    away = lambda: host.remove_label_widget(host.label_widgets()[0])
elif place == "segment":
    host = Segment(variant="placeholder")
    box.addWidget(host)
    put = lambda made: host.add_content(made)
    away = host.clear
elif place == "modal":
    host = Modal(window, "A title", "a text")
    host.show_modal()
    wait = 900
    put = lambda made: host.set_content(made)
    away = lambda: host.set_content(None)
elif place == "popup":
    target = QPushButton("target")
    box.addWidget(target)
    host = Popup(target, "Tip", on="click")
    def put(made):
        host.set_widget(made)
        host.show_popup()
        while host.phase() != "shown":      # (a fixed time is too short on a busy computer)
            QTest.qWait(10)
    away = lambda: host.set_widget(None)
else:                                   # without a hold: the control, and "deleteLater"
    put = lambda made: box.addWidget(made)
    def away():
        made = parts[-1]()      # (not box.itemAt(): PySide keeps the item, which goes with the widget)
        made.hide()
        made.setParent(None)
        if place == "deleteLater":
            made.deleteLater()
if put is not None:
    def take(*_):
        taken.append(1)
        away()
        if asks:                        # as a dialog does it, after the part has gone
            loop = QEventLoop()
            QTimer.singleShot(5, loop.quit)
            loop.exec()

def work():
    window.show()
    window.activateWindow()
    QTest.qWait(wait)
    gc.collect()
    gc.disable()
    for i in range(3 if place == "popup" else 10):
        if put is not None:
            put(part(take))
        QTest.qWait(2)
        made = parts[-1]()
        if way == "key":
            made.setFocus()
            handle, made = made.window().windowHandle(), None
            QTest.keyClick(handle, Qt.Key.Key_A if kind == "editor" else Qt.Key.Key_Space)
        else:
            at = made.mapTo(made.window(), made.rect().center())
            handle, made = made.window().windowHandle(), None
            QTest.mouseClick(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        QTest.qWait(2)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert len(taken) == i + 1, ("not taken", i, len(taken))
    if asks:                            # (what goes after the event of the program's own loop)
        return QTimer.singleShot(0, end)
    end()

def end():
    alive = sum(ref() is not None for ref in parts)
    expected = len(taken) % 3 + 1 if place == "table" else 0
    print("done" if alive == expected else f"still there: {alive}", flush=True)
    os._exit(0)

if asks:            # (in the loop of a program: without it, the loop of the slot is the outermost one)
    QTimer.singleShot(0, work)
    app.exec()
else:
    work()
"""


class TakenAwayTest(unittest.TestCase):
    maxDiff = None
    # (the table and Segment.clear() delete the part; the others give it back to the application)
    PLACES = ("table", "message", "form field", "segment", "modal", "popup", "deleteLater")

    def take(self, *job: str) -> tuple[int, list[str], str]:
        done = subprocess.run([sys.executable, "-c", f"ROOT = {str(ROOT)!r}\n{TAKE}", *job], env=ENV,
                              capture_output=True, text=True, timeout=120)
        return done.returncode, done.stdout.split(), "\n".join(
            line for line in done.stderr.splitlines() if "propagateSizeHints" not in line)[-1500:]

    def test_a_part_can_ask_for_its_own_removal_in_its_signal(self):
        jobs = [(place, kind, way) for place in self.PLACES
                for kind, way in (("switch", "pointer"), ("switch", "key"), ("button", "pointer"),
                                  ("button", "key"), ("editor", "key"))]
        jobs += [(*job, "asks") for job in jobs if job[0] != "table"]
        with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
            found = dict(zip(jobs, pool.map(lambda job: self.take(*job), jobs)))
        self.assertEqual({job: got for job, got in found.items() if got != (0, ["done"], "")}, {})

    def test_the_control_without_a_hold_breaks(self):
        """An editor of Qt. (A switch does not break: ``self`` in the frame of its handler keeps it.)"""
        status, _, errors = self.take("control", "editor", "key")
        self.assertLess(status, 0, errors)


if __name__ == "__main__":
    unittest.main()
