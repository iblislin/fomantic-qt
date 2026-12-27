# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The transition ``glow``: a new row of a table and a label light up once.

Run it with ``python examples/glow.py``.
"""
import sys

from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt.button import Button
from fomantic_qt.table import Table
from fomantic_qt.transition import Transition

app = QApplication(sys.argv)
fomantic_qt.configure()

window = QWidget()
window.setWindowTitle("fomantic-qt: glow")
window.setStyleSheet("QWidget#page { background: white }")
window.setObjectName("page")
layout = QVBoxLayout(window)
words = [("Kafka", "added by you")]
table = Table(("Word", "From"), tuple(words), striped=True, width=None)
label = QLabel("")
light = Transition(label)
button = Button("Add")


def add():
    words.append((f"Word {len(words)}", "added by you"))
    table.set_rows(tuple(words))
    table.glow_row(len(words) - 1)
    label.setText(f"Added {words[-1][0]}")
    light.animate("glow")


button.clicked.connect(add)
for widget in (button, table, label):
    layout.addWidget(widget)
window.resize(380, 320)
window.show()
sys.exit(app.exec())
