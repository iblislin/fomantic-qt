# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""An application drops its last reference to a window inside a signal of a component in it (#79).

Without a hold, Qt goes on with a deleted widget (a segmentation fault), or a handler reads a deleted
``self`` (an exception that goes back into Qt). ``SignalTest`` does it in each signal of each component,
one process for each (``tests/dropping.py``). ``ScanTest`` reads the source: a handler that can send a
signal holds its window.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import json
import os
import pathlib
import pkgutil
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

import fomantic_qt

ROOT = pathlib.Path(fomantic_qt.__file__).parent
SCRIPT = pathlib.Path(__file__).with_name("dropping.py")
ENV = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "MALLOC_PERTURB_": "165"}

# (component, signal): why no event of tests/dropping.py makes it come. Where a reason names a component,
# the signal comes in that one.
NOT_RUN = {
    ("calendar", "CalendarField.changed"): "no room for the popup: calendar open",
    ("download", "Button.clicked"): "the first button is Retry, which is hidden: download failed",
    ("download", "Button.pressed"): "as above",
    ("download", "Button.released"): "as above",
    ("download", "DownloadRow.retryRequested"): "download failed",
    ("download failed", "DownloadRow.cancelRequested"): "download",
    ("file path", "QLineEdit.textEdited"): "its line is read only",
    ("flyout", "Flyout.closeRequested"): "it has no cross: flyout open",
    ("form", "Form.failed"): "it has no rules: form with rules",
    ("form", "QLineEdit.returnPressed"): "the form takes the key",
    ("form with rules", "FormField.prompt_gone"): "form",
    ("form with rules", "QLineEdit.returnPressed"): "the form takes the key",
    ("labeled button", "Label.deleteClicked"): "its label has no cross: label",
    ("menu", "Menu.activeChanged"): "nobody selects in it: menu to select",
    ("message", "Message.linkActivated"): "message with a link",
    ("message with a link", "Message.closed"): "message",
    ("modal", "Modal.linkActivated"): "modal with a link",
    ("modal open", "Modal.linkActivated"): "modal with a link",
    ("nag", "Nag.dismissed"): "it goes without the user: nag open",
    ("nag open", "Nag.shown"): "nag",
    ("popup", "Popup.phaseChanged"): "no room for it: popup on click",
    ("search", "Search.selected"): "search with results",
    ("search dropdown", "QLineEdit.returnPressed"): "the dropdown takes the key",
    ("toast", "Toast.actionTriggered"): "toast with an action",
}
# The same for a component that is the window itself.
NOT_ALONE = {
    ("flyout open", "Flyout.closeRequested"): "the cross is not on a point of the pointer",
    ("label", "Label.deleteClicked"): "as above",
    ("modal", "Button.clicked"): "the first event closes it: modal open",
    ("modal", "Button.pressed"): "as above",
    ("modal", "Button.released"): "as above",
    ("number input", "QLineEdit.editingFinished"): "the focus has no other widget to go to",
    ("popup on click", "Popup.phaseChanged"): "no room for it",
    ("search dropdown", "Dropdown.changed"): "no room for the menu under it",
    ("search dropdown", "QLineEdit.editingFinished"): "the focus has no other widget to go to",
}
KEPT = ("popup on click", "state", "transition")      # as a window of its own a cycle keeps it: test_last_reference.py


def run(job: tuple[str, ...]) -> tuple[int, str, list[str]]:
    """(exit status, the last word, the errors that went back into Qt)."""
    done = subprocess.run([sys.executable, str(SCRIPT), *job], env=ENV, capture_output=True, text=True,
                          timeout=300)
    errors = [line for line in done.stderr.splitlines() if "Error" in line]
    return done.returncode, (done.stdout.split() or [""])[-1], errors


class SignalTest(unittest.TestCase):
    maxDiff = None

    def test_a_window_that_is_dropped_in_a_signal_lives_until_qt_is_through_with_the_event(self):
        listed = subprocess.run([sys.executable, str(SCRIPT), "list"], env=ENV, capture_output=True, text=True,
                                check=True)
        table = json.loads(listed.stdout.splitlines()[-1])
        jobs = [(name, signal) for name, signals in table.items() for signal in signals]
        self.assertGreater(len(jobs), 200)
        self.assertEqual(set(NOT_RUN) - set(jobs), set(), "no such signal any more")
        jobs = [job for job in jobs if job not in NOT_RUN]
        jobs += [(*job, "alone") for job in jobs if job not in NOT_ALONE]
        jobs +=[(name, signal, "keys") for name, signals in table.items() for signal in signals]
        with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
            found = dict(zip(jobs, pool.map(run, jobs)))
        def fine(job, got) -> bool:
            if job[-1] == "keys" and got == (3, "NEVER", []):       # (many signals have no key)
                return True
            return got == (0, "STAYS" if job[-1] == "alone" and job[0] in KEPT else "GONE", [])
        bad = {job: got for job, got in found.items() if not fine(job, got)}
        self.assertEqual(bad, {})
        by_key = [job for job, got in found.items() if job[-1] == "keys" and got[0] == 0]
        self.assertGreater(len(by_key), 60, by_key)

    def test_the_controls_break(self):
        for job, crash in ((("control editor", "QLineEdit.textEdited"), True),
                           (("control handler", "NoHold.clicked"), False)):
            with self.subTest(job):
                status, _, errors = run(job)
                self.assertTrue(status < 0 if crash else errors, (status, errors))


# -- the source -----------------------------------------------------------------------------------

EVENTS = {"mousePressEvent", "mouseMoveEvent", "mouseReleaseEvent", "mouseDoubleClickEvent", "wheelEvent",
          "keyPressEvent", "keyReleaseEvent", "enterEvent", "leaveEvent", "focusInEvent", "focusOutEvent",
          "closeEvent"}
FILTERS = {"eventFilter", "act"}
# Functions of Qt that send a signal: Qt's buttons and spin boxes.
SENDS = {"click", "setChecked", "setCheckState", "nextCheckState", "stepUp", "stepDown"}


def called(node: ast.Call) -> str:
    """The name of the function; "" for one of ``super()``, which its own class answers for, and for one
    of ``self._edit``, an editor of Qt (its ``clear`` is not that of ``Dropdown``)."""
    f = node.func
    if isinstance(f, ast.Attribute):
        above = isinstance(f.value, ast.Call) and getattr(f.value.func, "id", "") == "super"
        return "" if above or getattr(f.value, "attr", "") == "_edit" else f.attr
    return getattr(f, "id", "")


def unheld(text: str) -> list[str]:
    """``Class.handler`` of each handler that can send a signal and does not hold its window. A call is
    followed by its name to each function of that name in the file."""
    tree = ast.parse(text)
    functions: dict[str, list] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            functions.setdefault(n.name, []).append(n)

    def sends(function, seen: set) -> bool:
        names = [called(n) for n in ast.walk(function) if isinstance(n, ast.Call)]
        if "let_go_later" in names:
            return False
        if "emit" in names or SENDS & set(names):
            return True
        new = [f for name in names for f in functions.get(name, ()) if id(f) not in seen]
        seen.update(map(id, new))
        return any(sends(f, seen) for f in new)

    out = []
    for c in ast.walk(tree):
        if not isinstance(c, ast.ClassDef):
            continue
        held = any(getattr(b, "id", "") in ("HoldsWindow", "LineEditor") for b in c.bases)
        for f in c.body:
            if isinstance(f, ast.FunctionDef) and f.name in EVENTS | FILTERS:
                marked = f.name in EVENTS and any(getattr(d, "id", "") == "holds_window" for d in f.decorator_list)
                if not (held or marked) and sends(f, {id(f)}):
                    out.append(f"{c.name}.{f.name}")
    return sorted(out)


class ScanTest(unittest.TestCase):
    maxDiff = None

    def test_each_handler_that_can_send_a_signal_holds_its_window(self):
        files = sorted(ROOT.rglob("*.py"))
        self.assertGreater(len(files), 50)
        found = {str(f.relative_to(ROOT)): unheld(f.read_text(encoding="utf-8")) for f in files}
        self.assertEqual({k: v for k, v in found.items() if v}, {})

    def test_the_scan_sees_the_handlers_without_a_hold(self):
        for body in ("def mouseReleaseEvent(self, event): self.clicked.emit()",
                     "def keyPressEvent(self, event): self._a()\n def _a(self): self._b()\n def _b(self): self.x.emit()",
                     "def keyPressEvent(self, event): self.click()",
                     "def eventFilter(self, obj, event): self.clicked.emit()",
                     "@holds_window\n def eventFilter(self, obj, event): self.clicked.emit()"):
            self.assertEqual(len(unheld(f"class A(QWidget):\n {body}")), 1, body)
        for body in ("@holds_window\n def mouseReleaseEvent(self, event): self.clicked.emit()",
                     "def eventFilter(self, obj, event):\n  let_go_later(self)\n  self.clicked.emit()",
                     "def mouseMoveEvent(self, event): self.update()"):
            self.assertEqual(unheld(f"class A(QWidget):\n {body}"), [], body)

    def test_no_handler_holds_twice(self):
        """A held handler that calls the held one of its base class would do the work two times."""
        classes = set()
        for info in pkgutil.walk_packages(fomantic_qt.__path__, "fomantic_qt."):
            module = importlib.import_module(info.name)
            classes |= {c for c in vars(module).values() if inspect.isclass(c) and c.__module__ == info.name}

        def held(function) -> bool:
            return getattr(getattr(function, "__code__", None), "co_name", "") == "holding"
        handlers = [(c, name) for c in classes for name in EVENTS if held(vars(c).get(name))]
        self.assertGreater(len(handlers), 40)
        twice = [f"{c.__name__}.{name}" for c, name in handlers
                 if f"super().{name}" in inspect.getsource(vars(c)[name])
                 and any(held(vars(b).get(name)) for b in c.__mro__[1:])]
        self.assertEqual(twice, [])


if __name__ == "__main__":
    unittest.main()
