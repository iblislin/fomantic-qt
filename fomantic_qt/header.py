# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.header`: page headers h1-h5, the content sizes mini to
massive, dividing, `sub header`, a header with an icon and content (and a
`sub header` inside it), and disabled.

Every visual value comes from ``TOKENS`` (the header's LESS scope:
site.variables then header.variables); ``resolve`` flattens header.css's
cascade for one variant. Fomantic declares no transition or animation for
these variants, so there is no transition table.

A header is a block: its width is the container's (``Header(width=...)``).
It is assumed to be its container's only child, so header.css's
`:first-child` / `:last-child` margins apply. A header with an icon is a
two-cell table (the icon cell, then `.content`), laid out the way a browser
lays out `display: table-cell`: the icon cell is as wide as the Font Awesome
glyph's advance when that is more than 1.18em (``icon.ADVANCE_EM``).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, LayoutWidth, baseline, draw_text, font, paint_box,
                              text_width)
from fomantic_qt._css import colour, px, mark_px
from fomantic_qt._textflow import lu_round

__all__ = ["Header", "TOKENS", "TAGS", "SIZES", "resolve", "layout"]

TAGS = ("h1", "h2", "h3", "h4", "h5")
SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")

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
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "dividedBorderWidth")

_WEIGHTS = {"bold": 700, "normal": 400}


def _len(value: str, font_px: float, root_px: float) -> float:
    """A token length in px: px, em (of ``font_px``) or rem."""
    v = value.strip()
    if v.endswith("rem"):
        return float(v[:-3]) * root_px
    if v.endswith("em"):
        return float(v[:-2]) * font_px
    return px(v)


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
            sub: bool = False, disabled: bool = False, context_px: float | None = None
            ) -> HeaderStyle:
    """header.css's cascade for one variant, flattened.

    ``tag``: h1-h5 (`h1.ui.header`); ``size``: mini to massive (`.ui.huge.header`);
    ``sub``: the standalone `.ui.sub.header`. ``context_px`` is the font size the
    header sits in (default: ``emSize``).
    """
    T = TOKENS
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
    text = colour(T["textColor"])
    border = colour(T["borderColor"])
    padding = (0.0, 0.0, 0.0, 0.0)
    bw = (0.0, 0.0, 0.0, 0.0)
    side_colors = None
    if dividing:
        padding = (0.0, 0.0, _len(T["dividedBorderPadding"], fs, em), 0.0)
        bw = (0.0, 0.0, _len(T["dividedBorderWidth"], fs, em), 0.0)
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
    sub_fs = _len(T[f"{tag}SubHeaderFontSize"], ctx, em) if tag else _len(T["h5SubHeaderFontSize"],
                                                                         ctx, em)
    lh, sub_lh = _len(T["lineHeight"], fs, em), _len(T["subHeaderLineHeight"], sub_fs, em)
    return HeaderStyle(box, fs, lu_round(lh), lh, "uppercase" if sub else "none", margin_top,
                       margin_bottom, sub_fs, lu_round(sub_lh), sub_lh,
                       colour(T["mutedTextColor"]), _len(T["iconSize"], fs, em),
                       _len(T["iconMargin"], fs, em))


@dataclass
class Layout:
    """A header's boxes, in CSS px from the header's top-left (its border box)."""
    width: float
    height: float                       # border box
    icon: QRectF | None = None          # the icon table cell
    content: QRectF | None = None       # the `.content` table cell
    text: QRectF | None = None          # the header's own text line
    sub: QRectF | None = None           # `.sub.header` inside `.content`


def layout(style: HeaderStyle, width: float, text: str, icon: str | None,
           sub_text: str | None) -> Layout:
    """The boxes of one header (a table of icon + content when it has an icon)."""
    b = style.box
    bw = b.border_width
    pad = b.padding
    if icon is None:
        h = bw[0] + pad[0] + style.line_height + pad[2] + bw[2]
        text_x = bw[3] + pad[3]
        return Layout(width, h, text=QRectF(text_x, bw[0] + pad[0],
                                            text_width(text, style.font_px, b.font_weight),
                                            style.line_height))
    ifs = style.icon_font_px
    icon_w = _icon.cell_width(icon, ifs)
    text_w = text_width(text, style.font_px, b.font_weight)
    sub_w = text_width(sub_text, style.sub_font_px, 400) if sub_text else 0.0
    content_h = style.line_height + (style.sub_line_height if sub_text else 0.0)
    inner_w = max(text_w, sub_w)
    content_w = style.icon_margin + inner_w
    row_h = max(ifs, content_h)
    top = bw[0] + pad[0]
    off = (row_h - content_h) / 2
    left = bw[3] + pad[3]
    lay = Layout(width, bw[0] + pad[0] + row_h + pad[2] + bw[2],
                 icon=QRectF(left, top, icon_w, row_h),
                 content=QRectF(left + icon_w, top, content_w, row_h),
                 text=QRectF(left + icon_w + style.icon_margin, top + off, text_w,
                             style.line_height))
    if sub_text:
        lay.sub = QRectF(left + icon_w + style.icon_margin, top + off + style.line_height,
                         inner_w, style.sub_line_height)
    return lay


class Header(BoxWidget):
    """`.ui.header`: ``text`` and, for an icon header, ``icon`` (a Fomantic icon
    name) and ``sub_text`` (the `.sub.header` under the text).

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``)."""

    _width = LayoutWidth()

    def __init__(self, text: str = "", tag: str | None = None, size: str | None = None,
                 dividing: bool = False, sub: bool = False, icon: str | None = None,
                 sub_text: str | None = None, disabled: bool = False,
                 width: float | None = 368.0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        if icon is not None and icon not in _icon.PHOSPHOR:
            raise ValueError(f"no Phosphor glyph mapped for icon {icon!r}")
        if sub_text is not None and icon is None:
            raise ValueError("a sub header is ported inside an icon header only")
        self._text, self.icon_name, self.sub_text = text, icon, sub_text
        self.variant = dict(tag=tag, size=size, dividing=dividing, sub=sub, disabled=disabled)
        self._width = width
        resolve(**self.variant)  # validate early

    def text(self) -> str:
        return self._text

    def state(self) -> str:
        return "disabled" if self.variant["disabled"] else "default"

    def style_now(self) -> HeaderStyle:
        return resolve(**self.variant)

    def layout_now(self) -> Layout:
        return layout(self.style_now(), self._width, self._text, self.icon_name, self.sub_text)

    def natural_width(self) -> float:
        """Shrink-to-fit: the text (or the icon and content cells) inside the padding and
        borders."""
        s = self.style_now()
        b = s.box
        lay = layout(s, 0.0, self._text, self.icon_name, self.sub_text)
        right = lay.content.right() if lay.content is not None else lay.text.right()
        return right + b.padding[1] + b.border_width[1]

    def sizeHint(self) -> QSize:
        lay = self.layout_now()
        return QSize(round(self.width_hint()), round(lay.height))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def box_dict(self) -> dict:
        lay = self.layout_now()
        return {"x": 0.0, "y": 0.0, "width": lay.width, "height": lay.height}

    def paintEvent(self, event) -> None:
        s = self.style_now()
        b = s.box
        lay = self.layout_now()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(b.opacity)
        paint_box(p, QRectF(0, 0, lay.width, lay.height), b)
        text = self._text.upper() if s.text_transform == "uppercase" else self._text
        p.setFont(font(s.font_px, b.font_weight))
        p.setPen(b.color)
        t = lay.text
        draw_text(p, QPointF(t.x(), baseline(t.y(), s.line_height, s.font_px, b.font_weight)),
                     text)
        if lay.icon is not None:
            size = max(round(s.icon_font_px), 1)
            img = _icon.render(self.icon_name, size, b.color)
            ir = lay.icon
            p.drawImage(QPointF(ir.center().x() - size / 2, ir.center().y() - size / 2), img)
        if lay.sub is not None:
            sr = lay.sub
            p.setFont(font(s.sub_font_px, 400))
            p.setPen(s.sub_color)
            draw_text(p, QPointF(sr.x(), baseline(sr.y(), s.sub_line_height, s.sub_font_px, 400)),
                         self.sub_text)
        p.end()
