# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Measure the synthesised bold (``fomantic_qt/_synth_bold.py``) with this platform's font engine.

    python tools/measure_synth_bold.py [--platform NAME] [--json FILE]

``_synth_bold`` was measured against Chromium with FreeType (Linux). DirectWrite (Windows) and
CoreText (macOS) are not measured. Run this there and keep the output. It needs PySide6 and this
checkout only: no browser, no reference install, no font of the machine (the two test families of
``tests/cjk_faces.py`` are made from the bundled font).

**The platform plugin decides the engine.** ``offscreen`` on Windows uses FreeType, so it says
nothing about DirectWrite: there the script uses ``windows`` unless ``--platform`` says otherwise
(``--platform windows:fontengine=gdi`` and ``windows:fontengine=freetype`` are the other two
engines). On macOS both ``cocoa`` and ``offscreen`` use CoreText.

What it asks, for a family with a Regular only (each is a thing ``_synth_bold`` relies on):

1. ``tables``: ``QRawFont.fontTable`` gives ``OS/2`` and ``head``, so the weight is known.
2. ``regular``: ``_regular`` finds the face again by its name.
3. ``outline``: the outline of that face is the file's, with nothing added by the engine.
4. ``width``: the bold text is as wide as the regular one, once ``excess`` is taken off (that is
   what Chromium does).
5. ``ink``: the painted bold has the ink it has on Linux, where it was compared with Chromium.
6. ``real bold``: a family with a real Bold is left to Qt.

It also reports what the engine does by itself (``qt_extra_px``: what it adds to the advance of
one glyph; ``qt_ink``: the ink of its own bold over that of the library's). The exit code is 1
when one of the six does not hold: then ``_synth_bold`` needs a rule for that engine."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SIZES = (12, 14, 18, 36, 72)
# ink of the bold TEXT over size squared, measured on Linux with Qt 6.12.1 (FreeType), where
# tests/test_synth_bold.py holds the same painting to within 8 % of Chromium's ink
LINUX_INK = {12: 0.9405, 14: 0.9372, 18: 0.923, 36: 0.8677, 72: 0.8677}
INK_TOLERANCE = 0.05
OUTLINE_TOLERANCE = 0.01        # of the size


def register() -> None:
    from PySide6.QtGui import QFontDatabase

    from tests import cjk_faces
    for (family, _weight), path in cjk_faces.files().items():
        font_id = QFontDatabase.addApplicationFont(str(path))
        got = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else None
        if got != [family]:
            raise RuntimeError(f"Qt could not load the test family {family!r}: {got}")


def ink(px: int, text: str, synthesise: bool) -> float:
    """The ink of the bold text as the library draws it, or as Qt does alone, over px squared."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    from fomantic_qt import _box, _synth_bold
    img = QImage(px * (len(text) + 1), 2 * px, QImage.Format.Format_Grayscale8)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.setPen(QColor("black"))
    p.setFont(_box.font(px, 700))
    layout = _synth_bold.layout if synthesise else (lambda f, t: None)
    with mock.patch.object(_synth_bold, "layout", layout):
        _box.draw_text(p, QPointF(px // 4, round(1.5 * px)), text)
    p.end()
    line = img.bytesPerLine()
    data = bytes(img.constBits())
    rows = (data[y * line:y * line + img.width()] for y in range(img.height()))
    return sum(255 * len(row) - sum(row) for row in rows) / 255 / px ** 2


def same_outline(a, b, size: float) -> bool:
    ra, rb = a.boundingRect(), b.boundingRect()
    return not a.isEmpty() and all(
        abs(x - y) <= OUTLINE_TOLERANCE * size for x, y in zip(ra.getCoords(), rb.getCoords()))


def measure_size(px: int) -> dict:
    """The answers at one size: ``checks`` (name -> whether it holds) and the numbers."""
    from PySide6.QtGui import QFont, QRawFont

    from fomantic_qt import _box, _synth_bold
    from tests import cjk_faces
    text = cjk_faces.TEXT
    with cjk_faces.in_family(cjk_faces.NO_BOLD):
        f = _box.font(px, 700, hinting=True)
        bold = _synth_bold._lay_out(f, text)[0][0].rawFont()
        index = bold.glyphIndexesForString(text)[:1]
        regular = _synth_bold._regular(bold, f)
        file = QRawFont(str(cjk_faces.files()[cjk_faces.NO_BOLD, 400]), float(px),
                        QFont.HintingPreference.PreferNoHinting)
        widths = [_box.font_text_width(_box.font(px, w, hinting=True), text) for w in (400, 700)]
        mine, alone = ink(px, text, True), ink(px, text, False)
        checks = {
            "tables": (_synth_bold._own_weight(bold) == 400
                       and len(_synth_bold._table(bold, "OS/2")) >= 6
                       and len(_synth_bold._table(bold, "head")) >= 46),
            "regular": regular is not None,
            "outline": regular is not None and same_outline(
                regular.pathForGlyph(index[0]), file.pathForGlyph(index[0]), px),
            "width": abs(widths[0] - widths[1]) < 0.01,
        }
        checks["ink"] = abs(mine / LINUX_INK[px] - 1) <= INK_TOLERANCE
        extra = (None if regular is None else bold.advancesForGlyphIndexes(index)[0].x()
                 - regular.advancesForGlyphIndexes(index)[0].x())
    with cjk_faces.in_family(cjk_faces.WITH_BOLD):
        checks["real bold"] = _synth_bold.layout(_box.font(px, 700, hinting=True), text) is None
    return {"px": px, "checks": checks, "width_regular": widths[0], "width_bold": widths[1],
            "qt_extra_px": extra, "ink": round(mine, 4), "qt_ink": round(alone / mine, 3)}


def measure() -> dict:
    """The report; it needs a ``QGuiApplication`` and registers the test families."""
    from PySide6.QtCore import qVersion
    from PySide6.QtGui import QGuiApplication
    register()
    name = QGuiApplication.platformName()
    engine = {"win32": "FreeType" if name in ("offscreen", "minimal") else
              "DirectWrite, unless --platform chose another", "darwin": "CoreText"}.get(
                  sys.platform, "FreeType")
    return {"system": platform.platform(), "qt": qVersion(), "platform_plugin": name,
            "engine": engine, "sizes": [measure_size(px) for px in SIZES]}


def failures(report: dict) -> list[str]:
    return [f"{row['px']} px: {name}" for row in report["sizes"]
            for name, holds in row["checks"].items() if not holds]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--platform", help="the Qt platform plugin (QT_QPA_PLATFORM)")
    parser.add_argument("--json", type=Path, help="also write the report to this file")
    args = parser.parse_args()
    if args.platform or sys.platform == "win32":
        os.environ["QT_QPA_PLATFORM"] = args.platform or "windows"
    from PySide6.QtWidgets import QApplication
    app = QApplication([])      # (kept: the font database lives with it)
    report = measure()
    for key in ("system", "qt", "platform_plugin", "engine"):
        print(f"{key}: {report[key]}")
    for row in report["sizes"]:
        print(json.dumps(row))
    if args.json:
        args.json.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    bad = failures(report)
    print("does not hold: " + "; ".join(bad) if bad else "all the checks hold")
    del app
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
