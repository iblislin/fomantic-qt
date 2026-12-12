# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Leave no window or pointer behind a Qt test.

Every shown widget is a top-level window at the same screen position, and the offscreen
pointer outlives a test: a window an earlier test left open takes the pointer events of a
later one, and a pointer left over a position starts the next page hovered (the harness's
own hover tests then fail depending on which test module ran before them).
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QApplication


class QtCleanup(unittest.TestCase):
    """Windows registered with ``self.shown(widget)`` are closed, and the pointer is parked in
    the screen's far corner, after every test."""

    def track(self, widget):
        """Close and delete a widget that is not shown (or is shown by the test itself)."""
        if not hasattr(self, "_windows"):
            self._windows = []
        self._windows.append(widget)
        return widget

    def shown(self, widget):
        self.track(widget)
        widget.show()
        return widget

    def tearDown(self):
        for w in getattr(self, "_windows", []):
            w.close()
            w.deleteLater()
        self._windows = []
        screen = QGuiApplication.primaryScreen().geometry()
        QCursor.setPos(screen.right(), screen.bottom())
        QApplication.processEvents()
        # processEvents() outside an event loop leaves a deleteLater() pending: a widget with a
        # Python reference cycle (host <-> its dimmer) would then be torn down by the garbage
        # collector in the middle of a later test, half-cleared, and crash the run.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        super().tearDown()
