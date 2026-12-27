# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and the dimmer and
# transition modules' default settings (MIT); see NOTICE.
"""Fomantic `.ui.dimmer` on a `.ui.segment`: the dimmer module's fade.

``Dimmer(host, text, inverted, radius, on)`` is a child widget that covers an
area of ``host`` (``set_area``) the way an absolutely positioned dimmer covers
its dimmable's padding box. ``show_dimmer()`` / ``hide_dimmer()`` follow the
dimmer module: a fade of ``duration`` (500 ms) through the transition module's
`fadeIn` / `fadeOut` keyframes (`ease` between the two keyframes), the
dimmable being `dimmed` from the start of the fade in until the fade out has
finished, and a new fade first completing the one in flight (the transition
module's ``queue: false``). ``on="hover"`` binds the pointer entering and
leaving ``host`` to show and hide, as ``$(...).dimmer({on: 'hover'})`` does.

``DimmableSegment`` is a Segment with a Dimmer over its padding box
(`.ui.segment > .ui.dimmer:not(.page) { border-radius: inherit }`).

The page dimmer behind a modal is the modal's own (fomantic_qt.modal); its
colour and padding come from this module's ``TOKENS``.

Not ported: page dimmers, the blurring variant, simple (CSS-only) dimmers, the
partially covering `top` / `center` / `bottom` dimmers, the shades (`light`,
`very light`, `medium`) and `disabled` dimmers. A Loader child of a Dimmer
fades on its own while the dimmer fades (Qt has no group opacity for a child).
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import Layer, open_painter, paints
from fomantic_qt._alive import Weak, animation, guard, holds_window, let_go_after_event, while_alive
from fomantic_qt._box import baseline, draw_text, font, rounded, text_width
from fomantic_qt._css import colour, ms, px
from fomantic_qt._timing import timing
from fomantic_qt.segment import TOKENS as SEGMENT_TOKENS
from fomantic_qt.segment import Segment, SegmentStyle

__all__ = ["Dimmer", "DimmableSegment", "TOKENS", "SETTINGS", "PHASES"]

PHASES = ("hidden", "in", "shown", "out")

# dimmer.variables (site.variables first), resolved.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "backgroundColor": "rgba(0, 0, 0, 0.85)",
    "invertedBackgroundColor": "rgba(255, 255, 255, 0.85)",
    "lineHeight": "1",
    "padding": "14px",                  # 1em
    "duration": "500ms",
    "textColor": "#ffffff",
    "invertedTextColor": "#000000",
}

# The dimmer module's JS defaults (`transition: 'fade'`, `duration: {show: 500,
# hide: 500}`) and transition.css's keyframes: `.transition { animation-timing-
# function: ease }` between the keyframes `fadeIn` (0 -> 1) and `fadeOut` (1 -> 0).
SETTINGS: dict = {"easing": "ease"}


class Dimmer(QWidget):
    """The dimmer over an area of its host, with an optional centred text."""

    phaseChanged = Signal(str)
    _host = Weak()

    def __init__(self, host: QWidget, text: str = "", inverted: bool = False,
                 radius: float = 0.0, on: str | None = None):
        super().__init__(host)
        if on not in (None, "hover"):
            raise ValueError(f"unknown dimmer trigger {on!r}")
        self._host, self._text, self._inverted, self._radius = host, text, inverted, radius
        self.on = on
        self._phase = "hidden"
        self._opacity = 0.0
        self._dimmed = False
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._anim = animation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        timing("dimmer.fade", ms(TOKENS["duration"]), SETTINGS["easing"]).apply(self._anim)
        self._anim.valueChanged.connect(guard(self, self._step, sender=self._anim))
        self._anim.finished.connect(guard(self, self._finished, sender=self._anim))
        self._hover = False
        if on == "hover":
            host.setMouseTracking(True)
            host.installEventFilter(self)
        self.hide()

    # -- state ------------------------------------------------------------------
    def phase(self) -> str:
        """'hidden', 'in', 'shown' or 'out' (the module's `fade in` / `active` / `fade out`)."""
        return self._phase

    def state(self) -> str:
        return "active" if self._phase in ("in", "shown") else "inactive"

    def dimmed(self) -> bool:
        """The dimmable's `dimmed` class: set when a fade in starts, cleared when a fade
        out has finished."""
        return self._dimmed

    def opacity(self) -> float:
        return self._opacity

    def text(self) -> str:
        return self._text

    def inverted(self) -> bool:
        return self._inverted

    def animations(self) -> list[QVariantAnimation]:
        return [self._anim]

    def frame_parts(self) -> dict[str, dict[str, str]]:
        return {"dimmer": {"opacity": f"{self._opacity:.6g}"}}

    def background(self) -> QColor:
        return colour(TOKENS["invertedBackgroundColor" if self._inverted else "backgroundColor"])

    def content_colour(self) -> QColor:
        return colour(TOKENS["invertedTextColor" if self._inverted else "textColor"])

    def padding(self) -> float:
        return px(TOKENS["padding"])

    def line_height(self) -> float:
        return float(TOKENS["lineHeight"]) * px(TOKENS["emSize"])

    def set_area(self, rect: QRectF) -> None:
        self.setGeometry(rect.toRect())

    def content_rect(self) -> QRectF:
        """The `.content` block, centred in the dimmer (a flex column centring both ways),
        in this widget's coordinates."""
        w = text_width(self._text, px(TOKENS["emSize"]), 400)
        h = self.line_height()
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    # -- show / hide (the dimmer module) ----------------------------------------------
    def show_dimmer(self) -> None:
        """dimmer('show'): a fade in, unless one is already running or the dimmer is shown;
        a fade out in flight completes first."""
        if self._phase in ("in", "shown"):
            return
        if self._phase == "out":
            self._complete()
        self._dimmed = True
        self._begin("in")

    def hide_dimmer(self) -> None:
        """dimmer('hide'): a fade out; a fade in in flight completes first."""
        if self._phase in ("hidden", "out"):
            return
        if self._phase == "in":
            self._complete()
        self._begin("out")

    def _begin(self, phase: str) -> None:
        self._anim.stop()
        self._phase = phase
        self._set_progress(0.0)
        self.raise_()
        self.show()
        self._anim.setCurrentTime(0)
        self._anim.start()
        self.phaseChanged.emit(phase)

    def _complete(self) -> None:
        """The transition module's `complete`: jump the running fade to its end."""
        phase = self._phase
        self._anim.stop()
        self._finish(phase)

    def _set_progress(self, p: float) -> None:
        self._opacity = p if self._phase == "in" else 1.0 - p
        self.update()

    def _step(self, value) -> None:
        self._set_progress(float(value))

    def _finished(self) -> None:
        self._finish(self._phase)

    def _finish(self, phase: str) -> None:
        if phase == "in":
            self._phase = "shown"
            self._opacity = 1.0
        elif phase == "out":
            self._phase = "hidden"
            self._opacity = 0.0
            self._dimmed = False
            self.hide()
        self.update()
        self.phaseChanged.emit(self._phase)

    # -- hover trigger -----------------------------------------------------------------
    def _inside(self, pos) -> bool:
        box = getattr(self._host, "box_rect", None)
        r = box() if box else QRectF(self._host.rect())
        return r.contains(QPointF(pos))

    @while_alive
    def eventFilter(self, obj, event) -> bool:
        if obj is self._host and self.on == "hover":
            t = event.type()
            if t in (QEvent.Type.MouseMove, QEvent.Type.Enter):
                pos = event.position() if hasattr(event, "position") else \
                    self._host.mapFromGlobal(self._host.cursor().pos())
                inside = self._inside(pos)
                if inside != self._hover:
                    self._hover = inside
                    let_go_after_event(self)
                    (self.show_dimmer if inside else self.hide_dimmer)()
            elif t == QEvent.Type.Leave and self._hover:
                self._hover = False
                let_go_after_event(self)
                self.hide_dimmer()
        return False

    # -- painting -----------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        if self._phase == "hidden" or self._opacity <= 0.0:
            return
        # The dimmer is one layer (its colour with the `.content` on it), composited at the
        # dimmer's opacity: two translucent draws one after the other would not give the same
        # pixels where the text is.
        p = open_painter(self)
        layer = Layer(p, self.size())
        lp = layer.painter
        lp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        lp.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        lp.fillPath(rounded(QRectF(self.rect()), self._radius), self.background())
        if self._text:
            c = self.content_rect()
            f = px(TOKENS["emSize"])
            lp.setFont(font(f, 400))
            lp.setPen(self.content_colour())
            draw_text(lp, QPointF(c.left(), baseline(c.top(), c.height(), f, 400)), self._text)
        p.setOpacity(self._opacity)
        layer.draw()
        p.end()


class DimmableSegment(Segment):
    """A `.ui.segment` with a `.ui.dimmer` over its padding box."""

    clicked = Signal()   # a click inside the segment's border box (the dimmer does not stop it)

    def __init__(self, text: str = "", content: str = "", inverted: bool = False,
                 width: float = 300.0, on: str | None = "hover", parent: QWidget | None = None):
        super().__init__(text, "default", width=width, first=True, parent=parent)
        # `.ui.segment > .ui.dimmer:not(.page) { border-radius: inherit }`
        self.dimmer = Dimmer(self, content, inverted,
                             radius=px(SEGMENT_TOKENS["borderRadius"]), on=on)
        # (its own style: a style_now() of a subclass is not ready yet)
        self.dimmer.set_area(self._area(Segment.style_now(self)))

    def _area(self, s: SegmentStyle | None = None) -> QRectF:
        bw = (s or self.style_now()).box.border_width
        return self.box_rect().adjusted(bw[3], bw[0], -bw[1], -bw[2])

    def _place(self) -> None:
        self.dimmer.set_area(self._area())

    def set_colour(self, colour: str | None) -> None:
        super().set_colour(colour)
        self._place()           # (the border on top is part of what the dimmer leaves free)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place()

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and \
                self.box_rect().contains(event.position()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def dimmer_rect(self) -> QRectF:
        """The dimmer's border box (the segment's padding box) in this widget's coordinates."""
        return self._area()

    def sizeHint(self) -> QSize:  # noqa: N802
        return super().sizeHint()
