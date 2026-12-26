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
(#66). The sheet holds the text's colour with and without the focus: a new sheet polishes the editor and
lays out its window again, and a focus change must do neither. The placeholder is clear in it, because
``LineEditor`` paints that text itself.

The editor is a ``LineEditor``, or a spin box with the same ``HoldsWindow``.
"""

from __future__ import annotations

import unicodedata

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPalette
from PySide6.QtWidgets import QLineEdit, QStyle, QWidget
from shiboken6 import isValid

from fomantic_qt._alive import FOCUS, let_go_after_event
from fomantic_qt._painting import open_painter, paints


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


MARGIN_X, MARGIN_Y = 2, 1           # QLineEditPrivate::horizontalMargin and ::verticalMargin
FAR = 1 << 20                       # an x to the right of any text
GROUPS = (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive, QPalette.ColorGroup.Disabled)
PLACEHOLDER = QPalette.ColorRole.PlaceholderText


def _right_to_left(text: str) -> bool:
    """``QString::isRightToLeft``: the direction of the first letter that has one."""
    kinds = map(unicodedata.bidirectional, text)
    return next((kind for kind in kinds if kind in ("L", "R", "AL")), "L") != "L"


class LineEditor(HoldsWindow, QLineEdit):
    """A ``QLineEdit`` with one baseline for the typed text and the placeholder, whatever the font: that
    of the editor's own font, as in the browser (#96).

    ``QLineEdit::paintEvent`` centres a line as high as the highest font in the text. A glyph of a fallback
    font (Chinese after a Latin font) makes the line higher. The typed text then moves up by half of the
    difference: Qt corrects its ascent, but not the top of the line. The placeholder moves down: Qt does not
    correct its ascent. So two things are different here:

    - The line is at the top (``AlignTop``), and a margin puts the top where Qt centres a line of the own
      font. Text, cursor, selection and the text of an input method then keep their place. Qt rounds the
      ascent of the line, so text with a fallback glyph can be off by the rounding: less than 1 px.
    - Qt has no way to move the placeholder alone. It is clear in Qt's palette, and painted here.
      ``palette()`` and ``setPalette()`` have the real colour."""

    def __init__(self, *args):
        super().__init__(*args)
        self._hint_colours: dict[QPalette.ColorGroup, QColor] = {}
        self.setPalette(super().palette())
        self.setAlignment(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignTop)

    def palette(self) -> QPalette:
        pal = QPalette(super().palette())
        for group, colour in self._hint_colours.items():
            pal.setColor(group, PLACEHOLDER, colour)
        return pal

    def setPalette(self, palette: QPalette) -> None:  # noqa: N802
        colours = {group: palette.color(group, PLACEHOLDER) for group in GROUPS}
        clear = QPalette(palette)
        for group in GROUPS:
            clear.setColor(group, PLACEHOLDER, QColor(0, 0, 0, 0))
        super().setPalette(clear)
        if colours != self._hint_colours:       # (Qt sees no change and does not paint)
            self._hint_colours = colours
            self.update()

    def _hold_baseline(self) -> None:
        """Put the line where Qt centres one of the own font. Done before each paint, because the
        application, a spin box or a new font can change what it depends on. It is rarely a change: a
        new margin asks the parent for a new layout, and at Fomantic's own sizes the margin is 0."""
        alignment, vertical = self.alignment(), Qt.AlignmentFlag.AlignVertical_Mask
        if alignment & vertical != Qt.AlignmentFlag.AlignTop:
            self.setAlignment(alignment & ~vertical | Qt.AlignmentFlag.AlignTop)
        text, own = self.textMargins(), self.contentsMargins()
        free = (self.height() - own.bottom() - text.top() - text.bottom()
                - self.fontMetrics().height())
        top = int((free + 1) / 2) - MARGIN_Y        # (as C++ divides: towards 0)
        if own.top() != top:
            self.setContentsMargins(own.left(), top, own.right(), own.bottom())

    def _shows_placeholder(self) -> bool:
        """``QLineEditPrivate::shouldShowPlaceholderText``. The text of an input method has no getter: it
        is there when an editor without a text has a position after the first one."""
        return (bool(self.placeholderText()) and not self.text()
                and self.cursorPositionAt(QPoint(FAR, 0)) == 0
                and not (self.alignment() & Qt.AlignmentFlag.AlignHCenter and self.hasFocus()))

    def _paint_placeholder(self) -> None:
        box = self.contentsRect().marginsRemoved(self.textMargins())
        room = box.width() - 2 * MARGIN_X
        text = self.fontMetrics().elidedText(self.placeholderText(), Qt.TextElideMode.ElideRight, room)
        direction = (Qt.LayoutDirection.RightToLeft if _right_to_left(self.placeholderText())
                     else Qt.LayoutDirection.LeftToRight)
        side = QStyle.visualAlignment(direction, self.alignment())
        metrics = QFontMetricsF(self.font())
        x = float(box.x() + MARGIN_X)
        if side & Qt.AlignmentFlag.AlignRight:
            x += room - metrics.horizontalAdvance(text)
        elif side & Qt.AlignmentFlag.AlignHCenter:
            x += (room - metrics.horizontalAdvance(text)) / 2
        p = open_painter(self)
        p.setClipRect(box)
        p.setLayoutDirection(direction)
        p.setPen(self.palette().placeholderText().color())
        p.drawText(QPointF(x, box.y() + MARGIN_Y + metrics.ascent()), text)
        p.end()

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        self._hold_baseline()
        if self._shows_placeholder():
            self._paint_placeholder()           # (below the cursor)
        super().paintEvent(event)


def _colour(text: QColor) -> str:
    return f" color: {text.name(QColor.NameFormat.HexArgb)};"       # (with the alpha)


def editor_sheet(font: QFont, rest: QColor, focus: QColor) -> str:
    """The stylesheet that makes an editor a bare line of text in ``font``, in the colour
    ``rest``, or ``focus`` while it has the focus."""
    families = ", ".join(f'"{name}"' for name in (font.families() or [font.family()]) if name)
    size = font.pixelSize() if font.pixelSize() > 0 else round(font.pointSizeF() * 96 / 72)
    return (
        "QLineEdit, QAbstractSpinBox {"
        " border: none; border-radius: 0; background: transparent;"
        " padding: 0; margin: 0; min-width: 0; min-height: 0;"
        f" font-family: {families}; font-size: {size}px;"
        f" font-weight: {int(font.weight())}; font-style: normal;"
        f"{_colour(rest)} placeholder-text-color: transparent;"
        " selection-background-color: palette(highlight);"
        " selection-color: palette(highlighted-text); }"
        f" QLineEdit:focus, QAbstractSpinBox:focus {{{_colour(focus)} }}")


def neutralise(editor: QWidget, rest: QColor, focus: QColor) -> None:
    """Give ``editor`` its own stylesheet (see the module docstring). The sheet is set again
    only when it changes, so a restyle does not repolish the editor."""
    sheet = editor_sheet(editor.font(), rest, focus)
    if editor.styleSheet() != sheet:
        editor.setStyleSheet(sheet)
