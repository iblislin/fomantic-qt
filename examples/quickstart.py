# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The README's quick-start window: a header, two icon-labeled form fields and a button.
Run it with ``python examples/quickstart.py``; with ``--shot PATH`` it saves a
PNG of the window instead of showing it (how docs/images/quickstart.png is made).
"""
import sys

from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt.button import Button
from fomantic_qt.form import FormField
from fomantic_qt.header import Header
from fomantic_qt.input import Input

app = QApplication(sys.argv)
fomantic_qt.configure()

window = QWidget()
window.setWindowTitle("fomantic-qt")
window.setStyleSheet("background: white")
layout = QVBoxLayout(window)
layout.addWidget(Header("Sign in", width=None))
layout.addWidget(FormField("Email", width=None,
                           control=Input(label_icon="mail", placeholder="you@example.com")))
password = Input(label_icon="lock", placeholder="At least 8 characters")
password.field.setEchoMode(QLineEdit.Password)
layout.addWidget(FormField("Password", required=True, width=None, control=password))
layout.addWidget(Button("Sign in", "primary"))
window.resize(360, window.sizeHint().height())

if "--shot" in sys.argv:
    window.show()
    app.processEvents()
    window.grab().save(sys.argv[sys.argv.index("--shot") + 1])
else:
    window.show()
    app.exec()
