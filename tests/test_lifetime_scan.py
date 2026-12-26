# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""What the source of the library must not do with Qt objects, read with ``ast``. Each kind has a planted
line that the scan must find: a scan that finds nothing proves nothing.

    application   it lists the widgets of the application, or sets its style, stylesheet, palette or font.
                  Qt then calls Python code while it walks a copy of its widget list, and a widget that is
                  destroyed there is used again
    loop          a QEventLoop with a parent: the loop dies with the parent while it runs
    deleteLater   a signal that is connected straight to ``deleteLater``. PySide does not learn that Qt
                  deletes the object, and deletes it a second time if Python owns it
    itemAt        the items of a layout: PySide keeps their wrappers after Qt deleted them
                  (tests/test_layout_items.py)

``NamesTest`` imports the classes: a value must not take the name of a method or of a signal of Qt.
"""

import ast
import importlib
import inspect
import pathlib
import pkgutil
import textwrap
import unittest

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

import fomantic_qt

ROOT = pathlib.Path(fomantic_qt.__file__).parent
LISTS = {"allWidgets", "topLevelWidgets"}
SETTERS = {"setStyle", "setStyleSheet", "setPalette", "setFont"}
APPLICATIONS = {"QApplication", "QGuiApplication", "QCoreApplication", "qApp", "app"}

# (file, kind): why it stays
ALLOWED = {
    ("_alive.py", "deleteLater"): "the stage is no widget, and its parent is the application: Qt owns it",
}

def is_application(node) -> bool:
    """``app``, ``qApp``, ``QApplication`` or ``QApplication.instance()``."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "instance":
        node = node.func.value
    name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""
    return name in APPLICATIONS


def faults(text: str) -> list[tuple[str, int]]:
    out = []
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Attribute):
            if n.attr in LISTS or (n.attr in SETTERS and is_application(n.value)):
                out.append(("application", n.lineno))
        if not isinstance(n, ast.Call):
            continue
        name = n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "")
        if name == "QEventLoop" and (n.args or n.keywords):
            out.append(("loop", n.lineno))
        elif name in ("itemAt", "itemAtPosition"):
            out.append(("itemAt", n.lineno))
        elif name == "connect" and n.args and getattr(n.args[0], "attr", "") == "deleteLater":
            out.append(("deleteLater", n.lineno))
    return sorted(out)


class ScanTest(unittest.TestCase):
    def test_the_library_does_none_of_it(self):
        files = sorted(ROOT.rglob("*.py"))
        self.assertGreater(len(files), 50, "control: the library is read")
        found = {(f.relative_to(ROOT).as_posix(), kind) for f in files
                 for kind, _line in faults(f.read_text(encoding="utf-8"))}
        self.assertEqual(found - set(ALLOWED), set())
        self.assertEqual(set(ALLOWED) - found, set(), "an exception that is not needed any more")

    def test_the_scan_sees_each_planted_line(self):
        for kind, bad in (("application", "for w in QApplication.allWidgets(): pass"),
                          ("application", "ask = app.topLevelWidgets"),
                          ("application", "QApplication.instance().setStyleSheet(sheet)"),
                          ("application", "QApplication.setStyle('fusion')"),
                          ("application", "qApp.setPalette(p)"),
                          ("loop", "loop = QEventLoop(self)"),
                          ("loop", "loop = QtCore.QEventLoop(parent=self)"),
                          ("itemAt", "found = [lay.itemAt(i) for i in range(lay.count())]"),
                          ("itemAt", "grid.itemAtPosition(0, 1).widget()"),
                          ("deleteLater", "a.finished.connect(self.box.deleteLater)")):
            self.assertEqual(faults(bad), [(kind, 1)], bad)
        for good in ("editor.setStyleSheet(sheet)", "self.field.setPalette(p)", "p.setFont(f)",
                     "loop = QEventLoop()", "QApplication.instance().installEventFilter(self)",
                     "a.finished.connect(guard(self, self._gone))", "box.deleteLater()", "lay.takeAt(0)"):
            self.assertEqual(faults(good), [], good)


def classes():
    """The classes of the library that have a class of Qt below them, `contrib` included."""
    found = {}
    for info in pkgutil.walk_packages(fomantic_qt.__path__, "fomantic_qt."):
        for cls in vars(importlib.import_module(info.name)).values():
            if inspect.isclass(cls) and qt_bases(cls) and cls.__module__.startswith("fomantic_qt"):
                found[f"{cls.__module__}.{cls.__qualname__}"] = cls
    return found.values()


def qt_bases(cls) -> list:
    return [c for c in cls.__mro__ if c.__module__.startswith("PySide6")]


def hidden_names(cls) -> set[str]:
    """The names of Qt that the class, or a mixin of the library below it, gives another meaning: a method
    of Qt that gets a value (a class attribute, a property, a signal or ``self.name = ...``), or a signal of
    Qt that gets anything, a method too."""
    signal = type(vars(QObject)["destroyed"])
    hidden = set()
    for own in (c for c in cls.__mro__ if not c.__module__.startswith(("PySide6", "Shiboken", "builtins"))):
        tree = ast.parse(textwrap.dedent(inspect.getsource(own)))
        stored = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
                  and isinstance(n.value, ast.Name) and n.value.id == "self"}
        for name in stored | {n for n in vars(own) if not n.startswith("__")}:
            theirs = next((getattr(q, name) for q in qt_bases(cls) if hasattr(q, name)), None)
            is_method = name not in stored and (inspect.isfunction(vars(own)[name])
                                                or isinstance(vars(own)[name], (staticmethod, classmethod)))
            if isinstance(theirs, signal) or (callable(theirs) and not is_method):
                hidden.add(name)
    return hidden


class Mixin:
    """In front of or behind a widget: ``pos`` is a method of QWidget."""

    pos = 0


class Planted(Mixin, QWidget):
    """``rect``, ``actions``, ``width`` and ``height`` are methods of QWidget; ``destroyed`` and
    ``windowTitleChanged`` are signals."""

    rect = (0, 0, 1, 1)
    height = Signal()

    @property
    def width(self):
        return 1

    def destroyed(self):
        pass

    def paintEvent(self, event):              # an override: no fault
        pass

    def fill(self):
        self.actions = []
        self.windowTitleChanged = None


class PlainObject(QObject):
    def fill(self):
        self.parent = None


class NamesTest(unittest.TestCase):
    def test_no_value_hides_a_name_of_qt(self):
        found = {c.__qualname__: hidden_names(c) for c in classes()}
        self.assertGreater(len(found), 80, "control: the classes are read")
        for name in ("Feed", "StateButton", "State", "DownloadRow"):
            self.assertIn(name, found, "control: a widget, a plain object and contrib")
        self.assertEqual({k: v for k, v in found.items() if v}, {})

    def test_the_scan_sees_the_planted_names(self):
        self.assertEqual(hidden_names(Planted),
                         {"rect", "actions", "width", "height", "destroyed", "windowTitleChanged", "pos"})
        self.assertEqual(hidden_names(PlainObject), {"parent"})


if __name__ == "__main__":
    unittest.main()
