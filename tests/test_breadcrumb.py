# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.breadcrumb: `.ui.breadcrumb` flattened from breadcrumb.css 2.9.4."""

import re
import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from fomantic_qt import breadcrumb as bc
from fomantic_qt._css import css_colour as rgba
from harness import paths
from harness.components import breadcrumb as hb


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class BreadcrumbCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "breadcrumb.css").read_text()

    def test_root_rules(self):
        self.assertEqual(decl(self.css, ".ui.breadcrumb", "line-height"), "1.4285em")
        self.assertEqual(decl(self.css, ".ui.breadcrumb", "display"), "inline-block")
        self.assertEqual(decl(self.css, ".ui.breadcrumb", "vertical-align"), "middle")
        self.assertEqual(bc.TOKENS["display"], "inline-block")
        self.assertEqual(bc.TOKENS["verticalAlign"], "middle")

    def test_divider_rules(self):
        T = bc.TOKENS
        self.assertEqual(decl(self.css, ".ui.breadcrumb .divider", "margin"), "0 0.21428571rem")
        self.assertEqual(T["dividerSpacing"], "0.21428571rem")
        self.assertEqual(decl(self.css, ".ui.breadcrumb .divider", "opacity"), "0.7")
        self.assertEqual(decl(self.css, ".ui.breadcrumb .divider", "font-size"), "0.92857143em")
        self.assertEqual(T["dividerSize"], "0.92857143em")
        self.assertEqual(rgba(bc.colour(T["dividerColor"])), rgba(bc.colour(
            decl(self.css, ".ui.breadcrumb .divider", "color"))))
        self.assertEqual(decl(self.css, ".ui.breadcrumb .icon.divider", "font-size"),
                         "0.85714286em")
        self.assertEqual(T["iconDividerSize"], "0.85714286em")

    def test_link_and_active_rules(self):
        T = bc.TOKENS
        self.assertEqual(decl(self.css, ".ui.breadcrumb a", "color"), T["linkColor"])
        self.assertEqual(decl(self.css, ".ui.breadcrumb a:hover", "color"), T["linkHoverColor"])
        self.assertEqual(decl(self.css, ".ui.breadcrumb .active.section", "font-weight"), "bold")
        self.assertEqual(decl(self.css, ".ui.breadcrumb .section", "margin"), "0")
        self.assertEqual(decl(self.css, ".ui.breadcrumb .section", "padding"), "0")

    def test_inverted_rules(self):
        T = bc.TOKENS
        self.assertEqual(decl(self.css, ".ui.inverted.breadcrumb", "color"),
                         T["invertedColor"])
        self.assertEqual(decl(self.css, ".ui.inverted.breadcrumb > .active.section", "color"),
                         "#fff")
        self.assertEqual(rgba(bc.colour(decl(self.css, ".ui.inverted.breadcrumb > .divider",
                                             "color"))), rgba(bc.colour(T["invertedDividerColor"])))

    def test_sizes_equal_the_rules(self):
        for size in bc.SIZES:
            self.assertEqual(decl(self.css, f".ui.{size}.breadcrumb", "font-size"),
                             bc.TOKENS[size], size)
        self.assertEqual(decl(self.css, ".ui.breadcrumb", "font-size"), "1rem")
        self.assertEqual([bc.resolve(s).font_px for s in bc.SIZES],
                         [11.0, 12.0, 13.0, 16.0, 18.0, 20.0, 24.0])
        with self.assertRaises(ValueError):
            bc.resolve("gigantic")


class StyleTest(unittest.TestCase):
    def test_defaults(self):
        s = bc.resolve()
        self.assertEqual((s.font_px, s.line_height, s.divider_px, s.icon_px),
                         (14.0, 20.0, 13.0, 12.0))
        self.assertEqual(s.divider_margin, 3.0)
        self.assertEqual(rgba(s.colour), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(rgba(bc.resolve(inverted=True).colour), "rgba(220, 221, 222, 1)")

    def test_colours_by_kind(self):
        s = bc.resolve()
        link, plain, active = (bc.Section("a", link=True), bc.Section("b"),
                               bc.Section("c", active=True))
        self.assertEqual(rgba(bc.section_colour(s, link)), "rgba(65, 131, 196, 1)")
        self.assertEqual(rgba(bc.section_colour(s, link, hover=True)), "rgba(30, 112, 191, 1)")
        self.assertEqual(rgba(bc.section_colour(s, plain, hover=True)), rgba(s.colour))
        self.assertEqual(bc.section_weight(s, active), 700)
        self.assertEqual(bc.section_weight(s, plain), 400)
        inv = bc.resolve(inverted=True)
        self.assertEqual(rgba(bc.section_colour(inv, active)), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(bc.section_colour(inv, plain)), "rgba(220, 221, 222, 1)")

    def test_an_unknown_icon_divider_is_refused(self):
        with self.assertRaises(ValueError):
            bc.Divider(icon="left angle")


class LayoutTest(unittest.TestCase):
    """The line layout against what Chromium reported for the same markup (getBoundingClientRect
    of the children of a breadcrumb, whose own box starts at the origin here)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def rects(self, size):
        items = hb._items("mixed")
        lay = bc.layout(bc.resolve(size), items)
        return lay, [b.rect.getRect() for b in lay.boxes]

    def test_default_size_against_chromium(self):
        lay, r = self.rects(None)
        self.assertEqual((lay.width, lay.height), (161.15625, 20.0))
        self.assertEqual(r[0], (0.0, 0.0, 38.0, 20.0))                   # Home
        self.assertEqual(r[1], (45.0, 5.0, 14.15625, 12.0))              # the icon, 5 px down
        self.assertEqual(r[2], (66.15625, 0.0, 33.0, 20.0))              # Store
        self.assertEqual(r[3], (106.15625, 0.0, 6.0, 20.0))              # `/`, 13 px
        self.assertEqual(r[4], (119.15625, 0.0, 42.0, 20.0))             # T-Shirt, bold

    def test_massive_against_chromium(self):
        """24 px: the 22.29 px divider sits on the sections' baseline, 1 px lower than their
        top, and the line box grows to 35.28 px."""
        lay, r = self.rects("massive")
        self.assertEqual((lay.width, lay.height), (265.265625, 35.28125))
        self.assertEqual(r[0], (0.0, 0.0, 65.0, 34.28125))
        self.assertEqual(r[1], (74.0, 9.0, 24.265625, 20.5625))
        self.assertEqual(r[3], (173.265625, 1.0, 10.0, 34.28125))
        self.assertEqual(r[4][2], 73.0)

    def test_icon_baseline_against_chromium(self):
        self.assertEqual(bc.icon_baseline(12.0), 10)
        self.assertEqual(bc.icon_baseline(20.5714), 17)

    def test_a_single_section_is_one_line_high(self):
        lay = bc.layout(bc.resolve(), [bc.Section("Home")])
        self.assertEqual((lay.width, lay.height), (38.0, 20.0))

    def test_a_space_separates_neighbours_in_the_root_font(self):
        a = bc.layout(bc.resolve(), [bc.Section("A"), bc.Section("B")])
        lone = [bc.layout(bc.resolve(), [bc.Section(t)]).width for t in "AB"]
        self.assertEqual(a.width, sum(lone) + 4.0)           # a 14 px space is 4 px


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

    def test_a_link_turns_the_hover_colour_and_a_plain_section_does_not(self):
        w = bc.Breadcrumb(hb._items("default"))
        boxes = w.layout_now().boxes
        self.assertEqual(w.hover_index(), -1)
        c = boxes[0].rect.center()
        self.move(w, c.x(), c.y())
        self.assertEqual((w.hover_index(), w.state()), (0, "hover"))
        self.assertEqual(rgba(w.colour_of(0)), "rgba(30, 112, 191, 1)")
        self.assertEqual(rgba(w.colour_of(2)), "rgba(65, 131, 196, 1)")
        c = boxes[4].rect.center()
        self.move(w, c.x(), c.y())
        self.assertEqual((w.hover_index(), w.state()), (4, "default"))
        self.assertEqual(rgba(w.colour_of(4)), "rgba(0, 0, 0, 0.87)")

    def test_a_click_is_an_activation_with_the_child_under_the_pointer(self):
        from PySide6.QtTest import QTest
        w = bc.Breadcrumb(hb._items("default"))
        seen = []
        w.activated.connect(seen.append)
        r = w.layout_now().boxes[2].rect
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         r.center().toPoint())
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         (r.center() + QPointF(200, 0)).toPoint())
        self.assertEqual(seen, [2, -1])

    def test_the_widget_is_as_large_as_its_line(self):
        w = bc.Breadcrumb(hb._items("mixed"), size="massive")
        self.assertEqual((w.width(), w.height()), (265, 35))


class HarnessMarkupTest(unittest.TestCase):
    def test_the_markup_is_generated_from_the_items(self):
        html = hb.inner_html(hb._items("icon"))
        self.assertEqual(html.count('<a class="section">'), 2)
        self.assertIn('<div class="active section">Personal Information</div>', html)
        self.assertEqual(html.count('<i class="right angle icon divider"></i>'), 2)

    def test_every_variant_fits_the_page(self):
        from harness import qt_driver
        qt_driver.app()
        for v, (_, name, size, inverted, _) in hb.VARIANTS.items():
            lay = bc.layout(bc.resolve(size, inverted), hb._items(name))
            self.assertLess(lay.width + hb.PAGE_PAD, hb.VIEWPORT_W, v)
            self.assertLess(lay.height, hb.CELL, v)

    def test_probe_flags_skip_the_pixels_the_two_rasterisers_disagree_on(self):
        from harness.components._ink import probe_flags
        self.assertEqual(probe_flags(14, 400), "i")
        self.assertEqual(probe_flags(13, 400), "")
        self.assertEqual(probe_flags(14, 700), "ifb")
        self.assertEqual(probe_flags(13, 400, thin=True), "")
        self.assertEqual(probe_flags(22, 400, thin=True), "i")
        self.assertEqual(probe_flags(24, 400), "ifb")


if __name__ == "__main__":
    unittest.main()
