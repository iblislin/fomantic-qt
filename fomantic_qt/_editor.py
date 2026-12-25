# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A text editor that an application stylesheet cannot restyle.

``Input``, ``Search``, the searching ``Dropdown`` and ``FormField`` host a frameless,
transparent ``QLineEdit`` (or a spin box) over the text area and paint everything else themselves.
An application stylesheet with a ``QLineEdit`` rule (a border, a background, a padding, a font
size) then draws a second box inside the first. A widget's own
stylesheet wins over the application's for every property it sets, in every state (Qt's rule:
"the widget's own style sheet is always preferred to any inherited style sheet"). So the editor
gets a stylesheet that sets every property that moves or paints its box and its text.

The colours in it are written out. ``palette(text)`` is not the editor's own palette: Qt reads it from
the application's when it polishes the editor, so from the first show on the text was painted black
and the placeholder lost its colour (#66). The sheet holds the colours with and without the focus:
a new sheet polishes the editor and lays out its window again, and a focus change must do neither.

The editor is a ``LineEditor``, or a spin box with the same ``HoldsWindow``.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QLineEdit, QWidget
from shiboken6 import isValid

from fomantic_qt._alive import FOCUS, let_go_after_event

Colours = tuple[QColor, QColor]     # the text and the placeholder


# The events in which an editor can send a signal. (Timer: a spin box steps while a key is down. Hide: it
# sends a value that it kept back.)
SENDING = FOCUS | {QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.InputMethod,
                   QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
                   QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseMove, QEvent.Type.Wheel,
                   QEvent.Type.ContextMenu, QEvent.Type.Drop, QEvent.Type.Timer, QEvent.Type.Hide}


class _Holder(QObject):
    """The event filter of ``HoldsWindow``."""

    def eventFilter(self, editor, event) -> bool:  # noqa: N802
        if event.type() in SENDING and isValid(editor):
            let_go_after_event(editor)
        return False


class HoldsWindow:
    """Mixin for an editor of Qt: its window lives until Qt has handled the event (#79).

    A slot of ``textEdited`` can drop the last reference to the window. Qt's editor goes on after its
    signal, with a deleted widget then: the process crashes (a plain ``QLineEdit`` too).

    Two kinds of event need the window for longer. A press on another widget moves the focus first, and
    Qt gives the press to that widget after the focus event of the editor. An event that the editor
    ignores goes to its parent.

    **An event filter, and no Python handler round the one of Qt.** PySide keeps the GIL while Python
    calls ``super().event(event)`` or ``super().keyPressEvent(event)``. For a copy, a paste and the
    context menu Qt can wait for the window that owns the clipboard. If a Python thread of the same
    process serves that window, both wait for each other. ``tests/test_editor_gil.py`` measures it and
    finds such a handler."""

    def __init__(self, *args):
        super().__init__(*args)
        self.installEventFilter(_Holder(self))


class LineEditor(HoldsWindow, QLineEdit):
    pass


def _colours(colours: Colours) -> str:
    text, placeholder = (c.name(QColor.NameFormat.HexArgb) for c in colours)    # (with the alpha)
    return f" color: {text}; placeholder-text-color: {placeholder};"


def editor_sheet(font: QFont, rest: Colours, focus: Colours) -> str:
    """The stylesheet that makes an editor a bare line of text in ``font``, in the colours
    ``rest``, or ``focus`` while it has the focus."""
    families = ", ".join(f'"{name}"' for name in (font.families() or [font.family()]) if name)
    size = font.pixelSize() if font.pixelSize() > 0 else round(font.pointSizeF() * 96 / 72)
    return (
        "QLineEdit, QAbstractSpinBox {"
        " border: none; border-radius: 0; background: transparent;"
        " padding: 0; margin: 0; min-width: 0; min-height: 0;"
        f" font-family: {families}; font-size: {size}px;"
        f" font-weight: {int(font.weight())}; font-style: normal;"
        f"{_colours(rest)}"
        " selection-background-color: palette(highlight);"
        " selection-color: palette(highlighted-text); }"
        f" QLineEdit:focus, QAbstractSpinBox:focus {{{_colours(focus)} }}")


def neutralise(editor: QWidget, rest: Colours, focus: Colours) -> None:
    """Give ``editor`` its own stylesheet (see the module docstring). The sheet is set again
    only when it changes, so a restyle does not repolish the editor."""
    sheet = editor_sheet(editor.font(), rest, focus)
    if editor.styleSheet() != sheet:
        editor.setStyleSheet(sheet)
