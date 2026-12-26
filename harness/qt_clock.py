# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A clock for the Qt side of tier 4 that only the scenario's steps move.

On the real clock a busy machine changed the result: a scenario waits 450 ms for something that
takes 400 ms, the thread gets no CPU for 60 ms, and the check reads the state before the end. The
browser side has had its own clock for the same reason (``BrowserDriver.pause_time``).

While a ``Clock`` is installed

- **animations** stand still between two steps. Qt puts a started animation in a waiting list and
  hands it to its frame timer with a queued call to ``QAnimationTimer::startAnimations``. An event
  filter holds that call back, so the frame timer never learns of the animation. ``advance`` moves
  it with ``setCurrentTime``, as the browser driver does with ``Animation.currentTime``. (Qt's own
  ``QAnimationDriver`` would do it, but PySide6 6.12 does not have it.) A ``FrameAnimation`` has the
  clock of ``fomantic_qt.frames`` and not Qt's; that one is held too.
- **timers** (``QTimer.start``, ``QTimer.singleShot``) that Python starts are kept in a list and fire
  when ``advance`` reaches their time. A timer of 0 ms stays a real one: it means "at the next turn
  of the event loop" and has no duration.

``advance`` goes from one due time to the next one, so a timer fires and an animation ends at
exactly its time. A component that is too slow or too fast by more than the margin of a check
therefore fails that check on every machine.

What this cannot move: a time that a component reads by itself (``time.monotonic``, ``QElapsedTimer``)
and a timer that C++ starts. ``tests/test_qt_clock.py`` looks for the first kind in the library.
"""

from __future__ import annotations

import itertools

from PySide6.QtCore import (QAbstractAnimation, QCoreApplication, QEvent, QMetaObject, QObject, Qt,
                            QTimer)
from shiboken6 import isValid

from fomantic_qt import frames

TICK_MS = 10        # the longest step between two frames (BrowserDriver.TICK_MS)
MAX_TURNS = 1000    # at one moment: more is a timer or an animation that starts itself for ever

_RUNNING = QAbstractAnimation.State.Running


class _Hold(QObject):
    """Holds back the call that would hand started animations to Qt's frame timer."""

    held = None

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if (event.type() == QEvent.Type.MetaCall
                and obj.metaObject().className() == "QAnimationTimer"):
            self.held = obj
            return True
        return False


class _Entry:
    def __init__(self, due: float, order: int, fire, context=None):
        self.due, self.order, self.fire, self.context = due, order, fire, context


class Clock:
    """``install()`` before the page is built, ``uninstall()`` after it is destroyed."""

    _installed: Clock | None = None

    def __init__(self):
        self.now = 0.0
        self._entries: dict[object, _Entry] = {}    # a QTimer, or a number for a singleShot
        self._order = itertools.count()
        self._hold = self._original = None

    # -- in and out ----------------------------------------------------------

    def install(self) -> None:
        if Clock._installed is not None:
            raise RuntimeError("a clock is installed already; close the previous ScenarioPage")
        self.turn()             # what is queued now belongs to Qt's own clock
        Clock._installed = self
        frames._hold(True)
        self._hold = _Hold()
        QCoreApplication.instance().installEventFilter(self._hold)
        self._original = {name: QTimer.__dict__[name]
                          for name in ("start", "stop", "isActive", "remainingTime", "singleShot")}
        clock = self
        QTimer.start = lambda timer, *ms: clock._start(timer, *ms)
        QTimer.stop = lambda timer: clock._stop(timer)
        QTimer.isActive = lambda timer: clock._is_active(timer)
        QTimer.remainingTime = lambda timer: clock._remaining(timer)
        QTimer.singleShot = staticmethod(lambda ms, *args: clock._single_shot(ms, *args))

    def uninstall(self) -> None:
        if Clock._installed is not self:
            return
        Clock._installed = None
        for name, original in self._original.items():
            setattr(QTimer, name, original)
        self._entries.clear()
        QCoreApplication.instance().removeEventFilter(self._hold)
        if self._hold.held is not None:
            # What was held back happens now, or no later animation of the process would run.
            QMetaObject.invokeMethod(self._hold.held, "startAnimations",
                                     Qt.ConnectionType.QueuedConnection)
            QCoreApplication.processEvents()
        frames._hold(False)

    # -- what replaces QTimer's methods ----------------------------------------

    def _start(self, timer: QTimer, *ms) -> None:
        if ms:
            timer.setInterval(ms[0])
        self._stop(timer)
        if timer.interval() <= 0:
            self._original["start"](timer)
        else:
            self._entries[timer] = _Entry(self.now + timer.interval(), next(self._order), None)

    def _stop(self, timer: QTimer) -> None:
        self._entries.pop(timer, None)
        self._original["stop"](timer)

    def _is_active(self, timer: QTimer) -> bool:
        return timer in self._entries or self._original["isActive"](timer)

    def _remaining(self, timer: QTimer) -> int:
        entry = self._entries.get(timer)
        return self._original["remainingTime"](timer) if entry is None else round(entry.due - self.now)

    def _single_shot(self, ms, *args) -> None:
        """``singleShot(ms, slot)`` and ``singleShot(ms, context, slot)``."""
        if not isinstance(ms, (int, float)) or len(args) not in (1, 2) or not callable(args[-1]):
            raise TypeError(f"the clock of tier 4 does not know this singleShot: {(ms, *args)!r}")
        if ms <= 0:
            self._original["singleShot"].__func__(ms, *args)
            return
        order = next(self._order)
        self._entries[order] = _Entry(self.now + ms, order, args[-1],
                                      args[0] if len(args) == 2 else None)

    # -- time ------------------------------------------------------------------

    def animations(self) -> list[QAbstractAnimation]:
        """The running animations; a group moves its members itself."""
        return [a for a in QCoreApplication.instance().findChildren(QAbstractAnimation)
                if a.group() is None and a.state() == _RUNNING]

    @staticmethod
    def _left(animation: QAbstractAnimation) -> float:
        if animation.direction() == QAbstractAnimation.Direction.Backward:
            return animation.currentTime()
        total = animation.totalDuration()
        return float("inf") if total < 0 else total - animation.currentTime()

    def _next_step(self, end: float) -> float:
        """How far to go now: to the next due time, at most one tick, not above ``end``."""
        due = [e.due - self.now for e in self._entries.values()]
        left = [self._left(a) for a in self.animations()]
        return max(0.0, min([TICK_MS, end - self.now, *due, *left]))

    def _fire_due(self) -> bool:
        due = sorted((e.due, e.order, key) for key, e in self._entries.items() if e.due <= self.now)
        for _due, order, key in due:
            entry = self._entries.get(key)
            if entry is None or entry.order != order:
                continue                    # an earlier one of this moment stopped or started it
            del self._entries[key]
            if entry.fire is not None:      # a singleShot
                if entry.context is None or isValid(entry.context):
                    entry.fire()
            elif isValid(key):
                if not key.isSingleShot():
                    self._entries[key] = _Entry(entry.due + key.interval(), next(self._order), None)
                key.timeout.emit()
        return bool(due)

    @staticmethod
    def turn() -> None:
        """One turn of the event loop, with the deferred deletes that QTest.qWait delivers too."""
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def advance(self, ms: float) -> None:
        """Let ``ms`` pass for every timer and every animation."""
        end, still = self.now + round(ms), 0
        self.turn()
        while self.now < end:
            step = self._next_step(end)
            still = 0 if step else still + 1
            if still > MAX_TURNS:
                raise RuntimeError(f"time stands still at {self.now:g} ms: a timer or an animation "
                                   f"without a duration starts itself again")
            running = self.animations()
            self.now += step
            for a in running:
                if isValid(a) and a.state() == _RUNNING:
                    forward = a.direction() == QAbstractAnimation.Direction.Forward
                    a.setCurrentTime(round(a.currentTime() + (step if forward else -step)))
            self._fire_due()
            self.turn()
