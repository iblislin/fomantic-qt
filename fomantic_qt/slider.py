# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, slider.css and the
# slider module's default settings (MIT); see NOTICE.
"""Fomantic `.ui.slider`: a horizontal single-thumb slider with optional labels
and ticks, and the `disabled` state.

Looks follow slider.css; every visual value that is a LESS variable comes from
``TOKENS`` (slider.variables on top of site.variables) and the thumb's colour
fade from ``TRANSITIONS``.

Behaviour follows the slider module, not a native QSlider:

* ArrowRight / ArrowUp step up, ArrowLeft / ArrowDown step down, PageUp and
  PageDown step ``pageMultiplier`` (2) steps; the module defines no Home or End.
* A mouse press does not move the value; the value follows the pointer while the
  button is held (rounded to a step, a pointer beyond the track gives the
  minimum or maximum) and is set once more on release, so a click on the track
  jumps there. The press does not focus the slider (the module's mousedown
  calls ``preventDefault``).
* The module listens on the whole document: with the pointer over the slider
  and no focus, the first arrow / page key focuses it and steps once.
* A `disabled` slider does nothing. (In the browser it still takes Tab focus,
  because the class does not remove ``tabindex``; the Qt widget does not,
  per the user's ``disabled-follows-qt`` decision.)

Not ported: vertical, reversed, range, inverted, coloured, sized and `hover`
sliders, auto labels, `smooth`, tooltips on the thumb.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox,
                               QWidget)

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import holds_window, let_go_after_event, while_alive
from fomantic_qt._box import (Box, BoxWidget, LayoutWidth, Shadow, baseline, draw_text,
                              exposed_now, font, paint_box, plain_part, text_width)
from fomantic_qt._css import Track, bezier_of, colour, css_colour, fmt_px, ms, px, mark_px
from fomantic_qt._timing import timing
from fomantic_qt.config import css_px
from fomantic_qt._snap import snap

__all__ = ["Slider", "TOKENS", "TRANSITIONS", "SETTINGS", "layout", "declared_transitions",
           "measure", "value_from_position"]

# Fomantic LESS variables in the slider scope (site.variables, then
# slider.variables), resolved. Same value forms as fomantic_qt.tokens.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultEasing": "ease",
    "height": "21px",
    "trackHeight": "5.6px",
    "trackPositionTop": "7.7px",
    "background": "#cccccc",
    "trackBorderRadius": "4px",
    "trackColor": "rgba(0, 0, 0, 0.05)",
    "trackFillHeight": "5.6px",
    "trackFillColor": "#1b1c1d",
    "trackFillBorderRadius": "4px",
    "thumbHeight": "21px",
    "thumbShadow": "0px 1px 2px 0px rgba(34, 36, 38, 0.15), "
                   "0px 0px 0px 1px rgba(34, 36, 38, 0.15) inset",
    "thumbTransitionDuration": "300ms",
    "disabledOpactiy": "0.5",
    "disabledTrackFillColor": "#cccccc",
    "labelWidth": "1px",
    "labelColor": "#cccccc",
    "white": "#ffffff",
    "whiteHover": "#f2f2f2",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "labelWidth", "thumbShadow", "trackBorderRadius", "trackFillBorderRadius")
T = TOKENS

# The module's JS defaults: the page-key multiplier and the key set.
SETTINGS: dict = {"pageMultiplier": 2}

# Literals of slider.css that are not LESS variables (`.ui.slider:not(.vertical)
# { padding: 1em 0.5em }` is the `@padding` shorthand, which tier 1 cannot hold;
# `@subtleGradient` is `linear-gradient(transparent, @transparentBlack)`).
PADDING_EM = (1.0, 0.5)             # vertical, horizontal
LABEL_PADDING_EM = 0.2              # `.label:not(.ui) { padding: 0.2em 0 }`
THUMB_GRADIENT = "linear-gradient(rgba(0, 0, 0, 0), rgba(0, 0, 0, 0.05))"
THUMB_RADIUS = "100%"
LINE = 20.0                         # `line-height: 1.4285em`: 19.999 px, a 20 px line
PAINT_OUTSET = 8                    # px: the thumb overhangs the root by 3.5 px at an end,
                                    # plus its shadow

# Machine-readable animation table (tier 3): the thumb's background fade
# (`transition: background 0.3s ease`).
TRANSITIONS: list[dict] = [{"property": "background", "duration": "thumbTransitionDuration",
                            "easing": "defaultEasing", "delay_ms": 0.0}]

CLEAR = QColor(0, 0, 0, 0)


def lu_floor(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it: a multiple of 1/64 px, rounded down
    (``_textflow.lu_floor`` truncates towards zero, which is wrong for a negative offset)."""
    return math.floor(v * 64 + 1e-9) / 64


def _c(name: str) -> QColor:
    return colour(T[name])


def _px(name: str) -> float:
    return px(T[name])


def _em() -> float:
    return _px("emSize")


# -- geometry --------------------------------------------------------------------

@dataclass
class LabelGeometry:
    rect: QRectF
    tick: QRectF
    text: str
    text_x: float
    baseline: float


@dataclass
class SliderGeometry:
    box: QRectF
    inner: QRectF
    track: QRectF
    fill: QRectF
    thumb: QRectF
    labels: list[LabelGeometry] = field(default_factory=list)


def root_height() -> float:
    return PADDING_EM[0] * _em() * 2 + _px("height")


def layout(width: float, minimum: float, maximum: float, value: float,
           labels=(), margin: float = PAINT_OUTSET) -> SliderGeometry:
    """Where slider.css and the module put every part, for a root ``width`` wide.

    ``labels``: (value, text) pairs, positioned like the module's custom labels
    (`left: calc((100% - 14px) * ratio + 7px)`).
    """
    m = float(margin)
    em = _em()
    pad_v, pad_h = PADDING_EM[0] * em, PADDING_EM[1] * em
    box = QRectF(m, m, width, root_height())
    inner = QRectF(m + pad_h, m + pad_v, width - 2 * pad_h, _px("height"))
    track = QRectF(inner.x(), inner.y() + lu_floor(_px("trackPositionTop")), inner.width(),
                   lu_floor(_px("trackHeight")))
    percent = 100.0 * (value - minimum) / (maximum - minimum)
    fill_right = lu_floor(inner.width() * (100.0 - percent) / 100.0)
    fill = QRectF(inner.x(), track.y(), inner.width() - fill_right, lu_floor(_px("trackFillHeight")))
    size = _px("thumbHeight")
    left = lu_floor(inner.width() * percent / 100.0 - size / 2)
    thumb = QRectF(inner.x() + left, inner.y(), size, size)
    out = SliderGeometry(box, inner, track, fill, thumb)
    fpx = em
    pad = LABEL_PADDING_EM * em
    for v, text in labels:
        ratio = (v - minimum) / (maximum - minimum)
        center = m + pad_h + (width - 2 * pad_h) * ratio
        w = text_width(text, fpx, 400)
        h = lu_floor(2 * pad) + css_px(LINE)
        rect = QRectF(center - w / 2, inner.y() - h, w, h)
        tick = QRectF(rect.x() + w / 2, rect.bottom(), _px("labelWidth"), _px("height"))
        out.labels.append(LabelGeometry(rect, tick, text, rect.x(),
                                        baseline(rect.y() + pad, css_px(LINE), fpx, 400)))
    return out


def value_from_position(x: float, track_left: float, track_length: float, minimum: float,
                        maximum: float, step: float) -> float:
    """`determine.valueFromEvent`: a pointer beyond the track gives the end value, inside it
    the position rounded to the closest step (JS ``Math.round``: halves go up)."""
    if x < track_left:
        return minimum
    if x > track_left + track_length:
        return maximum
    ratio = (x - track_left) / track_length
    value = ratio * (maximum - minimum)
    diff = value if step == 0 else math.floor(value / step + 0.5) * step
    return diff + minimum


def _owns_arrow_keys(widget) -> bool:
    """Whether `widget` uses the arrow keys itself: a spin box, drop-down, item view, or a
    text input (an enabled input method, which a line edit or text edit has)."""
    if widget is None:
        return False
    if isinstance(widget, (QAbstractSpinBox, QComboBox, QAbstractItemView)):
        return True
    return bool(widget.inputMethodQuery(Qt.InputMethodQuery.ImEnabled))


# -- the widget ------------------------------------------------------------------

class Slider(BoxWidget):
    """A `.ui.slider` (horizontal, one thumb). ``labels`` are (value, text) pairs;
    ``ticked`` shows each label's tick.

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``)."""

    _width = LayoutWidth()
    _margins_are_ink = True

    valueChanged = Signal(float)
    clicked = Signal()          # a click inside the slider (the harness counts it)

    def __init__(self, minimum: float = 0, maximum: float = 10, value: float = 0,
                 step: float = 1, labels=(), ticked: bool = False, width: float | None = 300.0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        if maximum <= minimum:
            raise ValueError("maximum must exceed minimum")
        self.minimum, self.maximum, self.step = minimum, maximum, step
        self._labels = list(labels)
        self.ticked = ticked
        self._width = width
        self._value = float(min(max(value, minimum), maximum))
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        self._dragging = False
        self._hover_thumb = False
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        # A press does not focus it (the module's mousedown preventDefault), Tab does.
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._thumb = Track(self, "background", self._thumb_background(),
                            timing("slider.thumb", ms(T["thumbTransitionDuration"]),
                                   T["defaultEasing"]), self.update)
        self.resize(self.sizeHint())

    # -- value ---------------------------------------------------------------------
    def value(self) -> float:
        v = self._value
        return int(v) if float(v).is_integer() else v

    def set_value(self, value: float) -> None:
        value = float(min(max(value, self.minimum), self.maximum))
        if value == self._value:
            return
        self._value = value
        self.update()
        self.valueChanged.emit(value)

    def _jump(self, steps: float) -> None:
        if self.step > 0:
            self.set_value(self._value + self.step * steps)

    # -- state -----------------------------------------------------------------------
    def thumb_lit(self) -> bool:
        """`.thumb:hover` or the slider's `:focus`, not on a disabled slider."""
        return self.isEnabled() and (self._hover_thumb or self.hasFocus())

    def _thumb_background(self) -> QColor:
        return _c("whiteHover") if self.thumb_lit() else _c("white")

    def _restyle(self) -> None:
        self._thumb.retarget(self._thumb_background())
        self.update()

    def state(self) -> str:
        if not self.isEnabled():
            return "disabled"
        if self._hover_thumb:
            return "hover"
        if self.hasFocus():
            return "focus"
        if self._value == self.minimum:
            return "value-0"
        if self._value == self.maximum:
            return f"value-{self.value()}"
        return "default"

    def tracks(self) -> list[Track]:
        return [self._thumb]

    # -- geometry -----------------------------------------------------------------------
    def layout(self) -> SliderGeometry:
        return layout(self._width, self.minimum, self.maximum, self._value, self._labels)

    def natural_width(self) -> float:
        """No intrinsic width in Fomantic: the horizontal padding around one thumb."""
        return 2 * PADDING_EM[1] * _em() + _px("thumbHeight")

    def sizeHint(self) -> QSize:  # noqa: N802
        m = self.margins
        return QSize(round(self.width_hint() + m[1] + m[3]), round(root_height() + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def thumb_rect(self) -> QRectF:
        return self.layout().thumb

    def _over_thumb(self, pos) -> bool:
        r = self.thumb_rect()
        c = r.center()
        d = QPointF(pos) - c
        return math.hypot(d.x(), d.y()) <= r.width() / 2

    def _value_at(self, x: float) -> float:
        g = self.layout()
        return value_from_position(x, g.track.x(), g.track.width(), self.minimum, self.maximum,
                                   self.step)

    # -- events -------------------------------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802
        # A hidden slider can still be sent an enter (Qt keeps a stale under-mouse widget when
        # one is hidden or awaits deletion) and would then hold the application filter, with
        # no leave or hide ever coming to remove it.
        if self.isVisible():
            QApplication.instance().installEventFilter(self)  # the module's document keydown
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        QApplication.instance().removeEventFilter(self)
        if self._hover_thumb:
            self._hover_thumb = False
            self._restyle()
        super().leaveEvent(event)

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        QApplication.instance().removeEventFilter(self)
        super().hideEvent(event)

    @holds_window
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        over = self.isEnabled() and self._over_thumb(event.position())
        if over != self._hover_thumb:
            self._hover_thumb = over
            self._restyle()
        if self._dragging and self.isEnabled():
            self.set_value(self._value_at(event.position().x()))
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = self.isEnabled()  # no value change, no focus
            event.accept()
            return
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if self._dragging and self.isEnabled():
                self.set_value(self._value_at(event.position().x()))
            self._dragging = False
            over = self.isEnabled() and self._over_thumb(event.position())
            if over != self._hover_thumb:
                self._hover_thumb = over
                self._restyle()
            if self.box_rect().contains(event.position()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._restyle()
        super().focusInEvent(event)

    @while_alive
    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._restyle()
        super().focusOutEvent(event)

    def _key_steps(self, key) -> float | None:
        """`determine.keyMovement`: steps (signed) a key makes, None for any other."""
        k = Qt.Key
        if key in (k.Key_Down, k.Key_Left):
            return -1.0
        if key in (k.Key_Up, k.Key_Right):
            return 1.0
        if key == k.Key_PageDown:
            return -float(SETTINGS["pageMultiplier"])
        if key == k.Key_PageUp:
            return float(SETTINGS["pageMultiplier"])
        return None

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        steps = self._key_steps(event.key())
        if steps is None or not self.isEnabled():
            super().keyPressEvent(event)
            return
        self._jump(steps)
        event.accept()

    @while_alive
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        """`activateFocus`: over the slider, without focus, a movement key focuses it and
        takes its first step (unless the focused widget uses that key itself). A hidden
        slider takes no key."""
        if (event.type() == QEvent.Type.KeyPress and self.isVisible() and self.isEnabled()
                and not self.hasFocus() and self.underMouse()
                and self._key_steps(event.key()) is not None
                and not _owns_arrow_keys(QApplication.focusWidget())):
            let_go_after_event(self)
            self._jump(self._key_steps(event.key()))
            self.setFocus(Qt.FocusReason.OtherFocusReason)
            return True
        return False

    # -- painting ------------------------------------------------------------------------
    def thumb_box(self) -> Box:
        outer, ring = _shadows()
        return Box(background=self._thumb.value, color=_c("white"), radius=_px("thumbHeight") / 2,
                   shadows=[outer, ring], font_px=_em())

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled():
            p = open_painter(self)
            self._paint(p)
            p.end()
            return
        # `.ui.disabled.slider { opacity: 0.5 }` composites the whole slider as one group.
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = open_painter(layer)
        self._paint(lp)
        lp.end()
        p = open_painter(self)
        p.setOpacity(float(T["disabledOpactiy"]))
        p.drawImage(0, 0, layer)
        p.end()

    def _paint(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        g = self.layout()
        # labels and ticks sit under `.inner` (z-index 2): the translucent track shows them
        fpx = _em()
        p.setFont(font(fpx, 400))
        exposed = exposed_now()
        for lab in g.labels:
            if not exposed.meets(lab.rect.united(lab.tick), fpx):
                continue
            if self.ticked:
                p.fillRect(snap(lab.tick), _c("labelColor"))
            p.setPen(colour("rgba(0, 0, 0, 0.87)"))
            draw_text(p, QPointF(lab.text_x, lab.baseline), lab.text)
        r = _px("trackBorderRadius")
        for rect, colour_ in ((g.track, _c("trackColor")), (g.fill, self._fill_colour())):
            snapped = snap(rect)
            path = QPainterPath()
            path.addRoundedRect(snapped, r, r)
            p.fillPath(path, colour_)
        self._paint_thumb(p, snap(g.thumb))

    def _fill_colour(self) -> QColor:
        return _c("trackFillColor") if self.isEnabled() else _c("disabledTrackFillColor")

    def _paint_thumb(self, p: QPainter, rect: QRectF) -> None:
        box = self.thumb_box()
        paint_box(p, rect, Box(background=box.background, color=box.color, radius=box.radius,
                               shadows=[box.shadows[0]], font_px=box.font_px))
        circle = QPainterPath()
        circle.addEllipse(rect)
        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        grad.setColorAt(0.0, QColor(0, 0, 0, 0))
        grad.setColorAt(1.0, QColor(0, 0, 0, round(0.05 * 255)))
        p.fillPath(circle, grad)
        inner = QPainterPath()
        inner.addEllipse(rect.adjusted(1, 1, -1, -1))   # the 1px inset ring
        p.fillPath(circle.subtracted(inner), box.shadows[1].colour)


def _shadows() -> tuple[Shadow, Shadow]:
    from fomantic_qt.segment import shadows as parse
    value = T["thumbShadow"]
    outer_text, ring_text = value.split("), ")
    outer = parse(outer_text + ")")[0]
    ring_text = ring_text.replace(" inset", "")
    ring = parse(ring_text)[0]
    ring.inset = True
    return outer, ring


# -- what the harness reads ------------------------------------------------------------

def declared_transitions(widget: Slider) -> list[dict]:
    """The thumb's timing, read back from the live animation."""
    track = widget._thumb
    curve = track.anim.easingCurve()
    return [{"part": "thumb", "property": TRANSITIONS[0]["property"],
             "duration_ms": float(track.anim.duration()), "delay_ms": TRANSITIONS[0]["delay_ms"],
             "easing_type": curve.type().name, "bezier": bezier_of(curve)}]


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Slider) -> dict:
    """Root style, track / fill / thumb / label / tick parts and the border box."""
    g = widget.layout()
    em = _em()
    root = Box(background=CLEAR, color=colour("rgba(0, 0, 0, 0.87)"),
               padding=(PADDING_EM[0] * em, PADDING_EM[1] * em, PADDING_EM[0] * em,
                        PADDING_EM[1] * em), font_px=em,
               opacity=float(T["disabledOpactiy"]) if not widget.isEnabled() else 1.0)
    r = _px("trackBorderRadius")
    text = colour("rgba(0, 0, 0, 0.87)")
    parts = {
        "track": {"rect": _rect(g.track), "style": plain_part({
            "color": css_colour(text), "backgroundColor": css_colour(_c("trackColor")),
            "borderTopLeftRadius": fmt_px(r), "borderTopRightRadius": fmt_px(r)})},
        "fill": {"rect": _rect(g.fill), "style": plain_part({
            "color": css_colour(text), "backgroundColor": css_colour(widget._fill_colour()),
            "borderTopLeftRadius": fmt_px(r), "borderTopRightRadius": fmt_px(r)})},
    }
    outer, ring = _shadows()
    parts["thumb"] = {"rect": _rect(g.thumb), "style": plain_part({
        "color": css_colour(text), "backgroundColor": css_colour(widget._thumb.value),
        "backgroundImage": THUMB_GRADIENT,
        "boxShadow": ", ".join(s.css() for s in (outer, ring)),
        "borderTopLeftRadius": THUMB_RADIUS, "borderTopRightRadius": THUMB_RADIUS})}
    for i, lab in enumerate(g.labels):
        parts[f"l{i + 1}"] = {"rect": _rect(lab.rect), "style": plain_part({
            "color": css_colour(text), "fontSize": fmt_px(em),
            "paddingTop": fmt_px(LABEL_PADDING_EM * em),
            "paddingBottom": fmt_px(LABEL_PADDING_EM * em)})}
        if widget.ticked:
            parts[f"k{i + 1}"] = {"rect": _rect(lab.tick), "style": plain_part({
                "color": css_colour(text), "backgroundColor": css_colour(_c("labelColor"))})}
    return {"style": root.css(), "parts": parts, "box": _rect(g.box)}
