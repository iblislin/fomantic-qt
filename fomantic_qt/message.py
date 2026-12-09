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

Not ported: `attached`, `floating`, `icon` messages with an `.icons` stack or a
loading icon, the other colours, `inverted`, `centered`, `right aligned`,
messages in a dropdown menu, several paragraphs, a `hidden` / `visible` class
API, and the `.ui.message > :first-child` rules for a message that starts with
a list of its own.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, LayoutWidth, Shadow, baseline, draw_text, font,
                              rounded, text_width)
from fomantic_qt._css import CssPx, Track, bezier_of, colour, easing_curve, ms, px, mark_px
from fomantic_qt._snap import snap_edge
from fomantic_qt._textflow import lu_floor, lu_round, wrap

__all__ = ["Message", "TOKENS", "TRANSITIONS", "KINDS", "SIZES", "FADE", "ICON_ADVANCE_EM",
           "resolve", "layout", "parse_shadows", "declared_transitions"]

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

# message.css literals that are no LESS variable.
CLOSE_HOVER_OPACITY = 1.0          # `.ui.message > .close.icon:hover { opacity: 1 }`
ICON_WIDTH_EM = 1.18               # icon.css `i.icon { width: 1.18em }` (the close icon)
# `.ui.icon.message > i.icon:not(.close)` is `width: auto`: the glyph's advance. Measured in the
# pinned reference for Fomantic's `inbox` glyph (Font Awesome): width = round(1.125 x font px)
# at 33 - 72 px (37, 41, 44, 47, 54, 61, 68, 81 px).
ICON_ADVANCE_EM: dict[str, float] = {"inbox": 1.125}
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


def layout(header: str = "", text: str = "", items: tuple[str, ...] = (), icon: str | None = None,
           closable: bool = False, size: str = "medium", compact: bool = False,
           width: float | None = 300.0) -> Layout:
    """The message's geometry (CSS px, as laid out) for the given content; ``width=None``:
    the shrink-to-fit width (the widest block's max-content, as a compact message)."""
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
        icon_w = math.floor(ICON_ADVANCE_EM[icon] * icon_font + 0.5)
        icon_gap = px(T["iconDistance"]) / em * icon_font
    side = icon_w + icon_gap

    spec = ([("header", header)] if header else []) + ([("text", text)] if text else []) + \
           [("item", s) for s in items]
    if compact or width is None:
        # inline-block: shrinks to the widest max-content of its blocks
        w = 0.0
        for kind, s in spec:
            w = max(w, text_width(s, hf, 700) if kind == "header" else
                    text_width(s, f, 400) + (indent if kind == "item" else 0.0))
        total_w = w + side + 2 * pad_h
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
                lines = wrap(s, inner_w, f, 400)
                mt = hp_gap if prev == "header" else (0.0 if first else p_margin)
                flow.append(Block("text", 0, 0, inner_w, len(lines) * line, lines, f, 400, mt,
                                  0.0 if last else p_margin, line))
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


def is_item(name: str) -> bool:
    """A list item block (`li1`, `li2`, ...), as opposed to the list (`list`)."""
    return name.startswith("li") and name[2:].isdigit()


# -- the widget ------------------------------------------------------------------------

class Message(BoxWidget):
    """`.ui.message`; see the module docstring.

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``).
    A compact message shrinks to its content whatever the width."""

    _width = LayoutWidth()

    closed = Signal()      # the fade out has finished (the message is `display: none`)
    clicked = Signal()     # a click inside the box

    def __init__(self, header: str = "", text: str = "", items: tuple[str, ...] = (),
                 icon: str | None = None, closable: bool = False, kind: str = "default",
                 size: str = "medium", compact: bool = False, width: float | None = 300.0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        if kind not in KINDS:
            raise ValueError(f"unknown message type {kind!r}")
        if size not in SIZES:
            raise ValueError(f"unknown message size {size!r}")
        if icon is not None and icon not in ICON_ADVANCE_EM:
            raise ValueError(f"no glyph advance known for icon {icon!r}")
        if icon is not None and icon not in _icon.PHOSPHOR:
            raise ValueError(f"no Phosphor glyph mapped for icon {icon!r}")
        self._args = dict(header=header, text=text, items=tuple(items), icon=icon,
                          closable=closable, size=size, compact=compact, width=width)
        self._width = width
        self.kind, self.size_name = kind, size
        self._layout = layout(**self._args)
        s = resolve(kind)
        self._phase = "visible"
        self._queued = 0
        self._close_hover = False
        self._fade_dir = "out"
        self._fade_value = 1.0
        self.setMouseTracking(True)

        def track(prop, value):
            return Track(self, prop, value, ms(TOKENS["defaultDuration"]),
                         TOKENS["defaultEasing"], self.update)
        self._tracks = {
            "opacity": track("opacity", 1.0),
            "color": track("color", s.color),
            "background": track("background", s.background),
            "box-shadow": track("box-shadow", s.ring),
            "close-opacity": track("close-opacity", float(TOKENS["closeOpacity"])),
        }
        self._fade = QVariantAnimation(self)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setDuration(FADE["duration"])
        self._fade.setEasingCurve(easing_curve(FADE["easing"]))
        self._fade.valueChanged.connect(self._fade_step)
        self._fade.finished.connect(self._fade_finished)
        self._resize_to_layout()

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

    def track(self, prop: str) -> Track:
        return self._tracks[prop]

    def tracks(self) -> list[Track]:
        return list(self._tracks.values())

    def animations(self) -> list:
        return [t.anim for t in self._tracks.values()] + [self._fade]

    def fade_opacity(self) -> float:
        return self._fade_value

    def set_kind(self, kind: str) -> None:
        """Change the type: colour, background and the ring transition over 0.1 s."""
        s = resolve(kind)
        self.kind = kind
        self._tracks["color"].retarget(s.color)
        self._tracks["background"].retarget(s.background)
        self._tracks["box-shadow"].retarget(s.ring)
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
        self._fade.stop()
        self._queued = 0
        self._phase = "hidden"
        self._fade_value = 0.0
        self.hide()

    def show_now(self) -> None:
        """`transition('show')`: visible at once, with no fade."""
        self._fade.stop()
        self._queued = 0
        self._phase = "visible"
        self._fade_value = 1.0
        self.show()
        self.update()

    def _begin(self, direction: str) -> None:
        self._fade.stop()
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
        if self.follows_layout():
            self.setFixedHeight(snap(lay.height))       # the width is the layout's
        else:
            self.setFixedSize(snap(lay.width), snap(lay.height))

    def natural_width(self) -> float:
        return layout(**{**self._args, "width": None}).width

    def relayout(self) -> None:
        self._args["width"] = self._width
        self._layout = layout(**self._args)
        self._resize_to_layout()

    def sizeHint(self) -> QSize:  # noqa: N802
        w = self._layout.width if not self.follows_layout() else self.width_hint()
        return QSize(snap(w), snap(self._layout.height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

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

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton \
                and QRectF(self.rect()).contains(event.position()):
            c = self._layout.close
            if c is not None and c.contains(event.position()):
                self.dismiss()
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # -- painting --------------------------------------------------------------------
    def _paint_message(self, p: QPainter) -> None:
        lay, s = self._layout, self.style_now()
        T = TOKENS
        bg = self._tracks["background"].value
        fg = self._tracks["color"].value
        ring = self._tracks["box-shadow"].value
        rect = QRectF(0, 0, self.width(), self.height())
        r = s.radius
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.fillPath(rounded(rect, r), bg)
        bwid = px(T["borderWidth"])
        p.fillPath(rounded(rect, r).subtracted(
            rounded(rect.adjusted(bwid, bwid, -bwid, -bwid), max(r - bwid, 0.0))), ring)
        f = lay.f
        for b in lay.blocks:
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
            img = _icon.render(self._args["icon"], size, fg)
            p.setOpacity(float(T["iconOpacity"]))
            p.drawImage(QPointF(round(lay.icon.center().x() - size / 2),
                                round(lay.icon.center().y() - size / 2)), img)
            p.setOpacity(1.0)
        if lay.close is not None:
            size = round(f)
            img = _icon.render("close", size, fg)
            p.setOpacity(self._tracks["close-opacity"].value)
            p.drawImage(QPointF(round(lay.close.center().x() - size / 2),
                                round(lay.close.center().y() - size / 2)), img)
            p.setOpacity(1.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        opacity = self._tracks["opacity"].value
        if self._phase == "visible" and opacity >= 1.0:
            p = QPainter(self)
            self._paint_message(p)
            p.end()
            return
        # a fading or translucent message is one layer composited at its opacity
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = QPainter(layer)
        self._paint_message(lp)
        lp.end()
        p = QPainter(self)
        p.setOpacity(opacity * (1.0 if self._phase == "visible" else self._fade_value))
        p.drawImage(0, 0, layer)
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
