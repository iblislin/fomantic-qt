# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Lengths Fomantic writes in CSS px stay px under configure(em_px=...); em/rem lengths follow.

A browser scales `em` and `rem` with the root font size and leaves `px` alone: a 1 px border
stays one device pixel and a shadow keeps its offsets. The token tables hold every length
resolved to px at the 14-px design, so the unit a value was written in is carried by a mark
(``fomantic_qt._css.CssPx``) that each module applies with ``mark_px``. Which tokens are px is
not decided here by hand: ``TokenUnitsTest`` asks lessc for every token of every harness
component and holds the marks to its answer.
"""

from __future__ import annotations

import os
import re
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from harness import paths  # noqa: E402

from tests.test_configure import _run  # noqa: E402

# px tokens that are the root font size itself: `@emSize`, and the site `@fontSize` a segment
# names for its text (segment.css writes `font-size: 1rem`). They follow the root.
ROOT_NAMES = {"emSize", "fontSize"}


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class TokenUnitsTest(unittest.TestCase):
    """Every token lessc resolves to a px length (and nothing else) is marked CssPx."""

    def test_the_marks_are_the_px_tokens_lessc_reports(self):
        from fomantic_qt._css import CssPx
        from harness.registry import discover
        from harness.tier1_tokens import resolve_less
        checked = 0
        for name, comp in discover().items():
            specs = [s for s in comp.token_specs if s.kind in ("length", "shadow", "text")]
            if not specs:
                continue
            raw = resolve_less([s.name for s in specs], comp.fomantic_type, comp.fomantic_name)
            want = set()
            for s in specs:
                units = set(re.findall(r"[\d.](px|em|rem)\b", raw[s.name]))
                if units == {"px"} and s.name not in ROOT_NAMES:
                    want.add(s.name)
            tokens = comp.qt_tokens()
            got = {k for k, v in tokens.items() if isinstance(v, CssPx)}
            with self.subTest(name):
                self.assertEqual(sorted(got - want), [], "marked px but lessc says em/rem")
                self.assertEqual(sorted(want - got), [], "px in Fomantic but not marked")
            checked += len(want)
        self.assertGreater(checked, 100)      # the corpus: every component's px tokens


class CssPxTest(unittest.TestCase):
    def test_the_mark_survives_taking_a_value_apart(self):
        from fomantic_qt._css import CssPx
        v = CssPx(" 0px 1px 2px 0px rgba(0, 0, 0, 0.1) ")
        self.assertTrue(all(isinstance(p, CssPx) for p in v.strip().split()))
        self.assertIsInstance(v.strip()[:-2], CssPx)
        self.assertIsInstance(v.partition("rgba")[0], CssPx)
        self.assertEqual(v, " 0px 1px 2px 0px rgba(0, 0, 0, 0.1) ")   # still the same text

    def test_at_the_defaults_both_kinds_are_the_token_value(self):
        from fomantic_qt._css import CssPx, px
        self.assertEqual(px(CssPx("1px")), 1.0)
        self.assertEqual(px("11px"), 11.0)


class ConfiguredPxTest(unittest.TestCase):
    """configure(em_px=17) in a fresh interpreter."""

    @classmethod
    def setUpClass(cls):
        cls.got = _run("""
            import fomantic_qt
            fomantic_qt.configure(em_px=17.0)
            from PySide6.QtCore import QPoint
            from PySide6.QtGui import QColor, QImage, QPainter
            from fomantic_qt import button, segment
            from fomantic_qt._css import CssPx, px

            def probe(b):
                b.resize(b.sizeHint())
                img = QImage(b.size(), QImage.Format.Format_ARGB32)
                img.fill(QColor("white"))
                b.render(img, QPoint(0, 0))
                y = img.height() // 2
                row = [img.pixelColor(x, y).getRgb()[:3] for x in range(img.width())]
                first = next(i for i, c in enumerate(row) if c != (255, 255, 255))
                return {"first": first, "edge": row[first], "next": row[first + 1],
                        "inside": row[first + 4]}

            b = button.Button("OK", "basic")
            seg = segment.resolve("default")
            raised = segment.resolve("raised")
            print(json.dumps({
                "probe": probe(b),
                "border": button._px("basicBorderSize"),
                "vpad": button._px("verticalPadding"),
                "seg_shadow": [seg.box.shadows[0].y, seg.box.shadows[0].blur],
                "raised": [[s.y, s.blur] for s in raised.box.shadows],
                "seg_border": seg.box.border_width[0],
                "seg_pad": seg.box.padding[0],
                "plain": px("1px"), "marked": px(CssPx("1px")),
            }))
            """)

    def test_a_basic_buttons_border_is_one_whole_pixel(self):
        p = self.got["probe"]
        self.assertEqual(self.got["border"], 1.0)
        self.assertNotEqual(p["edge"], p["inside"])
        self.assertEqual(p["next"], p["inside"], p)   # the ring does not bleed inward

    def test_a_segments_shadow_keeps_its_css_px(self):
        self.assertEqual(self.got["seg_shadow"], [1.0, 2.0])     # 0 1px 2px 0
        self.assertEqual(self.got["raised"], [[2.0, 4.0], [2.0, 10.0]])
        self.assertEqual(self.got["seg_border"], 1.0)

    def test_em_lengths_still_follow_the_root(self):
        self.assertAlmostEqual(self.got["vpad"], 11.0 * 17 / 14, places=6)
        self.assertAlmostEqual(self.got["seg_pad"], 14.0 * 17 / 14, places=6)
        self.assertAlmostEqual(self.got["plain"], 17 / 14, places=6)
        self.assertEqual(self.got["marked"], 1.0)


if __name__ == "__main__":
    unittest.main()
