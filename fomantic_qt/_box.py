# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Painting a CSS box: outer shadows, background, borders, radius; plus the
Lato font helpers the components share.

A component widget may be larger than its CSS border box (its margin box,
so a pointing label can paint its arrow or a segment its outer shadow):
``BoxWidget.box_rect()`` is the border box inside the widget.
"""

from __future__ import annotations

import functools
import html
import math
import types
from collections import OrderedDict
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QPainter,
                           QPainterPath, QPolygonF, QRegion, QTextLayout)
from PySide6.QtWidgets import QLayout, QSizePolicy, QWidget

from fomantic_qt._painting import event_now, open_painter
from fomantic_qt import _synth_bold
from fomantic_qt._css import css_colour, fmt_px
from fomantic_qt.config import families, root_px, state_key, text_font


@dataclass
class Shadow:
    """One CSS box-shadow."""
    x: float
    y: float
    blur: float
    spread: float
    colour: QColor
    inset: bool = False

    def css(self) -> str:
        return (f"{'inset ' if self.inset else ''}{self.x:g}px {self.y:g}px "
                f"{self.blur:g}px {self.spread:g}px {css_colour(self.colour)}")


@dataclass
class Box:
    """Declared box values in CSS terms (lengths in px)."""
    background: QColor
    color: QColor
    padding: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # t r b l
    border_width: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    border_color: QColor = field(default_factory=lambda: QColor(0, 0, 0, 0))
    radius: float | tuple[float, float, float, float] = 0.0  # all, or tl tr br bl
    shadows: list[Shadow] = field(default_factory=list)
    opacity: float = 1.0
    font_px: float = field(default_factory=lambda: root_px())
    font_weight: int = 400
    # Per-side colours (t r b l) when the sides differ; None: border_color.
    side_colors: tuple[QColor, QColor, QColor, QColor] | None = None

    @property
    def border_colors(self) -> tuple[QColor, QColor, QColor, QColor]:
        return self.side_colors or (self.border_color,) * 4

    def css(self) -> dict[str, str]:
        """The tier 2 style dict (harness.compare.compare_static keys)."""
        t, r, b, left = self.padding
        return {
            "backgroundColor": css_colour(self.background), "color": css_colour(self.color),
            "boxShadow": ", ".join(s.css() for s in self.shadows) or "none",
            "borderTopLeftRadius": fmt_px(radii(self.radius)[0]),
            "paddingTop": fmt_px(t), "paddingRight": fmt_px(r),
            "paddingBottom": fmt_px(b), "paddingLeft": fmt_px(left),
            "fontSize": fmt_px(self.font_px), "fontWeight": str(self.font_weight),
            "opacity": f"{self.opacity:g}",
        }

    def part_css(self) -> dict[str, str]:
        """Every property the harness compares exactly on a part
        (``harness.compare.PART_DECLARED``) that this box paints."""
        r = radii(self.radius)
        return {**self.css(), **self.border_css(), "backgroundImage": "none",
                "borderTopLeftRadius": fmt_px(r[0]), "borderTopRightRadius": fmt_px(r[1])}

    def border_css(self) -> dict[str, str]:
        out = {}
        for side, w, c in zip(("Top", "Right", "Bottom", "Left"), self.border_width,
                              self.border_colors):
            out[f"border{side}Width"] = fmt_px(w)
            out[f"border{side}Color"] = css_colour(c)
        return out


# -- remembered measurements ---------------------------------------------------------------------
#
# A layout asks the same widget for its size many times in one pass, and measuring a text costs far
# more than looking its width up. What is remembered is a function of values only (the text, the
# font's families, size and weight), never of a widget, so nothing has to be told when a widget
# changes: another text is another key. Two things outside the arguments count: the fonts Qt
# has (``fontDatabaseChanged`` empties the memos) and, for a fractional size, which is kept in
# points, the screen's logical DPI (part of the key).

class Memo:
    """A bounded map from a key to a value that was computed for it, least recently used out
    first. Every memo is emptied when the application's fonts change."""

    _all: list["Memo"] = []
    _hooked = False

    def __init__(self, size: int):
        self._size = size
        self._values: OrderedDict = OrderedDict()
        Memo._all.append(self)

    def get(self, key, make):
        """The value of ``key``: the remembered one, else ``make()``."""
        values = self._values
        if key in values:
            values.move_to_end(key)
            return values[key]
        if not Memo._hooked:
            app = QGuiApplication.instance()
            if app is None:             # no font database yet: an answer now may not hold later
                return make()
            app.fontDatabaseChanged.connect(Memo.clear_all)
            Memo._hooked = True
        value = make()
        values[key] = value
        if len(values) > self._size:
            values.popitem(last=False)
        return value

    def __len__(self) -> int:
        return len(self._values)

    @staticmethod
    def clear_all() -> None:
        for memo in Memo._all:
            memo._values.clear()


def _logical_dpi() -> float:
    screen = QGuiApplication.primaryScreen()
    return screen.logicalDotsPerInchY() if screen is not None else 0.0


def font_key(px_size: float, weight: int) -> tuple:
    """What a measurement in ``font(px_size, weight)`` depends on besides the text."""
    dpi = 0.0 if float(px_size).is_integer() else _logical_dpi()
    return (*families(), px_size, weight, dpi)


_styles = Memo(256)


def shared_style(resolve, tables, *args, **kwargs):
    """What a component's ``resolve(*args, **kwargs)`` returns, remembered while the token
    ``tables`` it reads and the configuration are the same.

    For questions about the geometry, which a layout asks many times in one pass: they read
    lengths and fonts, and must not parse the colours each time. The object is shared, so it is
    read only; painting and transitions call ``resolve`` and get their own."""
    key = (resolve, args, tuple(kwargs.items()), state_key(),
           *(tuple(table.values()) for table in tables))
    return _styles.get(key, lambda: resolve(*args, **kwargs))


def lengths_of(widget, cls, resolve, tables, *args, **kwargs):
    """The style of ``widget``, a ``cls``, to read lengths and fonts from: the shared one, unless a
    subclass has a ``style_now()`` of its own, which then decides here too."""
    if type(widget).style_now is not cls.style_now:
        return widget.style_now()
    return shared_style(resolve, tables, *args, **kwargs)


_fonts = Memo(256)
_widths = Memo(4096)
_metrics = Memo(256)
_rises = Memo(4096)
_advances = Memo(1024)


def font(px_size: float, weight: int, hinting: bool = False) -> QFont:
    """The text family (Lato unless configured) at a CSS pixel size.

    Painting uses unhinted outlines (closest to Chromium's rasterisation);
    layout uses full hinting, whose integer advances match headless
    Chromium's text layout (docs/spike-report.md).
    """
    return QFont(_fonts.get((font_key(px_size, weight), hinting),       # a copy: the caller's own
                            lambda: _make_font(px_size, weight, hinting)))


def _make_font(px_size: float, weight: int, hinting: bool) -> QFont:
    f = text_font()
    if float(px_size).is_integer():
        f.setPixelSize(round(px_size))
    else:  # fractional px: points at the harness's fixed 96 DPI
        f.setPointSizeF(px_size * 72.0 / 96.0)
    f.setWeight(QFont.Weight(weight))
    f.setHintingPreference(QFont.HintingPreference.PreferFullHinting if hinting
                           else QFont.HintingPreference.PreferNoHinting)
    return f


def font_px(f: QFont) -> float:
    """The CSS pixel size a ``font()`` was made for (fractional sizes are kept as points at
    the harness's fixed 96 DPI)."""
    return float(f.pixelSize()) if f.pixelSize() > 0 else f.pointSizeF() * 96.0 / 72.0


# Qt's font engines round a fractional size to whole pixels (measured with QFontInfo and by the
# ink drawn: 5.6 px paints exactly what 6 px paints, 10.5 px what 11 px paints, whatever the
# hinting preference or style strategy), while Chromium draws the fractional size. Text at
# such a size is therefore drawn at this whole size and scaled down by the painter: the
# outlines, kerning and advances are the font's, at the exact size.
EXACT_TEXT_PX = 1000


def draw_text(p: QPainter, pos: QPointF, text: str) -> None:
    """``p.drawText(pos, text)`` with the painter's current ``font()``, at its exact CSS size:
    a whole pixel size is drawn by Qt as it is; a fractional one is drawn at EXACT_TEXT_PX and
    scaled to size (Qt would round it). A bold text with a glyph from a face that has no Bold is
    painted by ``fomantic_qt._synth_bold``, whatever the size."""
    f = p.font()
    px = font_px(f)
    bold = _synth_bold.layout(_hinted(f), text)
    if bold is not None:
        bold.paint(p, pos, px)
        return
    if float(px).is_integer():
        p.drawText(pos, text)
        return
    big = QFont(f)
    big.setPixelSize(EXACT_TEXT_PX)
    p.save()
    p.translate(pos)
    p.scale(px / EXACT_TEXT_PX, px / EXACT_TEXT_PX)
    p.setFont(big)
    p.drawText(QPointF(0.0, 0.0), text)
    p.restore()


def _fallback_rise(f: QFont, text: str) -> float:
    """How far Qt's ``AlignVCenter`` puts one line of ``text`` below the baseline of a line in ``f``
    alone: it centres the line, and a glyph of a fallback font with a larger ascent makes that
    higher. 0 when all glyphs are the font's own."""
    def measure() -> float:
        layout = QTextLayout(text, f)
        layout.beginLayout()
        line = layout.createLine()
        layout.endLayout()
        own = QFontMetricsF(f)
        return ((line.ascent() - line.descent()) - (own.ascent() - own.descent())) / 2
    key = (text, tuple(f.families()), f.pixelSize(), f.pointSizeF(), int(f.weight()),
           f.hintingPreference(), _logical_dpi())
    return _rises.get(key, measure)


def draw_aligned(p: QPainter, rect: QRectF, flags, text: str) -> None:
    """``p.drawText(rect, flags, text)`` with ``flags`` that centre vertically, not clipped to ``rect``.
    One line of text is on the baseline of the painter's font, as in the browser, also with a glyph
    of a fallback font."""
    rise = _fallback_rise(p.font(), text) if text and "\n" not in text else 0.0
    p.drawText(rect.translated(0.0, -rise) if rise else rect, flags | Qt.TextFlag.TextDontClip, text)


def draw_centred(p: QPainter, rect: QRectF, text: str, base: float | None = None) -> None:
    """``p.drawText(rect, AlignCenter, text)``, with a synthesised bold as ``draw_text`` paints
    it (on the baseline of a line box as tall as ``rect``).

    The text is not clipped to ``rect``. A browser does not clip the text of a line box either:
    ``rect`` is one em tall (``line-height: 1em``), and a font whose ascent and descent are
    larger than that (Lato is 1.2 em) has glyphs that pass the box. A clip cut the tails of
    ``g``, ``p`` and ``y`` at a larger root em (issue #35).

    ``base`` is the y of the baseline, for a line box that does not start on a whole pixel: Qt centres
    the height of the font, Chromium places the baseline (``baseline``), and there the two can round to
    different pixels."""
    f = p.font()
    bold = _synth_bold.layout(_hinted(f), text)
    if bold is None:
        if base is None:
            draw_aligned(p, rect, Qt.AlignmentFlag.AlignCenter, text)
        else:
            width = _advances.get((text, f.key(), _logical_dpi() if f.pixelSize() <= 0 else 0.0),
                                  lambda: QFontMetricsF(f).horizontalAdvance(text))
            p.drawText(QPointF(rect.center().x() - width / 2, base), text)
        return
    px = font_px(f)
    x = rect.center().x() - font_text_width(_hinted(f), text) / 2
    if base is None:
        base = baseline(rect.y(), rect.height(), px, int(f.weight()))
    bold.paint(p, QPointF(x, base), px)


def _hinted(f: QFont) -> QFont:
    """``f`` as layout measures it."""
    g = QFont(f)
    g.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    return g


def font_text_width(f: QFont, text: str) -> float:
    """The width of ``text`` in a font made with full hinting, as Chromium lays it out."""
    return QFontMetricsF(f).horizontalAdvance(text) - _synth_bold.excess(f, text)


def text_width(text: str, px_size: float, weight: int) -> float:
    """The width of ``text`` on one line, as Chromium lays it out (remembered)."""
    return _widths.get((text, font_key(px_size, weight)),
                       lambda: font_text_width(font(px_size, weight, hinting=True), text))


def _ascent_descent(px_size: float, weight: int) -> tuple[int, int]:
    m = QFontMetricsF(font(px_size, weight))
    return round(m.ascent()), round(m.descent())


def baseline(top: float, line_height: float, px_size: float, weight: int) -> float:
    """Baseline y of a line box, placed the way Chromium places it.

    Chromium rounds the font's ascent and descent to whole pixels and floors
    the (usually negative) half-leading; Qt's AlignVCenter centres the
    fractional font height instead, which lands text up to 1 px off
    (measured on labels at 9-24 px).
    """
    a, d = _metrics.get(font_key(px_size, weight), lambda: _ascent_descent(px_size, weight))
    return top + math.floor((line_height - (a + d)) / 2) + a


Radius = float | tuple[float, float, float, float]  # all, or tl tr br bl


def radii(radius: Radius) -> tuple[float, float, float, float]:
    return tuple(radius) if isinstance(radius, tuple) else (radius,) * 4


def plain_part(style: dict[str, str]) -> dict[str, str]:
    """``style`` plus the CSS initial value of every compared part property
    the part does not paint (no background image, no border, no radius, no
    shadow, full opacity; an unset border colour is the text colour).

    For a part Qt draws as text or a bare rect: it reports what it actually
    paints, which for these properties is nothing. ``color`` must be given.
    """
    out = {"backgroundColor": "rgba(0, 0, 0, 0)", "backgroundImage": "none",
           "borderTopWidth": "0px", "borderTopLeftRadius": "0px",
           "borderTopRightRadius": "0px", "boxShadow": "none", "opacity": "1", **style}
    out.setdefault("borderTopColor", out["color"])
    return out


def plain_tooltip(text: str) -> str:
    """``text`` as a tooltip that shows it literally. Qt renders a tooltip as rich text when the
    string looks like markup (``mightBeRichText``), which would load an ``<img>`` and swallow
    tags, so it is made explicit rich text with every ``&``, ``<`` and ``>`` escaped (what
    ``Qt::convertFromPlainText`` does, which PySide6 does not expose); spaces and line breaks are
    kept. Empty stays empty (no tooltip)."""
    if not text:
        return ""
    body = html.escape(text, quote=False).replace("\r\n", "\n").replace("\n", "<br>")
    return f'<p style="white-space: pre-wrap">{body}</p>'


def rounded(rect: QRectF, radius: Radius) -> QPainterPath:
    """A rect with CSS border radii (one value, or top-left, top-right,
    bottom-right, bottom-left)."""
    tl, tr, br, bl = radii(radius)
    path = QPainterPath()
    if tl == tr == br == bl:
        if tl > 0:
            path.addRoundedRect(rect, tl, tl)
        else:
            path.addRect(rect)
        return path
    x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
    path.moveTo(x0 + tl, y0)
    path.lineTo(x1 - tr, y0)
    if tr:
        path.arcTo(QRectF(x1 - 2 * tr, y0, 2 * tr, 2 * tr), 90, -90)
    path.lineTo(x1, y1 - br)
    if br:
        path.arcTo(QRectF(x1 - 2 * br, y1 - 2 * br, 2 * br, 2 * br), 0, -90)
    path.lineTo(x0 + bl, y1)
    if bl:
        path.arcTo(QRectF(x0, y1 - 2 * bl, 2 * bl, 2 * bl), 270, -90)
    path.lineTo(x0, y0 + tl)
    if tl:
        path.arcTo(QRectF(x0, y0, 2 * tl, 2 * tl), 180, -90)
    path.closeSubpath()
    return path


def _side_region(rect: QRectF, widths, side: int, radius: Radius = 0.0) -> QPainterPath:
    """The region CSS gives one border side: the corners are split along the line from the
    outer corner through the inner (padding-box) corner.

    A rounded corner carries that line on to the centre of its arc (``min(radius, half the
    box)`` from both outer edges), because the border there is a curve the split has to
    reach. Stopping at the inner corner leaves only a thin strip around the middle of each
    side, which a circle (`border-radius: 500rem`) paints as four fragments instead of the
    four 90 degree sectors Chromium draws. A square corner is unchanged.
    """
    t, r, b, left = widths
    o = (rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft())
    i = (QPointF(rect.left() + left, rect.top() + t), QPointF(rect.right() - r, rect.top() + t),
         QPointF(rect.right() - r, rect.bottom() - b), QPointF(rect.left() + left,
                                                               rect.bottom() - b))
    half = min(rect.width(), rect.height()) / 2
    corner_radii = radii(radius)

    def reach(j: int) -> QPointF:
        d = i[j] - o[j]
        m = max(abs(d.x()), abs(d.y()))
        k = max(1.0, min(corner_radii[j], half) / m) if m > 0 else 1.0
        return o[j] + d * k

    a, c = side, (side + 1) % 4  # top: corners 0-1, right: 1-2, bottom: 2-3, left: 3-0
    path = QPainterPath()
    path.addPolygon(QPolygonF([o[a], o[c], reach(c), reach(a)]))
    path.closeSubpath()
    return path


class Exposed:
    """The part of a widget that one paint event asks for.

    A child widget with a transparent background that repaints (a progress bar's sheen, a turning
    ring) makes Qt repaint every widget under it, in the child's rectangle only. The painter clips
    the ink to that part by itself, but the work of laying out text and filling paths outside it is
    still done, so a paintEvent asks here first what it can leave out. Leaving a piece out must
    never change a pixel: ask with the bounds of everything the piece paints."""

    def __init__(self, region: QRegion):
        self.region = region
        self.bounds = QRectF(region.boundingRect())

    def meets(self, rect: QRectF, grow: float = 1.0) -> bool:
        """Whether ink in ``rect``, let out by ``grow`` px (anti-aliased edges, a glyph that
        leaves its line box), can be in the exposed part."""
        return self.region.intersects(rect.adjusted(-grow, -grow, grow, grow).toAlignedRect())

    def within(self, rect: QRectF) -> bool:
        """Whether the exposed part lies inside ``rect``, with a pixel to spare on each side."""
        return rect.contains(self.bounds.adjusted(-1.0, -1.0, 1.0, 1.0))

    def meets_text(self, x: float, baseline: float, text: str, px_size: float,
                   weight: int) -> bool:
        """Whether a text that ``draw_text`` paints at (``x``, ``baseline``) can have ink in the
        exposed part. An em is to spare on each side of its line box, for a glyph's overhang."""
        top, bottom = baseline - 2.2 * px_size, baseline + 1.4 * px_size
        if bottom < self.bounds.top() - 1.0 or top > self.bounds.bottom() + 1.0:
            return False                # (the cheap answer, for most of the texts)
        width = text_width(text, px_size, weight)
        return self.meets(QRectF(x - px_size, top, width + 2 * px_size, bottom - top))


class _Whole(Exposed):
    """Everything shows: for a helper that paints outside a ``paintEvent``."""

    def __init__(self):
        super().__init__(QRegion())

    def meets(self, rect: QRectF, grow: float = 1.0) -> bool:
        return True

    def within(self, rect: QRectF) -> bool:
        return False

    def meets_text(self, *args) -> bool:
        return True


def exposed_now() -> Exposed:
    """The part that the running ``paintEvent`` was asked for, for a painting helper that does not
    get the event. Its coordinates are the widget's own, whatever the painter's transform is."""
    event = event_now()
    return _Whole() if event is None else Exposed(event.region())


def inner_radii(radius: Radius, widths) -> tuple[float, float, float, float]:
    """The radii of the padding box: each corner's, less the wider of the two borders that meet
    there. (CSS has an ellipse where the two differ.)"""
    t, r, b, left = widths
    return tuple(max(x - max(pair), 0.0) for x, pair in
                 zip(radii(radius), ((t, left), (t, r), (b, r), (b, left)), strict=True))


def flat_rect(rect: QRectF, radius: Radius, border: float) -> QRectF:
    """The part of a border box where nothing but its flat background shows: clear of the rounded
    corners and of the borders."""
    k = max(*radii(radius), border)
    return rect.adjusted(k, k, -k, -k)


def paint_box(p: QPainter, rect: QRectF, box: Box, background: QColor | None = None,
              border: QColor | None = None, exposed: Exposed | None = None) -> None:
    """Outer shadows, background, then borders of one border box.

    ``background`` / ``border`` override the declared colours (a transition
    in flight; ``border`` replaces every non-transparent side). With ``exposed``, a repaint of a
    part inside the box fills the background there and builds no path.
    """
    if exposed is not None:
        flat = flat_rect(rect, box.radius, max(box.border_width))
        if exposed.within(flat):
            fill = background if background is not None else box.background
            if fill.alpha():
                p.fillRect(flat, fill)
            return
    outer = rounded(rect, box.radius)
    for sh in reversed(box.shadows):  # CSS paints the first shadow on top
        if not sh.inset:
            _paint_outer_shadow(p, rect, box.radius, sh)
    p.fillPath(outer, background if background is not None else box.background)
    t, r, b, left = box.border_width
    if not any(w > 0 for w in box.border_width):
        return
    inner_rect = rect.adjusted(left, t, -r, -b)
    inner = rounded(inner_rect, inner_radii(box.radius, box.border_width))
    ring = outer.subtracted(inner)
    colours = [c if (border is None or c.alpha() == 0) else border for c in box.border_colors]
    if all(c.rgba() == colours[0].rgba() for c in colours):
        p.fillPath(ring, colours[0])
        return
    # One fill per colour: the sides sharing a colour are merged first, so that no seam of
    # half-covered pixels runs along the split between two of them.
    groups: dict[int, tuple[QColor, QPainterPath]] = {}
    for side, (c, w) in enumerate(zip(colours, box.border_width)):
        if w > 0 and c.alpha() > 0:
            region = _side_region(rect, box.border_width, side, box.radius)
            known = groups.get(c.rgba())
            groups[c.rgba()] = (c, region if known is None else known[1].united(region))
    for c, region in groups.values():
        p.fillPath(ring.intersected(region), c)


# The outer shadows that were painted, the last used last. A transition mixes a shadow for each
# frame, and the size of the box is in the key, so the number of keys has no end: the images have a
# limit in bytes. Bytes and not a number of images, because one image can be 20 MB: a window with
# all its pages keeps 9 MB at 760 x 710 and 37 MB at 2560 x 1440, in two images. A window that is
# larger still must not lose those two, so the limit is never below three of the largest image.
_SHADOW_CACHE_BYTES = 32 * 1024 * 1024
_SHADOW_CACHE: OrderedDict[tuple, tuple[QImage, int]] = OrderedDict()


def shadow_pad(sh: Shadow) -> int:
    """How far from its box an outer shadow can paint, in whole px."""
    return int(math.ceil(3 * sh.blur / 2.0 + abs(sh.x) + abs(sh.y) + max(sh.spread, 0))) + 1


def _paint_outer_shadow(p: QPainter, rect: QRectF, radius: float, sh: Shadow) -> None:
    """Paint the outer shadow of ``rect`` from parts of the small image: no image of the full box
    is made, so a new size of the box costs no new image. The pixels are those of ``outer_shadow``
    drawn whole (tests/test_outer_shadow.py compares them)."""
    w, h = round(rect.width()), round(rect.height())
    if w < 0 or h < 0:
        return
    small, pad, _size = _small_shadow(w, h, radius, sh)
    if not w or not h:      # Nothing covers the seams of the parts: at 1.25 and 1.5 they show.
        small, pad = outer_shadow(w, h, radius, sh)
    p.save()
    clip = QPainterPath()
    clip.addRect(QRectF(rect.x() - pad, rect.y() - pad, w + 2 * pad, h + 2 * pad))
    p.setClipPath(clip.subtracted(rounded(rect, radius)))  # never under the box
    x0, y0 = round(rect.x()) - pad, round(rect.y()) - pad
    edge = pad + outer_extent(radius, sh)
    for from_y, to_y in _spans(small.height(), h + 2 * pad, edge):
        for from_x, to_x in _spans(small.width(), w + 2 * pad, edge):
            p.drawImage(QRectF(x0 + to_x[0], y0 + to_y[0], to_x[1] - to_x[0], to_y[1] - to_y[0]),
                        small, QRectF(from_x[0], from_y[0], from_x[1] - from_x[0],
                                      from_y[1] - from_y[0]))
    p.restore()


def _spans(n: int, m: int, edge: int) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """How an image of n px is made m px: ((from start, from end), (to start, to end)) of each
    part. Where m > n, the px ``edge`` is repeated and all that is after it moves to the end."""
    if n == m:
        return [((0, n), (0, n))]
    after = n - edge - 1
    return [((0, edge), (0, edge)), ((edge, edge + 1), (edge, m - after)),
            ((n - after, n), (m - after, m))]


def _small_shadow(w: int, h: int, radius: Radius,
                  sh: Shadow) -> tuple[QImage, int, tuple[int, int]]:
    """The blurred image of a box of at most ``2 * outer_extent + 1`` px on each side, from which
    the shadow of a w x h box is made. Returns (image, pad, size of that box)."""
    pad, e = shadow_pad(sh), outer_extent(radius, sh)
    size = min(w, 2 * e + 1), min(h, 2 * e + 1)
    key = size + (radius, sh.css())
    small = _SHADOW_CACHE.pop(key, None) or (outer_shadow_full(*size, radius, sh), pad)
    _SHADOW_CACHE[key] = small          # the last used, as each size of the box needs it
    _trim_cache()
    return small[0], pad, size


def _trim_cache() -> None:
    # A sum for each new image: it costs far less than the blur.
    sizes = [i.sizeInBytes() for i, _ in _SHADOW_CACHE.values()]
    held, limit = sum(sizes), max(_SHADOW_CACHE_BYTES, 3 * max(sizes))
    while held > limit:
        held -= _SHADOW_CACHE.popitem(last=False)[1][0].sizeInBytes()


def outer_shadow(w: int, h: int, radius: Radius, sh: Shadow) -> tuple[QImage, int]:
    """An outer box-shadow of a w x h box, per CSS Backgrounds 3: the
    spread-grown, offset box shape, Gaussian-blurred with sigma = blur / 2.

    Returns (image, pad): the image's top-left is (-pad, -pad) from the box. A box of negative
    size (a widget that no layout has sized yet, less its margins) has a null image; a paintEvent
    asks for it, so this must not raise.

    Only a small box is blurred. Farther than ``outer_extent`` from the corners, the image is the
    same all along an edge. So where a box is longer than ``2 * outer_extent + 1`` px, its image is
    the one of a box of that length, with the middle column (or row) repeated. The pixels are those
    of ``outer_shadow_full`` (tests/test_outer_shadow.py compares them).

    The image has the full size of the box. Painting a box does not use it: it draws parts of the
    small image. This function is for code that needs the image itself.
    """
    if w < 0 or h < 0:
        return QImage(), shadow_pad(sh)
    key = (w, h, radius, sh.css())
    if key in _SHADOW_CACHE:
        _SHADOW_CACHE.move_to_end(key)
        return _SHADOW_CACHE[key]
    small, pad, size = _small_shadow(w, h, radius, sh)
    if size == (w, h):
        return small, pad
    img = _stretched(small, w + 2 * pad, h + 2 * pad, pad + outer_extent(radius, sh))
    _SHADOW_CACHE[key] = (img, pad)
    _trim_cache()
    return img, pad


def outer_extent(radius: Radius, sh: Shadow) -> int:
    """How far from a corner of the box, along its edges, the image of an outer shadow still
    depends on the corner: the reach of the blur, the rounded corner of the grown shape, its
    offset and spread, and two more px for the anti-aliased edge."""
    reach = math.ceil(3 * sh.blur / 2.0) + max(max(radii(radius)) + sh.spread, 0.0)
    return int(math.ceil(reach + abs(sh.x) + abs(sh.y) + abs(sh.spread))) + 2


def _stretched(small: QImage, W: int, H: int, edge: int) -> QImage:
    """``small`` made W x H: in a direction where it is smaller, the column (or row) ``edge`` is
    repeated and all that is after it moves to the end."""
    import numpy as np

    def spans(n: int, m: int) -> list[tuple[slice, slice]]:  # (from, to) of each part
        if n == m:
            return [(slice(0, n), slice(0, n))]
        after = n - edge - 1
        return [(slice(0, edge), slice(0, edge)), (slice(edge, edge + 1), slice(edge, m - after)),
                (slice(n - after, n), slice(m - after, m))]

    img = QImage(W, H, small.format())
    src = np.frombuffer(small.constBits(), dtype=np.uint32).reshape(small.height(), small.width())
    out = np.frombuffer(img.bits(), dtype=np.uint32).reshape(H, W)
    for from_y, to_y in spans(small.height(), H):
        for from_x, to_x in spans(small.width(), W):
            out[to_y, to_x] = src[from_y, from_x]
    return img


def outer_shadow_full(w: int, h: int, radius: Radius, sh: Shadow) -> QImage:
    """The image of ``outer_shadow`` with every pixel blurred: its cost grows with the area."""
    import numpy as np

    sigma = sh.blur / 2.0
    pad = shadow_pad(sh)
    W, H = w + 2 * pad, h + 2 * pad
    mask = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    mask.fill(QColor(0, 0, 0, 0))
    mp = open_painter(mask)
    mp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    shape = QRectF(pad + sh.x - sh.spread, pad + sh.y - sh.spread,
                   w + 2 * sh.spread, h + 2 * sh.spread)
    mp.fillPath(rounded(shape, tuple(max(r + sh.spread, 0.0) for r in radii(radius))),
                QColor(0, 0, 0, 255))
    mp.end()
    a = np.frombuffer(bytes(mask.constBits()), dtype=np.uint8).reshape(
        H, mask.bytesPerLine() // 4, 4)
    alpha = a[:, :W, 3].astype(np.float64) / 255.0
    if sigma > 0:
        k = int(math.ceil(3 * sigma))
        xs = np.arange(-k, k + 1)
        g = np.exp(-(xs ** 2) / (2 * sigma ** 2))
        g /= g.sum()
        alpha = np.pad(alpha, k, mode="constant")
        alpha = np.apply_along_axis(lambda v: np.convolve(v, g, mode="valid"), 1, alpha)
        alpha = np.apply_along_axis(lambda v: np.convolve(v, g, mode="valid"), 0, alpha)
    alpha = alpha * sh.colour.alphaF()
    bgra = np.empty((H, W, 4), dtype=np.uint8)  # premultiplied ARGB32, little endian
    bgra[..., 0] = np.round(sh.colour.blue() * alpha)
    bgra[..., 1] = np.round(sh.colour.green() * alpha)
    bgra[..., 2] = np.round(sh.colour.red() * alpha)
    bgra[..., 3] = np.round(255 * alpha)
    return QImage(bgra.tobytes(), W, H, 4 * W, QImage.Format.Format_ARGB32_Premultiplied).copy()


# -- inset shadows ----------------------------------------------------------------------------
#
# The blurred inset shadow of a box (a button's, a placeholder segment's) is an image the size of
# the padding box. Rendering it costs a Gaussian blur of every pixel (26 ms at 700 x 252, 196 ms at
# 1920 x 1000), and a window dragged through a hundred widths would pay it a hundred times. But a
# pixel more than the blur's reach from every corner sees only the nearest edge, so the image is
# the same all along that edge: one small render holds the four corners and a strip of each edge
# (``inset_shadow``), and a box of any larger size is made from it by copying. The pixels are those
# of ``inset_shadow_full`` (tests/test_inset_shadow.py compares them).

_INSET_CACHE_SIZE = 64      # full renders kept (they are only made for boxes smaller than a tile)
_INSET_BOX_CACHE_SIZE = 4   # assembled images kept (a repaint at the same size asks again)
_inset_full_cache: OrderedDict[tuple, QImage] = OrderedDict()
_inset_tiles: dict[tuple, tuple[object, int]] = {}
_inset_boxes: OrderedDict[tuple, QImage] = OrderedDict()


def _inset_key(radius: float, sh) -> tuple:
    """All that the picture depends on besides its size. The alpha as the render uses it:
    ``rgba()`` has 8 bits of it and a QColor 16, so CSS ``0.05`` and ``QColor(..., 13)``
    (0.051) have the same ``rgba()`` and pictures that differ by a level."""
    c = sh.colour
    return (radius, sh.x, sh.y, sh.blur, sh.spread, c.rgba(), c.alphaF())


def inset_shadow_full(w: int, h: int, radius: float, sh) -> QImage:
    """Blurred inset box-shadow, per CSS Backgrounds 3: the area outside the
    offset, spread-shrunk padding box, Gaussian-blurred with sigma = blur / 2.

    This is the whole render, every pixel blurred (``inset_shadow`` is the fast one). A box
    without an area has a null image, which ``drawImage`` ignores."""
    if w <= 0 or h <= 0:
        return QImage()
    key = (w, h) + _inset_key(radius, sh)
    if key in _inset_full_cache:
        _inset_full_cache.move_to_end(key)
        return _inset_full_cache[key]
    import numpy as np

    sigma = sh.blur / 2.0
    pad = int(math.ceil(3 * sigma + abs(sh.x) + abs(sh.y))) + 1
    W, H = w + 2 * pad, h + 2 * pad
    mask = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    mask.fill(QColor(255, 255, 255, 255))
    mp = open_painter(mask)
    mp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    mp.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    hole = QRectF(pad + sh.x + sh.spread, pad + sh.y + sh.spread,
                  w - 2 * sh.spread, h - 2 * sh.spread)
    r = max(radius - sh.spread, 0.0)
    path = QPainterPath()
    path.addRoundedRect(hole, r, r)
    mp.fillPath(path, QColor(0, 0, 0, 255))
    mp.end()
    a = np.frombuffer(bytes(mask.constBits()), dtype=np.uint8).reshape(
        H, mask.bytesPerLine() // 4, 4)
    alpha = a[:, :W, 3].astype(np.float64) / 255.0
    if sigma > 0:
        k = int(math.ceil(3 * sigma))
        xs = np.arange(-k, k + 1)
        g = np.exp(-(xs ** 2) / (2 * sigma ** 2))
        g /= g.sum()
        alpha = np.pad(alpha, k, mode="edge")
        alpha = np.apply_along_axis(lambda v: np.convolve(v, g, mode="valid"), 1, alpha)
        alpha = np.apply_along_axis(lambda v: np.convolve(v, g, mode="valid"), 0, alpha)
    alpha = alpha[pad:pad + h, pad:pad + w] * sh.colour.alphaF()
    rgba = np.empty((h, w, 4), dtype=np.uint8)  # premultiplied BGRA (little endian ARGB32)
    rgba[..., 0] = np.round(sh.colour.blue() * alpha)
    rgba[..., 1] = np.round(sh.colour.green() * alpha)
    rgba[..., 2] = np.round(sh.colour.red() * alpha)
    rgba[..., 3] = np.round(255 * alpha)
    img = QImage(rgba.tobytes(), w, h, 4 * w, QImage.Format.Format_ARGB32_Premultiplied).copy()
    _inset_full_cache[key] = img
    if len(_inset_full_cache) > _INSET_CACHE_SIZE:
        _inset_full_cache.popitem(last=False)
    return img


def inset_extent(radius: float, sh) -> int:
    """The size of one corner tile of an inset shadow: how far from a corner the image still
    depends on the corner. The blur reaches ``ceil(3 sigma)`` px, the hole's rounded corner
    ``radius - spread`` px, and the hole sits off the box by the offset and the spread; two
    more px cover the anti-aliased edge."""
    reach = math.ceil(3 * sh.blur / 2.0) + max(radius - sh.spread, 0.0)
    return int(math.ceil(reach + abs(sh.x) + abs(sh.y) + abs(sh.spread))) + 2


def inset_shadow(w: int, h: int, radius: float, sh) -> QImage:
    """``inset_shadow_full(w, h, radius, sh)`` with the same pixels, made from one small render.

    A box at least ``2 * inset_extent + 1`` px in both directions is the four corners and the
    four edge strips of the render of a box that size, each edge strip copied along its edge
    and the middle (empty: the blur does not reach it) too. A smaller box is rendered whole.
    The small render is made once per (radius, offset, blur, spread, colour): a box of every
    size after the first costs a copy."""
    e = inset_extent(radius, sh)
    if w < 2 * e + 1 or h < 2 * e + 1:
        return inset_shadow_full(w, h, radius, sh)
    key = (w, h) + _inset_key(radius, sh)
    if key in _inset_boxes:
        _inset_boxes.move_to_end(key)
        return _inset_boxes[key]
    import numpy as np

    tkey = _inset_key(radius, sh)
    if tkey not in _inset_tiles:
        size = 2 * e + 1
        small = inset_shadow_full(size, size, radius, sh)
        tile = np.frombuffer(bytes(small.constBits()), dtype=np.uint8).reshape(size, size, 4)
        _inset_tiles[tkey] = (tile.copy(), e)
    t = _inset_tiles[tkey][0]
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[:e, :e], out[:e, w - e:] = t[:e, :e], t[:e, e + 1:]
    out[h - e:, :e], out[h - e:, w - e:] = t[e + 1:, :e], t[e + 1:, e + 1:]
    out[:e, e:w - e] = t[:e, e:e + 1]                  # the top edge, along it
    out[h - e:, e:w - e] = t[e + 1:, e:e + 1]
    out[e:h - e, :e] = t[e:e + 1, :e]                  # the left and the right edge
    out[e:h - e, w - e:] = t[e:e + 1, e + 1:]
    if t[e, e].any():
        out[e:h - e, e:w - e] = t[e, e]
    img = QImage(out.tobytes(), w, h, 4 * w, QImage.Format.Format_ARGB32_Premultiplied).copy()
    _inset_boxes[key] = img
    if len(_inset_boxes) > _INSET_BOX_CACHE_SIZE:
        _inset_boxes.popitem(last=False)
    return img


class LayoutWidth:
    """A BoxWidget's border-box width that may follow its layout.

    Declared on a widget class as ``_width = LayoutWidth()``; the widget's code keeps reading
    ``self._width``. Assigned a number it is a fixed width, exactly as before. Assigned None
    (the constructor's ``width=None``), the widget takes the width its layout gives: its
    horizontal size policy becomes Expanding, ``self._width`` is its geometry less the
    horizontal margins once it has been placed (its ``natural_width()`` before that, and never
    less than ``min_layout_width()``, which is the natural width unless the widget wraps), a
    resize re-runs ``relayout()`` and repaints, and ``sizeHint().width()`` is the natural width
    (``width_hint()``).
    """

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        fixed = obj._fixed_width
        if fixed is not None:
            return fixed
        if not obj.testAttribute(Qt.WidgetAttribute.WA_Resized):
            return obj.natural_width()
        m = obj.margins
        return obj.box_width_in(float(obj.width()) - m[1] - m[3])

    def __set__(self, obj, value) -> None:
        obj._fixed_width = value
        if value is None:
            policy = obj.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
            obj.setSizePolicy(policy)


def ink_margins(widget: QWidget) -> tuple[int, int, int, int]:
    """What ``widget.ink_margins()`` says (top, right, bottom, left); none for a widget that does
    not have the method."""
    ask = getattr(widget, "ink_margins", None)
    return tuple(ask()) if callable(ask) else (0, 0, 0, 0)  # type: ignore[return-value]


def in_a_layout(widget: QWidget) -> bool:
    """Whether a layout of the parent widget manages ``widget`` (and so gives it its geometry).

    Not with ``itemAt()``: PySide keeps the wrapper of a layout item for the life of the layout, but Qt
    deletes the item when its widget goes. A later object at the same address then crashes the process.
    A layout in a layout is its child."""
    parent = widget.parentWidget()
    lay = parent.layout() if parent is not None else None
    if lay is None:
        return False
    return lay.indexOf(widget) >= 0 or any(inner.indexOf(widget) >= 0 for inner in lay.findChildren(QLayout))


class Margins(tuple):
    """The margins of a widget (top, right, bottom, left): a tuple, and the attribute ``margins`` of
    every component. It can also be called, and answers with itself: up to 0.15.0 ``margins`` was a
    method in ``Checkbox``, and applications write ``toggle.margins()`` (#63)."""

    def __call__(self) -> Margins:
        return self


class ComputedMargins:
    """The attribute ``margins`` of a class that computes it: ``compute(widget)`` gives the tuple.
    A tuple that somebody sets on the widget wins, as over a plain class attribute."""

    def __init__(self, compute):
        self.compute = compute
        functools.update_wrapper(self, compute)

    def __get__(self, obj, owner=None):
        return self if obj is None else Margins(self.compute(obj))


def take_margins_method(cls: type) -> None:
    """For ``__init_subclass__``: a class of an application may have ``margins`` as a method, its own
    or that of a mixin in front of ours. This library reads the attribute, so the method becomes
    one. Without that, the first size hint raises in the middle of Qt's layout pass."""
    found = next((c.__dict__["margins"] for c in cls.__mro__ if "margins" in c.__dict__), None)
    if isinstance(found, types.FunctionType):
        cls.margins = ComputedMargins(found)


class BoxWidget(QWidget):
    """A widget whose CSS border box sits inside its own rect at ``margins``.

    ``margins`` (top, right, bottom, left, CSS order, whole px) model the CSS
    margin box, so paint outside the border box (an arrow, an outer shadow)
    stays inside the widget.
    """

    margins: tuple[float, float, float, float] = Margins((0.0, 0.0, 0.0, 0.0))
    _margins_are_ink = False            # see ink_margins
    _fixed_width: float | None = 0.0    # see LayoutWidth; None: the width follows the layout
    _one_line_at_hint = False           # see box_width_in

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        take_margins_method(cls)

    # -- layout-driven width (``width=None``, see LayoutWidth) -------------------------------
    def follows_layout(self) -> bool:
        """Whether the border box takes the width the layout gives (``width=None``)."""
        return self._fixed_width is None

    def natural_width(self) -> float:
        """The border-box width with no width given: Fomantic's natural width for the
        content. A widget that accepts ``width=None`` defines it."""
        raise NotImplementedError(f"{type(self).__name__} has no natural width")

    def min_layout_width(self) -> float:
        """The least border-box width the layout may give a ``width=None`` widget (the box is
        never laid out narrower). Default: the natural width, so the layout cannot narrow it;
        a widget whose content wraps overrides it with its min-content width."""
        return self.natural_width()

    def box_width_in(self, given: float) -> float:
        """The border-box width of a ``width=None`` widget the layout gives ``given`` px. With
        ``_one_line_at_hint``, at the whole number the size hint rounds the natural width down
        to, that is the natural width: the text must not wrap there for want of half a px."""
        if self._one_line_at_hint:
            natural = self.natural_width()
            if natural - given <= 0.5:
                return max(given, natural)      # (the widest word need not be looked for)
        return max(given, self.min_layout_width())

    def width_hint(self) -> float:
        """The border-box width sizeHint reports: the fixed width, else the natural one (never
        the geometry, which would feed the layout's answer back into its question)."""
        return self._fixed_width if self._fixed_width is not None else self.natural_width()

    def relayout(self) -> None:
        """Re-run whatever the widget computed from its width, after the width changed. A
        widget that caches a layout overrides it; one that lays out on paint need not."""

    def resizeEvent(self, event) -> None:  # noqa: N802
        if self.follows_layout():
            self.relayout()
            self.update()
        super().resizeEvent(event)

    def make_height_follow_width(self) -> None:
        """Tell the layouts that ``heightForWidth()`` counts (a widget whose text wraps)."""
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def ink_margins(self) -> tuple[int, int, int, int]:
        """The part of the widget that only holds ink that hangs over its CSS box (top, right,
        bottom, left, whole px): a parent may put the box where the widget would go and let this
        hang over (``FormField`` does). ``margins`` can hold more than ink (a label under the
        box, a CSS margin, a wide room for a shadow), so a class says it with
        ``_margins_are_ink``."""
        if not self._margins_are_ink:
            return (0, 0, 0, 0)
        return tuple(math.ceil(m) for m in self.margins)  # type: ignore[return-value]

    def box_rect(self) -> QRectF:
        top, right, bottom, left = self.margins
        return QRectF(left, top, self.width() - left - right, self.height() - top - bottom)

    def box_dict(self) -> dict:
        r = self.box_rect()
        return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}
