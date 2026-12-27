# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Register the bundled text font: "FQT Latin", Fomantic-UI 2.9.4's Lato (LatoLatin) converted
losslessly from WOFF2 to TrueType (tools/vendor_lato.py) and renamed, as the OFL requires of a
Modified Version. Plain TrueType because Qt on Windows cannot decode WOFF2 or WOFF.

A font is loaded when a widget needs it first, and that can be in a ``paintEvent``. An exception there can
end the process (#110). So a font that does not load is one line in the log, and the text has the font that
Qt finds for it."""

import logging
from pathlib import Path

from PySide6.QtGui import QFontDatabase

FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts" / "lato"
FONT_FILES = ("FQTLatin-Regular.ttf", "FQTLatin-Bold.ttf")
FAMILY = "FQT Latin"        # the family name in the files, as an application writes it

_log = logging.getLogger(__name__)
_loaded: dict[str, list[str]] = {}      # file -> its families; [] for one that did not load
_family: str | None = None


def not_loaded(path) -> None:
    """Say in the log, once for each file, that Qt could not load it."""
    if _loaded.get(str(path)) != []:
        _loaded[str(path)] = []
        _log.warning("Qt could not load the font %s", path)


def families_of(path) -> list[str]:
    """Register the font file ``path`` with Qt, once, and return its families; [] when Qt does not load it."""
    known = _loaded.get(str(path))
    if known is None:
        font_id = QFontDatabase.addApplicationFont(str(path))
        known = list(QFontDatabase.applicationFontFamilies(font_id)) if font_id >= 0 else []
        if known:
            _loaded[str(path)] = known
        else:
            not_loaded(path)
    return known


def load_fonts() -> str:
    """Register the regular and bold faces once and return the Qt family name ("FQT Latin")."""
    global _family
    if _family is None:
        families = {family for name in FONT_FILES for family in families_of(FONT_DIR / name)}
        if len(families) > 1:
            _log.warning("the text font has more than one family: %s", sorted(families))
        _family = families.pop() if len(families) == 1 else FAMILY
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
        families_of(FONT_DIR / ITALIC_FILE)
        _italic_loaded = True
    return family
