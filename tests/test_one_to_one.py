# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The library does what Fomantic-UI does. Fomantic-UI 2.9.4 does not know the setting of the system for
less motion, so no file of the library reads it: not a component of Fomantic (#90), and not an effect of
our own (#93)."""

import pathlib
import re
import unittest

import fomantic_qt
from harness import paths

ROOT = pathlib.Path(fomantic_qt.__file__).parent
# (a name of code, not the words "reduced motion" in a text)
ASKS = re.compile(r"reduced_?motion|on_motion_change|motion_?preference|prefers-reduced", re.IGNORECASE)


class LessMotionTest(unittest.TestCase):
    def test_no_file_of_the_library_reads_the_setting(self):
        files = sorted(ROOT.rglob("*.py"))
        self.assertIn(ROOT / "contrib" / "striped_progress.py", files, "control: the files are found")
        self.assertEqual([f.relative_to(ROOT).as_posix() for f in files
                          if ASKS.search(f.read_text(encoding="utf-8"))], [])

    @unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
    def test_fomantic_does_not_know_the_setting(self):
        """If a later version of Fomantic does, this library follows it."""
        files = [f for f in (paths.FOMANTIC / "dist").rglob("*") if f.suffix in (".css", ".js")]
        texts = [f.read_text(encoding="utf-8", errors="replace") for f in files]
        self.assertGreater(sum("@media" in text for text in texts), 10, "control: the files are read")
        self.assertFalse([f.name for f, text in zip(files, texts) if "prefers-reduced" in text])


if __name__ == "__main__":
    unittest.main()
