# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.statistic` and `.ui.statistics`: a `.value` and a `.label` in a column (or,
`horizontal`, in a row), the sizes mini to massive, the colours and their `inverted` forms,
text values (`.text.value`, bold, two lines high), values with an icon or an image, `floated`
statistics and groups of statistics (`ui statistics`, and `ui three statistics`).

Every value comes from ``TOKENS`` (the statistic's LESS scope: site.variables then
statistic.variables); ``resolve`` flattens statistic.css's cascade for one variant. Fomantic
declares no transition or animation for a statistic, so there is no transition table.

A statistic is an inline-flex box: as wide as its widest item (the value's content or the label
text), the value over the label, both centred. The value is a block with `line-height: 1em`;
its inline content is laid out as a browser does: the text's strut, an icon (an inline-block
`1em` high, baseline aligned, drawn with a Font Awesome glyph whose metrics are 0.875 em
ascent and 0.125 em descent) or an image (bottom on the baseline) share a line box that is as
high as the highest ascent plus the deepest descent. Chromium rounds ascent and descent to
whole pixels and floors the half-leading; ``fomantic_qt.text.inline_box`` has the text's.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import icon as _icon
from fomantic_qt._box import BoxWidget, draw_text, font, text_width
from fomantic_qt._css import colour, px
from fomantic_qt.config import root_px
from fomantic_qt._textflow import lu_floor, lu_round
from fomantic_qt.text import COLOURS, colour_token, inline_box

__all__ = ["Statistic", "Statistics", "Value", "TOKENS", "SIZES", "COLOURS", "COUNTS", "resolve",
           "layout", "group_layout", "resolve_margin"]

SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")
COUNTS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
COUNT_MIN_WIDTH = {"one": "100%", "two": "50%", "three": "33.33333333%", "four": "25%",
                   "five": "20%", "six": "16.66666667%", "seven": "14.28571429%",
                   "eight": "12.5%", "nine": "11.11111111%", "ten": "10%"}   # literals in the css

FONT_STACK = ('"Lato", system-ui, -apple-system, "Segoe UI", Roboto, Oxygen, Ubuntu, Cantarell, '
              '"Helvetica Neue", Arial, "Noto Sans", "Liberation Sans", sans-serif, '
              '"Apple Color Emoji", "Segoe UI Emoji", "Segoe UI Symbol", "Noto Color Emoji"')

TOKENS: dict[str, str] = {
    "verticalMargin": "1em",
    "margin": "1em 0",
    "textAlign": "center",
    "maxWidth": "none",
    "horizontalSpacing": "1.5em",
    "rowSpacing": "1em",
    "groupMargin": "1em -1.5em -1em",
    "elementMargin": "0 1.5em 1em",
    "elementMaxWidth": "none",
    "valueFont": FONT_STACK,
    "valueFontWeight": "normal",
    "valueLineHeight": "1em",
    "valueColor": "#1b1c1d",
    "valueTextTransform": "uppercase",
    "labelSize": "1em",
    "topLabelDistance": "0",
    "bottomLabelDistance": "0",
    "labelFont": FONT_STACK,
    "labelFontWeight": "bold",
    "labelColor": "rgba(0, 0, 0, 0.87)",
    "labelLineHeight": "1.14285714em",
    "labelTextTransform": "uppercase",
    "textValueLineHeight": "1em",
    "textValueMinHeight": "2em",
    "textValueFontWeight": "bold",
    "imageHeight": "3rem",
    "imageVerticalAlign": "baseline",
    "horizontalGroupElementMargin": "1em 0",
    "horizontalLabelDistance": "0.75em",
    "leftFloatedMargin": "0 2em 1em 0",
    "rightFloatedMargin": "0 0 1em 2em",
    "invertedValueColor": "#fff",
    "invertedLabelColor": "rgba(255, 255, 255, 0.9)",
    "itemGroupMargin": "0 0 -1em",
    "itemMargin": "0 0 1em",
    "stackableRowSpacing": "2rem",
    "stackableGutter": "2rem",
    "miniTextValueSize": "1rem",
    "miniValueSize": "1.5rem",
    "miniHorizontalValueSize": "1.5rem",
    "tinyTextValueSize": "1rem",
    "tinyValueSize": "2rem",
    "tinyHorizontalValueSize": "2rem",
    "smallTextValueSize": "1rem",
    "smallValueSize": "3rem",
    "smallHorizontalValueSize": "2rem",
    "textValueSize": "2rem",
    "valueSize": "4rem",
    "horizontalValueSize": "3rem",
    "largeTextValueSize": "2.5rem",
    "largeValueSize": "5rem",
    "largeHorizontalValueSize": "4rem",
    "bigTextValueSize": "2.5rem",
    "bigValueSize": "5.5rem",
    "bigHorizontalValueSize": "4.5rem",
    "hugeTextValueSize": "2.5rem",
    "hugeValueSize": "6rem",
    "hugeHorizontalValueSize": "5rem",
    "massiveTextValueSize": "3rem",
    "massiveValueSize": "7rem",
    "massiveHorizontalValueSize": "6rem",
    "emSize": "14px",
    "lineHeight": "1.4285em",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "black": "#1b1c1d",
    "white": "#fff",
    "invertedTextColor": "rgba(255, 255, 255, 0.9)",
    "primaryColor": "#2185d0",
    "secondaryColor": "#1b1c1d",
    "red": "#db2828",
    "orange": "#f2711c",
    "yellow": "#fbbd08",
    "olive": "#b5cc18",
    "green": "#21ba45",
    "teal": "#00b5ad",
    "blue": "#2185d0",
    "violet": "#6435c9",
    "purple": "#a333c8",
    "pink": "#e03997",
    "brown": "#a5673f",
    "grey": "#767676",
    "lightPrimaryColor": "#54c8ff",
    "lightSecondaryColor": "#545454",
    "lightRed": "#ff695e",
    "lightOrange": "#ff851b",
    "lightYellow": "#ffe21f",
    "lightOlive": "#d9e778",
    "lightGreen": "#2ecc40",
    "lightTeal": "#6dffff",
    "lightBlue": "#54c8ff",
    "lightViolet": "#a291fb",
    "lightPurple": "#dc73ff",
    "lightPink": "#ff8edf",
    "lightBrown": "#d67c1c",
    "lightGrey": "#dcddde",
    "lightBlack": "#545454",
}

# Font Awesome's metrics (units per em 512: ascent 448, descent 64), which size an icon's own
# line box; measured against Chromium's icon rects at eight sizes.
FA_ASCENT, FA_DESCENT = 0.875, 0.125
_WEIGHTS = {"normal": 400, "bold": 700}


# -- lengths --------------------------------------------------------------------------------

def _round(v: float) -> int:
    """Round half up, as Chromium rounds a font's ascent and descent."""
    return math.floor(v + 0.5)


def _lu(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it: a multiple of 1/64 px, floored (so a
    negative margin of exactly -21 stays -21)."""
    return math.floor(v * 64 + 1e-6) / 64


def length(value: str, em: float | None = None) -> float:
    """A token length in px: `px`, `em` (of ``em``), `rem` (of the page's 14 px). An `em` or
    `rem` is a float32 product (Chromium computes lengths in single precision) floored to a
    LayoutUnit."""
    em = root_px() if em is None else em
    v = value.strip()
    if v == "0":
        return 0.0
    if v.endswith("rem"):
        return _lu(float(np.float32(v[:-3]) * np.float32(px(TOKENS["emSize"]))))
    if v.endswith("em"):
        return _lu(float(np.float32(v[:-2]) * np.float32(em)))
    return px(v)


def margin_box(value: str, em: float | None = None) -> tuple[float, float, float, float]:
    """A `margin` shorthand (1 to 4 lengths) as top, right, bottom, left."""
    v = [length(p, em) for p in value.split()]
    if len(v) == 1:
        return (v[0],) * 4
    if len(v) == 2:
        return v[0], v[1], v[0], v[1]
    if len(v) == 3:
        return v[0], v[1], v[2], v[1]
    return v[0], v[1], v[2], v[3]


# -- style ----------------------------------------------------------------------------------

@dataclass
class Style:
    value_px: float
    value_weight: int
    value_lh: float              # `line-height: 1em` of the value's own font
    min_height: float            # `.text.value`: 2em, 0 when horizontal
    value_colour: QColor
    label_px: float
    label_weight: int
    label_lh: float              # the page's `line-height: 1.4285em`, a 20 px line box
    label_colour: QColor
    horizontal: bool
    label_gap: float             # a horizontal label's `margin-left`
    text_value: bool


def _value_size_token(size: str | None, horizontal: bool, text_value: bool) -> str:
    """Which `*ValueSize` variable wins: a text value's rule is declared after the horizontal
    one, so it wins when both apply."""
    prefix = size or ""
    if text_value:
        return f"{prefix}TextValueSize" if prefix else "textValueSize"
    if horizontal:
        return f"{prefix}HorizontalValueSize" if prefix else "horizontalValueSize"
    return f"{prefix}ValueSize" if prefix else "valueSize"


def resolve(size: str | None = None, colour_name: str | None = None, inverted: bool = False,
            horizontal: bool = False, text_value: bool = False) -> Style:
    """statistic.css's cascade for one class set, flattened."""
    T = TOKENS
    if size is not None and size not in SIZES:
        raise ValueError(f"unknown statistic size {size!r}")
    vpx = length(T[_value_size_token(size, horizontal, text_value)])
    if colour_name is not None:
        vcol = colour(T[colour_token(colour_name, inverted)])
    else:
        vcol = colour(T["invertedValueColor" if inverted else "valueColor"])
    lcol = colour(T["invertedLabelColor" if inverted else "labelColor"])
    em = length(T["emSize"])
    label_px = length(T["labelSize"], em)
    weight = _WEIGHTS[T["textValueFontWeight" if text_value else "valueFontWeight"]]
    return Style(
        value_px=vpx, value_weight=weight, value_lh=length(T["valueLineHeight"], vpx),
        min_height=(0.0 if horizontal else length(T["textValueMinHeight"], vpx))
        if text_value else 0.0,
        value_colour=vcol, label_px=label_px, label_weight=_WEIGHTS[T["labelFontWeight"]],
        label_lh=lu_round(float(T["lineHeight"][:-2]) * em), label_colour=lcol,
        horizontal=horizontal,
        label_gap=length(T["horizontalLabelDistance"], label_px) if horizontal else 0.0,
        text_value=text_value)


def resolve_margin(first: bool = True, last: bool = True, after_statistic: bool = False,
                   floated: str | None = None, in_group: bool = False,
                   count: str | None = None) -> tuple[float, float, float, float]:
    """A statistic's `margin` (top, right, bottom, left), by its place among its siblings.

    `.ui.statistic` `1em 0`; after another statistic `0 0 0 1.5em`; the first child has no top
    margin and the last no bottom one; a floated one has its own margin (the last child still has
    no bottom margin); inside `ui statistics` the elements have `0 1.5em 1em`, or `0 0 1em` in a
    counted group."""
    T = TOKENS
    if in_group:
        return margin_box(T["itemMargin"] if count else T["elementMargin"])
    if floated:
        m = list(margin_box(T["leftFloatedMargin" if floated == "left" else "rightFloatedMargin"]))
    elif after_statistic:
        m = [0.0, 0.0, 0.0, length(T["horizontalSpacing"])]
    else:
        m = list(margin_box(T["margin"]))
    if first:
        m[0] = 0.0
    if last:
        m[2] = 0.0
    return tuple(m)


# -- the value's content ----------------------------------------------------------------------

@dataclass
class Value:
    """A `.value`: ``lines`` of text (a `<br>` ends a line); an ``icon`` (a Fomantic icon name)
    or an ``image`` (a ``QImage``) stands before the first line's text."""
    lines: tuple[str, ...]
    icon: str | None = None
    image: QImage | None = None

    def __post_init__(self):
        if self.icon is not None and self.icon not in _icon.PHOSPHOR:
            raise ValueError(f"no Phosphor glyph mapped for icon {self.icon!r}")
        if self.icon is not None and self.image is not None:
            raise ValueError("a value has an icon or an image, not both")


def icon_metrics(font_px: float) -> tuple[int, int]:
    """(ascent, descent) of the icons font at ``font_px``, in whole px."""
    return _round(FA_ASCENT * font_px), _round(FA_DESCENT * font_px)


def icon_baseline(font_px: float) -> int:
    """The baseline of an icon's own `line-height: 1` line, from its top."""
    a, d = icon_metrics(font_px)
    return math.floor((font_px - (a + d)) / 2) + a


def text_baseline(font_px: float, line_height: float, weight: int) -> int:
    a, d = inline_box(font_px, weight)
    return math.floor((line_height - (a + d)) / 2) + a


@dataclass
class Run:
    """One piece of text: its left edge, baseline and text (already upper-cased)."""
    text: str
    x: float
    baseline: float


@dataclass
class Layout:
    """A statistic's boxes, in CSS px from its border box's top-left."""
    width: float
    height: float
    value: QRectF
    label: QRectF
    value_runs: list[Run] = field(default_factory=list)
    label_run: Run | None = None
    icon: QRectF | None = None
    image: QRectF | None = None


def _icon_width(name: str, style: Style) -> float:
    """`i.icon { width: auto }` is the glyph's advance, rounded to whole px (a hinted advance);
    a horizontal statistic's `width: 1.18em` replaces it."""
    if style.horizontal:
        return lu_floor(_icon.width_em() * style.value_px)
    return float(_round(_icon.ADVANCE_EM[name] * style.value_px))


def _image_size(image: QImage) -> tuple[int, int]:
    """`.value img { max-height: 3rem }`, width following the aspect ratio."""
    cap = length(TOKENS["imageHeight"])
    h = image.height()
    if h <= cap:
        return image.width(), h
    return round(image.width() * cap / h), int(cap)


def _lead_width(style: Style, value: Value, i: int) -> float:
    """The icon or image standing before the first line's text."""
    if i != 0:
        return 0.0
    if value.icon is not None:
        return _icon_width(value.icon, style)
    if value.image is not None:
        return float(_image_size(value.image)[0])
    return 0.0


def layout(style: Style, value: Value, label: str, label_first: bool = False,
           min_width: float = 0.0) -> Layout:
    """One statistic's boxes."""
    vpx, lh = style.value_px, style.value_lh
    b_text = text_baseline(vpx, lh, style.value_weight)
    lines = []      # (lead width, text width, ascent over the baseline, descent under it)
    for i, line in enumerate(value.lines):
        lead = _lead_width(style, value, i)
        tw = lu_round(text_width(line.upper(), vpx, style.value_weight)) if line else 0.0
        above, below = float(b_text), lh - b_text
        if i == 0 and value.icon is not None:
            b_icon = icon_baseline(vpx)
            above, below = max(above, b_icon), max(below, vpx - b_icon)
        elif i == 0 and value.image is not None:
            above = max(above, float(_image_size(value.image)[1]))
        lines.append((lead, tw, above, below))
    line_h = [a + b for _, _, a, b in lines]
    value_h = max(sum(line_h), style.min_height)
    content_w = max(lead + tw for lead, tw, _, _ in lines)
    lab_w = lu_round(text_width(label.upper(), style.label_px, style.label_weight))
    if style.horizontal:
        width = content_w + style.label_gap + lab_w
        height = max(value_h, style.label_lh)
        value_rect = QRectF(0.0, lu_floor((height - value_h) / 2), content_w, value_h)
        label_rect = QRectF(content_w + style.label_gap, lu_floor((height - style.label_lh) / 2),
                            lab_w, style.label_lh)
        block_w = content_w
    else:
        width = max(content_w, lab_w, min_width)
        height = value_h + style.label_lh
        value_rect = QRectF(0.0, style.label_lh if label_first else 0.0, width, value_h)
        label_rect = QRectF(0.0, 0.0 if label_first else value_h, width, style.label_lh)
        block_w = width
    lay = Layout(width, height, value_rect, label_rect)
    lay.label_run = Run(label.upper(), label_rect.x() + lu_floor((label_rect.width() - lab_w) / 2),
                        label_rect.y() + text_baseline(style.label_px, style.label_lh,
                                                       style.label_weight))
    top = value_rect.y()
    for i, ((lead, tw, above, _), h) in enumerate(zip(lines, line_h, strict=True)):
        x0 = value_rect.x() + lu_floor((block_w - (lead + tw)) / 2)
        base = top + above
        if i == 0 and value.icon is not None:
            lay.icon = QRectF(x0, base - icon_baseline(vpx), lead, vpx)
        elif i == 0 and value.image is not None:
            iw, ih = _image_size(value.image)
            lay.image = QRectF(x0, base - ih, iw, ih)
        lay.value_runs.append(Run(value.lines[i].upper(), x0 + lead, base))
        top += h
    return lay


# -- groups -----------------------------------------------------------------------------------

@dataclass
class GroupLayout:
    """A `ui statistics` group's boxes, in CSS px from the left edge of its containing block's
    content box (where the first item's margin box starts) and the top of the group."""
    box: QRectF                          # the group's border box (its negative margins reach out)
    items: list[QRectF]                  # every statistic's border box
    margin: tuple[float, float, float, float]    # the group's margin
    item_margin: tuple[float, float, float, float]


def group_layout(item_sizes: list[tuple[float, float]], available_width: float,
                 count: str | None = None) -> GroupLayout:
    """Lay out statistics (each given as its shrink-to-fit width and height) in a flex row
    that wraps: items `0 1.5em 1em` apart (`0 0 1em` and a `min-width` percentage of the group
    when counted), the group's own margin `1em -1.5em -1em` (`0 0 -1em` counted; no top margin
    as the first child)."""
    T = TOKENS
    gm = margin_box(T["itemGroupMargin"] if count else T["groupMargin"])
    gm = (0.0, gm[1], gm[2], gm[3])                       # `:first-child`: no top margin
    im = resolve_margin(in_group=True, count=count)
    group_w = available_width - gm[1] - gm[3]
    min_w = min_width(group_w, count)
    x = y = line_h = 0.0
    rects = []
    for w, h in item_sizes:
        w = max(w, min_w)
        outer = w + im[1] + im[3]
        if x > 0 and x + outer > group_w + 1e-6:
            x, y, line_h = 0.0, y + line_h, 0.0
        rects.append(QRectF(gm[3] + x + im[3], y + im[0], w, h))
        x += outer
        line_h = max(line_h, h + im[0] + im[2])
    return GroupLayout(QRectF(gm[3], 0.0, group_w, y + line_h), rects, gm, im)


def min_width(group_width: float, count: str | None) -> float:
    """A counted group's item `min-width`, a percentage of the group's width."""
    if not count:
        return 0.0
    return lu_floor(group_width * float(COUNT_MIN_WIDTH[count].removesuffix("%")) / 100.0)


# -- widgets ----------------------------------------------------------------------------------

class Statistic(BoxWidget):
    """`.ui.statistic`: ``value`` (a string, or a ``Value``) over (or, ``label_first``, under)
    ``label``.

    ``floated`` ("left" / "right") floats it to that side of ``available_width`` (the widget is
    that wide and the box moves inside it); ``background`` is an inline background of the
    element."""

    def __init__(self, value: str | Value = "", label: str = "", size: str | None = None,
                 colour_name: str | None = None, inverted: bool = False,
                 horizontal: bool = False, text_value: bool = False, label_first: bool = False,
                 floated: str | None = None, available_width: float = 488.0,
                 background: QColor | None = None, min_width: float = 0.0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        if floated not in (None, "left", "right"):
            raise ValueError(f"unknown float {floated!r}")
        self.value = Value((value,)) if isinstance(value, str) else value
        self._label, self.label_first, self.floated = label, label_first, floated
        self.available_width, self.background = available_width, background
        self.min_width = min_width
        self.variant = dict(size=size, colour_name=colour_name, inverted=inverted,
                            horizontal=horizontal, text_value=text_value)
        resolve(**self.variant)  # validate early
        self.margin = resolve_margin(floated=floated)
        lay = self.layout_now()
        left = 0.0
        if floated == "right":
            left = available_width - self.margin[1] - lay.width
        self.margins = (0.0, 0.0, 0.0, left)
        self.resize(round(left + lay.width), round(lay.height))

    def label(self) -> str:
        return self._label

    def state(self) -> str:
        return "default"

    def style_now(self) -> Style:
        return resolve(**self.variant)

    def layout_now(self) -> Layout:
        return layout(self.style_now(), self.value, self._label, self.label_first,
                      self.min_width)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width(), self.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        paint_statistic(p, self.style_now(), self.layout_now(), self.value,
                        QPointF(self.margins[3], 0.0), self.background)
        p.end()


def paint_statistic(p: QPainter, s: Style, lay: Layout, value: Value, origin: QPointF,
                    background: QColor | None = None) -> None:
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.save()
    p.translate(origin)
    if background is not None:
        p.fillRect(QRectF(0.0, 0.0, lay.width, lay.height), background)
    p.setFont(font(s.value_px, s.value_weight))
    p.setPen(s.value_colour)
    for run in lay.value_runs:
        draw_text(p, QPointF(run.x, run.baseline), run.text)
    if lay.icon is not None:
        size = max(round(s.value_px), 1)
        img = _icon.render(value.icon, size, s.value_colour)
        p.drawImage(QPointF(lay.icon.center().x() - size / 2, lay.icon.y()), img)
    if lay.image is not None:
        p.drawImage(lay.image.topLeft(), value.image)
    p.setFont(font(s.label_px, s.label_weight))
    p.setPen(s.label_colour)
    run = lay.label_run
    draw_text(p, QPointF(run.x, run.baseline), run.text)
    p.restore()


class Statistics(QWidget):
    """`.ui.statistics`: statistics in a row that wraps. ``items`` are ``(value, label)`` pairs;
    ``count`` ("three" ...) is the `ui three statistics` form. The widget is as large as its
    items and starts at the first item; ``box_dict`` is the group's own box, which reaches 1.5em
    beyond them on each side."""

    def __init__(self, items: list[tuple[str | Value, str]], count: str | None = None,
                 size: str | None = None, available_width: float = 440.0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        if count is not None and count not in COUNTS:
            raise ValueError(f"unknown statistics count {count!r}")
        self.count, self.size_name = count, size
        gm = margin_box(TOKENS["itemGroupMargin"] if count else TOKENS["groupMargin"])
        mw = min_width(available_width - gm[1] - gm[3], count)
        self.statistics = [Statistic(v, lab, size=size, min_width=mw, parent=self)
                           for v, lab in items]
        self._layout = group_layout([(c.layout_now().width, c.layout_now().height)
                                     for c in self.statistics], available_width, count)
        for c, r in zip(self.statistics, self._layout.items, strict=True):
            c.move(round(r.x()), round(r.y()))
        self.resize(max((c.x() + c.width() for c in self.statistics), default=0),
                    max((c.y() + c.height() for c in self.statistics), default=0))

    def layout_now(self) -> GroupLayout:
        return self._layout

    def box_dict(self) -> dict:
        b = self._layout.box
        return {"x": b.x(), "y": b.y(), "width": b.width(), "height": b.height()}
