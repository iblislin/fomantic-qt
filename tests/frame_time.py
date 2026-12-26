# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A time for ``fomantic_qt.frames`` that only the test moves, and a screen with a rate that the test
says. The real timers still count, but no event loop runs meanwhile, so none of them fires."""

from __future__ import annotations

from unittest import mock

from fomantic_qt import frames


class Screen:
    """What ``QWidget.screen()`` gives, as far as ``frames`` asks."""

    def __init__(self, rate: float):
        self.rate = rate

    def refreshRate(self) -> float:  # noqa: N802
        return self.rate


def on_screen(widget, rate: float) -> Screen:
    """Put ``widget`` on a screen with this refresh rate."""
    screen = Screen(rate)
    widget.screen = lambda: screen
    return screen


class FrameTime:
    """``run(seconds)`` fires the timers of the clocks of ``frames`` at the time that each asked for.
    ``late``: how long after that, in seconds: a function of the number of the tick."""

    def __init__(self, case, late=lambda _n: 0.0):
        self.now, self.ticks, self._late, self._due = 100.0, [], late, {}
        for patch in (mock.patch.object(frames, "_clocks", {}),
                      mock.patch.object(frames, "_now", lambda: self.now)):
            patch.start()
            case.addCleanup(patch.stop)
        case.addCleanup(self._end)

    @staticmethod
    def _end() -> None:
        for clock in frames._clocks.values():
            clock._timer.stop()
            clock.deleteLater()

    def _armed(self) -> list:
        """(due, clock) of each clock whose timer runs. A timer that was started again has a new id."""
        out = []
        for clock in frames._clocks.values():
            if clock.running():
                key = clock._timer.timerId()
                if self._due.get(clock, (None,))[0] != key:
                    self._due[clock] = key, self.now + clock._timer.interval() / 1000.0
                out.append((self._due[clock][1], clock))
        return sorted(out, key=lambda pair: pair[0])

    def run(self, seconds: float) -> None:
        end = self.now + seconds
        while (armed := self._armed()) and armed[0][0] <= end:
            due, clock = armed[0]
            self.now = max(self.now, due) + self._late(len(self.ticks))
            self.ticks.append(self.now)
            clock._timer.stop()
            clock.tick()
        self.now = max(self.now, end)
