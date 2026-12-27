# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.segment`: default, basic, raised, stacked, padded, vertical, and the
`top attached` / `bottom attached` default segment, each also with one of the 13 colours
(`ui red segment`: a line of 2 px on top).

Fomantic declares no transition or animation for these variants (only the
unported `.loading` state animates), so there is no transition table.

A segment is a block: its width is the container's. ``Segment(width=...)``
sets the border-box width; its height follows the text (one line) and the
padding. The widget is larger than the border box by ``PAINT_OUTSET`` on
every side so the outer shadows and the stacked page can paint there. ``flush=True`` limits that
room to what the segment's own shadow draws (see ``Segment``).

A segment holds one line of text (``text``) or a layout: ``content_layout`` is a vertical
layout inside the segment's borders and padding, for any child widgets. An attached segment
(`ui top attached segment`, `ui bottom attached segment`) overhangs its container by a border
on each side (`margin: 0 -1px; width: calc(100% + 2px)`): its widget is 2 px narrower than a
plain segment's, so a container that gives both the same cell width gets the overhang.

A placeholder segment (`ui placeholder segment`, ``Segment(variant="placeholder")``: the
empty-state block) is a flex column: a light box at least 18rem tall whose content is centred
vertically, an icon header (``set_header``), buttons or other widgets below it
(``add_action`` / ``add_actions`` / ``add_content``). Its ``content_layout`` is a
``PlaceholderLayout``: it centres the content, caps an action at 15rem, wraps a row of
actions and gives the box the height its content needs at the width it is given (a layout
that asks for ``heightForWidth`` gets it). It combines with the variants whose rules come
after the placeholder's in segment.css (`basic`, `raised`, `stacked`, `padded`, `top attached`,
`bottom attached`); `vertical`, `disabled`, `inverted` and the other types are not ported.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QLayout, QVBoxLayout, QWidget, QWidgetItem

from fomantic_qt._alive import let_go_after_event
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import header as _header
from fomantic_qt._box import (Box, BoxWidget, Exposed, LayoutWidth, Shadow, baseline, draw_text, font,
                              inner_radii, inset_shadow as _inset_shadow, lengths_of, paint_box,
                              rounded, text_width)
from fomantic_qt._css import colour, px, mark_px
from fomantic_qt.config import root_px

__all__ = ["Segment", "PlaceholderLayout", "TOKENS", "VARIANTS", "COLOURS", "resolve",
           "PAINT_OUTSET", "shadow_reach"]

VARIANTS = ("default", "basic", "raised", "stacked", "padded", "vertical", "placeholder")
COLOURS = ("red", "orange", "yellow", "olive", "green", "teal", "blue", "violet", "purple", "pink",
           "brown", "grey", "black")
ATTACHED = (None, "top", "bottom")
PAINT_OUTSET = 18  # px: raised's 10px blur (3 sigma = 15) + 2px offset, rounded up

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "fontSize": "14px",
    "lineHeight": "19.999px",          # 1.4285em
    "textColor": "rgba(0, 0, 0, 0.87)",
    "background": "#ffffff",
    "borderWidth": "1px",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "boxShadow": "0px 1px 2px 0px rgba(34, 36, 38, 0.15)",
    "verticalPadding": "14px",         # 1em
    "horizontalPadding": "14px",       # 1em
    "borderRadius": "4px",             # 0.28571429rem
    "raisedBoxShadow": "0px 2px 4px 0px rgba(34, 36, 38, 0.12), "
                       "0px 2px 10px 0px rgba(34, 36, 38, 0.15)",
    "stackedHeight": "6px",
    "stackedPageBackground": "rgba(0, 0, 0, 0.03)",
    "stackedPadding": "19.6px",        # 1em + 0.4em
    "stackedBorderColor": "rgba(34, 36, 38, 0.15)",
    "paddedSegmentPadding": "21px",    # 1.5em
    "solidBorderColor": "#d4d4d5",     # the border of an attached segment
    "attachedBottomBoxShadow": "0px 2px 1px -1px rgba(34, 36, 38, 0.15)",   # @bottomShadow
    "attachedHorizontalOffset": "-1px",
    # `.ui.placeholder.segment`
    "placeholderBackground": "#f9fafb",                       # @offWhite
    "placeholderBorderColor": "rgba(34, 36, 38, 0.15)",
    "placeholderBoxShadow": "0px 2px 25px 0px rgba(34, 36, 38, 0.05) inset",
    "placeholderMinHeight": "252px",                          # 18rem
    "placeholderContentMaxWidth": "210px",                    # 15rem
    # between inline actions: `0 @5px 0 0`, and @5px is 5/14 rem
    "placeholderContentInlineButtonMargin": "0 0.35714286rem 0 0",
    # the coloured line on top (`ui red segment`)
    "coloredBorderSize": "2px",
    "red": "#db2828", "orange": "#f2711c", "yellow": "#fbbd08", "olive": "#b5cc18",
    "green": "#21ba45", "teal": "#00b5ad", "blue": "#2185d0", "violet": "#6435c9",
    "purple": "#a333c8", "pink": "#e03997", "brown": "#a5673f", "grey": "#767676",
    "black": "#1b1c1d",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "borderWidth", "boxShadow", "raisedBoxShadow", "stackedHeight",
        "attachedBottomBoxShadow", "attachedHorizontalOffset", "placeholderBoxShadow",
        "coloredBorderSize")
_parse_colour = colour      # (`resolve` has a parameter of this name)

_STACKED_OFFSET = 3.0  # `bottom: -3px`, a literal in segment.less: CSS px, not scaled


@dataclass
class Page:
    """The stacked variant's ::after: a strip hanging below the bottom edge."""
    height: float
    offset: float  # how far its bottom edge sits below the padding box
    background: QColor
    border_width: float
    border_color: QColor


@dataclass
class SegmentStyle:
    box: Box
    page: Page | None
    overhang: float = 0.0   # px the border box sticks out of the container on each side
    min_height: float = 0.0  # `min-height` of the border box (a placeholder segment's 18rem)


def shadows(value: str) -> list[Shadow]:
    """'x y blur spread rgba(...) [inset], ...' (px lengths) -> [Shadow]."""
    out = []
    for part in value.split("),"):
        part = part.strip()
        if not part:
            continue
        inset = part.endswith(" inset")
        part = part.removesuffix(" inset").strip()
        if not part.endswith(")"):
            part += ")"
        lengths, col = part[:part.index("rgb")].split(), part[part.index("rgb"):]
        x, y, blur, spread = (px(v) for v in lengths)
        out.append(Shadow(x, y, blur, spread, colour(col), inset))
    return out


def resolve(variant: str = "default", first: bool = True, attached: str | None = None,
            follows_attached: bool = False, placeholder: bool = False,
            colour: str | None = None) -> SegmentStyle:
    """segment.css's cascade for one variant, flattened: see ``_resolve_plain``, and the colour.

    ``colour``: one of ``COLOURS``. `.ui.ui.ui.ui.ui.red.segment:not(.inverted) { border-top: 2px
    solid #db2828 }` is more specific than every other rule for a border, so the line is there in
    each form: also in a `basic` or a first `vertical` segment, which have no other border, and in
    an attached one that follows an attached element."""
    if colour is not None and colour not in COLOURS:
        raise ValueError(f"unknown segment colour {colour!r}")
    style = _resolve_plain(variant, first, attached, follows_attached, placeholder)
    if colour is not None:
        b = style.box
        b.side_colors = (_parse_colour(TOKENS[colour]), *b.border_colors[1:])
        b.border_width = (px(TOKENS["coloredBorderSize"]), *b.border_width[1:])
    return style


def _resolve_plain(variant: str, first: bool, attached: str | None, follows_attached: bool,
                   placeholder: bool) -> SegmentStyle:
    """The cascade without a colour.

    ``first``: the segment is its parent's first child (`.ui.vertical.segment
    :first-child` drops the top border; a widget cannot see its siblings).

    ``attached``: ``"top"`` or ``"bottom"`` (the default segment only). ``follows_attached``:
    the previous sibling is an attached element (`.ui.attached + .ui.attached.segment:not(.top)
    { border-top: none }`; only a non-top segment is affected).

    ``placeholder``: `ui placeholder segment` on top of the variant (``variant="placeholder"``
    is the same with the default one). Its rules sit before `basic`, `raised`, `stacked`,
    `padded` and `attached` in segment.css and at the same specificity, so each of those
    replaces what it sets itself (basic: background and shadow; raised and attached: shadow;
    stacked and padded: padding; attached: border colour) and the placeholder keeps the rest.
    `vertical` comes before it, so the cascade would give a box without borders but with the
    placeholder's background, shadow and padding: not ported.
    """
    T = TOKENS
    if variant == "placeholder":
        variant, placeholder = "default", True
    if variant not in VARIANTS:
        raise ValueError(f"unknown segment variant {variant!r}")
    if attached not in ATTACHED:
        raise ValueError(f"unknown attached position {attached!r}")
    if attached and variant != "default":
        raise ValueError(f"only the default segment can be attached, not {variant!r}")
    if placeholder and variant == "vertical":
        raise ValueError("a vertical placeholder segment is not ported")
    text = colour(T["textColor"])
    bw = px(T["borderWidth"])
    border = colour(T["borderColor"])
    vp, hp = px(T["verticalPadding"]), px(T["horizontalPadding"])
    box = Box(background=colour(T["background"]), color=text, padding=(vp, hp, vp, hp),
              border_width=(bw, bw, bw, bw), border_color=border,
              radius=px(T["borderRadius"]), shadows=shadows(T["boxShadow"]),
              font_px=px(T["fontSize"]), font_weight=400)
    page = None
    overhang = 0.0
    if attached:
        # `.ui.attached.segment`: radius 0, border 1px solid @solidBorderColor, no shadow,
        # `margin: 0 @attachedHorizontalOffset`; the top / bottom rules give back the radius on
        # the outer end and (bottom) the @bottomShadow.
        r = box.radius
        box.border_color = colour(T["solidBorderColor"])
        box.radius = (r, r, 0.0, 0.0) if attached == "top" else (0.0, 0.0, r, r)
        box.shadows = shadows(T["attachedBottomBoxShadow"]) if attached == "bottom" else []
        if follows_attached and attached != "top":
            box.border_width = (0.0, bw, bw, bw)
        overhang = -px(T["attachedHorizontalOffset"])
    elif variant == "raised":
        box.shadows = shadows(T["raisedBoxShadow"])
    elif variant == "stacked":
        box.padding = (vp, hp, px(T["stackedPadding"]), hp)
        page = Page(px(T["stackedHeight"]), _STACKED_OFFSET,
                    colour(T["stackedPageBackground"]), bw, colour(T["stackedBorderColor"]))
    elif variant == "padded":
        p = px(T["paddedSegmentPadding"])
        box.padding = (p, p, p, p)
    elif variant in ("basic", "vertical"):
        # `background: none transparent; box-shadow: none; border: none` (the
        # colour falls back to currentColor); basic also drops the radius,
        # vertical the horizontal padding and radius.
        box.background = QColor(0, 0, 0, 0)
        box.shadows = []
        box.radius = 0.0
        box.border_width = (0.0, 0.0, 0.0, 0.0)
        box.border_color = QColor(text)
        if variant == "vertical":
            box.padding = (vp, 0.0, vp, 0.0)
            if not first:
                box.border_width = (bw, 0.0, 0.0, 0.0)
                box.side_colors = (border, QColor(text), QColor(text), QColor(text))
    min_height = 0.0
    if placeholder:
        min_height = px(T["placeholderMinHeight"])
        if variant != "basic":
            box.background = colour(T["placeholderBackground"])
        if variant == "default" and not attached:
            box.border_color = colour(T["placeholderBorderColor"])
        if variant not in ("basic", "raised") and not attached:
            box.shadows = shadows(T["placeholderBoxShadow"])
    return SegmentStyle(box, page, overhang, min_height)


SLOT_KINDS = ("header", "action", "inline", "content")


class _Slot:
    """One item of a placeholder layout and what it is (``SLOT_KINDS``); the items of one
    row of inline actions share a ``group``."""
    __slots__ = ("item", "kind", "group")

    def __init__(self, item, kind: str, group: int | None = None):
        self.item, self.kind, self.group = item, kind, group


class PlaceholderLayout(QLayout):
    """The flex column of `.ui.placeholder.segment`: `display: flex; flex-direction: column;
    justify-content: center; align-items: stretch`, with the rules segment.css gives what is
    inside it.

    A slot is one of

    - ``header``: an icon header, the box's width, with the margins of `.ui.icon.header` (none
      above it as the first child, 2rem above it otherwise, 1rem below);
    - ``action``: a `.button`, `.field` or `> .ui.input`: as wide as its content up to 15rem
      (``placeholderContentMaxWidth``; never less than its minimum size), centred
      (`margin-left/right: auto`), no margins;
    - ``inline``: a row of actions (`> .inline`, `align-self: center`): as wide as its
      actions on one row up to the box's width, centred, an action after another 5px apart
      and wrapped to the next line when the row is full;
    - ``content``: anything else: the box's width (`align-items: stretch`), no margins.

    The content is centred vertically in what the box has left after its min-height. The layout
    has height for width (the wrapped text of the header, a row that wraps) and the box is never
    shorter than ``min_total`` (the 18rem of the border box and the paint outset around it),
    so a parent layout gives the box the height its content needs at the width it gives it.
    ``contentsMargins`` are the paint outset, border and padding.

    Widgets are added with ``add_slot`` (the ``Segment`` methods do); ``addWidget`` adds a
    ``content`` one."""

    def __init__(self, parent: QWidget, min_total: float = 0.0):
        super().__init__(parent)
        self._slots: list[_Slot] = []
        self._boxes: list[tuple[str, QRectF]] = []
        self._groups = 0
        self.min_total = min_total

    # -- the QLayout interface -------------------------------------------------------------
    def addItem(self, item) -> None:  # noqa: N802
        self._slots.append(_Slot(item, "content"))
        self.invalidate()

    def count(self) -> int:
        return len(self._slots)

    def itemAt(self, index: int):  # noqa: N802
        return self._slots[index].item if 0 <= index < len(self._slots) else None

    def takeAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._slots):
            item = self._slots.pop(index).item
            self.invalidate()
            return item
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    # -- content ---------------------------------------------------------------------------
    def new_group(self) -> int:
        self._groups += 1
        return self._groups

    def add_slot(self, widget: QWidget, kind: str, group: int | None = None) -> None:
        if kind not in SLOT_KINDS:
            raise ValueError(f"unknown slot kind {kind!r}")
        self.addChildWidget(widget)
        # the header is always the first flex item, the rest follow in the order they come
        slot = _Slot(QWidgetItem(widget), kind, group)
        self._slots.insert(0 if kind == "header" else len(self._slots), slot)
        self.invalidate()

    def widgets(self, kind: str | None = None) -> list[QWidget]:
        """The widgets in the layout, in order (``kind``: only the slots of that kind)."""
        return [s.item.widget() for s in self._slots
                if s.item.widget() is not None and (kind is None or s.kind == kind)]

    def remove_widget(self, widget: QWidget) -> bool:
        """Take ``widget`` out of the layout (it stays a child of the box; the caller decides
        what becomes of it). Whether it was in the layout."""
        for i, s in enumerate(self._slots):
            if s.item.widget() is widget:
                self.takeAt(i)
                return True
        return False

    # -- geometry --------------------------------------------------------------------------
    def _entries(self) -> list[tuple[str, list[_Slot]]]:
        """The flex items: a slot each, but the slots of one inline group are one item. A
        hidden widget is `display: none`: not an item."""
        out: list[tuple[str, list[_Slot]]] = []
        last_group = None
        for s in self._slots:
            if s.item.isEmpty():
                continue
            if s.kind == "inline" and out and out[-1][0] == "inline" and last_group == s.group:
                out[-1][1].append(s)
            else:
                out.append((s.kind, [s]))
            last_group = s.group
        return out

    @staticmethod
    def _shrink(item, avail: float, cap: float | None) -> float:
        """The width of a box that is as wide as its content (`width: auto` of a flex item with
        auto margins, an inline-block): its preferred width, at most ``cap`` (`max-width`) and
        ``avail``, and not less than its minimum size."""
        w = float(item.sizeHint().width())
        if cap is not None:
            w = min(w, cap)
        return max(min(w, avail), float(item.minimumSize().width()))

    @staticmethod
    def _height(item, width: float) -> float:
        if item.hasHeightForWidth():
            return float(item.heightForWidth(round(width)))
        return float(item.sizeHint().height())

    def _gap(self) -> float:
        """The space after each inline action but the last (`margin: 0 5px 0 0`)."""
        right = TOKENS["placeholderContentInlineButtonMargin"].split()[1]
        return float(right[:-3]) * root_px() if right.endswith("rem") else px(right)

    def _arrange(self, width: float) -> tuple[list[tuple[_Slot, float, float, float, float]],
                                              float, list[tuple[str, float, float, float, float]]]:
        """Where every slot goes in a content box ``width`` wide, from the content's top-left
        (not yet centred vertically): ``(slot, x, y, w, h)`` for each widget, the content's
        height, and ``(kind, x, y, w, h)`` for each flex item (a row of inline actions is one:
        the box of the `.inline`)."""
        cap = px(TOKENS["placeholderContentMaxWidth"])
        placed: list[tuple[_Slot, float, float, float, float]] = []
        boxes: list[tuple[str, float, float, float, float]] = []
        y = 0.0
        for index, (kind, slots) in enumerate(self._entries()):
            top = bottom = 0.0
            if kind == "header":
                top = px(_header.TOKENS["iconHeaderFirstMargin" if index == 0
                                        else "iconHeaderTopMargin"])
                bottom = px(_header.TOKENS["iconHeaderBottomMargin"])
            y += top
            if kind in ("header", "content"):
                h = self._height(slots[0].item, width)
                placed.append((slots[0], 0.0, y, width, h))
                boxes.append((kind, 0.0, y, width, h))
            elif kind == "action":
                w = self._shrink(slots[0].item, width, cap)
                h = self._height(slots[0].item, w)
                x = max(0.0, (width - w) / 2)
                placed.append((slots[0], x, y, w, h))
                boxes.append((kind, x, y, w, h))
            else:
                h = self._arrange_row(slots, width, cap, y, placed, boxes)
            y += h + bottom
        return placed, y, boxes

    def _arrange_row(self, slots: list[_Slot], width: float, cap: float, y: float,
                     placed: list, boxes: list) -> float:
        """A row of inline actions as wide as they are on one line (at most ``width``),
        centred, an action after another ``_gap()`` apart, wrapped when the next one with its
        gap does not fit. A line is as tall as its tallest action. Returns the row's height."""
        gap = self._gap()
        widths = [self._shrink(s.item, width, cap) for s in slots]
        after = [gap] * (len(slots) - 1) + [0.0]       # `.inline > .button:last-child`
        box = min(sum(w + a for w, a in zip(widths, after)), width)
        left = max(0.0, (width - box) / 2)
        lines: list[list[tuple[_Slot, float, float]]] = [[]]
        x = 0.0
        for s, w, a in zip(slots, widths, after):
            if lines[-1] and x + w + a > box + 1e-6:
                lines.append([])
                x = 0.0
            lines[-1].append((s, x, w))
            x += w + a
        row = 0.0
        for line in lines:
            heights = [self._height(s.item, w) for s, _, w in line]
            for (s, lx, w), h in zip(line, heights):
                placed.append((s, left + lx, y + row, w, h))
            row += max(heights)
        boxes.append(("inline", left, y, box, row))
        return row

    @staticmethod
    def _free_top(free: float) -> float:
        """The space above the content when the box has ``free`` px more than it needs:
        `justify-content: center` shares it, and a box that is too short starts at the top."""
        return max(0.0, free / 2)

    def _content_width(self, width: float) -> float:
        m = self.contentsMargins()
        return max(0.0, width - m.left() - m.right())

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        m = self.contentsMargins()
        content = self._arrange(self._content_width(width))[1]
        return max(round(content + m.top() + m.bottom()), round(self.min_total))

    def sizeHint(self) -> QSize:  # noqa: N802
        cap = px(TOKENS["placeholderContentMaxWidth"])
        wide = 0.0
        for kind, slots in self._entries():
            if kind == "action":
                w = self._shrink(slots[0].item, float("inf"), cap)
            elif kind == "inline":
                gap = self._gap()
                w = sum(self._shrink(s.item, float("inf"), cap) for s in slots)
                w += gap * (len(slots) - 1)
            else:
                w = float(slots[0].item.sizeHint().width())
            wide = max(wide, w)
        m = self.contentsMargins()
        width = round(wide + m.left() + m.right())
        return QSize(width, self.heightForWidth(width))

    def minimumSize(self) -> QSize:  # noqa: N802
        wide = max((float(s.item.minimumSize().width()) for _, slots in self._entries()
                    for s in slots), default=0.0)
        m = self.contentsMargins()
        return QSize(round(wide + m.left() + m.right()), self.sizeHint().height())

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        m = self.contentsMargins()
        width = self._content_width(rect.width())
        height = max(0.0, rect.height() - m.top() - m.bottom())
        placed, content, boxes = self._arrange(width)
        top = rect.y() + m.top() + self._free_top(height - content)
        left = rect.x() + m.left()
        for slot, x, y, w, h in placed:
            slot.item.setGeometry(QRect(left + round(x), round(top + y), round(w), round(h)))
        self._boxes = [(kind, QRectF(left + x, top + y, w, h)) for kind, x, y, w, h in boxes]

    def boxes(self) -> list[tuple[str, QRectF]]:
        """The flex items as the last ``setGeometry`` placed them, in the box's widget
        coordinates, unrounded: ``(kind, rect)`` (an inline row is one, the `.inline`)."""
        return list(self._boxes)


_REACH_CACHE: dict[tuple, tuple[int, int, int, int]] = {}


def shadow_reach(shadows: list[Shadow]) -> tuple[int, int, int, int]:
    """How far the outer ``shadows`` of a box have ink (alpha 1/255 or more) beyond its border
    box: (top, right, bottom, left) in whole px. It is measured on a painted box, so it is what
    ``paint_box`` really draws."""
    outer = [sh for sh in shadows if not sh.inset]
    key = tuple((sh.x, sh.y, sh.blur, sh.spread, sh.colour.rgba()) for sh in outer)
    if key not in _REACH_CACHE:
        pad, size = 40, 40
        img = QImage(size + 2 * pad, size + 2 * pad, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = open_painter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        paint_box(p, QRectF(pad, pad, size, size),
                  Box(background=QColor(0, 0, 0, 0), color=QColor(0, 0, 0), shadows=list(outer)))
        p.end()
        hits = [(x, y) for y in range(img.height()) for x in range(img.width())
                if img.pixelColor(x, y).alpha() >= 1]
        if hits:
            xs, ys = [x for x, _ in hits], [y for _, y in hits]
            _REACH_CACHE[key] = (max(0, pad - min(ys)), max(0, max(xs) + 1 - pad - size),
                                 max(0, max(ys) + 1 - pad - size), max(0, pad - min(xs)))
        else:
            _REACH_CACHE[key] = (0, 0, 0, 0)
    return _REACH_CACHE[key]


class Segment(BoxWidget):
    """`.ui.segment` holding one line of text, or the widgets added to ``content_layout``.

    ``flush=True``: the widget is the border box and no more room than its shadow draws outside
    it, instead of ``PAINT_OUTSET`` on every side. For an attached segment that is nothing above and
    beside it (a `top` one has no shadow at all) and the room of the `@bottomShadow` under a `bottom`
    one (the little that the blur leaks to its sides is cut off). ``box_rect()`` then starts at the
    widget's edge, so it lines up with the edge of the buttons above it; the segment still
    overhangs its container by 1 px a side in the browser, and the layout that places the group
    and the segment (a margin of -1 px a side) does it for both. A stacked segment, whose pages are
    drawn outside its box, cannot be flush.

    ``attached``: ``"top"`` / ``"bottom"`` for `ui top attached segment` / `ui bottom attached
    segment`; ``follows_attached``: the element above it is attached too (it then shares its
    edge, so the top border is dropped; see ``resolve``).

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``).

    ``colour``: `ui red segment`, a line of 2 px in this colour (one of ``COLOURS``) on top, in place
    of the border there. ``set_colour`` changes it in place: the box gets one pixel taller where it
    had a border of 1 px, and two where it had none.

    ``variant="placeholder"`` (or ``placeholder=True`` on another variant, see ``resolve``) is
    `ui placeholder segment`, the empty-state block. It holds no text: its content is an icon
    header and the widgets added with ``set_header``, ``add_action``, ``add_actions`` and
    ``add_content``, laid out by a ``PlaceholderLayout`` (``content_layout``), which gives the
    box the height its content needs at its width (``heightForWidth``) and at least 18rem::

        seg = Segment(variant="placeholder", width=None)
        seg.set_header("No documents yet", icon="folder", sub_text="Add one to begin")
        seg.add_actions(Button("Add document", "primary"), Button("Import"))
        layout.addWidget(seg)      # any width: the header wraps, the actions wrap

    The widgets belong to the segment (they are its children); ``remove_widget`` hands one back,
    ``clear`` deletes them all."""

    _width = LayoutWidth()

    def __init__(self, text: str = "", variant: str = "default", width: float | None = 300.0,
                 first: bool = True, parent: QWidget | None = None, attached: str | None = None,
                 follows_attached: bool = False, placeholder: bool = False, *,
                 flush: bool = False, colour: str | None = None):
        super().__init__(parent)
        self.flush = bool(flush)
        if variant == "placeholder":
            variant, placeholder = "default", True
        if placeholder and text:
            raise ValueError("a placeholder segment holds a header and widgets, not text")
        self._text, self.variant, self.first = text, variant, first
        self.attached, self.follows_attached = attached, follows_attached
        self.placeholder = placeholder
        self._width = width
        self._colour = colour
        s = resolve(variant, first, attached, follows_attached, placeholder, colour)  # validates
        o = float(PAINT_OUTSET)
        h = o - s.overhang      # the border box sticks out of the container by the overhang
        self.margins = (o, h, o, h)
        if self.flush:
            if s.page is not None:
                raise ValueError("a stacked segment draws its pages outside its box: not flush")
            t, r, bo, left = shadow_reach(s.box.shadows)
            if attached:
                t = r = left = 0        # the sub-pixel blur at the sides is cut off
            self.margins = (float(t), float(r), float(bo), float(left))
            o = 0.0
        if placeholder:
            self.content_layout = PlaceholderLayout(
                self, s.min_height + self.margins[0] + self.margins[2])
            self._header: _header.IconHeader | None = None
            self._row_widgets: list[QWidget] = []
            self._last_focus: QWidget | None = None
            self._auto_name = ""
        else:
            self.content_layout = QVBoxLayout(self)
            self.content_layout.setSpacing(0)
        self._place_content(s.box)      # (not _lengths(): a style_now() of a subclass is not ready yet)

    def _place_content(self, b: Box) -> None:
        """The layout sits inside the borders and the padding of ``b``."""
        t, r, bo, left = (self.margins[i] + b.border_width[i] + b.padding[i] for i in range(4))
        self.content_layout.setContentsMargins(round(left), round(t), round(r), round(bo))

    def text(self) -> str:
        return self._text

    def colour(self) -> str | None:
        """The name of the colour of the line on top, or None."""
        return self._colour

    def set_colour(self, colour: str | None) -> None:
        """Change the coloured line on top (``None`` removes it). The widgets in the segment stay
        as they are: they move by the change of the border."""
        if colour == self._colour:
            return
        if colour is not None and colour not in COLOURS:
            raise ValueError(f"unknown segment colour {colour!r}")
        self._colour = colour
        self._place_content(self._lengths())
        self.updateGeometry()
        self.update()

    def state(self) -> str:
        return "default"

    def style_now(self) -> SegmentStyle:
        return resolve(self.variant, self.first, self.attached, self.follows_attached,
                       self.placeholder, self._colour)

    def has_content(self) -> bool:
        """Whether widgets sit in ``content_layout`` (they, not the text line, set the size). A
        placeholder segment is always sized by its layout: it has a minimum height."""
        return self.placeholder or self.content_layout.count() > 0

    # -- the placeholder segment's content -----------------------------------------------------
    def _require_placeholder(self) -> None:
        if not self.placeholder:
            raise ValueError("only a placeholder segment has a header and actions; "
                             "use content_layout for the others")

    def set_header(self, text: str, icon: str | None = None, sub_text: str | None = None
                   ) -> _header.IconHeader:
        """The `ui icon header` at the top: ``icon`` (a Fomantic icon name) over ``text``, and
        ``sub_text`` under it (a `.sub.header`). Called again it changes the header in place
        (the same widget, no flicker). Returns the header widget."""
        self._require_placeholder()
        if self._header is None:
            self._header = _header.IconHeader(text, icon, sub_text, parent=self)
            self.content_layout.add_slot(self._header, "header")
            self._header.show()
        else:
            self._header.set_text(text)
            self._header.set_icon(icon)
            self._header.set_sub_text(sub_text)
        self._update_accessible()
        return self._header

    def header(self) -> _header.IconHeader | None:
        """The icon header (``None``: there is none)."""
        return self._header if self.placeholder else None

    def clear_header(self) -> None:
        self._require_placeholder()
        if self._header is not None:
            self._discard(self._header)
            self._header = None
            self._update_accessible()

    def add_action(self, widget: QWidget) -> QWidget:
        """Add ``widget`` under the header as a `.button`, `.field` or `> .ui.input` is: as wide
        as it is, at most 15rem (never less than its minimum), centred. Returns ``widget``."""
        return self._add(widget, "action", None)

    def add_actions(self, *widgets: QWidget) -> tuple[QWidget, ...]:
        """Add ``widgets`` as one `.inline` row: centred, 5px apart, wrapped to the next line
        when the row does not fit. Tab visits them in this order."""
        if not widgets:
            raise ValueError("add_actions needs at least one widget")
        self._require_placeholder()
        group = self.content_layout.new_group()
        for w in widgets:
            self._add(w, "inline", group)
        return widgets

    def add_content(self, widget: QWidget) -> QWidget:
        """Add any widget as a child of the flex column that is not an action: as wide as the
        box's content (`align-items: stretch`), with no margins."""
        return self._add(widget, "content", None)

    def _add(self, widget: QWidget, kind: str, group: int | None) -> QWidget:
        self._require_placeholder()
        if not isinstance(widget, QWidget):
            raise TypeError(f"a segment holds widgets, not {type(widget).__name__}")
        self.content_layout.add_slot(widget, kind, group)
        self._row_widgets.append(widget)
        # Tab goes through the actions in the order they were added
        if self._last_focus is not None:
            QWidget.setTabOrder(self._last_focus, widget)
        self._last_focus = widget
        widget.show()
        self.updateGeometry()
        return widget

    def widgets(self) -> list[QWidget]:
        """The widgets added after the header, in the order they were added."""
        self._require_placeholder()
        return list(self._row_widgets)

    def remove_widget(self, widget: QWidget) -> QWidget:
        """Take a widget added with ``add_action`` / ``add_actions`` / ``add_content`` out of the
        segment: it is hidden and has no parent, and it is not deleted. Returns it."""
        self._require_placeholder()
        if widget not in self._row_widgets:
            raise ValueError("this widget is not in the segment")
        self._row_widgets.remove(widget)
        if self._last_focus is widget:
            self._last_focus = self._row_widgets[-1] if self._row_widgets else None
        self._release(widget)
        return widget

    def clear(self) -> None:
        """Remove and delete the header and every widget added."""
        self._require_placeholder()
        self.clear_header()
        for w in list(self._row_widgets):
            self._discard(self.remove_widget(w))
        self._last_focus = None

    def _release(self, widget: QWidget) -> None:
        self.content_layout.remove_widget(widget)
        widget.hide()
        widget.setParent(None)
        let_go_after_event(widget)
        self.content_layout.invalidate()
        self.updateGeometry()

    def _discard(self, widget: QWidget) -> None:
        if widget.parentWidget() is self:
            self._release(widget)
        widget.deleteLater()

    def _update_accessible(self) -> None:
        """The accessible name is the header's text and sub header (a name the application chose
        is left alone)."""
        h = self._header
        parts = [s for s in ((h.text(), h.sub_text()) if h is not None else ()) if s]
        name = ""
        for part in parts:
            name += part if not name else (" " if name[-1] in ".!?:;。！？：；" else ". ") + part
        current = self.accessibleName()
        if name != current and current in ("", self._auto_name):
            self._auto_name = name
            self.setAccessibleName(name)

    def _lengths(self) -> Box:
        """The box to read lengths and fonts from (``_box.lengths_of``): read it only."""
        return lengths_of(self, Segment, resolve, (TOKENS,), self.variant, self.first,
                          self.attached, self.follows_attached, self.placeholder, self._colour).box

    def box_height(self) -> float:
        b = self._lengths()
        t, _, bo, _ = b.padding
        return (b.border_width[0] + t + round(px(TOKENS["lineHeight"])) + bo
                + b.border_width[2])

    def _margin_w(self) -> float:
        return self.margins[1] + self.margins[3]

    def natural_width(self) -> float:
        """Shrink-to-fit: the text's line, or the child layout, inside the padding and borders."""
        if self.has_content():
            return float(self.content_layout.sizeHint().width()) - self._margin_w()
        b = self._lengths()
        text = text_width(self._text, b.font_px, b.font_weight)
        return b.border_width[3] + b.padding[3] + text + b.padding[1] + b.border_width[1]

    def min_layout_width(self) -> float:
        """A placeholder segment wraps its header and its actions: the least width its layout
        gives it is the min-content width of its content. The others never narrow."""
        if self.placeholder:
            return float(self.content_layout.minimumSize().width()) - self._margin_w()
        return self.natural_width()

    def sizeHint(self) -> QSize:
        if self.placeholder:
            # the height of the content at this width, and at least the min-height
            w = round(self.width_hint() + self._margin_w())
            return QSize(w, self.content_layout.heightForWidth(w))
        if self.has_content():
            return QSize(round(self.width_hint() + self._margin_w()),
                         self.content_layout.sizeHint().height())
        o = self.margins[0] + self.margins[2]
        return QSize(round(self.width_hint() + self._margin_w()), round(self.box_height() + o))

    def minimumSizeHint(self) -> QSize:
        if self.placeholder and not self.follows_layout():
            return self.sizeHint()      # a fixed width: the height its content needs there
        if self.has_content():
            m = self.content_layout.minimumSize()
            return QSize(round(self.width_hint() + self._margin_w()) if not self.follows_layout()
                         else m.width(), m.height())
        return self.sizeHint()

    def page_rect(self) -> QRectF | None:
        s = self.style_now()
        if s.page is None:
            return None
        r, bw = self.box_rect(), s.box.border_width
        bottom = r.bottom() - bw[2] + s.page.offset
        return QRectF(r.left() + bw[3], bottom - s.page.height,
                      r.width() - bw[3] - bw[1], s.page.height)

    @staticmethod
    def _paint_inset(p: QPainter, rect: QRectF, box: Box, sh: Shadow) -> None:
        """An inset box-shadow: it lies inside the padding box (the border box less the
        borders), whose corners are the border's inner curve."""
        t, r, bo, left = box.border_width
        inner = rect.adjusted(left, t, -r, -bo)
        corners = inner_radii(box.radius, box.border_width)
        p.save()
        p.setClipPath(rounded(inner, corners))
        p.drawImage(round(inner.x()), round(inner.y()),
                    _inset_shadow(round(inner.width()), round(inner.height()), corners[0], sh))
        p.restore()

    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        b = s.box
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        exposed = Exposed(event.region())
        paint_box(p, rect, b, exposed=exposed)
        t, _, _, left = b.padding
        bw = b.border_width
        for sh in b.shadows:
            if sh.inset:
                self._paint_inset(p, rect, b, sh)
        line = round(px(TOKENS["lineHeight"]))
        row = QRectF(rect.x(), rect.y() + bw[0] + t, rect.width(), line)
        if self._text and exposed.meets(row, line):
            y = baseline(rect.y() + bw[0] + t, line, b.font_px, b.font_weight)
            p.setFont(font(b.font_px, b.font_weight))
            p.setPen(b.color)
            draw_text(p, QPointF(rect.x() + bw[3] + left, y), self._text)
        pr = self.page_rect()
        if pr is not None:  # positioned ::after paints over the content
            p.fillRect(pr, s.page.background)
            p.fillRect(QRectF(pr.left(), pr.top(), pr.width(), s.page.border_width),
                       s.page.border_color)
        p.end()
