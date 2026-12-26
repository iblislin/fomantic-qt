# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The library asks whether a layout of the application manages a component. It must not do that with
``QLayout.itemAt()``: PySide keeps the wrapper of the item, and Qt deletes the item when its widget goes. A
later object at the same address then dies while PySide still uses it, and the process crashes."""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import unittest

from PySide6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

APP = QApplication.instance() or QApplication([])

from fomantic_qt._box import in_a_layout  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]

# A component stands in a layout in a layout. The rows beside it come and go, with animations that run.
SCENE = """
import gc, os, resource, sys
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
sys.path.insert(0, ROOT)
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget
from fomantic_qt.accordion import Accordion
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.form import FormField
app = QApplication([])
gc.disable()

def loop(ms):
    run = QEventLoop()
    QTimer.singleShot(ms, run.quit)
    run.exec()

window = QWidget()
outer, inner = QVBoxLayout(window), QHBoxLayout()
if sys.argv[1] == "field":
    part = FormField("Name")
    part.margins = (1, 1, 1, 1)
else:
    part = Accordion((("A", "a"), ("B", "b")))
outer.addLayout(inner)
inner.addWidget(part)
window.show()
for i in range(80):
    row = Checkbox("x", "toggle")
    outer.insertWidget(0, row)
    loop(1)
    if sys.argv[1] == "field":          # (here each asks for its layout)
        window.resize(400 + i % 2 * 40, 300)
        part.sizeHint()
    else:
        part.relayout()
    if sys.argv[1] == "control":
        outer.itemAt(0)
    row.setChecked(True)
    loop(1)
    row.setParent(None)
    row.deleteLater()
    del row
    loop(3)
print("done", flush=True)
os._exit(0)
"""


class RowsThatGoTest(unittest.TestCase):
    def statuses(self, how: str) -> list[int]:
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "MALLOC_PERTURB_": "165",
               "GLIBC_TUNABLES": "glibc.malloc.tcache_count=0"}
        return [subprocess.run([sys.executable, "-c", f"ROOT = {str(ROOT)!r}\n{SCENE}", how], env=env,
                               capture_output=True, timeout=120).returncode for _ in range(3)]

    def test_rows_beside_a_component_come_and_go(self):
        for part in ("accordion", "field"):
            with self.subTest(part):
                self.assertEqual(self.statuses(part), [0, 0, 0])

    @unittest.skipUnless(sys.platform == "linux", "it needs the settings of glibc for freed memory")
    def test_the_control_with_item_at_crashes(self):
        self.assertLess(min(self.statuses("control")), 0, "PySide is repaired: is this file still necessary?")


class InALayoutTest(unittest.TestCase):
    def test_it_finds_the_widget_at_each_depth(self):
        window = QWidget()
        outer, grid, row = QVBoxLayout(window), QGridLayout(), QHBoxLayout()
        outer.addWidget(QLabel("a row"))
        outer.addLayout(grid)
        grid.addLayout(row, 1, 1)
        parts = [QLabel(str(i)) for i in range(3)]
        for lay, part in zip((outer, grid, row), parts):
            lay.addWidget(part)
        self.assertEqual([in_a_layout(part) for part in parts], [True] * 3)
        free, child = QLabel("free", window), QLabel("child", parts[0])
        self.assertEqual([in_a_layout(w) for w in (free, child, window)], [False] * 3)
        row.removeWidget(parts[2])
        self.assertFalse(in_a_layout(parts[2]))
        window.deleteLater()


if __name__ == "__main__":
    unittest.main()
