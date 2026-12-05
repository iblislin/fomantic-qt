# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Fomantic `.ui.buttons`: a segmented row of `.ui.button` members.

Looks: members touch (no margin), only the group's outer corners are
rounded, and the selected member carries Fomantic's `.active` style.

Behaviour is the project's decision, not Fomantic's (whose button group is
CSS only; deviations.yaml `button-group-selection`): exactly one member is
active; a click selects it; the group is ONE tab stop; Left / Right move the
selection, wrapping at the ends like Fomantic's radio keydown; Space / Enter
activate the active member. ``clicked(index)`` fires for activations (pointer,
Space, Enter), ``activeChanged(index)`` whenever the selection moves.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from fomantic_qt.button import Button


class ButtonGroup(QWidget):
    clicked = Signal(int)
    activeChanged = Signal(int)

    def __init__(self, labels: list[str], active: int = 0, parent: QWidget | None = None):
        super().__init__(parent)
        if not labels:
            raise ValueError("a button group needs at least one member")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._members: list[Button] = []
        last = len(labels) - 1
        for i, text in enumerate(labels):
            b = Button(text, "default", self)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.set_corners((i == 0, i == last, i == last, i == 0))
            b.clicked.connect(lambda *_, i=i: self._member_clicked(i))
            lay.addWidget(b)
            self._members.append(b)
        self._active = -1
        self.set_active_index(active)

    def members(self) -> list[Button]:
        return list(self._members)

    def active_index(self) -> int:
        return self._active

    def set_active_index(self, index: int) -> None:
        index = max(0, min(index, len(self._members) - 1))
        if index == self._active:
            return
        self._active = index
        for i, m in enumerate(self._members):
            m.set_active(i == index)
        self.activeChanged.emit(index)

    def _member_clicked(self, index: int) -> None:
        self.set_active_index(index)
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.clicked.emit(index)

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
