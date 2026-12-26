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
for no repaint. The clock is the core's (``_endless.Endless``), which stops for a bar that is not on
the screen, and has the rate of that. It has no lower rate here: a stripe is an edge, and 30 frames a
second of it are jumps of two pixels or more in a `fast` bar or on a screen with a scale of 2.
"""

from __future__ import annotations

import functools
import math

from PySide6.QtCore import QPointF
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter
from fomantic_qt._box import rounded
from fomantic_qt._css import colour, ms, px
from fomantic_qt._endless import on_motion_change, reduced_motion
from fomantic_qt._timing import Timing, timing
from fomantic_qt.progress import SPEEDS, TOKENS, Progress

__all__ = ["StripedProgress", "STRIPE_EM", "ROUND_PERIODS"]

STRIPE_EM = 1.0         # the width of a stripe, and of the gap after it, along the bar
ROUND_PERIODS = 2       # how many periods (stripe and gap) one round of the animation covers

# The still picture of a bar with no percentage: `filling` where its block is half grown. The block is in
# the middle and touches neither end, so it cannot be read as a percentage (a determinate bar starts at the
# left end, a full or an empty track is 100 % or 0 %).
STILL_VARIANT, STILL_VALUES = "filling", {"left": 0.0, "width": 1.0, "scale": 0.5, "opacity": 1.0}


@functools.lru_cache(maxsize=16)
def _tile(period: int, height: int, rgba: int) -> QImage:
    """One period of the stripes in device pixels, leaning to the right at 45 degrees. Its left and
    right edges fit together. ``rgba`` is the paint of a stripe."""
    img = QImage(period, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = open_painter(img)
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
    are an error, because the stripes are the animation. ``active`` (True here) and ``set_active()``
    say whether the stripes move or stand where they are; the core's sheen is never drawn.

    The success and error states have no stripes, since nothing goes on any more. With the
    system's reduced motion setting the stripes stand still; a bar with no percentage is then a still
    block in the middle of the track, with stripes: still stripes on the whole track would look like
    100 %. (The core does not read that setting, because Fomantic does not. This bar is not
    Fomantic's.)"""

    _still = _watches_motion = False

    def __init__(self, percent: float = 0.0, label: str = "", active: bool = True,
                 state: str = "default", width: float | None = 300.0, show_percent: bool = True,
                 auto_success: bool = True, size: str = "default", color: str | None = None,
                 parent: QWidget | None = None, *, indeterminate: bool = False,
                 speed: str = "default", text: str = ""):
        _check(indeterminate)
        self._still = bool(indeterminate) and reduced_motion()
        super().__init__(percent, label, active, state, width, show_percent, auto_success, size,
                         color, parent, indeterminate=indeterminate, speed=speed, text=text)

    def set_indeterminate(self, on: bool | None, speed: str | None = None) -> None:
        """True: the bar covers the track and shows no percentage. False: it goes back to the last
        percentage. ``speed`` None keeps the speed. The stripes go on where they are."""
        _check(on)
        self._still = bool(on) and reduced_motion()
        super().set_indeterminate(on, speed)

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
        return self._offset_at(self._loop.currentTime(), ratio)

    def _offset_at(self, clock_ms: int, ratio: float | None = None) -> int:
        duration, period = self._loop.duration(), self.stripe_period(ratio)
        at = self._stripes().curve.valueForProgress(clock_ms % duration / duration)
        return int(at * ROUND_PERIODS * period) % period

    def _stripes(self) -> Timing:
        """One round of the stripes. (A speed that the caller asked for is not configurable.)"""
        return timing("striped_progress.stripes", ms(TOKENS[SPEEDS[self._speed]]), "straight",
                      given=self._speed != "default")

    # -- the core's hooks -------------------------------------------------------------
    def _variant(self) -> str | None:
        # (a bar that has succeeded or failed is whole: its colour says that it is over)
        return STILL_VARIANT if self._still and self.has_stripes() else super()._variant()

    def _values_at(self, clock_ms: int) -> dict[str, float] | None:
        return dict(STILL_VALUES) if self._still else super()._values_at(clock_ms)

    def sheen_values(self) -> None:
        return None

    def _motion_changed(self, *_args) -> None:
        """The user switched reduced motion on or off."""
        still = self._indeterminate is not None and reduced_motion()
        if still != self._still:            # the still block of a bar with no percentage
            self._still = still
            self._restyle()
        self._sync_loop()                   # the stripes of one with a percentage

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
        self._stripes().clock(self._loop)       # (_offset_at applies the curve)
        if runs is not None:
            self._loop.start()
        # no jump: they go on where they were
        self._loop.setCurrentTime(round(at * self._loop.duration()))
        self._runner_ms = self._loop.currentTime()

    def _loop_frame(self) -> None:
        before, self._runner_ms = self._runner_ms, self._loop.currentTime()
        if self._offset_at(before) != self._offset_at(self._runner_ms):
            self.update(self.bar_rect().toAlignedRect())

    def _paint_runner(self, p, s, exposed) -> None:
        if self.has_stripes():
            bar = rounded(self.bar_rect(), s.bar.radius)
            if self._still:                 # the block: the bar scaled from its middle
                x = self.bar_rect().center().x()
                bar = QTransform.fromTranslate(x, 0).scale(self.runner_pose().scale, 1).translate(
                    -x, 0).map(bar)
                p.fillPath(bar, s.runner.colour)
            self._paint_stripes(p, bar)
        self._paint_text(p, s, exposed)

    def _paint_sheen(self, p, s, bar) -> None:
        if self._indeterminate is None and self.has_stripes():  # (else they are under the text)
            self._paint_stripes(p, rounded(bar, s.bar.radius))

    def _paint_stripes(self, p: QPainter, area: QPainterPath) -> None:
        bar = self.bar_rect()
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
        p.fillPath(area, brush)


def _check(indeterminate) -> None:
    if indeterminate is not None and not isinstance(indeterminate, bool):
        raise ValueError("a striped bar has one animation: indeterminate is True or False, "
                         f"got {indeterminate!r}")
