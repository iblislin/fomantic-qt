# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Qt handles the events of an editor while Python's other threads run (#79).

For a copy, a paste and the context menu Qt can wait for the window that owns the clipboard. When a Python
thread of the same process serves that window, or a keyboard hook, it needs the GIL to answer. PySide keeps
the GIL while Python calls a function of Qt with ``super()``, so a Python handler round the one of Qt stops
both. Here Qt is held inside the event for a moment, by C++ alone, and another thread counts its turns.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import re
import threading
import time
import unittest

from PySide6.QtCore import SIGNAL, SLOT, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox, QDialog, QLabel,
                               QLineEdit, QPlainTextEdit, QTextEdit)

import fomantic_qt
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.form import FormField
from fomantic_qt.input import Input
from fomantic_qt.number_input import NumberInput
from fomantic_qt.search import Search

APP = QApplication.instance() or QApplication([])
INSIDE_MS = 300         # how long Qt is held inside the event
TURN_S = 0.005
FREE = 6                # turns: about 60 when the GIL is free, 1 when it is not

CTRL, NONE = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.NoModifier
COPY, CUT, PASTE, TYPE = ((Qt.Key.Key_C, CTRL, "\x03"), (Qt.Key.Key_X, CTRL, "\x18"), (Qt.Key.Key_V, CTRL, "\x16"),
                          (Qt.Key.Key_1, NONE, "1"))


class Raw(QLineEdit):
    """The control: a Python handler round the one of Qt."""

    def event(self, event) -> bool:
        return super().event(event)


def number() -> tuple:
    made = NumberInput(0, 100, 1, value=5)
    return made, made.field.lineEdit(), made.field


def hosted(make):
    def build() -> tuple:
        made = make()
        line = made.findChild(QLineEdit)
        return made, line, line
    return build


# (the widget to keep, the line of text, the widget that gets the keys)
EDITORS = {
    "input": hosted(Input),
    "dropdown": hosted(lambda: Dropdown(["apple", "pear"], search=True)),
    "search": hosted(lambda: Search([{"title": "apple"}])),
    "form field": hosted(lambda: FormField("Name")),
    "number input": number,
}


def plain(cls):
    def build() -> tuple:
        made = cls()
        return made, made, made
    return build


def turns_during(build, key) -> tuple[int, float]:
    """(turns of another thread, seconds) while the key is handled. A signal of the event opens the loop of a
    dialog, which a timer ends. They are connected by name, so that no Python is in it."""
    keep, line, target = build()
    line.setText("5")
    line.selectAll()
    APP.clipboard().setText("6")
    APP.processEvents()
    sender, signal = ((APP.clipboard(), "dataChanged()") if key in (COPY, CUT) else
                      (line, "textEdited(QString)"))
    dialog, timer = QDialog(), QTimer(singleShot=True, interval=INSIDE_MS)
    links = ((timer, "timeout()", dialog, "reject()"), (sender, signal, timer, "start()"),
             (sender, signal, dialog, "exec()"))
    for source, emitted, receiver, slot in links:
        assert QObject.connect(source, SIGNAL(emitted), receiver, SLOT(slot))
    turns, over = [0], threading.Event()

    def count() -> None:
        while not over.wait(TURN_S):
            turns[0] += 1
    thread = threading.Thread(target=count)
    thread.start()
    try:
        before, began = turns[0], time.monotonic()
        code, modifier, text = key
        APP.postEvent(target, QKeyEvent(QEvent.Type.KeyPress, code, modifier, text))
        APP.processEvents()         # (the event comes from C++, as in a program)
        return turns[0] - before, time.monotonic() - began
    finally:
        over.set()
        thread.join()
        for source, emitted, receiver, slot in links:
            QObject.disconnect(source, SIGNAL(emitted), receiver, SLOT(slot))
        keep.deleteLater()
        APP.processEvents()


class TurnTest(unittest.TestCase):
    def turns(self, build, key) -> int:
        turns, took = turns_during(build, key)
        self.assertGreater(took, INSIDE_MS / 1000 * 0.9, "Qt was not held inside the event")
        return turns

    def test_the_controls(self):
        """A plain editor lets the other thread run, a Python handler round the one of Qt does not."""
        for name, key in (("copy", COPY), ("type", TYPE)):
            with self.subTest(name):
                self.assertGreater(self.turns(plain(QLineEdit), key), FREE)
                self.assertLess(self.turns(plain(Raw), key), FREE)

    def test_another_thread_runs_while_an_editor_handles_a_key(self):
        for name, build in EDITORS.items():
            for what, key in (("copy", COPY), ("cut", CUT), ("paste", PASTE), ("type", TYPE)):
                with self.subTest(name, key=what):
                    self.assertGreater(self.turns(build, key), FREE)


# What Qt calls and what can use the clipboard. A mouse handler does not on Windows and macOS.
HANDLERS = ("event", "keyPressEvent", "contextMenuEvent", "viewportEvent", "insertFromMimeData",
            "canInsertFromMimeData")
WIDGETS = (QLineEdit, QAbstractSpinBox, QPlainTextEdit, QTextEdit, QLabel, QAbstractItemView, QComboBox)


def goes_round(cls) -> list[str]:
    """``Class.handler`` of each Python handler of ``cls`` that calls the one of Qt."""
    return [f"{base.__name__}.{name}" for base in cls.__mro__ for name in HANDLERS
            if inspect.isfunction(vars(base).get(name))
            and re.search(rf"super\(\)\.{name}\(|\.{name}\(self", inspect.getsource(vars(base)[name]))]


class ScanTest(unittest.TestCase):
    def test_no_text_widget_has_a_python_handler_round_the_one_of_qt(self):
        found = {}
        for info in pkgutil.walk_packages(fomantic_qt.__path__, "fomantic_qt."):
            module = importlib.import_module(info.name)
            for cls in vars(module).values():
                if inspect.isclass(cls) and issubclass(cls, WIDGETS) and cls.__module__ == info.name:
                    found[cls.__name__] = goes_round(cls)
        self.assertIn("LineEditor", found)
        self.assertIn("_IntEditor", found)
        self.assertEqual({name: bad for name, bad in found.items() if bad}, {},
                         "use an event filter (_editor.py): PySide keeps the GIL during super()")

    def test_the_scan_sees_one(self):
        self.assertEqual(goes_round(Raw), ["Raw.event"])


if __name__ == "__main__":
    unittest.main()
