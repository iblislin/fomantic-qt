# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Subclasses as an application writes them, in one window with layouts.

An override that raises while Qt shows or lays out widgets can crash the process: PySide then
releases the overrides of the other widgets once too often (issues #56 and #60). A new version of the
library causes that when it removes a name that a subclass calls, or takes a name that a subclass
uses for something else. The scene runs in a process of its own, with enough widgets to crash."""

import unittest

from tests.test_alive import run

SCENE = """
import sys
from PySide6.QtCore import QEvent, QRect, QSize
from PySide6.QtWidgets import QApplication, QStackedWidget, QVBoxLayout, QWidget
from fomantic_qt.button import Button
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.contrib.centered_progress import CenteredProgress
from fomantic_qt.form import FormField
from fomantic_qt.table import Block, Table
app = QApplication([])
calls = set()

class SheenWhileShown(CenteredProgress):
    # no public call starts the sheen later: 0.14.1 left this one
    def _sync(self):
        self.active = self.isVisible() and self.percent() > 0
        self._sync_sheen()
        calls.add("sheen")
    def showEvent(self, event):
        super().showEvent(event)
        self._sync()
    def hideEvent(self, event):
        super().hideEvent(event)
        self._sync()

class Overhang:
    # a widget larger than its place by the ink margin, as an application did it before #55
    _fitted, _fitting = QRect(), False
    def _ink(self):
        return (1, 0, 3, 3)
    def _slot(self, hint):
        top, right, bottom, left = self._ink()
        return QSize(hint.width() - left - right, hint.height() - top - bottom)
    def sizeHint(self):
        calls.add("hint")
        return self._slot(super().sizeHint())
    def minimumSizeHint(self):
        return self._slot(super().minimumSizeHint())
    def heightForWidth(self, width):
        top, right, bottom, left = self._ink()
        height = super().heightForWidth(width + left + right)
        return height if height < 0 else height - top - bottom
    def _fit(self):
        given = self.geometry()
        if self._fitting or given == self._fitted:
            return
        top, right, bottom, left = self._ink()
        self._fitted, self._fitting = given.adjusted(-left, -top, right, bottom), True
        self.setGeometry(self._fitted)
        self._fitting = False
    def moveEvent(self, event):
        super().moveEvent(event)
        self._fit()
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

class Toggle(Overhang, Checkbox):
    def __init__(self, text):
        super().__init__(text, "toggle")

class ToggleForm(Overhang, FormField):
    pass

class AppButton(Button):
    def set_variant(self, variant):
        self.variant = variant
        self.set_active(self.active)
        calls.add("variant")

class AppTable(Table):
    def event(self, event):
        calls.add("event")
        return super().event(event)
    def updateGeometry(self):
        super().updateGeometry()

def page():
    w = QWidget()
    column = QVBoxLayout(w)
    for i in range(4):
        bar = SheenWhileShown(40.0, " ", width=None)
        button = AppButton("Use")
        host = QWidget()
        QVBoxLayout(host).addWidget(Toggle(f"in a row {i}"))
        for child in (bar, ToggleForm(None, width=None, control=host),
                      FormField("Name", width=None, control=Checkbox("x", "toggle")),
                      AppTable(("a", "b"), ((button, Block(QWidget())),), width=None)):
            column.addWidget(child)
        w.__dict__.setdefault("buttons", []).append(button)
    return w

stack = QStackedWidget()
pages = [page(), page()]
for p in pages:
    stack.addWidget(p)
stack.resize(500, 900)
stack.show()
for width in (500, 420, 640):
    for i in (1, 0):
        stack.setCurrentIndex(i)
        for b in pages[i].buttons:
            b.set_variant("basic" if width == 420 else "primary")
            b.setText("Use" * (width // 200))
        stack.resize(width, 900)
        for _ in range(4):
            app.processEvents()
print(" ".join(sorted(calls)))
stack.close()
print("END")
"""


class SubclassTest(unittest.TestCase):
    def test_no_override_raises_or_crashes(self):
        done = run(SCENE)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertNotIn("Error", done.stderr)
        self.assertEqual(done.stdout.split(), ["event", "hint", "sheen", "variant", "END"])


if __name__ == "__main__":
    unittest.main()
