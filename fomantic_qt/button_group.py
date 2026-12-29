# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Fomantic `.ui.buttons`: a segmented row of `.ui.button` members.

Looks: members touch (no margin), only the group's outer corners are
rounded, and the selected member carries Fomantic's `.active` style.

``attached="top"`` is `ui N top attached buttons` (button.css): the group takes the width it is
given (``display: flex; width: auto``), each member an equal share (the `two` / `three` ...
counts), and only the outer *top* corners are round, so a segment can sit right under it. The
-1 px side margins of `.ui.attached.buttons` are the placing layout's business.

``size`` ("mini" to "massive") is `ui mini buttons`: the size of each member, as for ``Button``.

Behaviour is the project's decision, not Fomantic's (whose button group is
CSS only; deviations.yaml `button-group-selection`): exactly one member is
active; a click selects it; the group is ONE tab stop; Left / Right move the
selection, wrapping at the ends like Fomantic's radio keydown; Space / Enter
activate the active member. ``clicked(index)`` fires for activations (pointer,
Space, Enter), ``activeChanged(index)`` whenever the selection moves.

Members may be keyed by a value: pass ``(value, label)`` pairs instead of labels (``value()``,
``set_value()``, ``values()``, ``valueChanged(object)``); a group of plain labels is keyed by
the index, so both APIs work on every group.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from fomantic_qt._alive import guard, holds_window
from fomantic_qt.button import Button

ATTACHED = (None, "top")
_UNSET = object()


class ButtonGroup(QWidget):
    clicked = Signal(int)
    activeChanged = Signal(int)
    valueChanged = Signal(object)

    def __init__(self, labels: list, active: int = 0, parent: QWidget | None = None, *,
                 value=_UNSET, attached: str | None = None, size: str = "medium"):
        super().__init__(parent)
        if not labels:
            raise ValueError("a button group needs at least one member")
        if attached not in ATTACHED:
            raise ValueError(f"attached must be one of {ATTACHED}, not {attached!r}")
        keyed = [isinstance(item, tuple) for item in labels]
        if any(keyed) and not all(keyed):
            raise ValueError("members are either all labels or all (value, label) pairs")
        values = [item[0] for item in labels] if all(keyed) else list(range(len(labels)))
        texts = [item[1] for item in labels] if all(keyed) else list(labels)
        if len(set(values)) != len(values):
            raise ValueError(f"member values must be unique: {values!r}")
        if value is not _UNSET:
            if value not in values:
                raise ValueError(f"unknown value {value!r}; one of {values!r}")
            active = values.index(value)
        self.attached, self.size_name = attached, size
        self._values = values
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if attached:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._members: list[Button] = []
        last = len(texts) - 1
        for i, text in enumerate(texts):
            b = Button(text, "default", self, size=size)    # `.ui.mini.buttons .button`
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if attached == "top":    # `[class*="top attached"].buttons .button:first/last-child`
                b.set_corners((i == 0, i == last, False, False))
            else:
                b.set_corners((i == 0, i == last, i == last, i == 0))
            b.clicked.connect(guard(self, self._member_clicked, i))    # (it sends three signals)
            lay.addWidget(b, 1 if attached else 0)     # `ui two buttons > .button { width: 50% }`
            self._members.append(b)
        self._active = -1
        self.set_active_index(active)

    def members(self) -> list[Button]:
        return list(self._members)

    def values(self) -> list:
        return list(self._values)

    def active_index(self) -> int:
        return self._active

    def value(self):
        return self._values[self._active]

    def set_value(self, value) -> None:
        """Select the member keyed by ``value``; an unknown value is ignored."""
        if value in self._values:
            self.set_active_index(self._values.index(value))

    def set_active_index(self, index: int) -> None:
        index = max(0, min(index, len(self._members) - 1))
        if index == self._active:
            return
        self._active = index
        for i, m in enumerate(self._members):
            m.set_active(i == index)
        self.activeChanged.emit(index)
        self.valueChanged.emit(self._values[index])

    def _member_clicked(self, index: int, *_checked) -> None:
        self.set_active_index(index)
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.clicked.emit(index)

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        key, n = event.key(), len(self._members)
        if key == Qt.Key.Key_Right:
            self.set_active_index((self._active + 1) % n)
        elif key == Qt.Key.Key_Left:
            self.set_active_index((self._active - 1) % n)
        elif key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat():
                self.clicked.emit(self._active)
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def sizeHint(self) -> QSize:  # noqa: N802
        hints = [m.sizeHint() for m in self._members]
        return QSize(sum(h.width() for h in hints), max(h.height() for h in hints))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()


__all__ = ["ButtonGroup"]
