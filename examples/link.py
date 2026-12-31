# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.link``: a link alone and links in a paragraph; and the same with the animated
underline of ``fomantic_qt.contrib.underline_link``.

Run it with ``python examples/link.py``. The console shows the target of each link that you open.
"""
import sys

from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt.contrib.underline_link import UnderlineLink, UnderlineLinkText
from fomantic_qt.link import Link, LinkText, TextLink

app = QApplication(sys.argv)
fomantic_qt.configure()

window = QWidget()
window.setWindowTitle("fomantic-qt: Link")
window.setStyleSheet("background: white")
layout = QVBoxLayout(window)
layout.setContentsMargins(14, 14, 14, 14)
layout.setSpacing(14)
text = ["Read the ", TextLink("manual", "manual"), " first. If you find no answer there, ",
        TextLink("ask the other users in the forum", "forum"), "."]
for widget in (Link("A link alone", "alone"), LinkText(text), UnderlineLink("A link with an underline", "line"),
               UnderlineLinkText(text)):
    widget.linkActivated.connect(print)     # the library opens nothing: your program does
    layout.addWidget(widget)
layout.addStretch()
window.resize(300, 260)
window.show()
app.exec()
