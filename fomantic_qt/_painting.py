# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A ``paintEvent`` that raises ends its painters (#61).

An exception leaves the painter of a ``paintEvent`` open, because the traceback refers to it. Qt then
finishes the paint of the window with an active painter, prints errors for it, and the process can
crash later. So each ``paintEvent`` of this library has ``@paints``, and each painter comes from
``open_painter``: when the handler raises, the painters it opened and did not end are ended, the last
one first (a layer's before the widget's). The exception then goes its normal way.

``tests/test_painting.py`` holds every module to that: no ``QPainter(...)`` but the one here.
"""

from __future__ import annotations

import functools

from PySide6.QtGui import QPainter

_open: list[list[QPainter]] = []        # one list for each paintEvent that runs now
_events: list = []                      # ... and its QPaintEvent


def open_painter(device) -> QPainter:
    """``QPainter(device)``, known to the ``paintEvent`` that runs now (if one does)."""
    p = QPainter(device)
    if _open:
        _open[-1].append(p)
    return p


def event_now():
    """The ``QPaintEvent`` of the ``paintEvent`` that runs now (the innermost), else None."""
    return _events[-1] if _events else None


def paints(paint_event):
    """For a ``paintEvent``: end what it leaves open when it raises."""
    @functools.wraps(paint_event)
    def guarded(self, event) -> None:
        mine: list[QPainter] = []
        _open.append(mine)
        _events.append(event)
        try:
            paint_event(self, event)
        except BaseException:
            for p in reversed(mine):
                if p.isActive():
                    p.end()
            raise
        finally:
            _open.pop()
            _events.pop()
    return guarded
