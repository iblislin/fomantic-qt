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

``NamesTest`` imports the classes: a value must not take the name of a method of Qt.
"""

import ast
import importlib
import inspect
import pathlib
import pkgutil
import textwrap
import unittest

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

# Public attributes since the first releases that hide a method of Qt (#74): `feed.size()` raises a TypeError, also
# in FormField, which asks a widget of its label row for its size. No new one, and none that is repaired.
KNOWN = {"Feed": {"size"}, "Comments": {"size"}, "StateButton": {"toggle"}}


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
                          ("deleteLater", "a.finished.connect(self.box.deleteLater)")):
            self.assertEqual(faults(bad), [(kind, 1)], bad)
        for good in ("editor.setStyleSheet(sheet)", "self.field.setPalette(p)", "p.setFont(f)",
                     "loop = QEventLoop()", "QApplication.instance().installEventFilter(self)",
                     "a.finished.connect(guard(self, self._gone))", "box.deleteLater()"):
            self.assertEqual(faults(good), [], good)


def classes():
    """The widget classes of the library."""
    found = {}
    for info in pkgutil.walk_packages(fomantic_qt.__path__, "fomantic_qt."):
        for cls in vars(importlib.import_module(info.name)).values():
            if inspect.isclass(cls) and issubclass(cls, QWidget) and cls.__module__.startswith("fomantic_qt"):
                found[cls.__qualname__] = cls
    return found.values()


def hidden_names(cls) -> set[str]:
    """The names of methods of Qt that the class's own body gives to a value: a class attribute that cannot
    be called, or ``self.name = ...``."""
    qt = next(c for c in cls.__mro__ if c.__module__.startswith("PySide6"))
    values = {n for n, v in vars(cls).items() if not n.startswith("__")
              and not callable(v) and not isinstance(v, (staticmethod, classmethod))}
    tree = ast.parse(textwrap.dedent(inspect.getsource(cls)))
    values |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
               and isinstance(n.value, ast.Name) and n.value.id == "self"}
    return {n for n in values if callable(getattr(qt, n, None))}


class Planted(QWidget):
    """``rect`` and ``actions`` are methods of QWidget."""

    rect = (0, 0, 1, 1)

    def fill(self):
        self.actions = []


class NamesTest(unittest.TestCase):
    def test_no_new_value_hides_a_method_of_qt(self):
        found = {c.__qualname__: hidden_names(c) for c in classes()}
        self.assertGreater(len(found), 50, "control: the classes are read")
        self.assertEqual({k: v for k, v in found.items() if v}, KNOWN)

    def test_the_scan_sees_the_planted_names(self):
        self.assertEqual(hidden_names(Planted), {"rect", "actions"})


if __name__ == "__main__":
    unittest.main()
