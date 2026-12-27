# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and message.css, and the
# transition module's `fade` (MIT); see NOTICE.
"""Fomantic `.ui.message`: a header, a paragraph and / or a list, the types
(`info`, `positive`, `warning`, `negative`, `error`, `success`), a Phosphor icon
(`.ui.icon.message`), a close icon, `compact` and the seven sizes.

``Message(header, text, items, icon, closable, kind, size, compact, width)``
lays out the flow the way message.css does: the box has ``1em 1.5em`` padding
and its text size is the size's; the header is bold at ``1.14285714em`` with a
negative top margin unless it is the box's first child (a close icon is the
first child, so it does not zero it); a paragraph and a list have margins that
collapse between blocks; a list item is indented by ``1em`` and its bullet
(``li::before``) hangs at the list's left edge; ``.ui.icon.message`` is a flex
row whose icon is ``3em`` and whose ``.content`` is centred against it.
Heights are laid out in 1/64 px (Chromium's LayoutUnit).

The border is an inset ``0 0 0 1px`` shadow of the type's border colour.
Colour, background and that ring transition over ``@defaultDuration`` (0.1 s)
when ``set_kind`` changes the type; the close icon's opacity does the same on
hover. The close icon dismisses the message the way Fomantic's documented
``$('.message .close').on('click', ...transition('fade'))`` does: a 300 ms
``fadeOut`` (ease between its keyframes) after which the message is
``display: none``; a second click while it is fading is queued by the
transition module, so it fades the message back in afterwards.

``set_text()``, ``set_header()`` and ``set_items()`` (read back with ``text()``, ``header()``
and ``items()``) change the content of a message that already exists, with no counterpart in
Fomantic: the message is laid out again in place (see ``Message._set_content``).

Options that Fomantic's message has no counterpart for (each one has Fomantic's behaviour as
its default, and the names are those of ``Modal``):

* ``content``: a widget inside the box, under the text (``set_content``); a row of buttons, for
  example. The message lays out the widget at its ``heightForWidth`` or its size hint, and again
  when the widget is shown, hidden or changes its layout. A hidden widget takes no place.
* ``text_format="rich"``: the text has links and bold (a subset of HTML); ``selectable=True``:
  the user can select and copy the text; ``open_links``: a click on a link opens it in the
  browser, with False the message emits ``linkActivated(str)`` instead. These draw the text with
  a ``QLabel``. The label and the content widget are children of the message: they do not fade
  with the message when it is dismissed, and they disappear when the fade ends.
* ``focusable_close=True``: Tab reaches the close icon, Enter and Space do what a click on it does, a
  1 px ring marks it, and a screen reader finds a button with the name ``close_name``. After the
  message has gone, the focus is on the next tab stop outside it. Recorded in ``deviations.yaml``
  (``message-focusable-close``).

Not ported: `attached`, `floating`, `icon` messages with an `.icons` stack or a
loading icon, the other colours, `inverted`, `centered`, `right aligned`,
messages in a dropdown menu, several paragraphs, a `hidden` / `visible` class
API, and the `.ui.message > :first-child` rules for a message that starts with
a list of its own.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from collections.abc import Callable

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QTextDocument
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget, QWidgetItem

from fomantic_qt._alive import LateRun, holds_window, let_go_after_event, while_alive
from fomantic_qt._painting import Layer, open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, Exposed, LayoutWidth, Memo, Shadow, baseline,
                              draw_text, flat_rect, font, font_key, in_a_layout, rounded,
                              text_width)
from fomantic_qt._css import CssPx, Track, bezier_of, colour, ms, px, mark_px
from fomantic_qt._timing import timing
from fomantic_qt._richtext import (LINK_COLOUR, check_text_format, label_html, make_label,
                                   plain_text, set_label_colour)
from fomantic_qt._snap import snap_edge
from fomantic_qt._textflow import lu_floor, lu_round, min_content, wrap

__all__ = ["Message", "TOKENS", "EXTRA_TOKENS", "TRANSITIONS", "KINDS", "SIZES", "FADE", "ICON_ADVANCE_EM",
           "icon_advance_em", "resolve", "layout", "content_widths", "parse_shadows", "declared_transitions"]

KINDS = ("default", "info", "positive", "warning", "negative", "error", "success")
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")
PHASES = ("visible", "out", "hidden", "in")

# message.variables (site.variables first), resolved; em lengths in px at the 14 px page.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "lineHeight": "19.999px",             # site @lineHeight 1.4285em, inherited by every block
    "textColor": "rgba(0, 0, 0, 0.87)",
    "verticalPadding": "14px",            # 1em
    "horizontalPadding": "21px",          # 1.5em
    "background": "#f8f8f9",
    "borderRadius": "4px",                # 0.28571429rem
    "borderWidth": "1px",
    "boxShadow": "0px 0px 0px 1px rgba(34, 36, 38, 0.22) inset, 0px 0px 0px 0px rgba(0, 0, 0, 0)",
    "headerFontSize": "16px",             # 1.14285714em
    "headerFontWeight": "bold",
    "headerLineHeightOffset": "2px",      # 0.14285714em: the header's negative top margin
    "headerParagraphDistance": "3.5px",   # 0.25em
    "messageTextOpacity": "0.85",
    "messageParagraphMargin": "10.5px",   # 0.75em
    "listOpacity": "0.85",
    "listMargin": "7px",                  # 0.5em
    "listItemIndent": "14px",             # 1em
    "listItemMargin": "4.2px",            # 0.3em
    "iconDistance": "8.4px",              # 0.6em (of the icon's own 3em)
    "closeTopDistance": "11px",           # 0.78575em = 11.0005 px (tier 1 compares to 0.001 px)
    "closeRightDistance": "7px",          # 0.5em
    "closeOpacity": "0.7",
    "iconSize": "42px",                   # 3em
    "iconOpacity": "0.8",
    "infoBackgroundColor": "#f8ffff", "infoBorderColor": "#a9d5de",
    "infoHeaderColor": "#0e566c", "infoTextColor": "#276f86",
    "positiveBackgroundColor": "#fcfff5", "positiveBorderColor": "#a3c293",
    "positiveHeaderColor": "#1a531b", "positiveTextColor": "#2c662d",
    "warningBackgroundColor": "#fffaf3", "warningBorderColor": "#c9ba9b",
    "warningHeaderColor": "#794b02", "warningTextColor": "#573a08",
    "negativeBackgroundColor": "#fff6f6", "negativeBorderColor": "#e0b4b4",
    "negativeHeaderColor": "#912d2b", "negativeTextColor": "#9f3a38",
    "errorBackgroundColor": "#fff6f6", "errorBorderColor": "#e0b4b4",
    "errorHeaderColor": "#912d2b", "errorTextColor": "#9f3a38",
    "successBackgroundColor": "#fcfff5", "successBorderColor": "#a3c293",
    "successHeaderColor": "#1a531b", "successTextColor": "#2c662d",
    "mini": "11px", "tiny": "12px", "small": "13px", "medium": "14px",
    "large": "16px", "big": "18px", "huge": "20px", "massive": "24px",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "borderWidth", "boxShadow")

# What the options need and Fomantic's message has no variable for, kept apart from ``TOKENS``
# (which the harness compares with Fomantic's variables).
EXTRA_TOKENS: dict[str, str] = {
    "linkColor": LINK_COLOUR,         # site.variables @linkColor, the colour of a link in the text
    "focusRingColor": "#96c8da",      # @focusedFormMutedBorderColor, as the titles of an Accordion
}

# message.css literals that are no LESS variable.
CLOSE_HOVER_OPACITY = 1.0          # `.ui.message > .close.icon:hover { opacity: 1 }`
ICON_WIDTH_EM = 1.18               # icon.css `i.icon { width: 1.18em }` (the close icon)
# `.ui.icon.message > i.icon:not(.close)` is `width: auto`: the glyph's advance. Measured in the
# pinned reference for Fomantic's `inbox` glyph (Font Awesome): width = round(1.125 x font px)
# at 33 - 72 px (37, 41, 44, 47, 54, 61, 68, 81 px).
ICON_ADVANCE_EM: dict[str, float] = {"inbox": 1.125}
# An icon registered with ``icon.register`` has no measured Font Awesome glyph: it is
# ``icon.REGISTERED_ADVANCE_EM`` wide. Any other built-in name is refused (no advance measured).


def icon_advance_em(icon: str) -> float:
    """The advance, in em of the 3em icon, of a message's icon (``ValueError``: none known)."""
    if icon in ICON_ADVANCE_EM:
        return ICON_ADVANCE_EM[icon]
    if icon in _icon.registered():
        return _icon.REGISTERED_ADVANCE_EM
    raise ValueError(f"no glyph advance known for icon {icon!r}")

LINE_HEIGHT_EM = 1.4285            # `line-height: 1.4285em` (site @lineHeight)

# The transition module's `fade` on a visible / hidden element (animation-duration 300ms,
# `.transition { animation-timing-function: ease }` between the keyframes).
FADE: dict = {"duration": 300, "easing": "ease"}

# `.ui.message { transition: opacity, color, background, box-shadow }`, every one at
# @defaultDuration @defaultEasing; `.ui.message > .close.icon { transition: opacity }`.
TRANSITIONS: list[dict] = [
    {"part": None, "property": p, "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0}
    for p in ("opacity", "color", "background", "box-shadow")
] + [{"part": "close", "property": "opacity", "duration": "defaultDuration",
      "easing": "defaultEasing", "delay_ms": 0.0}]

_WEIGHTS = {"bold": 700, "normal": 400}
_label_widths = Memo(256)          # (html, font): _one_line_width of a label


def parse_shadows(value: str) -> list[Shadow]:
    """'x y blur spread rgba(...) [inset], ...' (px lengths) -> [Shadow]."""
    out = []
    depth, cur, parts = 0, [], []
    for ch in value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    if isinstance(value, CssPx):        # joined characters lose the px mark: put it back
        parts = [CssPx(p) for p in parts]
    for part in parts:
        part = part.strip()
        if not part:
            continue
        inset = part.endswith("inset") or part.startswith("inset")
        part = part.replace("inset", " ").strip()
        i = part.index("rgb")
        x, y, blur, spread = (px(v) for v in part[:i].split())
        out.append(Shadow(x, y, blur, spread, colour(part[i:].strip()), inset))
    return out


@dataclass
class MessageStyle:
    kind: str
    background: QColor
    color: QColor             # the message's text colour (`color`), inherited by p, list, icons
    ring: QColor              # the inset border
    header_color: QColor      # `.header { color }`: the type's, or inherited
    radius: float


def resolve(kind: str = "default") -> MessageStyle:
    """message.css's cascade for one type."""
    T = TOKENS
    if kind not in KINDS:
        raise ValueError(f"unknown message type {kind!r}")
    base_ring = parse_shadows(T["boxShadow"])[0].colour
    if kind == "default":
        text = colour(T["textColor"])
        return MessageStyle(kind, colour(T["background"]), text, base_ring, QColor(text),
                            px(T["borderRadius"]))
    return MessageStyle(kind, colour(T[f"{kind}BackgroundColor"]), colour(T[f"{kind}TextColor"]),
                        colour(T[f"{kind}BorderColor"]), colour(T[f"{kind}HeaderColor"]),
                        px(T["borderRadius"]))


def shadows_for(style: MessageStyle, ring: QColor | None = None) -> list[Shadow]:
    """The two `box-shadow` entries (the inset ring and the invisible offset one)."""
    base = parse_shadows(TOKENS["boxShadow"])
    base[0].colour = QColor(ring if ring is not None else style.ring)
    return base


def box_for(style: MessageStyle, size: str) -> Box:
    T = TOKENS
    f = px(T[size])
    em = px(T["emSize"])
    vp, hp = px(T["verticalPadding"]) / em * f, px(T["horizontalPadding"]) / em * f
    return Box(background=style.background, color=style.color, padding=(vp, hp, vp, hp),
               radius=style.radius, shadows=shadows_for(style), font_px=f, font_weight=400)


# -- layout --------------------------------------------------------------------------

@dataclass
class Block:
    """A block of text in the message: its border box and its CSS margins (as declared, so
    a negative header margin is its exact value; layout truncates them to 1/64 px)."""
    name: str
    x: float
    y: float
    w: float
    h: float
    lines: list[str]
    font_px: float
    weight: int
    margin_top: float = 0.0
    margin_bottom: float = 0.0
    line: float = 0.0           # the line box height
    margin_left: float = 0.0


@dataclass
class Layout:
    width: float
    height: float
    f: float                                      # the message's font size
    line: float
    blocks: list[Block]                           # header, text, list, li1, li2, ... (flow order)
    icon: QRectF | None
    icon_font: float
    content: QRectF | None
    close: QRectF | None
    pad: tuple[float, float]

    def block(self, name: str) -> Block | None:
        return next((b for b in self.blocks if b.name == name), None)


def _collapse(a: float, b: float) -> float:
    """Adjoining vertical margins."""
    if a >= 0 and b >= 0:
        return max(a, b)
    if a < 0 and b < 0:
        return min(a, b)
    return a + b


def _flow(blocks: list[Block], x: float, y0: float) -> float:
    """Stack ``blocks`` from ``y0``: adjoining margins collapse, the first top margin is added
    as it is (padding, or a flex item's own formatting context, stops it collapsing out of
    the box). Returns the bottom edge including the last block's bottom margin."""
    y = y0
    prev_mb: float | None = None
    for b in blocks:
        mt, mb = lu_floor(b.margin_top), lu_floor(b.margin_bottom)
        y += mt if prev_mb is None else _collapse(prev_mb, mt)
        b.x, b.y = x, y
        y += b.h
        prev_mb = mb
    return y + (prev_mb or 0.0)


def content_widths(header: str = "", text: str = "", items: tuple[str, ...] = (),
                   icon: str | None = None, size: str = "medium", *,
                   text_widths: tuple[float, float] | None = None,
                   widget_widths: tuple[float, float] | None = None) -> tuple[float, float]:
    """The message's (min-content, max-content) border-box width in CSS px: the widest
    unbreakable word, or the widest block on one line, of the header, the paragraph and the
    list items (an item indented by 1em), plus the icon, its gap and the horizontal padding.
    A close icon is absolutely positioned (`.ui.message > .close.icon`), so it adds nothing.
    ``text_widths``: the (min, max) content widths of a text that a label draws (instead of
    ``text`` measured as plain text); ``widget_widths``: those of a content widget."""
    T = TOKENS
    if size not in SIZES:
        raise ValueError(f"unknown message size {size!r}")
    em = px(T["emSize"])
    f = px(T[size])
    k = f / em
    hf = px(T["headerFontSize"]) * k
    indent = px(T["listItemIndent"]) * k
    side = 0.0
    if icon:
        icon_font = px(T["iconSize"]) * k
        side = math.floor(icon_advance_em(icon) * icon_font + 0.5) \
            + px(T["iconDistance"]) / em * icon_font
    pad_h = px(T["horizontalPadding"]) * k
    spec = ([("header", header)] if header else []) + ([("text", text)] if text else []) + \
           [("item", s) for s in items]
    lo = hi = 0.0
    for kind, s in spec:
        if kind == "text" and text_widths is not None:
            lo, hi = max(lo, text_widths[0]), max(hi, text_widths[1])
            continue
        px_size, weight, extra = (hf, 700, 0.0) if kind == "header" else \
            (f, 400, indent if kind == "item" else 0.0)
        lo = max(lo, min_content(s, px_size, weight) + extra)
        hi = max(hi, text_width(s, px_size, weight) + extra)
    if widget_widths is not None:
        lo, hi = max(lo, widget_widths[0]), max(hi, widget_widths[1])
    return lo + side + 2 * pad_h, hi + side + 2 * pad_h


def layout(header: str = "", text: str = "", items: tuple[str, ...] = (), icon: str | None = None,
           closable: bool = False, size: str = "medium", compact: bool = False,
           width: float | None = 300.0, *,
           text_widths: tuple[float, float] | None = None,
           text_height: Callable[[float], float] | None = None,
           widget_widths: tuple[float, float] | None = None,
           widget_height: Callable[[float], float] | None = None) -> Layout:
    """The message's geometry (CSS px, as laid out) for the given content; ``width=None``:
    the shrink-to-fit width (the widest block's max-content, as a compact message).

    A text that a label draws gives ``text_widths`` and ``text_height(width)`` (the block "text"
    then has no painted lines). A content widget gives ``widget_widths`` and
    ``widget_height(width)``; it is the block "widget", the last one, below the text like a
    following paragraph. Each ``width`` is the width of the block."""
    T = TOKENS
    if size not in SIZES:
        raise ValueError(f"unknown message size {size!r}")
    em = px(T["emSize"])
    f = px(T[size])
    k = f / em                                            # em values scale with the font
    pad_v, pad_h = px(T["verticalPadding"]) * k, px(T["horizontalPadding"]) * k
    line = lu_round(LINE_HEIGHT_EM * f)
    hf = px(T["headerFontSize"]) * k
    h_off = px(T["headerLineHeightOffset"]) / em * hf     # em of the header's own font
    p_margin = px(T["messageParagraphMargin"]) * k
    hp_gap = px(T["headerParagraphDistance"]) * k
    list_margin = px(T["listMargin"]) * k
    li_margin = px(T["listItemMargin"]) * k
    indent = px(T["listItemIndent"]) * k
    icon_font = px(T["iconSize"]) * k
    icon_w = icon_gap = 0.0
    if icon:
        icon_w = math.floor(icon_advance_em(icon) * icon_font + 0.5)
        icon_gap = px(T["iconDistance"]) / em * icon_font
    side = icon_w + icon_gap

    spec = ([("header", header)] if header else []) + ([("text", text)] if text else []) + \
           [("item", s) for s in items] + ([("widget", "")] if widget_height is not None else [])
    if compact or width is None:
        # inline-block: shrinks to the widest max-content of its blocks
        total_w = content_widths(header, text, items, icon, size, text_widths=text_widths,
                                 widget_widths=widget_widths)[1]
    else:
        total_w = width
    inner_w = total_w - 2 * pad_h - side

    def build(first_child: bool) -> list[Block]:
        """The flow blocks; ``first_child``: the first one is the message's `:first-child`
        (not so with a close icon before it, nor inside an icon message's `.content`)."""
        flow: list[Block] = []
        prev = None
        for i, (kind, s) in enumerate(spec):
            first = i == 0 and first_child
            last = i == len(spec) - 1
            if kind == "header":
                lines = wrap(s, inner_w, hf, 700)
                flow.append(Block("header", 0, 0, inner_w, len(lines) * line, lines, hf, 700,
                                  0.0 if first else -h_off, 0.0, line))
            elif kind == "text":
                if text_height is not None:
                    lines, h = [], text_height(inner_w)      # a label draws it
                else:
                    lines = wrap(s, inner_w, f, 400)
                    h = len(lines) * line
                mt = hp_gap if prev == "header" else (0.0 if first else p_margin)
                flow.append(Block("text", 0, 0, inner_w, h, lines, f, 400, mt,
                                  0.0 if last else p_margin, line))
            elif kind == "widget":
                mt = hp_gap if prev == "header" else (0.0 if first else p_margin)
                flow.append(Block("widget", 0, 0, inner_w, widget_height(inner_w), [], f, 400, mt,
                                  0.0, line))
            elif prev != "item":
                # all the items are one `ul.list`; each `li` is a block with its own margins
                lis = [s2 for kind2, s2 in spec if kind2 == "item"]
                li_blocks, y = [], 0.0
                for j, li in enumerate(lis):
                    lines = wrap(li, inner_w - indent, f, 400)
                    last_li = j == len(lis) - 1
                    li_blocks.append(Block(f"li{j + 1}", indent, y, inner_w - indent,
                                           len(lines) * line, lines, f, 400, 0.0,
                                           0.0 if last_li else li_margin, line, indent))
                    y += len(lines) * line + (0.0 if last_li else lu_floor(li_margin))
                ul = Block("list", 0, 0, inner_w, y, [], f, 400, 0.0 if first else list_margin,
                           0.0, line)
                ul.children = li_blocks  # type: ignore[attr-defined]
                flow.append(ul)
            prev = kind
        return flow

    icon_rect = content_rect = None
    if icon:
        # a flex row: the icon (3em) and `.content` (header + paragraph), centred on each other
        flow = build(False)
        content_h = _flow(flow, 0.0, 0.0)
        row_h = max(icon_font, content_h)
        icon_rect = QRectF(pad_h, pad_v + (row_h - icon_font) / 2, icon_w, icon_font)
        cx, cy = pad_h + side, pad_v + (row_h - content_h) / 2
        for b in flow:
            b.x += cx
            b.y += cy
        content_rect = QRectF(cx, cy, inner_w, content_h)
        height = 2 * pad_v + row_h
    else:
        flow = build(not closable)
        height = _flow(flow, pad_h, pad_v) + pad_v

    blocks: list[Block] = []
    for b in flow:
        blocks.append(b)
        for li in getattr(b, "children", []):
            li.x, li.y = b.x + indent, b.y + li.y
            blocks.append(li)

    close_rect = None
    if closable:
        cw = lu_floor(ICON_WIDTH_EM * f)
        close_rect = QRectF(total_w - px(T["closeRightDistance"]) * k - cw,
                            px(T["closeTopDistance"]) * k, cw, f)
    return Layout(total_w, height, f, line, blocks, icon_rect, icon_font, content_rect,
                  close_rect, (pad_v, pad_h))


def snap(v: float) -> int:
    return snap_edge(v)


def _one_line_width(label: QLabel) -> float:
    """The width, in whole px, in which a label of ``make_label`` breaks no line of its text."""
    document = QTextDocument()
    document.setDocumentMargin(0)
    document.setDefaultFont(label.font())
    document.setHtml(label.text())
    return float(math.ceil(document.idealWidth()))


def is_item(name: str) -> bool:
    """A list item block (`li1`, `li2`, ...), as opposed to the list (`list`)."""
    return name.startswith("li") and name[2:].isdigit()


# -- the widget ------------------------------------------------------------------------

class _CloseButton(QAbstractButton):
    """The close icon for the keyboard and a screen reader (``focusable_close``). The message draws the
    icon and the ring, so that they fade with it, and the mouse goes through to the message."""

    def __init__(self, message: "Message", name: str):
        super().__init__(message)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAccessibleName(name)

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        pass                    # (QAbstractButton's own raises: it is abstract)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self.parentWidget().update()
        super().focusInEvent(event)

    @while_alive
    def focusOutEvent(self, event) -> None:  # noqa: N802
        self.parentWidget().update()
        super().focusOutEvent(event)

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat():
                self.click()
            event.accept()
        elif event.key() == Qt.Key.Key_Space:
            super().keyPressEvent(event)
        else:
            event.ignore()      # (QAbstractButton moves the focus with the arrow keys)


class Message(BoxWidget):
    """`.ui.message`; see the module docstring.

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``) and
    wraps its text to it, the way a block does: ``sizeHint().width()`` is the max-content width
    (the one-line text), ``minimumSizeHint().width()`` the min-content width (the widest
    unbreakable word plus the padding and the icon), and ``hasHeightForWidth()`` is true, so a
    layout makes the message taller as it makes it narrower. A compact message is an
    inline-block: it is as wide as its max-content unless the layout gives it less, and never
    narrower than its min-content. A fixed ``width`` is as before (a compact message ignores
    it)."""

    _width = LayoutWidth()
    _one_line_at_hint = True

    closed = Signal()      # the fade out has finished (the message is `display: none`)
    clicked = Signal()     # a click inside the box
    closeClicked = Signal()     # the user closed it with the icon: at once, before the fade ends
    linkActivated = Signal(str)     # a link was clicked and ``open_links`` is False

    def __init__(self, header: str = "", text: str = "", items: tuple[str, ...] = (),
                 icon: str | None = None, closable: bool = False, kind: str = "default",
                 size: str = "medium", compact: bool = False, width: float | None = 300.0,
                 parent: QWidget | None = None, *, content: QWidget | None = None,
                 text_format: str = "plain", selectable: bool = False, open_links: bool = True,
                 focusable_close: bool = False, close_name: str = "Close"):
        super().__init__(parent)
        check_text_format(text_format)
        if focusable_close and not closable:
            raise ValueError("focusable_close needs closable=True")
        if kind not in KINDS:
            raise ValueError(f"unknown message type {kind!r}")
        if size not in SIZES:
            raise ValueError(f"unknown message size {size!r}")
        if icon is not None:
            _icon.require(icon)
            icon_advance_em(icon)
        self._args = dict(header=header, text=text, items=tuple(items), icon=icon,
                          closable=closable, size=size, compact=compact, width=width)
        self._width = width
        self._hints: dict = {}         # the content-only answers sizeHint() and friends cache
        self._rich, self._selectable, self._open_links = text_format == "rich", selectable, open_links
        self._content: QWidget | None = None
        self._label: QLabel | None = None       # draws the text when it is rich or selectable
        self._placing = False                   # relayout() is moving the children
        self._ready = False                     # the constructor is done: a layout request may lay out again
        # (the first child, as in the markup: Tab reaches it before the content)
        self._close_button = _CloseButton(self, str(close_name)) if focusable_close else None
        if self._close_button is not None:
            self._close_button.clicked.connect(self._close_pressed)
        if self._rich or self._selectable:
            self._label = make_label(self, px(TOKENS[size]), self._label_colour(kind),
                                     rich=self._rich, selectable=selectable, open_links=open_links,
                                     link=EXTRA_TOKENS["linkColor"])
            self._label.linkActivated.connect(self.linkActivated)
            self._label.hide()
            self._sync_label()
        if content is not None:
            self._adopt(content)
        if width is None:
            # the height follows from the width (heightForWidth). The vertical policy stays
            # Preferred: a Fixed or Maximum one caps the widget at its one-line sizeHint height
            # and the layout would never give it the wrapped height
            policy = self.sizePolicy()
            policy.setHeightForWidth(True)
            self.setSizePolicy(policy)
        self.kind, self.size_name = kind, size
        self._layout = layout(**self._args, **self._measures())
        s = resolve(kind)
        self._phase = "visible"
        self._queued = 0
        self._close_hover = False
        self._fade_dir = "out"
        self._fade_value = 1.0
        self.setMouseTracking(True)

        def track(prop, value):
            name = "message.close" if prop == "close-opacity" else f"message.{prop}"
            return Track(self, prop, value, timing(name, ms(TOKENS["defaultDuration"]),
                                                   TOKENS["defaultEasing"]), self.update)
        self._tracks = {
            "opacity": track("opacity", 1.0),
            "color": track("color", s.color),
            "background": track("background", s.background),
            "box-shadow": track("box-shadow", s.ring),
            "close-opacity": track("close-opacity", float(TOKENS["closeOpacity"])),
        }
        self._fade_run = LateRun(self, timing("message.fade", FADE["duration"], FADE["easing"]),
                                 self._fade_step, self._fade_finished)
        self._resize_to_layout()
        if self.follows_layout():
            self.resize(self.sizeHint())    # a message with no layout around it has its own size
        self._place_children()
        self._auto_name = ""
        self._update_accessible()
        self._ready = True

    # -- content -------------------------------------------------------------------
    def text(self) -> str:
        """The paragraph (``""``: none)."""
        return self._args["text"]

    def header(self) -> str:
        """The header (``""``: none)."""
        return self._args["header"]

    def items(self) -> tuple[str, ...]:
        """The list items (``()``: no list)."""
        return self._args["items"]

    def set_text(self, text: str) -> None:
        """Change the paragraph in place (``""`` removes it); see ``_set_content``."""
        self._set_content(text=str(text))

    def set_header(self, header: str) -> None:
        """Change the header in place (``""`` removes it); see ``_set_content``."""
        self._set_content(header=str(header))

    def set_items(self, items) -> None:
        """Change the list items in place (an empty sequence removes the list)."""
        if isinstance(items, str):
            raise TypeError("items is a sequence of strings, not one string")
        self._set_content(items=tuple(items))

    def _set_content(self, **change) -> None:
        """Lay the message out again for the new content, in place: no widget is created or
        destroyed, a fade or a colour transition goes on, a hidden message stays hidden and
        the focus does not move. The same value is a no-op. The layout is told (``_invalidate``,
        so ``updateGeometry()``), and the accessible name follows the content."""
        if all(self._args[k] == v for k, v in change.items()):
            return
        self._args.update(change)
        if "text" in change and self._label is not None:
            self._sync_label()
        self._relayout_in_place()
        self._update_accessible()

    def _relayout_in_place(self) -> None:
        """The content changed: forget the cached hints, size a free message, lay out again."""
        self._invalidate()                       # first: relayout() reads the cached hints
        if self.follows_layout() and not self._in_a_layout():
            self.resize(self.sizeHint())         # as the constructor sizes a free message
        self.relayout()
        self.update()

    # -- the options: a content widget, and a text that a label draws -------------------
    def content(self) -> QWidget | None:
        return self._content

    def set_content(self, widget: QWidget | None) -> None:
        """Put ``widget`` inside the box, under the text, or remove the content with None. The
        message does not delete a widget that it removes. A widget that is hidden takes no
        place, and the message lays itself out again when the widget is shown or hidden or
        changes its layout."""
        if widget is self._content:
            return
        if self._content is not None:
            self._content.hide()
            self._content.setParent(None)
            let_go_after_event(self._content)
        self._content = None
        if widget is not None:
            self._adopt(widget)
        self._relayout_in_place()

    def _adopt(self, widget: QWidget) -> None:
        # setParent hides a widget: it is shown again unless the caller had hidden it
        hidden = widget.isHidden() and widget.testAttribute(
            Qt.WidgetAttribute.WA_WState_ExplicitShowHide)
        widget.setParent(self)
        if not hidden:
            widget.show()
        self._content = widget

    def _widget_present(self) -> bool:
        return self._content is not None and not self._content.isHidden()

    def event(self, event) -> bool:
        # A child that is shown, hidden or calls updateGeometry() (the label, a content widget,
        # or the layout of a content widget) asks its parent, this message, to lay out again.
        if (event.type() == QEvent.Type.LayoutRequest and self._ready and not self._placing
                and (self._content is not None or self._label is not None)):
            self._relayout_in_place()
        return super().event(event)

    def showEvent(self, event) -> None:  # noqa: N802
        # A child that changed while the message was hidden posted no request. An
        # unchanged child must not start a new layout of the whole page (#108).
        has_child = self._content is not None or self._label is not None
        if has_child and self._child_changed():
            self._relayout_in_place()
        super().showEvent(event)

    def _child_changed(self) -> bool:
        """A child can change its height at a narrow width but not at the current one.
        Check the widths used for the size hints too: Qt can still use those hints."""
        measures = self._measures()
        for widths in ("text_widths", "widget_widths"):
            if measures.get(widths) != self._hints.get(widths):
                return True
        for w, h in self._hints.get("text_heights", {}).items():
            if "text_height" not in measures or self._text_height(w) != h:
                return True
        for w, h in self._hints.get("widget_heights", {}).items():
            if "widget_height" not in measures or self._widget_size(w) != (w, h):
                return True
        return False

    def _label_colour(self, kind: str) -> QColor:
        """The text colour of a paragraph: ``messageTextOpacity`` of the type's colour over its
        background (a label has no opacity of its own)."""
        s = resolve(kind)
        k = float(TOKENS["messageTextOpacity"])
        mix = [s.color.redF() * k + s.background.redF() * (1 - k),
               s.color.greenF() * k + s.background.greenF() * (1 - k),
               s.color.blueF() * k + s.background.blueF() * (1 - k)]
        return QColor.fromRgbF(*mix)

    def _sync_label(self) -> None:
        # a line is as tall as the painted text's: the line box of message.css, in whole px
        line = lu_round(LINE_HEIGHT_EM * px(TOKENS[self._args["size"]]))
        self._label.setText(label_html(self._args["text"], self._rich, line,
                                       EXTRA_TOKENS["linkColor"], line_px=True))

    def _text_widths(self) -> tuple[float, float]:
        """The (min, max) content width of the text a label draws, from the words the user reads.
        The label measures its text itself (unhinted, and the bold words bold): the max is never
        less than it needs for the text on one line."""
        f = px(TOKENS[self._args["size"]])
        lines = plain_text(self._args["text"], self._rich).split("\n")
        needs = _label_widths.get((self._label.text(), font_key(f, 400)),
                                  lambda: _one_line_width(self._label))
        # a label breaks a word that is wider than its line (a path), so the min-content width
        # is one character's, not the word's
        return (max(min_content(line, f, 400, overflow_wrap="anywhere") for line in lines),
                max(needs, *(text_width(line, f, 400) for line in lines)))

    def _text_height(self, width: float) -> float:
        # (the width is a difference of floats: 18 px may come as 17.999999999999996)
        w = max(1, int(width + 1e-6))
        h = float(self._label.heightForWidth(w))
        self._hints.setdefault("text_heights", {}).setdefault(w, h)
        return h

    def _widget_size(self, width: float) -> tuple[int, float]:
        """Width asked and height needed. One answer for all widths if the widget does not wrap."""
        item = QWidgetItem(self._content)
        if item.hasHeightForWidth():
            w = max(1, int(width))
            return w, float(max(0, item.heightForWidth(w)))
        return 0, float(max(0, item.sizeHint().height()))

    def _widget_height(self, width: float) -> float:
        w, h = self._widget_size(width)
        self._hints.setdefault("widget_heights", {}).setdefault(w, h)
        return h

    def _measures(self) -> dict:
        """What ``layout`` needs of the label and the content widget, as its keywords."""
        out: dict = {}
        if self._label is not None and self._args["text"]:
            out["text_widths"] = self._text_widths()
            out["text_height"] = self._text_height
        if self._widget_present():
            c = self._content
            item = QWidgetItem(c)       # the answers a layout would get: they count setFixedWidth
            out["widget_widths"] = (float(item.minimumSize().width()),
                                    float(item.sizeHint().width()))
            out["widget_height"] = self._widget_height
        # Remember what the layout was told until _invalidate clears the hints.
        # Always ask the child again, even when those widths are known.
        if self._content is not None or self._label is not None:
            self._hints.setdefault("text_widths", out.get("text_widths"))
            self._hints.setdefault("widget_widths", out.get("widget_widths"))
        return out

    def _place_children(self) -> None:
        """Put the label on the text block and the content widget on the widget block."""
        self._placing = True
        try:
            lay = self._layout
            if self._label is not None:
                block = lay.block("text")
                if block is None:
                    self._label.hide()
                else:
                    self._label.setGeometry(round(block.x), round(block.y), round(block.w),
                                            round(block.h))
                    self._label.show()
            block = lay.block("widget")
            if block is not None and self._widget_present():
                self._content.setGeometry(round(block.x), round(block.y), round(block.w),
                                          round(block.h))
            if self._close_button is not None:
                self._close_button.setGeometry(lay.close.toAlignedRect())
        finally:
            self._placing = False

    def _in_a_layout(self) -> bool:
        """Whether a layout of the parent window manages this widget (and so sizes it)."""
        return in_a_layout(self)

    def _update_accessible(self) -> None:
        """The accessible name is the header, the paragraph and the items, in reading order
        (``QWidget.setAccessibleName`` itself sends the ``NameChanged`` event). A name the
        application chose is left alone."""
        parts = [s for s in (self._args["header"], self._args["text"], *self._args["items"])
                 if s]
        name = ""
        for part in parts:
            name += part if not name else (" " if name[-1] in ".!?:;。！？：；" else ". ") + part
        current = self.accessibleName()
        if name != current and current in ("", self._auto_name):
            self._auto_name = name
            self.setAccessibleName(name)

    # -- state ---------------------------------------------------------------------
    def phase(self) -> str:
        """'visible', 'out' (fading out), 'hidden' (`display: none`) or 'in' (fading in)."""
        return self._phase

    def state(self) -> str:
        """'default', 'hover-close', 'dismiss' (fading out), 'show' (fading in) or 'hidden'."""
        if self._phase != "visible":
            return {"out": "dismiss", "in": "show", "hidden": "hidden"}[self._phase]
        return "hover-close" if self._close_hover else "default"

    def style_now(self) -> MessageStyle:
        return resolve(self.kind)

    def close_hovered(self) -> bool:
        return self._close_hover

    def close_focused(self) -> bool:
        """Whether the keyboard is on the close icon (only with ``focusable_close``)."""
        return self._close_button is not None and self._close_button.hasFocus()

    def set_close_name(self, name: str) -> None:
        """What a screen reader says for the close icon (only with ``focusable_close``)."""
        if self._close_button is not None:
            self._close_button.setAccessibleName(str(name))

    def track(self, prop: str) -> Track:
        return self._tracks[prop]

    def tracks(self) -> list[Track]:
        return list(self._tracks.values())

    def animations(self) -> list:
        return [t.anim for t in self._tracks.values()] + [self._fade]

    @property
    def _fade(self):
        """The animation of the fade. (It is made at its first use: only stop it with ``halt``.)"""
        return self._fade_run.anim

    def fade_opacity(self) -> float:
        return self._fade_value

    def set_kind(self, kind: str) -> None:
        """Change the type: colour, background and the ring transition over 0.1 s."""
        s = resolve(kind)
        self.kind = kind
        self._tracks["color"].retarget(s.color)
        self._tracks["background"].retarget(s.background)
        self._tracks["box-shadow"].retarget(s.ring)
        if self._label is not None:         # the text does not go through the 0.1 s transition
            set_label_colour(self._label, self._label_colour(kind), EXTRA_TOKENS["linkColor"])
        self.update()

    def set_opacity(self, value: float) -> None:
        self._tracks["opacity"].retarget(float(value))

    def layout(self) -> Layout:
        return self._layout

    def box_height(self) -> float:
        return self._layout.height

    # -- dismissal (transition('fade')) --------------------------------------------------
    def dismiss(self) -> None:
        """`$(message).transition('fade')`: a visible message fades out, a hidden one fades in;
        asked while it is fading, the toggle is queued behind the running fade."""
        if self._phase in ("out", "in"):
            self._queued += 1
            return
        self._begin("out" if self._phase == "visible" else "in")

    def hide_now(self) -> None:
        """`transition('hide')`: `display: none` at once, with no fade."""
        self._fade_run.halt()
        self._queued = 0
        self._phase = "hidden"
        self._fade_value = 0.0
        self.hide()

    def show_now(self) -> None:
        """`transition('show')`: visible at once, with no fade."""
        self._fade_run.halt()
        self._queued = 0
        self._phase = "visible"
        self._fade_value = 1.0
        self.show()
        self.update()

    def _begin(self, direction: str) -> None:
        self._fade_run.halt()
        self._phase = direction
        self._fade_dir = direction
        self._fade_value = 1.0 if direction == "out" else 0.0
        self.show()
        self._fade.setCurrentTime(0)
        self._fade.start()
        self.update()

    def _fade_step(self, value) -> None:
        if self._phase not in ("out", "in"):
            return   # no fade is running (a driver may still seek the idle animation)
        p = float(value)
        self._fade_value = 1.0 - p if self._fade_dir == "out" else p
        self.update()

    def _fade_finished(self) -> None:
        if self._phase == "out":
            self._phase = "hidden"
            self._fade_value = 0.0
            self.hide()
            self.closed.emit()
        elif self._phase == "in":
            self._phase = "visible"
            self._fade_value = 1.0
        self.update()
        if self._queued:
            self._queued -= 1
            self.dismiss()

    # -- geometry --------------------------------------------------------------------
    def _resize_to_layout(self) -> None:
        lay = self._layout
        if not self.follows_layout():
            self.setFixedSize(snap(lay.width), snap(lay.height))
        # else: the width is the layout's and so is the height (heightForWidth)

    def _layout_in(self, width: float | None) -> Layout:
        """The layout when the container gives the box ``width`` (None: the natural width). A
        compact message is an inline-block: it takes the container's width only down from its
        max-content, and not below its min-content."""
        args = dict(self._args)
        if width is not None and self.follows_layout():
            lo, hi = self._content_widths()
            if args["compact"]:
                width, args["compact"] = min(max(width, lo), hi), False
            args["width"] = max(width, lo)
        return layout(**args, **self._measures())

    def _natural(self) -> Layout:
        """The layout at the natural (max-content) width, whatever the geometry is now."""
        if "natural" not in self._hints:
            self._hints["natural"] = layout(**{**self._args, "width": None}, **self._measures())
        return self._hints["natural"]

    def natural_width(self) -> float:
        return self._natural().width

    def min_layout_width(self) -> float:
        """The min-content width: the widest unbreakable word plus the padding and the icon."""
        if "min" not in self._hints:
            self._hints["min"] = self._content_widths()[0]
        return self._hints["min"]

    def _content_widths(self) -> tuple[float, float]:
        m = self._measures()
        return content_widths(*(self._args[k] for k in ("header", "text", "items", "icon", "size")),
                              text_widths=m.get("text_widths"),
                              widget_widths=m.get("widget_widths"))

    def relayout(self) -> None:
        self._layout = self._layout_in(self._width)
        self._resize_to_layout()
        self._place_children()

    def _invalidate(self) -> None:
        """Forget the cached size hints and tell the layout the message's hints changed
        (``updateGeometry()``); for whatever changes the content or the size."""
        self._hints.clear()
        self.updateGeometry()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return self.follows_layout()

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        """The height of a ``width=None`` message ``width`` px wide (its text wrapped to it)."""
        if not self.follows_layout():
            return snap(self._layout.height)
        key = ("hfw", width)
        if key not in self._hints:
            m = self.margins
            box = self.box_width_in(float(width) - m[1] - m[3])
            self._hints[key] = snap(self._layout_in(box).height)
        return self._hints[key]

    def sizeHint(self) -> QSize:  # noqa: N802
        if not self.follows_layout():
            return QSize(snap(self._layout.width), snap(self._layout.height))
        return QSize(snap(self.width_hint()), snap(self._natural().height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        if not self.follows_layout():
            return self.sizeHint()
        return QSize(snap(self.min_layout_width()), snap(self._natural().height))

    def box_dict(self) -> dict:
        lay = self._layout
        return {"x": 0.0, "y": 0.0, "width": lay.width, "height": lay.height}

    def part_rects(self) -> dict[str, QRectF]:
        """Named parts' border boxes in this widget's coordinates (the reference's rects)."""
        lay = self._layout
        out: dict[str, QRectF] = {}
        for b in lay.blocks:
            out[b.name] = QRectF(b.x, b.y, b.w, b.h)
        if lay.icon is not None:
            out["icon"] = lay.icon
        if lay.content is not None:
            out["content"] = lay.content
        if lay.close is not None:
            out["close"] = lay.close
        return out

    def header_colour(self) -> QColor:
        return self.style_now().header_color

    # -- input -----------------------------------------------------------------------
    def _set_close_hover(self, on: bool) -> None:
        if on != self._close_hover:
            self._close_hover = on
            self._tracks["close-opacity"].retarget(
                CLOSE_HOVER_OPACITY if on else float(TOKENS["closeOpacity"]))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        c = self._layout.close
        self._set_close_hover(c is not None and self._phase == "visible"
                              and c.contains(event.position()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._set_close_hover(False)
        super().leaveEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        box = QRectF(0, 0, snap(self._layout.width), snap(self._layout.height))
        if event.button() == Qt.MouseButton.LeftButton and box.contains(event.position()):
            c = self._layout.close
            if c is not None and c.contains(event.position()):
                self._close_clicked()
            else:
                self.clicked.emit()
        super().mouseReleaseEvent(event)

    def _close_clicked(self) -> None:
        """A click on the close icon. During the fade it is queued, and brings the message back, as in
        Fomantic: that is not a close."""
        closes = self._phase == "visible"
        self.dismiss()
        if closes:
            self.closeClicked.emit()    # (after dismiss(): a handler can call hide_now())
        self.clicked.emit()

    def _close_pressed(self) -> None:
        """The keyboard or a screen reader pressed the close icon: nothing while the message fades."""
        if self._phase == "visible":
            # (Space goes up in a handler of Qt, and a screen reader's press comes from a timer: neither
            # holds the window, and a slot of closeClicked can drop it before ``clicked``)
            let_go_after_event(self)
            self._close_clicked()

    # -- painting --------------------------------------------------------------------
    def _paint_message(self, p: QPainter, exposed: Exposed) -> None:
        lay, s = self._layout, self.style_now()
        T = TOKENS
        bg = self._tracks["background"].value
        fg = self._tracks["color"].value
        ring = self._tracks["box-shadow"].value
        # the box is the layout's: the widget may be taller (a layout that gave it more room)
        # or, for a compact message, wider than the box
        rect = QRectF(0, 0, snap(lay.width), snap(lay.height))
        r = s.radius
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        bwid = px(T["borderWidth"])
        flat = flat_rect(rect, r, bwid)
        if exposed.within(flat):
            p.fillRect(flat, bg)
        else:
            p.fillPath(rounded(rect, r), bg)
            p.fillPath(rounded(rect, r).subtracted(
                rounded(rect.adjusted(bwid, bwid, -bwid, -bwid), max(r - bwid, 0.0))), ring)
        f = lay.f
        for b in lay.blocks:
            # (as wide as the message: a list item's bullet is left of its block)
            if not exposed.meets(QRectF(0.0, b.y, self.width(), b.h), b.font_px):
                continue
            is_header = b.name == "header"
            col = QColor(s.header_color if is_header else fg)
            if is_header and self.kind == "default":
                col = QColor(fg)
            p.setFont(font(b.font_px, b.weight))
            opacity = float(T["messageTextOpacity"]) if b.name == "text" else \
                float(T["listOpacity"]) if is_item(b.name) else 1.0
            p.setOpacity(opacity)
            p.setPen(col)
            y = b.y
            for line_text in b.lines:
                draw_text(p, QPointF(b.x, baseline(y, b.line, b.font_px, b.weight)), line_text)
                y += b.line
            if is_item(b.name):
                # li::before { content: "•"; position: absolute; left: -1em } at the line's top
                draw_text(p, QPointF(b.x - px(T["listItemIndent"]) / px(T["emSize"]) * f,
                                     baseline(b.y, b.line, f, 400)), "•")
        p.setOpacity(1.0)
        if lay.icon is not None:
            size = round(lay.icon_font)
            p.setOpacity(float(T["iconOpacity"]))
            _icon.draw(p, QPointF(round(lay.icon.center().x() - size / 2),
                                  round(lay.icon.center().y() - size / 2)),
                       self._args["icon"], size, fg)
            p.setOpacity(1.0)
        if lay.close is not None:
            size = round(f)
            p.setOpacity(self._tracks["close-opacity"].value)
            _icon.draw(p, QPointF(round(lay.close.center().x() - size / 2),
                                  round(lay.close.center().y() - size / 2)), "close", size, fg)
            p.setOpacity(1.0)
            if self.close_focused():
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(colour(EXTRA_TOKENS["focusRingColor"]), 1.0))
                p.drawRoundedRect(QRectF(lay.close.toAlignedRect()).adjusted(-1.5, -1.5, 1.5, 1.5), 3, 3)

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        opacity = self._tracks["opacity"].value
        if self._phase == "visible" and opacity >= 1.0:
            p = open_painter(self)
            self._paint_message(p, Exposed(event.region()))
            p.end()
            return
        # a fading or translucent message is one layer composited at its opacity
        p = open_painter(self)
        layer = Layer(p, self.size())
        self._paint_message(layer.painter, Exposed(event.region()))
        p.setOpacity(opacity * (1.0 if self._phase == "visible" else self._fade_value))
        layer.draw()
        p.end()


def declared_transitions(widget: Message) -> list[dict]:
    """The message's transition timing (root and close icon), read back from the live tracks."""
    key = {"opacity": "opacity", "color": "color", "background": "background",
           "box-shadow": "box-shadow"}
    out = []
    for spec in TRANSITIONS:
        track = widget.track("close-opacity" if spec["part"] == "close" else key[spec["property"]])
        curve = track.anim.easingCurve()
        d = {"property": spec["property"], "duration_ms": float(track.anim.duration()),
             "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
             "bezier": bezier_of(curve)}
        if spec["part"]:
            d["part"] = spec["part"]
        out.append(d)
    return out
