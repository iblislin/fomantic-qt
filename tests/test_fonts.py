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
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "fomantic_qt"
LATO_DIR = PACKAGE / "assets" / "fonts" / "lato"
FONT_SUFFIXES = {".ttf", ".otf", ".ttc", ".woff", ".woff2", ".eot"}
SFNT_MAGICS = {b"\x00\x01\x00\x00": "TrueType", b"OTTO": "OpenType/CFF", b"ttcf": "collection",
               b"true": "TrueType (Apple)"}
FAMILY = "FQT Latin"
STYLES = ("Regular", "Bold", "Italic")


def shipped_fonts() -> list[Path]:
    return sorted(p for p in PACKAGE.rglob("*") if p.suffix.lower() in FONT_SUFFIXES)


def container_problem(data: bytes, rel: str) -> str | None:
    """Why Qt may fail to load this file somewhere, or None. Only plain sfnt loads everywhere."""
    magic = data[:4]
    if magic in SFNT_MAGICS:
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
        self.assertIn("Checkbox.ttf", names)
        self.assertIn("NotoEmoji-subset.ttf", names)

    def test_every_shipped_font_is_an_sfnt_container_not_woff(self):
        """0.25.0 had a WOFF 1 file: Qt on Windows did not load it, and a tick ended the program (#110)."""
        for path in shipped_fonts():
            rel = path.relative_to(PACKAGE).as_posix()
            with self.subTest(font=rel):
                self.assertIsNone(container_problem(path.read_bytes(), rel))

    def test_the_check_refuses_each_woff(self):
        """The mutation: a WOFF2 or a WOFF put back is caught."""
        self.assertIsNotNone(container_problem(b"wOF2" + bytes(28), "assets/fonts/lato/x.ttf"))
        self.assertIsNotNone(container_problem(b"wOFF" + bytes(28), "assets/fonts/lato/x.ttf"))
        self.assertIsNotNone(container_problem(b"", "assets/fonts/lato/x.ttf"))
        self.assertIsNone(container_problem(b"\x00\x01\x00\x00" + bytes(8), "x.ttf"))
        self.assertIsNone(container_problem(b"OTTO" + bytes(8), "x.otf"))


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
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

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

    def test_every_shipped_font_loads(self):
        from PySide6.QtGui import QFontDatabase
        for path in shipped_fonts():
            with self.subTest(font=path.name):
                font_id = QFontDatabase.addApplicationFont(str(path))
                self.assertGreaterEqual(font_id, 0, f"Qt could not load {path}")
                self.assertEqual(len(QFontDatabase.applicationFontFamilies(font_id)), 1)


class NoFontLoadsTest(unittest.TestCase):
    """Qt loads no font of the library (as Checkbox.woff on Windows, #110): nothing raises, a check and a
    dash are drawn all the same, and the log has one line for each file."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from fomantic_qt import checkbox, emoji, fonts
        from fomantic_qt._box import Memo
        for module, name, value in ((fonts, "_loaded", {}), (fonts, "_family", None),
                                    (fonts, "_italic_loaded", False), (checkbox, "CHECK_FONT", checkbox.CHECK_FONT)):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.assertTrue(emoji)
        Memo.clear_all()
        self.addCleanup(Memo.clear_all)

    @staticmethod
    def no_font():
        from fomantic_qt import fonts
        database = mock.Mock()
        database.addApplicationFont.return_value = -1
        return mock.patch.object(fonts, "QFontDatabase", database)

    @staticmethod
    def picture(state, enabled: bool = True, ratio: float = 1.0):
        """The 17 px box of a Checkbox in that state, without its border."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QImage

        from fomantic_qt.checkbox import Checkbox
        box = Checkbox("")
        box.setCheckState(state)
        box.setEnabled(enabled)
        for track in box.tracks():
            track.anim.setCurrentTime(track.anim.duration())
        box.resize(box.sizeHint())
        img = QImage(box.size() * ratio, QImage.Format.Format_RGB32)
        img.setDevicePixelRatio(ratio)
        img.fill(Qt.GlobalColor.white)
        box.render(img, QPoint(0, 0))
        img.setDevicePixelRatio(1.0)
        side = round(13 * ratio)
        return img.copy(round(2 * ratio), round(2 * ratio), side, side)

    @staticmethod
    def greys(img) -> list[int]:
        return [255 - img.pixelColor(x, y).lightness() for y in range(img.height()) for x in range(img.width())]

    def test_a_check_and_a_dash_are_drawn_without_the_font(self):
        from PySide6.QtCore import Qt
        states = (Qt.CheckState.Checked, Qt.CheckState.PartiallyChecked)
        for ratio in (1.0, 2.0):
            cases = [(state, enabled) for state in states for enabled in (True, False)]
            with_font = [self.greys(self.picture(*case, ratio)) for case in cases]
            from fomantic_qt import fonts
            fonts._loaded.clear()
            with self.no_font(), self.assertLogs("fomantic_qt", "WARNING") as said:
                without = [self.greys(self.picture(*case, ratio)) for case in cases]
                empty = self.greys(self.picture(Qt.CheckState.Unchecked, True, ratio))
            fonts._loaded.clear()
            self.assertEqual(sum(empty), 0)
            for case, a, b in zip(cases, with_font, without, strict=True):
                with self.subTest(case=case, ratio=ratio):
                    self.assertGreater(max(b), 200 if case[1] else 100)
                    # the shape of the glyph: the same ink, at the same place
                    self.assertLess(sum(abs(x - y) for x, y in zip(a, b)) / sum(a), 0.25)
            mine = [line for line in said.output if "Checkbox.ttf" in line]
            self.assertEqual(len(mine), 1, said.output)

    def test_no_text_raises(self):
        from fomantic_qt import fonts
        from fomantic_qt._box import font
        with self.no_font(), self.assertLogs("fomantic_qt", "WARNING") as said:
            for _ in range(3):
                self.assertEqual((fonts.load_fonts(), fonts.load_italic()), (FAMILY, FAMILY))
                self.assertEqual(font(14.0, 400).pixelSize(), 14)
        self.assertEqual(sorted(name for name in ("Regular", "Bold", "Italic")
                                for line in said.output if f"FQTLatin-{name}.ttf" in line),
                         ["Bold", "Italic", "Regular"], said.output)

    def test_no_emoji_raises(self):
        from PySide6.QtCore import QPointF

        from fomantic_qt import emoji
        with mock.patch.object(emoji, "FONT_FILE", Path("no-such-font.ttf")), \
                self.assertLogs("fomantic_qt", "WARNING") as said:
            for side in (14.0, 20.0):
                self.assertTrue(emoji.glyph_path("smile", side, QPointF(9, 9)).isEmpty())
        self.assertEqual(len(said.output), 1, said.output)

    def test_no_picture_of_a_flag_raises(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QImage

        from fomantic_qt import flag
        caches = (flag._bitmap, flag.render)
        for cache in caches:
            cache.cache_clear()
            self.addCleanup(cache.cache_clear)
        with mock.patch.object(flag, "FLAG_DIR", Path("no-such-folder")), \
                self.assertLogs("fomantic_qt", "WARNING") as said:
            for size in ("small", "big", "big"):
                w = flag.Flag("tw", size)
                w.resize(w.sizeHint())
                img = QImage(w.size(), QImage.Format.Format_RGB32)
                img.fill(Qt.GlobalColor.white)
                w.render(img, QPoint(0, 0))
                self.assertTrue(flag.render("tw", 30, 20).pixelColor(15, 10).alpha() == 0)
        self.assertEqual(len(said.output), 1, said.output)
        self.assertIn("tw.png", said.output[0])


if __name__ == "__main__":
    unittest.main()
