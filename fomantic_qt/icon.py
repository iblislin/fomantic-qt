# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Fomantic icon names drawn with Phosphor glyphs (@phosphor-icons/core 2.1.1, MIT).

The SVG files under ``fomantic_qt/icons/phosphor/<weight>/`` are copied
unmodified from the package's ``assets/`` folder; its licence is
``fomantic_qt/icons/phosphor/LICENSE``. Weight rule: Thin at 24 physical
pixels and above, Regular below (thin strokes vanish at small sizes).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ICON_DIR = Path(__file__).resolve().parent / "icons" / "phosphor"
THIN_FROM_PX = 24.0

# Fomantic icon name -> Phosphor icon name.
PHOSPHOR: dict[str, str] = {
    "search": "magnifying-glass",
    "home": "house",
    "dropdown": "caret-down",
    # accordion.css re-skins `.dropdown.icon` with its own font whose glyph is a
    # right-pointing caret (rotated 90 degrees when the title is active).
    "accordion-arrow": "caret-right",
    "inbox": "tray",
    "close": "x",
}


def weight_for(size_px: float, device_pixel_ratio: float = 1.0) -> str:
    return "thin" if size_px * device_pixel_ratio >= THIN_FROM_PX else "regular"


def svg_path(name: str, weight: str) -> Path:
    base = PHOSPHOR[name]
    file = f"{base}.svg" if weight == "regular" else f"{base}-{weight}.svg"
    return ICON_DIR / weight / file


def render(name: str, size_px: int, colour: QColor, device_pixel_ratio: float = 1.0) -> QImage:
    """The glyph in ``colour`` on a clear size_px x size_px image.

    Phosphor's SVGs fill with ``currentColor``; the glyph is rendered as a
    mask and then tinted, so no SVG is edited.
    """
    phys = round(size_px * device_pixel_ratio)
    img = QImage(phys, phys, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    QSvgRenderer(str(svg_path(name, weight_for(size_px, device_pixel_ratio)))).render(
        p, QRectF(0, 0, phys, phys))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(img.rect(), colour)
    p.end()
    img.setDevicePixelRatio(device_pixel_ratio)
    return img
