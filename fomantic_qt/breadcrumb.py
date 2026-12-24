# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.breadcrumb`: `.section`s (a link `a.section`, a plain `div.section`, the bold
`.active.section`) and `.divider`s (a text divider such as `/`, or an `i.icon.divider`), the
sizes mini to massive and the `inverted` form.

Every value comes from ``TOKENS`` (the breadcrumb's LESS scope: site.variables then
breadcrumb.variables); ``resolve`` flattens breadcrumb.css's cascade for one variant. Fomantic
declares no transition or animation for a breadcrumb (a link's colour changes at once), so
there is no transition table.

A breadcrumb is an inline-block holding ONE line of inline-blocks, with a collapsed space
between neighbours. Every child is an inline-block whose `line-height` is the breadcrumb's own
`1.4285em` of ITS font (an absolute length, inherited as it is), aligned on the baseline, so a
smaller divider's text sits on the same baseline as the sections' and the line box is as high
as the highest ascent above that baseline plus the deepest descent below it. The ascent and
descent of a text box are the font's rounded hhea metrics and the half-leading is floored
(``fomantic_qt.text.inline_box``); an icon divider is `1em` high with a Font Awesome glyph
whose metrics are 0.875 em and 0.125 em.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import holds_window
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import draw_text, exposed_now, font, text_width
from fomantic_qt._css import colour
from fomantic_qt._len import computed, length
from fomantic_qt._textflow import lu_floor, lu_round
from fomantic_qt.text import inline_box

__all__ = ["Breadcrumb", "Section", "Divider", "TOKENS", "SIZES", "resolve", "layout"]

SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")
_WEIGHTS = {"normal": 400, "bold": 700}
FA_ASCENT, FA_DESCENT = 0.875, 0.125   # the icons font's metrics (units per em 512: 448 / 64)

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "lineHeight": "1.4285em",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "linkColor": "#4183c4",
    "linkHoverColor": "#1e70bf",
    "verticalMargin": "0",
    "display": "inline-block",
    "verticalAlign": "middle",
    "dividerSpacing": "0.21428571rem",
    "dividerOpacity": "0.7",
    "dividerColor": "rgba(0, 0, 0, 0.4)",
    "dividerSize": "0.92857143em",
    "dividerVerticalAlign": "baseline",
    "iconDividerSize": "0.85714286em",
    "iconDividerVerticalAlign": "baseline",
    "sectionMargin": "0",
    "sectionPadding": "0",
    "invertedColor": "#dcddde",
    "invertedActiveColor": "#ffffff",
    "invertedDividerColor": "rgba(255, 255, 255, 0.7)",
    "activeFontWeight": "bold",
    "mini": "0.78571429rem",
    "tiny": "0.85714286rem",
    "small": "0.92857143rem",
    "medium": "1rem",
    "large": "1.14285714rem",
    "big": "1.28571429rem",
    "huge": "1.42857143rem",
    "massive": "1.71428571rem",
}

# A glyph name Fomantic's `<name> icon divider` has, and its Phosphor stand-in (`icon.PHOSPHOR`).
ICON_DIVIDERS = ("right angle", "right chevron")


@dataclass(frozen=True)
class Section:
    """A `.section`: ``link`` is the `a.section` form, ``active`` the bold `.active.section`."""
    text: str
    link: bool = False
    active: bool = False


@dataclass(frozen=True)
class Divider:
    """A `.divider`: text (`/`), or an ``icon`` (an `i.icon.divider` with that Fomantic name)."""
    text: str = "/"
    icon: str | None = None

    def __post_init__(self):
        if self.icon is not None and self.icon not in ICON_DIVIDERS \
                and self.icon not in _icon.registered():
            raise ValueError(f"no icon divider {self.icon!r}; known: {ICON_DIVIDERS}, or an "
                             "icon registered with fomantic_qt.icon.register()")


# -- style ----------------------------------------------------------------------------------

@dataclass
class Style:
    """The breadcrumb's own resolved values."""
    font_px: float               # computed `font-size` of the breadcrumb
    line_height: float           # `1.4285em` as a LayoutUnit (the line box a section has)
    colour: QColor               # the colour the plain sections inherit
    divider_colour: QColor
    divider_opacity: float
    divider_px: float            # computed font-size of a text divider
    icon_px: float               # computed font-size of an icon divider
    divider_margin: float        # `0 0.21428571rem`: left and right
    active_weight: int
    inverted: bool
    active_inverted: QColor


def resolve(size: str | None = None, inverted: bool = False) -> Style:
    """breadcrumb.css's cascade for one class set, flattened."""
    T = TOKENS
    if size is not None and size not in SIZES:
        raise ValueError(f"unknown breadcrumb size {size!r}")
    em = computed(T[size or "medium"])
    return Style(
        font_px=em, line_height=lu_round(float(T["lineHeight"][:-2]) * em),
        colour=colour(T["invertedColor" if inverted else "textColor"]),
        divider_colour=colour(T["invertedDividerColor" if inverted else "dividerColor"]),
        divider_opacity=float(T["dividerOpacity"]),
        divider_px=computed(T["dividerSize"], em), icon_px=computed(T["iconDividerSize"], em),
        divider_margin=length(T["dividerSpacing"]),
        active_weight=_WEIGHTS[T["activeFontWeight"]], inverted=inverted,
        active_inverted=colour(T["invertedActiveColor"]))


def section_colour(style: Style, s: Section, hover: bool = False) -> QColor:
    """A section's `color`: the inherited colour; a link's blue (the hover blue under the
    pointer); an inverted `.active.section` is white, which outranks the link's blue."""
    if style.inverted and s.active:
        return style.active_inverted
    if s.link:
        return colour(TOKENS["linkHoverColor" if hover else "linkColor"])
    return style.colour


def section_weight(style: Style, s: Section) -> int:
    return style.active_weight if s.active else 400


# -- layout ---------------------------------------------------------------------------------

@dataclass
class Box:
    """One child's boxes, in CSS px from the breadcrumb's border box's top-left."""
    rect: QRectF
    baseline: float              # absolute y of the text baseline (an icon: of its own line)
    text_x: float                # where the text's pen starts
    font_px: float
    weight: int


@dataclass
class Layout:
    width: float
    height: float
    boxes: list[Box] = field(default_factory=list)


def text_baseline(font_px: float, line_height: float, weight: int) -> int:
    """The baseline of a line box of ``line_height``, from its top: the half-leading is floored
    and the ascent rounded, as Chromium places a text."""
    a, d = inline_box(font_px, weight)
    return math.floor((line_height - (a + d)) / 2) + a


def icon_baseline(font_px: float) -> int:
    """The baseline of an icon's own `line-height: 1` line, from its top."""
    a, d = round_half_up(FA_ASCENT * font_px), round_half_up(FA_DESCENT * font_px)
    return math.floor((font_px - (a + d)) / 2) + a


def round_half_up(v: float) -> int:
    return math.floor(v + 0.5)


def _extents(style: Style, items) -> list[tuple[float, float, float, float, float]]:
    """(width, ascent over the shared baseline, descent under it, left margin, right margin)
    of every child."""
    lh = style.line_height
    out = []
    for it in items:
        if isinstance(it, Section):
            w = lu_round(text_width(it.text, style.font_px, section_weight(style, it)))
            b = text_baseline(style.font_px, lh, section_weight(style, it))
            out.append((w, float(b), lh - b, 0.0, 0.0))
        elif it.icon is None:
            w = lu_round(text_width(it.text, style.divider_px, 400))
            b = text_baseline(style.divider_px, lh, 400)
            out.append((w, float(b), lh - b, style.divider_margin, style.divider_margin))
        else:
            h = length("1em", style.icon_px)
            b = icon_baseline(style.icon_px)
            w = lu_floor(_icon.width_em() * style.icon_px)
            out.append((w, float(b), h - b, style.divider_margin, style.divider_margin))
    return out


def layout(style: Style, items) -> Layout:
    """The breadcrumb's boxes: the children on one line, a space between neighbours."""
    ext = _extents(style, items)
    space = lu_round(text_width(" ", style.font_px, 400))
    strut_above = float(text_baseline(style.font_px, style.line_height, 400))
    strut_below = style.line_height - strut_above
    above = max([strut_above, *(e[1] for e in ext)])
    below = max([strut_below, *(e[2] for e in ext)])
    boxes: list[Box] = []
    x = 0.0
    for i, (it, (w, a, bl, ml, mr)) in enumerate(zip(items, ext, strict=True)):
        if i:
            x += space
        x += ml
        top = above - a
        if isinstance(it, Section):
            h, px_, weight = style.line_height, style.font_px, section_weight(style, it)
        elif it.icon is None:
            h, px_, weight = style.line_height, style.divider_px, 400
        else:
            h, px_, weight = length("1em", style.icon_px), style.icon_px, 400
        boxes.append(Box(QRectF(x, top, w, h), above, x, px_, weight))
        x += w + mr
    return Layout(x, lu_floor(above + below), boxes)


# -- widget ---------------------------------------------------------------------------------

class Breadcrumb(QWidget):
    """`.ui.breadcrumb`: ``items`` are `Section`s and `Divider`s. A click anywhere on it is an
    activation (a click event the root element receives), reported with the index of the child
    under the pointer (-1: none); the pointer over a link section turns it `linkHoverColor`.

    ``background`` is an inline background of the element (an inverted breadcrumb sits on a
    dark one)."""

    activated = Signal(int)

    def __init__(self, items: list[Section | Divider], size: str | None = None,
                 inverted: bool = False, background: QColor | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.items, self.size_name, self.inverted = list(items), size, inverted
        self.background = background
        self._hover: int | None = None      # the child under the pointer
        self._style = resolve(size, inverted)
        self._layout = layout(self._style, self.items)
        self.setMouseTracking(True)
        self.resize(round(self._layout.width), round(self._layout.height))

    # -- state ---------------------------------------------------------------------------
    def style_now(self) -> Style:
        return self._style

    def layout_now(self) -> Layout:
        return self._layout

    def state(self) -> str:
        return "hover" if self._hover is not None and self._is_link(self._hover) else "default"

    def hover_index(self) -> int:
        """The index of the child under the pointer (a section of any kind, or a divider), or
        -1."""
        return -1 if self._hover is None else self._hover

    def set_hover(self, index: int | None) -> None:
        if index != self._hover:
            self._hover = index
            self.update()

    def _is_link(self, i: int) -> bool:
        it = self.items[i]
        return isinstance(it, Section) and it.link

    def colour_of(self, i: int) -> QColor:
        """The `color` of child ``i``."""
        it = self.items[i]
        if isinstance(it, Section):
            return section_colour(self._style, it, self._hover == i and it.link)
        return self._style.divider_colour

    def _child_at(self, pos: QPointF) -> int | None:
        for i, b in enumerate(self._layout.boxes):
            if b.rect.contains(pos):
                return i
        return None

    # -- events --------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(self._child_at(event.position()))

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(None)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.HoverLeave:
            self.set_hover(None)
        return super().event(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        i = self._child_at(event.position())
        self.activated.emit(-1 if i is None else i)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width(), self.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    # -- painting ------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        paint_breadcrumb(p, self._style, self._layout, self.items, self._hover, self.background)
        p.end()


def paint_breadcrumb(p: QPainter, style: Style, lay: Layout, items, hover: int | None,
                     background: QColor | None = None) -> None:
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    if background is not None:
        p.fillRect(QRectF(0.0, 0.0, lay.width, lay.height), background)
    exposed = exposed_now()
    for i, (it, b) in enumerate(zip(items, lay.boxes, strict=True)):
        if not exposed.meets(b.rect, b.font_px):        # (as wide as its text or its icon)
            continue
        if isinstance(it, Section):
            p.setOpacity(1.0)
            p.setFont(font(b.font_px, b.weight))
            p.setPen(section_colour(style, it, hover == i and it.link))
            draw_text(p, QPointF(b.text_x, b.baseline), it.text)
        elif it.icon is None:
            p.setOpacity(style.divider_opacity)
            p.setFont(font(b.font_px, b.weight))
            p.setPen(style.divider_colour)
            draw_text(p, QPointF(b.text_x, b.baseline), it.text)
        else:
            p.setOpacity(style.divider_opacity)
            size = max(round(b.font_px), 1)
            img = _icon.render(it.icon, size, style.divider_colour)
            p.drawImage(QPointF(b.rect.center().x() - size / 2, b.rect.y()), img)
    p.setOpacity(1.0)
