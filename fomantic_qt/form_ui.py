# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, form.css and form.js (MIT); see NOTICE.
"""Fomantic `.ui.form`: the layout of fields, the form states and the validation module.

``Form(items, width, state, rules, settings)`` stacks its items the way form.css lays out a
block-flow form: a ``Field`` (``FormField``: label, input, required mark) is a block with a
``1em`` bottom margin (none when it is the form's last child); ``Fields(count=2)`` is
``.two.fields``, a flex row with ``-0.5em`` side margins whose fields are ``100% / count`` wide
with ``0.5em`` side padding; ``Fields(inline=True)`` is ``.inline.fields``, whose ``Field(wide=8)``
items are ``8/16`` of the row, each a flex row of the label (``0.857em`` of its own size before
the input) and an input that takes the rest of the field's width less the field's ``1em`` right
padding, vertically centred; a ``MessageItem`` is a ``.ui.message`` (the existing ``Message``
widget) with ``1em 0`` margins that is displayed only while the form has its type's class and
some content; a ``Submit`` is a ``<button>`` in the anonymous line box after the last block.
Adjacent margins collapse (the larger wins); the form's last margin lies outside it.

The form states are classes: ``loading`` puts the ``rgba(255, 255, 255, .8)`` dimmer over the
whole form and a ``3em`` ring that turns once per 0.6 s, forever. The ring is form.css's
``::after`` with loader.css's ``border-color: currentColor`` and its `.loading.form` track: a ``0.2em``
border (floored by Chromium to 2 px) whose top side is the form's text colour and whose other three
are ``@loaderFillColor`` (``rgba(0, 0, 0, .1)``), so a 90 degree arc turns on a faint track; ``success`` / ``error`` / ``warning`` show the messages of that
type. ``initial`` is the class the module puts on a form it initialises and takes off at the
first validation.

Validation follows form.js: ``on`` ('submit' by default, 'blur', 'change'), ``inline`` prompts
against a message list, ``revalidate`` after the first validation (fields are then checked on
blur and, ``delay`` ms after the last keystroke, on change), ``errorFocus`` (the first invalid
field takes focus after a failed submit), Enter in an input and a click on the submit button
both submit, Escape blurs the field. A failed validation puts ``error`` on the form and on each
invalid field, lists the prompts in every error message (replacing its content) or, inline,
shows each field's prompt label (``FormField.show_prompt``: it scales in over 200 ms; a prompt
whose field turns valid scales out and leaves the layout when that ends); a passing one puts
``success`` on the form and empties the error messages. The pure rules and prompt texts are
``fomantic_qt.form_rules``.

Not ported: a prompt listing several errors of one field (it paints the first; the state keeps
all),
``success`` / ``warning`` / ``info`` fields, a plain ``.inline.field``, ``.grouped`` / ``.equal
width`` / ``.unstackable`` / sizes / ``inverted`` forms, checkbox, dropdown, textarea and
calendar fields, ``clear`` / ``reset``, ``dirty`` tracking, and the responsive rule that stacks
``.fields`` in a viewport narrower than 768 px.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import Weak, alive, guard, holds_window, let_go_after_event, while_alive
from fomantic_qt import form as _form
from fomantic_qt import loader as _loader
from fomantic_qt._box import Box, paint_box, text_width
from fomantic_qt._css import colour, ms, px
from fomantic_qt._timing import timing
from fomantic_qt._endless import Endless
from fomantic_qt.button import Button
from fomantic_qt.form_rules import Settings, Validator
from fomantic_qt.message import Message

__all__ = ["Form", "Field", "Fields", "MessageItem", "Submit", "InlineFormField", "TOKENS",
           "STATE_CLASSES", "COUNTS", "layout_blocks", "spinner_border", "rotation"]

STATE_CLASSES = ("loading", "success", "error", "warning")
CLASS_ORDER = ("initial", *STATE_CLASSES)
COUNTS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10}

# form.variables (site.variables first), resolved at the 14 px page.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "rowDistance": "14px",             # 1em
    "gutterWidth": "14px",             # 1em
    "inlineLabelDistance": "12px",     # @relativeTiny 0.85714286em of the page; a 13 px label scales it
    "inlineLabelFontSize": "13px",     # 0.92857143em
    "loaderDimmerColor": "rgba(255, 255, 255, 0.8)",
    "loaderSize": "42px",              # 3em
    "loaderLineWidth": "2.8px",        # 0.2em
    "loaderSpeed": "600ms",
}
SPIN_EASING = "linear"
ROW_COUNT_FRACTION = 16                # `.eight.wide.field` is eight sixteenths of the row


# -- the items a form is made of ----------------------------------------------------------

@dataclass(frozen=True)
class Field:
    """A `.field`: ``name`` (the input's name, the rules' identifier) and its label."""
    name: str
    label: str
    required: bool = False
    wide: int | None = None            # `eight wide`: n / 16 of an inline row
    error: bool = False                # the `error` class in the markup (no prompt label)


@dataclass(frozen=True)
class Fields:
    """A `.fields` row: ``count`` is `two fields` .. `ten fields`; ``inline`` is `inline fields`."""
    fields: tuple[Field, ...]
    count: int | None = None
    inline: bool = False


@dataclass(frozen=True)
class MessageItem:
    """A `.ui.<kind>.message`; ``kind`` is error, success or warning, shown while the form has
    that class. An error message with no content is `:empty` (hidden) until validation lists
    prompts in it."""
    kind: str
    header: str = ""
    text: str = ""
    items: tuple[str, ...] = ()

    def empty(self) -> bool:
        return not (self.header or self.text or self.items)


@dataclass(frozen=True)
class Submit:
    """The submit `<button class="ui button">`."""
    text: str = "Submit"


def spinner_border() -> float:
    """The loading ring's border: 0.2em, which Chromium floors to whole device pixels."""
    import math
    return float(max(math.floor(px(TOKENS["loaderLineWidth"]) + 1e-9), 1))


def spinner_colours() -> tuple[QColor, QColor]:
    """(the arc's colour, the track's): the form's text colour (`border-color: currentColor`)
    and the loader's fill colour on the other three sides."""
    return _loader.colours(None)


def rotation(t: float) -> float:
    """The ring's rotation in degrees at ``t`` (0..1) of one turn: `linear`."""
    return 360.0 * t


# -- fields -------------------------------------------------------------------------------

class InlineFormField(_form.FormField):
    """A `.field` in `.inline.fields`: the label and the input on one row, vertically centred.

    ``width`` is the field's content width. The label is as wide as its text, followed by
    ``0.857em`` of its own font size; the input takes the rest.
    """

    _label_wraps = False

    def label_width(self) -> float:
        m = self.metrics_now()
        return text_width(self.label_text, m.label_px, m.label_weight)

    def label_gap(self) -> float:
        return px(TOKENS["inlineLabelDistance"]) * self.metrics_now().label_px / px(TOKENS["emSize"])

    def label_rect(self) -> QRectF:
        h = self.metrics_now().label_line
        return QRectF(0.0, (self.input_rect().height() - h) / 2, self.label_width(), float(h))

    def input_rect(self) -> QRectF:
        h = self.metrics_now().input_height
        x = round(self.label_width() + self.label_gap())
        return QRectF(float(x), 0.0, float(round(self._width) - x), float(h))

    def prompt_rect(self):
        return None

    def sizeHint(self) -> QSize:
        return QSize(round(self._width), round(self.input_rect().height()))


class _FieldWatch(QObject):
    """What form.js binds on a field: blur, Enter / Escape, and the input event."""

    form = Weak()

    def __init__(self, form: "Form", name: str, edit):
        super().__init__(edit)
        self.form, self.name = form, name
        edit.installEventFilter(self)
        edit.textChanged.connect(self._changed)

    def _changed(self, _text: str) -> None:
        if self.form is not None:
            self.form._on_change(self.name)

    @while_alive
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        t = event.type()
        if self.form is None:           # it is being destroyed, and its fields after it
            return False
        if t == QEvent.Type.FocusOut:
            if (event.reason() != Qt.FocusReason.ActiveWindowFocusReason
                    and self.form._whole()):
                self.form._on_blur(self.name)
        elif t == QEvent.Type.KeyPress and not event.isAutoRepeat():
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
                    event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                let_go_after_event(self.form)
                self.form.submit()
                return True
            if event.key() == Qt.Key.Key_Escape:
                obj.clearFocus()
                return True
        return False


class _Overlay(QWidget):
    """`.ui.loading.form::before` (the dimmer) and `::after` (the ring), above every child."""

    form = Weak()

    def __init__(self, form: "Form"):
        super().__init__(form)
        self.form = form
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        event.accept()       # `pointer-events: none` on the form: nothing underneath is hit

    mouseReleaseEvent = mouseMoveEvent = mouseDoubleClickEvent = mousePressEvent

    def ring_rect(self) -> QRectF:
        d = px(TOKENS["loaderSize"])
        return QRectF(self.width() / 2 - d / 2, self.form.box_height() / 2 - d / 2, d, d)

    def turn(self) -> None:
        """The next frame: only the ring's square changes, so the fields under the rest of the
        dimmer are not painted again. (Its corners stay empty: the ring is a circle.)"""
        self.update(self.ring_rect().adjusted(-2.0, -2.0, 2.0, 2.0).toAlignedRect())

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(QRectF(0, 0, self.width(), self.form.box_height()),
                   colour(TOKENS["loaderDimmerColor"]))
        r, bw = self.ring_rect(), spinner_border()
        arc, track = spinner_colours()
        p.translate(r.center())
        p.rotate(self.form.rotation())
        p.translate(-r.center())
        paint_box(p, r, Box(background=QColor(0, 0, 0, 0), color=arc, border_width=(bw,) * 4,
                            side_colors=(arc, track, track, track), radius=r.width() / 2))
        p.end()


class _Ctx:
    """The ``form_rules.Context`` of a form: its fields' values, labels and enabled state."""

    form = Weak()

    def __init__(self, form: "Form"):
        self.form = form

    def value(self, name):
        f = self.form._fields.get(name)
        return None if f is None else f.value()

    def label(self, name):
        f = self.form._fields.get(name)
        return "" if f is None else f.label_text

    def placeholder(self, name):
        return ""

    def disabled(self, name):
        f = self.form._fields.get(name)
        return f is None or not f.field.isEnabled()


@dataclass
class _Block:
    """One laid-out top-level item: its border box and the margins it collapses with."""
    index: int
    rect: QRectF
    top: float
    bottom: float


def layout_blocks(items, heights: list[float | None], width: float,
                  row: float | None = None) -> tuple[list[_Block], float]:
    """Stack the visible blocks (``heights[i]`` is None for a hidden item) with form.css's
    margins: a field 1em below unless it is the last child, a row 1em below, a message 1em above
    unless first and 1em below unless last, a button none. Adjacent margins collapse; the last
    one is outside the form. Returns the blocks and the form's height."""
    em = px(TOKENS["rowDistance"]) if row is None else row
    n = len(items)
    blocks: list[_Block] = []
    y, pending = 0.0, None
    for i, it in enumerate(items):
        h = heights[i]
        if h is None:
            continue
        if isinstance(it, Field):
            top, bottom = 0.0, 0.0 if i == n - 1 else em
        elif isinstance(it, Fields):
            top, bottom = 0.0, em
        elif isinstance(it, MessageItem):
            top, bottom = (0.0 if i == 0 else em), (0.0 if i == n - 1 else em)
        else:
            top = bottom = 0.0
        if pending is not None:
            y += max(pending, top)
        blocks.append(_Block(i, QRectF(0.0, y, width, h), top, bottom))
        y += h
        pending = bottom
    return blocks, y


class Form(QWidget):
    """`.ui.form`; see the module docstring."""

    submitted = Signal(object)    # onSuccess(values): every field passed
    failed = Signal(object)       # onFailure(errors): some field failed
    clicked = Signal()            # a press inside the form that no child took

    def __init__(self, items, width: float = 368.0, state: str = "", rules: dict | None = None,
                 settings: Settings | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.items = tuple(items)
        self._width = float(width)
        self.validator = Validator(rules, settings)
        self.states: set[str] = set(state.split())
        bad = self.states - set(STATE_CLASSES) - {"initial"}
        if bad:
            raise ValueError(f"unknown form state(s) {sorted(bad)}")
        if rules is not None:
            self.states.add("initial")      # the module marks a form it initialises
        self._height = 0.0
        self._fields: dict[str, _form.FormField] = {}
        self._row_fields: dict[int, list[_form.FormField]] = {}
        self._msg_widgets: dict[int, Message | None] = {}
        self._msg_content: dict[int, MessageItem] = {}
        self._buttons: dict[int, Button] = {}
        self._prompts: dict[str, list[str]] = {}
        self._rects: dict = {}
        self._pending: str | None = None
        self._ctx = _Ctx(self)
        self.submits = self.failures = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(guard(self, self._revalidate_pending))
        for i, it in enumerate(self.items):
            self._build(i, it)
        self._spin = Endless(self, timing("form_ui.loading", ms(TOKENS["loaderSpeed"]), SPIN_EASING),
                             self._turn)
        self._overlay = _Overlay(self)
        self._overlay.hide()
        self._apply_states()

    def _turn(self) -> None:
        self._overlay.turn()

    # -- construction -----------------------------------------------------------------------
    def _make_field(self, f: Field, width: float, inline: bool) -> _form.FormField:
        cls = InlineFormField if inline else _form.FormField
        w = cls(f.label, required=f.required, error=f.error, width=width, parent=self)
        w.setObjectName(f"field-{f.name}")
        self._fields[f.name] = w
        _FieldWatch(self, f.name, w.field)
        w.prompt_gone.connect(guard(self, self._prompt_gone, f.name))
        return w

    def _build(self, i: int, it) -> None:
        if isinstance(it, Field):
            self._make_field(it, self._width, False)
        elif isinstance(it, Fields):
            self._row_fields[i] = [self._make_field(f, self._content_width(it, f), it.inline)
                                   for f in it.fields]
        elif isinstance(it, MessageItem):
            if it.kind not in ("error", "success", "warning"):
                raise ValueError(f"unknown message type {it.kind!r}")
            self._set_message(i, it)
        elif isinstance(it, Submit):
            b = Button(it.text, parent=self)
            b.clicked.connect(self.submit)
            b.resize(b.sizeHint())
            self._buttons[i] = b
        else:
            raise TypeError(f"not a form item: {it!r}")

    def _field_width(self, row: Fields, f: Field) -> float:
        """A field's width in its row: `.two.fields > .field` is half of the row's width (the form's
        plus the two negative gutters), `.eight.wide.field` eight sixteenths of the form's."""
        gutter = px(TOKENS["gutterWidth"])
        if row.inline:
            return self._width * (f.wide or ROW_COUNT_FRACTION) / ROW_COUNT_FRACTION
        count = row.count or len(row.fields)
        return (self._width + gutter) / count

    def _content_width(self, row: Fields, f: Field) -> float:
        """The width of a field's content box: the field less its padding (0.5em each side in a
        counted row; none left and 1em right in an inline row)."""
        return round(self._field_width(row, f) - px(TOKENS["gutterWidth"]))

    def _set_message(self, i: int, content: MessageItem) -> None:
        old = self._msg_widgets.get(i)
        if old is not None:
            old.hide()
            old.deleteLater()
        self._msg_content[i] = content
        if content.empty():
            self._msg_widgets[i] = None
            return
        m = Message(header=content.header, text=content.text, items=content.items,
                    kind=content.kind, width=self._width, parent=self)
        self._msg_widgets[i] = m

    # -- state ------------------------------------------------------------------------------
    def classes(self) -> str:
        """The form's state classes, as the observable reads them from the DOM."""
        return " ".join(c for c in CLASS_ORDER if c in self.states)

    def has_state(self, name: str) -> bool:
        return name in self.states

    def set_state(self, name: str, on: bool = True) -> None:
        if on:
            self.states.add(name)
        else:
            self.states.discard(name)
        self._apply_states()

    def state(self) -> str:
        """'prompts' while an inline prompt is shown, 'focus' while an input has focus, else
        'default' (the capture states)."""
        if any(f.prompt_text is not None and f.error for f in self._fields.values()):
            return "prompts"
        return "focus" if any(f.field.hasFocus() for f in self._fields.values()) else "default"

    def _apply_states(self) -> None:
        loading = "loading" in self.states
        if loading and self._spin.state() == QVariantAnimation.State.Stopped:
            self._spin.start()
        elif not loading:
            self._spin.stop()
        self._overlay.setVisible(loading)
        self.relayout()

    def showEvent(self, event) -> None:  # noqa: N802
        self._spin.off_screen(False)
        super().showEvent(event)

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        self._spin.off_screen(True)
        super().hideEvent(event)

    def rotation(self) -> float:
        return rotation(float(self._spin.currentValue() or 0.0))

    def spinner_animation(self) -> QVariantAnimation:
        return self._spin

    def animations(self) -> list:
        return ([t.anim for f in self._fields.values() for t in f.tracks()]
                + [f.prompt_animation() for f in self._fields.values()] + [self._spin])

    def message_visible(self, i: int) -> bool:
        it = self._msg_content[i]
        return it.kind in self.states and self._msg_widgets.get(i) is not None

    # -- layout -----------------------------------------------------------------------------
    def box_height(self) -> float:
        return self._height

    def _row_height(self, i: int, row: Fields) -> float:
        return float(max(f.sizeHint().height() for f in self._row_fields[i]))

    def relayout(self) -> None:
        heights: list[float | None] = []
        for i, it in enumerate(self.items):
            if isinstance(it, Field):
                heights.append(float(self._fields[it.name].sizeHint().height()))
            elif isinstance(it, Fields):
                heights.append(self._row_height(i, it))
            elif isinstance(it, MessageItem):
                m = self._msg_widgets.get(i)
                heights.append(None if not self.message_visible(i) else m.layout().height)
            else:
                heights.append(float(self._buttons[i].sizeHint().height()))
        blocks, total = layout_blocks(self.items, heights, self._width)
        self._height = total
        self.setFixedSize(round(self._width), round(total))
        gutter = px(TOKENS["gutterWidth"])
        self._rects = {"rows": {}, "fields": {}, "messages": {}, "button": None}
        for b in blocks:
            it = self.items[b.index]
            if isinstance(it, Field):
                w = self._fields[it.name]
                w.setGeometry(0, round(b.rect.y()), round(self._width), round(b.rect.height()))
                self._rects["fields"][it.name] = QRectF(b.rect)
            elif isinstance(it, Fields):
                self._place_row(b, it)
            elif isinstance(it, MessageItem):
                m = self._msg_widgets[b.index]
                m.move(0, round(b.rect.y()))
                self._rects["messages"][it.kind] = (
                    QRectF(0.0, b.rect.y(), self._width, b.rect.height()), b.top, b.bottom)
            else:
                btn = self._buttons[b.index]
                btn.move(0, round(b.rect.y()))
                self._rects["button"] = QRectF(0.0, b.rect.y(), btn.width(), btn.height())
        shown = {b.index for b in blocks}
        for i in range(len(self.items)):
            for w in self._widgets_of(i):
                w.setVisible(i in shown)
        self._overlay.setGeometry(0, 0, round(self._width), round(total))
        self._overlay.raise_()
        self.update()

    def _widgets_of(self, i: int) -> list[QWidget]:
        it = self.items[i]
        if isinstance(it, Field):
            return [self._fields[it.name]]
        if isinstance(it, Fields):
            return list(self._row_fields[i])
        if isinstance(it, MessageItem):
            m = self._msg_widgets.get(i)
            return [] if m is None else [m]
        return [self._buttons[i]]

    def _place_row(self, b: _Block, row: Fields) -> None:
        gutter = px(TOKENS["gutterWidth"])
        left = 0.0 if row.inline else -gutter / 2
        width = self._width if row.inline else self._width + gutter
        self._rects["rows"][b.index] = QRectF(left, b.rect.y(), width, b.rect.height())
        x = left
        for f, w in zip(row.fields, self._row_fields[b.index], strict=True):
            fw = self._field_width(row, f)
            h = w.sizeHint().height()
            if row.inline:
                top = b.rect.y() + (b.rect.height() - h) / 2     # `align-items: center`
                box = QRectF(x, top, fw, h)
                cx = x
            else:
                box = QRectF(x, b.rect.y(), fw, b.rect.height())
                cx = x + gutter / 2
            w.setGeometry(round(cx), round(box.y()), round(self._content_width(row, f)),
                          round(box.height() if not row.inline else h))
            self._rects["fields"][f.name] = box
            x += fw

    def layout_info(self) -> dict:
        """Border boxes in form coordinates: ``fields`` (name -> the `.field`'s box), ``rows``
        (item index -> the `.fields` row's box), ``messages`` (kind -> (box, margin-top,
        margin-bottom)) and ``button``."""
        return self._rects

    def gutter(self) -> float:
        return px(TOKENS["gutterWidth"])

    def row_distance(self) -> float:
        return px(TOKENS["rowDistance"])

    def field_css(self, name: str) -> dict[str, float]:
        """form.css's margin-bottom and side paddings of the `.field` named ``name``."""
        n = len(self.items)
        for i, it in enumerate(self.items):
            if isinstance(it, Field) and it.name == name:
                return {"marginBottom": 0.0 if i == n - 1 else self.row_distance(),
                        "paddingLeft": 0.0, "paddingRight": 0.0}
            if isinstance(it, Fields) and any(f.name == name for f in it.fields):
                if it.inline:       # `.inline.fields .field { padding: 0 1em 0 0 }`
                    return {"marginBottom": 0.0, "paddingLeft": 0.0,
                            "paddingRight": self.gutter()}
                return {"marginBottom": 0.0, "paddingLeft": self.gutter() / 2,
                        "paddingRight": self.gutter() / 2}
        raise KeyError(name)

    def label_margin(self, name: str) -> float:
        """A label's margin-bottom: 4 px above its input, none beside it (`.inline.fields`)."""
        return 0.0 if isinstance(self._fields[name], InlineFormField) else _form.resolve(
        ).label_gap

    def field_widgets(self) -> list[_form.FormField]:
        """The fields in document order."""
        out = []
        for i, it in enumerate(self.items):
            if isinstance(it, Field):
                out.append(self._fields[it.name])
            elif isinstance(it, Fields):
                out += self._row_fields[i]
        return out

    def field_names(self) -> list[str]:
        return [n for n in (w.objectName().removeprefix("field-") for w in self.field_widgets())]

    def field(self, name: str) -> _form.FormField:
        return self._fields[name]

    def button(self) -> Button | None:
        return next(iter(self._buttons.values()), None)

    def message_widget(self, kind: str) -> Message | None:
        for i, it in enumerate(self.items):
            if isinstance(it, MessageItem) and it.kind == kind and self.message_visible(i):
                return self._msg_widgets[i]
        return None

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(round(self._width), round(self._height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # -- values -----------------------------------------------------------------------------
    def values(self) -> dict[str, str]:
        return {n: w.value() for n, w in self._fields.items()}

    def set_value(self, name: str, text: str) -> None:
        self._fields[name].field.setText(text)

    def error_fields(self) -> list[str]:
        """Names of the fields carrying the `error` class, in document order."""
        return [n for n in self.field_names() if self._fields[n].error]

    def prompts(self, name: str) -> list[str]:
        return list(self._prompts.get(name, []))

    def prompt_texts(self) -> str:
        """The inline prompts, ``name:text`` joined by ``|`` (a field's several by ``;``)."""
        return "|".join(f"{n}:{';'.join(self._prompts[n])}" for n in self.field_names()
                        if self._prompts.get(n))

    def message_texts(self) -> str:
        """The shown messages, ``kind:body`` joined by ``|`` (a list's items by ``;``, else the
        header, else the text)."""
        out = []
        for i, it in enumerate(self.items):
            if isinstance(it, MessageItem) and self.message_visible(i):
                c = self._msg_content[i]
                body = ";".join(c.items) if c.items else (c.header or c.text)
                out.append(f"{c.kind}:{body}")
        return "|".join(out)

    def focus_name(self) -> str | None:
        for n, w in self._fields.items():
            if w.field.hasFocus():
                return n
        b = self.button()
        return "button" if b is not None and b.hasFocus() else None

    # -- validation (form.js `validate`) ----------------------------------------------------
    def submit(self) -> None:
        """What Enter in an input and a click on the submit button do."""
        self._validate_form(False)

    def _validate_field(self, name: str, errors: list[str] | None = None,
                        tracker: dict | None = None) -> bool:
        """``validate.field`` with ``showErrors``: set or clear the field's error class and (inline)
        its prompt. Appends the prompts to ``errors`` (``formErrors``)."""
        valid, found = self.validator.check_field(name, self._ctx, tracker)
        field = self._fields[name]
        inline = self.validator.settings.inline
        if valid:
            if inline:
                field.hide_prompt()      # a visible prompt scales out first
                if field.prompt_text is None:
                    self._prompts.pop(name, None)
            else:
                field.set_error(False)
            return True
        if errors is not None:
            errors.extend(found)
        if found and inline:
            self._show_prompt(name, found)
        else:
            field.set_error(True)
        return False

    def _validate_form(self, ignore_callbacks: bool) -> None:
        s = self.validator.settings
        self.states.discard("initial")
        errors: list[str] = []
        tracker: dict[str, list[str]] = {}
        valid = True
        for name in self.field_names():
            if not self._validate_field(name, errors, tracker):
                valid = False
        if valid:
            self.states.discard("error")
            self.states.add("success")
            if not s.inline:
                self._clear_error_messages()
            self._apply_states()
            if not ignore_callbacks:
                self.submits += 1
                self.submitted.emit(self.values())
            return
        self.states.discard("success")
        self.states.add("error")
        if not s.inline and errors:
            self._list_errors(errors)
        self._apply_states()
        if s.error_focus and not ignore_callbacks:
            self._focus_first_error()
        if not ignore_callbacks:
            self.failures += 1
            self.failed.emit(errors)

    def _focus_first_error(self) -> None:
        """``errorFocus``: the first `.field.error` takes focus."""
        first = next((n for n in self.field_names() if self._fields[n].error), None)
        if first is not None:
            self._fields[first].field.setFocus(Qt.FocusReason.OtherFocusReason)

    def _show_prompt(self, name: str, found: list[str]) -> None:
        """Inline: the field's prompt label (several errors: it paints the first)."""
        self._prompts[name] = list(found)
        self._fields[name].show_prompt(found[0])

    def _prompt_gone(self, name: str) -> None:
        """A prompt finished scaling out and was removed from its field."""
        self._prompts.pop(name, None)
        self.relayout()

    def _error_message_indexes(self) -> list[int]:
        return [i for i, it in enumerate(self.items)
                if isinstance(it, MessageItem) and it.kind == "error"]

    def _clear_error_messages(self) -> None:
        for i in self._error_message_indexes():
            self._set_message(i, MessageItem("error"))

    def _list_errors(self, errors: list[str]) -> None:
        """``add.errors``: every `.error.message` takes the prompts as its only content."""
        for i in self._error_message_indexes():
            self._set_message(i, MessageItem("error", items=tuple(errors)))

    # -- events -----------------------------------------------------------------------------
    def _revalidates(self) -> bool:
        """``!$module.hasClass('initial') && settings.revalidate``."""
        return "initial" not in self.states and self.validator.settings.revalidate

    def _checks_on_input(self) -> bool:
        return self.validator.settings.on == "change" or self._revalidates()

    def _whole(self) -> bool:
        """Whether the form and its fields are alive. A form that is destroyed deletes its fields
        one by one, and the focused one still reports its blur."""
        return alive(self) and all(alive(f) for f in self._fields.values())

    def _on_blur(self, name: str) -> None:
        s = self.validator.settings
        if s.on == "blur" or self._revalidates():
            self._validate_field(name)
            if not s.inline:
                self._validate_form(True)
            else:
                self._apply_states()

    def _on_change(self, name: str) -> None:
        if self._checks_on_input():
            self._pending = name
            self._timer.start(self.validator.settings.delay)   # clearTimeout + setTimeout

    def _revalidate_pending(self) -> None:
        name, self._pending = self._pending, None
        if name is None:
            return
        self._validate_field(name)
        if not self.validator.settings.inline:
            self._validate_form(True)
        else:
            self._apply_states()
