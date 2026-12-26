# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The frame rate of everything that moves (#89): the screen sets it.

``frame_rate(refresh_rate)`` is the one definition: the refresh rate of the screen, divided by a whole
number, so that each picture stays for the same number of refreshes, and at most ``FRAMES_MAX`` a
second. ``screen_rate(widget)`` is that for the screen of a widget.

``FrameAnimation`` is a ``QVariantAnimation`` that runs at this rate. Qt's own animation timer has steps
of 16 ms on every screen: at 60 Hz about two pictures a second are never seen, and at 144 Hz a picture
stays for two refreshes or for three by turns. Python cannot set that timer. So a ``FrameAnimation`` is
paused for Qt, and a clock of this module moves it by the time that has passed. ``state()`` says
``Running`` all the while, and ``start``, ``stop``, ``pause``, ``resume``, ``setCurrentTime`` and the
signal ``finished`` do what they do in Qt.

- There is one clock (one ``QTimer``) for each rate. It runs only while an animation of its rate runs.
- The ticks lie on an even grid. A timer has whole milliseconds, so each tick is started for its place on
  the grid, and an error does not add up.
- A computer that is too slow leaves frames out. The movement still ends in its time.
- An animation follows its widget to another screen, and a screen that changes its rate.
"""

from __future__ import annotations

import math
import time
import weakref

from PySide6.QtCore import (QAbstractAnimation, QCoreApplication, QObject, QSequentialAnimationGroup,
                            Qt, QTimer, QVariantAnimation)
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

__all__ = ["FRAMES_MAX", "FRAMES_DEFAULT", "REFRESH_RATES", "FrameAnimation", "FrameSequence",
           "frame_rate", "screen_rate"]

FRAMES_MAX = 90
FRAMES_DEFAULT = 60             # for a screen that says nothing, or nonsense
REFRESH_RATES = (30, 500)       # what is believed

_State = QAbstractAnimation.State
_now = time.perf_counter
_MOST_MS = 2 ** 30              # an endless one begins again before its time leaves an int of Qt


def frame_rate(refresh_rate: float | None) -> float:
    """How many frames a second to step a movement at, on a screen that refreshes ``refresh_rate`` times
    a second (``QScreen.refreshRate()``): 60 Hz gives 60, 144 Hz gives 72, 165 Hz gives 82.5."""
    low, high = REFRESH_RATES
    if not refresh_rate or not low <= refresh_rate <= high:     # (NaN is in no range)
        return float(FRAMES_DEFAULT)
    rate = round(refresh_rate)          # 59.94 and 143.98 are 60 and 144
    return rate / math.ceil(rate / FRAMES_MAX)


def screen_rate(widget: QWidget | None) -> float:
    """``frame_rate`` for the screen that ``widget`` is on now."""
    try:            # (no isValid() first: the collector can destroy the widget between the two)
        screen = widget.screen() if widget is not None else None
        return frame_rate(screen.refreshRate() if screen is not None else None)
    except RuntimeError:                # destroyed, the widget or the screen
        return frame_rate(None)


def _widget_of(owner: QObject | None) -> QWidget | None:
    while owner is not None and not isinstance(owner, QWidget):
        owner = owner.parent()
    return owner


class _Clock(QObject):
    """The ticks of one rate, and the animations that it moves."""

    def __init__(self, rate: float):
        super().__init__(QCoreApplication.instance())
        self.rate, self.period = rate, 1.0 / rate
        self._moved: dict[weakref.ref, None] = {}       # (in the order in which they started)
        self._from = 0.0                                # where the grid begins
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self.tick)

    def running(self) -> bool:
        return self._timer.isActive()

    def join(self, animation: FrameAnimation) -> None:
        if not self._moved:
            self._from = _now()
        self._moved[animation._me] = None
        if not self._timer.isActive():
            self._arm()

    def leave(self, animation: FrameAnimation) -> None:
        self._moved.pop(animation._me, None)
        if not self._moved:
            self._timer.stop()

    def _place(self, now: float) -> int:
        """The place on the grid that ``now`` belongs to. A timer can be early by part of a
        millisecond."""
        return math.floor((now - self._from) / self.period + 0.25)

    def _arm(self) -> None:
        if _held:
            return
        now = _now()
        due = self._from + (self._place(now) + 1) * self.period
        self._timer.start(max(1, round((due - now) * 1000.0)))

    def tick(self) -> None:
        now = _now()
        place = self._place(now)
        try:
            for me in list(self._moved):
                if me not in self._moved:           # (a slot of the one before stopped it)
                    continue
                animation = me()
                if animation is None or not isValid(animation):
                    self._moved.pop(me, None)
                else:
                    animation._advance(self, now, place)
        finally:
            if self._moved:
                self._arm()


_clocks: dict[float, _Clock] = {}
_held = 0


def _clock(rate: float) -> _Clock:
    made = _clocks.get(rate)
    if made is None or not isValid(made):           # (the application was made again)
        made = _clocks[rate] = _Clock(rate)
    return made


def _hold(on: bool) -> None:
    """For a test that has a clock of its own (``testing.FrameClock``, harness/qt_clock.py): while it
    holds, no animation moves by the real time. It still says that it runs, and ``setCurrentTime``
    moves it."""
    global _held
    _held += 1 if on else -1
    for clock in _clocks.values():
        if isValid(clock):
            if _held:
                clock._timer.stop()
            elif clock._moved:
                clock._arm()


class _AtScreenRate:
    """What makes an animation class of Qt one that a ``_Clock`` moves."""

    def __init__(self, owner: QObject, parent: QObject | None = None):
        super().__init__(owner if parent is None else parent)
        widget = _widget_of(owner)
        self._widget = weakref.ref(widget) if widget is not None else None
        self._me = weakref.ref(self)
        self._on: _Clock | None = None      # the clock that moves it: it runs
        self._base, self._since = 0, None   # the own time in ms at the moment `_since`
        self._soft = None                   # a lower rate ...
        self._first, self._last = None, -1  # ... its first place on the grid, and its last frame

    def set_soft_rate(self, most: float | None) -> None:
        """Fewer frames on purpose: the rate of the screen divided by a whole number, the nearest to
        ``most`` a second. Only for a soft effect without an edge that moves, and for that effect
        alone. None: the rate of the screen."""
        self._soft = most

    def rate(self) -> float:
        """The frames a second on the screen of its widget now."""
        full = self._screen_rate()
        return full / self._share(full)

    def _screen_rate(self) -> float:
        return screen_rate(self._widget() if self._widget is not None else None)

    def _share(self, full: float) -> int:
        return 1 if self._soft is None else max(1, round(full / self._soft))

    # -- what Qt's own does -----------------------------------------------------------------
    def start(self, *policy) -> None:
        if self.state() == _State.Running:
            return
        super().start(*policy)
        if isValid(self) and super().state() == _State.Running:     # (a duration of 0 has ended)
            super().pause()
            self._go()

    def stop(self) -> None:
        self._halt()
        super().stop()

    def pause(self) -> None:
        if self._on is not None:
            self._halt()            # (it is paused for Qt already)
        else:
            super().pause()

    def resume(self) -> None:
        if self._on is None and super().state() == _State.Paused:
            self._go()

    def setPaused(self, paused: bool) -> None:  # noqa: N802
        self.pause() if paused else self.resume()

    def state(self) -> QAbstractAnimation.State:
        now = super().state()       # (Stopped: Qt has just ended it, and a slot of `finished` asks)
        return _State.Running if self._on is not None and now == _State.Paused else now

    def setCurrentTime(self, ms: int) -> None:  # noqa: N802
        self._base, self._since = ms, None
        super().setCurrentTime(ms)
        self._ended()

    # -- the clock ----------------------------------------------------------------------------
    def _go(self) -> None:
        self._base, self._since = self.currentTime(), None      # (with the loops that are over)
        self._join(self._screen_rate())

    def _join(self, rate: float) -> None:
        self._on, self._first = _clock(rate), None      # (another clock has another grid)
        self._on.join(self)

    def _halt(self) -> None:
        on, self._on = self._on, None
        if on is not None and isValid(on):
            on.leave(self)

    def _ended(self) -> None:
        if self._on is not None and super().state() == _State.Stopped:      # Qt stopped it at its end
            self._halt()

    def _advance(self, clock: _Clock, now: float, place: int) -> None:
        """A tick of the clock."""
        rate = self._screen_rate()
        if rate != clock.rate:              # another screen, or the screen has another rate
            clock.leave(self)
            self._join(rate)
            return self._move(now, clock.period)
        share = self._share(rate)
        if share > 1:
            if self._first is None:
                self._first, self._last = place, -1
            if (place - self._first) // share == self._last:
                return
            self._last = (place - self._first) // share
        self._move(now, clock.period)

    def _move(self, now: float, period: float) -> None:
        if self._since is None:
            # The first tick is one frame after the start, however long the slot took that started it:
            # Qt begins to count in the event loop too.
            self._since = now - period
        gone = round((now - self._since) * 1000.0)
        if self.direction() == QAbstractAnimation.Direction.Backward:
            gone = -gone
        elif self._base + gone > _MOST_MS and self.totalDuration() < 0:
            self._base, self._since = (self._base + gone) % self.duration(), now    # (12 days)
            gone = 0
        super().setCurrentTime(self._base + gone)
        if isValid(self):
            self._ended()


class FrameAnimation(_AtScreenRate, QVariantAnimation):
    """A ``QVariantAnimation`` at the rate of the screen of ``owner``: a widget, or an object below one
    (see the module text). ``parent`` is its Qt parent, ``owner`` unless given."""


class FrameSequence(_AtScreenRate, QSequentialAnimationGroup):
    """The same for a group, for an animation that has a delay. The group moves its members, so only
    the group itself is started."""
