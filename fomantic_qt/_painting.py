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
import math

from PySide6.QtCore import QPoint, QPointF, QSize
from PySide6.QtGui import QImage, QPainter, QRegion, QTransform
from PySide6.QtWidgets import QWidget

_open: list[list[QPainter]] = []        # one list for each paintEvent that runs now
_events: list = []                      # ... and its QPaintEvent


def open_painter(device) -> QPainter:
    """``QPainter(device)``, known to the ``paintEvent`` that runs now (if one does)."""
    p = QPainter(device)
    if _open:
        _open[-1].append(p)
    return p


def device_ratio(p: QPainter) -> float:
    """The device pixels of one CSS px where ``p`` paints: what its device adds to its own
    transform. (Not ``devicePixelRatioF()`` of the device: that is the widget's screen, also while
    the widget is rendered into an image with another ratio. And without the painter's own scale: a
    popup that grows would ask for another image in each frame.)"""
    def scale(t: QTransform) -> float:
        return math.hypot(t.m11(), t.m12())
    own = scale(p.worldTransform()) if p.worldMatrixEnabled() else 1.0
    return round(scale(p.deviceTransform()) / own, 4) if own else 1.0


def clear_image(size: QSize, ratio: float, more: QPointF = QPointF()) -> QImage:
    """A clear image for ``size`` CSS px (and ``more`` device pixels) with that device pixel ratio."""
    img = QImage(math.ceil(size.width() * ratio + more.x()), math.ceil(size.height() * ratio + more.y()),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(ratio)
    img.fill(0)
    return img


class Layer:
    """An image of ``size`` CSS px to paint on with ``painter``, which ``draw()`` puts at the origin of ``p``
    as one picture: how CSS ``opacity`` fades a group.

    It has the pixels of the device of ``p``, so its text is as sharp as text painted directly (#101). Where
    the origin is not a whole pixel of the device (a widget at 3 px on a screen of 125 %), the painter begins
    at the same fraction of a pixel: at the end of a fade nothing moves."""

    def __init__(self, p: QPainter, size: QSize):
        ratio, t = device_ratio(p), p.deviceTransform()
        part = QPointF(t.dx() - math.floor(t.dx()), t.dy() - math.floor(t.dy())) if ratio != 1.0 else QPointF()
        self._p, self._at, self._size = p, -part / ratio, size
        self._image = clear_image(size, ratio, part)
        self.painter = open_painter(self._image)
        self.painter.translate(part / ratio)

    def paint(self, owner: QWidget, draw) -> None:
        """``draw(painter)`` on the layer, with the subpixel text that a widget has (#117).

        Qt paints subpixel text only for a painter whose device is a widget: on ``painter`` itself, a painter
        on an image, text is grey. So a widget that is never shown is rendered into the layer. Text is
        subpixel where an opaque ground is under it, as directly on a widget.

        ``owner`` keeps that widget for its next frames, so a frame makes no widget and Qt sends no events for a
        new one. It has no parent: PySide deletes it with the attribute that holds it. As a child of ``owner``
        it changed the grey pictures."""
        surface = getattr(owner, "_layer_widget", None)
        if surface is None:
            surface = owner._layer_widget = _OnWidget()
        if surface.size() != self._size:
            surface.resize(self._size)
        surface.draw = draw
        try:
            surface.render(self.painter, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        finally:
            surface.draw = None         # (it refers to the owner, which keeps the widget)

    def draw(self) -> None:
        self.painter.end()
        self._p.drawImage(self._at, self._image)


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


class _OnWidget(QWidget):
    """What ``Layer.paint`` renders: its paint is ``draw(painter)``. It is never shown, so only that paints it."""

    def __init__(self):
        super().__init__()
        self.draw = None

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        self.draw(p)
        p.end()
