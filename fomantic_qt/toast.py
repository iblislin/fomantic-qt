# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, toast.css and the toast
# module's default settings (MIT); see NOTICE.
"""Fomantic toasts: `$.toast({...})` as a Qt widget.

``Toast(width, height, position)`` is the area a toast container occupies (the
container the module creates inside its `context`, absolutely positioned at one
of its corners): transparent, painting nothing until ``show_toast`` is called.
The toast itself is Fomantic's `.toast-box` with its `.ui.toast` (a coloured
`info` / `success` / `warning` / `error` / `neutral` box with an optional bold
title, a message and an optional close icon).

The module's lifecycle, with its defaults, is reproduced:

1. ``show``: the box scales in 0.8 -> 1 and fades in over 500 ms (transition
   module, `scale in`, `ease`); `.visible` is set at once.
2. ``displayTime`` (3000 ms; 0 = until dismissed) is a separate invisible
   `progressWait` animation (opacity 1 -> 0, linear) that closes the toast when it
   ends; hovering the box pauses it (`pauseOnHover`). There is no progress bar by
   default (`showProgress: false`).
3. ``close``: `.visible` is removed at once and the box scales out 1 -> 0.9 while
   fading out over 500 ms; then it is made invisible and its wrapper collapses over
   500 ms (jQuery `hide`, `easeOutCubic`, which is what stacks other toasts up
   again) before the box leaves the DOM.
4. A click on the toast closes it (`closeOnClick`), unless it has a close icon (then
   only the icon closes it).

Not ported: `left` / `center` positions, horizontal and attached containers, actions,
images, progress bars, icons beside the content, several toasts stacked in one
container (and so the collapse's effect on its neighbours), `inverted` and the
colour names other than the five above.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, baseline, draw_text, font, paint_box, plain_part,
                              rounded)
from fomantic_qt._css import (CssPx, Track, bezier_of, colour, css_colour, easing_curve, fmt_px, ms,
                              px, mark_px)
from fomantic_qt.config import css_px
from fomantic_qt._snap import snap
from fomantic_qt.segment import shadows as parse_shadows

__all__ = ["Toast", "TOKENS", "TRANSITIONS", "SETTINGS", "CLASSES", "POSITIONS", "layout",
           "declared_transitions", "measure"]

CLASSES = ("info", "success", "warning", "error", "neutral")
POSITIONS = ("top right", "bottom right")

# Fomantic LESS variables in the toast scope (site.variables, then toast.variables),
# resolved. Same value forms as fomantic_qt.tokens.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "toastContainerDistance": "12px",
    "toastWidth": "350px",
    "toastBorderRadius": "4px",
    "toastMarginBottom": "-0.14px",
    "toastLeftRightMargin": "1px",
    "toastBoxMarginBottom": "7px",
    "toastTextColor": "rgba(255, 255, 255, 0.9)",
    "toastNeutralTextColor": "rgba(0, 0, 0, 0.87)",
    "toastInfoColor": "#31ccec",
    "toastWarningColor": "#f2c037",
    "toastErrorColor": "#db2828",
    "toastSuccessColor": "#21ba45",
    "toastNeutralColor": "#ffffff",
    "toastCloseTopDistance": "4.2px",
    "toastCloseRightDistance": "4.2px",
    "toastCloseOpacity": "0.7",
    "toastOpacityOnHover": "1",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "toastLeftRightMargin", "toastWidth")
T = TOKENS

# The module's JS defaults ($.fn.toast.settings) and the transition module's
# `scale` keyframes (transition.css: scaleIn 0.8 -> 1, scaleOut 1 -> 0.9, with opacity).
SETTINGS: dict = {
    "displayTime": 3000,
    "showDuration": 500,
    "hideDuration": 500,
    "closeDuration": 500,       # the wrapper's collapse, `closeEasing: 'easeOutCubic'`
    "easing": "ease",           # transition.css `.transition { animation-timing-function }`
    "scale_in": 0.8,
    "scale_out": 0.9,
    "pauseOnHover": True,
    "closeOnClick": True,
}

# Literals of toast.css / header.css / icon.css that are not LESS variables.
BORDER_COLOUR = "rgba(34, 36, 38, 0.12)"   # `@toastBoxBorder`
BOX_SHADOW = CssPx("0px 2px 4px 0px rgba(34, 36, 38, 0.12), "
                   "0px 2px 10px 0px rgba(34, 36, 38, 0.15)")  # `.toast-box.floating`
PADDING_EM = (0.78571429, 1.0)             # `.ui.toast { padding: 0.78571429em 1em }` (@inputPadding)
HEADER_PX = 18.0                            # `.ui.header` default size (1.28571429rem)
HEADER_WEIGHT = 700                         # `.ui.toast > .content > .header { font-weight: bold }`
HEADER_LINE_EM = 1.28571429                 # `.ui.header { line-height: 1.28571429em }`
MESSAGE_LINE = 19.999                       # `line-height: 1.4285em` of 14 px
ICON_WIDTH_EM = 1.18                        # `i.icon { width: 1.18em }`
CLOSE_OPACITY_HOVER = 1.0                   # `.close.icon:hover`
PAINT_OUTSET = 18                           # px: the 10 px blur (3 sigma) + 2 px offset, rounded up

# Machine-readable animation table (tier 3): the close icon's opacity fade; the
# box's scale and the display timer are CSS animations / JS settings, compared by
# sampled frames.
TRANSITIONS: list[dict] = [{"property": "opacity", "duration": "defaultDuration",
                            "easing": "defaultEasing", "delay_ms": 0.0}]

CLEAR = QColor(0, 0, 0, 0)


def _c(name: str) -> QColor:
    return colour(T[name])


def _px(name: str) -> float:
    return px(T[name])


def lu_floor(v: float) -> float:
    """A length in Chromium's LayoutUnit (1/64 px), rounded down."""
    import math
    return math.floor(v * 64 + 1e-9) / 64


def lu_trunc(v: float) -> float:
    """A length truncated towards zero to 1/64 px (a negative margin: -0.14 px is -0.125)."""
    return int(v * 64) / 64


def lu_round(v: float) -> float:
    """A length rounded to the nearest 1/64 px (a 19.999 px line is a 20 px line box)."""
    import math
    return math.floor(v * 64 + 0.5) / 64


def colours(cls: str) -> tuple[QColor, QColor]:
    """(`.ui.toast` background, text colour) for a class."""
    if cls not in CLASSES:
        raise ValueError(f"unknown toast class {cls!r}")
    if cls == "neutral":
        return _c("toastNeutralColor"), _c("toastNeutralTextColor")
    return _c(f"toast{cls.capitalize()}Color"), _c("toastTextColor")


def icon_box_width() -> float:
    import math
    return math.floor(ICON_WIDTH_EM * _px("emSize") * 64) / 64


# -- geometry --------------------------------------------------------------------

@dataclass
class ToastGeometry:
    container: QRectF
    box: QRectF
    toast: QRectF
    header: QRectF | None
    message: QRectF
    close: QRectF | None
    wait: QRectF
    text_x: float
    header_baseline: float
    message_baseline: float


def box_height(title: bool) -> float:
    em = _px("emSize")
    header = lu_floor(HEADER_LINE_EM * css_px(HEADER_PX)) if title else 0.0
    toast = 2 * lu_floor(PADDING_EM[0] * em) + header + lu_round(css_px(MESSAGE_LINE))
    return 2.0 + toast + lu_trunc(_px("toastMarginBottom"))


def layout(host_w: float, host_h: float, position: str, title: bool, close: bool,
           margin: float = PAINT_OUTSET) -> ToastGeometry:
    """Where toast.css puts the container, box, toast and their children, in widget
    coordinates (``margin`` is the outset around the host rectangle)."""
    if position not in POSITIONS:
        raise ValueError(f"unported toast position {position!r}; known: {POSITIONS}")
    m = float(margin)
    em = _px("emSize")
    dist = _px("toastContainerDistance")
    width = _px("toastWidth")
    pad_v, pad_h = lu_floor(PADDING_EM[0] * em), PADDING_EM[1] * em
    header_h = lu_floor(HEADER_LINE_EM * css_px(HEADER_PX)) if title else 0.0
    message_h = lu_round(css_px(MESSAGE_LINE))
    toast_h = 2 * pad_v + header_h + message_h
    bh = box_height(title)
    ch = bh + _px("toastBoxMarginBottom")
    x = host_w - dist - width
    y = dist if position.startswith("top") else host_h - dist - ch
    container = QRectF(m + x, m + y, width, ch)
    box = QRectF(m + x, m + y, width, bh)
    lr = _px("toastLeftRightMargin")
    toast = QRectF(box.x() + 1.0 - lr, box.y() + 1.0, width - 2.0 + 2 * lr, toast_h)
    tx = toast.x() + pad_h
    inner_w = toast.width() - 2 * pad_h
    top = toast.y() + pad_v
    header = QRectF(tx, top, inner_w, header_h) if title else None
    mtop = top + header_h
    message = QRectF(tx, mtop, inner_w, message_h)
    closer = None
    if close:
        w = icon_box_width()
        closer = QRectF(toast.right() - _px("toastCloseRightDistance") - w,
                        toast.y() + _px("toastCloseTopDistance"), w, em)
    wait = QRectF(tx, mtop + message_h, 0.0, 0.0)
    hb = baseline(top, header_h, css_px(HEADER_PX), HEADER_WEIGHT) if title else 0.0
    mb = baseline(mtop, message_h, em, 400)
    return ToastGeometry(container, box, toast, header, message, closer, wait, tx, hb, mb)


def scaled(rect: QRectF, origin: QPointF, s: float) -> QRectF:
    """``rect`` under `transform: scale(s)` about ``origin`` (what getBoundingClientRect reports)."""
    return QRectF(origin.x() + (rect.x() - origin.x()) * s, origin.y() + (rect.y() - origin.y()) * s,
                  rect.width() * s, rect.height() * s)


def transform_css(s: float, at_rest: bool) -> str:
    if at_rest:
        return "none"
    return f"matrix({s:.6g}, 0, 0, {s:.6g}, 0, 0)"


# -- the widget ------------------------------------------------------------------

class Toast(BoxWidget):
    """The area of a toast container, ``width`` x ``height`` px, at one corner of which
    the toast appears."""

    clicked = Signal()          # a click inside the area (the harness counts it)
    phaseChanged = Signal(str)

    def __init__(self, width: float = 428.0, height: float = 130.0,
                 position: str = "top right", parent: QWidget | None = None):
        super().__init__(parent)
        layout(width, height, position, True, False)  # validate early
        self._w, self._h, self.position = width, height, position
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        self._phase = "none"
        self._cfg: dict = {}
        self._scale, self._opacity = 1.0, 1.0
        self._open = False
        self._hover_box = False
        self._hover_close = False
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the close icon's tabindex is not ported
        self._in = self._anim(SETTINGS["showDuration"], SETTINGS["easing"], self._step_in)
        self._out = self._anim(SETTINGS["hideDuration"], SETTINGS["easing"], self._step_out)
        self._wait = self._anim(SETTINGS["displayTime"], "linear", self._step_wait)
        self._collapse = QVariantAnimation(self)
        self._collapse.setStartValue(0.0)
        self._collapse.setEndValue(1.0)
        self._collapse.setDuration(SETTINGS["closeDuration"])
        self._in.finished.connect(self._in_done)
        self._out.finished.connect(self._out_done)
        self._wait.finished.connect(self._wait_done)
        self._collapse.finished.connect(self._collapse_done)
        self._close_opacity = Track(self, "opacity", float(T["toastCloseOpacity"]),
                                    ms(T["defaultDuration"]), T["defaultEasing"], self.update)
        self._wait_value = 1.0
        self._pressed: str | None = None
        self.resize(self.sizeHint())

    def _anim(self, duration: float, easing: str, step) -> QVariantAnimation:
        a = QVariantAnimation(self)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setDuration(round(duration))
        a.setEasingCurve(easing_curve(easing))
        a.valueChanged.connect(step)
        return a

    # -- the module's lifecycle ------------------------------------------------------
    def show_toast(self, message: str, title: str = "", cls: str = "neutral",
                   close_icon: bool = False, display_time: float | None = None) -> None:
        """`$('body').toast({...})` with the module's defaults."""
        if self._phase in ("in", "shown", "out", "collapse"):
            self._reset()
        colours(cls)  # validate
        dt = SETTINGS["displayTime"] if display_time is None else display_time
        self._cfg = {"message": message, "title": title, "cls": cls, "close": close_icon,
                     "display_time": dt,
                     "close_on_click": SETTINGS["closeOnClick"] and not close_icon}
        self._open = True
        self._phase = "in"
        self._scale, self._opacity = SETTINGS["scale_in"], 0.0
        self._wait_value = 1.0
        self._in.stop()
        self._in.setCurrentTime(0)
        self._in.start()
        if dt > 0:
            self._wait.setDuration(round(dt))
            self._wait.stop()
            self._wait.setCurrentTime(0)
            self._wait.start()
        self._sync_pause()
        self._relayout()
        self.phaseChanged.emit(self._phase)

    def close_toast(self) -> None:
        """`module.close`: `.visible` goes at once, the box scales and fades out."""
        if self._phase not in ("in", "shown"):
            return
        self._open = False
        self._in.stop()
        self._wait.stop()
        self._phase = "out"
        self._scale, self._opacity = 1.0, 1.0
        self._out.stop()
        self._out.setCurrentTime(0)
        self._out.start()
        self.phaseChanged.emit(self._phase)
        self.update()

    def _reset(self) -> None:
        for a in (self._in, self._out, self._wait, self._collapse):
            a.stop()
        self._phase = "none"
        self._open = False
        self._scale = self._opacity = 1.0
        self.update()

    def _step_in(self, value) -> None:
        if self._phase == "in":
            e = float(value)
            self._scale = SETTINGS["scale_in"] + (1.0 - SETTINGS["scale_in"]) * e
            self._opacity = e
            self.update()

    def _step_out(self, value) -> None:
        if self._phase == "out":
            e = float(value)
            self._scale = 1.0 + (SETTINGS["scale_out"] - 1.0) * e
            self._opacity = 1.0 - e
            self.update()

    def _step_wait(self, value) -> None:
        v = float(value)
        if v >= 1.0 and self._wait.state() != QVariantAnimation.State.Stopped:
            # `progressWait` has no fill-mode: once it ends the span is back at opacity 1,
            # and its `animationend` closes the toast (a tier 3 seek to the end ends a
            # paused animation too, so this cannot wait for `finished`).
            self._wait_value = 1.0
            self._wait_done()
        elif v < 1.0:
            self._wait_value = 1.0 - v

    def _in_done(self) -> None:
        if self._phase == "in":
            self._phase = "shown"
            self._scale = self._opacity = 1.0
            self.update()
            self.phaseChanged.emit(self._phase)

    def _out_done(self) -> None:
        if self._phase == "out":
            self._phase = "collapse"      # `onBeforeHide`: opacity 0, the wrapper collapses
            self._opacity = 0.0
            self._collapse.stop()
            self._collapse.setCurrentTime(0)
            self._collapse.start()
            self.update()
            self.phaseChanged.emit(self._phase)

    def _collapse_done(self) -> None:
        if self._phase == "collapse":
            self._phase = "gone"
            self.update()
            self.phaseChanged.emit(self._phase)

    def _wait_done(self) -> None:
        if self._phase in ("in", "shown"):
            self.close_toast()

    def _sync_pause(self) -> None:
        """`.toast-box:hover .pausable.progressing { animation-play-state: paused }`."""
        if not SETTINGS["pauseOnHover"]:
            return
        a = self._wait
        if self._hover_box and a.state() == QVariantAnimation.State.Running:
            a.pause()
        elif not self._hover_box and a.state() == QVariantAnimation.State.Paused:
            a.resume()

    # -- state -----------------------------------------------------------------------------
    def phase(self) -> str:
        return self._phase

    def is_open(self) -> bool:
        """The toast has `.visible`: from show until close starts."""
        return self._open

    def boxes(self) -> int:
        """How many `.toast-box` elements are in the container."""
        return 0 if self._phase in ("none", "gone") else 1

    def state(self) -> str:
        if self._phase in ("none", "gone"):
            return "default"
        if self._phase == "in":
            return "showing-timed" if self._cfg.get("display_time", 0) > 0 else "showing"
        if self._phase in ("out", "collapse"):
            return "hiding"
        return "close-hover" if self._hover_close else "shown"

    def animations(self) -> list[QVariantAnimation]:
        return [self._in, self._out, self._wait, self._collapse, self._close_opacity.anim]

    def tracks(self) -> list[Track]:
        return [self._close_opacity]

    # -- geometry ----------------------------------------------------------------------------
    def layout(self) -> ToastGeometry:
        c = self._cfg
        return layout(self._w, self._h, self.position, bool(c.get("title", True)),
                      bool(c.get("close", False)))

    def box_origin(self, g: ToastGeometry | None = None) -> QPointF:
        return (g or self.layout()).box.center()

    def scaled_geometry(self) -> ToastGeometry:
        """The geometry as getBoundingClientRect reports it under the box's scale."""
        g = self.layout()
        if self._phase in ("none", "gone"):
            return g
        o, s = self.box_origin(g), self._scale
        f = lambda r: None if r is None else scaled(r, o, s)  # noqa: E731
        return ToastGeometry(g.container, f(g.box), f(g.toast), f(g.header), f(g.message),
                             f(g.close), f(g.wait), g.text_x, g.header_baseline,
                             g.message_baseline)

    def _relayout(self) -> None:
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        m = self.margins
        return QSize(round(self._w + m[1] + m[3]), round(self._h + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def _hit(self, pos) -> str | None:
        if self._phase not in ("in", "shown"):
            return None
        g = self.scaled_geometry()
        p = QPointF(pos)
        if g.close is not None and g.close.contains(p):
            return "close"
        if g.toast.contains(p):
            return "toast"
        if g.box.contains(p):
            return "box"
        return None

    # -- events ----------------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._set_hover(self._hit(event.position()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._set_hover(None)
        super().leaveEvent(event)

    def _set_hover(self, hit: str | None) -> None:
        box, close = hit is not None, hit == "close"
        if box != self._hover_box:
            self._hover_box = box
            self._sync_pause()
        if close != self._hover_close:
            self._hover_close = close
            self._close_opacity.retarget(float(T["toastOpacityOnHover"]) if close
                                         else float(T["toastCloseOpacity"]))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = self._hit(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pressed, self._pressed = self._pressed, None
            hit = self._hit(event.position())
            if pressed is not None and hit is not None:
                if hit == "close" and pressed == "close":
                    self.close_toast()
                elif self._cfg.get("close_on_click") and pressed in ("toast", "close") \
                        and hit in ("toast", "close"):
                    self.close_toast()
            if self.box_rect().contains(event.position()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- painting ---------------------------------------------------------------------------------
    def box_box(self) -> Box:
        return Box(background=CLEAR, color=_c("toastNeutralTextColor"),
                   border_width=(1.0, 1.0, 1.0, 1.0), border_color=colour(BORDER_COLOUR),
                   radius=_px("toastBorderRadius"), shadows=parse_shadows(BOX_SHADOW),
                   font_px=_px("emSize"))

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._phase in ("none", "gone", "collapse"):
            return
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = QPainter(layer)
        self._paint(lp)
        lp.end()
        p = QPainter(self)
        p.setOpacity(self._opacity)
        g = self.layout()
        o = self.box_origin(g)
        p.translate(o)
        p.scale(self._scale, self._scale)
        p.translate(-o)
        p.drawImage(0, 0, layer)
        p.end()

    def _paint(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        g = self.layout()
        c = self._cfg
        bg, fg = colours(c["cls"])
        paint_box(p, snap(g.box), self.box_box())
        p.fillPath(rounded(snap(g.toast), _px("toastBorderRadius")), bg)
        if g.header is not None:
            p.setFont(font(css_px(HEADER_PX), HEADER_WEIGHT))
            p.setPen(fg)
            draw_text(p, QPointF(g.text_x, g.header_baseline), c["title"])
        p.setFont(font(_px("emSize"), 400))
        p.setPen(fg)
        draw_text(p, QPointF(g.text_x, g.message_baseline), c["message"])
        if g.close is not None:
            size = round(_px("emSize"))
            img = _icon.render("close", size, fg)
            p.save()
            p.setOpacity(self._close_opacity.value)
            p.drawImage(QPointF(g.close.x() + (g.close.width() - size) / 2, g.close.y()), img)
            p.restore()


# -- what the harness reads ------------------------------------------------------------

def declared_transitions(widget: Toast) -> list[dict]:
    """The close icon's opacity fade, read back from the live animation. Only a toast
    with a close icon has one."""
    if not widget._cfg.get("close"):
        return []
    track = widget._close_opacity
    curve = track.anim.easingCurve()
    return [{"part": "close", "property": "opacity",
             "duration_ms": float(track.anim.duration()), "delay_ms": TRANSITIONS[0]["delay_ms"],
             "easing_type": curve.type().name, "bezier": bezier_of(curve)}]


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Toast) -> dict:
    """Root style, the container / box / toast / header / message / close / wait parts and
    the host rectangle (widget coordinates)."""
    m = widget.margins
    host = QRectF(m[3], m[0], widget._w, widget._h)
    root = Box(background=CLEAR, color=_c("toastNeutralTextColor"), font_px=_px("emSize"))
    out = {"style": root.css(), "parts": {}, "box": _rect(host)}
    if widget._phase in ("none", "gone"):
        return out
    c = widget._cfg
    g = widget.scaled_geometry()
    bg, fg = colours(c["cls"])
    at_rest = widget._phase in ("shown",) and widget._scale == 1.0
    em = _px("emSize")
    box = widget.box_box()
    text = _c("toastNeutralTextColor")
    parts = out["parts"]
    parts["container"] = {"rect": _rect(g.container), "style": plain_part({
        "color": css_colour(text), "marginLeft": fmt_px(_px("toastContainerDistance"))})}
    parts["box"] = {"rect": _rect(g.box), "style": plain_part({
        **box.part_css(), "opacity": f"{round(widget._opacity, 4):g}",
        "transform": transform_css(widget._scale, at_rest),
        "marginBottom": fmt_px(_px("toastBoxMarginBottom"))})}
    r = _px("toastBorderRadius")
    parts["toast"] = {"rect": _rect(g.toast), "style": plain_part({
        "color": css_colour(fg), "backgroundColor": css_colour(bg),
        "borderTopLeftRadius": fmt_px(r), "borderTopRightRadius": fmt_px(r),
        "paddingTop": fmt_px(PADDING_EM[0] * em), "paddingBottom": fmt_px(PADDING_EM[0] * em),
        "paddingLeft": fmt_px(PADDING_EM[1] * em), "paddingRight": fmt_px(PADDING_EM[1] * em),
        "marginLeft": fmt_px(-_px("toastLeftRightMargin")),
        "marginRight": fmt_px(-_px("toastLeftRightMargin"))})}
    if g.header is not None:
        parts["header"] = {"rect": _rect(g.header), "style": plain_part({
            "color": css_colour(fg), "fontSize": fmt_px(css_px(HEADER_PX)),
            "fontWeight": str(HEADER_WEIGHT),
            "lineHeight": fmt_px(HEADER_LINE_EM * css_px(HEADER_PX))})}
    parts["message"] = {"rect": _rect(g.message), "style": plain_part({
        "color": css_colour(fg), "fontSize": fmt_px(em), "fontWeight": "400",
        "lineHeight": fmt_px(css_px(MESSAGE_LINE))})}
    if g.close is not None:
        parts["close"] = {"rect": _rect(g.close), "style": plain_part({
            "color": css_colour(fg), "opacity": f"{round(widget._close_opacity.value, 4):g}"})}
    if c["display_time"] > 0:
        parts["wait"] = {"rect": _rect(g.wait), "style": plain_part({
            "color": css_colour(fg), "opacity": f"{round(widget._wait_value, 4):g}"})}
    return out
