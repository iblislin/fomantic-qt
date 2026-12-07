# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.step: `.ui.steps` flattened from step.css 2.9.4."""

import re
import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from fomantic_qt import step as st
from fomantic_qt._css import css_colour as rgba
from harness import paths
from harness.components import step as hs


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


def rule_prop(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose comma-separated selector list names ``selector``."""
    found = None
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for m in re.finditer(r"([^{}]+)\{([^}]*)\}", css):
        if selector in [s.strip() for s in m.group(1).split(",")]:
            hit = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(2))
            if hit:
                found = hit.group(1).strip()
    if found is None:
        raise AssertionError(f"{selector} {{ {prop} }}")
    return found


class StepCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "step.css").read_text()

    def test_steps_and_step_boxes(self):
        c = self.css
        self.assertEqual(decl(c, ".ui.steps:not(.circular)", "border"), st.TOKENS["stepsBorder"])
        self.assertEqual(decl(c, ".ui.steps:not(.circular)", "line-height"),
                         st.TOKENS["lineHeight"])
        self.assertEqual(decl(c, ".ui.steps:not(.circular) .step", "padding"),
                         f"{st.TOKENS['verticalPadding']} {st.TOKENS['horizontalPadding']}")
        self.assertEqual(decl(c, ".ui.steps:not(.circular) .step", "border-right"),
                         st.TOKENS["divider"])
        self.assertEqual(decl(c, ".ui.steps:not(.circular) .step::after", "width"),
                         st.TOKENS["arrowSize"])
        self.assertEqual(decl(c, ".ui.steps:not(.circular) .step::after", "transform"),
                         "translateY(-50%) translateX(50%) rotate(-45deg)")
        self.assertEqual(decl(c, ".ui.steps:not(.circular) .step::after", "border-width"),
                         st.TOKENS["arrowBorderWidth"])

    def test_content_rules(self):
        c = self.css
        self.assertEqual(decl(c, ".ui.steps .step .title", "font-size"), st.TOKENS["titleFontSize"])
        self.assertEqual(decl(c, ".ui.steps .step .description", "font-size"),
                         st.TOKENS["descriptionFontSize"])
        self.assertEqual(decl(c, ".ui.steps .step .title ~ .description", "margin-top"),
                         st.TOKENS["descriptionDistance"])
        self.assertEqual(decl(c, ".ui.steps .step > i.icon", "font-size"), st.TOKENS["iconSize"])
        self.assertEqual(decl(c, ".ui.steps .step > i.icon", "margin"),
                         f"0 {st.TOKENS['iconDistance']} 0 0")
        self.assertEqual(decl(c, ".ui.steps:not(.vertical) .step > i.icon", "width"), "auto")

    def test_colour_rules(self):
        c, T = self.css, st.TOKENS
        pairs = ((".ui.steps:not(.circular) .step.active", "background", "activeBackground"),
                 (".ui.steps:not(.circular) .step.active .title", "color", "activeColor"),
                 (".ui.steps:not(.circular) .disabled.step", "background", "disabledBackground"),
                 (".ui.steps .active.step i.icon", "color", "activeIconColor"),
                 (".ui.steps:not(.circular) .link.step:hover", "background", "hoverBackground"),
                 (".ui.steps:not(.circular) .link.step:hover", "color", "hoverColor"),
                 (".ui.steps:not(.circular) .link.active.step:hover", "background",
                  "activeHoverBackground"),
                 (".ui.steps .step .description", "color", "descriptionColor"))
        for selector, prop, token in pairs:
            self.assertEqual(rgba(st.colour(rule_prop(c, selector, prop))),
                             rgba(st.colour(T[token])), selector)
        self.assertEqual(rgba(st.colour(rule_prop(c, ".ui.steps:not(.circular) .disabled.step "
                                                  ".title", "color"))),
                         rgba(st.colour(T["disabledColor"])))

    def test_transitions_equal_the_rules(self):
        self.assertEqual(decl(self.css, ".ui.steps:not(.circular) .step", "transition"),
                         "background-color 0.1s ease, opacity 0.1s ease, color 0.1s ease, "
                         "box-shadow 0.1s ease")
        self.assertEqual({t["property"] for t in st.TRANSITIONS}, set(st.TRANSITION_PROPS))
        self.assertEqual({t["part"] for t in st.TRANSITIONS}, {"step", "arrow"})

    def test_sizes_equal_the_rules(self):
        for size in st.SIZES:
            self.assertEqual(decl(self.css, f".ui.{size}.steps .step,\n.ui.{size}.step",
                                  "font-size"), st.TOKENS[size], size)


class ColourTest(unittest.TestCase):
    def test_a_default_step_and_the_states(self):
        c = st.resolve_colours(st.StepSpec(title="a"))
        self.assertEqual((rgba(c.background), rgba(c.colour), rgba(c.description)),
                         ("rgba(255, 255, 255, 1)", "rgba(0, 0, 0, 0.87)", "rgba(0, 0, 0, 0.87)"))
        a = st.resolve_colours(st.StepSpec(title="a", active=True))
        self.assertEqual((rgba(a.background), rgba(a.title), rgba(a.icon)),
                         ("rgba(243, 244, 245, 1)", "rgba(65, 131, 196, 1)", "rgba(0, 0, 0, 0.85)"))
        d = st.resolve_colours(st.StepSpec(title="a", disabled=True))
        self.assertEqual((rgba(d.colour), rgba(d.title), rgba(d.description), rgba(d.icon)),
                         ("rgba(40, 40, 40, 0.3)",) * 4)
        done = st.resolve_colours(st.StepSpec(icon="truck", completed=True))
        self.assertEqual(rgba(done.glyph), "rgba(33, 186, 69, 1)")

    def test_hover_applies_to_a_link_only_and_an_active_link_has_its_own_rule(self):
        link = st.StepSpec(title="a", link=True)
        self.assertEqual(rgba(st.resolve_colours(link, True).background), "rgba(249, 250, 251, 1)")
        self.assertEqual(rgba(st.resolve_colours(link, True).colour), "rgba(0, 0, 0, 0.8)")
        self.assertEqual(rgba(st.resolve_colours(st.StepSpec(title="a"), True).background),
                         "rgba(255, 255, 255, 1)")
        both = st.StepSpec(title="a", link=True, active=True)
        h = st.resolve_colours(both, True)
        self.assertEqual((rgba(h.background), rgba(h.colour)),
                         ("rgba(220, 221, 222, 1)", "rgba(0, 0, 0, 0.87)"))

    def test_disabled_comes_last_but_leaves_an_active_icon_its_colour(self):
        both = st.resolve_colours(st.StepSpec(title="a", icon="truck", active=True, disabled=True))
        self.assertEqual(rgba(both.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(both.title), "rgba(40, 40, 40, 0.3)")
        self.assertEqual(rgba(both.icon), "rgba(0, 0, 0, 0.85)")
        with self.assertRaises(ValueError):
            st.StepSpec(text="a", title="b")
        with self.assertRaises(ValueError):
            st.StepSpec(icon="no-such-icon")


class LayoutTest(unittest.TestCase):
    """The layout against what Chromium reported (getBoundingClientRect, relative to the steps'
    own border box)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_three_steps_with_icons_titles_and_descriptions(self):
        specs, opts, _ = hs._steps("default")
        lay = st.layout(specs, **opts)
        self.assertEqual((lay.box.width(), lay.box.height()), (719.0, 70.390625))
        self.assertEqual([s.rect.getRect() for s in lay.steps],
                         [(1.0, 1.0, 282.0, 68.390625), (283.0, 1.0, 247.0, 68.390625),
                          (530.0, 1.0, 188.0, 68.390625)])
        s1 = lay.steps[0]
        self.assertEqual(s1.icon.getRect(), (29.0, 17.6875, 44.0, 35.0))
        self.assertEqual(s1.content.getRect(), (87.0, 17.0, 167.0, 36.390625))
        self.assertEqual(s1.title.getRect(), (87.0, 17.0, 167.0, 18.28125))
        self.assertEqual(s1.description.getRect(), (87.0, 38.53125, 167.0, 14.859375))
        self.assertEqual([lay.steps[i].icon.width() for i in range(3)], [44.0, 39.0, 13.0])
        self.assertEqual(lay.steps[2].content.y(), 26.046875)      # a title alone, centred
        self.assertEqual((s1.border_right, lay.steps[2].border_right), (1.0, 0.0))

    def test_plain_text_steps_take_the_steps_line_height(self):
        lay = st.layout([st.StepSpec(text="Shipping"), st.StepSpec(text="Billing")])
        self.assertEqual((lay.box.width(), lay.box.height()), (204.0, 50.0))
        self.assertEqual([s.rect.getRect() for s in lay.steps],
                         [(1.0, 1.0, 110.0, 48.0), (111.0, 1.0, 92.0, 48.0)])

    def test_the_arrow_is_a_snapped_box_turned_about_the_padding_boxs_edge(self):
        specs, opts, _ = hs._steps("default")
        lay = st.layout(specs, **opts)
        a = lay.steps[0].arrow
        self.assertEqual((a.centre.x(), a.centre.y(), a.size, a.width), (282.0, 35.0, 16.0, 16.0))
        self.assertIsNone(lay.steps[2].arrow)                     # none after the last step
        self.assertEqual(st.arrow_matrix(16.0), "matrix(0.707107, -0.707107, 0.707107, "
                                                "0.707107, 8, -8)")

    def test_a_vertical_step_keeps_the_icons_own_width_and_shows_the_active_arrow_only(self):
        specs, opts, _ = hs._steps("vertical")
        lay = st.layout(specs, **opts)
        self.assertEqual(lay.box.width(), 280.296875)
        self.assertEqual(lay.steps[0].icon.width(), 41.296875)         # 1.18em of 35 px
        self.assertEqual([s.arrow is not None for s in lay.steps], [False, True, False])
        self.assertEqual([s.border_bottom for s in lay.steps], [1.0, 1.0, 0.0])
        self.assertEqual(len({s.rect.width() for s in lay.steps}), 1)   # they stretch

    def test_a_fluid_row_shares_the_extra_width_equally(self):
        specs, opts, _ = hs._steps("fluid")
        lay = st.layout(specs, available_width=920.0, **opts)
        self.assertEqual(lay.box.width(), 920.0)
        natural = st.layout(specs, available_width=920.0)
        extra = [a.rect.width() - b.rect.width() for a, b in zip(lay.steps, natural.steps)]
        self.assertAlmostEqual(extra[0], extra[1], places=1)
        self.assertAlmostEqual(sum(s.rect.width() for s in lay.steps), 918.0, places=1)

    def test_attached_steps_overhang_by_the_rules_and_keep_one_side_square(self):
        specs, opts, _ = hs._steps("attached")
        lay = st.layout(specs, available_width=920.0, **opts)
        self.assertEqual(lay.box.width(), 922.0)
        self.assertEqual(lay.radius, (4.0, 4.0, 0.0, 0.0))
        self.assertEqual(lay.steps[0].radii, (4.0, 0.0, 0.0, 0.0))
        bottom = st.layout(specs, available_width=920.0, attached="bottom")
        self.assertEqual(bottom.radius, (0.0, 0.0, 4.0, 4.0))

    def test_a_size_scales_the_em_lengths_but_not_the_line_height(self):
        specs, opts, _ = hs._steps("massive")
        lay = st.layout(specs, **opts)
        self.assertEqual(lay.line_height, 16.0)
        s = lay.steps[0]
        self.assertEqual(s.padding[0], 27.421875)        # 1.14285714em of 24 px, a LayoutUnit
        self.assertEqual(s.font_px, 24.0)

    def test_an_ordered_step_has_a_counter_before_its_content(self):
        specs, opts, _ = hs._steps("ordered")
        lay = st.layout(specs, **opts)
        self.assertEqual([r.text for r in lay.steps[0].runs if r.role == "number"], ["1"])
        self.assertEqual(lay.steps[0].number.height(), 16.0)         # the steps' line height
        self.assertEqual(lay.steps[1].runs[0].text, "2")

    def test_the_completed_icon_is_a_square_em_wide(self):
        self.assertEqual(st.icon_width("truck", 35.0, True), 35.0)
        self.assertEqual(st.icon_width("truck", 35.0, False), 44.0)
        self.assertEqual(st.icon_width("info", 35.0, False), 13.0)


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

    def links(self):
        specs, opts, _ = hs._steps("links")
        return st.Steps(specs, **opts)

    def test_a_link_step_takes_the_pointer_and_a_disabled_one_lets_it_through(self):
        w = self.links()
        o = w.margins[3]
        r = w.layout_now().steps[0].rect.center()
        self.move(w, r.x() + o, r.y() + o)
        self.assertEqual((w.hover_index(), w.state()), (0, "hover"))
        r = w.layout_now().steps[1].rect.center()
        self.move(w, r.x() + o, r.y() + o)
        self.assertEqual((w.hover_index(), w.state()), (1, "hover-active"))
        r = w.layout_now().steps[3].rect.center()
        self.move(w, r.x() + o, r.y() + o)
        self.assertEqual(w.hover_index(), -1)

    def test_a_plain_step_is_not_hovered(self):
        w = st.Steps([st.StepSpec(title="a"), st.StepSpec(title="b")])
        w.set_hover(0)
        self.assertEqual(w.hover_index(), -1)

    def test_the_hover_fades_the_background_in_a_tenth_of_a_second(self):
        w = self.links()
        w.set_hover(0)
        tracks = [t for t in w.tracks() if t.anim.duration() == 100]
        self.assertEqual(len(tracks), len(w.tracks()))
        bg = w._tracks[0]["step"]["background-color"]
        bg.anim.pause()
        bg.anim.setCurrentTime(50)
        mid = w.background_of(0)
        self.assertTrue(249 < mid.red() < 255)

    def test_declared_transitions_read_back_the_live_timing(self):
        w = self.links()
        got = {(d["part"], d["property"]) for d in st.declared_transitions(w)}
        self.assertIn(("s1", "background-color"), got)
        self.assertIn(("arrow3", "box-shadow"), got)
        self.assertNotIn(("arrow4", "color"), got)            # the last step has no arrow
        self.assertEqual({d["duration_ms"] for d in st.declared_transitions(w)}, {100.0})

    def test_a_click_is_an_activation_with_the_step_under_the_pointer(self):
        from PySide6.QtTest import QTest
        w = self.links()
        seen = []
        w.activated.connect(seen.append)
        o = w.margins[3]
        for i in (0, 3):
            c = w.layout_now().steps[i].rect.center()
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             QPointF(c.x() + o, c.y() + o).toPoint())
        self.assertEqual(seen, [0, -1])


class ArrowPointTest(unittest.TestCase):
    """The square where the arrow's two rules overlap (its point) is painted, not a hole."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_the_rules_union_has_the_corner(self):
        a = hs._layout("default").steps[0].arrow
        _, ring = st.arrow_shape(a)
        hw, hh = a.width / 2, a.height / 2
        self.assertTrue(ring.contains(QPointF(hw - 0.5, hh - 0.5)))   # the overlap
        self.assertTrue(ring.contains(QPointF(hw - 0.5, 0.0)))        # the right rule
        self.assertFalse(ring.contains(QPointF(0.0, 0.0)))            # the fill, not a rule

    def test_the_tip_pixel_is_rule_coloured_at_4x(self):
        from PySide6.QtGui import QColor, QImage, QPainter
        a = hs._layout("default").steps[0].arrow
        img = QImage(160, 160, QImage.Format.Format_RGB32)
        img.fill(QColor("#ffffff"))
        img.setDevicePixelRatio(4)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.translate(20 - a.centre.x(), 20 - a.centre.y())
        st.paint_arrow(p, a, QColor("#ffffff"), QColor("#000000"))
        p.end()
        tip = a.size * 0.7071
        x, y = int((20 + tip - 0.7071) * 4), int(20 * 4)
        self.assertEqual(QColor(img.pixel(x, y)).red(), 0)


class HarnessMarkupTest(unittest.TestCase):
    def test_the_markup_is_generated_from_the_specs(self):
        html = hs.inner_html("states")
        self.assertIn('<div class="completed step"><i class="truck icon"></i>', html)
        self.assertIn('<div class="active step">', html)
        self.assertIn('<div class="disabled step">', html)
        self.assertIn('<div class="active disabled step">', html)
        self.assertIn('<a class="active step">', hs.inner_html("links"))
        self.assertIn('<div class="step">Shipping</div>', hs.inner_html("plain"))

    def test_every_variant_fits_its_cell(self):
        from harness import qt_driver
        qt_driver.app()
        for v in hs.VARIANTS:
            lay = hs._layout(v)
            self.assertLess(lay.box.height() + 2 * hs.OUTSET, hs.CELL, v)
            self.assertLessEqual(lay.box.width(), hs.AVAIL + 2, v)
            self.assertLessEqual(len(lay.steps), hs.MAX_STEPS, v)


if __name__ == "__main__":
    unittest.main()
