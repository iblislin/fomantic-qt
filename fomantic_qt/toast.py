# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, toast.css and the toast
# module's default settings (MIT); see NOTICE.
"""Fomantic toasts: `$.toast({...})` as a Qt widget.

``Toast(width, height, position)`` is the area a toast container occupies (the
container the module creates inside its `context`, absolutely positioned at one
of its corners): transparent, painting nothing until ``show_toast`` is called.
Every ``show_toast`` adds a `.toast-box` to the container, as every `$.toast(...)`
call does: boxes stack in the order they were shown, 7 px apart (`margin-bottom`),
downwards from the top edge or, at the bottom, with the container hanging from the
bottom edge. A box is Fomantic's `.toast-box` with its `.ui.toast` (a coloured
`info` / `success` / `warning` / `error` / `neutral` box with an optional bold
title, a message, an optional close icon and optional ``actions``).

The module's lifecycle, with its defaults, is reproduced for each box on its own:

1. ``show``: the box scales in 0.8 -> 1 and fades in over 500 ms (transition
   module, `scale in`, `ease`); `.visible` is set at once.
2. ``displayTime`` (3000 ms; 0 = until dismissed) is a separate invisible
   `progressWait` animation (opacity 1 -> 0, linear) that closes the toast when it
   ends; hovering the box pauses it (`pauseOnHover`), and only that box's. There is
   no progress bar by default (`showProgress: false`).
3. ``close``: `.visible` is removed at once and the box scales out 1 -> 0.9 while
   fading out over 500 ms; then it is made invisible and its wrapper collapses over
   500 ms (jQuery `hide`, `easeOutCubic`), which moves the boxes after it up (the
   boxes before it, at the bottom of the window, down) before the box leaves the DOM.
4. A click on the toast closes it (`closeOnClick`), unless it has a close icon or
   actions (then only the icon, or the action, closes it).

The message and the title wrap at the toast's width and at every ``\\n`` (the browser
reference writes it as `<br>`). A toast is 350 px wide (`.compact`), or ``width`` px:
``Toast(toast_width=...)`` for every toast of the container, ``show_toast(width=...)``
for one. Boxes are right aligned, as `.ui.right.toast-container .toast-box`.

``actions`` are the module's `actions: [{text, class, click}]`: a `.actions` band under
the message (`rgba(255, 255, 255, 0.25)`, a 1 px top border) holding `.ui.button`s,
right aligned and wrapped into rows. Clicking one runs its callback and then closes the
toast, unless the callback returns ``False``. ``variant`` is the button's (``default``,
``primary`` or ``basic``).

Not ported: `left` / `center` positions, horizontal and attached containers, vertical
and attached actions, images, progress bars, icons beside the content, `newestOnTop`,
the `approve` / `deny` action classes, keyboard focus on the close icon and the action
buttons, `inverted` and the colour names other than the five above.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import partial
from typing import Callable, Sequence

from PySide6.QtCore import (QEvent,QPoint, QPointF, QRectF, QSize, Qt,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QEnterEvent, QImage, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt._alive import Weak, animation, guard, holds_window
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, Exposed, baseline, draw_text, font, paint_box,
                              plain_part, rounded, shadow_pad)
from fomantic_qt._css import (CssPx, Track, bezier_of, colour, css_colour, fmt_px, ms, px,
                              mark_px)
from fomantic_qt._timing import timing
from fomantic_qt._snap import snap, snap_edge
from fomantic_qt._textflow import wrap
from fomantic_qt.button import VARIANTS as BUTTON_VARIANTS, Button
from fomantic_qt.config import css_px
from fomantic_qt.segment import shadows as parse_shadows

__all__ = ["Toast", "ToastAction", "BoxSpec", "TOKENS", "TRANSITIONS", "SETTINGS", "CLASSES",
           "POSITIONS", "layout", "stack", "box_height", "declared_transitions", "measure"]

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
    "closeDuration": 500,       # the wrapper's collapse
    "closeEasing": "easeOutCubic",
    "easing": "ease",           # transition.css `.transition { animation-timing-function }`
    "scale_in": 0.8,
    "scale_out": 0.9,
    "pauseOnHover": True,
    "closeOnClick": True,
}

WAIT_EASING = "linear"      # toast.css: the display timer's `animation-timing-function`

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
# `.toast-box :not(.comment):not(.card) .actions` (toast.css)
ACTIONS_BACKGROUND = "rgba(255, 255, 255, 0.25)"
ACTIONS_BORDER_COLOUR = "rgba(0, 0, 0, 0.2)"
ACTIONS_BORDER = 1.0                        # px: `border-top: 1px solid`
ACTIONS_MARGIN_TOP_EM = 0.5                 # `margin: 0.5em -1em -1em -1em`
ACTIONS_MARGIN_BOTTOM_EM = -1.0
ACTIONS_PADDING_EM = (0.5, 0.5, 0.75, 0.5)  # `padding: 0.5em 0.5em 0.75em 0.5em` (t, r, b, l)
BUTTON_MARGIN_RIGHT_EM = 0.25               # `.ui.button { margin: 0 0.25em 0 0 }`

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
    header_baseline: float       # of the first line; the others follow ``header_line`` apart
    message_baseline: float      # of the first line; the others follow ``message_line`` apart
    header_line: float = 0.0
    message_line: float = 0.0
    actions: QRectF | None = None
    buttons: tuple[QRectF, ...] = ()


@dataclass(frozen=True)
class BoxSpec:
    """What decides a box's size and place: the lines of its title and message (0: none),
    whether it has a close icon, its ``width`` (None: `@toastWidth`), the border box
    ``(width, height)`` of each action button, and ``collapse``, the eased progress (0..1)
    of its wrapper's collapse, after which the wrapper takes no room."""
    title_lines: int = 1
    message_lines: int = 1
    close: bool = False
    width: float | None = None
    buttons: tuple[tuple[float, float], ...] = ()
    collapse: float = 0.0


@dataclass
class _Metrics:
    width: float
    header_h: float
    message_h: float
    rows: list[list[int]]
    actions_h: float
    toast_h: float
    box_h: float

    @property
    def slot_h(self) -> float:
        """The wrapper's height: the box and its `margin-bottom`."""
        return self.box_h + _px("toastBoxMarginBottom")


def min_width() -> float:
    """The narrowest toast: the box's borders and the toast's side paddings."""
    return 2.0 + 2 * PADDING_EM[1] * _px("emSize")


def _rows(sizes: Sequence[tuple[float, float]], available: float) -> list[list[int]]:
    """The buttons' rows, as inline blocks wrap: a button that does not fit (with its
    `margin-right`) starts a new row."""
    margin = BUTTON_MARGIN_RIGHT_EM * _px("emSize")
    rows: list[list[int]] = []
    used = 0.0
    for i, (w, _h) in enumerate(sizes):
        if rows and used + w + margin > available + 1e-6:
            rows.append([])
            used = 0.0
        if not rows:
            rows.append([])
        rows[-1].append(i)
        used += w + margin
    return rows


def _metrics(spec: BoxSpec) -> _Metrics:
    em = _px("emSize")
    width = _px("toastWidth") if spec.width is None else float(spec.width)
    if width < min_width():
        raise ValueError(f"a toast cannot be narrower than {min_width():g} px, not {width:g}")
    pad_v = lu_floor(PADDING_EM[0] * em)
    header_h = spec.title_lines * lu_floor(HEADER_LINE_EM * css_px(HEADER_PX))
    message_h = spec.message_lines * lu_round(css_px(MESSAGE_LINE))
    rows = _rows(spec.buttons, width - (ACTIONS_PADDING_EM[1] + ACTIONS_PADDING_EM[3]) * em)
    actions_h = 0.0
    contribution = 0.0
    if rows:
        rows_h = sum(max(spec.buttons[i][1] for i in row) for row in rows)
        actions_h = (ACTIONS_BORDER + ACTIONS_PADDING_EM[0] * em + rows_h
                     + ACTIONS_PADDING_EM[2] * em)
        contribution = (ACTIONS_MARGIN_TOP_EM + ACTIONS_MARGIN_BOTTOM_EM) * em + actions_h
    toast_h = 2 * pad_v + header_h + message_h + contribution
    box_h = 2.0 + toast_h + lu_trunc(_px("toastMarginBottom"))
    return _Metrics(width, header_h, message_h, rows, actions_h, toast_h, box_h)


def box_height(title: bool | int, message_lines: int = 1, width: float | None = None,
               buttons: Sequence[tuple[float, float]] = ()) -> float:
    """A `.toast-box`'s border-box height (``title``: whether it has one, or its lines)."""
    return _metrics(BoxSpec(int(title), message_lines, False, width, tuple(buttons))).box_h


def stack(host_w: float, host_h: float, position: str, specs: Sequence[BoxSpec],
          margin: float = PAINT_OUTSET) -> list[ToastGeometry]:
    """Where toast.css puts a container holding ``specs``' boxes in order, and each box's
    parts, in widget coordinates (``margin`` is the outset around the host rectangle).

    Boxes follow one another downwards, each wrapper ``slot_h`` tall (a collapsing one
    shorter); a top container starts at its distance from the top, a bottom one ends at
    its distance from the bottom, so its first box moves when the container's height
    changes."""
    if position not in POSITIONS:
        raise ValueError(f"unported toast position {position!r}; known: {POSITIONS}")
    metrics = [_metrics(s) for s in specs]
    slots = [m.slot_h * (1.0 - s.collapse) for m, s in zip(metrics, specs)]
    dist = _px("toastContainerDistance")
    total = sum(slots)
    y = dist if position.startswith("top") else host_h - dist - total
    widest = max((m.width for m in metrics), default=_px("toastWidth"))
    container = QRectF(margin + host_w - dist - widest, margin + y, widest, total)
    out = []
    for spec, m, slot in zip(specs, metrics, slots):
        out.append(_geometry(spec, m, host_w, y, margin, container))
        y += slot
    return out


def _geometry(spec: BoxSpec, m: _Metrics, host_w: float, y: float, margin: float,
              container: QRectF) -> ToastGeometry:
    em = _px("emSize")
    dist = _px("toastContainerDistance")
    pad_v, pad_h = lu_floor(PADDING_EM[0] * em), PADDING_EM[1] * em
    x = host_w - dist - m.width
    box = QRectF(margin + x, margin + y, m.width, m.box_h)
    lr = _px("toastLeftRightMargin")
    toast = QRectF(box.x() + 1.0 - lr, box.y() + 1.0, m.width - 2.0 + 2 * lr, m.toast_h)
    tx = toast.x() + pad_h
    inner_w = toast.width() - 2 * pad_h
    top = toast.y() + pad_v
    header = QRectF(tx, top, inner_w, m.header_h) if spec.title_lines else None
    mtop = top + m.header_h
    message = QRectF(tx, mtop, inner_w, m.message_h)
    closer = None
    if spec.close:
        w = icon_box_width()
        closer = QRectF(toast.right() - _px("toastCloseRightDistance") - w,
                        toast.y() + _px("toastCloseTopDistance"), w, em)
    actions, buttons = None, []
    end = mtop + m.message_h
    if m.rows:
        actions = QRectF(tx - em, end + ACTIONS_MARGIN_TOP_EM * em, inner_w + 2 * em, m.actions_h)
        margin_right = BUTTON_MARGIN_RIGHT_EM * em
        by = actions.y() + ACTIONS_BORDER + ACTIONS_PADDING_EM[0] * em
        placed: dict[int, QRectF] = {}
        for row in m.rows:
            row_w = sum(spec.buttons[i][0] + margin_right for i in row)
            bx = actions.right() - ACTIONS_PADDING_EM[1] * em - row_w
            for i in row:
                w, h = spec.buttons[i]
                placed[i] = QRectF(bx, by, w, h)
                bx += w + margin_right
            by += max(spec.buttons[i][1] for i in row)
        buttons = [placed[i] for i in range(len(spec.buttons))]
        end += (ACTIONS_MARGIN_TOP_EM + ACTIONS_MARGIN_BOTTOM_EM) * em + m.actions_h
    wait = QRectF(tx, end, 0.0, 0.0)
    header_line = lu_floor(HEADER_LINE_EM * css_px(HEADER_PX))
    message_line = lu_round(css_px(MESSAGE_LINE))
    hb = baseline(top, header_line, css_px(HEADER_PX), HEADER_WEIGHT) if spec.title_lines else 0.0
    mb = baseline(mtop, message_line, em, 400)
    return ToastGeometry(container, box, toast, header, message, closer, wait, tx, hb, mb,
                         header_line, message_line, actions, tuple(buttons))


def layout(host_w: float, host_h: float, position: str, title: bool | int, close: bool,
           margin: float = PAINT_OUTSET, *, message_lines: int = 1, width: float | None = None,
           buttons: Sequence[tuple[float, float]] = ()) -> ToastGeometry:
    """Where toast.css puts the container, box, toast and their children, in widget
    coordinates (``margin`` is the outset around the host rectangle), for one box alone
    in its container. ``title`` is whether the box has one (or its number of lines)."""
    spec = BoxSpec(int(title), message_lines, close, width, tuple(buttons))
    return stack(host_w, host_h, position, [spec], margin)[0]


def scaled(rect: QRectF, origin: QPointF, s: float) -> QRectF:
    """``rect`` under `transform: scale(s)` about ``origin`` (what getBoundingClientRect reports)."""
    return QRectF(origin.x() + (rect.x() - origin.x()) * s, origin.y() + (rect.y() - origin.y()) * s,
                  rect.width() * s, rect.height() * s)


def transform_css(s: float, at_rest: bool) -> str:
    if at_rest:
        return "none"
    return f"matrix({s:.6g}, 0, 0, {s:.6g}, 0, 0)"


# -- the toasts ------------------------------------------------------------------

@dataclass
class ToastAction:
    """One of a toast's ``actions`` (`{text, class, click}`): ``click`` is called with no
    arguments when the button is clicked; the toast closes afterwards unless it returns
    ``False``. ``variant`` is the `.ui.button`'s: ``default``, ``primary`` or ``basic``."""
    text: str
    click: Callable[[], object] | None = None
    variant: str = "default"

    def __post_init__(self) -> None:
        if self.variant not in BUTTON_VARIANTS:
            raise ValueError(f"unknown action variant {self.variant!r}; known: {BUTTON_VARIANTS}")


@dataclass(eq=False)
class _Item:
    """One `.toast-box` of the container: its lifecycle state, animations and buttons."""
    owner: "Toast" = Weak()     # (its animations refer to it, and the application keeps those)
    id: int
    cfg: dict
    title_lines: list[str]
    message_lines: list[str]
    phase: str = "in"
    open: bool = True
    scale: float = 1.0
    opacity: float = 1.0
    wait_value: float = 1.0
    collapse: float = 0.0
    hover_box: bool = False
    hover_close: bool = False
    hover_action: int | None = None
    buttons: list[Button] = field(default_factory=list)

    def __post_init__(self) -> None:
        o = self.owner
        self.anim_in = o._anim("toast.in", SETTINGS["showDuration"], SETTINGS["easing"],
                               partial(o._step_in, self))
        self.anim_out = o._anim("toast.out", SETTINGS["hideDuration"], SETTINGS["easing"],
                                partial(o._step_out, self))
        self.anim_wait = o._anim("toast.wait", SETTINGS["displayTime"], WAIT_EASING,
                                 partial(o._step_wait, self))
        self.anim_collapse = o._anim("toast.collapse", SETTINGS["closeDuration"],
                                     SETTINGS["closeEasing"], partial(o._step_collapse, self))
        self.anim_in.finished.connect(guard(o, o._in_done, self, sender=self.anim_in))
        self.anim_out.finished.connect(guard(o, o._out_done, self, sender=self.anim_out))
        self.anim_wait.finished.connect(guard(o, o._wait_done, self, sender=self.anim_wait))
        self.anim_collapse.finished.connect(
            guard(o, o._collapse_done, self, sender=self.anim_collapse))
        self.close_opacity = Track(o, "opacity", float(T["toastCloseOpacity"]),
                                   timing("toast.close", ms(T["defaultDuration"]),
                                          T["defaultEasing"]), o.update)
        for a in self.cfg["actions"]:
            button = Button(a.text, a.variant)
            button.resize(button.sizeHint())
            for track in button.tracks():          # a hidden button cannot ask for a repaint
                track.anim.valueChanged.connect(o.update)
            self.buttons.append(button)
        self.scale, self.opacity = SETTINGS["scale_in"], 0.0

    def animations(self) -> list[QVariantAnimation]:
        return [self.anim_in, self.anim_out, self.anim_wait, self.anim_collapse,
                self.close_opacity.anim,
                *(t.anim for b in self.buttons for t in b.tracks())]

    def spec(self) -> BoxSpec:
        return BoxSpec(len(self.title_lines), len(self.message_lines), bool(self.cfg["close"]),
                       self.cfg["width"], tuple(b.box_size() for b in self.buttons),
                       self.collapse if self.phase == "collapse" else 0.0)

    def dispose(self) -> None:
        for a in self.animations():
            a.stop()
            a.deleteLater()
        for b in self.buttons:
            b.deleteLater()


# -- the widget ------------------------------------------------------------------

class Toast(BoxWidget):
    """The area of a toast container, ``width`` x ``height`` px, at one corner of which
    its toasts stack. ``toast_width`` is the width of a toast (350 px, as Fomantic's
    `.compact`) unless ``show_toast`` gives one."""

    clicked = Signal()          # a click inside the area (the harness counts it)
    phaseChanged = Signal(str)
    actionTriggered = Signal(int, int)    # (toast id, action index), when an action is clicked

    def __init__(self, width: float = 428.0, height: float = 130.0,
                 position: str = "top right", parent: QWidget | None = None, *,
                 toast_width: float | None = None):
        super().__init__(parent)
        layout(width, height, position, True, False)  # validate early
        self._w, self._h, self.position = width, height, position
        self._toast_width = toast_width
        if toast_width is not None:
            _metrics(BoxSpec(width=toast_width))
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        self._items: list[_Item] = []
        self._last_phase = "none"
        self._next_id = 1
        self._pressed: tuple[_Item, str] | None = None
        self._pointer: QPointF | None = None
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the close icon's tabindex is not ported
        self.resize(self.sizeHint())

    def _anim(self, name: str, duration: float, easing: str, step) -> QVariantAnimation:
        a = animation(self)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        timing(name, duration, easing).apply(a)
        a.valueChanged.connect(guard(self, step, sender=a))
        return a

    # -- the module's lifecycle ------------------------------------------------------
    def show_toast(self, message: str, title: str = "", cls: str = "neutral",
                   close_icon: bool = False, display_time: float | None = None, *,
                   actions: Sequence[ToastAction] = (), width: float | None = None) -> int:
        """`$('body').toast({...})` with the module's defaults: adds a toast to the stack and
        returns its id (for ``close_toast`` and ``phase``). ``actions`` are buttons under the
        message; ``width`` is the toast's width in px (default: the container's)."""
        colours(cls)  # validate
        acts = tuple(actions or ())
        for a in acts:
            if not isinstance(a, ToastAction):
                raise TypeError(f"actions are ToastAction, not {type(a).__name__}")
        w = width if width is not None else self._toast_width
        _metrics(BoxSpec(width=w))  # validate
        em = _px("emSize")
        inner = (_px("toastWidth") if w is None else float(w)) - 2 * PADDING_EM[1] * em
        dt = SETTINGS["displayTime"] if display_time is None else display_time
        cfg = {"message": message, "title": title, "cls": cls, "close": close_icon,
               "display_time": dt, "width": w, "actions": acts,
               "close_on_click": SETTINGS["closeOnClick"] and not close_icon and not acts}
        item = _Item(self, self._next_id, cfg,
                     wrap(title, inner, css_px(HEADER_PX), HEADER_WEIGHT, hard_breaks=True),
                     wrap(message, inner, em, 400, hard_breaks=True))
        self._next_id += 1
        self._items.append(item)
        item.anim_in.start()
        if dt > 0:
            timing("toast.wait", dt, WAIT_EASING).apply(item.anim_wait)
            item.anim_wait.start()
        self._sync_pause(item)
        self.update()
        self.phaseChanged.emit(item.phase)
        return item.id

    def close_toast(self, toast_id: int | None = None) -> None:
        """`module.close`: `.visible` goes at once, the box scales and fades out. Without an
        id, every open toast closes."""
        items = self._items if toast_id is None else [self._item(toast_id)]
        for item in list(items):
            if item is not None:
                self._close(item)

    def _close(self, item: _Item) -> None:
        if item.phase not in ("in", "shown"):
            return
        item.open = False
        item.anim_in.stop()
        item.anim_wait.stop()
        item.phase = "out"
        item.scale, item.opacity = 1.0, 1.0
        item.anim_out.stop()
        item.anim_out.setCurrentTime(0)
        item.anim_out.start()
        self.phaseChanged.emit(item.phase)
        self.update()

    def _item(self, toast_id: int) -> _Item | None:
        return next((i for i in self._items if i.id == toast_id), None)

    def _step_in(self, item: _Item, value) -> None:
        if item.phase == "in":
            e = float(value)
            item.scale = SETTINGS["scale_in"] + (1.0 - SETTINGS["scale_in"]) * e
            item.opacity = e
            self.update()

    def _step_out(self, item: _Item, value) -> None:
        if item.phase == "out":
            e = float(value)
            item.scale = 1.0 + (SETTINGS["scale_out"] - 1.0) * e
            item.opacity = 1.0 - e
            self.update()

    def _step_wait(self, item: _Item, value) -> None:
        v = float(value)
        if v >= 1.0 and item.anim_wait.state() != QVariantAnimation.State.Stopped:
            # `progressWait` has no fill-mode: once it ends the span is back at opacity 1,
            # and its `animationend` closes the toast (a tier 3 seek to the end ends a
            # paused animation too, so this cannot wait for `finished`).
            item.wait_value = 1.0
            self._wait_done(item)
        elif v < 1.0:
            item.wait_value = 1.0 - v

    def _step_collapse(self, item: _Item, value) -> None:
        item.collapse = float(value)
        self._refresh_hover()
        self.update()

    def _in_done(self, item: _Item) -> None:
        if item.phase == "in":
            item.phase = "shown"
            item.scale = item.opacity = 1.0
            self.update()
            self.phaseChanged.emit(item.phase)

    def _out_done(self, item: _Item) -> None:
        if item.phase == "out":
            item.phase = "collapse"      # `onBeforeHide`: opacity 0, the wrapper collapses
            item.opacity = 0.0
            item.collapse = 0.0
            item.anim_collapse.stop()
            item.anim_collapse.setCurrentTime(0)
            item.anim_collapse.start()
            self.update()
            self.phaseChanged.emit(item.phase)

    def _collapse_done(self, item: _Item) -> None:
        if item.phase == "collapse":
            item.phase = "gone"
            self._last_phase = "gone"
            if item in self._items:
                self._items.remove(item)
            if self._pressed is not None and self._pressed[0] is item:
                self._pressed = None
            item.dispose()
            self._refresh_hover()
            self.update()
            self.phaseChanged.emit(item.phase)

    def _wait_done(self, item: _Item) -> None:
        if item.phase in ("in", "shown"):
            self._close(item)

    def _sync_pause(self, item: _Item) -> None:
        """`.toast-box:hover .pausable.progressing { animation-play-state: paused }`."""
        if not SETTINGS["pauseOnHover"]:
            return
        a = item.anim_wait
        if item.hover_box and a.state() == QVariantAnimation.State.Running:
            a.pause()
        elif not item.hover_box and a.state() == QVariantAnimation.State.Paused:
            a.resume()

    # -- state -----------------------------------------------------------------------------
    def phase(self, toast_id: int | None = None) -> str:
        """The phase of a toast (``in``, ``shown``, ``out``, ``collapse``; ``gone`` once it left
        the container), by default the newest one's (``none`` before the first)."""
        if toast_id is not None:
            item = self._item(toast_id)
            return "gone" if item is None else item.phase
        return self._items[-1].phase if self._items else self._last_phase

    def is_open(self, toast_id: int | None = None) -> bool:
        """The toast has `.visible`: from show until close starts (by default: any toast)."""
        if toast_id is not None:
            item = self._item(toast_id)
            return item is not None and item.open
        return any(i.open for i in self._items)

    def boxes(self) -> int:
        """How many `.toast-box` elements are in the container."""
        return len(self._items)

    def state(self) -> str:
        if not self._items:
            return "default"
        item = self._items[-1]
        if item.phase == "in":
            return "showing-timed" if item.cfg["display_time"] > 0 else "showing"
        if item.phase in ("out", "collapse"):
            return "hiding"
        if item.hover_action is not None:
            return "action-hover"
        return "close-hover" if item.hover_close else "shown"

    def animations(self) -> list[QVariantAnimation]:
        return [a for item in self._items for a in item.animations()]

    def tracks(self) -> list[Track]:
        return [item.close_opacity for item in self._items]

    # -- geometry ----------------------------------------------------------------------------
    def geometries(self) -> list[ToastGeometry]:
        """The geometry of every toast, in order, with the wrappers' collapse applied."""
        return stack(self._w, self._h, self.position, [i.spec() for i in self._items])

    def layout(self, toast_id: int | None = None) -> ToastGeometry:
        """The geometry of a toast (by default the newest; with none, a toast with a title)."""
        if not self._items:
            return layout(self._w, self._h, self.position, True, False)
        geometries = self.geometries()
        if toast_id is None:
            return geometries[-1]
        for item, g in zip(self._items, geometries):
            if item.id == toast_id:
                return g
        raise KeyError(toast_id)

    def box_origin(self, g: ToastGeometry | None = None) -> QPointF:
        return (g or self.layout()).box.center()

    def scaled(self, item: _Item, g: ToastGeometry) -> ToastGeometry:
        """The geometry as getBoundingClientRect reports it under the box's scale."""
        o, s = self.box_origin(g), item.scale
        f = lambda r: None if r is None else scaled(r, o, s)  # noqa: E731
        return ToastGeometry(g.container, f(g.box), f(g.toast), f(g.header), f(g.message),
                             f(g.close), f(g.wait), g.text_x, g.header_baseline,
                             g.message_baseline, g.header_line, g.message_line, f(g.actions),
                             tuple(f(b) for b in g.buttons))

    def scaled_geometry(self, toast_id: int | None = None) -> ToastGeometry:
        g = self.layout(toast_id)
        item = self._items[-1] if toast_id is None and self._items else self._item(toast_id)
        return g if item is None else self.scaled(item, g)

    def sizeHint(self) -> QSize:  # noqa: N802
        m = self.margins
        return QSize(round(self._w + m[1] + m[3]), round(self._h + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def _hit(self, pos) -> tuple[_Item, str] | None:
        """The topmost open toast under ``pos`` and what part of it: ``close``, ``action:N``,
        ``toast`` or ``box``."""
        p = QPointF(pos)
        found = list(zip(self._items, self.geometries()))
        for item, g in reversed(found):
            if item.phase not in ("in", "shown"):
                continue
            g = self.scaled(item, g)
            for i, r in enumerate(g.buttons):
                if r.contains(p):
                    return item, f"action:{i}"
            if g.close is not None and g.close.contains(p):
                return item, "close"
            if g.toast.contains(p):
                return item, "toast"
            if g.box.contains(p):
                return item, "box"
        return None

    # -- events ----------------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._pointer = event.position()
        self._set_hover(self._hit(self._pointer))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._pointer = None
        self._set_hover(None)
        super().leaveEvent(event)

    def _refresh_hover(self) -> None:
        """What `:hover` is under a pointer that has not moved but whose box has (a toast
        collapsing above it moves the boxes below, and Chromium re-evaluates `:hover`)."""
        if self._pointer is not None:
            self._set_hover(self._hit(self._pointer))

    def _set_hover(self, hit: tuple[_Item, str] | None) -> None:
        for item in self._items:
            part = hit[1] if hit is not None and hit[0] is item else None
            box, close = part is not None, part == "close"
            action = int(part.split(":")[1]) if part and part.startswith("action:") else None
            if box != item.hover_box:
                item.hover_box = box
                self._sync_pause(item)
            if close != item.hover_close:
                item.hover_close = close
                item.close_opacity.retarget(float(T["toastOpacityOnHover"]) if close
                                            else float(T["toastCloseOpacity"]))
            if action != item.hover_action:
                if item.hover_action is not None:
                    self._send_leave(item.buttons[item.hover_action])
                if action is not None:
                    self._send_enter(item.buttons[action])
                item.hover_action = action
                self.update()

    @staticmethod
    def _send_enter(button: Button) -> None:
        zero = QPointF(0, 0)
        QApplication.sendEvent(button, QEnterEvent(zero, zero, zero))

    @staticmethod
    def _send_leave(button: Button) -> None:
        QApplication.sendEvent(button, QEvent(QEvent.Type.Leave))

    @staticmethod
    def _press(button: Button, down: bool) -> None:
        button.setDown(down)
        (button.pressed if down else button.released).emit()

    @holds_window
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = self._hit(event.position())
            if self._pressed is not None and self._pressed[1].startswith("action:"):
                item, part = self._pressed
                self._press(item.buttons[int(part.split(":")[1])], True)
            event.accept()
            return
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pressed, self._pressed = self._pressed, None
            hit = self._hit(event.position())
            if pressed is not None and pressed[1].startswith("action:"):
                item, part = pressed
                self._press(item.buttons[int(part.split(":")[1])], False)
                if hit == pressed:
                    self._run_action(item, int(part.split(":")[1]))
            elif pressed is not None and hit is not None and pressed[0] is hit[0]:
                item = hit[0]
                if hit[1] == "close" and pressed[1] == "close":
                    self._close(item)
                elif item.cfg["close_on_click"] and pressed[1] in ("toast", "close") \
                        and hit[1] in ("toast", "close"):
                    self._close(item)
            if self.box_rect().contains(event.position()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _run_action(self, item: _Item, index: int) -> None:
        action = item.cfg["actions"][index]
        self.actionTriggered.emit(item.id, index)
        if action.click is not None and action.click() is False:
            return
        self._close(item)

    # -- painting ---------------------------------------------------------------------------------
    def box_box(self) -> Box:
        return Box(background=CLEAR, color=_c("toastNeutralTextColor"),
                   border_width=(1.0, 1.0, 1.0, 1.0), border_color=colour(BORDER_COLOUR),
                   radius=_px("toastBorderRadius"), shadows=parse_shadows(BOX_SHADOW),
                   font_px=_px("emSize"))

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        exposed = Exposed(event.region())
        reach = max(map(shadow_pad, self.box_box().shadows)) + _px("emSize")
        for item, g in zip(self._items, self.geometries()):
            if item.phase == "collapse":
                continue
            box = self.scaled(item, g).box      # (its rows: a long word can leave it at the side)
            if not exposed.meets(QRectF(0.0, box.y(), self.width(), box.height()),
                                 reach * max(item.scale, 1.0)):
                continue
            layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
            layer.fill(Qt.GlobalColor.transparent)
            lp = open_painter(layer)
            self._paint(lp, item, g)
            lp.end()
            p.save()
            p.setOpacity(item.opacity)
            o = self.box_origin(g)
            p.translate(o)
            p.scale(item.scale, item.scale)
            p.translate(-o)
            p.drawImage(0, 0, layer)
            p.restore()
        p.end()

    def _paint(self, p: QPainter, item: _Item, g: ToastGeometry) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        c = item.cfg
        bg, fg = colours(c["cls"])
        # The box is its own compositing layer (`will-change: transform, opacity`): Chromium
        # snaps the layer's origin to whole pixels and rounds everything inside it by its
        # offset from that origin, not from the page's (a band 62.14 px below a box at
        # 140.47 is painted at 140 + 62, where the page's rounding gives 203).
        origin = QPointF(snap_edge(g.box.x()), snap_edge(g.box.y()))

        def placed(r: QRectF) -> QRectF:
            return snap(r.translated(-g.box.topLeft())).translated(origin)

        paint_box(p, snap(g.box), self.box_box())
        radius = _px("toastBorderRadius")
        toast = placed(g.toast)
        p.fillPath(rounded(toast, radius), bg)
        if g.header is not None:
            p.setFont(font(css_px(HEADER_PX), HEADER_WEIGHT))
            p.setPen(fg)
            for n, line in enumerate(item.title_lines):
                draw_text(p, QPointF(g.text_x, g.header_baseline + n * g.header_line), line)
        p.setFont(font(_px("emSize"), 400))
        p.setPen(fg)
        for n, line in enumerate(item.message_lines):
            draw_text(p, QPointF(g.text_x, g.message_baseline + n * g.message_line), line)
        if g.actions is not None:
            band = placed(g.actions)
            p.save()
            p.setClipPath(rounded(toast, radius))
            p.fillRect(band, colour(ACTIONS_BACKGROUND))
            p.fillRect(QRectF(band.x(), band.y(), band.width(), ACTIONS_BORDER),
                       colour(ACTIONS_BORDER_COLOUR))
            p.restore()
            for button, r in zip(item.buttons, g.buttons):
                box = placed(r)
                button.resize(round(box.width()), round(box.height()))
                p.save()
                p.translate(box.topLeft())
                # DrawChildren only: the default also fills the window background
                button.render(p, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
                p.restore()
        if g.close is not None:
            size = round(_px("emSize"))
            img = _icon.render("close", size, fg)
            p.save()
            p.setOpacity(item.close_opacity.value)
            p.drawImage(QPointF(g.close.x() + (g.close.width() - size) / 2, g.close.y()), img)
            p.restore()


# -- what the harness reads ------------------------------------------------------------

def declared_transitions(widget: Toast) -> list[dict]:
    """The close icon's opacity fade, read back from the live animation. Only a toast
    with a close icon has one (the first such, which is the one the harness times)."""
    item = next((i for i in widget._items if i.cfg["close"]), None)
    if item is None:
        return []
    track = item.close_opacity
    curve = track.anim.easingCurve()
    return [{"part": "close", "property": "opacity",
             "duration_ms": float(track.anim.duration()), "delay_ms": TRANSITIONS[0]["delay_ms"],
             "easing_type": curve.type().name, "bezier": bezier_of(curve)}]


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def part_name(base: str, index: int) -> str:
    """A part's name for the ``index``-th toast: the first has the bare name, the others
    ``<name>-2``, ``<name>-3`` ..."""
    return base if index == 0 else f"{base}-{index + 1}"


def _button_style(b: Button) -> dict:
    s = b.style_now()
    return plain_part({"color": css_colour(s.color), "backgroundColor": css_colour(s.background),
                       "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
                       "borderTopLeftRadius": "4px", "borderTopRightRadius": "4px",
                       "opacity": f"{s.opacity:g}"})


def measure(widget: Toast) -> dict:
    """Root style, the container / box / toast / header / message / close / wait / actions
    parts and the host rectangle (widget coordinates). The parts of the toasts after the first
    carry a ``-N`` suffix (``part_name``)."""
    m = widget.margins
    host = QRectF(m[3], m[0], widget._w, widget._h)
    root = Box(background=CLEAR, color=_c("toastNeutralTextColor"), font_px=_px("emSize"))
    out = {"style": root.css(), "parts": {}, "box": _rect(host)}
    if not widget._items:
        return out
    em = _px("emSize")
    box = widget.box_box()
    text = _c("toastNeutralTextColor")
    parts = out["parts"]
    geometries = widget.geometries()
    parts["container"] = {"rect": _rect(geometries[0].container), "style": plain_part({
        "color": css_colour(text), "marginLeft": fmt_px(_px("toastContainerDistance"))})}
    for n, (item, g0) in enumerate(zip(widget._items, geometries)):
        g = widget.scaled(item, g0)
        c = item.cfg
        bg, fg = colours(c["cls"])
        at_rest = item.phase == "shown" and item.scale == 1.0
        name = lambda base: part_name(base, n)  # noqa: E731
        parts[name("box")] = {"rect": _rect(g.box), "style": plain_part({
            **box.part_css(), "opacity": f"{round(item.opacity, 4):g}",
            "transform": transform_css(item.scale, at_rest),
            "marginBottom": fmt_px(_px("toastBoxMarginBottom"))})}
        r = _px("toastBorderRadius")
        parts[name("toast")] = {"rect": _rect(g.toast), "style": plain_part({
            "color": css_colour(fg), "backgroundColor": css_colour(bg),
            "borderTopLeftRadius": fmt_px(r), "borderTopRightRadius": fmt_px(r),
            "paddingTop": fmt_px(PADDING_EM[0] * em), "paddingBottom": fmt_px(PADDING_EM[0] * em),
            "paddingLeft": fmt_px(PADDING_EM[1] * em), "paddingRight": fmt_px(PADDING_EM[1] * em),
            "marginLeft": fmt_px(-_px("toastLeftRightMargin")),
            "marginRight": fmt_px(-_px("toastLeftRightMargin"))})}
        if g.header is not None:
            parts[name("header")] = {"rect": _rect(g.header), "style": plain_part({
                "color": css_colour(fg), "fontSize": fmt_px(css_px(HEADER_PX)),
                "fontWeight": str(HEADER_WEIGHT),
                "lineHeight": fmt_px(HEADER_LINE_EM * css_px(HEADER_PX))})}
        parts[name("message")] = {"rect": _rect(g.message), "style": plain_part({
            "color": css_colour(fg), "fontSize": fmt_px(em), "fontWeight": "400",
            "lineHeight": fmt_px(css_px(MESSAGE_LINE))})}
        if g.close is not None:
            parts[name("close")] = {"rect": _rect(g.close), "style": plain_part({
                "color": css_colour(fg), "opacity": f"{round(item.close_opacity.value, 4):g}"})}
        if g.actions is not None:
            parts[name("actions")] = {"rect": _rect(g.actions), "style": plain_part({
                "color": css_colour(fg), "backgroundColor": ACTIONS_BACKGROUND_CSS,
                "borderTopWidth": fmt_px(ACTIONS_BORDER),
                "borderTopColor": ACTIONS_BORDER_CSS})}
            for i, (button, rect) in enumerate(zip(item.buttons, g.buttons)):
                parts[name(f"action{i}")] = {"rect": _rect(rect), "style": _button_style(button)}
        if c["display_time"] > 0:
            parts[name("wait")] = {"rect": _rect(g.wait), "style": plain_part({
                "color": css_colour(fg), "opacity": f"{round(item.wait_value, 4):g}"})}
    return out


ACTIONS_BACKGROUND_CSS = css_colour(colour(ACTIONS_BACKGROUND))
ACTIONS_BORDER_CSS = css_colour(colour(ACTIONS_BORDER_COLOUR))
