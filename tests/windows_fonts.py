# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Each font of the library loads, and a Checkbox paints its marks, with the font engine of the desktop (#110).

    python tests/windows_fonts.py       # QT_QPA_PLATFORM=windows on Windows

The ``offscreen`` platform has another font engine (FreeType), so a test on Windows with it does not see a
file that the engine of Windows refuses. This is a program and no unittest: an exception in a ``paintEvent``
can end the process, and the exit status shows that too. ``.github/workflows/fonts.yml`` runs it.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QFontDatabase, QGuiApplication, QImage, QRawFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget  # noqa: E402

SUFFIXES = {".ttf", ".otf", ".ttc", ".woff", ".woff2"}


class Lines(logging.Handler):
    """Keeps what the library says in the log."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.said: list[str] = []

    def emit(self, record) -> None:
        self.said.append(record.getMessage())


def ink(box) -> int:
    """How many pixels in the 17 px box, less its border, are much darker than its background."""
    img = QImage(box.size(), QImage.Format.Format_RGB32)
    img.fill(Qt.GlobalColor.white)
    box.render(img, QPoint(0, 0))
    return sum(img.pixelColor(x, y).lightness() < 190 for x in range(2, 15) for y in range(2, 15))


def main() -> int:
    wrong: list[str] = []
    sys.excepthook = lambda kind, value, trace: wrong.append(f"an exception: {kind.__name__}: {value}")
    app = QApplication([])
    platform = QGuiApplication.platformName()
    print("platform", platform)
    if sys.platform == "win32" and platform != "windows":
        wrong.append(f"the platform is {platform}, not windows")
    files = sorted(p for p in (ROOT / "fomantic_qt").rglob("*") if p.suffix.lower() in SUFFIXES)
    if len(files) < 5:
        wrong.append(f"only {len(files)} font files found")
    for path in files:
        font_id = QFontDatabase.addApplicationFont(str(path))
        families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        raw = QRawFont(str(path), 14.0).isValid()
        print("font", path.name, "id", font_id, families, "raw", raw)
        if not families or not raw:
            wrong.append(f"{path.name} does not load")
    QFontDatabase.removeAllApplicationFonts()

    from fomantic_qt.checkbox import Checkbox
    log = Lines()
    logging.getLogger("fomantic_qt").addHandler(log)
    window = QWidget()
    layout = QVBoxLayout(window)
    boxes = {}
    for name, state in (("empty", Qt.CheckState.Unchecked), ("check", Qt.CheckState.Checked),
                        ("dash", Qt.CheckState.PartiallyChecked)):
        for enabled in (True, False):
            box = Checkbox(f"{name} {enabled}")
            box.setCheckState(state)
            box.setEnabled(enabled)
            layout.addWidget(box)
            boxes[name, enabled] = box
    window.show()
    for _ in range(20):
        app.processEvents()
    for (name, enabled), box in boxes.items():
        pixels = ink(box)
        print("checkbox", name, "enabled" if enabled else "disabled", "ink", pixels)
        if (pixels >= 8) != (name != "empty"):
            wrong.append(f"{name}, enabled={enabled}: {pixels} pixels of ink")
    wrong += [f"the log: {line}" for line in log.said]
    print("\n".join(f"WRONG {line}" for line in wrong) or "all fonts load, and the marks are painted")
    return bool(wrong)


if __name__ == "__main__":
    status = main()
    sys.stdout.flush()
    sys.exit(status)
