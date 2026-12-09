# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and the modal / dimmer
# modules' default settings (MIT); see NOTICE.
"""Fomantic `.ui.modal` with its dimmer: header, content, actions.

``Modal(parent, title, text, buttons, size)`` is a child widget that fills
``parent`` the way a dimmer fills its `.dimmable` context, with the `.ui.modal`
box centred in it. ``show_modal()`` fades the dimmer in and scales the box in
(both 500 ms, `ease`, the modules' defaults); afterwards focus moves to the
first action, Tab and Shift+Tab stay inside the modal, Escape or a click on the
dimmer closes it, and focus returns to where it was.

Every visual value of the box comes from ``TOKENS`` (the modal's LESS scope:
site.variables then modal.variables); the dimmer's (dimmer.variables, a scope no
component owns yet) are ``DIMMER``; the modules' JS defaults are ``SETTINGS``.
The widths follow modal.css's media queries on the window width: the
``computer`` and larger px widths are tokens, the tablet and mobile percentages
(`88%` x ratio, `95%`) are constants outside tier 1, which compares only
what ``token_specs`` can normalise.

Not ported: the close icon, `fullscreen`, `basic`, `inverted`, aligned and
scrolling modals, the larger sizes, approve / deny classes on actions.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt._box import Box, BoxWidget, baseline, draw_text, font, paint_box
from fomantic_qt._css import colour as css, mark_px
from fomantic_qt._css import easing_curve, px
from fomantic_qt import dimmer as _dimmer
from fomantic_qt._textflow import lu_floor, lu_round, wrap
from fomantic_qt.button import Button
from fomantic_qt.popup import snap
from fomantic_qt.segment import shadows as parse_shadows

__all__ = ["Modal", "TOKENS", "DIMMER", "SETTINGS", "SIZES", "modal_width", "layout",
           "resolve", "declared_transitions"]

SIZES = ("mini", "tiny", "small", "medium")
_RATIOS = {"mini": 0.4, "tiny": 0.6, "small": 0.8, "medium": 1.0}

# Lengths are px at the modal's font size (1rem = 14 px).
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "background": "#ffffff",
    "borderRadius": "4px",                 # 0.28571429rem
    "boxShadow": "1px 3px 3px 0px rgba(0, 0, 0, 0.2), 1px 3px 15px 2px rgba(0, 0, 0, 0.2)",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "headerVerticalPadding": "17.5px",     # 1.25rem
    "headerHorizontalPadding": "21px",     # 1.5rem
    "headerBackground": "#ffffff",
    "headerColor": "rgba(0, 0, 0, 0.85)",
    "headerFontWeight": "bold",
    "miniHeaderSize": "18.2px",            # 1.3em
    "tinyHeaderSize": "18.2px",
    "smallHeaderSize": "18.2px",
    "headerFontSize": "20px",              # 1.42857143rem, the default size
    "contentFontSize": "14px",
    "contentPadding": "21px",              # 1.5rem
    "contentLineHeight": "1.4",
    "contentBackground": "#ffffff",
    "actionBackground": "#f9fafb",
    "actionPadding": "14px",               # 1rem
    "buttonDistance": "10.5px",            # 0.75em
    "computerWidth": "850px",
    "largeMonitorWidth": "900px",
    "widescreenMonitorWidth": "950px",
    "miniComputerWidth": "340px",
    "tinyComputerWidth": "510px",
    "smallComputerWidth": "680px",
    "miniLargeMonitorWidth": "360px",
    "tinyLargeMonitorWidth": "540px",
    "smallLargeMonitorWidth": "720px",
    "miniWidescreenMonitorWidth": "380px",
    "tinyWidescreenMonitorWidth": "570px",
    "smallWidescreenMonitorWidth": "760px",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "boxShadow", "computerWidth", "largeMonitorWidth", "miniComputerWidth",
        "miniLargeMonitorWidth", "miniWidescreenMonitorWidth", "smallComputerWidth",
        "smallLargeMonitorWidth", "smallWidescreenMonitorWidth", "tinyComputerWidth",
        "tinyLargeMonitorWidth", "tinyWidescreenMonitorWidth", "widescreenMonitorWidth")

# dimmer.variables (`.ui.dimmer`) are fomantic_qt.dimmer's tokens (tier 1 of the
# dimmer component); the modal reads its colour and padding from there, and its
# tier 2 still compares them on the dimmer part and, through the fade, tier 3.
DIMMER: dict[str, str] = {k: _dimmer.TOKENS[k] for k in ("backgroundColor", "padding")}

# The modal's and the dimmer's JS defaults: `duration: 500` with `transition:
# 'scale'` (transition.css scaleIn 0.8 -> 1, scaleOut 1 -> 0.9, both with
# opacity, `ease`) for the box, and the dimmer's `fade` over the same duration.
# `transform-origin: 50% 25%` is modal.css.
SETTINGS: dict = {
    "duration": 500,
    "easing": "ease",
    "scale_in": 0.8,
    "scale_out": 0.9,
    "origin": (0.5, 0.25),
}

# modal.css's tablet (768-991 px) and mobile (<768 px) widths, as fractions of
# the containing block: 88% x the size's ratio, 95% for every size.
TABLET_WIDTH = 0.88
MOBILE_WIDTH = 0.95

HEADER_LINE_HEIGHT = 1.28571429  # em; `.ui.modal > .header:not(.ui)` in modal.css (not a variable)
OUTSET = 28  # px: the 15 px blur (3 sigma = 22.5) + 2 px spread + 3 px offset
_WEIGHTS = {"bold": 700, "normal": 400}


def modal_width(size: str, window_width: float, container_width: float) -> float:
    """The modal's border-box width: modal.css's media queries on the window."""
    T = TOKENS
    if size not in SIZES:
        raise ValueError(f"unknown modal size {size!r}")
    if window_width < 768:
        return MOBILE_WIDTH * container_width
    if window_width < 992:
        return TABLET_WIDTH * _RATIOS[size] * container_width
    tier = "Computer" if window_width < 1200 else (
        "LargeMonitor" if window_width < 1920 else "WidescreenMonitor")
    name = f"{size}{tier}Width" if size != "medium" else (
        {"Computer": "computerWidth", "LargeMonitor": "largeMonitorWidth",
         "WidescreenMonitor": "widescreenMonitorWidth"}[tier])
    return px(T[name])


@dataclass
class ButtonSpec:
    text: str
    variant: str = "default"
    name: str = ""


@dataclass
class ModalStyle:
    em: float
    box: Box                    # the modal's own box (white, radius, shadows)
    header_px: float
    header_line_height: float
    header_pad: tuple[float, float]       # vertical, horizontal
    header_colour: QColor
    border: QColor
    content_px: float
    content_line_height: float
    content_pad: float
    action_background: QColor
    action_pad: float
    button_distance: float
    button_margin_right: float


def resolve(size: str = "tiny") -> ModalStyle:
    """modal.css's cascade for one size, flattened."""
    T = TOKENS
    if size not in SIZES:
        raise ValueError(f"unknown modal size {size!r}")
    box = Box(background=css(T["background"]), color=css("rgba(0, 0, 0, 0.87)"),
              radius=px(T["borderRadius"]), shadows=parse_shadows(T["boxShadow"]),
              font_px=px(T["emSize"]))
    header_px = px(T["headerFontSize" if size == "medium" else f"{size}HeaderSize"])
    return ModalStyle(
        em=px(T["emSize"]), box=box, header_px=header_px,
        header_line_height=HEADER_LINE_HEIGHT * header_px,
        header_pad=(px(T["headerVerticalPadding"]), px(T["headerHorizontalPadding"])),
        header_colour=css(T["headerColor"]), border=css(T["borderColor"]),
        content_px=px(T["contentFontSize"]),
        content_line_height=float(T["contentLineHeight"]) * px(T["contentFontSize"]),
        content_pad=px(T["contentPadding"]),
        action_background=css(T["actionBackground"]), action_pad=px(T["actionPadding"]),
        button_distance=px(T["buttonDistance"]), button_margin_right=0.25 * px(T["emSize"]))


@dataclass
class Layout:
    width: float
    header_lines: list[str]
    content_lines: list[str]
    header_h: float
    content_h: float
    actions_h: float
    buttons: list[QRectF]         # in the modal box's coordinates

    @property
    def height(self) -> float:
        return self.header_h + self.content_h + self.actions_h


def layout(size: str, window_width: float, container_width: float, title: str, text: str,
           button_sizes: list[QSize]) -> Layout:
    """Heights as Chromium lays them out (1/64 px units), and the action buttons'
    positions: inline-blocks right-aligned in the actions row, each with the
    `.75em` left margin (modal.css) and the `.25em` right margin (button.css)."""
    s = resolve(size)
    w = modal_width(size, window_width, container_width)
    vp, hp = s.header_pad
    header_lines = wrap(title, w - 2 * hp, s.header_px, 700)
    header_h = (2 * vp + len(header_lines) * lu_round(s.header_line_height)) + 1.0 \
        if header_lines else 0.0
    content_lines = wrap(text, w - 2 * s.content_pad, s.content_px, 400)
    content_h = 2 * s.content_pad + len(content_lines) * lu_floor(s.content_line_height)
    row_h = float(max((b.height() for b in button_sizes), default=0))
    actions_h = 1.0 + 2 * s.action_pad + row_h if button_sizes else 0.0
    top = header_h + content_h + 1.0 + s.action_pad
    right = w - s.action_pad - s.button_margin_right
    rects: list[QRectF] = []
    for size_ in reversed(button_sizes):
        left = right - size_.width()
        rects.append(QRectF(left, top, size_.width(), size_.height()))
        right = left - s.button_margin_right - s.button_distance
    rects.reverse()
    return Layout(w, header_lines, content_lines, header_h, content_h, actions_h, rects)


def _top_rounded(rect: QRectF, r: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect.adjusted(0, 0, 0, r), r, r)
    clip = QPainterPath()
    clip.addRect(rect)
    return path.intersected(clip)


def _bottom_rounded(rect: QRectF, r: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect.adjusted(0, -r, 0, 0), r, r)
    clip = QPainterPath()
    clip.addRect(rect)
    return path.intersected(clip)


def _blur() -> None:
    w = QApplication.focusWidget()
    if w is not None:
        w.clearFocus()


class _Box(BoxWidget):
    """The `.ui.modal` box: chrome and text painted here, actions as child buttons."""

    def __init__(self, owner: "Modal"):
        super().__init__(owner)
        self.owner = owner
        o = float(OUTSET)
        self.margins = (o, o, o, o)

    def mousePressEvent(self, event) -> None:  # a press inside the modal is not a dimmer click
        _blur()   # a browser blurs the focused element when a non-focusable one is pressed
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        event.accept()

    def paintEvent(self, event) -> None:
        o = self.owner
        s, lay = resolve(o._size), o._layout
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        r = s.box.radius
        paint_box(p, rect, s.box)
        x0, y0, w = rect.x(), rect.y(), rect.width()
        header_b = snap(lay.header_h)
        content_b = snap(lay.header_h + lay.content_h)
        total_b = round(rect.height())
        if lay.header_h:
            white = css(TOKENS["headerBackground"])
            p.fillPath(_top_rounded(QRectF(x0, y0, w, header_b), r), white)
            p.fillRect(QRectF(x0, y0 + header_b - 1, w, 1), s.border)
        if lay.actions_h:
            p.fillPath(_bottom_rounded(QRectF(x0, y0 + content_b, w, total_b - content_b), r),
                       s.action_background)
            p.fillRect(QRectF(x0, y0 + content_b, w, 1), s.border)
        vp, hp = s.header_pad
        p.setPen(s.header_colour)
        p.setFont(font(s.header_px, 700))
        y = vp
        for line in lay.header_lines:
            draw_text(p, QPointF(x0 + hp, y0 + baseline(y, lu_round(s.header_line_height),
                                                        s.header_px, 700)), line)
            y += lu_round(s.header_line_height)
        p.setPen(s.box.color)
        p.setFont(font(s.content_px, 400))
        y = lay.header_h + s.content_pad
        for line in lay.content_lines:
            draw_text(p, QPointF(x0 + s.content_pad, y0 + baseline(
                  y, lu_floor(s.content_line_height), s.content_px, 400)), line)
            y += lu_floor(s.content_line_height)
        p.end()


class Modal(QWidget):
    """The dimmer and the `.ui.modal` in it; ``parent`` is the dimmable context."""

    phaseChanged = Signal(str)

    def __init__(self, parent: QWidget, title: str = "", text: str = "",
                 buttons: tuple = (), size: str = "tiny"):
        super().__init__(parent)
        resolve(size)  # validate early
        self._size, self._title, self._text = size, title, text
        self._phase = "hidden"
        self._dim, self._scale, self._opacity = 0.0, 1.0, 1.0
        self._snapshot: QImage | None = None
        self._down_in_dimmer = False
        self._prev_focus: QWidget | None = None
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._box = _Box(self)
        self.buttons: list[Button] = []
        for spec in buttons:
            spec = spec if isinstance(spec, ButtonSpec) else ButtonSpec(*spec)
            b = Button(spec.text, spec.variant, self._box)
            b.setObjectName(spec.name)
            self.buttons.append(b)
        self._layout = self._compute_layout()
        self._dimmer_anim = self._make_anim(self._step_dimmer)
        self._box_anim = self._make_anim(self._step_box)
        self._box_anim.finished.connect(self._finished)
        parent.installEventFilter(self)
        self.hide()

    def _make_anim(self, step) -> QVariantAnimation:
        a = QVariantAnimation(self)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setDuration(round(SETTINGS["duration"]))
        a.setEasingCurve(easing_curve(SETTINGS["easing"]))
        a.valueChanged.connect(step)
        return a

    # -- state ----------------------------------------------------------------------
    def phase(self) -> str:
        """'hidden', 'in', 'shown' or 'out'."""
        return self._phase

    def state(self) -> str:
        return "open" if self._phase in ("in", "shown") else "closed"

    def animations(self) -> list[QVariantAnimation]:
        return [self._dimmer_anim, self._box_anim]

    def frame_parts(self) -> dict[str, dict[str, str]]:
        """The values the scale and fade interpolate, as computed styles. A browser
        reports `none` for the modal's transform once the animation is gone and
        the matrix while it is held at its end; ``at_rest()`` tells which."""
        s = self._scale
        return {"dimmer": {"opacity": f"{self._dim:.6g}"},
                "modal": {"opacity": f"{self._opacity:.6g}",
                          "transform": f"matrix({s:.6g}, 0, 0, {s:.6g}, 0, 0)"}}

    def at_rest(self) -> bool:
        """No animation is applied: the computed transform is `none`."""
        return self._phase in ("hidden", "shown")

    def focus_part(self) -> str | None:
        """The focused element's name: a button's object name, 'modal' for the box
        itself, None when focus is outside the modal."""
        w = QApplication.focusWidget()
        if w is None or not self.isAncestorOf(w) and w is not self:
            return None
        return w.objectName() if w in self.buttons else "modal"

    # -- geometry ---------------------------------------------------------------------
    def _compute_layout(self) -> Layout:
        win = self.window().width() if self.parentWidget() else 1000
        sizes = [b.sizeHint() for b in self.buttons]
        container = self.parentWidget().width() if self.parentWidget() else win
        return layout(self._size, win, container, self._title, self._text, sizes)

    def box_geometry(self) -> QRectF:
        """The modal's border box in this widget's coordinates: centred (the
        dimmer is a centring flex container), edges snapped like Chromium's."""
        lay = self._layout
        h = lay.height
        x = (self.width() - lay.width) / 2
        y = (self.height() - h) / 2
        left, top = snap(x), snap(y)
        return QRectF(left, top, snap(x + lay.width) - left, snap(y + h) - top)

    def relayout(self) -> None:
        parent = self.parentWidget()
        self.setGeometry(parent.rect())
        self._layout = self._compute_layout()
        g = self.box_geometry()
        self._box.setGeometry(round(g.x()) - OUTSET, round(g.y()) - OUTSET,
                              round(g.width()) + 2 * OUTSET, round(g.height()) + 2 * OUTSET)
        for b, r in zip(self.buttons, self._layout.buttons, strict=True):
            b.setGeometry(OUTSET + snap(r.x()), OUTSET + snap(r.y()),
                          snap(r.right()) - snap(r.x()), snap(r.bottom()) - snap(r.y()))

    def eventFilter(self, obj, event) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize \
                and self._phase != "hidden":
            self.relayout()
        return False

    # -- show / hide -----------------------------------------------------------------
    def show_modal(self) -> None:
        """modal('show'): the dimmer fades in and the box scales in."""
        if self._phase in ("in", "shown"):
            return
        if self._phase == "out":
            self._stop_anims()
            self._reset()
        self.relayout()
        self.raise_()
        self.show()
        self._box.show()
        self._begin("in")

    def hide_modal(self) -> None:
        """modal('hide'): an animation in flight completes first, then both fade out."""
        if self._phase == "in":
            self._complete_in()
        if self._phase == "shown":
            self._begin("out")

    def _begin(self, phase: str) -> None:
        self._phase = phase
        self._set_progress(0.0)
        # The box with its buttons as one transparent layer (grab() would fill its
        # background): it is scaled and faded as a whole while the box is hidden.
        img = QImage(self._box.size(), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        self._box.render(img, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        self._snapshot = img
        self._box.hide()
        for a in (self._dimmer_anim, self._box_anim):
            a.stop()
            a.setCurrentTime(0)
            a.start()
        self.phaseChanged.emit(phase)

    def _stop_anims(self) -> None:
        for a in (self._dimmer_anim, self._box_anim):
            a.stop()

    def _complete_in(self) -> None:
        self._stop_anims()
        self._finish("in")

    def _reset(self) -> None:
        self._phase = "hidden"
        self.hide()

    def _set_progress(self, p: float, which: str = "both") -> None:
        if which in ("both", "dimmer"):
            self._dim = p if self._phase == "in" else 1.0 - p
        if which in ("both", "box"):
            if self._phase == "in":
                self._scale = SETTINGS["scale_in"] + (1.0 - SETTINGS["scale_in"]) * p
                self._opacity = p
            else:
                self._scale = 1.0 + (SETTINGS["scale_out"] - 1.0) * p
                self._opacity = 1.0 - p
        self.update()

    def _step_dimmer(self, value) -> None:
        self._set_progress(float(value), "dimmer")

    def _step_box(self, value) -> None:
        self._set_progress(float(value), "box")

    def _finished(self) -> None:
        self._finish(self._phase)

    def _finish(self, phase: str) -> None:
        if phase == "in":
            self._phase = "shown"
            self._dim = self._opacity = self._scale = 1.0
            self._snapshot = None
            self._box.show()
            self._prev_focus = QApplication.focusWidget()   # modal.js save.focus
            if self.buttons:
                self.buttons[0].setFocus(Qt.FocusReason.TabFocusReason)  # autofocus
            else:
                self._box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                self._box.setFocus(Qt.FocusReason.OtherFocusReason)
        elif phase == "out":
            self._phase = "hidden"
            self._snapshot = None
            self.hide()
            prev, self._prev_focus = self._prev_focus, None
            if prev is not None:   # modal.js restore.focus
                prev.setFocus(Qt.FocusReason.OtherFocusReason)
        self.update()
        self.phaseChanged.emit(self._phase)

    # -- input -------------------------------------------------------------------------
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self._phase == "shown":
            self.hide_modal()   # the keyboard shortcut exists once the box has scaled in
            event.accept()
            return
        super().keyPressEvent(event)

    def focusNextPrevChild(self, next_: bool) -> bool:
        """Tab and Shift+Tab cycle through the actions: modal.js sends focus from
        the last input to the first, and back."""
        if self._phase != "shown" or not self.buttons:
            return super().focusNextPrevChild(next_)
        focus = QApplication.focusWidget()
        order = self.buttons
        i = order.index(focus) if focus in order else (-1 if next_ else 0)
        order[(i + (1 if next_ else -1)) % len(order)].setFocus(
            Qt.FocusReason.TabFocusReason if next_ else Qt.FocusReason.BacktabFocusReason)
        return True

    def mousePressEvent(self, event) -> None:
        self._down_in_dimmer = True    # a press on a button or the box never reaches here
        _blur()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        down, self._down_in_dimmer = self._down_in_dimmer, False
        if down and self._phase == "shown":
            self.hide_modal()          # modal.js event.mouseup on the dimmer
        event.accept()

    # -- painting ----------------------------------------------------------------------
    def paintEvent(self, event) -> None:
        if self._phase == "hidden":
            return
        p = QPainter(self)
        bg = css(DIMMER["backgroundColor"])
        if self._snapshot is None and self._dim == 1.0:
            p.fillRect(self.rect(), bg)   # at rest: the box paints itself on top
            p.end()
            return
        # The browser's modal is a child of the dimmer, so the dimmer is one layer
        # (its colour and the modal at the modal's own opacity) composited at the
        # dimmer's opacity. Two opacities drawn one after the other would not give
        # the same pixels.
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = QPainter(layer)
        lp.fillRect(layer.rect(), bg)
        if self._snapshot is not None:
            lp.setOpacity(self._opacity)
            lp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            ox, oy = SETTINGS["origin"]
            g = self.box_geometry()
            origin = QPointF(g.x() + g.width() * ox, g.y() + g.height() * oy)
            lp.translate(origin)
            lp.scale(self._scale, self._scale)
            lp.translate(-origin)
            lp.drawImage(self._box.geometry().topLeft(), self._snapshot)
        lp.end()
        p.setOpacity(self._dim)
        p.drawImage(0, 0, layer)
        p.end()


def declared_transitions(widget: Modal) -> list[dict]:
    """The modal and the dimmer animate through the transition module's keyframes
    (fade, scale), not a CSS `transition` of the box; the dimmer's own `transition:
    all 0.5s linear` is not what fades it, and the port has no counterpart, so
    nothing is declared."""
    return []
