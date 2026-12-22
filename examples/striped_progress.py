# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.contrib.striped_progress.StripedProgress``: a bar with a percentage, one for a
task that gives none, and a tiny one.

Run it with ``python examples/striped_progress.py``; with ``--shot PATH`` it saves a PNG of one
moment instead (how docs/images/contrib-striped.png is made).
"""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt.contrib.striped_progress import StripedProgress

app = QApplication(sys.argv)
fomantic_qt.configure()

window = QWidget()
window.setWindowTitle("fomantic-qt: StripedProgress")
window.setStyleSheet("background: white")
layout = QVBoxLayout(window)
layout.setContentsMargins(14, 14, 14, 14)
layout.setSpacing(14)
upload = StripedProgress(60, "Uploading files", color="primary", width=None)
install = StripedProgress(label="Please wait", color="teal", width=None, indeterminate=True,
                          text="Installing")
thin = StripedProgress(45, color="green", width=None, size="tiny", show_percent=False)
for bar in (upload, install, thin):
    layout.addWidget(bar)
window.resize(380, window.sizeHint().height())
window.show()


def step():
    """What the application does: it reports a percentage. The bar turns green at 100."""
    upload.set_percent(upload.percent() + 1)
    if upload.percent() >= 100:
        timer.stop()


timer = QTimer(window)
timer.timeout.connect(step)

if "--shot" in sys.argv:
    QTest.qWait(200)
    window.grab().save(sys.argv[sys.argv.index("--shot") + 1])
else:
    timer.start(150)
    app.exec()
