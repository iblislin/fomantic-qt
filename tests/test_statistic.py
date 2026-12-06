# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.statistic: `.ui.statistic` flattened from statistic.css 2.9.4."""

import re
import unittest

from PySide6.QtGui import QImage

from fomantic_qt import statistic as st
from fomantic_qt._css import css_colour as rgba
from harness import paths


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class StatisticCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "statistic.css").read_text()

    def rem(self, text: str) -> float:
        self.assertTrue(text.endswith("rem"), text)
        return float(text[:-3]) * 14.0

    def test_value_sizes_equal_the_css_rules(self):
        self.assertEqual(st.resolve().value_px, self.rem(decl(
            self.css, ".ui.statistic > .value", "font-size")))
        self.assertEqual(st.resolve(horizontal=True).value_px, self.rem(decl(
            self.css, ".ui.horizontal.statistic > .value", "font-size")))
        self.assertEqual(st.resolve(text_value=True).value_px, self.rem(decl(
            self.css, ".ui.statistic > .text.value", "font-size")))
        for size in st.SIZES:
            self.assertEqual(st.resolve(size=size).value_px, self.rem(decl(
                self.css, f".ui.{size}.statistic > .value", "font-size")), size)
            self.assertEqual(st.resolve(size=size, horizontal=True).value_px, self.rem(decl(
                self.css, f".ui.{size}.horizontal.statistic > .value", "font-size")), size)
            self.assertEqual(st.resolve(size=size, text_value=True).value_px, self.rem(decl(
                self.css, f".ui.{size}.statistic > .text.value", "font-size")), size)

    def test_a_text_value_wins_over_horizontal_and_loses_min_height_when_horizontal(self):
        both = st.resolve(horizontal=True, text_value=True)
        self.assertEqual(both.value_px, 28.0)               # the text rule comes later
        self.assertEqual(both.min_height, 0.0)              # `min-height: 0 !important`
        self.assertEqual(st.resolve(text_value=True).min_height, 56.0)   # 2em of 28 px
        self.assertEqual(decl(self.css, ".ui.statistic > .text.value", "min-height"), "2em")
        self.assertEqual(st.resolve(text_value=True).value_weight, 700)
        self.assertEqual(st.resolve().value_weight, 400)

    def test_colours_equal_the_css_rules(self):
        for name in st.COLOURS:
            for inverted in (False, True):
                sel = f".ui.{'inverted.' if inverted else ''}{name}.statistic > .value"
                self.assertEqual(
                    rgba(st.resolve(colour_name=name, inverted=inverted).value_colour),
                    rgba(st.colour(decl(self.css, sel, "color"))), sel)

    def test_inverted_defaults_and_label_colours(self):
        self.assertEqual(rgba(st.resolve(inverted=True).value_colour), "rgba(255, 255, 255, 1)")
        self.assertEqual(decl(self.css, ".ui.inverted.statistic .value", "color"), "#fff")
        self.assertEqual(rgba(st.resolve(inverted=True).label_colour),
                         "rgba(255, 255, 255, 0.9)")
        self.assertEqual(rgba(st.resolve().label_colour), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(rgba(st.resolve().value_colour), "rgba(27, 28, 29, 1)")

    def test_margin_rules_equal_the_css(self):
        self.assertEqual(st.resolve_margin(first=False, last=False), (14.0, 0.0, 14.0, 0.0))
        self.assertEqual(decl(self.css, ".ui.statistic", "margin"), "1em 0")
        self.assertEqual(st.resolve_margin(first=True, last=False)[0], 0.0)   # `:first-child`
        self.assertEqual(st.resolve_margin(first=False, last=True)[2], 0.0)   # `:last-child`
        self.assertEqual(st.resolve_margin(first=False, last=False, after_statistic=True),
                         (0.0, 0.0, 0.0, 21.0))
        self.assertEqual(decl(self.css, ".ui.statistic + .ui.statistic", "margin"), "0 0 0 1.5em")
        self.assertEqual(st.resolve_margin(first=False, last=False, floated="left"),
                         (0.0, 28.0, 14.0, 0.0))
        self.assertEqual(decl(self.css, '.ui[class*="left floated"].statistic', "margin"),
                         "0 2em 1em 0")
        self.assertEqual(st.resolve_margin(first=False, last=False, floated="right"),
                         (0.0, 0.0, 14.0, 28.0))
        self.assertEqual(decl(self.css, '.ui[class*="right floated"].statistic', "margin"),
                         "0 0 1em 2em")
        self.assertEqual(st.resolve_margin(in_group=True), (0.0, 21.0, 14.0, 21.0))
        self.assertEqual(decl(self.css, ".ui.statistics > .statistic", "margin"), "0 1.5em 1em")
        self.assertEqual(st.resolve_margin(in_group=True, count="three"), (0.0, 0.0, 14.0, 0.0))
        self.assertEqual(decl(self.css, ".ui.three.statistics .statistic", "margin"), "0 0 1em")

    def test_counted_item_widths_equal_the_css(self):
        for count in st.COUNTS:
            self.assertEqual(st.COUNT_MIN_WIDTH[count],
                             decl(self.css, f".ui.{count}.statistics .statistic", "min-width"),
                             count)

    def test_group_margin_equals_the_css(self):
        self.assertEqual(st.margin_box(st.TOKENS["groupMargin"]), (14.0, -21.0, -14.0, -21.0))
        self.assertEqual(decl(self.css, ".ui.statistics", "margin"), "1em -1.5em -1em")

    def test_label_and_horizontal_rules(self):
        self.assertEqual(st.resolve().label_weight, 700)
        self.assertEqual(st.resolve().label_px, 14.0)
        self.assertEqual(st.resolve(horizontal=True).label_gap, 10.5)
        self.assertEqual(decl(self.css, ".ui.horizontal.statistic > .label", "margin"),
                         "0 0 0 0.75em")
        self.assertEqual(st.resolve().label_lh, 20.0)       # the page's 1.4285em, 19.999 px


class LengthTest(unittest.TestCase):
    def test_negative_exact_lengths_stay_exact(self):
        self.assertEqual(st.length("-1.5em"), -21.0)

    def test_float32_products(self):
        self.assertEqual(st.length("5.5rem"), 77.0)
        self.assertEqual(st.length("0.75em", 14.0), 10.5)


class IconMetricsTest(unittest.TestCase):
    def test_icon_baseline_against_chromium_at_eight_sizes(self):
        """(font px, value height, icon top) as the value's and the icon's rects had them in
        Chromium: the line box grows by one pixel, and the icon sits one lower, wherever the
        icon's baseline is above the text's."""
        for px_, value_h, icon_top in ((21, 22, 1), (28, 29, 1), (42, 42, 0), (56, 56, 0),
                                       (70, 71, 1), (77, 78, 1), (84, 85, 1), (98, 99, 1)):
            gap = st.text_baseline(px_, px_, 400) - st.icon_baseline(px_)
            self.assertEqual(gap, icon_top, px_)
            self.assertEqual(px_ + gap, value_h, px_)

    def test_icon_width_is_the_rounded_advance_or_1_18em_when_horizontal(self):
        s = st.resolve(size="mini")
        self.assertEqual(st._icon_width("plane", s), 24.0)           # 1.125 x 21 = 23.6
        self.assertEqual(st._icon_width("plane", st.resolve()), 63.0)
        h = st.resolve(horizontal=True)
        self.assertEqual(st._icon_width("plane", h), 49.546875)      # 1.18 x 42, a LayoutUnit


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def lay(self, value="22", label="Saves", **kw):
        s = st.resolve(**{k: v for k, v in kw.items() if k in (
            "size", "colour_name", "inverted", "horizontal", "text_value")})
        v = st.Value(tuple(value) if isinstance(value, (list, tuple)) else (value,),
                     **{k: x for k, x in kw.items() if k in ("icon", "image")})
        return s, st.layout(s, v, label, kw.get("label_first", False))

    def test_a_value_over_a_label(self):
        s, lay = self.lay("22", "Saves")
        self.assertEqual((lay.width, lay.height), (64.0, 76.0))      # measured: 64 x 76
        self.assertEqual((lay.value.height(), lay.label.y(), lay.label.height()),
                         (56.0, 56.0, 20.0))

    def test_a_label_over_a_value(self):
        _, lay = self.lay("40", "Flipped", label_first=True)
        self.assertEqual((lay.label.y(), lay.value.y()), (0.0, 20.0))

    def test_text_value_is_two_lines_high(self):
        _, lay = self.lay(("Three", "Thousand"), "Views", text_value=True)
        self.assertEqual((lay.width, lay.height, lay.value.height()), (160.0, 76.0, 56.0))
        self.assertEqual(len(lay.value_runs), 2)
        one = self.lay("Three", "Views", text_value=True)[1]
        self.assertEqual(one.value.height(), 56.0)                   # `min-height: 2em`

    def test_horizontal_centres_both_and_gaps_the_label(self):
        _, lay = self.lay("54", "Views", horizontal=True)
        self.assertEqual((lay.width, lay.height), (103.5, 42.0))
        self.assertEqual((lay.label.x(), lay.label.y()), (58.5, 11.0))

    def test_sizes_set_the_value_height(self):
        for size, h in (("mini", 21), ("small", 42), ("large", 70), ("massive", 98)):
            self.assertEqual(self.lay(size=size)[1].value.height(), h, size)

    def test_icon_in_the_value(self):
        _, lay = self.lay(" 5", "Flights", icon="plane")
        self.assertEqual((lay.width, lay.value.height()), (109.0, 56.0))
        self.assertEqual((lay.icon.x(), lay.icon.y(), lay.icon.width()), (0.0, 0.0, 63.0))
        _, tiny = self.lay(" 5", "Flights", icon="plane", size="tiny")
        self.assertEqual((tiny.value.height(), tiny.icon.y()), (29.0, 1.0))   # measured: 29, 1
        _, mini = self.lay(" 5", "Flights", icon="plane", size="mini")
        self.assertEqual((mini.value.height(), mini.icon.y()), (22.0, 1.0))

    def test_image_in_the_value(self):
        img = QImage(42, 42, QImage.Format.Format_RGB32)
        _, lay = self.lay(" 42", "Team Members", image=img)
        self.assertEqual((lay.image.width(), lay.image.height()), (42.0, 42.0))
        self.assertEqual((lay.image.y(), lay.value.height()), (7.0, 56.0))   # bottom on the baseline
        tall = QImage(84, 84, QImage.Format.Format_RGB32)
        self.assertEqual(st._image_size(tall), (42, 42))             # `max-height: 3rem`

    def test_value_rejects_both_an_icon_and_an_image(self):
        with self.assertRaises(ValueError):
            st.Value(("1",), icon="plane", image=QImage(1, 1, QImage.Format.Format_RGB32))
        with self.assertRaises(ValueError):
            st.Value(("1",), icon="no-such-icon")

    def test_floated_right_sits_at_the_right_of_the_available_width(self):
        w = st.Statistic("22", "Saves", floated="right", available_width=440.0)
        self.assertEqual((w.width(), w.box_rect().x(), w.box_rect().width()), (440, 376.0, 64.0))
        left = st.Statistic("22", "Saves", floated="left", available_width=440.0)
        self.assertEqual((left.width(), left.box_rect().x()), (64, 0.0))


class GroupTest(unittest.TestCase):
    def test_a_group_row(self):
        gl = st.group_layout([(64.0, 76.0), (173.0, 76.0), (68.0, 76.0)], 440.0)
        # measured: group 482 x 90 starting 21 px left of the cell; items at x 0, 106, 321
        self.assertEqual(gl.box.getRect(), (-21.0, 0.0, 482.0, 90.0))
        self.assertEqual([r.x() for r in gl.items], [0.0, 106.0, 321.0])
        self.assertEqual({r.y() for r in gl.items}, {0.0})

    def test_counted_items_have_a_minimum_width_and_wrap(self):
        w = st.min_width(440.0, "three")
        self.assertEqual(w, 146.65625)
        gl = st.group_layout([(max(64.0, w), 76.0), (max(173.0, w), 76.0),
                              (max(68.0, w), 76.0)], 440.0, "three")
        self.assertEqual(gl.box.getRect(), (0.0, 0.0, 440.0, 180.0))      # measured: 440 x 180
        self.assertEqual([(r.x(), r.y()) for r in gl.items],
                         [(0.0, 0.0), (146.65625, 0.0), (0.0, 90.0)])

    def test_widget_places_items_and_reports_the_group_box(self):
        from harness import qt_driver
        qt_driver.app()
        g = st.Statistics([("22", "Saves"), ("31,200", "Views")], available_width=440.0)
        self.assertEqual([c.x() for c in g.statistics], [0, 106])
        self.assertEqual(g.box_dict()["x"], -21.0)


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_paints_the_value_over_the_label(self):
        w = st.Statistic("22", "Saves", colour_name="red")
        img = w.grab().toImage()
        self.assertEqual((img.width(), img.height()), (64, 76))
        cols = {img.pixelColor(x, y).name() for x in range(64) for y in range(56)}
        self.assertIn("#db2828", cols)                              # a covered stem pixel

    def test_inverted_has_white_text_on_its_own_background(self):
        from PySide6.QtGui import QColor
        w = st.Statistic("22", "Saves", inverted=True, background=QColor("#1b1c1d"))
        img = w.grab().toImage()
        self.assertEqual(img.pixelColor(0, 0).name(), "#1b1c1d")
        self.assertIn("#ffffff", {img.pixelColor(x, y).name() for x in range(64)
                                  for y in range(56)})


if __name__ == "__main__":
    unittest.main()
