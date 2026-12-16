# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.contrib.download.DownloadRow``: a simulated download (no network, no file)
that the row draws, with Cancel and Retry, and a compact row for a table cell.

Run it with ``python examples/download_row.py [--locale zh-TW]``; with ``--shot PATH`` it saves
a PNG of the row in each of its states instead of showing a download (how
docs/images/contrib-download.png is made).
"""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt.contrib.download import DownloadRow

TOTAL = 109_800_000

app = QApplication(sys.argv)
fomantic_qt.configure()
locale = sys.argv[sys.argv.index("--locale") + 1] if "--locale" in sys.argv else "en"

window = QWidget()
window.setWindowTitle("fomantic-qt: DownloadRow")
window.setStyleSheet("background: white")
layout = QVBoxLayout(window)
layout.setContentsMargins(14, 14, 14, 14)
layout.setSpacing(14)
row =DownloadRow(locale=locale, parent=window)
cell = DownloadRow(locale=locale, compact=True, parent=window)
layout.addWidget(row)
layout.addWidget(cell)


def shot_rows():
    """One row per state, as the README's picture shows them."""
    row.set_bytes(49_500_000, TOTAL)
    cell.set_bytes(49_500_000, TOTAL)
    for prepare in (lambda r: r.set_checking(), lambda r: r.set_done(),
                    lambda r: (r.set_bytes(70_000_000, TOTAL), r.set_failed("Disk full"))):
        extra = DownloadRow(locale=locale, parent=window)
        layout.addWidget(extra)
        prepare(extra)


class Simulation:
    """What the application does: it counts bytes, the row only draws them. The first attempt
    loses its connection at 70 MB, so that Retry has something to do."""

    def __init__(self):
        self.done = 0
        self.attempts = 0
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.step)

    def start(self):
        self.done = 0
        self.attempts += 1
        row.set_waiting()
        cell.set_waiting()
        self.timer.start(2)               # 500 calls a second: the rows repaint 10 times

    def step(self):
        self.done += 100_000
        row.set_bytes(self.done, TOTAL)
        cell.set_bytes(self.done, TOTAL)
        if self.attempts == 1 and self.done >= 70_000_000:
            self.timer.stop()
            row.set_failed("The connection was lost")
            cell.set_failed("The connection was lost")
        elif self.done >= TOTAL:
            self.timer.stop()
            row.set_checking()
            QTimer.singleShot(800, row.set_done)
            QTimer.singleShot(800, cell.set_done)

    def cancel(self):
        self.timer.stop()
        row.set_cancelled()
        cell.set_cancelled()


sim = Simulation()
row.cancelRequested.connect(sim.cancel)
row.retryRequested.connect(sim.start)

if "--shot" in sys.argv:
    shot_rows()
    window.resize(380, window.sizeHint().height())
    window.show()
    QTest.qWait(400)                      # let the bars' colour transitions finish
    window.grab().save(sys.argv[sys.argv.index("--shot") + 1])
else:
    window.resize(380, window.sizeHint().height())
    window.show()
    sim.start()
    app.exec()
