# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A progress bar whose percentage stays in the middle of the whole track and changes colour
exactly where the bar passes under it.

Fomantic's progress has no such style: its text sits inside the bar, on its right (or, with
``right aligned``, on its left) and moves with the bar's end. ``CenteredProgress`` is the core
``Progress`` with that text drawn on top of it, so the core's track, bar, sheen, label, colours,
transitions and states are the core's own; only the text is this module's.

The text is drawn twice at the same place, each time clipped to one side of the bar's edge:
white (or, see ``text_colour_on_bar``, the dark text) inside the bar's rounded shape, and the
core's text colour on the rest of the track. Both clips follow the bar as the core animates its
width, rounded end included. The clips are not antialiased and share one edge, moved to the
nearest whole device pixel, so they partition the device pixels and the two drawings never meet
on one pixel (a pixel drawn by both would show the first text's colour through the second's
antialiased edge). The core's bar edge is on a whole logical pixel (``Progress.bar_rect``): at a
device pixel ratio of 1 the clip edge is exactly the bar's, at 1.5 it is at most half a device
pixel from it. Only the rounded corners, which the text never reaches, are curves.

The text is the core's percentage text (``Progress.percent_text``: ``"{percent}%"``) in the core's
font, size and weight, on the core's baseline. It is centred on the track with a fixed position:
every digit has the width of the widest digit and is centred in that cell, so the digits changing
move nothing; when the number of digits changes (9 to 10, 99 to 100) the text is centred again.
It is drawn only with ``show_text`` (the owner turns it off for an unknown total), and not for
the ``tiny`` bar, which is too thin for text.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import baseline, draw_text, font, rounded, text_width
from fomantic_qt.progress import Progress

__all__ = ["CenteredProgress", "contrast_ratio", "text_colour_on_bar", "MIN_WHITE_CONTRAST"]

WHITE = QColor(255, 255, 255)

# White on a bar is used while its contrast ratio with the bar's colour is at least this. Of the
# core's 15 colours plus the grey default, success and error, white measures 1.70 on yellow and
# 1.81 on olive and at least 2.56 on all the others (teal, green and success); a ratio under 2 is
# where white stops being readable at 13 px bold. On those two the core's dark text colour is used
# on the bar as well (10.3 and 9.7 against the bar), so the text stays legible but no longer
# changes colour at the edge.
MIN_WHITE_CONTRAST = 2.0


def _luminance(c: QColor) -> float:
    def lin(v: int) -> float:
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c.red()) + 0.7152 * lin(c.green()) + 0.0722 * lin(c.blue())


def contrast_ratio(a: QColor, b: QColor) -> float:
    """The WCAG 2 contrast ratio of two opaque colours (1 to 21)."""
    la, lb = _luminance(a), _luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def text_colour_on_bar(bar: QColor, dark: QColor) -> QColor:
    """White on ``bar``, unless white's contrast with it is under ``MIN_WHITE_CONTRAST``
    (yellow, olive): then ``dark`` (the core's text colour)."""
    return WHITE if contrast_ratio(WHITE, bar) >= MIN_WHITE_CONTRAST else dark


class CenteredProgress(Progress):
    """The core ``Progress`` with its percentage centred on the track (see the module).

    Takes the core's arguments, except ``show_percent`` (the core's own text, which is always off
    here, so the bar has no minimum width) and ``size`` (only the default size has room for text);
    ``show_text=False`` hides the text, as ``show_percent=False`` does in the core."""

    def __init__(self, percent: float = 0.0, label: str = "", active: bool = False,
                 state: str = "default", width: float | None = 300.0, auto_success: bool = True,
                 color: str | None = None, show_text: bool = True,
                 parent: QWidget | None = None):
        super().__init__(percent, label, active, state, width, show_percent=False,
                         auto_success=auto_success, size="default", color=color, parent=parent)
        self.show_text = show_text

    def _look(self) -> tuple:
        return (*super()._look(), self.show_text)

    # -- where the text is ------------------------------------------------------------
    def digit_cell(self) -> float:
        """The width every digit gets: the widest digit's advance."""
        s = self.style_now()
        return max(text_width(d, s.percent_font_px, s.percent_weight) for d in "0123456789")

    def glyphs(self) -> list[tuple[str, float]]:
        """(character, x of its left edge) for each character of the text, in widget
        coordinates: a digit centred in its cell, the ``%`` after the last cell, the whole text
        centred on the track."""
        s = self.style_now()
        text = self.percent_text()
        cell = self.digit_cell()
        widths = [cell if c.isdigit() else text_width(c, s.percent_font_px, s.percent_weight)
                  for c in text]
        x = self.box_rect().center().x() - sum(widths) / 2.0
        out = []
        for c, w in zip(text, widths):
            own = text_width(c, s.percent_font_px, s.percent_weight)
            out.append((c, x + (w - own) / 2.0))
            x += w
        return out

    def text_colours(self) -> tuple[QColor, QColor]:
        """(on the bar, on the track)."""
        s = self.style_now()
        return text_colour_on_bar(s.bar.background, s.track.color), s.track.color

    # -- painting ---------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        super().paintEvent(event)               # the core's track, bar, sheen and label
        if not self.show_text:
            return
        p = open_painter(self)
        self.paint_text(p)
        p.end()

    def paint_text(self, p: QPainter, on_bar: QColor | None = None,
                   on_track: QColor | None = None) -> None:
        """Draw the text twice with ``p``, clipped to the bar and to the rest of the track,
        in ``on_bar`` and ``on_track`` (default: ``text_colours()``). Public so that a test can
        draw each side in its own colour."""
        s = self.style_now()
        # The bar's right edge, moved to the nearest whole device pixel: both clips then end on
        # a pixel boundary and no pixel centre lies on it (at a ratio of 1.5 the core's edge is
        # at x.5 device pixels, the centre of a pixel, which both clips would then include).
        bar = self.bar_rect()
        dpr = p.device().devicePixelRatioF()
        right = round(bar.right() * dpr) / dpr
        bar_path = rounded(QRectF(bar.left(), bar.top(), right - bar.left(), bar.height()),
                           s.bar.radius)
        rest = rounded(self.box_rect(), s.track.radius).subtracted(bar_path)
        pr = self.percent_rect()                # the core's line box: its top and height
        y = baseline(pr.top(), pr.height(), s.percent_font_px, s.percent_weight)
        default_bar, default_track = self.text_colours()
        glyphs = self.glyphs()
        p.save()
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setFont(font(s.percent_font_px, s.percent_weight))
        for clip, colour in ((bar_path, on_bar or default_bar), (rest, on_track or default_track)):
            p.setClipPath(clip)                 # not antialiased: the two clips share no pixel
            p.setPen(colour)
            for char, x in glyphs:
                draw_text(p, QPointF(x, y), char)
        p.restore()
