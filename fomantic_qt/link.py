# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic's `a`: a link alone (``Link``), and links in a text that wraps (``LinkText``).

The look is all that Fomantic-UI says about an `a` outside of a component (dist/semantic.css 2.9.4,
lines 621-629, from definitions/globals/site.less with the variables @linkColor, @linkHoverColor,
@linkUnderline and @linkHoverUnderline)::

    a        { color: #4183c4; text-decoration: none; }
    a:hover  { color: #1e70bf; text-decoration: none; }

There is no rule for a focused, a pressed or a visited link, and none for an `a` in an
`.inverted` segment: the same two colours are on a dark background. There is no transition. The size
is that of the text round the link (``context_px``), and the line height is 1.4285em of it, as for a
paragraph.

A link with the keyboard focus has the ring that Chromium draws by itself (``outline: auto``), since
Fomantic-UI does not change it: 2 px of #101010 round each line of the link, and 1 px of white round
that. As for ``:focus-visible``, a click does not show the ring. The ring needs ``OUTSET`` px round the
text, so the widget is that much larger than its CSS box, on each side (``box_rect()``).

One widget paints the text. Each link is also a child of it without a picture, with the shape of the
lines of the link: it takes the pointer (a hand cursor), the keyboard focus (Tab, Enter) and the
questions of a screen reader (the role Link). The library opens nothing: it emits
``linkActivated(target)``.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QRegion
from PySide6.QtWidgets import QSizePolicy, QWidget

from fomantic_qt._accessible import LinkInterface, TextInterface, answer_screen_readers
from fomantic_qt._alive import holds_window, while_alive
from fomantic_qt._box import (BoxWidget, Exposed, LayoutWidth, Margins, Memo, draw_text, font,
                              font_key, lengths_of, text_width)
from fomantic_qt._css import colour
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._textflow import lu_round, min_content, wrap
from fomantic_qt.config import root_px
from fomantic_qt.text import inline_box

__all__ = ["Link", "LinkText", "TextLink", "TOKENS", "OUTSET", "resolve", "layout"]

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "lineHeight": "1.4285em",
    "textColor": "rgba(0, 0, 0, 0.87)",                 # the text round the links
    "invertedTextColor": "rgba(255, 255, 255, 0.9)",
    "linkColor": "#4183c4",
    "linkHoverColor": "#1e70bf",
}
# (@linkUnderline and @linkHoverUnderline are `none`; no underline is painted, so they are no tokens:
# a value that configure() accepts must change something.)

# Chromium's focus ring (not a variable of Fomantic-UI), measured in the reference browser.
OUTSET = 3                  # what the ring needs round the box, px
RING = "#101010"
RING_HALO = "#ffffff"

# Focus reasons that do not change whether a focused link shows its ring.
_SAME_RING = (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)
_SPACES = " \t\f\r\n"
_layouts = Memo(512)


@dataclass(frozen=True)
class TextLink:
    """A link in a ``LinkText``: its ``text``, and the ``target`` that ``linkActivated`` gives."""
    text: str
    target: str = ""


@dataclass(frozen=True)
class Style:
    font_px: float
    line_height: float
    colour: QColor          # the text round the links
    link: QColor
    hover: QColor


def resolve(inverted: bool = False, context_px: float | None = None) -> Style:
    px_ = root_px() if context_px is None else float(context_px)
    return Style(px_, lu_round(float(TOKENS["lineHeight"][:-2]) * px_),
                 colour(TOKENS["invertedTextColor" if inverted else "textColor"]),
                 colour(TOKENS["linkColor"]), colour(TOKENS["linkHoverColor"]))


@dataclass(frozen=True)
class Fragment:
    """What one line has of one part: ``rect`` is its inline box (CSS), ``link`` the number of the
    link (None: plain text). ``words``: (x, word, stretch) of each word. A word is drawn at its x and
    stretched to the width that the layout has for it: the parts of a line then touch, as in the
    browser (Qt draws text without hinting, which is up to some percent narrower than the layout)."""
    text: str
    rect: QRectF
    baseline: float
    link: int | None
    words: tuple[tuple[float, str, float], ...]


@dataclass(frozen=True)
class Layout:
    """Boxes in px from the top-left of the widget's CSS box. (Shared: do not change one.)"""
    width: float
    height: float
    fragments: tuple[Fragment, ...]

    def rects(self, link: int) -> list[QRectF]:
        """The box of each line of a link."""
        return [f.rect for f in self.fragments if f.link == link]


def _collapsed(parts) -> tuple[str, list]:
    """The text of ``parts`` with each run of white space as one space, as CSS has it, and for each
    character the number of its link (None: none). A space belongs to the part that had it first."""
    text, owners, space, n = [], [], None, 0
    for part in parts:
        owner = None
        if isinstance(part, TextLink):
            owner, n, part = n, n + 1, part.text
        for char in part:
            if char in _SPACES:
                space = space or (owner,)
                continue
            if space and text:
                text.append(" ")
                owners.append(space[0])
            space = None
            text.append(char)
            owners.append(owner)
    return "".join(text), owners


def _stretch(word: str, px_: float) -> float:
    """The width of ``word`` in the layout, over its width as it is painted."""
    painted = QFontMetricsF(font(px_, 400)).horizontalAdvance(word)
    return text_width(word, px_, 400) / painted if painted > 0 else 1.0


def layout(style: Style, width: float, parts: tuple, inline: bool = False) -> Layout:
    """The boxes of ``parts`` (texts and ``TextLink``), wrapped to ``width`` px. The box of the whole is
    a block of line boxes; with ``inline``, the box of an inline element: from the top of the first
    inline box to the bottom of the last."""
    key = (parts, width, font_key(style.font_px, 400), style.line_height, inline)
    return _layouts.get(key, lambda: _layout(style, width, parts, inline))


def _layout(style: Style, width: float, parts: tuple, inline: bool) -> Layout:
    px_, lh = style.font_px, style.line_height
    ascent, descent = inline_box(px_)
    lead = math.floor((lh - (ascent + descent)) / 2)        # the half-leading, as Chromium floors it
    text, owners = _collapsed(parts)
    lines = wrap(text, width, px_, 400) if text else []
    fragments, at, widest = [], 0, 0.0
    for n, line in enumerate(lines):
        at = text.index(line, at)
        top = n * lh + (0 if inline else lead)
        start = 0
        for end in range(1, len(line) + 1):
            if end < len(line) and owners[at + end] == owners[at + start]:
                continue
            x0, x1 = text_width(line[:start], px_, 400), text_width(line[:end], px_, 400)
            words = tuple((text_width(line[:start + m.start()], px_, 400), m.group(), _stretch(m.group(), px_))
                          for m in re.finditer("[^ ]+", line[start:end]))
            fragments.append(Fragment(line[start:end], QRectF(x0, top, x1 - x0, ascent + descent),
                                      top + ascent, owners[at + start], words))
            start = end
        widest = max(widest, text_width(line, px_, 400))
        at += len(line)
    if not inline:
        return Layout(width, len(lines) * lh, tuple(fragments))
    return Layout(widest, (len(lines) - 1) * lh + ascent + descent if lines else 0.0, tuple(fragments))


class _Anchor(QWidget):
    """The child that stands for one link (the module text). It paints nothing."""

    def __init__(self, parent: "LinkText", index: int):
        super().__init__(parent)
        self.index = index
        self.ring = False           # the focus came from the keyboard or from the program
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def accessible_interface(self) -> LinkInterface:
        return LinkInterface(self)

    def _owner(self) -> "LinkText | None":
        """The text of the link. None while it is destroyed: Qt then still takes the focus from the
        link, and PySide gives a plain ``QWidget`` for the parent."""
        owner = self.parentWidget()
        return owner if isinstance(owner, LinkText) else None

    def link_name(self) -> str:
        owner = self._owner()
        return "" if owner is None else owner._name_of(self.index)

    def activate(self) -> None:
        if (owner := self._owner()) is not None:
            owner._activate(self.index)

    @while_alive
    def enterEvent(self, event) -> None:  # noqa: N802
        if (owner := self._owner()) is not None:
            owner.set_hover(self.index)

    @while_alive
    def leaveEvent(self, event) -> None:  # noqa: N802
        owner = self._owner()
        if owner is not None and owner.hover_index() == self.index:
            owner.set_hover(None)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
        elif self.mask().contains(event.position().toPoint()):
            self.activate()

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            super().keyPressEvent(event)        # (Tab is Qt's; Space scrolls a page, it opens nothing)
        elif not event.isAutoRepeat():
            self.activate()

    def focusInEvent(self, event) -> None:  # noqa: N802
        if event.reason() not in _SAME_RING:
            self.ring = event.reason() != Qt.FocusReason.MouseFocusReason
        if (owner := self._owner()) is not None:
            owner._update_link(self.index)
        super().focusInEvent(event)

    @while_alive
    def focusOutEvent(self, event) -> None:  # noqa: N802
        if (owner := self._owner()) is not None:
            owner._update_link(self.index)
        super().focusOutEvent(event)


class LinkText(BoxWidget):
    """A text with links in it, wrapped as a paragraph. ``parts``: strings and ``TextLink``s, joined
    as they are (write the spaces in the strings). ``width=None`` follows the layout.

    ``linkActivated(target)``: the user clicked a link, or pressed Enter on it. ``inverted``: the
    text round the links is light, for a dark background; the links do not change."""

    linkActivated = Signal(str)  # noqa: N815 (the name of Message and Modal)

    margins = Margins((float(OUTSET),) * 4)
    _margins_are_ink = True
    _width = LayoutWidth()
    _one_line_at_hint = True
    _inline = False

    def __init__(self, parts=(), *, width: float | None = None, inverted: bool = False,
                 context_px: float | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.variant = dict(inverted=bool(inverted), context_px=context_px)
        self._parts = self._checked(parts)
        self._anchors: list[_Anchor] = []
        self._hover: int | None = None
        self._width = width
        self.make_height_follow_width()
        answer_screen_readers()
        self.relayout()

    @staticmethod
    def _checked(parts) -> tuple:
        parts = (parts,) if isinstance(parts, (str, TextLink)) else tuple(parts)
        if not all(isinstance(p, (str, TextLink)) for p in parts):
            raise TypeError("the parts of a LinkText are strings and TextLinks")
        return parts

    # -- content -----------------------------------------------------------------------------
    def parts(self) -> tuple:
        return self._parts

    def set_parts(self, parts) -> None:
        parts = self._checked(parts)
        if parts == self._parts:
            return
        self._parts, self._hover = parts, None
        self.relayout()
        self._place()
        self.updateGeometry()
        self.update()

    def links(self) -> tuple[TextLink, ...]:
        return tuple(p for p in self._parts if isinstance(p, TextLink))

    def link_widget(self, index: int) -> QWidget:
        """The widget of a link: it has the focus of the keyboard (``setFocus()``)."""
        return self._anchors[index]

    def focused_link(self) -> int:
        """The number of the link that has the keyboard focus, or -1."""
        return next((a.index for a in self._anchors if a.hasFocus()), -1)

    def hover_index(self) -> int:
        """The number of the link under the pointer, or -1."""
        return -1 if self._hover is None else self._hover

    def set_hover(self, index: int | None) -> None:
        index = None if index is None or index < 0 else index
        if index == self._hover:
            return
        old, self._hover = self._hover, index
        for i in (old, index):
            if i is not None:
                self._update_link(i)

    def state(self) -> str:
        if self.focused_link() >= 0:
            return "focus"
        return "default" if self._hover is None else "hover"

    def link_colour(self, index: int) -> QColor:
        s = self.style_now()
        return s.hover if index == self._hover else s.link

    def _name_of(self, index: int) -> str:
        return " ".join(self.links()[index].text.split())

    def _activate(self, index: int) -> None:
        self.linkActivated.emit(self.links()[index].target)

    # -- geometry ----------------------------------------------------------------------------
    def style_now(self) -> Style:
        return resolve(**self.variant)

    def _geometry_style(self) -> Style:
        return lengths_of(self, LinkText, resolve, (TOKENS,), **self.variant)

    def _layout_in(self, width: float) -> Layout:
        return layout(self._geometry_style(), width, self._parts, self._inline)

    def layout_now(self) -> Layout:
        return self._layout_in(self._width)

    def natural_width(self) -> float:
        return text_width(_collapsed(self._parts)[0], self._geometry_style().font_px, 400)

    def min_layout_width(self) -> float:
        return min_content(_collapsed(self._parts)[0], self._geometry_style().font_px, 400)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return self.follows_layout()

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        box = self.box_width_in(width - 2.0 * OUTSET) if self.follows_layout() else self._width
        return math.ceil(self._layout_in(box).height) + 2 * OUTSET

    def sizeHint(self) -> QSize:
        w = self.width_hint()
        return QSize(math.ceil(w) + 2 * OUTSET, math.ceil(self._layout_in(w).height) + 2 * OUTSET)

    def minimumSizeHint(self) -> QSize:
        hint = self.sizeHint()
        if self.follows_layout():
            hint.setWidth(math.ceil(self.min_layout_width()) + 2 * OUTSET)
        return hint

    def box_dict(self) -> dict:
        lay = self.layout_now()
        return {"x": float(OUTSET), "y": float(OUTSET), "width": lay.width, "height": lay.height}

    def relayout(self) -> None:
        """Give each link its child. (Where it is, ``_place`` says: the constructor does not ask for
        the style, so a subclass can set what its ``style_now()`` needs before or after it, #106.)"""
        links = self.links()
        while len(self._anchors) > len(links):
            gone = self._anchors.pop()
            gone.hide()
            gone.deleteLater()
        for i in range(len(self._anchors), len(links)):
            self._anchors.append(anchor := _Anchor(self, i))
            if i:
                QWidget.setTabOrder(self._anchors[i - 1], anchor)
            anchor.show()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place()

    def showEvent(self, event) -> None:  # noqa: N802
        self._place()
        super().showEvent(event)

    def _place(self) -> None:
        """Put the child of each link at the lines of the link."""
        lay = self.layout_now()
        for anchor in self._anchors:
            region = QRegion()
            for r in lay.rects(anchor.index):
                region += r.translated(OUTSET, OUTSET).toAlignedRect()
            box = region.boundingRect()
            anchor.setGeometry(box if not region.isEmpty() else QRect(0, 0, 0, 0))
            anchor.setMask(region.translated(-box.topLeft()) if not region.isEmpty() else QRegion(-1, -1, 1, 1))

    def _update_link(self, index: int) -> None:
        for r in self.layout_now().rects(index):
            self.update(r.translated(OUTSET, OUTSET).adjusted(-OUTSET, -OUTSET, OUTSET, OUTSET)
                        .toAlignedRect())

    def accessible_interface(self):
        return TextInterface(self, lambda widget: _collapsed(widget.parts())[0])

    # -- painting ----------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        s = self.style_now()
        lay = self.layout_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        exposed = Exposed(event.region())
        focused = next((a.index for a in self._anchors if a.hasFocus() and a.ring), None)
        if focused is not None:
            _paint_ring(p, [r.translated(OUTSET, OUTSET) for r in lay.rects(focused)], exposed)
        p.setFont(font(s.font_px, 400))
        for f in lay.fragments:
            y = OUTSET + math.floor(f.baseline + 0.5)
            if not exposed.meets_text(OUTSET + f.rect.x(), y, f.text, s.font_px, 400):
                continue
            p.setPen(s.colour if f.link is None else s.hover if f.link == self._hover else s.link)
            for x, word, stretch in f.words:
                p.save()
                p.translate(OUTSET + x, y)
                p.scale(stretch, 1.0)
                draw_text(p, QPointF(0.0, 0.0), word)
                p.restore()
        self._paint_over(p, lay, exposed)
        p.end()

    def _paint_over(self, p: QPainter, lay: Layout, exposed) -> None:
        """What a subclass paints over the text (``contrib.underline_link``)."""


def _paint_ring(p: QPainter, rects: list[QRectF], exposed) -> None:
    """Chromium's ring round each line of a link: the halo of all lines first, so that it does not
    cross the dark ring of the line beside. As in Chromium, the box of a line is on whole px."""
    rects = [QRectF(round(r.left()), round(r.top()), round(r.right()) - round(r.left()),
                    round(r.bottom()) - round(r.top())) for r in rects]
    p.setBrush(Qt.BrushStyle.NoBrush)
    for name, width, grow, radius in ((RING_HALO, 1.0, 2.5, 4.5), (RING, 2.0, 1.0, 3.0)):
        p.setPen(QPen(colour(name), width))
        for r in rects:
            if exposed.meets(r, OUTSET):
                p.drawRoundedRect(r.adjusted(-grow, -grow, grow, grow), radius, radius)


class Link(LinkText):
    """A link that stands alone: ``text``, and the ``target`` that ``linkActivated`` gives. Its box is
    that of an inline element (as high as the text, not as a line). ``setFocus()`` gives the link the
    focus. ``width=None``: the link is as wide as its text, and wraps when it gets less."""

    _inline = True

    def __init__(self, text: str = "", target: str = "", *, width: float | None = None,
                 context_px: float | None = None, parent: QWidget | None = None):
        super().__init__((TextLink(text, target),), width=width, context_px=context_px, parent=parent)
        if width is None:
            policy = self.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Policy.Maximum)     # (no wider than its text)
            self.setSizePolicy(policy)
        self.setFocusProxy(self._anchors[0])

    def text(self) -> str:
        return self.links()[0].text

    def target(self) -> str:
        return self.links()[0].target

    def set_text(self, text: str) -> None:
        self.set_parts((TextLink(text, self.target()),))

    def set_target(self, target: str) -> None:
        self.set_parts((TextLink(self.text(), target),))

    def set_parts(self, parts) -> None:
        parts = self._checked(parts)
        if len(parts) != 1 or not isinstance(parts[0], TextLink):
            raise ValueError("a Link has one link; use LinkText for more")
        super().set_parts(parts)

    def _name_of(self, index: int) -> str:
        return self.accessibleName() or super()._name_of(index)
