# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A progress bar with diagonal stripes that move to the right (#57).

Fomantic has no striped bar. ``StripedProgress`` is the core ``Progress`` with stripes drawn on its
bar: the track, the bar's colour, height, radius and transitions, the texts, the states and the
indeterminate state (the bar on the whole track, no percentage) are the core's own.

Everything the stripes are made of is the core's too. Their paint is the active sheen's, white at
``activePulseMaxOpacity``, so they are a lighter tone of any bar colour. A stripe and the gap after
it are 1 em each, at 45 degrees, and one round of the animation (``SPEEDS``: 2 s, slow 4 s, fast 1 s)
moves them by ``ROUND_PERIODS`` periods, so the last frame of a round is the first one of the next.

Cost: unlike a sliding block, moving stripes change the whole bar in each frame. Two things keep
that cheap. The stripes are one small tile, drawn once for each device pixel ratio and em and then
used as a brush. And they move by whole device pixels: a frame that would not move them by one asks
for no repaint. The clock is the core's (``_endless.Endless``: at most 30 frames a second, none for
a bar that is not on the screen).
"""

from __future__ import annotations

import functools
import math

from PySide6.QtCore import QPointF
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

from fomantic_qt._box import rounded
from fomantic_qt._css import colour, ms, px
from fomantic_qt._endless import on_motion_change, reduced_motion
from fomantic_qt.progress import SPEEDS, TOKENS, Progress

__all__ = ["StripedProgress", "STRIPE_EM", "ROUND_PERIODS"]

STRIPE_EM = 1.0         # the width of a stripe, and of the gap after it, along the bar
ROUND_PERIODS = 2       # how many periods (stripe and gap) one round of the animation covers


@functools.lru_cache(maxsize=16)
def _tile(period: int, height: int, rgba: int) -> QImage:
    """One period of the stripes in device pixels, leaning to the right at 45 degrees. Its left and
    right edges fit together. ``rgba`` is the paint of a stripe."""
    img = QImage(period, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor.fromRgba(rgba))
    p.setPen(QColor(0, 0, 0, 0))
    x = -math.ceil(height / period) * period
    while x < period:
        p.drawPolygon(QPolygonF([QPointF(x, height), QPointF(x + period / 2, height),
                                 QPointF(x + period / 2 + height, 0), QPointF(x + height, 0)]))
        x += period
    p.end()
    return img


class StripedProgress(Progress):
    """The core ``Progress`` with moving diagonal stripes (see the module).

    Takes the core's arguments with two differences. ``indeterminate`` is True or False: the bar
    then covers the whole track and shows no percentage; the names of the core's four animations
    are an error, because the stripes are the animation. ``active`` (True here) says whether the
    stripes move; the core's sheen is never drawn.

    The success and error states have no stripes, since nothing goes on any more. With the
    system's reduced motion setting the stripes stand still."""

    def __init__(self, percent: float = 0.0, label: str = "", active: bool = True,
                 state: str = "default", width: float | None = 300.0, show_percent: bool = True,
                 auto_success: bool = True, size: str = "default", color: str | None = None,
                 parent: QWidget | None = None, *, indeterminate: bool = False,
                 speed: str = "default", text: str = ""):
        _check(indeterminate)
        super().__init__(percent, label, active, state, width, show_percent, auto_success, size,
                         color, parent, indeterminate=indeterminate, speed=speed, text=text)

    def set_indeterminate(self, on: bool | None, speed: str | None = None) -> None:
        """True: the bar covers the track and shows no percentage. False: it goes back to the last
        percentage. ``speed`` None keeps the speed. The stripes go on where they are."""
        _check(on)
        super().set_indeterminate(on, speed)

    def set_active(self, active: bool) -> None:
        """Let the stripes move, or stop them where they are."""
        if active != self.active:
            self.active = active
            self._sync_loop()

    # -- the stripes ------------------------------------------------------------------
    def has_stripes(self) -> bool:
        return self._state == "default"

    def stripe_period(self, ratio: float | None = None) -> int:
        """The width of a stripe and its gap in device pixels: a whole number, so that the tile
        repeats without a seam. ``ratio`` is the device pixel ratio (default: the widget's)."""
        em = px(TOKENS["tiny" if self.size_name == "tiny" else "emSize"])
        return max(2, round(2 * STRIPE_EM * em * (ratio or self.devicePixelRatioF())))

    def stripe_offset(self, ratio: float | None = None) -> int:
        """How far the stripes have moved in the frame shown, in device pixels (0..period)."""
        return self._offset_at(self._shown_ms(), ratio)

    def _offset_at(self, clock_ms: int, ratio: float | None = None) -> int:
        duration, period = self._loop.duration(), self.stripe_period(ratio)
        return int(clock_ms % duration / duration * ROUND_PERIODS * period) % period

    # -- the core's hooks -------------------------------------------------------------
    def _variant(self) -> str | None:
        return self._indeterminate          # (reduced motion has no picture of its own here)

    def sheen_values(self) -> None:
        return None

    def _motion_changed(self, *_args) -> None:
        self._sync_loop()

    def _sync_loop(self) -> None:
        if not self._watches_motion:
            self._watches_motion = True
            on_motion_change(self._motion_changed)
        moves = self.active and self.has_stripes() and not reduced_motion()
        runs = ("stripes", self._speed) if moves else None
        if runs == self._loop_runs:
            return
        at = self._loop.currentTime() % self._loop.duration() / self._loop.duration()
        self._loop_runs = runs
        self._loop.stop()
        duration = round(ms(TOKENS[SPEEDS[self._speed]]))
        self._loop.setDuration(duration)
        if runs is not None:
            self._loop.start()
        self._loop.setCurrentTime(round(at * duration))     # no jump: they go on where they were
        self._runner_ms = self._loop.currentTime()

    def _loop_frame(self) -> None:
        before, self._runner_ms = self._runner_ms, self._loop.currentTime()
        if self._offset_at(before) != self._offset_at(self._runner_ms):
            self.update(self.bar_rect().toAlignedRect())

    def _paint_runner(self, p, s, exposed) -> None:
        self._paint_stripes(p, s, exposed)
        self._paint_text(p, s, exposed)

    def _paint_sheen(self, p, s, bar) -> None:
        if self._indeterminate is None:     # (else they are under the text already)
            self._paint_stripes(p, s, None)

    def _paint_stripes(self, p: QPainter, s, exposed) -> None:
        bar = self.bar_rect()
        if not self.has_stripes() or bar.width() <= 0 or (
                exposed is not None and not exposed.meets(bar)):
            return
        paint = colour(TOKENS["activePulseColor"])
        paint.setAlphaF(float(TOKENS["activePulseMaxOpacity"]))
        to_device = p.deviceTransform()
        dpr = to_device.m11()               # (what is painted on: a grab can have its own ratio)
        tile = _tile(self.stripe_period(dpr), math.ceil(bar.height() * dpr) + 1, paint.rgba())
        # The tile lies on whole device pixels: at a ratio of 1.25 the bar's corner may not.
        corner = to_device.map(bar.topLeft())
        shift = QPointF(round(corner.x()) - corner.x() + self.stripe_offset(dpr),
                        round(corner.y()) - corner.y()) / dpr
        brush = QBrush(tile)
        brush.setTransform(QTransform.fromTranslate(bar.left() + shift.x(), bar.top() + shift.y())
                           .scale(1 / dpr, 1 / dpr))
        p.fillPath(rounded(bar, s.bar.radius), brush)


def _check(indeterminate) -> None:
    if indeterminate is not None and not isinstance(indeterminate, bool):
        raise ValueError("a striped bar has one animation: indeterminate is True or False, "
                         f"got {indeterminate!r}")
