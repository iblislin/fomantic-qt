# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""What a screen reader gets from a component that Qt does not know.

Qt has a ready answer for its own widgets only. For another widget the role is ``Client``, which has no
meaning, and a button that is not a ``QCheckBox`` has no "mixed" state. A component that needs more has the
method ``accessible_interface()`` and calls ``answer_screen_readers()`` in its constructor.

PySide gives one way for this that is safe, a factory: ``QAccessible.registerAccessibleInterface`` crashes,
because Python and Qt then both own the interface (measured, PySide 6.12.1). The factory is for all objects
of the process, so it answers None for the others, and Qt goes on with its own. Qt asks only while a screen
reader or another program that uses accessibility is there.

PySide keeps the Python half of each interface until the application object goes: about 200 bytes for each
widget that a screen reader asked for (measured). Then it lets go of them, and that deletes the C++ halves,
which Qt has in its cache still when accessibility was active before the factory. The program crashed at its
end. So ``_made`` keeps them too, and Qt deletes the C++ halves, as it does when a widget goes."""

from __future__ import annotations

from PySide6.QtGui import QAccessible, QAccessibleActionInterface, QKeySequence
from PySide6.QtWidgets import QAccessibleWidget, QWidget

from fomantic_qt._alive import alive, let_go_after_event

_installed = False
_made: list = []        # (see above)


def answer_screen_readers() -> None:
    global _installed
    if not _installed:
        _installed = True
        QAccessible.installFactory(_factory)


def _factory(_class_name: str, obj):
    if not isinstance(obj, QWidget) or not alive(obj):
        return None
    make = getattr(obj, "accessible_interface", None)
    if make is None:
        return None
    _made.append(made := make())
    return made


class HeadingInterface(QAccessibleWidget):
    """A heading: the name is ``text()`` and the description ``sub_text``, until the program gives others."""

    def __init__(self, header):
        super().__init__(header, QAccessible.Role.Heading)

    def text(self, kind) -> str:
        header = self.object()
        if header is not None:
            if kind == QAccessible.Text.Name:
                return header.accessibleName() or header.text()
            if kind == QAccessible.Text.Description and not header.accessibleDescription():
                sub = header.sub_text       # (a value in ``Header``, a method in ``IconHeader``)
                return (sub() if callable(sub) else sub) or super().text(kind)
        return super().text(kind)


class TextInterface(QAccessibleWidget):
    """A widget that paints a text: the name is ``read(widget)``, until the program gives another."""

    def __init__(self, widget, read):
        super().__init__(widget, QAccessible.Role.StaticText)
        self._read = read       # (a function that does not keep the widget)

    def text(self, kind) -> str:
        widget = self.object()
        if widget is not None and kind == QAccessible.Text.Name:
            return widget.accessibleName() or self._read(widget)
        return super().text(kind)


class LinkInterface(QAccessibleWidget):
    """A link: the role Link, the text of the link as the name, and the action press."""

    def __init__(self, anchor):
        super().__init__(anchor, QAccessible.Role.Link)

    def text(self, kind) -> str:
        anchor = self.object()
        if anchor is not None and kind == QAccessible.Text.Name:
            return anchor.accessibleName() or anchor.link_name()
        return super().text(kind)

    def actionNames(self) -> list[str]:  # noqa: N802
        press = [QAccessibleActionInterface.pressAction()] if self.object().isEnabled() else []
        return press + super().actionNames()

    def doAction(self, name: str) -> None:  # noqa: N802
        anchor = self.object()
        if name != QAccessibleActionInterface.pressAction():
            super().doAction(name)
        elif anchor.isEnabled():
            let_go_after_event(anchor)
            anchor.activate()


class CheckInterface(QAccessibleWidget):
    """A ``QAbstractButton`` with a ``checkState()``, as Qt answers for a ``QCheckBox``."""

    def __init__(self, button):
        super().__init__(button, QAccessible.Role.CheckBox)

    def state(self):
        state, button = super().state(), self.object()
        if button is not None:
            value = button.checkState()
            state.checkable = True
            state.checked = value != value.Unchecked        # (for the dash too: Windows reads both)
            state.checkStateMixed = value == value.PartiallyChecked
            state.pressed = button.isDown()
        return state

    def text(self, kind) -> str:
        button = self.object()
        if button is not None:
            if kind == QAccessible.Text.Name:
                return button.accessibleName() or button.text()
            if kind == QAccessible.Text.Accelerator:
                return button.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
        return super().text(kind)

    def actionNames(self) -> list[str]:  # noqa: N802
        actions = QAccessibleActionInterface
        own = [actions.toggleAction(), actions.pressAction()] if self.object().isEnabled() else []
        return own + super().actionNames()

    def doAction(self, name: str) -> None:  # noqa: N802
        button = self.object()
        actions = QAccessibleActionInterface
        if name not in (actions.toggleAction(), actions.pressAction()):
            super().doAction(name)
        elif button.isEnabled():
            let_go_after_event(button)
            button.toggle() if name == actions.toggleAction() else button.animateClick()
