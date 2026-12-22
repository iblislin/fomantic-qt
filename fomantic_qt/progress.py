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
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._box import (Box, BoxWidget, LayoutWidth, baseline, draw_text, font, paint_box,
                              rounded, text_width)
from fomantic_qt._css import Track, bezier_of, colour, easing_curve, ms, px
from fomantic_qt._endless import Endless
from fomantic_qt.text import COLOURS, TOKENS as _TEXT_TOKENS, colour_token

__all__ = ["Progress", "TOKENS", "TRANSITIONS", "COLOURS", "resolve", "bar_width",
           "label_font_weight"]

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


@dataclass
class Sheen:
    colour: QColor
    max_opacity: float
    duration_ms: float
    easing: str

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


_WEIGHTS = {"bold": 700, "normal": 400}


def label_font_weight() -> int:
    """The weight of ``.ui.progress > .label`` now: the ``labelFontWeight`` variable (bold, or what
    ``configure(variables=...)`` set)."""
    return _WEIGHTS[TOKENS["labelFontWeight"]]


def resolve(state: str = "default", active: bool = False, size: str = "default",
            color: str | None = None) -> ProgressStyle:
    """progress.css for one state, size and colour, flattened. success / error stop the sheen
    (`.ui.ui.progress.success .bar::after { animation: none }`).

    ``color`` (one of ``COLOURS``, or None for the plain grey bar) is `.ui.<colour>.progress
    .bar`: it replaces the default bar background, and the success and error states, which are
    declared with ``.ui.ui``, replace it in turn.

    ``size="tiny"`` is `.ui.tiny.progress`: its font-size is ``@tiny`` and every em length
    below it (the bar's min-width, the percentage text and its offset, the label's offset) is
    that em; the bar's height is ``@tinyBarHeight``. Lengths in rem or px (the radius, the
    label's inherited line height) do not change."""
    T = TOKENS
    if state not in STATES:
        raise ValueError(f"unknown progress state {state!r}")
    if size not in SIZES:
        raise ValueError(f"unknown progress size {size!r}")
    if color is not None and color not in COLOURS:
        raise ValueError(f"unknown progress colour {color!r}, expected one of {COLOURS}")
    r = px(T["borderRadius"])
    design_em = px(T["emSize"])
    em = px(T["tiny"]) if size == "tiny" else design_em
    k = em / design_em           # an em length of the 14-px design, in this size's em
    track = Box(background=colour(T["background"]), color=colour(T["labelColor"]), radius=r,
                font_px=em, font_weight=400)
    plain = T["barBackground"] if color is None else T[colour_token(color)]
    bar_bg = {"default": plain, "success": T["successColor"], "error": T["errorColor"]}[state]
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
                      ms(T["activePulseDuration"]), T[SHEEN_EASING])
    return ProgressStyle(track, bar, bar_height, px(T["barMinWidth"]) * k, pfont,
                         _WEIGHTS[T["progressFontWeight"]], colour(T["progressColor"]),
                         px(T["progressRight"]) * pfont / design_em, label,
                         px(T["labelOffset"]) * k, px(T["lineHeight"]), sheen)


def bar_width(track_width: float, percent: float, min_width: float) -> float:
    """The bar's used width: percent of the track, at least min-width (a bar
    with its percentage text is not :empty), never wider than the track."""
    return min(max(track_width * percent / 100.0, min_width), track_width)


def _snap(v: float) -> float:
    """Chromium paints a box edge at the nearest whole pixel (half up)."""
    return float(math.floor(v + 0.5))


class Progress(BoxWidget):
    """`.ui.progress` with a percentage text in the bar and an optional label.

    ``size="tiny"`` is `.ui.tiny.progress`, a 6 px bar; pass ``show_percent=False`` for the
    bar with no text (an empty `.bar`, which has no min-width).

    ``color`` is one of ``COLOURS`` (`ui primary progress`, `ui blue progress`, ...) or None, the
    plain grey bar. The success and error states win over it, and ``set_color`` changes it later
    (the background transitions, as a class change does in a browser).

    ``width=None``: the track takes the width its layout gives (see ``_box.LayoutWidth``)."""

    _width = LayoutWidth()

    def __init__(self, percent: float = 0.0, label: str = "", active: bool = False,
                 state: str = "default", width: float | None = 300.0, show_percent: bool = True,
                 auto_success: bool = True, size: str = "default", color: str | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        if state not in STATES:
            raise ValueError(f"unknown progress state {state!r}")
        if size not in SIZES:
            raise ValueError(f"unknown progress size {size!r}")
        if color is not None and color not in COLOURS:
            raise ValueError(f"unknown progress colour {color!r}, expected one of {COLOURS}")
        self.size_name = size
        self.color_name = color
        self._percent, self.label_text, self.active = float(percent), label, active
        self._state, self._width = state, width
        self.show_percent, self.auto_success = show_percent, auto_success
        s = self.style_now()
        below = s.label_offset + round(s.line_height) if label else 0.0
        self.margins = (0.0, 0.0, float(math.ceil(below)), 0.0)
        self._tracks = {
            "width": Track(self, "width", self._target_width(), ms(TOKENS[TRANSITIONS[0]["duration"]]),
                           TOKENS[TRANSITIONS[0]["easing"]], self._update_if_changed),
            "background-color": Track(self, "background-color", s.bar.background,
                                      ms(TOKENS[TRANSITIONS[1]["duration"]]),
                                      TOKENS[TRANSITIONS[1]["easing"]], self.update),
        }
        self._shown_look: tuple | None = None
        self._sheen = Endless(self, ms(TOKENS["activePulseDuration"]), self._sheen_frame,
                              interval_ms=SHEEN_FRAME_MS)
        self._sync_sheen()

    # -- state / API --------------------------------------------------------
    def state(self) -> str:
        return self._state

    def percent(self) -> float:
        return self._percent

    def percent_text(self) -> str:
        return f"{round(self._percent)}%"

    def style_now(self) -> ProgressStyle:
        return resolve(self._state, self.active, self.size_name, self.color_name)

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

    def set_percent(self, value: float) -> None:
        """Move the bar (animated, as the width transition) and apply autoSuccess."""
        self._percent = min(max(float(value), 0.0), 100.0)
        if self.auto_success and self._percent >= 100.0 and self._state == "default":
            self._state = "success"
        s = self.style_now()
        self._tracks["width"].retarget(self._target_width())
        self._tracks["background-color"].retarget(s.bar.background)
        self._sync_sheen()
        self._update_if_changed()

    def set_state(self, state: str) -> None:
        if state not in STATES:
            raise ValueError(f"unknown progress state {state!r}")
        self._state = state
        self._tracks["background-color"].retarget(self.style_now().bar.background)
        self._sync_sheen()
        self._update_if_changed()

    def _look(self) -> tuple:
        """What the picture depends on, but for the sheen's position and the background's fade
        (both ask for their own repaints)."""
        return (self.bar_rect().width(), self.percent_text(), self.show_percent, self._state,
                self.active, self.color_name, self.size_name, self.label_text)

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

    def sheen_animation(self) -> QVariantAnimation:
        return self._sheen

    def animations(self) -> list:
        return [t.anim for t in self._tracks.values()] + [self._sheen]

    def _sync_sheen(self) -> None:
        sh = self.style_now().sheen
        if sh is None:
            self._sheen.stop()
            return
        self._sheen.setDuration(round(sh.duration_ms))
        self._sheen.setEasingCurve(easing_curve(sh.easing))
        if self._sheen.state() == QVariantAnimation.State.Stopped:
            self._sheen.start()

    def _sheen_frame(self) -> None:
        """The sheen moved: it is inside the bar, so nothing else is painted again."""
        self.update(self.bar_rect().toAlignedRect())

    def showEvent(self, event) -> None:  # noqa: N802
        self._sheen.off_screen(False)
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._sheen.off_screen(True)
        super().hideEvent(event)

    def sheen_values(self) -> tuple[float, float] | None:
        """(opacity, horizontal scale) of the sheen now, or None."""
        sh = self.style_now().sheen
        if sh is None:
            return None
        v = self._sheen.currentValue()
        return sh.at(float(v) if v is not None else 0.0)

    # -- geometry ---------------------------------------------------------
    def _target_width(self) -> float:
        s = self.style_now()
        # `.bar:not(:empty) { min-width }`: a bar without its percentage text has none
        return bar_width(self._width, self._percent, s.min_bar_width if self.show_percent else 0.0)

    def bar_rect(self) -> QRectF:
        b = self.box_rect()
        return QRectF(b.left(), b.top(), _snap(self._tracks["width"].value), b.height())

    def percent_rect(self) -> QRectF:
        s = self.style_now()
        bar = self.bar_rect()
        w = text_width(self.percent_text(), s.percent_font_px, s.percent_weight)
        h = s.percent_font_px  # `.bar { line-height: 1 }`
        return QRectF(bar.right() - s.percent_right - w,
                      bar.top() + s.bar_height / 2 - s.percent_font_px / 2, w, h)

    def label_rect(self) -> QRectF | None:
        if not self.label_text:
            return None
        s = self.style_now()
        return QRectF(0.0, s.bar_height + s.label_offset, self._width, round(s.line_height))

    def natural_width(self) -> float:
        """A block's shrink-to-fit width: the bar's `min-width`, or the label's line."""
        s = self.style_now()
        lb = s.label
        label_w = (text_width(self.label_text, lb.font_px, lb.font_weight)
                   if self.label_text else 0.0)
        return float(math.ceil(max(s.min_bar_width, label_w)))

    def relayout(self) -> None:
        """A new track width moves the bar at once (a resize is not a value change)."""
        t = self._tracks["width"]
        t.anim.stop()
        t.start = t.end = t.value = self._target_width()
        self._shown_look = None         # (the resize repaints it at a width of its own)

    def sizeHint(self) -> QSize:
        s = self.style_now()
        return QSize(round(self.width_hint()), round(_snap(s.bar_height) + self.margins[2]))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- painting ---------------------------------------------------------
    def paintEvent(self, event) -> None:
        s = self.style_now()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        paint_box(p, self.box_rect(), s.track)
        bar = self.bar_rect()
        p.save()
        p.setClipPath(rounded(bar, s.bar.radius))  # `.bar { overflow: hidden }`
        paint_box(p, bar, s.bar, background=self._tracks["background-color"].value)
        sv = self.sheen_values()
        if sv is not None and sv[1] > 0:
            opacity, scale = sv
            p.save()
            p.translate(bar.left(), 0.0)  # transform-origin: left
            p.scale(scale, 1.0)
            p.translate(-bar.left(), 0.0)
            p.setOpacity(opacity)
            p.fillPath(rounded(bar, s.bar.radius), s.sheen.colour)
            p.restore()
        p.restore()
        if self.show_percent:
            p.save()
            p.setClipPath(rounded(bar, s.bar.radius))  # the text is a child of the clipping .bar
            pr = self.percent_rect()
            p.setFont(font(s.percent_font_px, s.percent_weight))
            p.setPen(s.percent_color)
            draw_text(p, QPointF(pr.left(), baseline(pr.top(), pr.height(), s.percent_font_px,
                                                     s.percent_weight)), self.percent_text())
            p.restore()
        lr = self.label_rect()
        if lr is not None:
            lb = s.label
            p.setFont(font(lb.font_px, lb.font_weight))
            p.setPen(lb.color)
            w = text_width(self.label_text, lb.font_px, lb.font_weight)
            draw_text(p, QPointF(lr.center().x() - w / 2,
                                 baseline(lr.top(), lr.height(), lb.font_px, lb.font_weight)),
                         self.label_text)
        p.end()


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
