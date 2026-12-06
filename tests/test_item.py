# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.item: `.ui.items` flattened from item.css 2.9.4."""

import re
import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

from fomantic_qt import item as it
from fomantic_qt._css import css_colour as rgba
from harness import paths
from harness.components import item as hi


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class ItemCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "item.css").read_text()

    def test_spacing_rules(self):
        self.assertEqual(decl(self.css, ".ui.items > .item", "margin"), "1em 0")
        self.assertEqual(decl(self.css, ".ui.relaxed.items > .item", "margin"), "1.5em 0")
        self.assertEqual(decl(self.css, '.ui[class*="very relaxed"].items > .item', "margin"),
                         "2em 0")
        self.assertEqual(decl(self.css, ".ui.divided.items > .item", "padding"), "1em 0")
        self.assertEqual(decl(self.css, ".ui.relaxed.divided.items > .item", "padding"),
                         "1.5em 0")
        self.assertEqual(decl(self.css, '.ui[class*="very relaxed"].divided.items > .item',
                              "padding"), "2em 0")
        self.assertEqual(decl(self.css, ".ui.divided.items > .item", "border-top"),
                         "1px solid rgba(34, 36, 38, 0.15)")

    def test_resolve_item_equals_the_rules(self):
        self.assertEqual(it.resolve_item(0, 3).margin, (0.0, 14.0))        # `:first-child`
        self.assertEqual(it.resolve_item(1, 3).margin, (14.0, 14.0))
        self.assertEqual(it.resolve_item(2, 3).margin, (14.0, 0.0))        # `:last-child`
        d = [it.resolve_item(i, 3, divided=True) for i in range(3)]
        self.assertEqual([(s.margin, s.padding, s.border_top) for s in d],
                         [((0.0, 0.0), (0.0, 14.0), 0.0), ((0.0, 0.0), (14.0, 14.0), 1.0),
                          ((0.0, 0.0), (14.0, 0.0), 1.0)])
        self.assertEqual(it.resolve_item(1, 3, divided=True, relaxed="relaxed").padding,
                         (21.0, 21.0))
        self.assertEqual(it.resolve_item(1, 3, divided=True, relaxed="very relaxed").padding,
                         (28.0, 28.0))

    def test_a_relaxed_first_item_keeps_its_top_margin(self):
        """`.ui.relaxed.items > .item` is as specific as `.item:first-child` and comes after it."""
        self.assertEqual(it.resolve_item(0, 2, relaxed="relaxed").margin, (21.0, 21.0))
        self.assertEqual(it.resolve_item(1, 2, relaxed="very relaxed").margin, (28.0, 28.0))
        with self.assertRaises(ValueError):
            it.resolve_item(0, 1, relaxed="loose")

    def test_content_rules(self):
        self.assertEqual(decl(self.css, ".ui.items > .item > .image:not(.ui)", "width"), "175px")
        self.assertEqual(decl(self.css, ".ui.items > .item > .image + .content", "padding-left"),
                         "1.5em")
        self.assertEqual(decl(self.css, ".ui.items > .item > .content > .header", "margin"),
                         "-0.21425em 0 0")
        self.assertEqual(decl(self.css, ".ui.items > .item > .content > .header:not(.ui)",
                              "font-size"), "1.28571429em")
        self.assertEqual(decl(self.css, ".ui.items > .item .meta", "margin"), "0.5em 0 0.5em")
        self.assertEqual(decl(self.css, ".ui.items > .item .meta *", "margin-right"), "0.3em")
        self.assertEqual(decl(self.css, ".ui.items > .item > .content > .description",
                              "margin-top"), "0.6em")
        self.assertEqual(decl(self.css, ".ui.items > .item > .content p", "margin"), "0 0 0.5em")
        self.assertEqual(decl(self.css, ".ui.items > .item .extra", "margin"), "0.5rem 0 0")
        self.assertEqual(decl(self.css, ".ui.items > .item .extra > *", "margin"),
                         "0.25rem 0.5rem 0.25rem 0")

    def test_colours_equal_the_rules(self):
        T = it.TOKENS
        pairs = ((".ui.items > .item > .content > .header", "color", "headerColor"),
                 (".ui.items > .item .meta", "color", "metaColor"),
                 (".ui.items > .item > .content > .description", "color", "descriptionColor"),
                 (".ui.items > .item .extra", "color", "extraColor"),
                 (".ui.items > .item > .content > a.header:hover", "color", "headerLinkHoverColor"),
                 (".ui.link.items > .item:hover .content .header", "color", "headerLinkHoverColor"))
        for selector, prop, token in pairs:
            css = self.css.replace(".ui.items a.item:hover .content .header,\n", "")
            self.assertEqual(rgba(it.colour(decl(css, selector, prop))),
                             rgba(it.colour(T[token])), selector)

    def test_transitions_equal_the_rules(self):
        self.assertEqual(decl(self.css, ".ui.items > .item", "transition"), "box-shadow 0.1s ease")
        self.assertEqual(decl(self.css, ".ui.items > .item .extra", "transition"),
                         "color 0.1s ease")
        self.assertEqual(decl(self.css, ".ui.items > .item > .content a:not(.ui)", "transition"),
                         "color 0.1s ease")
        self.assertEqual({(t["part"], t["property"]) for t in it.TRANSITIONS},
                         {("item", "box-shadow"), ("extra", "color"), ("header", "color")})


class LengthTest(unittest.TestCase):
    def test_float32_products_floored_to_a_layout_unit(self):
        self.assertEqual(it.length("0.6em"), 8.390625)         # 8.4, as the description sits
        self.assertEqual(it.length("0.3em"), 4.1875)
        self.assertEqual(it.length("0.5rem"), 7.0)
        self.assertEqual(it.length("1.5em"), 21.0)

    def test_baselines(self):
        self.assertEqual(it.text_baseline(14, 20, 400), 15)
        self.assertEqual(it.text_baseline(18, 20, 700), 17)
        self.assertEqual(it.text_baseline(14, 14, 400), 12)


def para(n: int) -> str:
    return " ".join(["word"] * n)


class LayoutTest(unittest.TestCase):
    """The block layout against what Chromium reported for the same markup (measured with
    getBoundingClientRect on a 500 px items block)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def full(self):
        spec = hi.specs_of("item")[0]
        lays, total, lead = it.layout_items([spec], 500.0)
        return lays[0], total, lead

    def test_a_full_item_against_chromium(self):
        lay, total, lead = self.full()
        self.assertEqual((lead, lay.rect.height()), (0.0, 163.390625))     # measured 163.391
        self.assertEqual((lay.image.width(), lay.image.height()), (175.0, 90.0))
        self.assertEqual(lay.content.getRect()[0::2], (175.0, 325.0))
        self.assertEqual(lay.header.getRect(), (196.0, -2.0, 113.0, 20.0))
        self.assertEqual(lay.meta.getRect(), (196.0, 27.0, 304.0, 14.0))
        self.assertEqual(lay.description.getRect(), (196.0, 49.390625, 304.0, 87.0))
        self.assertEqual([p.height() for p in lay.paragraphs], [60.0, 20.0])
        self.assertEqual(lay.extra.getRect(), (196.0, 143.390625, 304.0, 20.0))
        self.assertEqual([s.getRect() for s in lay.meta_spans],
                         [(196.0, 25.0, 104.0, 17.0), (304.1875, 25.0, 36.0, 17.0)])
        self.assertEqual([s.getRect() for s in lay.extra_spans],
                         [(196.0, 144.390625, 67.0, 17.0), (270.0, 144.390625, 44.0, 17.0)])

    def test_the_content_alone_starts_at_the_left(self):
        spec = hi.specs_of("no-image")[0]
        lay = it.layout_items([spec], 500.0)[0][0]
        self.assertEqual(lay.header.x(), 0.0)
        self.assertEqual(lay.content.getRect()[0::2], (0.0, 500.0))

    def test_the_image_follows_the_width_100_percent_rule(self):
        tall = QImage(350, 180, QImage.Format.Format_RGB32)
        self.assertEqual(it._image_box(tall), (175.0, 90.0))

    def test_adjacent_margins_collapse(self):
        specs = [it.ItemSpec("A"), it.ItemSpec("B")]
        lays, total, lead = it.layout_items(specs, 500.0)
        self.assertEqual(lays[1].rect.y() - lays[0].rect.bottom(), 14.0)
        self.assertEqual(lead, 0.0)
        relaxed, _, lead2 = it.layout_items(specs, 500.0, relaxed="relaxed")
        self.assertEqual(lead2, 21.0)
        self.assertEqual(relaxed[1].rect.y() - relaxed[0].rect.bottom(), 21.0)   # not 42

    def test_divided_items_have_rules_and_padding(self):
        specs = [it.ItemSpec("A"), it.ItemSpec("B"), it.ItemSpec("C")]
        lays = it.layout_items(specs, 500.0, divided=True)[0]
        self.assertEqual([lay.border_top for lay in lays], [0.0, 1.0, 1.0])
        h = lays[0].rect.height()                  # only the content: the first has no padding
        self.assertEqual(lays[1].rect.y(), h)
        self.assertEqual(lays[1].rect.height(), 1 + 14 + 20 + 14)   # rule, padding, line, padding
        self.assertEqual(lays[2].rect.height(), 1 + 14 + 20)

    def test_a_paragraph_wraps_at_the_content_width(self):
        spec = it.ItemSpec("A", description=(para(40),))
        wide = it.layout_items([spec], 500.0)[0][0].paragraphs[0].height()
        narrow = it.layout_items([spec], 200.0)[0][0].paragraphs[0].height()
        self.assertGreater(narrow, wide)
        self.assertEqual(wide % 20.0, 0.0)


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def move(self, w, x, y):
        pos = QPointF(x, y)
        QApplication.sendEvent(w, QMouseEvent(
            QEvent.Type.MouseMove, pos, w.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def test_a_link_item_turns_its_header_blue_under_the_pointer(self):
        w = it.Items(hi.specs_of("link"), link=True)
        self.assertEqual(w.hover_item(), -1)
        self.assertEqual(rgba(w.header_colour(0)), "rgba(0, 0, 0, 0.85)")
        r = w.layout_now()[1].rect
        self.move(w, r.center().x(), r.center().y())
        self.assertEqual(w.hover_item(), 1)
        self.assertEqual(rgba(w.header_colour(1)), "rgba(30, 112, 191, 1)")
        self.assertEqual(rgba(w.header_colour(0)), "rgba(0, 0, 0, 0.85)")

    def test_a_plain_items_block_does_not_react(self):
        w = it.Items([it.ItemSpec("A")], link=False)
        r = w.layout_now()[0].rect
        self.move(w, r.center().x(), 5)
        self.assertEqual(rgba(w.header_colour(0)), "rgba(0, 0, 0, 0.85)")

    def test_a_link_header_fades_in_a_tenth_of_a_second(self):
        w = it.Items([it.ItemSpec("A", header_link=True)])
        r = w.layout_now()[0].header
        self.move(w, r.center().x(), r.center().y())
        (track,) = w.tracks()
        self.assertEqual((track.anim.duration(), w.state()), (100, "hover-header"))
        track.anim.pause()
        track.anim.setCurrentTime(50)
        mid = w.header_colour(0)
        self.assertTrue(0 < mid.red() + 0 < 30 and 0 < mid.blue() < 191)

    def test_declared_transitions_read_back_the_live_timing(self):
        w = it.Items([hi.specs_of("link-header")[0]])
        got = {(d["part"], d["property"]): (d["duration_ms"], d["easing_type"])
               for d in it.declared_transitions(w)}
        self.assertEqual(got, {("item1", "box-shadow"): (100.0, "BezierSpline"),
                               ("extra1", "color"): (100.0, "BezierSpline"),
                               ("header1", "color"): (100.0, "BezierSpline")})

    def test_a_click_on_a_link_item_activates_it(self):
        from PySide6.QtTest import QTest
        w = it.Items(hi.specs_of("link"), link=True)
        seen = []
        w.activated.connect(seen.append)
        r = w.layout_now()[1].rect
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         r.center().toPoint())
        self.assertEqual(seen, [1])
        plain = it.Items(hi.specs_of("link"), link=False)
        plain.activated.connect(seen.append)
        QTest.mouseClick(plain, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         r.center().toPoint())
        self.assertEqual(seen, [1])


class HarnessMarkupTest(unittest.TestCase):
    def test_every_variant_has_html_and_specs_of_the_same_length(self):
        from harness import qt_driver
        qt_driver.app()
        for v, (_, items, _) in hi.VARIANTS.items():
            self.assertEqual(len(hi.specs_of(v)), len(items), v)
            self.assertEqual(hi.inner_html(v).count('class="item"'), len(items), v)
            self.assertLessEqual(len(items), hi.MAX_ITEMS, v)

    def test_a_header_link_is_an_anchor(self):
        self.assertIn('<a class="header">', hi.inner_html("link-header"))
        self.assertIn('<div class="header">', hi.inner_html("items"))


if __name__ == "__main__":
    unittest.main()
