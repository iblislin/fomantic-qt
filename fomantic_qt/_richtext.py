# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The rich and selectable text of ``Modal`` and ``Message``: a ``QLabel`` draws it.

A component draws its text itself (``_box.draw_text``) when the text is plain and the user cannot
select it. The options ``text_format="rich"`` (links and bold, a subset of HTML), ``selectable``
(the user selects and copies the text) and ``open_links`` need a ``QLabel``. This module holds
what the two components share, so that an option has one meaning in both.
"""

from __future__ import annotations

import html

from PySide6.QtGui import QColor, QPalette, QTextDocument
from PySide6.QtWidgets import QLabel, QWidget
from PySide6.QtCore import Qt

from fomantic_qt._box import font
from fomantic_qt._css import colour as css

LINK_COLOUR = "#4183c4"       # site.variables @linkColor, the colour of a link in the text
TEXT_FORMATS = ("plain", "rich")


def check_text_format(value: str) -> str:
    if value not in TEXT_FORMATS:
        raise ValueError(f"text_format must be 'plain' or 'rich', not {value!r}")
    return value


def label_html(text: str, rich: bool, line_height: float, link: str = LINK_COLOUR, *,
               line_px: bool = False) -> str:
    """The HTML of ``text``: plain text is escaped and keeps its line breaks. ``line_height`` is
    a factor of the font's own line height (the label has no line height of its own), or with
    ``line_px`` the height of a line in px."""
    inner = text if rich else html.escape(text, quote=False).replace("\n", "<br>")
    height = f"{line_height:g}px" if line_px else f"{line_height * 100:g}%"
    # a rich text label takes the colour of a link from the application's palette, not its own
    return (f'<style>a {{ color: {link}; text-decoration: none; }}</style>'
            f'<div style="line-height: {height}">{inner}</div>')


def plain_text(text: str, rich: bool) -> str:
    """What the user reads: ``text`` without its tags (the widths of a rich text come from it)."""
    if not rich:
        return text
    document = QTextDocument()
    document.setHtml(text)
    return document.toPlainText()


def make_label(parent: QWidget | None, font_px: float, colour: QColor, *, rich: bool,
               selectable: bool, open_links: bool, link: str = LINK_COLOUR) -> QLabel:
    """A word-wrapping label for the text: Lato at ``font_px``, ``colour``, links when ``rich``,
    selectable by the mouse when ``selectable``. The caller connects ``linkActivated``."""
    label = QLabel(parent)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setFont(font(font_px, 400))
    set_label_colour(label, colour, link)
    flags = Qt.TextInteractionFlag.NoTextInteraction
    if selectable:
        flags |= Qt.TextInteractionFlag.TextSelectableByMouse
    if rich:
        flags |= Qt.TextInteractionFlag.LinksAccessibleByMouse
    label.setTextInteractionFlags(flags)
    label.setOpenExternalLinks(open_links)
    return label


def set_label_colour(label: QLabel, colour: QColor, link: str = LINK_COLOUR) -> None:
    palette = label.palette()
    palette.setColor(QPalette.ColorRole.WindowText, colour)
    palette.setColor(QPalette.ColorRole.Link, css(link))
    label.setPalette(palette)
