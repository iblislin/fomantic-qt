# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A component that Fomantic-UI has does what Fomantic-UI does (#90). Fomantic-UI 2.9.4 does not know the
setting for less motion of the system, so such a component does not read it. A thing that Fomantic-UI does
not have can read it."""

import pathlib
import re
import unittest

import fomantic_qt
from harness import paths

ROOT = pathlib.Path(fomantic_qt.__file__).parent
ASKS = re.compile(r"\b(reduced_motion|on_motion_change|motionPreference\w*)\b")

# (file: what in it is not Fomantic's)
OURS = {
    "_endless.py": "the two functions themselves",
    "menu.py": "the glide of the active item, and the dot on an item",
    "contrib/striped_progress.py": "the bar with stripes",
}


class LessMotionTest(unittest.TestCase):
    def test_only_what_is_not_fomantics_asks_for_the_setting(self):
        found = {f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*.py")
                 if ASKS.search(f.read_text(encoding="utf-8"))}
        self.assertEqual(found, set(OURS))

    @unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
    def test_fomantic_does_not_know_the_setting(self):
        """If a later version of Fomantic does, this library follows it."""
        files = [f for f in (paths.FOMANTIC / "dist").rglob("*") if f.suffix in (".css", ".js")]
        texts = [f.read_text(encoding="utf-8", errors="replace") for f in files]
        self.assertGreater(sum("@media" in text for text in texts), 10, "control: the files are read")
        self.assertFalse([f.name for f, text in zip(files, texts) if "prefers-reduced" in text])


if __name__ == "__main__":
    unittest.main()
