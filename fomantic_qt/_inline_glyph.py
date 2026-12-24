# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The box Fomantic's `em[data-emoji]` and `i.flag` share, and the widget that draws into it.

Both are an inline element (`em` / `i`) whose only content is a `::before` inline-block of
seven no-break spaces with `line-height: 1em`; the picture is that pseudo-element's
`background-image`, centred, sized to fit. So the element is as wide as seven no-break
spaces of the page font and as tall as the font's content area, the picture sits in a box that
is that wide and one line-height tall, and the `loading` animation turns that pseudo-element.
Fomantic's pictures are Twemoji images; fomantic-qt draws Noto instead (a monochrome emoji
glyph in the text colour, a coloured flag bitmap), see docs/acceptance-spec.md.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QRectF, QSize, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import animation, guard
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import Box, BoxWidget, font
from fomantic_qt._css import colour, px
from fomantic_qt._timing import timing
from fomantic_qt._len import computed, length
from fomantic_qt.config import is_default
from fomantic_qt.fonts import load_italic
from fomantic_qt.icon import glyph_matrix

SIZE_BASE_EM = 1.5   # `font-size: 1.5em * @value`, @value from @size-map
NBSPS = "\N{NO-BREAK SPACE}" * 7


def italic_font(px_size: float, hinting: bool) -> QFont:
    """Lato Italic at a CSS pixel size: `<em>` and `<i>` are italic, and Chromium draws them
    with Fomantic's own `LatoLatin-Italic` face, whose advances are not the regular face's
    (a no-break space is 3 px wide there at 14 px, 4 px in the regular face)."""
    f = font(px_size, 400, hinting)
    if is_default():     # a configured family keeps its own italic (font() set it)
        f.setFamily(load_italic())
    f.setItalic(True)
    return f


@dataclass
class GlyphStyle:
    box: Box
    font_px: float
    vertical_align: str
    width: float          # the element's border box (the inline box)
    height: float
    glyph_width: float    # the ::before box
    glyph_height: float
    glyph_dy: float       # its top, from the element's top


def resolve(tokens: dict[str, str], size_map: dict[str, int], size: str | None,
            disabled: bool = False, context_px: float | None = None) -> GlyphStyle:
    """The cascade of emoji.css / flag.css for one element, flattened.

    ``size``: None, or a name of ``size_map`` (`small` ... ): `font-size: 1.5em * @value` with
    `vertical-align: middle`. ``context_px``: the font size around the element.
    """
    if size is not None and size not in size_map:
        raise ValueError(f"unknown size {size!r}")
    ctx = px(tokens["emSize"]) if context_px is None else context_px
    fs = ctx if size is None else computed(f"{SIZE_BASE_EM * size_map[size]:g}em", ctx)
    metrics = QFontMetricsF(italic_font(fs, hinting=False))
    ascent, descent = round(metrics.ascent()), round(metrics.descent())
    nbsps = QFontMetricsF(italic_font(fs, hinting=True)).horizontalAdvance(NBSPS)
    line = length(tokens[_line_height_key(tokens)], fs)
    opacity = float(tokens["opacity"]) if "opacity" in tokens else 1.0
    if disabled:
        opacity = float(tokens["disabledOpacity"])
    box = Box(background=QColor(0, 0, 0, 0), color=colour(tokens["textColor"]),
              opacity=opacity, font_px=fs, font_weight=400)
    return GlyphStyle(box=box, font_px=fs, vertical_align="middle" if size else "baseline",
                      width=nbsps, height=float(ascent + descent),
                      glyph_width=nbsps, glyph_height=line,
                      glyph_dy=-math.floor((line - (ascent + descent)) / 2))


def _line_height_key(tokens: dict[str, str]) -> str:
    return "emojiLineHeight" if "emojiLineHeight" in tokens else "flagLineHeight"


class GlyphBox(BoxWidget):
    """`em[data-emoji]` / `i.flag`: the widget is the element's box plus the room the
    ``loading`` spin needs. Subclasses give ``resolve_style`` and ``draw_glyph``."""

    LOADING_MS = 2000.0

    def __init__(self, size: str | None = None, disabled: bool = False,
                 loading: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.variant = dict(size=size, disabled=disabled)
        self.loading = loading
        self.setEnabled(not disabled)
        s = self.style_now()
        spill = 0
        if loading:
            half = math.hypot(s.glyph_width, s.glyph_height) / 2
            spill = math.ceil(max(half - s.width / 2, half - s.height / 2, 0.0)) + 1
        self.margins = (float(spill),) * 4
        self._spin = animation(self)
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(1.0)
        timing("emoji.loading", self.loading_ms(), "straight").apply(self._spin)
        self._spin.setLoopCount(-1)
        self._spin.valueChanged.connect(guard(self, self._turned, sender=self._spin))

    def _turned(self, _value) -> None:
        self.update()

    # -- what a subclass supplies -------------------------------------------
    def resolve_style(self) -> GlyphStyle:
        raise NotImplementedError

    def loading_ms(self) -> float:
        return self.LOADING_MS

    def draw_glyph(self, p: QPainter, target: QRectF, colour: QColor) -> None:
        """Paint the picture inside ``target``, the ::before box (colour: the text colour)."""
        raise NotImplementedError

    # -- state ------------------------------------------------------------
    def style_now(self) -> GlyphStyle:
        return self.resolve_style()

    def _geometry_style(self) -> GlyphStyle:
        """``style_now()`` to read lengths from. ``Emoji`` and ``Flag`` keep it
        (``_box.shared_style``): it measures the font."""
        return self.style_now()

    def _own_style(self, cls) -> bool:
        """Whether a subclass of ``cls`` decides the style itself."""
        mine = type(self)
        return mine.style_now is not cls.style_now or mine.resolve_style is not cls.resolve_style

    def state(self) -> str:
        return "disabled" if self.variant["disabled"] else "default"

    def animations(self) -> list:
        return [self._spin] if self.loading else []

    def showEvent(self, event) -> None:
        # A spinning element turns only while it is on screen.
        if self.loading and self._spin.state() == QVariantAnimation.State.Stopped:
            self._spin.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        if self.loading:
            self._spin.stop()
        super().hideEvent(event)

    def angle(self) -> float:
        """Rotation of the ::before box now, in degrees (the `loader` keyframes)."""
        return 360.0 * float(self._spin.currentValue()) if self.loading else 0.0

    def transform_css(self) -> str:
        """The ::before box's computed `transform` now (`none` unless it is spinning)."""
        return glyph_matrix(self.angle()) if self.loading else "none"

    # -- geometry ---------------------------------------------------------
    def element_rect(self) -> QRectF:
        s = self._geometry_style()
        t, _, _, left = self.margins
        return QRectF(left, t, s.width, s.height)

    def glyph_rect(self) -> QRectF:
        """The ::before box (a rect in widget coordinates; its width equals the element's)."""
        s, e = self._geometry_style(), self.element_rect()
        return QRectF(e.left(), e.top() + s.glyph_dy, s.glyph_width, s.glyph_height)

    def box_rect(self) -> QRectF:
        return self.element_rect()

    def sizeHint(self) -> QSize:
        s = self._geometry_style()
        t, r, b, left = self.margins
        return QSize(round(left + s.width + r), round(t + s.height + b))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # -- painting ---------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setOpacity(s.box.opacity)
        target = self.glyph_rect()
        p.save()
        p.translate(target.center())
        p.rotate(self.angle())
        p.translate(-target.center())
        self.draw_glyph(p, target, s.box.color)
        p.restore()
        p.end()


def fit_square(target: QRectF, side: float) -> QRectF:
    """The ``side`` x ``side`` square centred in ``target``: what `background-size: auto` gives
    a square SVG in a wider box (the picture fits the shorter side)."""
    return QRectF(target.center().x() - side / 2, target.center().y() - side / 2, side, side)

