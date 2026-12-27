# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""An application drops its last reference to a window inside a signal of a component in it (#79).

Without a hold, Qt goes on with a deleted widget (a segmentation fault), or a handler reads a deleted
``self`` (an exception that goes back into Qt). ``SignalTest`` does it in each signal of each component
(``tests/dropping.py``): all signals of a component in one process, and when that one fails, each signal in
a process of its own, so that the message names the signal. ``ScanTest`` reads the source: a handler that
can send a signal holds its window.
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


def run(*job: str) -> tuple[int, str, list[str]]:
    """(exit status, the output, the errors that went back into Qt)."""
    done = subprocess.run([sys.executable, str(SCRIPT), *job], env=ENV, capture_output=True, text=True,
                          timeout=300)
    errors = [line for line in done.stderr.splitlines() if "Error" in line]
    return done.returncode, done.stdout.strip(), errors


def expected(name: str, way: str) -> tuple[str, ...]:
    """The words of tests/dropping.py that are right (many signals have no key)."""
    word = "STAYS" if way == "alone" and name in KEPT else "GONE"
    return (word, "NEVER") if way == "keys" else (word,)


def examine(task: tuple[str, str, list[str]]) -> tuple[dict, int]:
    """({(component, way, signal): what is wrong}, how many signals came)."""
    name, way, signals = task
    right = expected(name, way)
    words, asked = {}, signals
    for _ in range(12):
        status, said, errors = run(name, "each", way, *asked)
        now = dict(line.rsplit(" ", 1) for line in said.splitlines() if " " in line)
        words.update(now)
        # Again only when all that is wrong is a signal that did not come: on a computer with too much
        # work, a click beside a modal closes it before one comes on its button. And only for the signals
        # that did not come: the others came with the right word.
        if status or errors or list(now) != asked or {w for w in now.values() if w not in right} != {"NEVER"}:
            break
        asked = [signal for signal in asked if now[signal] == "NEVER"]
    if (status, errors, list(words)) == (0, [], signals) and all(w in right for w in words.values()):
        return {}, sum(w != "NEVER" for w in words.values())
    bad = {}
    for signal in signals:          # which one: each in a process of its own
        got = run(name, signal, *([way] if way else []))
        if got not in [(3 if word == "NEVER" else 0, word, []) for word in right]:
            bad[name, way, signal] = got
    return bad or {(name, way, "all in one process, but no signal alone"): (status, said, errors)}, 0


class SignalTest(unittest.TestCase):
    maxDiff = None

    def test_a_window_that_is_dropped_in_a_signal_lives_until_qt_is_through_with_the_event(self):
        listed = subprocess.run([sys.executable, str(SCRIPT), "list"], env=ENV, capture_output=True, text=True,
                                check=True)
        table = json.loads(listed.stdout.splitlines()[-1])
        jobs = [(name, signal) for name, signals in table.items() for signal in signals]
        self.assertGreater(len(jobs), 200)
        self.assertEqual(set(NOT_RUN) - set(jobs), set(), "no such signal any more")
        # (asks: the slot runs an event loop first, as a dialog does. What ends in that loop is no hold.)
        left_out = {"": NOT_RUN, "asks": NOT_RUN, "alone": {**NOT_RUN, **NOT_ALONE}, "keys": {}}
        tasks = [(name, way, [s for s in signals if (name, s) not in left_out[way]])
                 for name, signals in table.items() for way in left_out]
        tasks = sorted((task for task in tasks if task[2]), key=lambda task: -len(task[2]))   # (the long ones first)
        with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
            found = list(pool.map(examine, tasks))
        self.assertEqual({job: got for bad, _ in found for job, got in bad.items()}, {})
        came = {way: sum(n for (_, w, _), (_, n) in zip(tasks, found) if w == way) for way in left_out}
        self.assertEqual((came[""], came["asks"]), (len(jobs) - len(NOT_RUN),) * 2)
        self.assertGreater(came["keys"], 60, came)

    def test_a_window_that_is_dropped_when_a_message_is_closed(self):
        """``closeClicked``, and ``clicked`` after it, by each way to close a message (#103): the pointer, Enter,
        Space and a screen reader. The program can drop the window in the first of the two."""
        jobs = [("message with a link", signal, way) for signal in ("Message.closeClicked", "Message.clicked")
                for way in ("", "alone", "asks", "keys", "space", "reader")]
        with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
            got = dict(zip(jobs, pool.map(lambda job: run(*filter(None, job)), jobs)))
        self.assertEqual({job: word for job, word in got.items() if word != (0, "GONE", [])}, {})

    def test_the_controls_break(self):
        """And the signal has its name, although all of them ran in one process first."""
        for name, signals, wanted, crash in (
                ("control editor", ["QLineEdit.selectionChanged", "QLineEdit.textEdited"], "QLineEdit.textEdited", True),
                ("control handler", ["NoHold.clicked"], "NoHold.clicked", False)):
            with self.subTest(name):
                bad, _ = examine((name, "", signals))
                self.assertIn((name, "", wanted), bad)
                status, _, errors = bad[name, "", wanted]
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
        if "let_go_after_event" in names:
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
                     "def eventFilter(self, obj, event):\n  let_go_later(self)\n  self.clicked.emit()",
                     "@holds_window\n def eventFilter(self, obj, event): self.clicked.emit()"):
            self.assertEqual(len(unheld(f"class A(QWidget):\n {body}")), 1, body)
        for body in ("@holds_window\n def mouseReleaseEvent(self, event): self.clicked.emit()",
                     "def eventFilter(self, obj, event):\n  let_go_after_event(self)\n  self.clicked.emit()",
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
