# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A text editor that an application stylesheet cannot restyle.

``Input`` hosts a frameless, transparent ``QLineEdit`` (or a spin box) over the text area and
paints everything else itself. An application stylesheet with a ``QLineEdit`` rule (a border, a
background, a padding, a font size) then draws a second box inside the first. A widget's own
stylesheet wins over the application's for every property it sets, in every state (Qt's rule:
"the widget's own style sheet is always preferred to any inherited style sheet"). So the editor
gets a stylesheet that sets every property that moves or paints its box and its text.
"""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QWidget



def editor_sheet(font: QFont) -> str:
    """The stylesheet that makes an editor a bare line of text in ``font``. The colours are the
    editor's own palette (the ``palette()`` function of a stylesheet), so a change of the palette
    reaches the text at once and keeps its alpha."""
    families = ", ".join(f'"{name}"' for name in (font.families() or [font.family()]) if name)
    size = font.pixelSize() if font.pixelSize() > 0 else round(font.pointSizeF() * 96 / 72)
    return (
        "QLineEdit, QAbstractSpinBox {"
        " border: none; border-radius: 0; background: transparent;"
        " padding: 0; margin: 0; min-width: 0; min-height: 0;"
        f" font-family: {families}; font-size: {size}px;"
        f" font-weight: {int(font.weight())}; font-style: normal;"
        " color: palette(text); placeholder-text-color: palette(placeholder-text);"
        " selection-background-color: palette(highlight);"
        " selection-color: palette(highlighted-text); }")


def neutralise(editor: QWidget) -> None:
    """Give ``editor`` its own stylesheet (see the module docstring). The sheet is set again
    only when it changes, so a restyle does not repolish the editor."""
    sheet = editor_sheet(editor.font())
    if editor.styleSheet() != sheet:
        editor.setStyleSheet(sheet)
