# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.input` holding an `<input type="number">`: the input box of
``fomantic_qt.input`` over a ``QSpinBox`` (whole numbers) or a
``QDoubleSpinBox`` (``decimals`` > 0).

Fomantic styles a number input exactly as a text input (input.less has no rule
for ``type=number``); only the editor differs. The spin box keeps what an
`<input type=number>` does by keyboard and wheel: Up / Down step the value by
``step`` (Page Up / Page Down by ten steps), typing accepts only digits within
the range, and the wheel steps the value only while the input has keyboard
focus; otherwise the wheel event goes on to the parent, so scrolling a long form
never edits a value. The box, its label (``unit`` is a `right labeled` input's
label) and its icon are ``Input``'s.
"""

from __future__ import annotations

from decimal import Decimal

from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QAbstractSpinBox, QDoubleSpinBox, QSpinBox, QWidget

from fomantic_qt._alive import holds_window
from fomantic_qt._editor import HoldsWindow, LineEditor
from fomantic_qt.input import Input, InputStyle

__all__ = ["NumberInput", "SPIN_BUTTON"]

# Chromium's `::-webkit-inner-spin-button` on Linux, measured in its screenshot of a number
# input (shown while the input is hovered or focused, `opacity: 0` otherwise, but its 15 px
# are always laid out): a 15 x 16 px box, two arrows of four rows each, painted pixel-exact.
SPIN_BUTTON = {
    "width": 15, "height": 16,
    "background": "#fcfcfc", "arrow": "#8b8b8b",
    "up_rows": (2, 3, 4, 5), "down_rows": (10, 11, 12, 13),   # first row of each, from the top
    "arrow_widths": (2, 4, 6, 8),                             # the up arrow's rows, top down
}


def length_of_number(x: float) -> int:
    """Blink's ``LengthOfNumber``: the characters of the number's decimal text."""
    return len(format(Decimal(str(x)).normalize(), "f"))


class _WheelWhenFocused:
    """Mixin: ignore the wheel while unfocused, so it scrolls the page instead."""

    def wheelEvent(self, event) -> None:  # noqa: N802
        if not self.hasFocus():
            event.ignore()      # propagates to the parent (the scroll area)
            return
        super().wheelEvent(event)


class _IntEditor(HoldsWindow, _WheelWhenFocused, QSpinBox):
    pass


class _DoubleEditor(HoldsWindow, _WheelWhenFocused, QDoubleSpinBox):
    pass


class NumberInput(Input):
    """`.ui.input` with `<input type="number" min max step value>`.

    ``decimals`` 0 gives an integer input, more a decimal one with that many places
    (``value()`` is an ``int`` or a ``float``). ``unit`` is shorthand for a right
    label (``label=unit, label_side="right"``); the other keywords are ``Input``'s.
    ``valueChanged(object)`` fires on every change of the value, typed or stepped.
    """

    valueChanged = Signal(object)

    def __init__(self, minimum: float = 0, maximum: float = 100, step: float = 1,
                 value: float | None = None, decimals: int = 0, *, unit: str | None = None,
                 error: bool = False, disabled: bool = False, parent: QWidget | None = None,
                 **input_kwargs):
        if unit is not None:
            input_kwargs.setdefault("label", unit)
            input_kwargs.setdefault("label_side", "right")
        self._number = (minimum, maximum, step, decimals)
        super().__init__(error=error, disabled=disabled, parent=parent, **input_kwargs)
        self.field.valueChanged.connect(self.valueChanged.emit)
        if value is not None:
            self.field.setValue(value if decimals else int(value))

    def _make_editor(self) -> QWidget:
        minimum, maximum, step, decimals = self._number
        if decimals:
            editor = _DoubleEditor(self)
            editor.setDecimals(decimals)
        else:
            editor = _IntEditor(self)
        line = LineEditor(editor)                   # (the one of Qt does not hold the window)
        line.setObjectName(editor.lineEdit().objectName())      # (stylesheets see it as the inner one)
        editor.setLineEdit(line)
        editor.setRange(minimum, maximum)
        editor.setSingleStep(step)
        editor.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        editor.setFrame(False)
        editor.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        return editor

    def _focus_sources(self) -> list[QWidget]:
        # focus lands on the spin box's inner line edit, not on the spin box
        return [self.field, self.field.lineEdit()]

    # -- the browser's number input ---------------------------------------
    def _size_chars(self) -> int:
        """`NumberInputType::SizeShouldIncludeDecoration`: with a finite min and max the width
        counts the characters of the longest of min, max and step instead of `size=20`."""
        minimum, maximum, step, _ = self._number
        return max(length_of_number(minimum), length_of_number(maximum), length_of_number(step))

    def _decoration_width(self) -> float:
        return float(SPIN_BUTTON["width"])

    def spin_rect(self) -> QRectF:
        """The spin button's box: the text area's right 15 px, 16 px tall from its top."""
        fr = self.field_rect()
        s = self._geometry_style()
        f = s.field
        right = fr.right() - f.border_width[1] - f.padding[1]
        top = fr.top() + f.border_width[0] + f.padding[0]
        return QRectF(right - SPIN_BUTTON["width"], int(top + 0.5), SPIN_BUTTON["width"],
                      SPIN_BUTTON["height"])

    def spin_visible(self) -> bool:
        """Chromium shows the buttons of an enabled input while it is hovered or focused."""
        return self.isEnabled() and (self.underMouse() or self.field.hasFocus())

    def _paint_decoration(self, p: QPainter, style: InputStyle) -> None:
        if not self.spin_visible():
            return
        r = self.spin_rect()
        x0, y0 = int(r.left() + 0.5), int(r.top() + 0.5)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.fillRect(QRectF(x0, y0, r.width(), r.height()), QColor(SPIN_BUTTON["background"]))
        arrow = QColor(SPIN_BUTTON["arrow"])
        widths = SPIN_BUTTON["arrow_widths"]
        for i, w in enumerate(widths):           # up: narrow tip on top
            p.fillRect(QRectF(x0 + 7 - w // 2, y0 + SPIN_BUTTON["up_rows"][i], w, 1), arrow)
        for i, w in enumerate(reversed(widths)):  # down: wide edge on top
            p.fillRect(QRectF(x0 + 7 - w // 2, y0 + SPIN_BUTTON["down_rows"][i], w, 1), arrow)
        p.restore()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self.update()

    @holds_window
    def mousePressEvent(self, event) -> None:  # noqa: N802
        # a press on the spin button focuses the input and steps the value: up in the top
        # half, down in the bottom one
        r = self.spin_rect()
        if self.spin_visible() and r.contains(event.position()):
            self.field.setFocus(Qt.FocusReason.MouseFocusReason)
            if event.position().y() < r.center().y():
                self.field.stepUp()
            else:
                self.field.stepDown()
            event.accept()
            return
        super().mousePressEvent(event)

    # -- value ------------------------------------------------------------
    def value(self):
        return self.field.value()

    def setValue(self, value) -> None:  # noqa: N802
        self.field.setValue(value)

    def minimum(self):
        return self.field.minimum()

    def maximum(self):
        return self.field.maximum()

    def step(self):
        return self.field.singleStep()

    def set_range(self, minimum, maximum) -> None:
        self.field.setRange(minimum, maximum)

    def text(self) -> str:
        """The text in the box (what `input.value` holds)."""
        return self.field.cleanText()
