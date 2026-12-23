# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""An animation with no end (`infinite`) that runs only while its widget is on screen.

A browser stops the frames of a page nobody sees. A ``QVariantAnimation`` does not know its widget:
one that loops for ever goes on ticking, and asks for a repaint about sixty times a second, for as
long as the widget exists. The widget tells it with ``off_screen(True)`` from its hideEvent and
``off_screen(False)`` from its showEvent. Qt sends those two events for a page of a stack that is
not the current one, for a hidden window and, as spontaneous events, for a minimised one.

The animation is held where it is and goes on from there. A widget whose window was never shown is
not off screen: what draws it without a window (``QWidget.render``, the harness) sees it move, as
before. A widget on a page that was never the current one, in a window that is shown, gets no event:
the animation finds that out at its next tick.
"""

from __future__ import annotations

import weakref

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QObject, Qt, QVariantAnimation
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import guard, stage


def reduced_motion() -> bool:
    """Whether the user asked the system for less motion (the browser's `prefers-reduced-motion`)."""
    hints = QGuiApplication.styleHints()    # (kept: PySide drops accessibility() with its parent)
    return hints.accessibility().motionPreference() == Qt.MotionPreference.ReducedMotion


def on_motion_change(slot) -> None:
    """Call ``slot``, a method of a QObject, each time the user changes that preference."""
    hints = QGuiApplication.styleHints()
    hints.accessibility().motionPreferenceChanged.connect(slot)


class Endless(QVariantAnimation):
    """0..1 in ``duration_ms``, for ever. ``on_frame()`` is called when a new frame is due: at each
    tick of Qt's animation timer, or at most once in ``interval_ms`` of the animation's own time."""

    def __init__(self, owner: QObject, duration_ms: float, on_frame,
                 curve: QEasingCurve | None = None, interval_ms: int = 0):
        super().__init__(stage(owner))
        self._owner = weakref.ref(owner)
        self._on_frame, self._interval = on_frame, interval_ms
        self._frame = -1
        self._seen = False          # the widget has been shown
        self._off = False           # ... and is not now
        self._held = False          # paused by off_screen(), not by a caller
        self.setStartValue(0.0)
        self.setEndValue(1.0)
        self.setLoopCount(-1)
        self.setDuration(round(duration_ms))
        if curve is not None:
            self.setEasingCurve(curve)
        self.valueChanged.connect(guard(owner, self._tick, sender=self))

    @property
    def _on_frame(self):
        """Kept in the owner, not here: ``on_frame`` refers to the owner (see ``_alive.stage``)."""
        return self._owner().__dict__["_fqt_frames"][id(self)]

    @_on_frame.setter
    def _on_frame(self, on_frame) -> None:
        self._owner().__dict__.setdefault("_fqt_frames", {})[id(self)] = on_frame

    def _behind(self) -> bool:
        """Whether the widget is on a page of a visible window that was never the current one: Qt
        sends no event for that."""
        w = self._owner()
        return isinstance(w, QWidget) and not w.isVisible() and w.window().isVisible()

    def _tick(self, _value) -> None:
        if not self._seen and self._behind():
            self._off = True
            self._hold()
            return
        if self._interval:
            frame = self.currentTime() // self._interval
            if frame == self._frame:
                return
            self._frame = frame
        self._on_frame()

    def start(self) -> None:
        super().start()
        self._held = False
        if self._off:
            self._hold()

    def off_screen(self, off: bool) -> None:
        """The widget's hideEvent (``True``) or showEvent (``False``) arrived."""
        self._seen = self._seen or not off
        self._off = off and self._seen      # (hide() on a widget not shown yet: nothing to stop)
        if self._off:
            self._hold()
        elif self._held:
            self._held = False
            if self.state() == QAbstractAnimation.State.Paused:
                self.resume()

    def _hold(self) -> None:
        if self.state() == QAbstractAnimation.State.Running:
            self._held = True
            self.pause()
