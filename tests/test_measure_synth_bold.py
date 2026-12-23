# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``tools/measure_synth_bold.py`` works, and each of its checks can fail (issue #28).

It is made for the platforms where nobody has measured the synthesised bold. Here, with FreeType,
the answers are known (tests/test_synth_bold.py compares them with the browser), so this is the
control of the instrument."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtGui import QFont, QRawFont

TOOL = Path(__file__).resolve().parents[1] / "tools" / "measure_synth_bold.py"


@unittest.skipUnless(sys.platform == "linux", "the known answers are those of FreeType on Linux; "
                     "on another platform run tools/measure_synth_bold.py and keep its output")
class ToolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()
        spec = importlib.util.spec_from_file_location("measure_synth_bold", TOOL)
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)
        cls.tool.register()

    def broken(self, px: int = 14) -> set[str]:
        from fomantic_qt import _box, _synth_bold
        _synth_bold.clear(), _box.Memo.clear_all()
        self.addCleanup(_synth_bold.clear)
        return {name for name, holds in self.tool.measure_size(px)["checks"].items() if not holds}

    def test_all_the_checks_hold_here(self):
        report = self.tool.measure()
        self.assertEqual(self.tool.failures(report), [])
        self.assertEqual([row["px"] for row in report["sizes"]], list(self.tool.SIZES))
        self.assertEqual(len(report["sizes"][0]["checks"]), 6)

    def test_a_face_that_is_not_found_again(self):
        from fomantic_qt import _synth_bold
        with mock.patch.object(_synth_bold, "_regular", lambda raw, f: None):
            self.assertLessEqual({"regular", "outline", "width"}, self.broken())

    def test_an_engine_that_gives_no_tables(self):
        from fomantic_qt import _synth_bold
        with mock.patch.object(_synth_bold, "_table", lambda raw, tag: b""):
            self.assertIn("tables", self.broken())

    def test_a_regular_face_that_the_engine_made_bold(self):
        from fomantic_qt import _synth_bold
        original = _synth_bold._regular

        def emboldened(raw, f):
            g = QFont(original(raw, f).familyName())
            g.setPixelSize(f.pixelSize())
            g.setBold(True)
            return QRawFont.fromFont(g)
        with mock.patch.object(_synth_bold, "_regular", emboldened):
            self.assertLessEqual({"outline", "width"}, self.broken())

    def test_another_pen(self):
        from fomantic_qt import _synth_bold
        with mock.patch.object(_synth_bold, "pen_em", lambda px: 1 / 12):
            self.assertEqual(self.broken(), {"ink"})

    def test_a_real_bold_that_is_not_seen(self):
        from fomantic_qt import _synth_bold
        with mock.patch.object(_synth_bold, "_own_weight", lambda raw: 400):
            self.assertIn("real bold", self.broken())


if __name__ == "__main__":
    unittest.main()
