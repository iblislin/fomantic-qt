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

Extensions of the browser's modal, all options with the Fomantic behaviour as the default:

* ``content``: a widget under the text (``set_content``); a form, a list of choices.
* ``text_format="rich"``: the text has links and bold (a subset of HTML); ``selectable=True``:
  the user can select and copy the text. Both draw the text with a ``QLabel``.
* ``set_title`` and ``set_text`` change the header and the text after the modal exists;
  ``add_button`` adds an action; ``set_button_visible`` shows or hides one.
* ``scrolling``: a content area taller than the window scrolls, and the header and the actions
  stay in view (Fomantic's `scrolling content`).
* ``blocking=False``: the window behind the modal stays usable (no dimmer, no focus trap).
* ``closable``: whether a click on the dimmer closes the modal (Fomantic's default is True).
* ``duration``: the time of the scale and the fade in ms (Fomantic's default is 500).
* ``width_follows_em``: the width grows with the root em that ``configure`` set.
* ``default_button``: the action that takes the focus when the modal has scaled in.

Not ported: the close icon, `fullscreen`, `basic`, `inverted`, aligned modals, the larger sizes,
approve / deny classes on actions.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import (QEvent, QPoint, QPointF, QRectF, QSize, QSizeF, Qt, QVariantAnimation,
                            Signal)
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPalette, QRegion
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from fomantic_qt._painting import Layer, clear_image, open_painter, paints
from fomantic_qt._alive import Weak, animation, guard, holds_window, let_go_after_event, while_alive
from fomantic_qt._box import Box, BoxWidget, Exposed, baseline, draw_text, font, paint_box
from fomantic_qt._css import colour as css, mark_px
from fomantic_qt._css import px
from fomantic_qt._timing import timing
from fomantic_qt._window_keys import KEYS, listen, stop_listening, window_key
from fomantic_qt._richtext import LINK_COLOUR, check_text_format, label_html, make_label
from fomantic_qt.config import css_px
from fomantic_qt import dimmer as _dimmer
from fomantic_qt._textflow import lu_floor, lu_round, wrap
from fomantic_qt.button import Button
from fomantic_qt.popup import snap
from fomantic_qt.segment import shadows as parse_shadows

__all__ = ["Modal", "TOKENS", "EXTRA_TOKENS", "DIMMER", "SETTINGS", "SIZES", "OUTSET",
           "modal_width", "layout", "resolve", "declared_transitions"]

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

# What the extensions need and Fomantic's modal has no variable for, kept apart from ``TOKENS``
# (which the harness compares with Fomantic's variables). Lengths are px at the 14 px design.
EXTRA_TOKENS: dict[str, str] = {
    "contentGap": "14px",             # between the text and the content widget (1em)
    "linkColor": LINK_COLOUR,         # site.variables @linkColor, the colour of a link in the text
    "scrollingTopBottom": "140px",    # 10em: the height `scrolling content` leaves for the header,
                                      # the actions and the window's margin (80vh - 10em)
}
SCROLLING_SHARE = 0.8                 # of the window height: the whole modal at most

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


def modal_width(size: str, window_width: float, container_width: float,
                follows_em: bool = False) -> float:
    """The modal's border-box width: modal.css's media queries on the window.

    The widths of a computer or larger window are px in Fomantic's CSS, so they do not grow with
    the root em. ``follows_em=True`` scales them as ``configure(em_px=...)`` scales a length, and
    keeps the modal inside 95% of ``container_width``."""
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
    width = px(T[name])
    if follows_em:
        width = min(css_px(width), MOBILE_WIDTH * container_width)
    return width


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
    scrolls: bool = False         # the content is taller than its area and scrolls in it

    @property
    def height(self) -> float:
        return self.header_h + self.content_h + self.actions_h


def layout(size: str, window_width: float, container_width: float, title: str, text: str,
           button_sizes: list[QSize], *, width: float | None = None, hard_breaks: bool = False,
           overflow_wrap: str = "normal", body_height: float | None = None,
           max_content_height: float | None = None) -> Layout:
    """Heights as Chromium lays them out (1/64 px units), and the action buttons'
    positions: inline-blocks right-aligned in the actions row, each with the
    `.75em` left margin (modal.css) and the `.25em` right margin (button.css).

    The keyword arguments are for the extensions; the defaults give Fomantic's layout.
    ``width`` is the border-box width instead of the media queries'. ``hard_breaks`` and
    ``overflow_wrap`` are those of ``_textflow.wrap``. ``body_height`` is the height of widgets that
    take the place of the painted text (the text is then ignored); the content area is that height
    and its padding. ``max_content_height`` limits the height of the content area when the content
    is widgets, and the layout says ``scrolls`` when the limit applies."""
    s = resolve(size)
    w = modal_width(size, window_width, container_width) if width is None else width
    vp, hp = s.header_pad
    header_lines = wrap(title, w - 2 * hp, s.header_px, 700)
    header_h = (2 * vp + len(header_lines) * lu_round(s.header_line_height)) + 1.0 \
        if header_lines else 0.0
    scrolls = False
    if body_height is None:
        content_lines = wrap(text, w - 2 * s.content_pad, s.content_px, 400,
                             hard_breaks=hard_breaks, overflow_wrap=overflow_wrap)
        content_h = 2 * s.content_pad + len(content_lines) * lu_floor(s.content_line_height)
    else:
        content_lines = []
        content_h = 2 * s.content_pad + body_height
        if max_content_height is not None and content_h > max_content_height:
            content_h = max(max_content_height, 2 * s.content_pad + lu_floor(s.content_line_height))
            scrolls = True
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
    return Layout(w, header_lines, content_lines, header_h, content_h, actions_h, rects, scrolls)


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

    owner = Weak()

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

    @paints
    def paintEvent(self, event) -> None:
        o = self.owner
        s, lay = resolve(o._size), o._layout
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        r = s.box.radius
        exposed = Exposed(event.region())
        paint_box(p, rect, s.box, exposed=exposed)
        x0, y0, w = rect.x(), rect.y(), rect.width()
        header_b = snap(lay.header_h)
        content_b = snap(lay.header_h + lay.content_h)
        total_b = round(rect.height())
        if lay.header_h and exposed.meets(QRectF(x0, y0, w, header_b)):
            white = css(TOKENS["headerBackground"])
            p.fillPath(_top_rounded(QRectF(x0, y0, w, header_b), r), white)
            p.fillRect(QRectF(x0, y0 + header_b - 1, w, 1), s.border)
        if lay.actions_h and exposed.meets(QRectF(x0, y0 + content_b, w, total_b - content_b)):
            p.fillPath(_bottom_rounded(QRectF(x0, y0 + content_b, w, total_b - content_b), r),
                       s.action_background)
            p.fillRect(QRectF(x0, y0 + content_b, w, 1), s.border)
        vp, hp = s.header_pad
        p.setPen(s.header_colour)
        p.setFont(font(s.header_px, 700))
        y = vp
        for line in lay.header_lines:
            if exposed.meets(QRectF(x0, y0 + y, w, s.header_line_height), s.header_px):
                draw_text(p, QPointF(x0 + hp, y0 + baseline(y, lu_round(s.header_line_height),
                                                            s.header_px, 700)), line)
            y += lu_round(s.header_line_height)
        p.setPen(s.box.color)
        p.setFont(font(s.content_px, 400))
        y = lay.header_h + s.content_pad
        for line in lay.content_lines:
            if exposed.meets(QRectF(x0, y0 + y, w, s.content_line_height), s.content_px):
                draw_text(p, QPointF(x0 + s.content_pad, y0 + baseline(
                      y, lu_floor(s.content_line_height), s.content_px, 400)), line)
            y += lu_floor(s.content_line_height)
        p.end()


class Modal(QWidget):
    """The dimmer and the `.ui.modal` in it; ``parent`` is the dimmable context.

    ``Modal(parent, title, text, buttons, size)`` is Fomantic's modal with its defaults. The
    keyword-only arguments are extensions (see the module docstring); each one has Fomantic's
    behaviour as its default.

    ``content``: a widget under the text. ``text_format``: ``"plain"`` (painted, as Fomantic's
    text) or ``"rich"`` (links and bold; a ``QLabel`` draws it). ``selectable``: the user selects
    and copies the text. ``open_links``: a click on a link opens it in the browser; with False the
    modal emits ``linkActivated(str)`` instead. ``closable``: a click on the dimmer closes the
    modal. ``duration``: ms of the scale and the fade (default ``SETTINGS["duration"]``).
    ``dimmer``: draw the page dimmer. ``blocking``: the modal takes the input of its context; with
    False there is no dimmer and no focus trap, and a click outside the box reaches the window
    behind. ``scrolling``: a content area taller than the window scrolls (80% of the window height
    for the whole modal, as `scrolling content`). ``default_button``: the action that takes the
    focus when the modal is open (a ``Button``, its index or its object name). ``hard_breaks``
    and ``overflow_wrap``: how painted text breaks lines (``_textflow.wrap``): a newline ends a
    line, and a word wider than a line breaks. ``width_follows_em``: the width of the box grows
    with the root em of ``configure``.
    """

    phaseChanged = Signal(str)
    linkActivated = Signal(str)

    def __init__(self, parent: QWidget, title: str = "", text: str = "",
                 buttons: tuple = (), size: str = "tiny", *, content: QWidget | None = None,
                 text_format: str = "plain", selectable: bool = False, open_links: bool = True,
                 closable: bool = True, duration: int | None = None, dimmer: bool = True,
                 blocking: bool = True, scrolling: bool = True,
                 default_button: "Button | int | str | None" = None, hard_breaks: bool = False,
                 overflow_wrap: str = "normal", width_follows_em: bool = False):
        super().__init__(parent)
        resolve(size)  # validate early
        check_text_format(text_format)
        self._size, self._title, self._text = size, title, text
        self._rich, self._selectable, self._open_links = text_format == "rich", selectable, open_links
        self._closable, self._blocking, self._scrolling = closable, blocking, scrolling
        self._dimmer = dimmer and blocking      # a modal that blocks nothing dims nothing
        self._hard_breaks, self._overflow_wrap = hard_breaks, overflow_wrap
        self._follows_em = width_follows_em
        self._duration = duration
        self._phase = "hidden"
        self._dim, self._scale, self._opacity = 0.0, 1.0, 1.0
        self._snapshot: QImage | None = None
        self._down_in_dimmer = False
        self._prev_focus: QWidget | None = None
        self._content: QWidget | None = None
        self._scroll: QScrollArea | None = None
        self._holder: QWidget | None = None
        self._label: QLabel | None = None
        self._use_body = False                  # widgets draw the content, not painted text
        self._default_button: Button | None = None
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._box = _Box(self)
        self.buttons: list[Button] = []
        for spec in buttons:
            self.buttons.append(self._make_button(
                spec if isinstance(spec, ButtonSpec) else ButtonSpec(*spec)))
        if default_button is not None:
            self.set_default_button(default_button)
        if content is not None:
            self.set_content(content)
        self._layout = self._compute_layout()
        self._dimmer_anim = self._make_anim("modal.dimmer", self._step_dimmer)
        self._box_anim = self._make_anim("modal.box", self._step_box)
        self._box_anim.finished.connect(guard(self, self._finished, sender=self._box_anim))
        parent.installEventFilter(self)
        self.hide()

    def _make_anim(self, name: str, step) -> QVariantAnimation:
        a = animation(self)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        duration = SETTINGS["duration"] if self._duration is None else self._duration
        timing(name, duration, SETTINGS["easing"], given=self._duration is not None).apply(a)
        a.valueChanged.connect(guard(self, step, sender=a))
        return a

    def _make_button(self, spec: ButtonSpec) -> Button:
        b = Button(spec.text, spec.variant, self._box)
        b.setObjectName(spec.name)
        return b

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

    # -- text, content and actions ----------------------------------------------------
    def title(self) -> str:
        return self._title

    def text(self) -> str:
        return self._text

    def set_title(self, title: str) -> None:
        """Change the header. A modal that is open lays itself out again."""
        self._title = title
        self._changed()

    def set_text(self, text: str) -> None:
        """Change the text (plain or rich, as the modal was made). A modal that is open lays
        itself out again."""
        self._text = text
        self._changed()

    def content(self) -> QWidget | None:
        return self._content

    def set_content(self, widget: QWidget | None) -> None:
        """Put ``widget`` under the text, or remove the content with None. The modal does not
        delete a widget that it removes. The widget's height follows its ``heightForWidth`` or its
        size hint, and the content area scrolls when the whole is taller than ``scrolling`` allows."""
        if widget is self._content:
            return
        self._ensure_body()
        layout = self._holder.layout()
        if self._content is not None:
            layout.removeWidget(self._content)
            self._content.hide()
            self._content.setParent(None)
            let_go_after_event(self._content)
        self._content = widget
        if widget is not None:
            layout.addWidget(widget)
        self._changed()

    def add_button(self, text: str, variant: str = "default", name: str = "") -> Button:
        """Add an action at the right end. A modal that is open lays itself out again."""
        b = self._make_button(ButtonSpec(text, variant, name))
        self.buttons.append(b)
        if self._phase != "hidden":
            b.show()
        self._changed()
        return b

    def set_button_visible(self, button: Button, visible: bool) -> None:
        """Show or hide an action. A hidden action takes no place in the row and no stop in the
        Tab order."""
        button.setVisible(visible)
        self._changed()

    def set_default_button(self, button: "Button | int | str | None") -> None:
        """The action that takes the focus when the modal is open: a ``Button`` of the modal, its
        index in ``buttons`` or its object name. None gives Fomantic's choice, the first stop."""
        if isinstance(button, int):
            button = self.buttons[button]
        elif isinstance(button, str):
            button = next(b for b in self.buttons if b.objectName() == button)
        elif button is not None and button not in self.buttons:
            raise ValueError("default_button is not an action of this modal")
        self._default_button = button

    def _live_buttons(self) -> list[Button]:
        """The actions in the row: those nobody hid."""
        return [b for b in self.buttons if not (
            b.isHidden() and b.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide))]

    def _changed(self) -> None:
        if self._phase != "hidden":
            self.relayout()
            self._box.update()
        else:
            self._layout = self._compute_layout()

    # -- the content area as widgets ------------------------------------------------------
    def _ensure_body(self) -> None:
        """The scroll area, the holder with its margins and the label of the text."""
        if self._scroll is not None:
            return
        s = resolve(self._size)
        scroll = QScrollArea(self._box)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        scroll.viewport().setAutoFillBackground(False)
        holder = QWidget()
        lay = QVBoxLayout(holder)
        pad = round(s.content_pad)
        lay.setContentsMargins(pad, pad, pad, pad)
        lay.setSpacing(round(px(EXTRA_TOKENS["contentGap"])))
        label = make_label(holder, s.content_px, s.box.color, rich=self._rich,
                           selectable=self._selectable, open_links=self._open_links,
                           link=EXTRA_TOKENS["linkColor"])
        label.linkActivated.connect(self.linkActivated)
        lay.addWidget(label)
        scroll.setWidget(holder)
        holder.setAutoFillBackground(False)     # QScrollArea.setWidget turned it on
        scroll.viewport().setBackgroundRole(QPalette.ColorRole.NoRole)
        scroll.hide()
        self._scroll, self._holder, self._label = scroll, holder, label

    def _label_html(self) -> str:
        return label_html(self._text, self._rich, float(TOKENS["contentLineHeight"]),
                          EXTRA_TOKENS["linkColor"])

    def _measure_body(self, width: float) -> float:
        """The height of the text and the content widget at the box ``width``, without the
        padding of the content area."""
        self._ensure_body()
        self._label.setText(self._label_html())
        self._label.setVisible(bool(self._text))
        lay = self._holder.layout()
        lay.invalidate()
        pad = lay.contentsMargins().top()
        return max(0.0, float(lay.totalHeightForWidth(int(width))) - 2 * pad)

    def _context_size(self, context: QSize | None) -> tuple[float, float, float]:
        """(window width, container width, container height) the layout depends on."""
        if context is not None:
            return float(context.width()), float(context.width()), float(context.height())
        parent = self.parentWidget()
        if parent is None:
            return 1000.0, 1000.0, 1000.0
        return float(self.window().width()), float(parent.width()), float(parent.height())

    def _max_content_height(self, container_height: float) -> float:
        """`scrolling content`: the whole modal is at most 80% of the window height, so the
        content area is that less the header, the actions and the margin (10 em)."""
        return max(SCROLLING_SHARE * container_height - px(EXTRA_TOKENS["scrollingTopBottom"]), 0.0)

    # -- geometry ---------------------------------------------------------------------
    def _compute_layout(self, context: QSize | None = None) -> Layout:
        win, container, height = self._context_size(context)
        sizes = [b.sizeHint() for b in self._live_buttons()]
        width = modal_width(self._size, win, container, self._follows_em)
        limit = self._max_content_height(height) if self._scrolling else None
        use_body = self._content is not None or self._rich or self._selectable
        lay = None
        if not use_body:
            lay = layout(self._size, win, container, self._title, self._text, sizes, width=width,
                         hard_breaks=self._hard_breaks, overflow_wrap=self._overflow_wrap)
            use_body = limit is not None and lay.content_h > limit
        if use_body:
            lay = layout(self._size, win, container, self._title, "", sizes, width=width,
                         body_height=self._measure_body(width), max_content_height=limit)
        self._use_body = use_body
        return lay

    def box_size(self, context: QSize | None = None) -> QSizeF:
        """The border box of the modal for a context (a window or a container) of the size
        ``context``, or for the parent when None. A caller that hosts the modal in a window of its
        own sizes that window to this and ``OUTSET`` on each side."""
        lay = self._compute_layout(context)
        return QSizeF(lay.width, lay.height)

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
        for b, r in zip(self._live_buttons(), self._layout.buttons, strict=True):
            b.setGeometry(OUTSET + snap(r.x()), OUTSET + snap(r.y()),
                          snap(r.right()) - snap(r.x()), snap(r.bottom()) - snap(r.y()))
        self._place_body(g)
        if self._blocking:
            self.clearMask()
        else:
            self.setMask(QRegion(self._box.geometry()))      # a click outside the box passes

    def _place_body(self, g: QRectF) -> None:
        if self._scroll is None:
            return
        if not self._use_body:
            self._scroll.hide()
            return
        lay = self._layout
        top, bottom = snap(lay.header_h), snap(lay.header_h + lay.content_h)
        self._scroll.setGeometry(OUTSET, OUTSET + top, round(g.width()), bottom - top)
        self._scroll.show()

    @while_alive
    def eventFilter(self, obj, event) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize \
                and self._phase != "hidden":
            self.relayout()
        elif event.type() in KEYS and self._takes_keys() and obj is self.window():
            return window_key(self, event, self.parentWidget(), self._phase == "shown", self._tab_into)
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
        if self._blocking:
            listen(self)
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
        img = clear_image(self._box.size(), self._box.devicePixelRatioF())
        self._box.render(img, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        self._snapshot = img
        self._box.hide()
        self.phaseChanged.emit(phase)       # before the animations: one of 0 ms ends in start()
        for a in (self._dimmer_anim, self._box_anim):
            a.stop()
            a.setCurrentTime(0)
            a.start()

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
            target = self._focus_target()
            if target is not None:
                target.setFocus(Qt.FocusReason.TabFocusReason)  # autofocus
            else:
                self._focus_box()
        elif phase == "out":
            self._phase = "hidden"
            self._snapshot = None
            stop_listening(self)
            self.hide()
            prev, self._prev_focus = self._prev_focus, None
            if prev is not None:   # modal.js restore.focus
                prev.setFocus(Qt.FocusReason.OtherFocusReason)
        self.update()
        self.phaseChanged.emit(self._phase)

    # -- focus -------------------------------------------------------------------------
    def _takes_tab(self, w: QWidget) -> bool:
        return (w.isEnabled() and w.isVisibleTo(self._box)
                and bool(w.focusPolicy() & Qt.FocusPolicy.TabFocus))

    def _tab_stops(self) -> list[QWidget]:
        """Where Tab goes, in order: the widgets of the content (in the window's focus chain
        order), then the actions."""
        stops: list[QWidget] = []
        if self._use_body and self._holder is not None:
            found = [w for w in self._holder.findChildren(QWidget) if self._takes_tab(w)]
            proxies = {w.focusProxy() for w in found if w.focusProxy() is not None}
            wanted = {id(w): w for w in found if w not in proxies}
            w = self._holder
            for _ in range(100000):         # the focus chain is a cycle through every widget
                w = w.nextInFocusChain()
                if id(w) in wanted:
                    stops.append(wanted.pop(id(w)))
                if w is self._holder or not wanted:
                    break
        stops += [b for b in self._live_buttons() if self._takes_tab(b)]
        return stops

    def _focus_target(self) -> QWidget | None:
        """What takes the focus when the modal is open: the default action, else the first stop
        (modal.js autofocus: the first input)."""
        b = self._default_button
        if b is not None and b in self._live_buttons() and b.isEnabled():
            return b
        stops = self._tab_stops()
        return stops[0] if stops else None

    # -- input -------------------------------------------------------------------------
    @holds_window
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self._phase == "shown":
            self.hide_modal()   # the keyboard shortcut exists once the box has scaled in
            event.accept()
        elif self._takes_keys():
            event.accept()      # not for the page behind it
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if self._takes_keys():
            event.accept()
        else:
            super().keyReleaseEvent(event)

    def _takes_keys(self) -> bool:
        """While a modal that blocks is there, its window gets no key (#92)."""
        return self._blocking and self._phase != "hidden" and self.isVisible()

    def _tab_into(self, next_: bool) -> None:
        """Tab while no widget has the focus: to the first or the last stop, else to the box."""
        if self._tab_stops():
            self.focusNextPrevChild(next_)
        else:
            self._focus_box()

    def _focus_box(self) -> None:
        self._box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._box.setFocus(Qt.FocusReason.OtherFocusReason)

    def focusNextPrevChild(self, next_: bool) -> bool:
        """Tab and Shift+Tab cycle through the content and the actions: modal.js sends focus
        from the last input to the first, and back. A modal that does not block leaves the
        keyboard alone."""
        if self._phase != "shown" or not self._blocking:
            return super().focusNextPrevChild(next_)
        stops = self._tab_stops()
        if not stops:
            return super().focusNextPrevChild(next_)
        focus = QApplication.focusWidget()
        i = next((k for k, w in enumerate(stops)
                  if focus is w or (focus is not None and w.isAncestorOf(focus))),
                 -1 if next_ else 0)
        stops[(i + (1 if next_ else -1)) % len(stops)].setFocus(
            Qt.FocusReason.TabFocusReason if next_ else Qt.FocusReason.BacktabFocusReason)
        return True

    def mousePressEvent(self, event) -> None:
        self._down_in_dimmer = True    # a press on a button or the box never reaches here
        _blur()
        event.accept()

    @holds_window
    def mouseReleaseEvent(self, event) -> None:
        down, self._down_in_dimmer = self._down_in_dimmer, False
        if down and self._phase == "shown" and self._closable:
            self.hide_modal()          # modal.js event.mouseup on the dimmer
        event.accept()

    # -- painting ----------------------------------------------------------------------
    def _draw_box_layer(self, p: QPainter, opacity: float) -> None:
        """The box's snapshot at its scale and opacity (``transform-origin: 50% 25%``)."""
        p.setOpacity(opacity)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        ox, oy = SETTINGS["origin"]
        g = self.box_geometry()
        origin = QPointF(g.x() + g.width() * ox, g.y() + g.height() * oy)
        p.translate(origin)
        p.scale(self._scale, self._scale)
        p.translate(-origin)
        p.drawImage(self._box.geometry().topLeft(), self._snapshot)

    @paints
    def paintEvent(self, event) -> None:
        if self._phase == "hidden":
            return
        p = open_painter(self)
        if not self._dimmer:
            # no page to dim: only the box, while it scales (at rest it paints itself)
            if self._snapshot is not None:
                self._draw_box_layer(p, self._opacity)
            p.end()
            return
        bg = css(DIMMER["backgroundColor"])
        if self._snapshot is None and self._dim == 1.0:
            p.fillRect(self.rect(), bg)   # at rest: the box paints itself on top
            p.end()
            return
        # The browser's modal is a child of the dimmer, so the dimmer is one layer
        # (its colour and the modal at the modal's own opacity) composited at the
        # dimmer's opacity. Two opacities drawn one after the other would not give
        # the same pixels.
        layer = Layer(p, self.size())
        layer.painter.fillRect(self.rect(), bg)
        if self._snapshot is not None:
            self._draw_box_layer(layer.painter, self._opacity)
        p.setOpacity(self._dim)
        layer.draw()
        p.end()


def declared_transitions(widget: Modal) -> list[dict]:
    """The modal and the dimmer animate through the transition module's keyframes
    (fade, scale), not a CSS `transition` of the box; the dimmer's own `transition:
    all 0.5s linear` is not what fades it, and the port has no counterpart, so
    nothing is declared."""
    return []
