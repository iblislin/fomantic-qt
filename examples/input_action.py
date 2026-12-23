# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Input`` with an attached button (`ui action input`): the sides, the variants and the states.

Run it with ``python examples/input_action.py [--locale zh-TW]``; with ``--shot PATH`` it saves a PNG
instead (how docs/images/input-action.png is made).
"""
import sys

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGridLayout, QWidget

import fomantic_qt
from fomantic_qt.button import Button
from fomantic_qt.input import Input

app = QApplication(sys.argv)
fomantic_qt.configure()
zh = "--locale" in sys.argv and sys.argv[sys.argv.index("--locale") + 1].lower().startswith("zh")
ADD, WORD, SEARCH = ("新增", "新的詞", "搜尋") if zh else ("Add", "A new word", "Search")

window = QWidget()
window.setWindowTitle("fomantic-qt: Input with a button")
window.setStyleSheet("background: white")
grid = QGridLayout(window)
grid.setContentsMargins(14, 14, 14, 14)
grid.setSpacing(14)

loading = Button(ADD)
loading.set_loading(True)
fields = [
    Input(action=Button(ADD), placeholder=WORD),
    Input(action=Button(SEARCH, "primary", icon="search", labeled=True), placeholder=WORD),
    Input(action=Button(ADD, "red"), action_side="left", placeholder=WORD),
    Input(action=Button(ADD, "basic"), placeholder=WORD),
    Input(action=Button(ADD), placeholder=WORD, error=True),
    Input(action=Button(ADD), placeholder=WORD, disabled=True),
    Input(action=loading, placeholder=WORD),
    Input(action=Button(icon="search"), label="http://", placeholder="example.com"),
]
for i, field in enumerate(fields):
    field.set_fluid(True)
    grid.addWidget(field, i // 2, i % 2)


def add() -> None:
    print("add:", fields[0].value())


fields[0].action().clicked.connect(add)
fields[0].field.returnPressed.connect(add)
window.resize(640, window.sizeHint().height())
window.show()
if "--shot" in sys.argv:
    loading.spinner_jump(0.15)
    QTest.qWait(300)
    window.grab().save(sys.argv[sys.argv.index("--shot") + 1])
else:
    sys.exit(app.exec())
