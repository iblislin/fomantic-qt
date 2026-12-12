# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The bundled Noto assets, their pins and attributions, and the Lato Italic face."""

import hashlib
import importlib.util
import unittest
from pathlib import Path

from harness import gallery, paths

ROOT = Path(__file__).resolve().parent.parent


def vendor_tool():
    spec = importlib.util.spec_from_file_location("vendor_noto", ROOT / "tools" / "vendor_noto.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class VendorToolTest(unittest.TestCase):
    def setUp(self):
        self.tool = vendor_tool()

    def test_every_source_is_pinned_to_a_commit_or_tag_and_a_sha256(self):
        for name, (url, digest) in self.tool.SOURCES.items():
            with self.subTest(name=name):
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
                self.assertTrue(url.startswith("https://raw.githubusercontent.com/"), url)
                self.assertNotIn("/main/", url)      # never a moving branch
                self.assertNotIn("/master/", url)

    def test_the_names_to_vendor_are_the_librarys_own(self):
        from fomantic_qt import _noto_names
        self.assertEqual(self.tool.EMOJI, _noto_names.EMOJI)
        self.assertEqual(self.tool.FLAGS, _noto_names.FLAG_CODES)

    def test_a_flag_the_font_lacks_is_refused_not_skipped(self):
        with self.assertRaises(SystemExit):
            self.tool.letter_pair("zz", {chr(0x1F1E6 + i): f"g{i}" for i in range(26)}, {})


class BundledLicenceTest(unittest.TestCase):
    def setUp(self):
        self.tool = vendor_tool()

    def test_licence_texts_are_the_upstream_files_byte_for_byte(self):
        noto = ROOT / "fomantic_qt" / "noto"
        for bundled, source in ((noto / "emoji" / "OFL.txt", "NotoEmoji-OFL.txt"),
                                (noto / "flags" / "LICENSE_NotoColorEmoji.txt",
                                 "NotoColorEmoji-LICENSE.txt"),
                                (noto / "flags" / "LICENSE_region-flags.txt",
                                 "region-flags-LICENSE.txt")):
            with self.subTest(file=bundled.name):
                self.assertEqual(sha256(bundled), self.tool.SOURCES[source][1])

    def test_the_licences_are_the_ones_the_spec_and_notice_say(self):
        noto = ROOT / "fomantic_qt" / "noto"
        for name in ("emoji/OFL.txt", "flags/LICENSE_NotoColorEmoji.txt"):
            text = (noto / name).read_text()
            self.assertIn("SIL OPEN FONT LICENSE Version 1.1", text)
            self.assertNotRegex(text, r"(?m)^Copyright .* with Reserved Font Name")
        self.assertIn("public domain", (noto / "flags" / "LICENSE_region-flags.txt")
                      .read_text().lower())

    def test_notice_attributes_every_bundled_file_and_names_its_pin(self):
        notice = (ROOT / "NOTICE").read_text()
        for needle in ("fomantic_qt/noto/emoji/NotoEmoji-subset.ttf", "fomantic_qt/noto/emoji/OFL.txt",
                       "fomantic_qt/noto/flags/", "LICENSE_NotoColorEmoji.txt",
                       "LICENSE_region-flags.txt", "SIL Open Font License",
                       "tools/vendor_noto.py",
                       "fomantic_qt/assets/fonts/lato/FQTLatin-Italic.ttf",
                       self.tool.FONTS_COMMIT, self.tool.EMOJI_COMMIT,
                       "743e1f4a92b7d2dac49d7e6af509af63a71f0b45", "CC-BY 4.0"):
            with self.subTest(needle=needle):
                self.assertIn(needle, notice)

    def test_the_spec_records_the_same_pins(self):
        spec = (ROOT / "docs" / "acceptance-spec.md").read_text()
        for pin in (self.tool.FONTS_COMMIT, self.tool.EMOJI_COMMIT, self.tool.EMOJI_TAG):
            self.assertIn(pin, spec)

    def test_the_bundled_files_are_not_a_fetched_or_moving_copy(self):
        """Nothing at run time reaches the network: no module imports an http client."""
        for name in ("emoji.py", "flag.py", "_inline_glyph.py", "_noto_names.py"):
            text = (ROOT / "fomantic_qt" / name).read_text()
            self.assertNotRegex(text, r"urllib|requests|http\.client|cdn\.jsdelivr")


class LatoItalicTest(unittest.TestCase):
    def test_the_italic_file_is_the_one_the_reference_page_loads(self):
        """The Qt side's FQTLatin-Italic.ttf is the pinned conversion of the very WOFF2 the
        reference page loads (tools/vendor_lato.py --verify proves the tables equal)."""
        rows = {r["qt"]: r for r in gallery.verify_fonts()}
        self.assertIn("FQTLatin-Italic.ttf", rows)
        self.assertTrue(rows["FQTLatin-Italic.ttf"]["equal"])
        self.assertEqual(rows["FQTLatin-Italic.ttf"]["browser"],
                         "dist/themes/default/assets/fonts/LatoLatin-Italic.woff2")
        self.assertEqual(sha256(paths.FONTS / "FQTLatin-Italic.ttf"),
                         rows["FQTLatin-Italic.ttf"]["qt_sha256"])

    def test_the_italic_face_registers_into_the_one_text_family(self):
        from harness import qt_driver
        qt_driver.app()
        from fomantic_qt import fonts
        self.assertEqual(fonts.load_italic(), fonts.load_fonts())
        self.assertEqual(fonts.load_italic(), fonts.load_fonts())     # idempotent

    def test_italic_advances_differ_from_regular_ones(self):
        from harness import qt_driver
        qt_driver.app()
        from PySide6.QtGui import QFontMetricsF

        from fomantic_qt._box import font
        from fomantic_qt._inline_glyph import italic_font
        nbsp = "\N{NO-BREAK SPACE}"
        self.assertEqual(QFontMetricsF(font(14, 400, True)).horizontalAdvance(nbsp), 4.0)
        self.assertEqual(QFontMetricsF(italic_font(14, True)).horizontalAdvance(nbsp), 3.0)


if __name__ == "__main__":
    unittest.main()
