# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt._alive: a widget that is destroyed while it is shown and has the focus (#60).

Each scene runs in a process of its own: one of the faults is a segmentation fault, and PySide
prints an exception that leaves an override instead of raising it."""

import os
import subprocess
import sys
import textwrap
import unittest

from fomantic_qt._alive import while_alive
from harness import paths

COMMON = """
import gc, sys
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QLineEdit, QVBoxLayout, QWidget)
import shiboken6
app = QApplication([])
gc.disable()                # the scene says when the collector runs
"""

DESTROY = COMMON + """
from fomantic_qt.accordion import Accordion
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.form import FormField
from fomantic_qt.input import Input
from fomantic_qt.loader import Loader
from fomantic_qt.number_input import NumberInput
from fomantic_qt.placeholder import Placeholder, line
from fomantic_qt.progress import Progress
from fomantic_qt.search import Search
from fomantic_qt.slider import Slider
from fomantic_qt.button import Button, LabeledButton
from fomantic_qt.table import Block, RowSpec, Span, Table

def loader():
    host = QWidget()
    host.kept = Loader(host)
    return host

MAKERS = {
    "input": Input, "number": lambda: NumberInput(0, 100, 1), "search": lambda: Search([]),
    "field": lambda: FormField("Name"), "wrapped": lambda: FormField("Name", control=Input()),
    "dropdown": lambda: Dropdown(["a", "b"]),
    "search dropdown": lambda: Dropdown(["a", "b"], search=True),
    "checkbox": lambda: Checkbox("x"), "slider": Slider, "loader": loader,
    "progress": lambda: Progress(40, active=True), "placeholder": lambda: Placeholder([line()]),
    "accordion": lambda: Accordion([("a", "b")], focusable_titles=True),
    "button": lambda: Button("x"), "labeled button": lambda: LabeledButton("x", "1"),
    "toggle field": lambda: FormField(None, width=None, control=Checkbox("x", "toggle")),
    "table": lambda: Table(("a", "b"), ((Button("x"), Block(Input())),), width=None),
    "table group": lambda: Table(("a", "b"), (
        RowSpec((Span("t", 2),), collapsible=True, expanded=True), RowSpec((Button("x"), "y")))),
}

def flush():
    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

def scene(make):
    w = make()                              # (older than its window: collected before it)
    window = QWidget()
    QVBoxLayout(window).addWidget(w)
    window.show()
    window.activateWindow()
    app.processEvents()
    editors = w.findChildren(QLineEdit)
    (editors[0] if editors else w).setFocus()
    app.processEvents()
    return w, window

for name, make in MAKERS.items():
    w, window = scene(make)
    print("focus", name, w.isAncestorOf(app.focusWidget() or window) or w is app.focusWidget())
    if how == "collected":
        window.me, window.child = window, w
        del w, window
        print("collected", name, gc.collect() > 0)
    elif how == "window":
        window.deleteLater()
    elif how == "widget":
        w.deleteLater()
    elif how == "editor":
        editors = w.findChildren(QLineEdit)
        if editors:
            shiboken6.delete(editors[0])
        del editors
        shiboken6.delete(window)            # (before a paint: a field cannot live without it)
    flush()
    w = window = None
    gc.collect()
print("END")
"""

INSIDE = COMMON + """
from fomantic_qt.form import FormField
from fomantic_qt.input import Input
from fomantic_qt.search import Search

class Window(QWidget):
    pass

armed = [False]

def collecting(cls, name):
    original = getattr(cls, name)
    def handler(self, *args):
        if armed[0]:
            armed[0] = False
            gc.collect()
            print("alive after the collection", shiboken6.isValid(self), flush=True)
        return original(self, *args)
    setattr(cls, name, handler)

collecting(Input, "_restyle")
collecting(FormField, "_restyle")
collecting(Search, "_prompt_focus")

def show(make):
    window = Window()
    window.me = window                      # only this cycle refers to the window
    w = make()
    w.setParent(window)
    window.show()
    window.activateWindow()
    app.processEvents()
    w.findChildren(QLineEdit)[0].setFocus()
    app.processEvents()

def activate():
    for t in app.topLevelWidgets():
        if isinstance(t, Window):
            t.activateWindow()

for make in (Input, lambda: FormField("Name"), lambda: Search([])):
    show(make)
    other = QWidget()
    other.show()
    other.activateWindow()
    app.processEvents()
    activate()
    armed[0] = True
    app.processEvents()                     # the focus comes back: the handler runs
    print("handler ran", not armed[0], flush=True)
    armed[0] = False
    gc.collect()
print("END")
"""


def run(code: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(paths.ROOT)}
    code = "import resource\nresource.setrlimit(resource.RLIMIT_CORE, (0, 0))\n" + code
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], env=env, timeout=120,
                          capture_output=True, text=True)


class DestroyedTest(unittest.TestCase):
    def test_no_event_of_a_destroyed_widget_raises(self):
        for how in ("collected", "window", "widget", "editor"):
            with self.subTest(how):
                done = run(f"how = {how!r}\n" + DESTROY)
                self.assertEqual((done.returncode, done.stdout.split()[-1:]), (0, ["END"]),
                                 done.stderr[-2000:])
                self.assertNotIn("Error", done.stderr)
                # the control: the fields had the focus, and the collector destroyed something
                for name in ("input", "number", "search", "field", "wrapped", "search dropdown"):
                    self.assertIn(f"focus {name} True", done.stdout)
                if how == "collected":
                    self.assertEqual(done.stdout.count("collected"), 18)
                    self.assertNotIn("False", done.stdout.replace("focus loader False", "")
                                     .replace("focus progress False", "")
                                     .replace("focus placeholder False", ""))

    def test_a_window_is_not_collected_inside_the_focus_handler_of_its_field(self):
        done = run(INSIDE)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr[-2000:])
        self.assertEqual(done.stdout.count("handler ran True"), 3, done.stdout)
        self.assertEqual(done.stdout.count("alive after the collection True"), 3, done.stdout)


class GuardTest(unittest.TestCase):
    def test_a_handler_of_a_living_object_still_raises(self):
        class Filter:
            @while_alive
            def eventFilter(self, obj, event):
                return self.missing

            @while_alive
            def hideEvent(self, event):
                return self.missing

        f = Filter()
        self.assertIs(f.eventFilter(None, None), False)     # no attribute at all: collected
        self.assertIsNone(f.hideEvent(None))
        f.present = 1
        with self.assertRaises(AttributeError):
            f.eventFilter(None, None)
        with self.assertRaises(AttributeError):
            f.hideEvent(None)


if __name__ == "__main__":
    unittest.main()
