# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, flyout.css and the flyout module's
# default settings (MIT); see NOTICE.
"""Fomantic `.ui.flyout`: a panel that slides in from a side of its `.pushable` context, with a
header, a content block, actions and a close icon (the flyout module).

``FlyoutContext(parent, direction, title, text, buttons, close_icon)`` is the context: ``pusher``
is the page's widget and ``flyout`` the panel. ``show_flyout()`` / ``hide_flyout()`` follow the
module: the flyout always `overlay`s the page (it never pushes it), sliding in over 500 ms with
`ease` while the page is dimmed; once it has slid in, focus moves to the first action, Tab and
Shift+Tab stay inside it, Escape hides it, and so do the close icon, a click on an action
(`approve` / `deny` in the module's markup) and a click on the dimmed page; when it has slid
out, focus returns to where it was.

Every visual value of the box comes from ``TOKENS`` (the flyout's LESS scope: site.variables then
flyout.variables) and the module's settings from ``SETTINGS``. The `.ui.header` inside is
`header.css`' default 18 px bold header; the layout follows flyout.css, which gives the header,
content and actions their own paddings and borders.

Not ported: `inverted`, `fullscreen`, the `wide` / `thin` / column widths on the harness side (the
library has the pixel widths), `scrolling` content, the `basic` / `centered` / `left` actions,
`blurring`, `exclusive`, `scrollLock` / `returnScroll`, the templates (`alert`, `confirm`,
`prompt`) and a flyout created from settings.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt._alive import holds_window, while_alive
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import Box, Exposed, baseline, draw_text, font, plain_part
from fomantic_qt._css import bezier_of, colour, css_colour, fmt_px, ms, px, mark_px
from fomantic_qt._timing import Chosen, Timing, timing
from fomantic_qt._window_keys import KEYS, listen, stop_listening, window_key
from fomantic_qt.config import css_px, root_px
from fomantic_qt._pushable import (DIRECTIONS, OUTSET, Context, Panel, paint_panel, parse_shadow,
                                   snap_px)
from fomantic_qt._textflow import lu_floor, lu_round, wrap
from fomantic_qt.button import Button

__all__ = ["Flyout", "FlyoutContext", "TOKENS", "SETTINGS", "WIDTHS", "layout", "measure",
           "declared_transitions", "DIRECTIONS"]

# flyout.variables (site.variables first), resolved; lengths in px at the 14 px rem.
TOKENS: dict[str, str] = {
    "perspective": "1500px",
    "duration": "500ms",
    "easing": "ease",
    "dimmerColor": "rgba(0, 0, 0, 0.4)",
    "dimmerTransition": "all 500ms",
    "blurredBackgroundColor": "rgba(0, 0, 0, 0.6)",
    "blurredEndFilter": "blur(5px) grayscale(0.7)",
    "canvasBackground": "#545454",
    "boxShadow": "0 0 20px rgba(34, 36, 38, 0.15)",
    "horizontalBoxShadow": "0 0 20px rgba(34, 36, 38, 0.15)",
    "verticalBoxShadow": "0 0 20px rgba(34, 36, 38, 0.15)",
    "bottomLayer": "1",
    "middleLayer": "2",
    "fixedLayer": "101",
    "topLayer": "102",
    "dimmerLayer": "1000",
    "actionBorder": "1px solid rgba(34, 36, 38, 0.15)",
    "actionBackground": "#f9fafb",
    "actionPadding": "14px",                    # 1rem
    "actionAlign": "right",
    "buttonDistance": "10.5px",                 # 0.75em
    "buttonCenteredDistance": "7px",            # 0.5em
    "buttonLeftDistance": "7px",
    "contentMinHeight": "calc(100vh - 9.1rem)",
    "contentMinHeightWithoutHeader": "calc(100vh - 4.7rem)",
    "scrollingContentMaxHeight": "calc(100vh - 9.1rem)",
    "scrollingContentMaxHeightWithoutHeader": "calc(100vh - 4.7rem)",
    "scrollingContentMaxHeightTopBottom": "calc(80vh - 9.1rem)",
    "closeOpacity": "0.8",
    "closeSize": "17.5px",                      # 1.25em
    "closeColor": "rgba(0, 0, 0, 0.85)",
    "closeHitbox": "31.5px",                    # 2.25rem
    "closePadding": "0",
    "closeMargin": "0 0 0 0.25rem",
    "closeTop": "17.5px",                       # 1.25rem
    "closeRight": "21px",                       # 1.5rem
    "headerMargin": "0",
    "headerVerticalPadding": "17.5px",
    "headerHorizontalPadding": "21px",
    "headerPadding": "1.25rem 1.5rem",
    "headerBackground": "#ffffff",
    "headerColor": "rgba(0, 0, 0, 0.85)",
    "headerBoxShadow": "none",
    "headerBorder": "1px solid rgba(34, 36, 38, 0.15)",
    "contentFontSize": "14px",
    "contentPadding": "21px",
    "contentLineHeight": "1.4",
    "contentBackground": "#ffffff",
    "veryThinWidth": "120px",
    "thinWidth": "200px",
    "width": "400px",
    "wideWidth": "600px",
    "veryWideWidth": "800px",
    "height": "36px",
    "invertedBackground": "#000000",
    "invertedCloseColor": "#ffffff",
    "invertedHeaderColor": "#ffffff",
    "invertedActionBackground": "#191a1b",
    "invertedActionBorder": "1px solid rgba(34, 36, 38, 0.85)",
    "invertedActionColor": "#ffffff",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "actionBorder", "blurredEndFilter", "boxShadow", "headerBorder", "height",
        "horizontalBoxShadow", "invertedActionBorder", "perspective", "thinWidth",
        "verticalBoxShadow", "veryThinWidth", "veryWideWidth", "wideWidth", "width")

# The flyout module's defaults and the transition's duration and easing (flyout.css:
# `transition: transform 500ms ease`).
SETTINGS: dict = {"duration": 500, "easing": "ease", "closable": True, "autofocus": True,
                  "restoreFocus": True, "keyboardShortcuts": True}


def panel_timing() -> Timing:
    """How the panel, the page and the dimmer move: ``SETTINGS``, or the theme variables
    `flyout.duration` and `flyout.easing` of the application."""
    duration, easing = TOKENS["duration"], TOKENS["easing"]
    return timing("flyout.panel",
                  ms(duration) if isinstance(duration, Chosen) else float(SETTINGS["duration"]),
                  easing if isinstance(easing, Chosen) else SETTINGS["easing"])


WIDTHS = {"": "width", "thin": "thinWidth", "very thin": "veryThinWidth",
          "wide": "wideWidth", "very wide": "veryWideWidth"}

# Literals of header.css / icon.css that are not flyout variables.
HEADER_PX = 18.0                  # `.ui.header` (1.28571429rem)
HEADER_LINE_EM = 1.28571429
HEADER_WEIGHT = 700
CLOSE_HOVER_OPACITY = 1.0         # `.ui.flyout > .close:hover`

BORDER = colour("rgba(34, 36, 38, 0.15)")     # site.variables' @borderColor (the header / actions rule)
BODY = colour("rgba(0, 0, 0, 0.87)")           # site.variables' @textColor


def _c(name: str) -> QColor:
    return colour(TOKENS[name])


def _px(name: str) -> float:
    return px(TOKENS[name])


@dataclass
class Layout:
    width: float
    height: float
    header_lines: list[str]
    content_lines: list[str]
    header_h: float
    content_h: float
    actions_h: float
    buttons: list[QRectF]              # in the flyout box's coordinates
    close: QRectF | None

    @property
    def natural_height(self) -> float:
        return self.header_h + self.content_h + self.actions_h


def layout(direction: str, ctx_w: float, ctx_h: float, width_key: str, title: str, text: str,
           button_sizes: list, close_icon: bool) -> Layout:
    """flyout.css's heights as Chromium lays them out (1/64 px units) and the action buttons:
    inline-blocks right-aligned in the actions row, each with the `.75em` left margin (flyout.css)
    and the `.25em` right margin (button.css). A left / right flyout is as high as its context
    and its content stretches to fill it (the module sets the content's `min-height` to the
    context's height less the header and the actions); a top / bottom one is as wide as the
    context and as high as its blocks."""
    horizontal = direction in ("left", "right")
    w = _px(WIDTHS[width_key]) if horizontal else float(ctx_w)
    vp, hp = _px("headerVerticalPadding"), _px("headerHorizontalPadding")
    cp, ap = _px("contentPadding"), _px("actionPadding")
    header_lines = wrap(title, w - 2 * hp, css_px(HEADER_PX), HEADER_WEIGHT)
    header_h = (2 * vp + len(header_lines) * lu_round(HEADER_LINE_EM * css_px(HEADER_PX)) + 1.0
                if header_lines else 0.0)
    content_px = _px("contentFontSize")
    content_lines = wrap(text, w - 2 * cp, content_px, 400)
    content_h = 2 * cp + len(content_lines) * lu_floor(float(TOKENS["contentLineHeight"])
                                                       * content_px)
    row_h = float(max((s.height() for s in button_sizes), default=0))
    actions_h = 1.0 + 2 * ap + row_h if button_sizes else 0.0
    if horizontal:
        content_h = max(content_h, ctx_h - header_h - actions_h)
    height = float(ctx_h) if horizontal else header_h + content_h + actions_h
    top = header_h + content_h + 1.0 + ap
    margin = 0.25 * root_px()
    right = w - ap - margin
    rects: list[QRectF] = []
    for s in reversed(button_sizes):
        left = right - s.width()
        rects.append(QRectF(left, top, s.width(), s.height()))
        right = left - margin - _px("buttonDistance")
    rects.reverse()
    close = None
    if close_icon:
        hit = _px("closeHitbox")
        close = QRectF(w - _px("closeRight") - hit, _px("closeTop"), hit, hit)
    return Layout(w, height, header_lines, content_lines, header_h, content_h, actions_h,
                  rects, close)


class Flyout(Panel):
    """The `.ui.flyout` element: header, content, actions and a close icon."""

    closeRequested = Signal()       # the close icon or an action was clicked

    def __init__(self, parent: QWidget | None = None, title: str = "", text: str = "",
                 buttons: tuple = (), close_icon: bool = True, width: str = ""):
        super().__init__(parent)
        if width not in WIDTHS:
            raise ValueError(f"unknown flyout width {width!r}; known: {sorted(WIDTHS)}")
        self._title, self._text, self._close_icon, self._width_key = title, text, close_icon, width
        self.buttons: list[Button] = []
        for spec in buttons:
            text_, variant, name = spec
            b = Button(text_, variant, self)
            b.setObjectName(name)
            b.clicked.connect(self.closeRequested)       # `.actions .approve / .deny`
            self.buttons.append(b)
        self._layout: Layout | None = None
        self._close_down = False
        self.setMouseTracking(True)
        self._close_hover = False

    # -- geometry -----------------------------------------------------------------------
    def box_size(self, ctx_w: float, ctx_h: float, direction: str) -> tuple[float, float]:
        sizes = [b.sizeHint() for b in self.buttons]
        self._layout = layout(direction, ctx_w, ctx_h, self._width_key, self._title, self._text,
                              sizes, self._close_icon)
        return self._layout.width, self._layout.height

    def layout_now(self) -> Layout:
        assert self._layout is not None, "the flyout has not been placed in a context"
        return self._layout

    def shadow(self):
        return parse_shadow(TOKENS["boxShadow"])

    def relayout(self) -> None:
        if self._layout is None:
            return
        for b, r in zip(self.buttons, self._layout.buttons, strict=True):
            b.setGeometry(OUTSET + snap_px(r.x()), OUTSET + snap_px(r.y()),
                          snap_px(r.right()) - snap_px(r.x()), snap_px(r.bottom()) - snap_px(r.y()))

    # -- the close icon -----------------------------------------------------------------
    def close_rect(self) -> QRectF | None:
        c = self.layout_now().close
        return None if c is None else c.translated(OUTSET, OUTSET)

    def set_close_hover(self, on: bool) -> None:
        if on == self._close_hover:
            return
        self._close_hover = on
        self.update()          # `.ui.flyout > .close:hover { opacity: 1 }`, with no transition

    def close_hovered(self) -> bool:
        return self._close_hover

    def close_opacity(self) -> float:
        return CLOSE_HOVER_OPACITY if self._close_hover else float(TOKENS["closeOpacity"])

    def mouseMoveEvent(self, event) -> None:
        r = self._layout and self.close_rect()
        self.set_close_hover(bool(r) and r.contains(event.position()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self.set_close_hover(False)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        r = self._layout and self.close_rect()
        self._close_down = bool(r) and r.contains(event.position())
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:
        r = self._layout and self.close_rect()
        down, self._close_down = self._close_down, False
        if down and r and r.contains(event.position()):
            self.closeRequested.emit()            # `.ui.flyout > .close`'s click
        super().mouseReleaseEvent(event)

    # -- painting -------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        if self._layout is None:
            return
        lay = self._layout
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        paint_panel(p, rect, _c("headerBackground"), self.shadow() if self.visible_class() else None)
        x0, y0, w = rect.x(), rect.y(), rect.width()
        border, body = BORDER, BODY
        if lay.header_h:
            p.fillRect(QRectF(x0, y0 + snap_px(lay.header_h) - 1, w, 1), border)
        if lay.actions_h:
            top = snap_px(lay.header_h + lay.content_h)
            p.fillRect(QRectF(x0, y0 + top, w, round(rect.height()) - top), _c("actionBackground"))
            p.fillRect(QRectF(x0, y0 + top, w, 1), border)
        vp, hp = _px("headerVerticalPadding"), _px("headerHorizontalPadding")
        line = lu_round(HEADER_LINE_EM * css_px(HEADER_PX))
        p.setPen(_c("headerColor"))
        p.setFont(font(css_px(HEADER_PX), HEADER_WEIGHT))
        y = vp
        for text in lay.header_lines:
            text_base = baseline(y, line, css_px(HEADER_PX), HEADER_WEIGHT)
            draw_text(p, QPointF(x0 + hp, y0 + text_base), text)
            y += line
        cp = _px("contentPadding")
        cpx = _px("contentFontSize")
        cline = lu_floor(float(TOKENS["contentLineHeight"]) * cpx)
        p.setPen(body)
        p.setFont(font(cpx, 400))
        y = lay.header_h + cp
        exposed = Exposed(event.region())
        for text in lay.content_lines:
            if exposed.meets(QRectF(0.0, y0 + y, self.width(), cline), cpx):
                draw_text(p, QPointF(x0 + cp, y0 + baseline(y, cline, cpx, 400)), text)
            y += cline
        if lay.close is not None:
            size = round(_px("closeSize"))
            c = lay.close
            p.setOpacity(self.close_opacity())
            _icon.draw(p, QPointF(x0 + c.right() - size, y0 + c.top()), "close", size,
                       _c("closeColor"))
        p.end()


class FlyoutContext(Context):
    """A `.pushable` context with a flyout. The flyout always overlays the page."""

    def __init__(self, parent: QWidget | None = None, direction: str = "left", title: str = "",
                 text: str = "", buttons: tuple = (), close_icon: bool = True,
                 background: QColor | str = "#ffffff", width: str = ""):
        if direction not in DIRECTIONS:
            raise ValueError(f"unknown direction {direction!r}; known: {DIRECTIONS}")
        self.flyout = Flyout(None, title, text, buttons, close_icon, width)
        self._prev_focus: QWidget | None = None
        super().__init__(parent, direction, "overlay", self.flyout, SETTINGS, panel_timing,
                         QColor(background),
                         colour(TOKENS["dimmerColor"]))
        self.flyout.closeRequested.connect(self.hide_flyout)
        self.phaseChanged.connect(self._phase_changed)

    # -- the module's methods -------------------------------------------------------------
    def show_flyout(self) -> None:
        self.show_panel()

    def hide_flyout(self) -> None:
        self.hide_panel()

    def toggle_flyout(self) -> None:
        self.toggle_panel()

    def state(self) -> str:
        if self.is_visible() and self.flyout.close_hovered():
            return "close-hover"
        return super().state()

    # -- focus and keys -----------------------------------------------------------------
    def _phase_changed(self, phase: str) -> None:
        if phase == "in":
            listen(self)
        elif phase == "shown":
            fw = QApplication.focusWidget()                                     # save.focus
            inside = fw is not None and (fw is self.flyout or self.flyout.isAncestorOf(fw))
            self._prev_focus = None if inside else fw
            if fw is not None and not inside:
                fw.clearFocus()
            if SETTINGS["autofocus"]:
                if self.flyout.buttons:
                    self.flyout.buttons[0].setFocus(Qt.FocusReason.TabFocusReason)
                else:
                    self._focus_panel()
        elif phase == "hidden":
            stop_listening(self)
            prev, self._prev_focus = self._prev_focus, None
            if prev is not None and SETTINGS["restoreFocus"]:
                prev.setFocus(Qt.FocusReason.OtherFocusReason)              # restore.focus

    @holds_window
    def keyPressEvent(self, event) -> None:
        if (event.key() == Qt.Key.Key_Escape and self.phase() == "shown"
                and SETTINGS["keyboardShortcuts"]):
            if SETTINGS["closable"]:
                self.hide_flyout()
            event.accept()
        elif self._takes_keys():
            event.accept()                  # not for what is behind the flyout
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if self._takes_keys():
            event.accept()
        else:
            super().keyReleaseEvent(event)

    def _takes_keys(self) -> bool:
        """While the flyout is there, the page behind it is dimmed and its window gets no key (#92)."""
        return self.phase() != "hidden" and self.isVisible()

    @while_alive
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() in KEYS and self._takes_keys() and obj is self.window():
            return window_key(self, event, self, self.phase() == "shown", self._tab_into)
        return super().eventFilter(obj, event)

    def _tab_into(self, next_: bool) -> None:
        """Tab while no widget has the focus: to the first or the last action, else to the panel."""
        if self.flyout.buttons:
            self.focusNextPrevChild(next_)
        else:
            self._focus_panel()

    def _focus_panel(self) -> None:
        self.flyout.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.flyout.setFocus(Qt.FocusReason.OtherFocusReason)

    def focusNextPrevChild(self, next_: bool) -> bool:
        """Tab and Shift+Tab cycle through the actions: flyout.js sends focus from the last
        input to the first, and back."""
        if self.phase() != "shown" or not self.flyout.buttons:
            return super().focusNextPrevChild(next_)
        order = self.flyout.buttons
        focus = QApplication.focusWidget()
        i = order.index(focus) if focus in order else (-1 if next_ else 0)
        order[(i + (1 if next_ else -1)) % len(order)].setFocus(
            Qt.FocusReason.TabFocusReason if next_ else Qt.FocusReason.BacktabFocusReason)
        return True

    def focus_part(self) -> str | None:
        """The focused element's name: an action's object name, 'flyout' for the panel itself,
        None when focus is outside the flyout."""
        w = QApplication.focusWidget()
        if w is None or not (self.flyout.isAncestorOf(w) or w is self.flyout):
            return None
        return w.objectName() if w in self.flyout.buttons else "flyout"


def declared_transitions(widget: FlyoutContext) -> list[dict]:
    """What a hidden page declares: the pusher's `transform 500ms ease` and the dimmer's
    `all 500ms`. The flyout's own `transition: transform` comes with the `overlay` class the
    module adds when it shows, so a hidden flyout declares none; the close icon has no
    transition (its hover is immediate)."""
    now = panel_timing()
    curve = now.curve
    common = {"delay_ms": 0.0, "easing_type": curve.type().name, "bezier": bezier_of(curve),
              "duration_ms": float(round(now.ms))}
    return [{"part": "pusher", "property": "transform", **common},
            {"part": "dimmer", "property": "all", **common}]


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _button_style(b: Button) -> dict:
    s = b.style_now()
    return plain_part({"color": css_colour(s.color), "backgroundColor": css_colour(s.background),
                       "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
                       "borderTopLeftRadius": "4px", "borderTopRightRadius": "4px",
                       "opacity": f"{s.opacity:g}"})


def measure(widget: FlyoutContext) -> dict:
    """Root style and the flyout / header / content / actions / close / button / pusher / dimmer
    parts (context coordinates)."""
    ctx = widget
    fl = ctx.flyout
    body, border = BODY, BORDER
    root = Box(background=ctx.background, color=body, font_px=root_px()).css()
    g = ctx.panel_box()
    lay = fl.layout_now()
    box = Box(background=_c("headerBackground"), color=body, font_px=root_px(),
              shadows=[fl.shadow()] if fl.visible_class() else [])
    parts = {"flyout": {"rect": _rect(g), "style": {**box.part_css(),
                                                    "transform": ctx.panel_transform()}}}
    vp, hp = _px("headerVerticalPadding"), _px("headerHorizontalPadding")
    header = Box(background=_c("headerBackground"), color=_c("headerColor"),
                 padding=(vp, hp, vp, hp), border_width=(0, 0, 1, 0), border_color=border,
                 font_px=css_px(HEADER_PX), font_weight=HEADER_WEIGHT)
    if lay.header_h:
        parts["header"] = {
            "rect": {"x": g.x(), "y": g.y(), "width": g.width(), "height": lay.header_h},
            "style": {**header.part_css(), **header.border_css(),
                      "lineHeight": fmt_px(HEADER_LINE_EM * css_px(HEADER_PX))}}
    cp, ap = _px("contentPadding"), _px("actionPadding")
    cpx = _px("contentFontSize")
    content = Box(background=_c("contentBackground"), color=body, padding=(cp,) * 4, font_px=cpx)
    parts["content"] = {
        "rect": {"x": g.x(), "y": g.y() + lay.header_h, "width": g.width(),
                 "height": lay.content_h},
        "style": {**content.part_css(),
                  "lineHeight": fmt_px(float(TOKENS["contentLineHeight"]) * cpx)}}
    if lay.actions_h:
        actions = Box(background=_c("actionBackground"), color=body, padding=(ap,) * 4,
                      border_width=(1, 0, 0, 0), border_color=border, font_px=root_px())
        parts["actions"] = {
            "rect": {"x": g.x(), "y": g.y() + lay.header_h + lay.content_h, "width": g.width(),
                     "height": lay.actions_h},
            "style": {**actions.part_css(), "textAlign": TOKENS["actionAlign"]}}
    if lay.close is not None:
        c = lay.close
        parts["close"] = {
            "rect": {"x": g.x() + c.x(), "y": g.y() + c.y(), "width": c.width(),
                     "height": c.height()},
            "style": plain_part({"color": css_colour(_c("closeColor")),
                                 "opacity": f"{round(fl.close_opacity(), 4):g}"})}
    for b, r in zip(fl.buttons, lay.buttons, strict=True):
        parts[b.objectName()] = {
            "rect": {"x": g.x() + r.x(), "y": g.y() + r.y(), "width": r.width(),
                     "height": r.height()},
            "style": _button_style(b)}
    parts["pusher"] = {"rect": _rect(ctx.pusher_box()), "style": plain_part({
        "color": css_colour(body), "backgroundColor": css_colour(ctx.background),
        "transform": ctx.pusher_transform()})}
    dw, dh = ctx.dimmer_size()
    parts["dimmer"] = {"style": plain_part({
        "color": css_colour(body), "backgroundColor": css_colour(ctx.dim_colour),
        "opacity": f"{round(ctx.dimmer_opacity(), 6):g}", "width": fmt_px(dw),
        "height": fmt_px(dh)})}
    return {"style": root, "parts": parts}
