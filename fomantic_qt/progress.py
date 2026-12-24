# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.progress`: the bar, its percentage text, the label below, the
active sheen, the success / error states and the 15 bar colours (`ui primary progress`,
`ui blue progress`, ...).

Behaviour follows the progress module's defaults: the percentage text is
``{percent}%`` and ``autoSuccess`` turns a bar that reaches 100 % into the
success state. ``set_percent`` animates the width as the CSS transition does.

A colour sets the bar's background (`.ui.<colour>.progress .bar`). The success and error
states win over it (`.ui.ui.progress.success .bar` has the higher specificity), and the label,
the percentage text and the sheen are the plain bar's. The colour values are the text module's
(``text.TOKENS``): one table of the site's colours, which progress.css and text.css both read.

``indeterminate`` is `.ui.indeterminate.progress`, the bar of a task that reports no percentage,
with its four animations (``INDETERMINATE``) and the speeds `slow` and `fast`. The bar is then as
wide as the track and a runner (the CSS's `.bar::before`) moves in it. ``KEYFRAMES`` holds the
`@keyframes` of progress.css.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, QSize, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QRegion
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import while_alive
from fomantic_qt._box import (Box, BoxWidget, Exposed, LayoutWidth, baseline, draw_text, font,
                              lengths_of, paint_box, rounded, text_width)
from fomantic_qt._css import Track, bezier_of, colour, ms, px
from fomantic_qt._timing import Timing, timing
from fomantic_qt._endless import Endless, on_motion_change, reduced_motion
from fomantic_qt.text import COLOURS, TOKENS as _TEXT_TOKENS, colour_token

__all__ = ["Progress", "TOKENS", "TRANSITIONS", "COLOURS", "INDETERMINATE", "SPEEDS", "KEYFRAMES",
           "resolve", "bar_width", "label_font_weight", "runner_values"]

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "lineHeight": "19.999px",            # site @lineHeight 1.4285em (the label's line)
    "background": "rgba(0, 0, 0, 0.1)",
    "borderRadius": "4px",               # @defaultBorderRadius
    "barHeight": "24.5px",               # 1.75em
    "barBackground": "#888888",
    "barTransitionDuration": "100ms",
    "barTransitionEasing": "ease",
    "barMinWidth": "35px",               # 2.5em
    "progressSize": "13px",              # 0.92857143em
    "progressRight": "7px",              # 0.5em (of the 13 px text: 6.5)
    "progressColor": "rgba(255, 255, 255, 0.7)",
    "progressFontWeight": "bold",
    "labelColor": "rgba(0, 0, 0, 0.87)",
    "labelFontWeight": "bold",
    "labelOffset": "2.8px",              # 0.2em
    "activePulseColor": "#ffffff",
    "activePulseMaxOpacity": "0.3",
    "activePulseDuration": "2000ms",
    "successColor": "#21ba45",
    "errorColor": "#db2828",
    "successHeaderColor": "#1a531b",
    "errorHeaderColor": "#912d2b",
    # `.ui.tiny.progress { font-size: @tiny }` (12/14 rem) and `.bar { height: @tinyBarHeight }`
    # (0.5em, held here at the 14-px design em like every other em length of this table; the
    # tiny em scales it).
    "tiny": "12px",
    "tinyBarHeight": "7px",
    # `.ui.indeterminate.progress .bar::before`: the white of the pulse, the time of one round
    # (plain, `.slow`, `.fast`), and the dark text of the sliding and the swinging bar.
    "indeterminatePulseColor": "#ffffff",
    "indeterminatePulseDuration": "2000ms",
    "indeterminatePulseDurationSlow": "4000ms",
    "indeterminatePulseDurationFast": "1000ms",
    "invertedProgressColor": "#1b1c1d",
    # `.ui.<colour>.progress .bar { background-color: @colors[<colour>][color] }`: the site's
    # colours, read from the text module's table (primaryColor, secondaryColor, red, ... black)
    # rather than typed a second time; tier 1 resolves each of them in progress's own LESS scope.
    **{colour_token(c): _TEXT_TOKENS[colour_token(c)] for c in COLOURS},
}

# `.ui.progress .bar { transition: width, background-color }` (@barTransition).
TRANSITIONS: list[dict] = [
    {"property": p, "duration": "barTransitionDuration", "easing": "barTransitionEasing",
     "delay_ms": 0.0}
    for p in ("width", "background-color")
]
# `@keyframes progress-active`, run `2s ease infinite` (@activePulseDuration,
# @defaultEasing): opacity max -> 0 and scale(0, 1) -> scale(1).
SHEEN_EASING = "defaultEasing"
# The sheen takes 2 s to cross the bar: 30 frames a second show it as well as 60 do, and each frame
# also repaints every widget under the bar.
SHEEN_FRAME_MS = 33
STATES = ("default", "success", "error")
SIZES = ("default", "tiny")
# `.ui.indeterminate.progress`: `progress-pulsating` with no further class, else the class's own.
INDETERMINATE = ("pulsating", "sliding", "swinging", "filling")
SPEEDS = {"default": "indeterminatePulseDuration", "slow": "indeterminatePulseDurationSlow",
          "fast": "indeterminatePulseDurationFast"}

# `@keyframes progress-<name>`: property -> ((offset, value), ...). ``left`` and ``width`` are parts
# of the bar's width, ``scale`` is the horizontal one, from the centre. An offset the CSS does not
# name for a property is not here: the browser interpolates over it. An end the CSS leaves out
# (filling's opacity at 0 %, its transform at 100 %) is the element's own value, 1.
KEYFRAMES: dict[str, dict[str, tuple[tuple[float, float], ...]]] = {
    "pulsating": {"scale": ((0.0, 0.0), (1.0, 1.0)), "opacity": ((0.0, 0.7), (1.0, 0.0))},
    "sliding": {"left": ((0.0, -0.25), (1.0, 1.0)),
                "width": ((0.0, 0.1), (0.5, 0.7), (1.0, 0.1))},
    "swinging": {"left": ((0.0, -0.25), (0.5, 1.0), (1.0, -0.25)),
                 "width": ((0.0, 0.1), (0.25, 0.7), (0.5, 0.1), (0.65, 0.7), (1.0, 0.1))},
    "filling": {"scale": ((0.0, 0.0), (0.8, 1.0), (1.0, 1.0)),
                "opacity": ((0.0, 1.0), (0.8, 1.0), (1.0, 0.0))},
}
_REST = {"left": 0.0, "width": 1.0, "scale": 1.0, "opacity": 1.0}


def _between() -> QEasingCurve:
    """The timing function between two keyframes (`2s ease infinite`)."""
    return timing("progress.runner", ms(TOKENS["indeterminatePulseDuration"]),
                  TOKENS["defaultEasing"]).curve


# With reduced motion every variant is this one still picture: `filling` where its block is half
# grown. The block is in the middle and touches neither end, so it cannot be read as a percentage
# (a determinate bar starts at the left end, a full or an empty track is 100 % or 0 %).
STILL_VARIANT, STILL_VALUES = "filling", {**_REST, "scale": 0.5}


def runner_values(name: str, at: float) -> dict[str, float]:
    """``left``, ``width``, ``scale`` and ``opacity`` of the runner of the animation ``name`` at
    ``at`` (0..1) of one round. CSS eases between each two keyframes of a property."""
    out, ease = dict(_REST), _between()
    for prop, frames in KEYFRAMES[name].items():
        for (t0, v0), (t1, v1) in zip(frames, frames[1:]):
            if at <= t1:
                out[prop] = v0 + (v1 - v0) * ease.valueForProgress((at - t0) / (t1 - t0))
                break
    return out


@dataclass
class Runner:
    """What moves in an indeterminate bar (`.bar::before`)."""
    colour: QColor
    timing: Timing

    @property
    def duration_ms(self) -> float:
        return self.timing.ms


@dataclass(frozen=True)
class RunnerPose:
    """The runner at one moment: its box on whole pixels, the horizontal scale it is drawn with,
    and its opacity."""
    rect: QRectF
    scale: float
    opacity: float

    def visible(self) -> bool:
        return self.rect.width() > 0 and self.scale > 0 and self.opacity > 0

    def drawn(self) -> QRectF:
        w = self.rect.width() * self.scale
        return QRectF(self.rect.center().x() - w / 2, self.rect.top(), w, self.rect.height())


@dataclass
class Sheen:
    colour: QColor
    max_opacity: float
    timing: Timing

    @property
    def duration_ms(self) -> float:
        return self.timing.ms

    @property
    def easing(self) -> str:
        return self.timing.easing

    def at(self, eased: float) -> tuple[float, float]:
        """(opacity, horizontal scale) at an eased keyframe progress 0..1."""
        return self.max_opacity * (1.0 - eased), eased


@dataclass
class ProgressStyle:
    track: Box
    bar: Box
    bar_height: float
    min_bar_width: float
    percent_font_px: float
    percent_weight: int
    percent_color: QColor
    percent_right: float
    label: Box
    label_offset: float
    line_height: float
    sheen: Sheen | None
    runner: Runner | None = None


_WEIGHTS = {"bold": 700, "normal": 400}


def label_font_weight() -> int:
    """The weight of ``.ui.progress > .label`` now: the ``labelFontWeight`` variable (bold, or what
    ``configure(variables=...)`` set)."""
    return _WEIGHTS[TOKENS["labelFontWeight"]]


def resolve(state: str = "default", active: bool = False, size: str = "default",
            color: str | None = None, indeterminate: str | None = None,
            speed: str = "default") -> ProgressStyle:
    """progress.css for one state, size and colour, flattened. success / error stop the sheen
    (`.ui.ui.progress.success .bar::after { animation: none }`).

    ``color`` (one of ``COLOURS``, or None for the plain grey bar) is `.ui.<colour>.progress
    .bar`: it replaces the default bar background, and the success and error states, which are
    declared with ``.ui.ui``, replace it in turn.

    ``size="tiny"`` is `.ui.tiny.progress`: its font-size is ``@tiny`` and every em length
    below it (the bar's min-width, the percentage text and its offset, the label's offset) is
    that em; the bar's height is ``@tinyBarHeight``. Lengths in rem or px (the radius, the
    label's inherited line height) do not change.

    ``indeterminate`` (one of ``INDETERMINATE``, or None) adds the runner, which takes
    ``SPEEDS[speed]`` for one round. A pulsating bar keeps its background and the runner is white.
    In the other three the runner has the bar's colour and the bar is as pale as the track, in the
    success and error states too (`.ui.sliding.indeterminate.progress .bar` comes after
    `.ui.ui.progress.success .bar`); no state stops the runner. The CSS gives the runner of such a
    bar with no colour no background at all, so a browser shows an empty track. Here it has the
    plain bar's grey."""
    T = TOKENS
    if state not in STATES:
        raise ValueError(f"unknown progress state {state!r}")
    if size not in SIZES:
        raise ValueError(f"unknown progress size {size!r}")
    if color is not None and color not in COLOURS:
        raise ValueError(f"unknown progress colour {color!r}, expected one of {COLOURS}")
    _check_indeterminate(indeterminate, speed)
    r = px(T["borderRadius"])
    design_em = px(T["emSize"])
    em = px(T["tiny"]) if size == "tiny" else design_em
    k = em / design_em           # an em length of the 14-px design, in this size's em
    track = Box(background=colour(T["background"]), color=colour(T["labelColor"]), radius=r,
                font_px=em, font_weight=400)
    plain = T["barBackground"] if color is None else T[colour_token(color)]
    bar_bg = {"default": plain, "success": T["successColor"], "error": T["errorColor"]}[state]
    runner = None
    percent_color = T["progressColor"]
    # (a speed that the caller asked for is not configurable: `slow` stays slower than the default)
    round_timing = timing("progress.runner", ms(T[SPEEDS[speed]]), T["defaultEasing"],
                          given=speed != "default")
    if indeterminate == "pulsating":
        runner = Runner(colour(T["indeterminatePulseColor"]), round_timing)
    elif indeterminate is not None:
        runner = Runner(colour(plain), round_timing)
        bar_bg = T["background"]
        if indeterminate != "filling":
            percent_color = T["invertedProgressColor"]
    bar = Box(background=colour(bar_bg), color=colour(T["labelColor"]), radius=r, font_px=em,
              font_weight=400)
    label_colour = {"default": T["labelColor"], "success": T["successHeaderColor"],
                    "error": T["errorHeaderColor"]}[state]
    label = Box(background=QColor(0, 0, 0, 0), color=colour(label_colour), font_px=em,
                font_weight=_WEIGHTS[T["labelFontWeight"]])
    pfont = px(T["progressSize"]) * k
    bar_height = px(T["tinyBarHeight" if size == "tiny" else "barHeight"]) * k
    sheen = None
    if active and state == "default":
        sheen = Sheen(colour(T["activePulseColor"]), float(T["activePulseMaxOpacity"]),
                      timing("progress.sheen", ms(T["activePulseDuration"]), T[SHEEN_EASING]))
    return ProgressStyle(track, bar, bar_height, px(T["barMinWidth"]) * k, pfont,
                         _WEIGHTS[T["progressFontWeight"]], colour(percent_color),
                         px(T["progressRight"]) * pfont / design_em, label,
                         px(T["labelOffset"]) * k, px(T["lineHeight"]), sheen, runner)


def _animation(value: str | bool | None) -> str | None:
    """The name for an ``indeterminate`` argument: True is Fomantic's default, `ui indeterminate
    progress` with no further class; False is None."""
    if isinstance(value, bool):
        return INDETERMINATE[0] if value else None
    return value


def _check_indeterminate(name: str | None, speed: str) -> None:
    if name is not None and name not in INDETERMINATE:
        raise ValueError(f"unknown indeterminate animation {name!r}, expected one of "
                         f"{INDETERMINATE} or None")
    if speed not in SPEEDS:
        raise ValueError(f"unknown progress speed {speed!r}, expected one of {tuple(SPEEDS)}")


def bar_width(track_width: float, percent: float, min_width: float) -> float:
    """The bar's used width: percent of the track, at least min-width (a bar
    with its percentage text is not :empty), never wider than the track."""
    return min(max(track_width * percent / 100.0, min_width), track_width)


def _snap(v: float) -> float:
    """Chromium paints a box edge at the nearest whole pixel (half up)."""
    return float(math.floor(v + 0.5))


def _changed(a: RunnerPose, b: RunnerPose, bar: QRectF, radius: float) -> QRegion:
    """The part of ``bar`` where the runner at ``b`` paints another picture than at ``a``."""
    def area(pose: RunnerPose) -> QRect:
        if not pose.visible():
            return QRect()
        return pose.drawn().adjusted(-1, 0, 1, 0).intersected(bar).toAlignedRect()

    if a == b:
        return QRegion()
    ra, rb = area(a), area(b)
    out = QRegion(ra) + QRegion(rb)
    if a.opacity == b.opacity and not ra.isEmpty() and not rb.isEmpty():
        # the inside of both, clear of the rounded ends, keeps its colour
        k = math.ceil(radius) + 2
        inside = ra.intersected(rb).adjusted(k, 0, -k, 0)
        if inside.width() > 0:
            out -= QRegion(inside)
    return out


class Progress(BoxWidget):
    """`.ui.progress` with a percentage text in the bar and an optional label.

    ``size="tiny"`` is `.ui.tiny.progress`, a 6 px bar; pass ``show_percent=False`` for the
    bar with no text (an empty `.bar`, which has no min-width).

    ``color`` is one of ``COLOURS`` (`ui primary progress`, `ui blue progress`, ...) or None, the
    plain grey bar. The success and error states win over it, and ``set_color`` changes it later
    (the background transitions, as a class change does in a browser).

    ``width=None``: the track takes the width its layout gives (see ``_box.LayoutWidth``).

    ``indeterminate`` is for a task that reports no percentage: True (`pulsating`, Fomantic's
    default), one of ``INDETERMINATE``, or None. ``speed`` is one of ``SPEEDS``;
    ``set_indeterminate`` changes both later. The bar then shows
    ``text`` in its middle and no percentage. ``percent()`` keeps the last value, and the bar goes
    back to it when the state ends."""

    _width = LayoutWidth()

    def __init__(self, percent: float = 0.0, label: str = "", active: bool = False,
                 state: str = "default", width: float | None = 300.0, show_percent: bool = True,
                 auto_success: bool = True, size: str = "default", color: str | None = None,
                 parent: QWidget | None = None, *, indeterminate: str | bool | None = None,
                 speed: str = "default", text: str = ""):
        super().__init__(parent)
        if state not in STATES:
            raise ValueError(f"unknown progress state {state!r}")
        if size not in SIZES:
            raise ValueError(f"unknown progress size {size!r}")
        if color is not None and color not in COLOURS:
            raise ValueError(f"unknown progress colour {color!r}, expected one of {COLOURS}")
        indeterminate = _animation(indeterminate)
        _check_indeterminate(indeterminate, speed)
        self._indeterminate,self._speed, self._text = indeterminate, speed, text
        self._still = indeterminate is not None and reduced_motion()
        self._watches_motion = False
        self.size_name = size
        self.color_name = color
        self._percent, self.label_text, self.active = float(percent), label, active
        self._state, self._width = state, width
        self.show_percent, self.auto_success = show_percent, auto_success
        s = self.style_now()
        below = s.label_offset + round(s.line_height) if label else 0.0
        self.margins = (0.0, 0.0, float(math.ceil(below)), 0.0)
        self._tracks = {
            t["property"]: Track(self, t["property"], value,
                                 timing(f"progress.{t['property']}", ms(TOKENS[t["duration"]]),
                                        TOKENS[t["easing"]]), changed)
            for t, value, changed in ((TRANSITIONS[0], self._target_width(), self._update_if_changed),
                                      (TRANSITIONS[1], s.bar.background, self.update))
        }
        self._shown_look: tuple | None = None
        # One clock for the sheen and the runner: a bar with both has one frame for both.
        self._loop = Endless(self, timing("progress.sheen", ms(TOKENS["activePulseDuration"]),
                                          TOKENS[SHEEN_EASING]), self._loop_frame,
                             interval_ms=SHEEN_FRAME_MS)
        self._loop_runs: tuple | None = None    # what the clock is set for
        self._runner_ms = 0                     # the clock's time in the frame last asked for
        self._sync_loop()

    # -- state / API --------------------------------------------------------
    def state(self) -> str:
        return self._state

    def percent(self) -> float:
        return self._percent

    def percent_text(self) -> str:
        """The percentage text; empty in the indeterminate state, which has no percentage."""
        return "" if self._indeterminate is not None else f"{round(self._percent)}%"

    def style_now(self) -> ProgressStyle:
        return resolve(self._state, self.active, self.size_name, self.color_name,
                       self._variant(), self._speed)

    def _lengths(self) -> ProgressStyle:
        """The style to read lengths and fonts from: they depend on the size alone, and a layout
        asks for them many times (``_box.lengths_of``). Read it only, and no colour."""
        return lengths_of(self, Progress, resolve, (TOKENS,), size=self.size_name)

    def _variant(self) -> str | None:
        """The animation whose look the bar has now."""
        return STILL_VARIANT if self._still else self._indeterminate

    def indeterminate(self) -> str | None:
        return self._indeterminate

    def speed(self) -> str:
        return self._speed

    def set_indeterminate(self, name: str | bool | None, speed: str | None = None) -> None:
        """Start the animation ``name`` (one of ``INDETERMINATE``, or True for `pulsating`), or
        with None or False go back to the last percentage. ``speed`` None keeps the speed. The
        bar's width and background transition over 100 ms, as after a class change in a browser."""
        name = _animation(name)
        speed = self._speed if speed is None else speed
        _check_indeterminate(name, speed)
        if (name, speed) == (self._indeterminate, self._speed):
            return
        self._indeterminate, self._speed = name, speed
        self._still = name is not None and reduced_motion()
        self._restyle()
        if self.follows_layout() and self._text:
            self.updateGeometry()               # (the text counts in the natural width)

    def text(self) -> str:
        return self._text

    def set_text(self, text: str) -> None:
        """The text in the middle of an indeterminate bar (a determinate one shows its
        percentage)."""
        if text == self._text:
            return
        self._text = text
        if self._indeterminate is not None:
            self._update_if_changed()
            if self.follows_layout():
                self.updateGeometry()

    def _restyle(self) -> None:
        self._tracks["width"].retarget(self._target_width())
        self._tracks["background-color"].retarget(self.style_now().bar.background)
        self._sync_loop()
        self._update_if_changed()

    def _motion_changed(self, *_args) -> None:
        """The user switched reduced motion on or off."""
        still = self._indeterminate is not None and reduced_motion()
        if still != self._still:
            self._still = still
            self._restyle()

    def color(self) -> str | None:
        return self.color_name

    def set_color(self, color: str | None) -> None:
        """Change the bar's colour (None: the plain grey bar). The background transitions over
        100 ms; in the success and error states, which win over a colour, nothing changes."""
        if color is not None and color not in COLOURS:
            raise ValueError(f"unknown progress colour {color!r}, expected one of {COLOURS}")
        self.color_name = color
        self._tracks["background-color"].retarget(self.style_now().bar.background)
        self.update()

    def set_active(self, active: bool) -> None:
        """Start or stop the sheen (`.ui.active.progress`): the bar of a task that goes on. The
        success and error states show none; it comes back with the default state."""
        if bool(active) != self.active:
            self.active = bool(active)
            self._sync_loop()
            self._update_if_changed()

    def set_percent(self, value: float) -> None:
        """Move the bar (animated, as the width transition) and apply autoSuccess."""
        self._percent = min(max(float(value), 0.0), 100.0)
        if self.auto_success and self._percent >= 100.0 and self._state == "default":
            self._state = "success"
        s = self.style_now()
        self._tracks["width"].retarget(self._target_width())
        self._tracks["background-color"].retarget(s.bar.background)
        self._sync_loop()
        self._update_if_changed()

    def set_state(self, state: str) -> None:
        if state not in STATES:
            raise ValueError(f"unknown progress state {state!r}")
        self._state = state
        self._tracks["background-color"].retarget(self.style_now().bar.background)
        self._sync_loop()
        self._update_if_changed()

    def _look(self) -> tuple:
        """What the picture depends on, but for the position of the sheen and the runner and the
        background's fade (they ask for their own repaints)."""
        return (self.bar_rect().width(), self.percent_text(), self.show_percent, self._state,
                self.active, self.color_name, self.size_name, self.label_text,
                self._variant(), self._speed, self._text if self._indeterminate else "")

    def _update_if_changed(self) -> None:
        """Repaint if the picture is another one than at the last call. The bar's edge is on whole
        pixels, so most reports of a slow download, and most frames of the width transition each of
        them starts, change nothing."""
        look = self._look()
        if look != self._shown_look:
            self._shown_look = look
            self.update()

    def track(self, prop: str) -> Track:
        return self._tracks[prop]

    def loop_animation(self) -> QVariantAnimation:
        """The clock of the sheen and of the indeterminate animation."""
        return self._loop

    sheen_animation = loop_animation

    def animations(self) -> list:
        return [t.anim for t in self._tracks.values()] + [self._loop]

    def _sync_loop(self) -> None:
        """Start, stop or set the clock for what moves now."""
        s = self.style_now()
        if s.runner is not None:
            if not self._watches_motion:
                self._watches_motion = True
                on_motion_change(self._motion_changed)
            runs = None if self._still else (self._indeterminate, self._speed)
            give = s.runner.timing.clock            # (runner_values() applies the curve)
        elif s.sheen is not None:
            runs = ("sheen",)
            give = s.sheen.timing.apply
        else:
            runs = None
        if runs != self._loop_runs or runs is None:
            self._loop_runs = runs
            self._loop.stop()               # another animation starts at its first frame
            self._runner_ms = 0
        if runs is None:
            return
        give(self._loop)
        if self._loop.state() == QVariantAnimation.State.Stopped:
            self._loop.start()

    def _sync_sheen(self) -> None:
        """The name up to 0.14.1, for an application that set ``active`` itself and had no public
        call for it; without it a showEvent raises, and PySide can crash on that (issue #60). Use
        ``set_active``."""
        self._sync_loop()

    def _loop_frame(self) -> None:
        """A frame is due: ask for what moved. The sheen is inside the bar, so nothing else is
        painted again."""
        if self._loop_runs == ("sheen",):
            self.update(self.bar_rect().toAlignedRect())
            return
        before = self._pose_at(self._runner_ms)
        self._runner_ms = self._loop.currentTime()
        if self.active and self._state == "default":        # the sheen crosses the whole bar
            self.update(self.bar_rect().toAlignedRect())
            return
        changed = _changed(before, self._pose_at(self._runner_ms), self.bar_rect(),
                           px(TOKENS["borderRadius"]))
        if not changed.isEmpty():
            self.update(changed)

    def _shown_ms(self) -> int:
        """The clock's time in the picture: while it runs, the frame last asked for, so that a
        repaint of a part between two frames fits the rest; else where it was put."""
        if self._loop.state() == QVariantAnimation.State.Running:
            return self._runner_ms
        return self._loop.currentTime()

    def showEvent(self, event) -> None:  # noqa: N802
        self._loop.off_screen(False)
        super().showEvent(event)

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        self._loop.off_screen(True)
        super().hideEvent(event)

    def sheen_values(self) -> tuple[float, float] | None:
        """(opacity, horizontal scale) of the sheen now, or None."""
        if not self.active or self._still:
            return None
        sh = self.style_now().sheen
        if sh is None:
            return None
        if self._indeterminate is not None:         # the clock has the runner's duration
            at = self._shown_ms() % sh.duration_ms / sh.duration_ms
            return sh.at(sh.timing.curve.valueForProgress(at))
        v = self._loop.currentValue()
        return sh.at(float(v) if v is not None else 0.0)

    def runner_values(self) -> dict[str, float] | None:
        """The runner's keyframe values (see ``runner_values``) in the frame shown, or None."""
        return self._values_at(self._shown_ms())

    def _values_at(self, clock_ms: int) -> dict[str, float] | None:
        if self._indeterminate is None:
            return None
        if self._still:
            return dict(STILL_VALUES)
        duration = self._loop.duration()
        return runner_values(self._indeterminate, clock_ms % duration / duration)

    def runner_pose(self) -> RunnerPose | None:
        """Where the runner is drawn in the frame shown, or None."""
        return self._pose_at(self._shown_ms())

    def _pose_at(self, clock_ms: int) -> RunnerPose | None:
        v = self._values_at(clock_ms)
        if v is None:
            return None
        bar = self.bar_rect()
        x0 = _snap(bar.left() + v["left"] * bar.width())
        x1 = _snap(bar.left() + (v["left"] + v["width"]) * bar.width())
        return RunnerPose(QRectF(x0, bar.top(), x1 - x0, bar.height()), v["scale"], v["opacity"])

    # -- geometry ---------------------------------------------------------
    def _target_width(self) -> float:
        if self._indeterminate is not None:
            return self._width                      # `.ui.indeterminate.progress .bar`: 100 %
        s = self._lengths()
        # `.bar:not(:empty) { min-width }`: a bar without its percentage text has none
        return bar_width(self._width, self._percent, s.min_bar_width if self.show_percent else 0.0)

    def bar_rect(self) -> QRectF:
        b = self.box_rect()
        return QRectF(b.left(), b.top(), _snap(self._tracks["width"].value), b.height())

    def percent_rect(self) -> QRectF:
        s = self._lengths()
        bar = self.bar_rect()
        w = text_width(self.percent_text(), s.percent_font_px, s.percent_weight)
        h = s.percent_font_px  # `.bar { line-height: 1 }`
        return QRectF(bar.right() - s.percent_right - w,
                      bar.top() + s.bar_height / 2 - s.percent_font_px / 2, w, h)

    def text_rect(self, style: ProgressStyle | None = None) -> QRectF:
        """The line of ``text``: as wide as the bar, on the percentage text's line."""
        s = style or self._lengths()
        bar = self.bar_rect()
        return QRectF(bar.left(), bar.top() + s.bar_height / 2 - s.percent_font_px / 2,
                      bar.width(), s.percent_font_px)

    def label_rect(self) -> QRectF | None:
        if not self.label_text:
            return None
        s = self._lengths()
        return QRectF(0.0, s.bar_height + s.label_offset, self._width, round(s.line_height))

    def natural_width(self) -> float:
        """A block's shrink-to-fit width: the bar's `min-width`, or the label's line, or the text
        of an indeterminate bar."""
        s = self._lengths()
        lb = s.label
        label_w = (text_width(self.label_text, lb.font_px, lb.font_weight)
                   if self.label_text else 0.0)
        text_w = (text_width(self._text, s.percent_font_px, s.percent_weight)
                  if self._indeterminate is not None and self._text else 0.0)
        return float(math.ceil(max(s.min_bar_width, label_w, text_w)))

    def relayout(self) -> None:
        """A new track width moves the bar at once (a resize is not a value change)."""
        t = self._tracks["width"]
        t.halt()
        t.start = t.end = t.value = self._target_width()
        self._shown_look = None         # (the resize repaints it at a width of its own)

    def sizeHint(self) -> QSize:
        s = self._lengths()
        return QSize(round(self.width_hint()), round(_snap(s.bar_height) + self.margins[2]))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- painting ---------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        exposed = Exposed(event.region())
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        paint_box(p, self.box_rect(), s.track)
        bar = self.bar_rect()
        p.save()
        p.setClipPath(rounded(bar, s.bar.radius))  # `.bar { overflow: hidden }`
        paint_box(p, bar, s.bar, background=self._tracks["background-color"].value)
        if self._indeterminate is not None:
            self._paint_runner(p, s, exposed)
        self._paint_sheen(p, s, bar)
        p.restore()
        if self.show_percent and self._indeterminate is None:
            p.save()
            p.setClipPath(rounded(bar, s.bar.radius))  # the text is a child of the clipping .bar
            pr = self.percent_rect()
            p.setFont(font(s.percent_font_px, s.percent_weight))
            p.setPen(s.percent_color)
            draw_text(p, QPointF(pr.left(), baseline(pr.top(), pr.height(), s.percent_font_px,
                                                     s.percent_weight)), self.percent_text())
            p.restore()
        lr = self.label_rect()
        if lr is not None and exposed.meets(lr, s.label.font_px):
            lb = s.label
            p.setFont(font(lb.font_px, lb.font_weight))
            p.setPen(lb.color)
            w = text_width(self.label_text, lb.font_px, lb.font_weight)
            draw_text(p, QPointF(lr.center().x() - w / 2,
                                 baseline(lr.top(), lr.height(), lb.font_px, lb.font_weight)),
                         self.label_text)
        p.end()

    def _paint_sheen(self, p: QPainter, s: ProgressStyle, bar: QRectF) -> None:
        sv = self.sheen_values()
        if sv is None or sv[1] <= 0:
            return
        opacity, scale = sv
        p.save()
        p.translate(bar.left(), 0.0)  # transform-origin: left
        p.scale(scale, 1.0)
        p.translate(-bar.left(), 0.0)
        p.setOpacity(opacity)
        p.fillPath(rounded(bar, s.bar.radius), s.sheen.colour)
        p.restore()

    def _paint_runner(self, p: QPainter, s: ProgressStyle, exposed: Exposed) -> None:
        """The runner and the text over it, in the bar's clip."""
        pose = self.runner_pose()
        if pose.visible() and exposed.meets(pose.drawn()):
            x = pose.rect.center().x()
            p.save()
            p.translate(x, 0.0)  # transform-origin: center
            p.scale(pose.scale, 1.0)
            p.translate(-x, 0.0)
            p.setOpacity(pose.opacity)
            p.fillPath(rounded(pose.rect, s.bar.radius), s.runner.colour)
            p.restore()
        self._paint_text(p, s, exposed)

    def _paint_text(self, p: QPainter, s: ProgressStyle, exposed: Exposed) -> None:
        """The text in the middle of an indeterminate bar."""
        if not self._text:
            return
        tr = self.text_rect(s)
        w = text_width(self._text, s.percent_font_px, s.percent_weight)
        left = tr.left() + max((tr.width() - w) / 2, 0.0)   # (a line too long starts at the left)
        if exposed.meets(QRectF(left, tr.top(), w, tr.height()), s.percent_font_px):
            p.setFont(font(s.percent_font_px, s.percent_weight))
            p.setPen(s.percent_color)
            draw_text(p, QPointF(left, baseline(tr.top(), tr.height(), s.percent_font_px,
                                                s.percent_weight)), self._text)


def declared_transitions(widget: Progress) -> list[dict]:
    """The bar's transition timing, read back from the live animations."""
    out = []
    for spec in TRANSITIONS:
        anim = widget.track(spec["property"]).anim
        curve = anim.easingCurve()
        out.append({"part": "bar", "property": spec["property"],
                    "duration_ms": float(anim.duration()),
                    "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                    "bezier": bezier_of(curve)})
    return out
