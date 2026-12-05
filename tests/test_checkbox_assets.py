# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The checkbox's glyph font is Fomantic's own, byte for byte."""

import base64
import re
import unittest

from harness import paths

FONT = paths.ROOT / "fonts" / "fomantic" / "Checkbox.woff"


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class CheckboxFontTest(unittest.TestCase):
    def test_bundled_font_equals_the_dist_css_data_uri(self):
        css = (paths.FOMANTIC / "dist" / "components" / "checkbox.css").read_text()
        m = re.search(r'font-family: Checkbox;\s*src: url\("data:application/font-woff;'
                      r'base64,([^"]+)"\)', css)
        self.assertIsNotNone(m, "checkbox.css no longer embeds the Checkbox font")
        self.assertEqual(FONT.read_bytes(), base64.b64decode(m.group(1)))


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
