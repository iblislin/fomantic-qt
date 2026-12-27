# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The checkbox's glyph font is Fomantic's own: each table byte for byte, in a TrueType container (#110)."""

import hashlib
import importlib.util
import struct
import unittest

from PySide6.QtGui import QFont, QPainterPath, QRawFont

from fomantic_qt import checkbox
from fomantic_qt.checkbox import CHECK_FONT as FONT
from harness import paths, qt_driver


def vendor():
    spec = importlib.util.spec_from_file_location("vendor_checkbox", paths.ROOT / "tools" / "vendor_checkbox.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def tables(ttf: bytes) -> dict[bytes, bytes]:
    """{tag: content} of a TrueType file (read here, not by the tool that wrote it)."""
    entries = (struct.unpack(">4s3I", ttf[12 + 16 * i:28 + 16 * i]) for i in range(struct.unpack(">H", ttf[4:6])[0]))
    return {tag: ttf[offset:offset + length] for tag, _checksum, offset, length in entries}


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class CheckboxFontTest(unittest.TestCase):
    def test_each_table_equals_that_of_the_dist_css_data_uri(self):
        """Outlines, metrics and the character map are in the tables."""
        tool = vendor()
        woff = tool.woff_of((paths.FOMANTIC / "dist" / "components" / "checkbox.css").read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(woff).hexdigest(), tool.WOFF_SHA256)
        mine, theirs = tables(FONT.read_bytes()), {tag: data for tag, (_, data) in tool.tables_of(woff).items()}
        self.assertLessEqual({b"glyf", b"loca", b"cmap", b"hmtx", b"hhea", b"head", b"maxp"}, set(mine))
        self.assertEqual(mine, theirs)
        self.assertEqual(tool.convert(woff), FONT.read_bytes())


class OutlineTest(unittest.TestCase):
    def test_the_outlines_are_those_of_the_font(self):
        qt_driver.app()
        em = checkbox._EM
        raw = QRawFont(str(FONT), float(em), QFont.HintingPreference.PreferNoHinting)
        self.assertEqual((raw.ascent(), raw.descent()), (checkbox._ASCENT, checkbox._DESCENT))
        for mark, (glyph, _) in checkbox.GLYPHS.items():
            with self.subTest(mark):
                index = raw.glyphIndexesForString(glyph)
                self.assertEqual(raw.advancesForGlyphIndexes(index)[0].x(), checkbox.OUTLINES[mark][0])
                font, mine = raw.pathForGlyph(index[0]), checkbox._outline(mark, em)
                self.assertGreater(font.elementCount(), 20)
                a, b = (self.area(path) for path in (font, mine))
                self.assertEqual(font.boundingRect(), mine.boundingRect())
                self.assertEqual(a, b)

    @staticmethod
    def area(path: QPainterPath) -> list[bool]:
        return [path.contains(path.boundingRect().topLeft() + type(path.boundingRect().topLeft())(x, y))
                for x in range(3, 900, 17) for y in range(3, 700, 17)]


class SplitStateTest(unittest.TestCase):
    def test_composite_states(self):
        from fomantic_qt.checkbox import split_state
        self.assertEqual(split_state("default"), ("unchecked", "default"))
        self.assertEqual(split_state("checked"), ("checked", "default"))
        self.assertEqual(split_state("checked-hover"), ("checked", "hover"))
        self.assertEqual(split_state("indeterminate-focus"), ("indeterminate", "focus"))
        self.assertEqual(split_state("checked-disabled"), ("checked", "disabled"))


if __name__ == "__main__":
    unittest.main()
