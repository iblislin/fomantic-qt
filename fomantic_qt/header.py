# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.header`: page headers h1-h5, the content sizes mini to
massive, dividing, `sub header`, a header with an icon and content (and a
`sub header` inside it), disabled, and the 15 colours.

Every visual value comes from ``TOKENS`` (the header's LESS scope:
site.variables then header.variables); ``resolve`` flattens header.css's
cascade for one variant. Fomantic declares no transition or animation for
these variants, so there is no transition table.

A header is a block: its width is the container's (``Header(width=...)``).
It is assumed to be its container's only child, so header.css's
`:first-child` / `:last-child` margins apply. A header with an icon is a
two-cell table (the icon cell, then `.content`), laid out the way a browser
lays out `display: table-cell`: the icon cell is as wide as the Font Awesome
glyph's advance when that is more than 1.18em (``icon.ADVANCE_EM``). The text wraps at the
header's width, and beside an icon at what the icon cell leaves of it.

``IconHeader`` is `ui icon header`: the icon stacked over the centred, wrapping text, with an
optional `sub header`; it is what a placeholder segment holds (``segment.Segment``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._accessible import HeadingInterface, answer_screen_readers
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, Exposed, LayoutWidth, baseline, draw_text, font,
                              paint_box, shared_style, text_width)
from fomantic_qt._css import colour, px, mark_px
from fomantic_qt._textflow import fit_lines, lu_round, max_content, min_content, wrap

__all__ = ["Header", "IconHeader", "TOKENS", "TAGS", "SIZES", "COLOURS", "resolve", "layout",
           "content_widths", "icon_header_layout", "icon_header_widths"]

TAGS = ("h1", "h2", "h3", "h4", "h5")
SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")
COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal", "blue",
           "violet", "purple", "pink", "brown", "grey", "black")

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "fontWeight": "bold",
    "lineHeight": "1.28571429em",
    "bottomMargin": "14px",              # 1rem
    "firstMargin": "-0.14285714em",      # -(lineHeight - 1em) / 2
    "textColor": "rgba(0, 0, 0, 0.87)",
    "mutedTextColor": "rgba(0, 0, 0, 0.6)",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "disabledOpacity": "0.45",
    "h1": "28px", "h2": "24px", "h3": "18px", "h4": "15px", "h5": "14px",
    "miniFontSize": "0.85714286em", "tinyFontSize": "1em", "smallFontSize": "1.07142857em",
    "largeFontSize": "1.71428571em", "bigFontSize": "1.85714286em",
    "hugeFontSize": "2em", "massiveFontSize": "2.28571429em",
    "h1SubHeaderFontSize": "16px", "h2SubHeaderFontSize": "16px",
    "h3SubHeaderFontSize": "14px", "h4SubHeaderFontSize": "14px",
    "h5SubHeaderFontSize": "13px",
    "subHeadingFontSize": "0.85714286em",
    "subHeadingDistance": "2px",
    "subHeadingFontWeight": "bold",
    "subHeaderLineHeight": "1.2em",
    "iconSize": "1.5em",
    "iconMargin": "10.5px",              # 0.75rem
    "dividedBorderWidth": "1px",
    "dividedBorderPadding": "3px",       # 0.21428571rem
    # `.ui.icon.header` (the icon above the text, centred)
    "iconHeaderSize": "3em",
    "iconHeaderMargin": "7px",           # 0.5rem under the icon
    "iconHeaderOpacity": "1",
    "iconHeaderTopMargin": "28px",       # 2rem
    "iconHeaderBottomMargin": "14px",    # @bottomMargin
    "iconHeaderFirstMargin": "0px",      # `.ui.icon.header:first-child`
    "subHeaderFontSize": "14px",         # @h3SubHeaderFontSize: a `div.ui.header`'s
    # `ui red header`, and its line when it is `dividing`
    "dividedColoredBorderWidth": "2px",
    "primaryColor": "#2185d0", "secondaryColor": "#1b1c1d",
    "red": "#db2828", "orange": "#f2711c", "yellow": "#fbbd08", "olive": "#b5cc18",
    "green": "#21ba45", "teal": "#00b5ad", "blue": "#2185d0", "violet": "#6435c9",
    "purple": "#a333c8", "pink": "#e03997", "brown": "#a5673f", "grey": "#767676",
    "black": "#1b1c1d",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "dividedBorderWidth", "dividedColoredBorderWidth")
_parse_colour = colour      # (`resolve` has a parameter of this name)

_WEIGHTS = {"bold": 700, "normal": 400}


def _len(value: str, font_px: float, root_px: float) -> float:
    """A token length in px: px, em (of ``font_px``) or rem."""
    v = value.strip()
    if v.endswith("rem"):
        return float(v[:-3]) * root_px
    if v.endswith("em"):
        return float(v[:-2]) * font_px
    return px(v)


def _whole(font_px: float) -> float:
    """A font size that an em token left a rounding error away from a whole number
    (1.28571429em of 14 px is 18.00000006) is that whole number.

    ``_box.draw_text`` then lets Qt draw the size itself instead of drawing it at 1000 px and
    scaling it down, which is what a size that is really fractional needs."""
    whole = round(font_px)
    return float(whole) if abs(font_px - whole) < 1e-3 else font_px


@dataclass
class HeaderStyle:
    box: Box                    # the header block
    font_px: float
    line_height: float          # one line of the header's own text (layout, 1/64 px)
    line_height_css: float      # the same, as the computed `line-height` reports it
    text_transform: str
    margin_top: float
    margin_bottom: float
    sub_font_px: float          # `.sub.header` inside the header
    sub_line_height: float
    sub_line_height_css: float
    sub_color: QColor
    icon_font_px: float
    icon_margin: float          # padding-left of `.content` after the icon


def resolve(tag: str | None = None, size: str | None = None, dividing: bool = False,
            sub: bool = False, disabled: bool = False, context_px: float | None = None,
            colour: str | None = None) -> HeaderStyle:
    """header.css's cascade for one variant, flattened.

    ``tag``: h1-h5 (`h1.ui.header`); ``size``: mini to massive (`.ui.huge.header`);
    ``sub``: the standalone `.ui.sub.header`. ``context_px`` is the font size the
    header sits in (default: ``emSize``). ``colour``: one of ``COLOURS`` (`.ui.red.header`), for the
    text and the icon, which inherits it. A `.sub.header` inside keeps its own colour.
    """
    T = TOKENS
    if colour is not None and colour not in COLOURS:
        raise ValueError(f"unknown header colour {colour!r}")
    if tag is not None and tag not in TAGS:
        raise ValueError(f"unknown header tag {tag!r}")
    if size is not None and size not in SIZES:
        raise ValueError(f"unknown header size {size!r}")
    em = px(T["emSize"])
    ctx = em if context_px is None else context_px
    if sub:
        fs = _len(T["subHeadingFontSize"], ctx, em)
    elif size:
        fs = _len(T[f"{size}FontSize"], ctx, em)
    elif tag:
        fs = _len(T[tag], ctx, em)
    else:
        fs = _len("1.28571429em", ctx, em)  # `.ui.header:not(h1)...:not(h6)`
    fs = _whole(fs)
    if colour is None:
        text, border = _parse_colour(T["textColor"]), _parse_colour(T["borderColor"])
        rule = "dividedBorderWidth"
    else:       # `.ui.red.dividing.header { border-bottom: 2px solid }`
        token = f"{colour}Color" if colour in ("primary", "secondary") else colour
        text = border = _parse_colour(T[token])
        rule = "dividedColoredBorderWidth"
    padding = (0.0, 0.0, 0.0, 0.0)
    bw = (0.0, 0.0, 0.0, 0.0)
    side_colors = None
    if dividing:
        padding = (0.0, 0.0, _len(T["dividedBorderPadding"], fs, em), 0.0)
        bw = (0.0, 0.0, _len(T[rule], fs, em), 0.0)
        side_colors = (QColor(text), QColor(text), border, QColor(text))
    # `border: none` leaves every border colour at currentColor
    box = Box(background=QColor(0, 0, 0, 0), color=text, padding=padding, border_width=bw,
              border_color=QColor(text), side_colors=side_colors, font_px=fs,
              font_weight=_WEIGHTS[T["fontWeight"]],
              opacity=float(T["disabledOpacity"]) if disabled else 1.0)
    margin_top = _len(T["firstMargin"], fs, em)
    margin_bottom = 0.0
    if sub:   # `.ui.sub.header` follows `.ui.header:last-child` in header.css
        margin_bottom = _len(T["subHeadingDistance"], fs, em)
        box.font_weight = _WEIGHTS[T["subHeadingFontWeight"]]
    sub_fs = _whole(_len(T[f"{tag}SubHeaderFontSize"], ctx, em) if tag
                    else _len(T["h5SubHeaderFontSize"], ctx, em))
    lh, sub_lh = _len(T["lineHeight"], fs, em), _len(T["subHeaderLineHeight"], sub_fs, em)
    return HeaderStyle(box, fs, lu_round(lh), lh, "uppercase" if sub else "none", margin_top,
                       margin_bottom, sub_fs, lu_round(sub_lh), sub_lh,
                       _parse_colour(T["mutedTextColor"]), _len(T["iconSize"], fs, em),
                       _len(T["iconMargin"], fs, em))


@dataclass
class Layout:
    """A header's boxes, in CSS px from the header's top-left (its border box)."""
    width: float
    height: float                       # border box
    icon: QRectF | None = None          # the icon table cell
    content: QRectF | None = None       # the `.content` table cell
    text: QRectF | None = None          # the header's own text: its widest line, all its lines
    sub: QRectF | None = None           # `.sub.header` inside `.content`
    lines: list[str] = field(default_factory=list)          # the text as shown
    sub_lines: list[str] = field(default_factory=list)


def _shown(style: HeaderStyle, text: str) -> str:
    """The text as it is drawn: a standalone sub header's is uppercase."""
    return text.upper() if style.text_transform == "uppercase" else text


def content_widths(style: HeaderStyle, text: str, icon: str | None,
                   sub_text: str | None) -> tuple[float, float]:
    """(min-content, max-content) border-box width of a header: its widest unbreakable word, or
    its text on one line; beside an icon, of the text and the sub header, plus the icon cell
    and the gap."""
    b = style.box
    shown = _shown(style, text)
    lo = min_content(shown, style.font_px, b.font_weight)
    hi = text_width(shown, style.font_px, b.font_weight)
    side = b.border_width[3] + b.padding[3] + b.padding[1] + b.border_width[1]
    if icon is not None:
        side += _icon.cell_width(icon, style.icon_font_px) + style.icon_margin
        lo = max(lo, min_content(sub_text or "", style.sub_font_px, 400))
        hi = max(hi, text_width(sub_text or "", style.sub_font_px, 400))
    return lo + side, hi + side


def layout(style: HeaderStyle, width: float, text: str, icon: str | None,
           sub_text: str | None) -> Layout:
    """The boxes of one header (a table of icon + content when it has an icon), ``width`` px
    wide. The text and the sub header wrap. The table is as wide as its content on one line; in
    a narrower header the content cell gives way, down to its widest word, and the icon cell
    keeps its width."""
    b = style.box
    bw = b.border_width
    pad = b.padding
    text = _shown(style, text)
    left, top = bw[3] + pad[3], bw[0] + pad[0]
    avail = width - left - pad[1] - bw[1]
    if icon is None:
        lines = fit_lines(text, avail, style.font_px, b.font_weight)
        w = max(text_width(line, style.font_px, b.font_weight) for line in lines)
        rect = QRectF(left, top, w, len(lines) * style.line_height)
        return Layout(width, top + rect.height() + pad[2] + bw[2], text=rect, lines=lines)
    ifs = style.icon_font_px
    icon_w = _icon.cell_width(icon, ifs)
    lo, hi = content_widths(style, text, icon, sub_text)
    side = left + pad[1] + bw[1] + icon_w + style.icon_margin
    inner_w = min(hi - side, max(lo - side, avail - icon_w - style.icon_margin))
    lines = fit_lines(text, inner_w, style.font_px, b.font_weight)
    sub_lines = fit_lines(sub_text, inner_w, style.sub_font_px, 400) if sub_text else []
    text_h, sub_h = len(lines) * style.line_height, len(sub_lines) * style.sub_line_height
    content_h = text_h + sub_h
    row_h = max(ifs, content_h)
    off = (row_h - content_h) / 2
    text_x = left + icon_w + style.icon_margin
    lay = Layout(width, top + row_h + pad[2] + bw[2],
                 icon=QRectF(left, top, icon_w, row_h),
                 content=QRectF(left + icon_w, top, style.icon_margin + inner_w, row_h),
                 text=QRectF(text_x, top + off, max(text_width(line, style.font_px, b.font_weight)
                                                    for line in lines), text_h),
                 lines=lines, sub_lines=sub_lines)
    if sub_text:
        lay.sub = QRectF(text_x, top + off + text_h, inner_w, sub_h)
    return lay


class Header(BoxWidget):
    """`.ui.header`: ``text`` and, for an icon header, ``icon`` (a Fomantic icon
    name) and ``sub_text`` (the `.sub.header` under the text). Both wrap at the header's width.

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``), from the
    width of its widest word up, and ``heightForWidth()`` is the height it has there.

    ``colour`` is one of ``COLOURS`` (`.ui.red.header`). ``set_colour()`` and ``set_disabled()``
    change the look in place."""

    _width = LayoutWidth()
    _one_line_at_hint = True

    def __init__(self, text: str = "", tag: str | None = None, size: str | None = None,
                 dividing: bool = False, sub: bool = False, icon: str | None = None,
                 sub_text: str | None = None, disabled: bool = False,
                 width: float | None = 368.0,
                 parent: QWidget | None = None, *, colour: str | None = None):
        super().__init__(parent)
        if icon is not None:
            _icon.require(icon)
        if sub_text is not None and icon is None:
            raise ValueError("a sub header is ported inside an icon header only")
        self._text, self.icon_name, self.sub_text = text, icon, sub_text
        self.variant = dict(tag=tag, size=size, dividing=dividing, sub=sub, disabled=bool(disabled),
                            colour=colour)
        self._width = width
        if width is None:
            self.make_height_follow_width()
        resolve(**self.variant)  # validate early
        answer_screen_readers()

    def text(self) -> str:
        return self._text

    def accessible_interface(self) -> HeadingInterface:
        """What a screen reader gets (``_accessible``)."""
        return HeadingInterface(self)

    def state(self) -> str:
        return "disabled" if self.variant["disabled"] else "default"

    def colour(self) -> str | None:
        """The name of the header's colour, or None."""
        return self.variant["colour"]

    def set_colour(self, colour: str | None) -> None:
        """Change the colour (``None``: the usual one). The size stays, but for a `dividing` header,
        whose line is 2 px in a colour and 1 px without one."""
        self._set_look(colour=colour)

    def set_disabled(self, disabled: bool = True) -> None:
        self._set_look(disabled=bool(disabled))

    def _set_look(self, **change) -> None:
        new = {**self.variant, **change}
        if new == self.variant:
            return
        resolve(**new)          # (a wrong colour changes nothing)
        self.variant = new
        if new["dividing"] and "colour" in change:
            self.updateGeometry()
        self.update()

    def style_now(self) -> HeaderStyle:
        return resolve(**self.variant)

    def _geometry_style(self) -> HeaderStyle:
        """``style_now()`` to read lengths and fonts from (``_box.shared_style``)."""
        return shared_style(resolve, (TOKENS,), **self.variant)

    def _layout_in(self, width: float) -> Layout:
        return layout(self._geometry_style(), width, self._text, self.icon_name, self.sub_text)

    def layout_now(self) -> Layout:
        return self._layout_in(self._width)

    def _widths(self) -> tuple[float, float]:
        return content_widths(self._geometry_style(), self._text, self.icon_name, self.sub_text)

    def natural_width(self) -> float:
        """Shrink-to-fit: the text (or the icon and content cells) on one line, inside the
        padding and borders."""
        return self._widths()[1]

    def min_layout_width(self) -> float:
        return self._widths()[0]

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return self.follows_layout()

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        """The height ``width`` px wide (a fixed-width header: its own height)."""
        box = self.box_width_in(float(width)) if self.follows_layout() else self._width
        return round(self._layout_in(box).height)

    def sizeHint(self) -> QSize:
        w = self.width_hint()
        return QSize(round(w), round(self._layout_in(w).height))

    def minimumSizeHint(self) -> QSize:
        hint = self.sizeHint()
        if self.follows_layout():
            hint.setWidth(math.ceil(self.min_layout_width()))
        return hint

    def box_dict(self) -> dict:
        lay = self.layout_now()
        return {"x": 0.0, "y": 0.0, "width": lay.width, "height": lay.height}

    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        b = s.box
        lay = self.layout_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(b.opacity)
        exposed = Exposed(event.region())
        paint_box(p, QRectF(0, 0, lay.width, lay.height), b, exposed=exposed)
        p.setFont(font(s.font_px, b.font_weight))
        p.setPen(b.color)
        for k, line in enumerate(lay.lines):
            y = baseline(lay.text.y() + k * s.line_height, s.line_height, s.font_px, b.font_weight)
            if not exposed.meets_text(lay.text.x(), y, line, s.font_px, b.font_weight):
                continue
            draw_text(p, QPointF(lay.text.x(), math.floor(y + 0.5)), line)
        if lay.icon is not None:
            size = max(round(s.icon_font_px), 1)
            ir = lay.icon
            _icon.draw(p, QPointF(ir.center().x() - size / 2, ir.center().y() - size / 2),
                       self.icon_name, size, b.color)
        if lay.sub is not None:
            sr = lay.sub
            p.setFont(font(s.sub_font_px, 400))
            p.setPen(s.sub_color)
            for k, line in enumerate(lay.sub_lines):
                y = baseline(sr.y() + k * s.sub_line_height, s.sub_line_height, s.sub_font_px, 400)
                if not exposed.meets_text(sr.x(), y, line, s.sub_font_px, 400):
                    continue
                draw_text(p, QPointF(sr.x(), math.floor(y + 0.5)), line)
        p.end()


# -- `ui icon header` -------------------------------------------------------------------------

@dataclass
class IconHeaderLayout:
    """An icon header's boxes, in CSS px from its top-left (a border box with no padding)."""
    width: float
    height: float
    icon: QRectF | None = None           # the `i.icon` block: the whole width, 3em tall
    content: QRectF | None = None        # `.content` (present with a sub header)
    lines: list[tuple[str, QRectF]] = field(default_factory=list)      # the text, centred
    sub: QRectF | None = None            # `.sub.header` inside `.content`
    sub_lines: list[tuple[str, QRectF]] = field(default_factory=list)


def _icon_header_fonts() -> tuple[HeaderStyle, float, float, float]:
    """(the style of a `div.ui.header`, the icon's size, the sub header's font size and its
    line height): what `.ui.icon.header` lays out with."""
    T = TOKENS
    s = resolve()
    em = px(T["emSize"])
    sub_fs = _len(T["subHeaderFontSize"], s.font_px, em)
    return (s, _len(T["iconHeaderSize"], s.font_px, em), sub_fs,
            lu_round(_len(T["subHeaderLineHeight"], sub_fs, em)))


def icon_header_layout(text: str, icon: str | None, sub_text: str | None,
                       width: float) -> IconHeaderLayout:
    """The boxes of `<div class="ui icon header"><i class="x icon"></i>text</div>`, or with
    ``<div class="content">text<div class="sub header">sub</div></div>``, ``width`` px wide.

    The icon is a block as wide as the header and ``iconHeaderSize`` (3em) tall (`line-height:
    1`), with ``iconHeaderMargin`` under it; the text and the sub header are blocks of centred
    lines, wrapped to the width the way a browser breaks a paragraph. Heights are laid out in
    1/64 px (Chromium's LayoutUnit).
    """
    s, icon_size, sub_fs, sub_lh = _icon_header_fonts()
    em = px(TOKENS["emSize"])
    weight = s.box.font_weight
    lay = IconHeaderLayout(width, 0.0)
    y = 0.0
    if icon is not None:
        lay.icon = QRectF(0.0, 0.0, width, icon_size)
        y = icon_size + _len(TOKENS["iconHeaderMargin"], s.font_px, em)
    top = y
    for line in wrap(text, width, s.font_px, weight):
        w = text_width(line, s.font_px, weight)
        lay.lines.append((line, QRectF((width - w) / 2, y, w, s.line_height)))
        y += s.line_height
    sub_top = y
    for line in wrap(sub_text or "", width, sub_fs, 400):
        w = text_width(line, sub_fs, 400)
        lay.sub_lines.append((line, QRectF((width - w) / 2, y, w, sub_lh)))
        y += sub_lh
    if sub_text:
        lay.content = QRectF(0.0, top, width, y - top)
        lay.sub = QRectF(0.0, sub_top, width, y - sub_top)
    lay.height = y
    return lay


def icon_header_widths(text: str, icon: str | None, sub_text: str | None) -> tuple[float, float]:
    """(min-content, max-content) width of an icon header: the widest unbreakable word, and the
    widest of the text and the sub header on one line each (the icon is as wide as its
    glyph's advance, so it counts towards the max-content width only)."""
    s, icon_size, sub_fs, _ = _icon_header_fonts()
    weight = s.box.font_weight
    lo = max(min_content(text, s.font_px, weight), min_content(sub_text or "", sub_fs, 400))
    hi = max(max_content(text, s.font_px, weight), max_content(sub_text or "", sub_fs, 400),
             _icon.advance_em(icon, missing=1.0) * icon_size if icon is not None else 0.0)
    return lo, hi


def _faded(c: QColor, opacity: float) -> QColor:
    """``c`` in an element with this `opacity`. The browser paints the element and then takes this part
    of its alpha, cut to a whole step of 255 (measured: 222 x 0.45 = 99.9 is 99). The parts of a header
    do not overlap, so each can have it on its own. ``QPainter.setOpacity`` gives one step more."""
    faded = QColor(c)
    faded.setAlpha(math.floor(c.alpha() * opacity))
    return faded


class IconHeader(BoxWidget):
    """`.ui.icon.header`: ``icon`` (a Fomantic icon name) stacked over ``text``, both centred,
    and the optional ``sub_text`` (a `.sub.header` in `.content`) under it. The text wraps.

    The widget is the header's border box (it has no padding, border or background); the
    margins of a `.ui.icon.header` (2rem above unless it is the first child, 1rem below, under
    the icon 0.5rem) belong to the container, which is a ``Segment(variant="placeholder")``
    when the header is used there.

    ``width=None`` (the default): the box takes the width its layout gives. ``sizeHint()`` is
    the max-content width (an inline-block's shrink-to-fit width), ``minimumSizeHint()`` the
    min-content width (the widest unbreakable word), and ``hasHeightForWidth()`` is true, so a
    layout makes the header taller as it makes it narrower. A number is a fixed width.

    ``set_text()``, ``set_icon()`` and ``set_sub_text()`` change the content in place. The
    accessible name is the text, and the accessible description the sub header.

    ``colour`` is one of ``COLOURS`` (`.ui.red.icon.header`): the icon and the text have it, the sub
    header does not. ``disabled`` is `.ui.disabled.header`: all of it at 0.45. ``set_colour()`` and
    ``set_disabled()`` change them in place; the size stays."""

    _width = LayoutWidth()

    def __init__(self, text: str = "", icon: str | None = None, sub_text: str | None = None,
                 width: float | None = None, parent: QWidget | None = None, *,
                 colour: str | None = None, disabled: bool = False):
        super().__init__(parent)
        if icon is not None:
            _icon.require(icon)
        resolve(colour=colour)      # validate early
        self._look = {"colour": colour, "disabled": bool(disabled)}
        self._text, self._icon_name, self._sub_text = str(text), icon, sub_text or None
        self._width = width
        self._hints: dict = {}
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self._update_accessible()
        answer_screen_readers()

    def accessible_interface(self) -> HeadingInterface:
        """What a screen reader gets (``_accessible``)."""
        return HeadingInterface(self)

    # -- content ---------------------------------------------------------------------------
    def text(self) -> str:
        return self._text

    def icon_name(self) -> str | None:
        return self._icon_name

    def sub_text(self) -> str | None:
        """The sub header (``None``: there is none)."""
        return self._sub_text

    def state(self) -> str:
        return "disabled" if self._look["disabled"] else "default"

    def colour(self) -> str | None:
        """The name of the header's colour, or None."""
        return self._look["colour"]

    def set_colour(self, colour: str | None) -> None:
        """Change the colour of the icon and the text (``None``: the usual one)."""
        self._set_look(colour=colour)

    def set_disabled(self, disabled: bool = True) -> None:
        self._set_look(disabled=bool(disabled))

    def _set_look(self, **change) -> None:
        new = {**self._look, **change}
        if new != self._look:
            resolve(**new)      # (a wrong colour changes nothing)
            self._look = new
            self.update()

    def style_now(self) -> HeaderStyle:
        return resolve(**self._look)

    def set_text(self, text: str) -> None:
        self._set_content(_text=str(text))

    def set_icon(self, icon: str | None) -> None:
        if icon is not None:
            _icon.require(icon)
        self._set_content(_icon_name=icon)

    def set_sub_text(self, sub_text: str | None) -> None:
        """Change the sub header in place (``None`` or ``""`` removes it)."""
        self._set_content(_sub_text=sub_text or None)

    def _set_content(self, **change) -> None:
        if all(getattr(self, k) == v for k, v in change.items()):
            return
        for k, v in change.items():
            setattr(self, k, v)
        self._hints.clear()
        self.updateGeometry()
        if self.follows_layout() and self.parentWidget() is None:
            self.resize(self.sizeHint())
        self.update()
        self._update_accessible()

    def _update_accessible(self) -> None:
        self.setAccessibleName(self._text)
        self.setAccessibleDescription(self._sub_text or "")

    # -- geometry --------------------------------------------------------------------------
    def _layout_in(self, width: float) -> IconHeaderLayout:
        key = ("layout", width)
        if key not in self._hints:
            if len(self._hints) > 64:      # a window dragged through many widths
                self._hints.clear()
            self._hints[key] = icon_header_layout(self._text, self._icon_name, self._sub_text,
                                                  width)
        return self._hints[key]

    def _widths(self) -> tuple[float, float]:
        if "widths" not in self._hints:
            self._hints["widths"] = icon_header_widths(self._text, self._icon_name,
                                                       self._sub_text)
        return self._hints["widths"]

    def layout_now(self) -> IconHeaderLayout:
        return self._layout_in(self._width)

    def natural_width(self) -> float:
        return self._widths()[1]

    def min_layout_width(self) -> float:
        return self._widths()[0]

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        """The height ``width`` px wide (a fixed-width header: its own height)."""
        if not self.follows_layout():
            return round(self._layout_in(self._width).height)
        return round(self._layout_in(max(float(width), self.min_layout_width())).height)

    def sizeHint(self) -> QSize:  # noqa: N802
        w = self.width_hint()
        return QSize(round(w), round(self._layout_in(w).height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        if not self.follows_layout():
            return self.sizeHint()
        lo = self.min_layout_width()
        return QSize(round(lo), round(self._layout_in(self.natural_width()).height))

    def box_dict(self) -> dict:
        lay = self.layout_now()
        return {"x": 0.0, "y": 0.0, "width": lay.width, "height": lay.height}

    def part_rects(self) -> dict[str, QRectF]:
        """The header's parts in its own coordinates, named as the harness names them."""
        lay = self.layout_now()
        out = {"header": QRectF(0.0, 0.0, lay.width, lay.height)}
        for name, rect in (("icon", lay.icon), ("content", lay.content), ("sub", lay.sub)):
            if rect is not None:
                out[name] = rect
        return out

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        s = self.style_now()
        lay = self.layout_now()
        sub_fs = _icon_header_fonts()[2]
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        opacity = float(TOKENS["iconHeaderOpacity"]) * s.box.opacity
        main, sub = _faded(s.box.color, opacity), _faded(s.sub_color, opacity)
        if lay.icon is not None:
            size = max(round(lay.icon.height()), 1)
            c = lay.icon.center()
            _icon.draw(p, QPointF(c.x() - size / 2, lay.icon.y()), self._icon_name, size, main)
        p.setFont(font(s.font_px, s.box.font_weight))
        p.setPen(main)
        exposed = Exposed(event.region())
        for line, r in lay.lines:
            y = baseline(r.y(), s.line_height, s.font_px, s.box.font_weight)
            if exposed.meets_text(r.x(), y, line, s.font_px, s.box.font_weight):
                draw_text(p, QPointF(r.x(), y), line)
        p.setFont(font(sub_fs, 400))
        p.setPen(sub)
        sub_lh = _icon_header_fonts()[3]
        for line, r in lay.sub_lines:
            y = baseline(r.y(), sub_lh, sub_fs, 400)
            if exposed.meets_text(r.x(), y, line, sub_fs, 400):
                draw_text(p, QPointF(r.x(), y), line)
        p.end()
