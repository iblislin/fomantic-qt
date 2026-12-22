# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.message: message.css's flow layout, types and the fade dismissal."""

import unittest

from PySide6.QtCore import QPointF

from fomantic_qt import message
from fomantic_qt._css import css_colour as rgba
from harness import qt_driver


class QtCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()


class ShadowParseTest(unittest.TestCase):
    def test_inset_ring_and_the_invisible_offset_shadow(self):
        a, b = message.parse_shadows(message.TOKENS["boxShadow"])
        self.assertTrue(a.inset)
        self.assertEqual((a.x, a.y, a.blur, a.spread, rgba(a.colour)),
                         (0, 0, 0, 1, "rgba(34, 36, 38, 0.22)"))
        self.assertFalse(b.inset)
        self.assertEqual(b.colour.alpha(), 0)

    def test_inset_may_come_first(self):
        (a,) = message.parse_shadows("inset 0px 0px 0px 1px rgba(1, 2, 3, 0.5)")
        self.assertTrue(a.inset)


class TypeTest(unittest.TestCase):
    def test_types_use_their_background_text_border_and_header_colours(self):
        s = message.resolve("positive")
        self.assertEqual([c.name() for c in (s.background, s.color, s.ring, s.header_color)],
                         ["#fcfff5", "#2c662d", "#a3c293", "#1a531b"])

    def test_success_is_positive_and_error_is_negative(self):
        for a, b in (("success", "positive"), ("error", "negative")):
            x, y = message.resolve(a), message.resolve(b)
            self.assertEqual([c.name() for c in (x.background, x.color, x.ring, x.header_color)],
                             [c.name() for c in (y.background, y.color, y.ring, y.header_color)])

    def test_default_header_inherits_the_text_colour(self):
        s = message.resolve()
        self.assertEqual(rgba(s.header_color), rgba(s.color))
        self.assertEqual(rgba(s.ring), "rgba(34, 36, 38, 0.22)")

    def test_unknown_type(self):
        with self.assertRaises(ValueError):
            message.resolve("primary")


class LayoutTest(QtCase):
    def test_header_and_paragraph_height(self):
        lay = message.layout("Heading", "Text", width=368)
        # 14 + 20 (header, first child) + 3.5 (.header + p) + 20 + 14
        self.assertEqual(lay.height, 71.5)
        h, p = lay.block("header"), lay.block("text")
        self.assertEqual((h.y, h.margin_top), (14.0, 0.0))
        self.assertEqual((p.y, p.margin_top), (37.5, 3.5))

    def test_a_close_icon_is_the_first_child_so_the_header_keeps_its_negative_margin(self):
        lay = message.layout("Heading", "Text", closable=True, width=368)
        h = lay.block("header")
        self.assertAlmostEqual(h.margin_top, -2.2857, places=3)
        self.assertEqual(h.y, 14 - 2.28125)          # LayoutUnit: truncated to 1/64
        self.assertAlmostEqual(lay.height, 14 - 2.28125 + 20 + 3.5 + 20 + 14, places=4)
        c = lay.close
        self.assertEqual((c.y(), c.height()), (11.0, 14.0))
        self.assertEqual(c.right(), 368 - 7)
        self.assertAlmostEqual(c.width(), 16.515625)  # 1.18em in 1/64 px

    def test_list_items_are_indented_one_em_and_separated_by_0_3em(self):
        lay = message.layout("Heading", items=("One", "Two"), width=368)
        ul, a, b = lay.block("list"), lay.block("li1"), lay.block("li2")
        self.assertEqual((ul.margin_top, ul.y), (7.0, 41.0))      # 14 + 20 + 0.5em
        self.assertEqual((a.x, a.w), (21 + 14, 326 - 14))
        self.assertEqual(b.y - a.y, 20 + 4.1875)                 # 0.3em = 4.2 px -> 4.1875
        self.assertEqual(ul.h, 44.1875)
        self.assertEqual(lay.height, 14 + 20 + 7 + 44.1875 + 14)

    def test_a_paragraph_before_a_list_collapses_its_bottom_margin_with_the_lists_top(self):
        lay = message.layout(text="Text", items=("One",), width=368)
        self.assertEqual(lay.block("text").margin_bottom, 10.5)
        self.assertEqual(lay.block("list").y, 14 + 20 + 10.5)    # max(0.75em, 0.5em)

    def test_icon_message_centres_the_content_against_the_icon(self):
        lay = message.layout("Heading", "Text", icon="inbox", width=368)
        self.assertEqual((lay.icon.width(), lay.icon.height()), (47.0, 42.0))
        self.assertAlmostEqual(lay.icon.right() + 25.2, lay.content.x(), places=4)
        self.assertEqual(lay.height, 70.0)
        self.assertEqual(lay.content.y(), 14 + (42 - lay.content.height()) / 2)
        self.assertAlmostEqual(lay.block("header").margin_top, -2.2857, places=3)

    def test_icon_glyph_width_rounds_half_up(self):
        widths = {s: message.layout("h", "t", icon="inbox", size=s).icon.width()
                  for s in message.SIZES}
        self.assertEqual(widths, {"mini": 37, "tiny": 41, "small": 44, "medium": 47, "large": 54,
                                  "big": 61, "huge": 68, "massive": 81})

    def test_compact_shrinks_to_the_widest_block(self):
        lay = message.layout(text="A compact message.", compact=True)
        self.assertEqual(lay.width, 126 + 42)
        self.assertEqual(lay.height, 48.0)

    def test_sizes_scale_padding_and_text(self):
        lay = message.layout("Heading", "Text", size="massive", width=368)
        self.assertEqual((lay.f, lay.pad), (24.0, (24.0, 36.0)))
        self.assertAlmostEqual(lay.block("header").font_px, 27.4286, places=3)

    def test_long_text_wraps_in_whole_lines(self):
        lay = message.layout(text="word " * 40, width=200)
        p = lay.block("text")
        self.assertGreater(len(p.lines), 1)
        self.assertEqual(p.h, len(p.lines) * 20)

    def test_unknown_size(self):
        with self.assertRaises(ValueError):
            message.layout("h", size="colossal")


class WidgetTest(QtCase):
    def make(self, **kw):
        kw.setdefault("header", "Heading")
        kw.setdefault("text", "Text")
        kw.setdefault("width", 368)
        m = message.Message(**kw)
        self.addCleanup(qt_driver.dispose, m)
        return m

    def test_size_is_the_snapped_layout(self):
        m = self.make(closable=True)
        self.assertEqual((m.width(), m.height()), (368, 69))     # 69.21875
        self.assertEqual(m.box_dict()["height"], m.layout().height)

    def test_dismiss_fades_out_in_300_ms_then_hides(self):
        m = self.make(closable=True)
        closed = []
        m.closed.connect(lambda: closed.append(1))
        m.show()
        m.dismiss()
        self.assertEqual((m.phase(), m.state()), ("out", "dismiss"))
        a = m._fade
        self.assertEqual(a.duration(), 300)
        a.pause()
        a.setCurrentTime(75)
        self.assertAlmostEqual(m.fade_opacity(), 1 - 0.4085, places=3)   # fadeOut: 1 - ease(0.25)
        a.setCurrentTime(300)
        self.assertEqual((m.phase(), m.fade_opacity(), closed), ("hidden", 0.0, [1]))
        self.assertTrue(m.isHidden())

    def test_a_second_dismiss_while_fading_is_queued_and_fades_the_message_back_in(self):
        m = self.make(closable=True)
        m.show()
        m.dismiss()
        m.dismiss()
        self.assertEqual(m.phase(), "out")
        m._fade.setCurrentTime(300)
        self.assertEqual((m.phase(), m.state()), ("in", "show"))
        m._fade.setCurrentTime(300)
        self.assertEqual((m.phase(), m.fade_opacity()), ("visible", 1.0))

    def test_hide_now_and_show_now_skip_the_fade(self):
        m = self.make()
        m.show()
        m.hide_now()
        self.assertEqual((m.phase(), m.state(), m.isHidden()), ("hidden", "hidden", True))
        m.show_now()
        self.assertEqual((m.phase(), m.isHidden()), ("visible", False))

    def test_an_idle_fade_animation_does_not_change_the_opacity(self):
        m = self.make()
        m._fade.setCurrentTime(300)     # what a driver's settle() does to every animation
        self.assertEqual((m.phase(), m.fade_opacity()), ("visible", 1.0))

    def test_hovering_the_close_icon_fades_its_opacity_to_1(self):
        m = self.make(closable=True)
        self.assertEqual(m.track("close-opacity").value, 0.7)
        c = m.layout().close.center()
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        QApplication.sendEvent(m, QMouseEvent(
            QEvent.Type.MouseMove, QPointF(c), m.mapToGlobal(QPointF(c)), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        self.assertEqual((m.state(), m.close_hovered()), ("hover-close", True))
        a = m.track("close-opacity").anim
        a.pause()
        a.setCurrentTime(a.duration())
        self.assertEqual(m.track("close-opacity").value, 1.0)

    def test_set_kind_transitions_colour_background_and_ring_over_0_1_s(self):
        m = self.make()
        m.set_kind("negative")
        for prop in ("color", "background", "box-shadow"):
            self.assertEqual(m.track(prop).anim.duration(), 100)
            self.assertEqual(m.track(prop).end.name(), {
                "color": "#9f3a38", "background": "#fff6f6", "box-shadow": "#e0b4b4"}[prop])

    def test_declared_transitions(self):
        m = self.make(closable=True)
        d = message.declared_transitions(m)
        self.assertEqual([(x.get("part"), x["property"], x["duration_ms"]) for x in d],
                         [(None, "opacity", 100.0), (None, "color", 100.0),
                          (None, "background", 100.0), (None, "box-shadow", 100.0),
                          ("close", "opacity", 100.0)])

    def test_icon_needs_a_known_advance_and_a_phosphor_glyph(self):
        with self.assertRaises(ValueError):
            message.Message(icon="home")


if __name__ == "__main__":
    unittest.main()
