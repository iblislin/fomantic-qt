# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.reveal`: a `.visible.content` over a `.hidden.content` that the pointer (or the
`active` class) swaps: `fade` (the visible one's opacity goes to 0), `move` (it slides out left,
or `right`, `up`, `down`; the box clips it) and `rotate` (it swings 110 degrees about its bottom
right corner, or `left`: about the bottom left). `instant` drops the 0.1 s delay, `disabled`
shows the visible one whatever the pointer does.

Every value comes from ``TOKENS`` (the reveal's LESS scope: site.variables then
reveal.variables). The hover transition is `0.5s` after a `0.1s` delay: `all` on the visible
content for `fade` and `rotate` (with `ease`), `transform` on both contents for `move` (with
the `cubic-bezier(0.175, 0.885, 0.32, 1)` curve); ``declared_transitions`` reads it back from
the live animations.

The delay is a ``QPauseAnimation`` ahead of the animation in a sequential group, so a running
transition is one object that ``wait_animation`` can finish; the animation alone (``anim``)
is what tier 3 seeks, to the time after the delay, as the reference page is.

The root is a block `font-size: 0` as wide as its style says (here: the image's width); the
`hidden` content (`fade`, `rotate`) holds the line box, whose strut, `19.999px` of line-height
around a zero-size font, reaches 10 px below the image's baseline: the root is 80 px high for a
70 px image. `move` floats the visible content and takes the root's height from it.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QPauseAnimation, QPointF, QRectF,
                            QSequentialAnimationGroup, QSize, Qt, Signal)
from PySide6.QtGui import QPainter, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import animation, guard, stage
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import BoxWidget
from fomantic_qt._css import easing_curve, ms

from fomantic_qt.config import css_px
__all__ = ["Reveal", "TOKENS", "KINDS", "resolve", "pose", "declared_transitions",
           "OUTSET"]

KINDS = ("fade", "move", "rotate")
DIRECTIONS = {"fade": (None,), "move": (None, "right", "up", "down"),
              "rotate": (None, "left")}
OUTSET = 100          # px the widget extends past the box on every side (a rotated content)
STRUT = 10.0          # the line box under the baseline: half of `19.999px` around a 0 px font

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultEasing": "ease",
    "transitionDelay": "0.1s",
    "transitionDuration": "0.5s",
    "transitionEasing": "cubic-bezier(0.175, 0.885, 0.32, 1)",
    "transition": "all 0.5s ease 0.1s",
    "bottomZIndex": "2",
    "topZIndex": "3",
    "activeZIndex": "4",
    "overlayZIndex": "5",
    "rotateDegrees": "110deg",
    "moveTransition": "transform 0.5s cubic-bezier(0.175, 0.885, 0.32, 1) 0.1s",
    "slideTransition": "transform 0.5s ease 0.1s",
}


@dataclass
class RevealStyle:
    kind: str
    direction: str | None
    instant: bool
    clip: bool                  # `overflow: hidden !important` (move)
    float_left: bool            # the visible content floats (move)
    visible_position: str       # computed `position` of the visible content
    hidden_position: str
    visible_display: str        # computed `display` of the images (an absolutely positioned
    hidden_display: str         # one is blockified)
    transitions: list[dict]     # [{part, property, duration_ms, delay_ms, easing}]
    degrees: float


def _bezier(text: str) -> tuple[float, float, float, float]:
    m = re.fullmatch(r"cubic-bezier\(([^)]*)\)", text.strip())
    nums = [float(v) for v in m.group(1).split(",")]
    return nums[0], nums[1], nums[2], nums[3]


def curve(token: str) -> QEasingCurve:
    """A CSS easing (a keyword or a `cubic-bezier(...)`) as the exact bezier spline."""
    t = TOKENS[token]
    if t.startswith("cubic-bezier"):
        x1, y1, x2, y2 = _bezier(t)
        c = QEasingCurve(QEasingCurve.Type.BezierSpline)
        c.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1.0, 1.0))
        return c
    return easing_curve(t)


def resolve(kind: str = "fade", direction: str | None = None, instant: bool = False
            ) -> RevealStyle:
    """reveal.css's cascade for one class set, flattened."""
    T = TOKENS
    if kind not in KINDS:
        raise ValueError(f"unknown reveal type {kind!r}")
    if direction not in DIRECTIONS[kind]:
        raise ValueError(f"a {kind} reveal has no direction {direction!r}")
    dur, delay = ms(T["transitionDuration"]), 0.0 if instant else ms(T["transitionDelay"])
    move = kind == "move"
    if move:
        # `.ui.move.reveal > .content`: both contents transition `transform`
        trans = [{"part": p, "property": "transform", "duration_ms": dur, "delay_ms": delay,
                  "easing": "transitionEasing"} for p in ("visible", "hidden")]
    else:
        # `.ui.reveal > .visible.content`: `all` (rotate only lengthens nothing: 0.5 s anyway)
        trans = [{"part": "visible", "property": "all", "duration_ms": dur, "delay_ms": delay,
                  "easing": "defaultEasing"}]
    return RevealStyle(kind, direction, instant, clip=move, float_left=move,
                       visible_position="relative" if move else "absolute",
                       hidden_position="absolute" if move else "relative",
                       visible_display="block", hidden_display="block" if move else "inline",
                       transitions=trans,
                       degrees=float(T["rotateDegrees"].removesuffix("deg")))


# -- the visible content's pose -------------------------------------------------------------

@dataclass
class Pose:
    opacity: float
    transform: QTransform        # about the content's top-left, the origin included
    matrix: str                  # the computed `transform` (the origin excluded)


def _num(v: float) -> str:
    return f"{round(v, 6) + 0.0:g}"


def pose(style: RevealStyle, p: float, w: float, h: float) -> Pose:
    """The visible content at the eased progress ``p`` (0: shown, 1: revealed), a ``w`` x ``h``
    box at the origin."""
    if style.kind == "fade":
        return Pose(1.0 - p, QTransform(), "none")
    if style.kind == "move":
        dx, dy = {None: (-w, 0.0), "right": (w, 0.0), "up": (0.0, -h),
                  "down": (0.0, h)}[style.direction]
        dx, dy = dx * p, dy * p
        text = "none" if p == 0 else f"matrix(1, 0, 0, 1, {_num(dx)}, {_num(dy)})"
        return Pose(1.0, QTransform.fromTranslate(dx, dy), text)
    # rotate: about the bottom right (or, `left`, the bottom left) corner
    sign = -1.0 if style.direction == "left" else 1.0
    angle = sign * style.degrees * p
    ox = 0.0 if style.direction == "left" else w
    t = QTransform()
    t.translate(ox, h)
    t.rotate(angle)
    t.translate(-ox, -h)
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return Pose(1.0, t, f"matrix({_num(c)}, {_num(s)}, {_num(-s)}, {_num(c)}, 0, 0)")


def pose_rect(style: RevealStyle, p: float, w: float, h: float) -> QRectF:
    """The bounding box of the visible content at ``p`` (what getBoundingClientRect reports)."""
    return pose(style, p, w, h).transform.mapRect(QRectF(0.0, 0.0, w, h))


def z_index(style: RevealStyle, part: str, revealing: bool) -> int:
    """`.ui.reveal > .visible.content`: 3, 4 under the pointer or `active`; hidden: 2."""
    T = TOKENS
    if part == "hidden":
        return int(T["bottomZIndex"])
    return int(T["activeZIndex" if revealing else "topZIndex"])


def declared_transitions(widget: "Reveal") -> list[dict]:
    """The timing read back from the live animations (tier 3)."""
    c = widget.anim.easingCurve()
    pts = c.toCubicSpline()
    bez = (pts[0].x(), pts[0].y(), pts[1].x(), pts[1].y()) if len(pts) >= 2 else None
    return [{"part": t["part"], "property": t["property"],
             "duration_ms": float(widget.anim.duration()),
             "delay_ms": float(widget.pause.duration()),
             "easing_type": c.type().name, "bezier": bez} for t in widget.style_now().transitions]


# -- widget ---------------------------------------------------------------------------------

class Reveal(BoxWidget):
    """`.ui.reveal` of two images: ``visible`` over ``hidden``. ``active`` is the class that
    holds the reveal open; the pointer over the box (or, for the types that do not clip, over
    the visible content that has left it) starts the transition."""

    activated = Signal()

    def __init__(self, visible, hidden, kind: str = "fade", direction: str | None = None,
                 instant: bool = False, active: bool = False, disabled: bool = False,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.visible_image, self.hidden_image = visible, hidden
        self.kind, self.direction, self.instant = kind, direction, instant
        self.active_class, self.disabled = active, disabled
        self._style = resolve(kind, direction, instant)
        self._hover = False
        self._p = 1.0 if active else 0.0
        self.iw, self.ih = float(visible.width()), float(visible.height())
        self.box_w = self.iw
        # the root's height: `move` takes it from the floated visible content; the others
        # from the hidden one's line box, whose strut reaches STRUT under the baseline
        self.box_h = self.ih if self._style.float_left else self.ih + css_px(STRUT)
        self.margins = (float(OUTSET),) * 4
        self._arming = False
        self.anim = animation(self)
        self._arm(self._p, self._p)   # idle: start = end = where the reveal rests, so a seek
                                      # to the end of a transition never started moves nothing
        self.anim.stateChanged.connect(guard(self, self._idle, sender=self.anim))
        t = self._style.transitions[0]
        self.anim.setDuration(round(t["duration_ms"]))
        self.anim.setEasingCurve(curve(t["easing"]))
        self.anim.valueChanged.connect(guard(self, self._step, sender=self.anim))
        self.pause = QPauseAnimation(round(t["delay_ms"]), stage(self))
        self.group = QSequentialAnimationGroup(stage(self))
        self.group.addAnimation(self.pause)
        self.group.addAnimation(self.anim)
        self.setMouseTracking(True)
        self.resize(round(self.box_w + 2 * OUTSET), round(self.box_h + 2 * OUTSET))

    # -- state ---------------------------------------------------------------------------
    def style_now(self) -> RevealStyle:
        return self._style

    def state(self) -> str:
        return "hover" if self._hover else "default"

    def progress(self) -> float:
        """The eased progress of the transition now: 0 shown, 1 revealed."""
        return self._p

    def revealing(self) -> bool:
        """The visible content is going away: the pointer is over the reveal, or `active`."""
        return (self._hover and not self.disabled) or self.active_class

    def pose_now(self) -> Pose:
        return pose(self._style, self._p, self.iw, self.ih)

    def _target(self) -> float:
        return 1.0 if self.revealing() else 0.0

    def _arm(self, start: float, end: float) -> None:
        """Set the animation's range. Each setter re-evaluates the current value and emits it,
        which is not a step of the transition: it is ignored."""
        self._arming = True
        try:
            self.anim.setStartValue(start)
            self.anim.setEndValue(end)
        finally:
            self._arming = False

    def _idle(self, state, old=None) -> None:
        if state == QAbstractAnimation.State.Stopped:
            self._arm(self._p, self._p)

    def _step(self, value) -> None:
        if self._arming:
            return
        self._p = float(value)
        self.update()

    def set_hover(self, hover: bool, delay: bool = True) -> None:
        """Move the pointer onto (or off) the reveal. ``delay=False`` starts the transition at
        once (tier 3 seeks the animation to the time after the delay)."""
        if hover == self._hover:
            return
        self._hover = hover
        target = self._target()
        self.group.stop()
        self.anim.stop()
        if target == self._p:
            return
        self._arm(self._p, target)
        if delay:
            self.group.setCurrentTime(0)
            self.group.start()
        else:
            self.anim.start()

    def animations(self):
        return [self.group, self.anim]

    # -- geometry ------------------------------------------------------------------------
    def visible_rect(self) -> QRectF:
        """The visible content's bounding box in the widget, the pose included."""
        o = self.margins[3]
        r = pose_rect(self._style, self._p, self.iw, self.ih)
        return r.translated(o, o)

    def hidden_rect(self) -> QRectF:
        o = self.margins[3]
        return QRectF(o, o, self.iw, self.ih)

    def _hit(self, pos: QPointF) -> bool:
        if self.box_rect().contains(pos):
            return True
        if self._style.clip:
            return False
        o = self.margins[3]
        poly = self.pose_now().transform.map(QPolygonF(QRectF(0.0, 0.0, self.iw, self.ih)))
        return poly.translated(o, o).containsPoint(pos, Qt.FillRule.WindingFill)

    # -- events --------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(self._hit(event.position()))

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(False)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._hit(event.position()):
            self.activated.emit()

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    # -- painting ------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        o = self.margins[3]
        if self._style.clip:
            p.setClipRect(self.box_rect())
        p.drawImage(QPointF(o, o), self.hidden_image)
        ps = self.pose_now()
        p.translate(o, o)
        p.setOpacity(ps.opacity)
        p.setTransform(ps.transform, True)
        p.drawImage(QPointF(0.0, 0.0), self.visible_image)
        p.end()
