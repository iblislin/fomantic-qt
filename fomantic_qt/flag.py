# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""`i.flag`: Fomantic flag names drawn with Noto Color Emoji's flags (SIL OFL 1.1).

Fomantic's flags are Twemoji images on a CDN; fomantic-qt draws the bitmap of the same flag
from the bundled Noto Color Emoji flags instead (a flag needs its colours, so they are not
tinted). ``fomantic_qt/noto/flags/<code>.png`` are extracted unmodified from the font by
``tools/vendor_noto.py``; their licences are the two ``LICENSE_*.txt`` files beside them (the
font's OFL, and the public-domain notice of the region-flags artwork).
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter
from fomantic_qt._box import shared_style
from fomantic_qt._inline_glyph import GlyphBox, GlyphStyle, fit_square, resolve as _resolve
from fomantic_qt._noto_names import FLAG_CLASSES

FLAG_DIR = Path(__file__).resolve().parent / "noto" / "flags"

# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE. Keys are the LESS
# variable names in the flag scope (site.variables, then flag.variables).
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "flagLineHeight": "1em",
}
SIZES = ("small", "medium", "large", "big", "huge", "massive")
SIZE_MAP = {"small": 1, "medium": 2, "large": 4, "big": 5, "huge": 6, "massive": 8}  # @size-map


def flag_code(name: str) -> str:
    """The ISO country code behind a Fomantic flag class list (`tw`, `united kingdom`)."""
    try:
        return FLAG_CLASSES[name]
    except KeyError:
        raise ValueError(f"no Noto flag bundled for flag {name!r}") from None


@lru_cache(maxsize=None)
def _bitmap(code: str) -> QImage | None:
    """The picture in the package; None, and one line in the log, when Qt cannot read it. No exception: this
    runs in a ``paintEvent``, and there it can end the process (#110)."""
    img = QImage(str(FLAG_DIR / f"{code}.png"))
    if img.isNull():
        logging.getLogger(__name__).warning("Qt could not read the picture %s", FLAG_DIR / f"{code}.png")
        return None
    return img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


@lru_cache(maxsize=64)
def render(code: str, width: int, height: int, device_pixel_ratio: float = 1.0) -> QImage:
    """The flag scaled (smoothly) to fit ``width`` x ``height`` CSS px, aspect kept, on a clear
    image of the physical size of that box; the flag is centred in it. The image stays clear when Qt
    cannot read the picture."""
    pw, ph = max(round(width * device_pixel_ratio), 1), max(round(height * device_pixel_ratio), 1)
    out = QImage(pw, ph, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(QColor(0, 0, 0, 0))
    src = _bitmap(code)
    if src is not None:
        scaled = src.scaled(pw, ph, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
        p = open_painter(out)
        p.drawImage((pw - scaled.width()) // 2, (ph - scaled.height()) // 2, scaled)
        p.end()
    out.setDevicePixelRatio(device_pixel_ratio)
    return out


def resolve(size: str | None = None, context_px: float | None = None) -> GlyphStyle:
    return _resolve(TOKENS, SIZE_MAP, size, False, context_px)


class Flag(GlyphBox):
    """`i.flag`: one flag, sized by the page font or by `small` ... `massive`."""

    def __init__(self, name: str = "us", size: str | None = None,
                 parent: QWidget | None = None):
        self.name = name
        self.code = flag_code(name)
        super().__init__(size=size, disabled=False, loading=False, parent=parent)

    def resolve_style(self) -> GlyphStyle:
        return resolve(self.variant["size"])

    def _geometry_style(self) -> GlyphStyle:
        if self._own_style(Flag):
            return self.style_now()
        return shared_style(resolve, (TOKENS,), self.variant["size"])

    def draw_glyph(self, p: QPainter, target: QRectF, colour: QColor) -> None:
        # Twemoji's flag is a square that fits the shorter side of the ::before box; the Noto
        # bitmap (136 x 128) is fitted into the same square.
        square = fit_square(target, target.height())
        dpr = self.devicePixelRatioF()
        img = render(self.code, round(square.width()), round(square.height()), dpr)
        p.drawImage(square.topLeft(), img)
