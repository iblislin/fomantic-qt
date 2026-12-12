# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The bundled fonts load on every platform.

Regression for 0.3.1: Qt on Windows cannot decode WOFF2 (``QFontDatabase.addApplicationFont``
returned -1 for the three ``LatoLatin-*.woff2`` of 0.3.0 while it loaded ``arial.ttf`` in the
same process), so a frozen Windows application could not start. The text font is now plain
TrueType, renamed "FQT Latin" (an OFL Modified Version may not keep the Reserved Font Name).

This module is self-contained (PySide6 and the library only, no harness, no reference install),
so the ``windows-latest`` job of ``.github/workflows/fonts.yml`` can run it alone.
"""

import hashlib
import importlib.util
import os
import struct
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "fomantic_qt"
LATO_DIR = PACKAGE / "assets" / "fonts" / "lato"
FONT_SUFFIXES = {".ttf", ".otf", ".ttc", ".woff", ".woff2", ".eot"}
SFNT_MAGICS = {b"\x00\x01\x00\x00": "TrueType", b"OTTO": "OpenType/CFF", b"ttcf": "collection"}
# WOFF1 (zlib) is not known to fail on Windows, and Fomantic's Checkbox icon font is stored
# unmodified, so it is the one file allowed to stay WOFF; test_checkbox_woff_loads says
# whether Qt loads it, on whatever platform runs the tests.
WOFF1_ALLOWED = {"assets/fonts/fomantic/Checkbox.woff"}
FAMILY = "FQT Latin"
STYLES = ("Regular", "Bold", "Italic")


def shipped_fonts() -> list[Path]:
    return sorted(p for p in PACKAGE.rglob("*") if p.suffix.lower() in FONT_SUFFIXES)


def container_problem(data: bytes, rel: str) -> str | None:
    """Why Qt may fail to load this file somewhere, or None. Only plain sfnt loads everywhere."""
    magic = data[:4]
    if magic in SFNT_MAGICS:
        return None
    if magic == b"wOFF" and rel in WOFF1_ALLOWED:
        return None
    return f"{rel}: starts with {magic!r}, not an sfnt (TrueType / OpenType) container"


def sfnt_names(data: bytes) -> dict[int, set[str]]:
    """{nameID: {strings}} of an sfnt's ``name`` table, read with struct (no fontTools)."""
    num_tables = struct.unpack(">H", data[4:6])[0]
    for i in range(num_tables):
        tag, _csum, offset, length = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        if tag == b"name":
            break
    else:
        raise AssertionError("no name table")
    table = data[offset:offset + length]
    count, string_offset = struct.unpack(">HH", table[2:6])
    out: dict[int, set[str]] = {}
    for i in range(count):
        platform, _enc, _lang, name_id, n, off = struct.unpack(
            ">6H", table[6 + 12 * i:18 + 12 * i])
        raw = table[string_offset + off:string_offset + off + n]
        out.setdefault(name_id, set()).add(
            raw.decode("utf-16-be") if platform in (0, 3) else raw.decode("latin-1"))
    return out


class ContainerFormatTest(unittest.TestCase):
    """Platform-independent: needs no Qt and no Windows."""

    def test_there_are_fonts_to_check(self):
        names = {p.name for p in shipped_fonts()}
        for style in STYLES:
            self.assertIn(f"FQTLatin-{style}.ttf", names)
        self.assertIn("Checkbox.woff", names)
        self.assertIn("NotoEmoji-subset.ttf", names)

    def test_every_shipped_font_is_an_sfnt_container_not_woff2(self):
        for path in shipped_fonts():
            rel = path.relative_to(PACKAGE).as_posix()
            with self.subTest(font=rel):
                self.assertIsNone(container_problem(path.read_bytes(), rel))

    def test_the_check_refuses_woff2_and_unlisted_woff(self):
        """The mutation: a WOFF2 put back (or any WOFF outside the allow list) is caught."""
        self.assertIsNotNone(container_problem(b"wOF2" + bytes(28), "assets/fonts/lato/x.ttf"))
        self.assertIsNotNone(container_problem(b"wOFF" + bytes(28), "assets/fonts/lato/x.ttf"))
        self.assertIsNotNone(container_problem(b"", "assets/fonts/lato/x.ttf"))
        self.assertIsNone(container_problem(b"\x00\x01\x00\x00" + bytes(8), "x.ttf"))
        self.assertIsNone(container_problem(b"OTTO" + bytes(8), "x.otf"))
        self.assertIsNone(
            container_problem(b"wOFF" + bytes(28), "assets/fonts/fomantic/Checkbox.woff"))

    def test_no_woff_allowance_is_stale(self):
        shipped = {p.relative_to(PACKAGE).as_posix() for p in shipped_fonts()}
        self.assertLessEqual(WOFF1_ALLOWED, shipped)


class RenamedFontTest(unittest.TestCase):
    """The Modified Version may not use the Reserved Font Name "Lato" as a font name."""

    def test_font_names_are_fqt_latin_and_never_contain_lato(self):
        for style in STYLES:
            with self.subTest(style=style):
                names = sfnt_names((LATO_DIR / f"FQTLatin-{style}.ttf").read_bytes())
                self.assertEqual(names[1], {FAMILY})
                self.assertEqual(names[2], {style})
                self.assertEqual(names[4], {f"{FAMILY} {style}"})
                self.assertEqual(names[6], {f"FQTLatin-{style}"})
                for name_id in (1, 2, 3, 4, 6, 16, 17, 21, 22):
                    for text in names.get(name_id, ()):
                        self.assertNotIn("lato", text.lower(), (name_id, text))

    def test_copyright_licence_and_modification_records_are_kept(self):
        for style in STYLES:
            with self.subTest(style=style):
                names = sfnt_names((LATO_DIR / f"FQTLatin-{style}.ttf").read_bytes())
                for name_id in (0, 13):
                    self.assertTrue(
                        all("Lukasz Dziedzic" in t and "SIL Open Font License" in t
                            for t in names[name_id]), name_id)
                self.assertEqual(names[14], {"http://scripts.sil.org/OFL"})
                self.assertTrue(all("Modified Version of Lato 2.015" in t for t in names[10]))

    def test_the_files_are_the_ones_tools_vendor_lato_pins(self):
        spec = importlib.util.spec_from_file_location("vendor_lato",
                                                      ROOT / "tools" / "vendor_lato.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        for style, (_woff2, ttf) in tool.FACES.items():
            with self.subTest(style=style):
                got = hashlib.sha256((LATO_DIR / f"FQTLatin-{style}.ttf").read_bytes()).hexdigest()
                self.assertEqual(got, ttf)


class QtLoadsTheFontsTest(unittest.TestCase):
    """Run on the platform that matters: Qt must register what the library ships."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def test_load_fonts_and_load_italic_register_one_family_with_three_styles(self):
        from PySide6.QtGui import QFontDatabase

        from fomantic_qt import fonts
        self.assertEqual(fonts.load_fonts(), FAMILY)
        self.assertEqual(fonts.load_italic(), FAMILY)
        self.assertEqual(fonts.load_italic(), FAMILY)        # idempotent
        self.assertIn(FAMILY, QFontDatabase.families())
        styles = set(QFontDatabase.styles(FAMILY))
        for style in STYLES:
            self.assertIn(style, styles, sorted(styles))

    def test_every_lato_file_loads_by_path_and_from_memory(self):
        from PySide6.QtGui import QFontDatabase
        for style in STYLES:
            path = LATO_DIR / f"FQTLatin-{style}.ttf"
            with self.subTest(style=style):
                font_id = QFontDatabase.addApplicationFont(str(path))
                self.assertGreaterEqual(font_id, 0, f"Qt could not load {path} by path")
                self.assertEqual(QFontDatabase.applicationFontFamilies(font_id), [FAMILY])
                font_id = QFontDatabase.addApplicationFontFromData(path.read_bytes())
                self.assertGreaterEqual(font_id, 0, f"Qt could not load {path} from memory")

    def test_the_bundled_family_draws_with_its_own_metrics(self):
        from PySide6.QtGui import QFont, QFontMetricsF

        from fomantic_qt import fonts
        font = QFont(fonts.load_fonts())
        font.setPixelSize(14)
        font.setStyleStrategy(QFont.StyleStrategy.NoFontMerging)
        self.assertEqual(font.family(), FAMILY)
        self.assertGreater(QFontMetricsF(font).horizontalAdvance("Hamburgefonstiv"), 50.0)

    def test_noto_emoji_loads(self):
        from PySide6.QtGui import QFontDatabase
        font_id = QFontDatabase.addApplicationFont(
            str(PACKAGE / "noto" / "emoji" / "NotoEmoji-subset.ttf"))
        self.assertGreaterEqual(font_id, 0)

    def test_checkbox_woff_loads(self):
        """Reported separately: whether WOFF1 loads on this platform (Windows is the question)."""
        from PySide6.QtGui import QFontDatabase
        path = PACKAGE / "assets" / "fonts" / "fomantic" / "Checkbox.woff"
        font_id = QFontDatabase.addApplicationFont(str(path))
        self.assertGreaterEqual(font_id, 0, f"Qt could not load {path}")
        self.assertIn("Checkbox", QFontDatabase.applicationFontFamilies(font_id))


if __name__ == "__main__":
    unittest.main()
