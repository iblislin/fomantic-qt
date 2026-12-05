# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Register the bundled Lato files (the same files the browser reference uses)."""

from pathlib import Path

from PySide6.QtGui import QFontDatabase

FONT_DIR = Path(__file__).resolve().parent.parent / "fonts" / "lato"
FONT_FILES = ("LatoLatin-Regular.woff2", "LatoLatin-Bold.woff2")

_family: str | None = None


def load_fonts() -> str:
    """Register the Lato faces once and return the Qt family name."""
    global _family
    if _family is not None:
        return _family
    families: set[str] = set()
    for name in FONT_FILES:
        font_id = QFontDatabase.addApplicationFont(str(FONT_DIR / name))
        if font_id < 0:
            raise RuntimeError(f"Qt could not load font {FONT_DIR / name}")
        families.update(QFontDatabase.applicationFontFamilies(font_id))
    if len(families) != 1:
        raise RuntimeError(f"expected one font family, got {sorted(families)}")
    _family = families.pop()
    return _family
