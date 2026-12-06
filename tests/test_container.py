# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.container: `.ui.container` flattened from container.css 2.9.4.

The harness compares one viewport (a large monitor); the other breakpoints are
pinned here against the pinned dist CSS itself.
"""

import re
import unittest

from fomantic_qt import container
from fomantic_qt._textflow import lu_floor
from harness import paths

AVAIL = 2000.0   # the containing block's width in the breakpoint tests (wider than any container)


def media_blocks(css: str) -> list[tuple[str, str]]:
    """[(media condition, body)] of every top-level @media block."""
    out = []
    for m in re.finditer(r"@media ([^{]+)\{", css):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append((m.group(1).strip(), css[m.end():i - 1]))
    return out


def rule(body: str, selector: str) -> dict[str, str]:
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", body)
    assert m, selector
    return dict(re.findall(r"([\w-]+):\s*([^;]+);", m.group(1)))


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class ContainerCssTest(unittest.TestCase):
    """The library's widths against container.css, breakpoint by breakpoint."""

    @classmethod
    def setUpClass(cls):
        cls.css = (paths.FOMANTIC / "dist" / "components" / "container.css").read_text()
        cls.blocks = media_blocks(cls.css)

    def _bounds(self, cond: str) -> tuple[float, float]:
        lo = re.search(r"min-width:\s*([\d.]+)px", cond)
        hi = re.search(r"max-width:\s*([\d.]+)px", cond)
        return (float(lo.group(1)) if lo else 0.0, float(hi.group(1)) if hi else 1e9)

    def test_four_breakpoints_and_their_names(self):
        wide_blocks = [(c, b) for c, b in self.blocks if ".wide.container" in b]
        plain_blocks = [(c, b) for c, b in self.blocks
                        if ".ui.ui.ui.container:not(.fluid)" in b]
        self.assertEqual(len(plain_blocks), 4)
        self.assertEqual(len(wide_blocks), 3)   # no `wide` rule on a mobile screen
        names = ["mobile", "tablet", "computer", "largeMonitor"]
        for (cond, _), name in zip(plain_blocks, names):
            lo, hi = self._bounds(cond)
            for vw in (lo, (lo + min(hi, lo + 100)) / 2, hi):
                self.assertEqual(container.breakpoint(vw), name, f"{vw} in {cond}")

    def test_container_widths_equal_the_css(self):
        for cond, body in self.blocks:
            if ".ui.ui.ui.container:not(.fluid)" not in body:
                continue
            lo, hi = self._bounds(cond)
            vw = min(hi, lo + 50)
            decl = rule(body, ".ui.ui.ui.container:not(.fluid)")
            s = container.resolve(available_width=AVAIL, viewport_width=vw)
            if decl["width"] == "auto":   # mobile: the margins are 1em, the width what is left
                self.assertEqual((s.margin_left, s.margin_right), (14.0, 14.0))
                self.assertEqual(s.width, AVAIL - 28.0)
            else:
                self.assertEqual(s.width, float(decl["width"][:-2]), cond)
                self.assertEqual(decl["margin-left"], "auto")
                self.assertEqual(s.margin_left + s.width + s.margin_right, AVAIL)

    def test_wide_widths_equal_the_css(self):
        for cond, body in self.blocks:
            if ".wide.container" not in body:
                continue
            lo, hi = self._bounds(cond)
            s = container.resolve(wide=True, available_width=3000.0, viewport_width=lo)
            css_width = float(rule(body, ".ui.ui.ui.wide.container")["width"][:-2])
            self.assertEqual(s.width, lu_floor(css_width), cond)   # a length is whole 1/64 px

    def test_the_other_rules_equal_the_css(self):
        text = rule(self.css, ".ui.text.container")
        s = container.resolve(text_container=True)
        self.assertEqual(text["max-width"], s.max_width)
        self.assertEqual(float(text["line-height"]) * s.font_px, s.line_height)
        self.assertAlmostEqual(float(text["font-size"][:-3]) * 14.0, s.font_px, places=3)
        self.assertEqual(rule(self.css, ".ui.fluid.container")["width"], "100%")
        self.assertEqual(rule(self.css, ".ui.container")["max-width"], "100%")
        for align, css_value in (("left", "left"), ("center", "center"), ("right", "right"),
                                 ("justified", "justify")):
            sel = (".ui.justified.container" if align == "justified"
                   else f'.ui[class*="{align} aligned"].container')
            self.assertEqual(rule(self.css, sel)["text-align"], css_value)
            self.assertEqual(container.resolve(align=align).text_align, css_value)
        self.assertEqual(rule(self.css, ".ui.justified.container")["hyphens"], "auto")


class ContainerStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_large_monitor_is_centred_in_its_block(self):
        s = container.resolve()
        self.assertEqual((s.width, s.margin_left, s.margin_right), (1127.0, 121.0, 121.0))
        self.assertEqual((s.max_width, s.font_px, s.text_align, s.hyphens),
                         ("100%", 14.0, "start", "manual"))

    def test_fluid_fills_the_block_and_has_no_margins(self):
        s = container.resolve(fluid=True)
        self.assertEqual((s.width, s.margin_left, s.margin_right), (1369.0, 0.0, 0.0))
        # fluid wins over a viewport that would give a mobile gutter too
        m = container.resolve(fluid=True, viewport_width=400.0)
        self.assertEqual((m.width, m.margin_left), (1369.0, 0.0))

    def test_text_container_is_capped_at_700_and_16px(self):
        s = container.resolve(text_container=True)
        self.assertEqual((s.width, s.margin_left, s.font_px, s.line_height), (700.0, 334.5, 16.0, 24.0))
        self.assertEqual(s.max_width, "700px")
        # on a tablet the 723 px width is cut to 700 by `max-width`
        t = container.resolve(text_container=True, available_width=800.0, viewport_width=800.0)
        self.assertEqual((t.width, t.margin_left), (700.0, 50.0))

    def test_wide_is_1_2_times_and_kept_inside_its_block(self):
        self.assertAlmostEqual(container.resolve(wide=True).width, 1352.390625)   # 1/64 px
        narrow = container.resolve(wide=True, available_width=1200.0)
        self.assertEqual(narrow.width, 1200.0)                                    # max-width: 100%
        # a mobile screen has no `wide` rule
        self.assertEqual(container.resolve(wide=True, available_width=380.0,
                                           viewport_width=400.0).width, 352.0)

    def test_mobile_gutter_is_1em_of_the_containers_own_font(self):
        plain = container.resolve(available_width=380.0, viewport_width=400.0)
        self.assertEqual((plain.width, plain.margin_left), (352.0, 14.0))
        text = container.resolve(text_container=True, available_width=380.0, viewport_width=400.0)
        self.assertEqual((text.width, text.margin_left), (348.0, 16.0))

    def test_breakpoint_edges(self):
        self.assertEqual([container.breakpoint(w) for w in (767.98, 768, 991.98, 992, 1199.98, 1200)],
                         ["mobile", "tablet", "tablet", "computer", "computer", "largeMonitor"])
        self.assertEqual([container.resolve(viewport_width=w, available_width=2000.0).width
                          for w in (800, 1000, 1300)], [723.0, 933.0, 1127.0])

    def test_unknown_alignment_is_refused(self):
        with self.assertRaises(ValueError):
            container.resolve(align="middle")


class ContainerLayoutTest(unittest.TestCase):
    """Numbers measured in Chromium on the pinned reference (container.css + site.css)."""

    TEXT = ("The quick brown fox jumps over the lazy dog while a calm wind carries the scent "
            "of rain across the quiet valley. Nobody on the road looked up, and the lanterns "
            "kept burning until the morning came.")

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def lay(self, align=None, **kw):
        s = container.resolve(text_container=True, align=align, **kw)
        return s, container.layout(s, self.TEXT, align)

    def test_paragraph_height_is_lines_times_the_paragraphs_line_height(self):
        s, lay = self.lay()
        self.assertEqual(len(lay.lines), 2)
        # `p { line-height: 1.4285em }` of a 16 px paragraph: 22.859375 once a LayoutUnit
        self.assertEqual(lay.line_height, 22.859375)
        self.assertEqual(lay.box.height(), 45.71875)

    def test_left_centre_and_right_place_the_line(self):
        from fomantic_qt._box import text_width
        s, left = self.lay("left")
        _, centre = self.lay("center")
        _, right = self.lay("right")
        w0 = text_width(left.lines[0], 16.0, 400)
        self.assertEqual(left.line_x[0], 0.0)
        self.assertAlmostEqual(centre.line_x[0], (700 - w0) / 2, delta=1 / 64)
        self.assertAlmostEqual(right.line_x[0], 700 - w0)
        # measured marker word x: 72 / 77 / 82 in Chromium
        self.assertEqual([lay.word.x() - s.margin_left for lay in (left, centre, right)],
                         [72.0, 77.0, 82.0])

    def test_justified_stretches_every_line_but_the_last(self):
        from fomantic_qt._box import text_width
        s, lay = self.lay("justified")
        self.assertGreater(lay.line_gap[0], 0.0)
        w0 = text_width(lay.lines[0], 16.0, 400)
        self.assertAlmostEqual(lay.line_gap[0] * lay.lines[0].count(" "), 700 - w0)
        self.assertEqual(lay.line_gap[-1], 0.0)
        self.assertEqual(lay.line_x, [0.0] * len(lay.lines))

    def test_marker_word_is_the_third_of_the_first_line(self):
        _, lay = self.lay("left")
        self.assertEqual(lay.word.height(), 19.0)    # a 16 px inline box
        self.assertEqual(lay.word.y(), 1.0)          # floor((22.86 - 19) / 2)


class ContainerWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_widget_is_its_block_wide_and_reports_the_box_inside(self):
        w = container.Container(ContainerLayoutTest.TEXT, available_width=1369.0)
        self.assertEqual(w.sizeHint().width(), 1369)
        box = w.box_dict()
        self.assertEqual((box["x"], box["width"]), (121.0, 1127.0))
        self.assertEqual(w.state(), "default")


if __name__ == "__main__":
    unittest.main()
