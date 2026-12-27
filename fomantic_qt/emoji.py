# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""`em[data-emoji]`: Fomantic emoji names drawn with Noto Emoji (monochrome, SIL OFL 1.1).

Fomantic's emoji are Twemoji images on a CDN; fomantic-qt draws the glyph of the same code
point from the bundled subset of Noto Emoji instead, in the text colour (a line glyph, the
closest match to the Phosphor icons). ``fomantic_qt/noto/emoji/NotoEmoji-subset.ttf`` is
produced by ``tools/vendor_noto.py``; its licence is ``fomantic_qt/noto/emoji/OFL.txt``.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QRawFont
from PySide6.QtWidgets import QWidget

from fomantic_qt._box import Memo, shared_style
from fomantic_qt._css import ms
from fomantic_qt._inline_glyph import GlyphBox, GlyphStyle, fit_square, resolve as _resolve
from fomantic_qt._noto_names import EMOJI as CODEPOINTS
from fomantic_qt.fonts import not_loaded

FONT_FILE = Path(__file__).resolve().parent / "noto" / "emoji" / "NotoEmoji-subset.ttf"

# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE. Keys are the LESS
# variable names in the emoji scope (site.variables, then emoji.variables).
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "opacity": "1",
    "disabledOpacity": "0.45",
    "loadingDuration": "2s",
    "emojiLineHeight": "1em",
}
SIZES = ("small", "medium", "large", "big")
SIZE_MAP = {"small": 1, "medium": 2, "large": 4, "big": 5}   # emoji.variables' @size-map


def glyph_path(name: str, side: float, centre: QPointF) -> QPainterPath:
    """The outline of emoji ``name`` for an em of ``side`` px, centred on ``centre``.

    The glyph's advance box is centred horizontally; vertically the font's ascent-to-descent
    range is, which is how the font places its drawings in the em square. The glyph is looked
    up in the bundled font alone (a ``QRawFont``): a ``QFont`` would hand an emoji-presentation
    character to the system's colour emoji font, which has no outline to draw.
    """
    kept, left, down = _outlines.get((name, side), lambda: _outline(name, side))
    path = QPainterPath(kept)
    path.translate(centre.x() - left, centre.y() + down)
    return path


_outlines = Memo(64)        # (name, side): a spinning emoji asks for its outline at each frame


def _outline(name: str, side: float) -> tuple[QPainterPath, float, float]:
    """The outline from the font file, and how far it goes left and down to be centred. Nothing to draw, and
    a line in the log, when Qt does not load the file: this runs in a ``paintEvent``."""
    raw = QRawFont(str(FONT_FILE), max(side, 1.0), QFont.HintingPreference.PreferNoHinting)
    if not raw.isValid():
        not_loaded(FONT_FILE)
        return QPainterPath(), 0.0, 0.0
    glyph = raw.glyphIndexesForString(chr(CODEPOINTS[name]))
    advance = raw.advancesForGlyphIndexes(glyph)[0].x()
    path = raw.pathForGlyph(glyph[0])
    path.setFillRule(Qt.FillRule.WindingFill)   # TrueType outlines overlap; non-zero winding
    return path, advance / 2, (raw.ascent() - raw.descent()) / 2


def resolve(size: str | None = None, disabled: bool = False,
            context_px: float | None = None) -> GlyphStyle:
    return _resolve(TOKENS, SIZE_MAP, size, disabled, context_px)


class Emoji(GlyphBox):
    """`em[data-emoji]`: one emoji, sized by the page font or by `small` ... `big`.

    ``disabled`` fades it to the `disabledOpacity` token; ``loading`` turns the picture once
    every `loadingDuration`.
    """

    def __init__(self, name: str = "smile", size: str | None = None, disabled: bool = False,
                 loading: bool = False, parent: QWidget | None = None):
        if name not in CODEPOINTS:
            raise ValueError(f"no Noto Emoji glyph bundled for emoji {name!r}")
        self.name = name
        super().__init__(size=size, disabled=disabled, loading=loading, parent=parent)

    def resolve_style(self) -> GlyphStyle:
        return resolve(**self.variant)

    def _geometry_style(self) -> GlyphStyle:
        if self._own_style(Emoji):
            return self.style_now()
        return shared_style(resolve, (TOKENS,), **self.variant)

    def loading_ms(self) -> float:
        return ms(TOKENS["loadingDuration"])

    def draw_glyph(self, p: QPainter, target: QRectF, colour: QColor) -> None:
        # Twemoji's image is a square that fits the shorter side of the ::before box (its
        # line-height); the Noto glyph is drawn in the same square.
        square = fit_square(target, target.height())
        p.fillPath(glyph_path(self.name, square.height(), square.center()), colour)
