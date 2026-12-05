# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Pixel snapping of painted boxes, as Chromium does it.

Layout keeps fractional positions (text widths are not whole pixels), but
Chromium paints a box between whole device pixels: its edges are the rounded
(half up) left / top and right / bottom, so a 91.5 px wide item that starts at
1 px fills columns 1..92 and a 1 px divider at 107.5 px fills column 108.
Painting the unsnapped rect instead would anti-alias those edges across two
columns, which the pixel probes see.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QRectF


def snap_edge(v: float) -> int:
    """Round half up (what LayoutUnit snapping does for positive coordinates)."""
    return math.floor(v + 0.5)


def snap(rect: QRectF) -> QRectF:
    """The whole-pixel box Chromium paints for a layout rect."""
    x0, y0 = snap_edge(rect.left()), snap_edge(rect.top())
    x1, y1 = snap_edge(rect.right()), snap_edge(rect.bottom())
    return QRectF(x0, y0, x1 - x0, y1 - y0)
