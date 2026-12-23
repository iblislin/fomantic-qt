# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Register the bundled text font: "FQT Latin", Fomantic-UI 2.9.4's Lato (LatoLatin) converted
losslessly from WOFF2 to TrueType (tools/vendor_lato.py) and renamed, as the OFL requires of a
Modified Version. Plain TrueType because Qt on Windows cannot decode WOFF2."""

from pathlib import Path

from PySide6.QtGui import QFontDatabase

FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts" / "lato"
FONT_FILES = ("FQTLatin-Regular.ttf", "FQTLatin-Bold.ttf")
FAMILY = "FQT Latin"        # the family name in the files, as an application writes it

_family: str | None = None


def load_fonts() -> str:
    """Register the regular and bold faces once and return the Qt family name ("FQT Latin")."""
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


ITALIC_FILE = "FQTLatin-Italic.ttf"
_italic_loaded = False


def load_italic() -> str:
    """Register the italic face (what a browser draws for `<em>` and `<i>`, whose advances
    differ from the regular face's) once and return the family. Kept apart from
    ``load_fonts`` so a component that never asks for italic text is untouched."""
    global _italic_loaded
    family = load_fonts()
    if not _italic_loaded:
        font_id = QFontDatabase.addApplicationFont(str(FONT_DIR / ITALIC_FILE))
        if font_id < 0 or QFontDatabase.applicationFontFamilies(font_id) != [family]:
            raise RuntimeError(f"Qt could not load {FONT_DIR / ITALIC_FILE} into {family!r}")
        _italic_loaded = True
    return family
