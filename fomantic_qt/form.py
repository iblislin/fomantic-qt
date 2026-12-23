# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.form .field`: a label, a text input, the `required` mark and
the `error` state with its prompt (`.ui.basic.red.pointing.prompt.label`).

Laid out as form.css lays out a field in block flow: the label's line (font
.92857143em, line-height @lineHeight, wrapped at the field's width), @labelDistance,
the full-width input, then the prompt label on its own line with the pointing label's 1em top
margin. A frameless, transparent ``QLineEdit`` (``field``) does the editing.
Values come from ``TOKENS`` (the form's LESS scope); the prompt starts from
``fomantic_qt.label.resolve`` and takes form.css's !important colours.

The validation module shows an inline prompt with the transition module's `scale`
(``show_prompt`` / ``hide_prompt``, ``PROMPT_TRANSITION``): it scales in 0.8 -> 1 with its
opacity over 200 ms, and a prompt that goes scales out 1 -> 0.9 while it keeps its room in the
field, which shrinks when it ends. ``set_error`` is the instant version (the markup's own
``.field.error`` with a prompt already there).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPalette
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLineEdit, QSizePolicy, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import FOCUS, Watch, animation, guard
from fomantic_qt import label as _label
from fomantic_qt._box import (Box, BoxWidget, Exposed, LayoutWidth, Memo, Shadow, baseline,
                              draw_text, font, in_a_layout, ink_margins, paint_box, text_width)
from fomantic_qt._css import Track, bezier_of, colour, easing_curve, ms, px
from fomantic_qt._editor import neutralise as _neutralise
from fomantic_qt._textflow import fit_lines, min_content
from fomantic_qt.config import state_key

__all__ = ["FormField", "TOKENS", "TRANSITIONS", "resolve"]

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "lineHeight": "19.999px",            # 1.4285em
    "labelDistance": "4px",              # 0.28571429rem
    "labelFontSize": "13px",             # 0.92857143em
    "labelFontWeight": "bold",
    "labelColor": "rgba(0, 0, 0, 0.87)",
    "inputVerticalPadding": "11px",      # 0.78571429em
    "inputHorizontalPadding": "14px",    # 1em
    "inputLineHeight": "17px",           # 1.21428571em
    "inputBackground": "#ffffff",
    "inputBorderRadius": "4px",          # 0.28571429rem
    "inputColor": "rgba(0, 0, 0, 0.87)",
    "inputBoxShadow": "0px 0px 0px 0px rgba(0, 0, 0, 0) inset",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "inputFocusBackground": "#ffffff",
    "inputFocusBorderColor": "#85b7d9",
    "inputFocusColor": "rgba(0, 0, 0, 0.95)",
    "inputFocusBoxShadow": "0px 0px 0px 0px rgba(34, 36, 38, 0.35) inset",
    "formErrorColor": "#9f3a38",
    "formErrorBorder": "#e0b4b4",
    "formErrorBackground": "#fff6f6",
    "promptBackground": "#ffffff",
    "promptBorderColor": "#e0b4b4",
    "promptTextColor": "#9f3a38",
    "requiredColor": "#db2828",
    "requiredVerticalOffset": "-2.8px",  # -0.2em (of the label's 13 px: -2.6)
    "requiredDistance": "2.8px",         # 0.2em
}

# `.ui.form input { transition: color @defaultDuration @defaultEasing,
# border-color @defaultDuration @defaultEasing }` (@inputTransition).
TRANSITIONS: list[dict] = [
    {"property": p, "duration": "defaultDuration", "easing": "defaultEasing", "delay_ms": 0.0}
    for p in ("color", "border-color")
]
# The form module shows and hides an inline prompt with the transition module's `scale`
# (settings.transition 'scale', settings.duration 200): `scaleIn` 0.8 -> 1 and `scaleOut` 1 -> 0.9,
# each with opacity, `ease` between the keyframes (transition.css).
PROMPT_TRANSITION = {"duration": 200, "easing": "ease", "scale_in": 0.8, "scale_out": 0.9}
REQUIRED_CONTENT = "*"         # @requiredContent
INPUT_BORDER_WIDTH = 1.0       # @inputBorder: 1px solid @borderColor
# A `.ui.label` that is not its parent's first child keeps label.css's
# `margin: 0 0.14285714em` on the left (the prompt follows the input).
PROMPT_MARGIN_LEFT_EM = 0.14285714
# `.ui.form .disabled.field { opacity: .45; pointer-events: none }`, and `.ui.form .field.disabled >
# label { opacity: .45 }` inside it (the label is faded twice), and `.ui.form .field.disabled
# :disabled { opacity: 1 }` (a disabled input is not faded by its own rule on top of the field's).
DISABLED_OPACITY = 0.45
LABEL_DISABLED_OPACITY = 0.45


@dataclass
class Required:
    text: str
    color: QColor
    margin_top: float
    margin_left: float


@dataclass
class FieldStyle:
    label: Box
    line_height: float     # the label's declared line-height (its line box: rounded)
    label_gap: float       # label margin-bottom
    input: Box
    input_line: float
    required: Required | None
    prompt: _label.LabelStyle | None


def _shadow(value: str) -> Shadow:
    parts = value.replace("inset", "").split()
    lengths, col = parts[:4], " ".join(parts[4:])
    return Shadow(*(px(v) for v in lengths), colour(col), inset=True)


@dataclass(frozen=True)
class PromptMetrics:
    """The lengths and the font of the prompt label."""
    font_px: float
    font_weight: int
    padding: tuple[float, float, float, float]
    border_width: tuple[float, float, float, float]
    margin_top: float


@dataclass(frozen=True)
class FieldMetrics:
    """What of form.css's cascade decides a size or a place: the lengths and the fonts, and no
    colour. The state and the error change none of it."""
    label_px: float
    label_weight: int
    line_height: float          # the label's declared line-height (its line box: rounded)
    label_gap: float
    input_px: float
    input_padding: tuple[float, float, float, float]
    input_border: float
    input_line: float
    required_top: float         # the `required` mark's margins (0 without one)
    required_left: float
    prompt: PromptMetrics | None

    @property
    def label_line(self) -> int:
        """The height of one line box of the label."""
        return round(self.line_height)

    @property
    def input_height(self) -> int:
        """The border box of the field's own input."""
        return round(2 * self.input_border + self.input_padding[0] + self.input_line
                     + self.input_padding[2])


_field_metrics = Memo(64)


def metrics(required: bool = False, prompt: bool = False) -> FieldMetrics:
    """The geometry part of ``resolve``, remembered for as long as the tokens and the
    configuration are the same: a layout asks for it many times in one pass."""
    return _field_metrics.get((required, prompt, state_key(), tuple(TOKENS.values()),
                               tuple(_label.TOKENS.values()) if prompt else None),
                              lambda: _resolve_metrics(required, prompt))


def _resolve_metrics(required: bool, prompt: bool) -> FieldMetrics:
    T = TOKENS
    em = px(T["emSize"])
    lab_px = px(T["labelFontSize"])
    line = px(T["inputLineHeight"])
    vpad = px(T["inputVerticalPadding"]) + (em - line) / 2
    hpad = px(T["inputHorizontalPadding"])
    top = left = 0.0
    if required:
        scale = lab_px / em  # the variables are em of the label's font
        top, left = px(T["requiredVerticalOffset"]) * scale, px(T["requiredDistance"]) * scale
    pr = None
    if prompt:
        s = _prompt_label()
        b = s.box
        pr = PromptMetrics(b.font_px, b.font_weight, b.padding, b.border_width, s.margins[0])
    return FieldMetrics(lab_px, {"bold": 700, "normal": 400}[T["labelFontWeight"]],
                        px(T["lineHeight"]), px(T["labelDistance"]), em,
                        (vpad, hpad, vpad, hpad), INPUT_BORDER_WIDTH, line, top, left, pr)


def _prompt_label() -> _label.LabelStyle:
    return _label.resolve(colour="red", basic=True, pointing="above")


def resolve(state: str = "default", error: bool = False, required: bool = False,
            prompt: bool = False) -> FieldStyle:
    """form.css's cascade for one field x state, flattened.

    The error rules (`.ui.form .field.error input:focus`) outrank the focus
    rule, so a focused error field keeps the error look.
    """
    T = TOKENS
    if state not in ("default", "focus"):
        raise ValueError(f"unknown field state {state!r}")
    m = metrics(bool(required), bool(prompt))
    lab = Box(background=QColor(0, 0, 0, 0),
              color=colour(T["formErrorColor"] if error else T["labelColor"]),
              font_px=m.label_px, font_weight=m.label_weight)
    bg, fg, border = colour(T["inputBackground"]), colour(T["inputColor"]), colour(T["borderColor"])
    shadows = [_shadow(T["inputBoxShadow"])]
    if state == "focus":
        bg, fg, border = (colour(T["inputFocusBackground"]), colour(T["inputFocusColor"]),
                          colour(T["inputFocusBorderColor"]))
        shadows = [_shadow(T["inputFocusBoxShadow"])]
    if error:
        bg, fg, border = (colour(T["formErrorBackground"]), colour(T["formErrorColor"]),
                          colour(T["formErrorBorder"]))
        shadows = []
    inp = Box(background=bg, color=fg, padding=m.input_padding,
              border_width=(m.input_border,) * 4, border_color=border,
              radius=px(T["inputBorderRadius"]), shadows=shadows, font_px=m.input_px,
              font_weight=400)
    req = None
    if required:
        req = Required(REQUIRED_CONTENT, colour(T["requiredColor"]), m.required_top,
                       m.required_left)
    pr = None
    if prompt:
        pr = _prompt_label()
        pr.box.background = colour(T["promptBackground"])
        pr.box.border_color = colour(T["promptBorderColor"])
        pr.box.color = colour(T["promptTextColor"])
        pr.arrow.background = QColor(pr.box.background)      # background: inherit
        pr.arrow.border_color = QColor(pr.box.border_color)  # border-color: inherit
    return FieldStyle(lab, m.line_height, m.label_gap, inp, m.input_line, req, pr)


@dataclass
class _Item:
    """A widget in the label row, measured: the size of its box, where its text baseline is in
    the box, and where the box sits in the widget (an ink margin)."""
    widget: QWidget
    where: str
    w: float
    h: float
    base: float
    dx: float
    dy: float


@dataclass
class _Row:
    top: float
    height: float
    base: float                 # the baseline's distance from the top of the row


@dataclass
class _LabelLayout:
    """The label row(s) at one width: the text's lines, the rows (a line, with the widgets that
    share it), where each widget's box goes, the `required` mark, and the whole height."""
    lines: list[str]
    rows: list[_Row]
    line_rows: list[int]                          # the row of each text line
    placed: list[tuple[_Item, float, int]]        # (item, x of its box, row)
    mark: tuple[float, int] | None
    height: float
    text_top: float                               # the top of the first text line box


class _LayoutWatch(Watch):
    """A control's (or a label widget's) own layout asks for a new layout: its size hint changed,
    so the field's did."""

    TYPES = frozenset({QEvent.Type.LayoutRequest})

    def act(self, owner, obj, event) -> None:
        owner.updateGeometry()


class _FocusWatch(Watch):
    TYPES = FOCUS

    def act(self, owner, obj, event) -> None:
        owner._restyle()


class FormField(BoxWidget):
    """`.ui.form .field`: ``label`` text, ``required`` mark, ``error`` state
    and an optional ``prompt`` (shown only with ``error``).

    ``label=None`` is a field without a label (`<div class="field"><div class="ui checkbox">`): no
    label block and no gap above the input, ``label_lines()`` is ``[]`` and ``label_rect()`` is
    empty. The `required` mark belongs to the label, so a field without one has none. ``""``
    (the default) is a label that is empty: it keeps its line and its gap, as before.

    A disabled field (``setEnabled(False)``) is `.ui.form .disabled.field`: everything it draws
    (the label, the `required` mark, its own input and the prompt) is at opacity 0.45 as one
    group, and the label and its mark are faded once more (0.45 inside 0.45, as in Chromium). A
    wrapped ``control`` keeps its own disabled look: the field does not fade it again. The widgets
    of the label row are faded as the label is (0.45 x 0.45; a library widget that fades itself
    when disabled is given the rest). Nothing in it takes the pointer or the keys.

    ``add_label_widget(widget, where)`` puts a widget in the label row: ``"after"`` follows the
    label's text on its last line (a badge), ``"end"`` sits at the right end of the first line (a
    companion control). The text wraps in the width that the ``"end"`` widgets leave. An ``"after"``
    widget is aligned on the baseline of the text, as inline content of a `<label>` is
    (``baseline()`` of a widget, else its centre on the middle of the line), and the row is as tall
    as the text line or the tallest of them. An ``"end"`` widget floats right, at the top of the
    row, and does not make the row taller unless it would reach the input.
    ``label_rect()`` stays the text.

    ``control`` is any widget the field wraps instead of its own text input
    (`<div class="field"><label>..</label> <control> <prompt></div>`). A control whose height
    depends on its width (``hasHeightForWidth()``, e.g. buttons that wrap under an input) is as
    tall as its ``heightForWidth`` of the width it gets, in ``input_rect()``, ``sizeHint()`` and
    ``heightForWidth()``, and the field then has height for width itself. It is placed under
    the label at the field's width when it can stretch (an expanding size policy; an
    ``Input`` is made ``fluid``, as form.css gives `.ui.form .field .ui.input` `width:
    100%`) and at its size hint otherwise (a toggle keeps its own width), and is as tall as
    its size hint. The field's ``error`` state is forwarded to a control that has a
    ``set_error(bool)`` (an ``Input`` does); the prompt and the label colour are the field's
    own. ``field`` is then the control, and the field takes its keyboard focus.

    The label wraps at the field's width, and the `required` mark follows its last line (on a
    line of its own when it does not fit there). The prompt wraps too (``prompt_lines()``).

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``), down to
    the input's own width (a control's size hint) or the widest word of the label, and
    ``heightForWidth()`` is the height it has there.

    A control or a label widget may paint outside its CSS box (a toggle's knob, a shadow). The
    field places it by its box, so the box lines up with the other fields, and holds the room for
    that ink in ``margins`` (``box_rect()`` is the field without it). A widget cannot paint
    outside its rectangle, so in a layout the field is larger than the place it is given, by the
    margins, and its size hints are those of the box: the ink hangs over the space around the field,
    as in a browser. See ``ink_margins`` in ``_box``."""

    _width = LayoutWidth()
    _margins_are_ink = True
    _placed = QRect()          # the geometry the field took around the place a layout gave it
    _placing = False
    _one_line_at_hint = True
    _label_wraps = True        # a subclass with the label beside the input keeps it on one line

    clicked = Signal()
    prompt_gone = Signal()     # a prompt that scaled out has been removed (the field is shorter)

    def __init__(self, label: str | None = "", required: bool = False, error: bool = False,
                 prompt: str | None = None, width: float | None = 300.0,
                 parent: QWidget | None = None, *, control: QWidget | None = None):
        super().__init__(parent)
        self._label_widgets: list[tuple[QWidget, str]] = []
        self._layout_watch = _LayoutWatch(self)
        self.label_text, self.required, self.error = label, required, error
        self.prompt_text = prompt if error else None
        self.control = control
        self._width = width
        if width is None:
            self.make_height_follow_width()
        self._prompt_phase = "shown"          # 'shown', 'in' (scaling in) or 'out'
        self._prompt_scale, self._prompt_opacity = 1.0, 1.0
        self._prompt_anim = animation(self)
        self._prompt_anim.setStartValue(0.0)
        self._prompt_anim.setEndValue(1.0)
        self._prompt_anim.setDuration(PROMPT_TRANSITION["duration"])
        self._prompt_anim.setEasingCurve(easing_curve(PROMPT_TRANSITION["easing"]))
        self._prompt_anim.valueChanged.connect(
            guard(self, self._prompt_step, sender=self._prompt_anim))
        self._prompt_anim.finished.connect(
            guard(self, self._prompt_finished, sender=self._prompt_anim))
        if control is not None:
            self._adopt(control)
        else:
            self.field = QLineEdit(self)
            self.field.setFrame(False)
            self.field.setFont(font(px(TOKENS["emSize"]), 400))
            self.setFocusProxy(self.field)
            self.setFocusPolicy(Qt.FocusPolicy.TabFocus)   # propagates to the proxy ...
            self.field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # ... so set it after
            self.field.installEventFilter(_FocusWatch(self))
        s = self.style_now()
        self._color = Track(self, "color", s.input.color, ms(TOKENS["defaultDuration"]),
                            TOKENS["defaultEasing"], self._apply)
        self._border = Track(self, "border-color", s.input.border_color,
                             ms(TOKENS["defaultDuration"]), TOKENS["defaultEasing"], self.update)
        self._apply()

    def _adopt(self, control: QWidget) -> None:
        """Take ``control`` as the field's input: reparent it, make an ``Input`` fluid (form.css
        `.ui.form .field .ui.input { width: 100% }`) and forward the field's error to it."""
        from fomantic_qt.input import Input
        control.setParent(self)
        control.installEventFilter(self._layout_watch)
        self.field = control
        if isinstance(control, Input):
            control.set_in_form(True)
            if not control.fluid:
                control.set_fluid(True)
        self.setFocusProxy(control)
        if control.hasHeightForWidth():
            self.make_height_follow_width()      # a layout then asks for heightForWidth
        self._forward_error()

    def _forward_error(self) -> None:
        set_error = getattr(self.control, "set_error", None)
        if set_error is not None and getattr(self.control, "error", None) != self.error:
            set_error(self.error)

    def _control_stretches(self) -> bool:
        policy = self.control.sizePolicy().horizontalPolicy()
        return policy in (QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding,
                          QSizePolicy.Policy.Ignored)

    def _control_has_hfw(self) -> bool:
        return self.control is not None and self.control.hasHeightForWidth()

    def _control_size_in(self, field_width: float) -> tuple[float, float]:
        """The control's box in a field ``field_width`` px wide: its width (the field's when it
        stretches, else its size hint, at most the field's) and its height (its size hint's, or
        ``heightForWidth`` of that width for a control whose height depends on its width), all
        without its ink margin."""
        width = round(field_width)
        t, r, b, left = self._control_ink()
        w = (float(width) if self._control_stretches()
             else float(min(self.control.sizeHint().width() - left - r, width)))
        if self._control_has_hfw():
            wanted = self.control.heightForWidth(int(w) + left + r)
            if wanted >= 0:
                return w, float(wanted - t - b)
        return w, float(self.control.sizeHint().height() - t - b)

    # -- the ink that hangs over a control's box ---------------------------------------------
    def _control_ink(self) -> tuple[int, int, int, int]:
        """The control's ink margin (top, right, bottom, left)."""
        # (asked in each question about the size: a control without the method costs one look)
        control = self.control
        if control is None or not self._label_wraps or not hasattr(control, "ink_margins"):
            return (0, 0, 0, 0)                             # (an inline field has no control)
        return ink_margins(control)

    def _ink_room(self) -> tuple[float, float, float, float]:
        """The margins the field needs so that it cuts no ink of its control or of a widget in the
        label row. What the field has inside is not counted: the label above a control, the gap
        under the label row, the text left of an ``"end"`` widget."""
        t, r, b, left = self._control_ink()
        if self.has_label() or self._label_widgets:
            m = self.metrics_now()
            t = max(0, t - m.label_line - math.floor(m.label_gap))
        for item in self._measured_items():
            hint = item.widget.size()
            t = max(t, math.ceil(item.dy))
            r = max(r, math.ceil(hint.width() - item.dx - item.w))
            if item.where == "after":
                left = max(left, math.ceil(item.dx))
        return (float(t), float(r), float(b), float(left))

    def _sync_ink(self) -> None:
        """Take the margins that the widgets in the field need now. The box stays where it is."""
        room = self._ink_room()
        if room == self.margins:
            return
        place = self.geometry()
        if place == self._placed:
            t, r, b, left = (round(v) for v in self.margins)
            place = place.adjusted(left, t, -r, -b)
        self.margins, self._placed = room, QRect()
        self._hang_over(place)

    def _hang_over(self, place: QRect) -> bool:
        """In a layout: take ``place`` and the margins around it. True when that was done (the
        events of the new geometry have been handled then)."""
        if self._placing or place == self._placed or not in_a_layout(self):
            return False
        t, r, b, left = (round(v) for v in self.margins)
        around = place.adjusted(-left, -t, r, b)
        if around == self.geometry():
            return False
        self._placing = True
        try:
            self.setGeometry(around)
        finally:
            self._placing = False
        self._placed = self.geometry()
        return True

    def moveEvent(self, event) -> None:  # noqa: N802
        if not (any(self.margins) and self._hang_over(self.geometry())):
            super().moveEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        # (Qt 6.12 sends a move with each resize, so moveEvent has seen it; no document promises it)
        if not (any(self.margins) and self._hang_over(self.geometry())):
            super().resizeEvent(event)

    def _outer(self, size: QSize) -> QSize:
        """A size of the box as a size hint: the same in a layout (the margins hang over), and with
        the margins where nothing but the caller gives the field its geometry."""
        if not any(self.margins) or in_a_layout(self):      # (a layout asks this many times)
            return size
        t, r, b, left = (round(v) for v in self.margins)
        return QSize(size.width() + left + r, size.height() + t + b)

    # -- state ------------------------------------------------------------
    def state(self) -> str:
        return "focus" if self.field.hasFocus() else "default"

    def style_now(self) -> FieldStyle:
        return resolve(self.state(), self.error, self.required, bool(self.prompt_text))

    def metrics_now(self) -> FieldMetrics:
        """The lengths and the fonts of ``style_now()``: all that a question about the geometry
        needs. The colours are for painting."""
        return metrics(bool(self.required), bool(self.prompt_text))

    def value(self):
        """The input's value: a control's own ``value()`` (else its ``text()``), the text of the
        field's own input."""
        if self.control is None:
            return self.field.text()
        value = getattr(self.control, "value", None)
        return value() if callable(value) else self.control.text()

    def set_error(self, error: bool, prompt: str | None = None) -> None:
        """Toggle the `error` class and its inline prompt label (a prompt shows only
        with `error`); the colours and the border colour transition as CSS does."""
        if (bool(error), prompt if error else None) == (self.error, self.prompt_text):
            return
        self.error = bool(error)
        self.prompt_text = prompt if error else None
        self.updateGeometry()
        self._restyle()

    # -- the module's inline prompt: scale in / out ---------------------------------------
    def show_prompt(self, text: str) -> None:
        """form.js ``add.prompt`` (inline): the field takes the `error` class at once; a prompt
        that is not there scales in, one that is there only takes the new text (a prompt
        that was scaling out is stopped where it is and stays)."""
        had = self.prompt_text is not None
        self.error, self.prompt_text = True, text
        if not had:
            self._begin_prompt("in")
        elif self._prompt_phase == "out":
            self._prompt_anim.stop()
            self._prompt_phase, self._prompt_scale, self._prompt_opacity = "shown", 1.0, 1.0
        self.updateGeometry()
        self._restyle()

    def hide_prompt(self) -> None:
        """form.js ``remove.prompt`` (inline): the `error` class goes at once; a visible prompt
        scales out and is removed when that ends (the field then gets shorter)."""
        self.error = False
        if self.prompt_text is not None and self._prompt_phase != "out":
            self._begin_prompt("out")
        self._restyle()

    def prompt_phase(self) -> str:
        return self._prompt_phase

    def prompt_animation(self) -> QVariantAnimation:
        return self._prompt_anim

    def prompt_scale(self) -> float:
        return self._prompt_scale

    def prompt_opacity(self) -> float:
        return self._prompt_opacity

    def _begin_prompt(self, phase: str) -> None:
        self._prompt_anim.stop()
        self._prompt_phase = phase
        self._prompt_step(0.0)
        self._prompt_anim.setCurrentTime(0)
        self._prompt_anim.start()

    def _prompt_step(self, t) -> None:
        e = float(t)
        s_in, s_out = PROMPT_TRANSITION["scale_in"], PROMPT_TRANSITION["scale_out"]
        if self._prompt_phase == "in":
            self._prompt_scale, self._prompt_opacity = s_in + (1.0 - s_in) * e, e
        elif self._prompt_phase == "out":
            self._prompt_scale, self._prompt_opacity = 1.0 + (s_out - 1.0) * e, 1.0 - e
        self.update()

    def _prompt_finished(self) -> None:
        if self._prompt_phase == "out":
            self.prompt_text = None
            self._prompt_phase, self._prompt_scale, self._prompt_opacity = "shown", 1.0, 1.0
            self.updateGeometry()
            self.update()
            self.prompt_gone.emit()
        else:
            self._prompt_phase, self._prompt_scale, self._prompt_opacity = "shown", 1.0, 1.0
            self.update()

    def tracks(self) -> list[Track]:
        if self.control is not None:      # the control animates itself, if it does
            return list(self.control.tracks()) if hasattr(self.control, "tracks") else []
        return [self._color, self._border]

    def _restyle(self) -> None:
        s = self.style_now()
        self._color.retarget(s.input.color)
        self._border.retarget(s.input.border_color)
        self._forward_error()
        self._apply()

    def _apply(self) -> None:
        if self.control is not None:
            self._place_field()
            self.update()
            return
        # A disabled field fades its input with the rest, but the editor is a child that paints by
        # itself: its text and its placeholder keep their colour at the field's opacity.
        def faded(colour_: QColor) -> QColor:
            c = QColor(colour_)
            c.setAlphaF(c.alphaF() * DISABLED_OPACITY)
            return c
        # The placeholder is Qt's, from the field's palette: the editor's own holds the sheet's.
        placeholder = self.palette().color(QPalette.ColorGroup.Active,
                                           QPalette.ColorRole.PlaceholderText)
        rest, focus = ((resolve(state, self.error).input.color, placeholder)
                       for state in ("default", "focus"))
        if not self.isEnabled():
            rest = (faded(rest[0]), faded(rest[1]))
        _neutralise(self.field, rest, focus)  # (a new sheet sets the palette: so before it)
        pal = self.field.palette()
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            pal.setColor(group, QPalette.ColorRole.Text, self._color.value)
            pal.setColor(group, QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,
                     faded(self._color.value))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.PlaceholderText,
                     faded(placeholder))
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        self.field.setPalette(pal)
        self._place_field()
        self.update()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            self._fade_label_widgets()
            self._apply()
        elif event.type() == QEvent.Type.PaletteChange and hasattr(self, "_color"):
            self._apply()       # (the editor's sheet holds the placeholder colour)

    def _own_fade(self, widget: QWidget) -> float:
        """The opacity a widget of the label row applies to itself when it is disabled (a library
        widget with a disabled look); 1 for any other."""
        from fomantic_qt.button import Button
        from fomantic_qt.checkbox import Checkbox
        from fomantic_qt.dropdown import Dropdown
        from fomantic_qt.input import Input
        return DISABLED_OPACITY if isinstance(widget, (Button, Checkbox, Dropdown, Input)) else 1.0

    def _fade_label_widgets(self) -> None:
        """The widgets of the label row are inside the label, which the field fades twice: 0.45 x
        0.45, less what a widget fades itself when it is disabled."""
        for widget, _ in self._label_widgets:
            self._fade_label_widget(widget)

    def _fade_label_widget(self, widget: QWidget) -> None:
        if self.isEnabled():
            if widget.graphicsEffect() is not None:
                widget.setGraphicsEffect(None)
            return
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(min(1.0, DISABLED_OPACITY * LABEL_DISABLED_OPACITY / self._own_fade(widget)))
        widget.setGraphicsEffect(effect)

    def event(self, event) -> bool:  # noqa: N802
        # A control or a label widget whose size hint (or height for width) changed calls
        # updateGeometry(), which posts a LayoutRequest to its parent, this field: the field's own
        # hint changed with it, so the layout above is told and the children are placed again.
        if event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
            self._place_field()
        return super().event(event)

    def mousePressEvent(self, event) -> None:
        # A press on the input's padding focuses it (the editor covers only
        # the text); the label has no `for`, so a press on it does not. A wrapped control
        # covers its own box and takes its own presses.
        if self.control is None and self.input_rect().contains(event.position()):
            self.field.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self.box_rect().toRect().contains(event.position().toPoint()):   # (not the ink margin)
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # -- geometry ---------------------------------------------------------
    def has_label(self) -> bool:
        """Whether the field has a label block (``label`` is not ``None``)."""
        return self.label_text is not None

    def _required_extent(self) -> float:
        """What the `required` mark adds to the label's last line: its left margin and width."""
        if not self.required or not self.has_label():
            return 0.0
        m = self.metrics_now()
        return m.required_left + text_width(REQUIRED_CONTENT, m.label_px, m.label_weight)

    # -- widgets in the label row ----------------------------------------------
    def add_label_widget(self, widget: QWidget, where: str = "after") -> None:
        """Put ``widget`` in the label row (it becomes a child of the field). ``where``:
        ``"after"`` follows the label's text, ``"end"`` is at the right end of the row. Widgets
        of one kind keep the order they were added in, one space of the label's font apart."""
        if where not in ("after", "end"):
            raise ValueError(f"where is 'after' or 'end', not {where!r}")
        if any(w is widget for w, _ in self._label_widgets):
            raise ValueError("that widget is in the label row already")
        widget.setParent(self)
        widget.installEventFilter(self._layout_watch)
        widget.show()
        self._label_widgets.append((widget, where))
        self._fade_label_widget(widget)
        self.updateGeometry()
        self._place_field()
        self.update()

    def remove_label_widget(self, widget: QWidget) -> None:
        """Take ``widget`` out of the label row (hidden, no parent, not deleted)."""
        self._label_widgets = [(w, where) for w, where in self._label_widgets if w is not widget]
        widget.removeEventFilter(self._layout_watch)
        if widget.graphicsEffect() is not None:
            widget.setGraphicsEffect(None)
        widget.hide()
        widget.setParent(None)
        self.updateGeometry()
        self._place_field()
        self.update()

    def label_widgets(self) -> list[QWidget]:
        return [w for w, _ in self._label_widgets]

    def _measure_item(self, widget: QWidget, where: str, line_h: float, base_t: float) -> _Item:
        hint = widget.sizeHint()
        if widget.size() != hint:
            widget.resize(hint)
        box = widget.box_rect() if hasattr(widget, "box_rect") else QRectF(0, 0, hint.width(),
                                                                          hint.height())
        baseline_of = getattr(widget, "baseline", None)
        if callable(baseline_of):
            base = float(baseline_of())
        else:
            base = box.height() / 2 + (base_t - line_h / 2)      # the middle of the text's line
        return _Item(widget, where, box.width(), box.height(), base, box.x(), box.y())

    def _measured_items(self) -> list[_Item]:
        m = self.metrics_now()
        line_h = float(m.label_line)
        base_t = baseline(0.0, line_h, m.label_px, m.label_weight)
        return [self._measure_item(w, where, line_h, base_t) for w, where in self._label_widgets]

    def _label_layout(self, width: float) -> _LabelLayout:
        """The label row(s) in a field ``width`` px wide (see ``add_label_widget``)."""
        m = self.metrics_now()
        label_font = (m.label_px, m.label_weight)
        line_h = float(m.label_line)
        base_t = baseline(0.0, line_h, *label_font)
        gap = text_width(" ", *label_font)
        items = self._measured_items()
        after = [i for i in items if i.where == "after"]
        end = [i for i in items if i.where == "end"]
        end_total = sum(i.w for i in end) + gap * max(len(end) - 1, 0)
        avail = max(width - (end_total + gap if end else 0.0), 1.0)
        if not self.has_label():
            lines = []
        elif self._label_wraps:
            lines = fit_lines(self.label_text, avail, *label_font)
        else:
            lines = [self.label_text]
        # entries: (item or None for the text, x, height, base), per row
        rows_entries: list[list[tuple[_Item | None, float]]] = [[] for _ in lines]
        line_rows = list(range(len(lines)))
        placed_x: list[tuple[_Item, float, int]] = []
        for k in range(len(lines)):
            rows_entries[k].append((None, 0.0))
        if not rows_entries:
            rows_entries.append([])
        # the widgets at the end: on the first row, from the right edge
        x = width - end_total
        for i in end:
            placed_x.append((i, x, 0))
            x += i.w + gap
        mark_x = None
        mark_row = None
        end_of_text = 0.0
        if lines:
            end_of_text = text_width(lines[-1], *label_font)
        row_of_last = len(lines) - 1 if lines else 0
        if after:
            after_total = sum(i.w for i in after) + gap * (len(after) - 1)
            start = end_of_text + (gap if end_of_text > 0 else 0.0)
            if not lines or start + after_total <= avail + 1e-6:
                x = start if lines else 0.0
            else:
                rows_entries.append([])
                row_of_last = len(rows_entries) - 1
                x = 0.0
            for i in after:
                placed_x.append((i, x, row_of_last))
                x += i.w + gap
            end_of_text = x - gap
        if self.required and self.has_label():
            mark_w = text_width(REQUIRED_CONTENT, *label_font)
            mx = end_of_text + m.required_left
            if lines and mx + mark_w > avail + 1e-6 and (after or lines[-1]):
                lines.append("")                 # no room after the last item: a line for it
                rows_entries.append([(None, 0.0)])
                line_rows.append(len(rows_entries) - 1)
                mx, row_of_last = m.required_left, len(rows_entries) - 1
            mark_x, mark_row = mx, row_of_last
        # row metrics
        by_row: dict[int, list[_Item]] = {}
        for i, _, r in placed_x:
            if i.where == "after":       # an "end" widget floats: it takes no part in the baselines
                by_row.setdefault(r, []).append(i)
        rows: list[_Row] = []
        top = 0.0
        for r, entries in enumerate(rows_entries):
            has_text = any(it is None for it, _ in entries)
            ascent = base_t if has_text else 0.0
            descent = line_h - base_t if has_text else 0.0
            for i in by_row.get(r, []):
                ascent = max(ascent, i.base)
                descent = max(descent, i.h - i.base)
            height = line_h if (has_text and not by_row.get(r)) else ascent + descent
            if r == 0 and end:
                # a float is not counted in the row's height, but it may not reach the input:
                # the row is as tall as the float less the gap under the label
                height = max(height, max(i.h for i in end) - (0.0 if not (has_text or by_row.get(r))
                                                              else m.label_gap))
            rows.append(_Row(top, height, ascent))
            top += height
        text_top = (rows[line_rows[0]].base - base_t + rows[line_rows[0]].top) if line_rows else 0.0
        return _LabelLayout(lines, rows, line_rows, placed_x,
                            None if mark_x is None else (mark_x, mark_row), top, text_top)

    def _place_label_widgets(self) -> None:
        if not self._label_widgets:
            return
        lay = self._label_layout(self._width)
        y0, _, _, x0 = self.margins
        for item, x, r in lay.placed:
            row = lay.rows[r]
            # "after": on the text's baseline; "end": a float, at the top of the row
            top = row.top if item.where == "end" else row.top + row.base - item.base
            item.widget.setGeometry(round(x0 + x - item.dx), round(y0 + top - item.dy),
                                    item.widget.width(), item.widget.height())

    def _label_lines_in(self, width: float) -> list[str]:
        """The label's lines ``width`` px wide. The `required` mark (an inline-block after the
        text) is not in them: when it does not fit after the last one, an empty line follows for
        it."""
        if self._label_widgets:
            return self._label_layout(width).lines
        if not self.has_label():
            return []
        if not self._label_wraps:
            return [self.label_text]
        m = self.metrics_now()
        lines = fit_lines(self.label_text, width, m.label_px, m.label_weight)
        mark = self._required_extent()
        if mark and lines[-1] and (text_width(lines[-1], m.label_px, m.label_weight) + mark
                                   > width + 1e-6):
            lines.append("")
        return lines

    def label_lines(self) -> list[str]:
        """The label's lines at the field's width."""
        return self._label_lines_in(self._width)

    def _label_height_in(self, width: float) -> float:
        if self._label_widgets:
            return self._label_layout(width).height
        return float(len(self._label_lines_in(width)) * self.metrics_now().label_line)

    def label_rect(self) -> QRectF:
        """The label's block, all its lines (above the input; a subclass lays it out inline)."""
        box = self.box_rect()
        if self._label_widgets:
            lay = self._label_layout(self._width)
            return QRectF(box.left(), box.top() + lay.text_top, box.width(),
                          len(lay.lines) * float(self.metrics_now().label_line))
        return QRectF(box.left(), box.top(), box.width(), self._label_height_in(self._width))

    def _label_block(self, width: float) -> float:
        """The label's height in a field ``width`` px wide and the gap under it: nothing without a
        label."""
        if not self.has_label() and not self._label_widgets:
            return 0.0
        return self._label_height_in(width) + self.metrics_now().label_gap

    def input_rect(self) -> QRectF:
        """The input's box, or the control's (without its ink margin), in widget coordinates."""
        width = self._width         # (a question of its own when the width follows the layout)
        left, top = self.margins[3], self.margins[0] + self._label_block(width)
        if self.control is not None:
            return QRectF(left, top, *self._control_size_in(width))
        return QRectF(left, top, round(width), self.metrics_now().input_height)

    def prompt_rect(self) -> QRectF | None:
        b = self.metrics_now().prompt
        if b is None:
            return None
        width, sides = self._width, self._prompt_sides(b)
        lines = self._prompt_lines_in(width)
        left = round(PROMPT_MARGIN_LEFT_EM * b.font_px)
        if len(lines) == 1:
            w = round(sides + text_width(lines[0], b.font_px, b.font_weight))
        else:       # shrink-to-fit: all the room there is
            w = round(width) - left
        top = self.input_rect().bottom() + round(b.margin_top)
        return QRectF(self.margins[3] + left, top, w, self._prompt_height_of(b, len(lines)))

    @staticmethod
    def _prompt_height(b: PromptMetrics) -> int:
        """The height of a prompt with one line."""
        return round(b.border_width[0] + b.padding[0] + b.font_px + b.padding[2]
                     + b.border_width[2])

    def _prompt_height_of(self, b: PromptMetrics, lines: int) -> int:
        """The height of a prompt with ``lines`` lines (`line-height: 1`)."""
        return self._prompt_height(b) + round((lines - 1) * b.font_px)

    @staticmethod
    def _prompt_sides(b: PromptMetrics) -> float:
        """The prompt's padding and borders, left and right."""
        return b.border_width[3] + b.padding[3] + b.padding[1] + b.border_width[1]

    def _prompt_lines_in(self, width: float) -> list[str]:
        """The prompt's lines in a field ``width`` px wide (`white-space: normal`): the label is
        an inline-block, at most as wide as the field less its left margin. A word that does not
        fit there (a path) breaks, as with CSS `overflow-wrap: anywhere`: in a browser it would leave
        the field."""
        b = self.metrics_now().prompt
        if b is None:
            return []
        room = width - PROMPT_MARGIN_LEFT_EM * b.font_px - self._prompt_sides(b)
        return fit_lines(self.prompt_text, room, b.font_px, b.font_weight, "anywhere")

    def prompt_lines(self) -> list[str]:
        """The prompt's lines at the field's width (none without a prompt)."""
        return self._prompt_lines_in(self._width)

    def _prompt_min_width(self) -> float:
        """The narrowest field that holds one character of the prompt on each line (0 without a
        prompt, and in a subclass with the label beside the input, which shows none)."""
        b = self.metrics_now().prompt
        if b is None or not self._label_wraps:
            return 0.0
        return (PROMPT_MARGIN_LEFT_EM * b.font_px + self._prompt_sides(b)
                + min_content(self.prompt_text, b.font_px, b.font_weight, overflow_wrap="anywhere"))

    def text_rect(self) -> QRectF:
        m, r = self.metrics_now(), self.input_rect()
        bw, pad = m.input_border, m.input_padding
        return QRectF(r.left() + bw + pad[3], r.top() + bw + pad[0],
                      r.width() - 2 * bw - pad[1] - pad[3], m.input_line)

    def _place_field(self) -> None:
        self._sync_ink()
        self._place_label_widgets()
        if self.control is not None:
            r = self.input_rect()
            t, right, b, left = self._control_ink()
            self.control.setGeometry(round(r.x()) - left, round(r.y()) - t,
                                     round(r.width()) + left + right, round(r.height()) + t + b)
            return
        tr = self.text_rect()  # QLineEdit's own 2 px / 1 px inner margin compensated
        self.field.setGeometry(round(tr.left()) - 2, round(tr.top()) - 1,
                               round(tr.width()) + 4, round(tr.height()) + 2)

    def _input_width(self) -> float:
        """The input's intrinsic `size=20` box, or the control's size hint (its box)."""
        if self.control is not None:
            _, right, _, left = self._control_ink()
            return float(self.control.sizeHint().width() - left - right)
        from fomantic_qt.input import intrinsic_width
        m = self.metrics_now()
        return (m.input_border + m.input_padding[3] + intrinsic_width(m.input_px)
                + m.input_padding[1] + m.input_border)

    def natural_width(self) -> float:
        """Shrink-to-fit: the wider of the label on one line (with its `required` mark) and the
        input's own width (`width: 100%` of a shrink-to-fit field contributes that). A prompt
        wraps, also inside a long word, so an error does not widen the field."""
        floor = max(self._input_width(), self._prompt_min_width())
        if not self.has_label() and not self._label_widgets:
            return floor
        if self._label_widgets:
            return max(floor, self._label_row_width())
        m = self.metrics_now()
        return max(floor, text_width(self.label_text, m.label_px, m.label_weight)
                   + self._required_extent())

    def _label_row_width(self) -> float:
        """The label row on one line: the text, the ``"after"`` widgets and the `required` mark,
        then the ``"end"`` widgets after a space."""
        m = self.metrics_now()
        gap = text_width(" ", m.label_px, m.label_weight)
        items = self._measured_items()
        after = [i.w for i in items if i.where == "after"]
        end = [i.w for i in items if i.where == "end"]
        text = text_width(self.label_text, m.label_px, m.label_weight) if self.has_label() else 0.0
        width = text
        if after:
            width += (gap if text > 0 else 0.0) + sum(after) + gap * (len(after) - 1)
        width += self._required_extent()
        if end:
            width += gap + sum(end) + gap * (len(end) - 1)
        return width

    def min_layout_width(self) -> float:
        """The input's own width, or the widest word of the label. (The browser lets
        the input of a narrower container shrink with it; here the layout stops at a usable
        one.)"""
        # a control that wraps can be narrower than its size hint: down to its minimum
        _, right, _, left = self._control_ink()
        floor = (float(max(self.control.minimumSizeHint().width() - left - right, 0))
                 if self._control_has_hfw() else self._input_width())
        floor = max(floor, self._prompt_min_width())
        if self._label_widgets:           # the widest widget, or the widest word beside "end"
            m = self.metrics_now()
            gap = text_width(" ", m.label_px, m.label_weight)
            items = self._measured_items()
            end = [i.w for i in items if i.where == "end"]
            word = min_content(self.label_text, m.label_px, m.label_weight) \
                if self.has_label() and self._label_wraps else 0.0
            beside = gap + sum(end) + gap * (len(end) - 1) if end else 0.0
            return max([floor, word + beside] + [i.w for i in items])
        if not self._label_wraps or not self.has_label():
            return floor if self._control_has_hfw() else self.natural_width()
        m = self.metrics_now()
        return max(floor, min_content(self.label_text, m.label_px, m.label_weight))

    def relayout(self) -> None:
        self._place_field()

    def _height(self) -> float:
        pr = self.prompt_rect()
        return pr.bottom() if pr is not None else self.input_rect().bottom()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return self.follows_layout() or self._control_has_hfw()

    def _height_in(self, width: float) -> int:
        """The field's height ``width`` px wide: the label's lines depend on the width, and so
        does the height of a control that wraps (``heightForWidth``). The answer comes from
        ``width`` alone, and the control is asked for its height once: a field in a field in a
        field must not multiply the questions."""
        if not self._label_wraps:           # a subclass with the label beside the input
            height = self._height()
            if self._control_has_hfw():
                height += (self._control_size_in(width)[1]
                           - self._control_size_in(self._width)[1])
            return round(height)
        m = self.metrics_now()
        height = self._label_block(width) + (m.input_height if self.control is None
                                             else self._control_size_in(width)[1])
        if m.prompt is not None:
            height += (round(m.prompt.margin_top)
                       + self._prompt_height_of(m.prompt, len(self._prompt_lines_in(width))))
        return round(height)

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        """The height ``width`` px wide (a fixed-width field: its own height). A control whose
        height depends on its width (``hasHeightForWidth()``) is as tall as its
        ``heightForWidth`` of the width it gets."""
        if not any(self.margins):
            return self._height_in(self.box_width_in(float(width)) if self.follows_layout()
                                   else self._width)
        more = self._outer(QSize(0, 0))
        return more.height() + self._height_in(
            self.box_width_in(float(width - more.width())) if self.follows_layout()
            else self._width)

    def _box_hint(self) -> QSize:
        w = self.width_hint()
        return QSize(round(w), self._height_in(w))

    def sizeHint(self) -> QSize:
        return self._outer(self._box_hint())

    def minimumSizeHint(self) -> QSize:
        hint = self._box_hint()
        if self.follows_layout():
            hint.setWidth(math.ceil(self.min_layout_width()))
        return self._outer(hint)

    # -- painting ---------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        exposed = Exposed(event.region())
        if self.isEnabled():
            p = open_painter(self)
            self._paint(p, exposed)
            p.end()
            return
        # `.disabled.field { opacity: .45 }` composites the field's own painting as one group
        layer = QImage(self.size() * self.devicePixelRatioF(),
                       QImage.Format.Format_ARGB32_Premultiplied)
        layer.setDevicePixelRatio(self.devicePixelRatioF())
        layer.fill(Qt.GlobalColor.transparent)
        lp = open_painter(layer)
        self._paint(lp, exposed)
        lp.end()
        p = open_painter(self)
        p.setOpacity(DISABLED_OPACITY)
        p.drawImage(0, 0, layer)
        p.end()

    def _paint(self, p: QPainter, exposed: Exposed) -> None:
        s = self.style_now()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        at = self.label_rect()      # (as wide as the field: the mark is right of the text)
        if exposed.meets(QRectF(0.0, at.top(), self.width(), at.height()), s.label.font_px):
            self._paint_label(p, s)
        if self.control is None:
            paint_box(p, self.input_rect(), s.input, border=self._border.value)
        pr = self.prompt_rect()     # (the arrow is in the 1em over it; the scale is at most 1)
        if pr is None or exposed.meets(pr, s.prompt.box.font_px):
            self._paint_prompt(p, s)

    def _paint_label(self, p: QPainter, s: FieldStyle) -> None:
        lb = s.label
        if not self.isEnabled():
            p.save()                       # `.field.disabled > label`: the label and its mark, again
            p.setOpacity(LABEL_DISABLED_OPACITY)
        p.setFont(font(lb.font_px, lb.font_weight))
        p.setPen(lb.color)
        if self._label_widgets:
            lay = self._label_layout(self._width)
            y0, _, _, x0 = self.margins
            for line, r in zip(lay.lines, lay.line_rows):
                draw_text(p, QPointF(x0, y0 + lay.rows[r].top + lay.rows[r].base), line)
            if lay.mark is not None:
                mx, r = lay.mark
                p.setPen(s.required.color)
                draw_text(p, QPointF(x0 + mx, y0 + lay.rows[r].top + lay.rows[r].base
                                     + s.required.margin_top), s.required.text)
        else:
            lines, at, line_h = self.label_lines(), self.label_rect(), round(s.line_height)
            y = baseline(at.top(), line_h, lb.font_px, lb.font_weight)
            for k, line in enumerate(lines):
                draw_text(p, QPointF(at.left(), y + k * line_h), line)
            if s.required and lines:
                y += (len(lines) - 1) * line_h
                x = (at.left() + text_width(lines[-1], lb.font_px, lb.font_weight)
                     + s.required.margin_left)
                p.setPen(s.required.color)
                draw_text(p, QPointF(x, y + s.required.margin_top), s.required.text)
        if not self.isEnabled():
            p.restore()

    def _paint_prompt(self, p: QPainter, s: FieldStyle) -> None:
        pr = self.prompt_rect()
        if pr is not None:
            b = s.prompt.box
            # `transform: scale(s)` about the label's border box centre, and its opacity
            p.setOpacity(self._prompt_opacity)
            p.translate(pr.center())
            p.scale(self._prompt_scale, self._prompt_scale)
            p.translate(-pr.center())
            paint_box(p, pr, b)
            _label.paint_arrow(p, pr, s.prompt.arrow, b.background)
            ty = baseline(pr.top() + b.border_width[0] + b.padding[0], b.font_px, b.font_px,
                          b.font_weight)
            p.setFont(font(b.font_px, b.font_weight))
            p.setPen(b.color)
            for k, line in enumerate(self.prompt_lines()):
                draw_text(p, QPointF(pr.left() + b.border_width[3] + b.padding[3],
                                     ty + k * b.font_px), line)


def declared_transitions(widget: FormField) -> list[dict]:
    if widget.control is not None:      # a wrapped control declares its own timing
        from fomantic_qt import input as _input
        if isinstance(widget.control, _input.Input):
            return [{**d, "part": "input"} for d in _input.declared_transitions(widget.control)]
        return []
    out = []
    for spec, track in zip(TRANSITIONS, widget.tracks(), strict=True):
        curve = track.anim.easingCurve()
        out.append({"part": "input", "property": spec["property"],
                    "duration_ms": float(track.anim.duration()),
                    "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                    "bezier": bezier_of(curve)})
    return out
