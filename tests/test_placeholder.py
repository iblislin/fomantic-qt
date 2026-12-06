# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.placeholder: `.ui.placeholder` flattened from placeholder.css 2.9.4."""

import re
import unittest

from fomantic_qt import placeholder as ph
from harness import paths
from harness.components import placeholder as hp


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule ending in ``selector`` that declares it."""
    for m in reversed(list(re.finditer(re.escape(selector) + r"\s*\{([^}]*)\}", css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class PlaceholderCssTest(unittest.TestCase):
    """The library's table against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "placeholder.css").read_text()

    def px(self, token: str) -> float:
        return ph.em_len(token)

    def test_line_outdents_equal_the_css_rules(self):
        for n, token in enumerate(("placeholderLineOneOutdent", "placeholderLineTwoOutdent",
                                   "placeholderLineThreeOutdent", "placeholderLineFourOutdent",
                                   "placeholderLineFiveOutdent"), start=1):
            w = decl(self.css, f".ui.placeholder .line:nth-child({n})::after", "width")
            self.assertEqual(ph.percent(token), float(w.removesuffix("%")), n)
            self.assertEqual(ph._line_outdent(ph.line(), n, False), ph.percent(token))
        self.assertEqual(ph._line_outdent(ph.line(), 6, False), 0.0)   # no rule: `auto` is 0

    def test_header_line_outdents_equal_the_css_rules(self):
        one = decl(self.css, ".ui.placeholder .header .line::after", "width")
        two = decl(self.css, ".ui.placeholder .header .line:nth-child(2)::after", "width")
        self.assertEqual([ph._line_outdent(ph.line(), n, True) for n in (1, 2, 3)],
                         [float(one[:-1]), float(two[:-1]), float(one[:-1])])

    def test_length_words_win_over_the_position(self):
        words = {("full",): "full", ("very", "long"): "very.long", ("long",): "long",
                 ("medium",): "medium", ("short",): "short", ("very", "short"): "very.short"}
        for ws, sel in words.items():
            w = decl(self.css, f".ui.placeholder .{sel}.line.line.line::after", "width")
            node = ph.line(*ws)
            for n in (1, 2, 5):
                for in_header in (False, True):
                    self.assertEqual(ph._line_outdent(node, n, in_header),
                                     0.0 if w == "0" else float(w[:-1]), (ws, n))

    def test_sizes_equal_the_css_rules(self):
        self.assertEqual(self.px("placeholderLineMargin"), 12.0)        # a line's height
        self.assertEqual(decl(self.css, ".ui.placeholder .line", "height"), "0.85714286em")
        self.assertEqual(decl(self.css, ".ui.placeholder .line:not(:first-child)", "margin-top"),
                         "0.5em")
        self.assertEqual(self.px("placeholderLineHeight"), 7.0)
        self.assertEqual(self.px("placeholderHeaderLineHeight"), 9.0)   # 8.99999996, in float32
        self.assertEqual(self.px("placeholderSpacing"), 20.0)
        self.assertEqual(self.px("placeholderImageWidth"), 42.0)
        self.assertEqual(self.px("placeholderImageTextIndent"), 10.0)
        self.assertEqual(self.px("placeholderMaxWidth"), 420.0)
        self.assertEqual(decl(self.css, ".ui.placeholder", "max-width"), "30rem")

    def test_animation_equals_the_css(self):
        self.assertEqual(decl(self.css, ".ui.placeholder", "animation"),
                         "placeholderShimmer 2s linear")
        self.assertEqual(decl(self.css, ".ui.placeholder", "animation-iteration-count"),
                         "infinite")
        self.assertEqual(decl(self.css, ".ui.placeholder", "background-size"), "1200px 100%")
        self.assertEqual(ph.background_position(0.0), -1200.0)
        self.assertEqual(ph.background_position(1.0), 1200.0)
        self.assertEqual(decl(self.css, ".ui.placeholder + .ui.placeholder", "margin-top"), "2rem")
        delays = re.findall(r"animation-delay:\s*([\d.]+)s", self.css)
        self.assertEqual([float(d) for d in delays], [0.15, 0.3, 0.45, 0.6])

    def test_gradient_stops_equal_the_css(self):
        for inverted, selector in ((False, ".ui.placeholder"), (True, ".ui.inverted.placeholder")):
            css = decl(self.css, selector, "background-image")
            alphas = [float(a) for a in re.findall(r"rgba\(\d+, \d+, \d+, ([\d.]+)\)", css)]
            positions = [float(p) / 100 for p in re.findall(r"\) (\d+)%", css)]
            stops = ph.gradient_stops(inverted)
            self.assertEqual([round(c.alphaF(), 2) for _, c in stops], alphas)
            self.assertEqual([at for at, _ in stops], [0.0, *positions])


class LengthsTest(unittest.TestCase):
    def test_float32_em_products(self):
        # 0.64285714 x 14 is 8.99999996 in double precision and exactly 9 in single
        self.assertEqual(ph.em_len("placeholderHeaderLineHeight"), 9.0)
        self.assertEqual(ph.em_len("placeholderLineMargin"), 12.0)

    def test_layout_unit_floor(self):
        self.assertEqual(ph.lu(75.6), 75.59375)
        self.assertEqual(ph.lu(12.0), 12.0)

    def test_percent_of_multiplies_first(self):
        self.assertEqual(ph.of(35.0, 420.0), 147.0)       # 0.35 x 420 is 146.99999999999997
        self.assertEqual(ph.of(20.0, 378.0), 75.59375)

    def test_snap_rounds_each_edge(self):
        self.assertEqual(ph.snap(360.40625, 75.59375), (360, 436))
        self.assertEqual(ph.snap(170.5, 100.0), (171, 271))   # half rounds up


def first(lay: ph.Layout, node: ph.Node, pseudo=None):
    return lay.elements[(id(node), pseudo)]


class LayoutTest(unittest.TestCase):
    """The block layout against what Chromium reported for the same markup (measured with
    getBoundingClientRect on a 420 px placeholder)."""

    def test_paragraph_of_five_lines(self):
        lines = [ph.line() for _ in range(5)]
        para = ph.Node(("paragraph",), lines)
        lay = ph.layout([para], 488.0)
        self.assertEqual((lay.width, lay.height), (420.0, 83.0))
        self.assertEqual(first(lay, para).y(), 7.0)            # the empty first line's margin
        self.assertEqual(first(lay, para).height(), 69.0)
        self.assertEqual([first(lay, n).y() for n in lines], [7.0, 7.0, 26.0, 45.0, 64.0])
        self.assertEqual([first(lay, n).height() for n in lines], [0.0, 12.0, 12.0, 12.0, 12.0])
        self.assertEqual([first(lay, n, "line-after").width() for n in lines],
                         [0.0, 210.0, 42.0, 147.0, 273.0])

    def test_image_header_then_paragraph(self):
        head = ph.header(2, with_image=True)
        para = ph.paragraph(3)
        lay = ph.layout([head, para], 488.0)
        self.assertEqual(lay.height, 107.0)
        self.assertEqual((first(lay, head).y(), first(lay, head).height()), (0.0, 42.0))
        l1, l2 = head.children
        self.assertEqual((first(lay, l1).x(), first(lay, l1).width()), (42.0, 378.0))
        self.assertEqual([first(lay, n).y() for n in head.children], [0.0, 9.0])
        self.assertEqual(first(lay, l1, "line-after").width(), 75.59375)
        self.assertEqual(first(lay, l2, "line-after").width(), 226.796875)
        self.assertEqual(first(lay, l1, "line-before").width(), 10.0)
        self.assertEqual((first(lay, head, "after").y(), first(lay, head, "after").height()),
                         (30.0, 12.0))
        self.assertEqual((first(lay, para).y(), first(lay, para).height()), (42.0, 58.0))
        self.assertEqual(first(lay, para, "before").height(), 20.0)       # the spacer
        self.assertEqual([first(lay, n).y() for n in para.children], [42 + 20.0, 42 + 27.0,
                                                                      42 + 46.0])

    def test_square_and_rectangular_images_are_their_padding(self):
        sq, rect = ph.image("square"), ph.image("rectangular")
        lay = ph.layout([sq], 488.0, max_width=160.0)
        self.assertEqual(first(lay, sq).height(), 160.0)
        self.assertEqual(lay.height, 160.0)
        lay = ph.layout([rect], 488.0, max_width=160.0)
        self.assertEqual(lay.height, 120.0)

    def test_plain_image_is_100px_and_spaced_when_not_first(self):
        img = ph.image()
        self.assertEqual(ph.layout([img], 488.0).height, 100.0)
        two = ph.layout([ph.paragraph(2), img], 488.0)
        self.assertEqual(two.height, 7 + 12 + 7 + 100.0)    # the spacer is inside the image box

    def test_fluid_lifts_max_width(self):
        self.assertEqual(ph.layout([ph.paragraph(1)], 488.0).width, 420.0)
        self.assertEqual(ph.layout([ph.paragraph(1)], 488.0, fluid=True).width, 488.0)
        self.assertEqual(ph.layout([ph.paragraph(1)], 300.0).width, 300.0)

    def test_margins_collapse_between_siblings_and_through_an_empty_block(self):
        # three lines directly in the root: no empty first line (height 0.01px applies in a
        # paragraph, an image or a header only), so the root holds line, 7 px, line, 7 px, line
        lay = ph.layout([ph.line(), ph.line(), ph.line()], 488.0)
        self.assertEqual(lay.height, 12 + 7 + 12 + 7 + 12 + 7)      # the last margin stays inside
        # a header is its own formatting context: its empty first line's margin stays inside
        head = ph.header(2)
        lay = ph.layout([head], 488.0)
        self.assertEqual(first(lay, head).height(), 9 + 12 + 9)

    def test_painted_boxes_are_clipped_to_the_header_and_snapped(self):
        lay = ph.layout([ph.header(2), ph.paragraph(2)], 488.0)
        kinds = {r.kind for r in lay.rects}
        self.assertEqual(kinds, {"line", "line-after", "spacer"})   # `::before` is 0 wide here
        lay = ph.layout([ph.header(2, with_image=True)], 488.0)
        self.assertEqual({r.kind for r in lay.rects},
                         {"line", "line-before", "line-after", "image-header-after"})
        for r in lay.rects:
            self.assertEqual(r.rect.x(), int(r.rect.x()))
            self.assertEqual(r.rect.width(), int(r.rect.width()))
            self.assertLessEqual(r.rect.right(), lay.width)
            self.assertLessEqual(r.rect.bottom(), lay.height)


class GradientTest(unittest.TestCase):
    def test_levels_at_rest_and_at_the_peak(self):
        # a white placeholder at -1200 px: 20 steps dark at the left, 38 at the 15 % stop
        v = ph.gradient_levels(420, False, -1200.0)
        self.assertAlmostEqual(v[0, 0], 255 - (20 + 18 * 0.5 / 180), places=6)
        self.assertAlmostEqual(v[179, 0], 255 - (20 + 18 * 179.5 / 180), places=6)
        self.assertAlmostEqual(v[419, 0], 255 - 20, places=6)        # past 30 %: the last stop

    def test_the_tile_repeats(self):
        a = ph.gradient_levels(100, False, -1200.0)
        b = ph.gradient_levels(100, False, 0.0)
        c = ph.gradient_levels(100, False, -2400.0)
        self.assertTrue((a == b).all() and (a == c).all())

    def test_inverted_blends_white_onto_the_dark_surface(self):
        v = ph.gradient_levels(420, True, -1200.0)
        self.assertAlmostEqual(v[419, 0], 27 * (1 - 20 / 255) + 20, places=6)

    def test_dither_safe_columns_exist_and_are_a_minority(self):
        for inverted in (False, True):
            safe = ph.dither_safe(420, inverted, -1200.0)
            self.assertTrue(0 < safe.sum() < 200, (inverted, int(safe.sum())))

    def test_image_is_the_rounded_levels(self):
        img = ph.background_image(420, 3, False, -1200.0)
        self.assertEqual(img.width(), 420)
        self.assertEqual(img.pixelColor(419, 1).red(), 235)         # 255 - 20


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_the_shimmer_is_two_seconds_linear_and_endless(self):
        w = ph.Placeholder([ph.paragraph(2)])
        a = w.animations()[0]
        self.assertEqual((a.duration(), a.loopCount()), (2000, -1))
        a.pause()
        a.setCurrentTime(0)
        self.assertEqual(w.position_x(), -1200.0)
        a.setCurrentTime(500)
        self.assertEqual(w.position_x(), -600.0)
        a.setCurrentTime(1000)
        self.assertEqual(w.position_x(), 0.0)

    def test_a_delayed_placeholder_reports_the_unanimated_position_until_it_starts(self):
        w = ph.Placeholder([ph.paragraph(2)], delay_ms=150.0)
        self.assertIsNone(w.position_x())
        self.assertEqual(w.animations()[0].state(), w.animations()[0].State.Stopped)

    def test_size_hint_is_the_laid_out_box(self):
        w = ph.Placeholder([ph.header(2), ph.paragraph(3)], available_width=488.0)
        self.assertEqual((w.width(), w.height()), (420, round(w.layout_now().height)))

    def test_paints_the_gradient_through_white_lines(self):
        w = ph.Placeholder([ph.paragraph(5)])
        w.animations()[0].pause()
        w.animations()[0].setCurrentTime(0)
        img = w.grab().toImage()
        self.assertEqual(img.pixelColor(2, 30).red(), 255)           # inside line 2
        self.assertLess(img.pixelColor(300, 6).red(), 255)           # the gap above it
        self.assertEqual(img.pixelColor(300, 7).red(), 255)


class HarnessMarkupTest(unittest.TestCase):
    def test_every_variant_parses_to_nodes(self):
        for v in hp.VARIANTS:
            self.assertTrue(hp.variant_nodes(v), v)

    def test_part_map_picks_what_the_selectors_pick(self):
        nodes = hp.variant_nodes("image-header")
        m = hp.part_map(nodes)
        self.assertEqual({"image-header", "paragraph", "image-header-after", "hl1", "hl2",
                          "hl1-after", "hl2-after", "hl1-before", "hl2-before", "pl1", "pl2",
                          "pl1-after", "pl2-after", "pl1-before", "paragraph-before"},
                         set(m))
        self.assertEqual(m["hl2"][0], nodes[0].children[1])
        self.assertEqual(m["pl1"][0], nodes[1].children[0])

    def test_bare_lines_are_root_lines(self):
        m = hp.part_map(hp.variant_nodes("lengths"))
        self.assertEqual({n for n in m if n.startswith("rl")},
                         {f"rl{k}{s}" for k in range(1, 7) for s in ("", "-after")}
                         | {"rl1-before"})

    def test_probes_are_unique_inside_the_capture_and_include_gradient_shape(self):
        from PIL import Image
        for v in ("paragraph", "inverted", "stack"):
            lay = hp._layers(v)
            h = round(lay[-1][0] + lay[-1][1].height)
            width = round(lay[0][1].width)
            img = Image.new("RGB", (width, h))
            pts = hp.COMPONENT.probe_points_for(f"placeholder-{v}", img,
                                                {"backgroundPositionX": "-1200px"})
            self.assertGreater(len(pts), h, v)
            self.assertTrue(all(0 <= x < width and 0 <= y < h for x, y in pts.values()), v)
            self.assertTrue(any(n.startswith("shape-") for n in pts), v)


if __name__ == "__main__":
    unittest.main()
