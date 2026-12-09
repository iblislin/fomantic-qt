# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.popup: popup.css's cascade, popup.js's placement and the hover
behaviour of the popup module's defaults."""

import unittest

from PySide6.QtCore import QRectF
from PySide6.QtTest import QTest

from fomantic_qt import popup
from fomantic_qt._css import css_colour as rgba


class StyleTest(unittest.TestCase):
    def test_default(self):
        s = popup.resolve()
        b = s.box
        self.assertEqual(rgba(b.background), "rgba(255, 255, 255, 1)")
        self.assertEqual(rgba(b.color), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(b.font_px, 14.0)
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 1.0))
        self.assertEqual(rgba(b.border_color), "rgba(212, 212, 213, 1)")
        self.assertAlmostEqual(b.padding[0], 0.833 * 14, places=4)
        self.assertEqual(b.padding[1], 14.0)
        self.assertEqual(len(b.shadows), 2)
        self.assertEqual(s.arrow.size, 10.0)
        self.assertAlmostEqual(s.arrow.offset, -4.3, places=4)
        self.assertEqual(rgba(s.arrow.shadow.colour), "rgba(186, 186, 188, 1)")

    def test_inverted_drops_border_shadow_and_arrow_outline(self):
        s = popup.resolve(inverted=True)
        self.assertEqual(rgba(s.box.background), "rgba(27, 28, 29, 1)")
        self.assertEqual(rgba(s.box.color), "rgba(255, 255, 255, 1)")
        self.assertEqual(s.box.border_width, (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(s.box.shadows, [])
        self.assertIsNone(s.arrow.shadow)
        self.assertEqual(rgba(s.arrow.background), "rgba(27, 28, 29, 1)")

    def test_em_lengths_follow_the_size_but_the_radius_does_not(self):
        t = popup.resolve(size="tiny")
        self.assertEqual(t.box.font_px, 12.0)
        self.assertAlmostEqual(t.box.padding[0], 0.833 * 12, places=4)
        self.assertAlmostEqual(t.arrow.size, 10 * 12 / 14, places=4)
        self.assertEqual(t.box.radius, 4.0)   # 0.2857rem, not em

    def test_arrow_outline_points_away_from_the_popup(self):
        shadow = {p: popup.resolve(p).arrow.shadow for p in popup.POSITIONS}
        self.assertEqual((shadow["top center"].x, shadow["top center"].y), (1.0, 1.0))
        self.assertEqual((shadow["bottom center"].x, shadow["bottom center"].y), (-1.0, -1.0))
        self.assertEqual((shadow["left center"].x, shadow["left center"].y), (1.0, -1.0))
        self.assertEqual((shadow["right center"].x, shadow["right center"].y), (-1.0, 1.0))

    def test_unknown_position_or_size_is_an_error(self):
        with self.assertRaises(ValueError):
            popup.resolve("middle")
        with self.assertRaises(ValueError):
            popup.resolve(size="gigantic")


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_width_is_text_plus_chrome_and_height_uses_layout_units(self):
        lay = popup.layout(popup.resolve(), "Save changes")
        self.assertEqual(lay.width, 83.0 + 28 + 2)
        # 2 px border + 2 x 11.65625 (0.833em truncated to 1/64) + a 20 px line
        self.assertEqual(lay.height, 2 + 2 * 11.65625 + 20)

    def test_header_adds_its_line_and_the_gap(self):
        plain = popup.layout(popup.resolve(), "Save changes").height
        lay = popup.layout(popup.resolve(), "Save changes", "Heads up")
        self.assertEqual(lay.height - plain, 19.1875 + 7)   # 1.2 x 16 px truncated, 0.5em

    def test_long_text_wraps_at_max_width(self):
        text = "word " * 40
        lay = popup.layout(popup.resolve(), text)
        self.assertEqual(lay.width, 250.0)
        self.assertGreater(len(lay.content_lines), 1)

    def test_tiny_line_height_is_a_rounded_fixed_length(self):
        lay = popup.layout(popup.resolve(size="tiny"), "Save changes")
        # 2 px border + 2 x 9.984375 (0.833em of 12 px truncated) + 17.140625 (1.4285em
        # of 12 px rounded to 1/64): the height Chromium reports for a tiny popup
        self.assertEqual(lay.height, 2 + 2 * 9.984375 + 17.140625)

    CJK = "按下錄音鍵後開始說話，放開時會把辨識出的文字貼到目前的視窗裡。「繁體中文」的標點不應該出現在行首，例如，句號。"

    def test_cjk_text_wraps_between_characters_at_max_width(self):
        lay = popup.layout(popup.resolve(), self.CJK)
        self.assertEqual(lay.width, 250.0)
        self.assertGreater(len(lay.content_lines), 2)
        self.assertEqual("".join(lay.content_lines), self.CJK)

    def test_no_cjk_line_starts_with_a_closing_mark_or_ends_with_an_opening_one(self):
        lay = popup.layout(popup.resolve(), self.CJK)
        for line in lay.content_lines:
            self.assertNotIn(line[0], "，。、」』）；：！？")
            self.assertNotIn(line[-1], "「『（")

    def test_a_newline_is_a_line_break_in_the_text_and_the_header(self):
        lay = popup.layout(popup.resolve(), "Save\nchanges", "Heads\nup")
        self.assertEqual(lay.content_lines, ["Save", "changes"])
        self.assertEqual(lay.header_lines, ["Heads", "up"])
        # 2 px border + 2 x 11.65625 + two 20 px lines, two 19.1875 px header lines and the gap
        self.assertEqual(lay.height, 2 + 2 * 11.65625 + 2 * 20 + 2 * 19.1875 + 7)

    def test_the_width_is_the_widest_paragraph(self):
        wide = popup.layout(popup.resolve(), "Save changes").width
        self.assertEqual(popup.layout(popup.resolve(), "Save\nchanges\nSave changes").width, wide)

    def test_max_width_is_250_px_at_the_default_root_em(self):
        self.assertEqual(popup.resolve().max_width, 250.0)

    def test_max_width_scales_with_the_configured_root_em(self):
        from tests.test_configure import _run
        res = _run("""
            import fomantic_qt
            fomantic_qt.configure(em_px=28.0)
            from fomantic_qt import popup
            print(json.dumps({"max": popup.resolve().max_width,
                              "width": popup.layout(popup.resolve(), "word " * 80).width}))
        """)
        self.assertEqual(res["max"], 500.0)
        self.assertEqual(res["width"], 500.0)


class PlacementTest(unittest.TestCase):
    TARGET = QRectF(140, 84, 80, 31)

    def box(self, position, w=113.0, h=45.3125, distance=10.0):
        return popup.place(position, self.TARGET, w, h, distance)

    def test_center_positions(self):
        top = self.box("top center")
        self.assertAlmostEqual(top.bottom(), 74.0)
        self.assertAlmostEqual(top.center().x(), 180.0)
        bottom = self.box("bottom center")
        self.assertAlmostEqual(bottom.top(), 125.0)
        left = self.box("left center")
        self.assertAlmostEqual(left.right(), 130.0)
        self.assertAlmostEqual(left.center().y(), 99.5)
        right = self.box("right center")
        self.assertAlmostEqual(right.left(), 230.0)

    def test_left_and_right_align_to_the_target_edges(self):
        self.assertAlmostEqual(self.box("top left").left(), 140.0)
        self.assertAlmostEqual(self.box("bottom right").right(), 220.0)

    def test_a_narrow_target_moves_the_arrow_not_the_popup_edge(self):
        narrow = QRectF(100, 50, 30, 20)   # <= 2 x arrowPixelsFromEdge wide
        box = popup.place("top left", narrow, 113.0, 45.0, 10.0)
        self.assertAlmostEqual(box.left(), 100 + 15 - 20)

    def test_right_aligned_positions_use_the_same_offset_direction_as_popup_js(self):
        # popup.js: `right: parent.width - target.left - target.width - offset`, i.e. the
        # popup's right edge is at target.right + offset; `left: target.left + offset`.
        for position in ("top right", "bottom right"):
            self.assertAlmostEqual(popup.place(position, self.TARGET, 113.0, 45.0, 10.0,
                                               offset=5.0).right(), 225.0)
        for position in ("top left", "bottom left"):
            self.assertAlmostEqual(popup.place(position, self.TARGET, 113.0, 45.0, 10.0,
                                               offset=5.0).left(), 145.0)

    def test_a_narrow_target_gets_its_arrow_centred_for_every_edge_aligned_position(self):
        narrow = QRectF(100, 50, 8, 20)    # an 8 px heatmap cell
        style = popup.resolve()
        for position in ("top left", "bottom left", "top right", "bottom right"):
            box = popup.place(position, narrow, 113.0, 45.0, 10.0)
            arrow = popup.arrow_centre(style, QRectF(0, 0, 113.0, 45.0), position)
            # popup.js aims 20 px (arrowPixelsFromEdge) from the edge: the arrow sits 14 px
            # + half its width from the padding box, 1 px inside the border box's edge
            self.assertAlmostEqual(box.left() + arrow.x(), narrow.center().x(), msg=position)

    def test_a_target_wider_than_two_arrow_edges_is_not_corrected(self):
        wide = QRectF(100, 50, 41, 20)
        self.assertAlmostEqual(popup.place("top right", wide, 113.0, 45.0, 10.0).right(), 141.0)
        self.assertAlmostEqual(popup.place("top left", wide, 113.0, 45.0, 10.0).left(), 100.0)

    def test_offstage_has_a_two_pixel_jitter(self):
        window = QRectF(0, 0, 400, 400)
        self.assertFalse(popup.offstage(QRectF(10, -2, 50, 20), window))
        self.assertTrue(popup.offstage(QRectF(10, -2.5, 50, 20), window))
        self.assertTrue(popup.offstage(QRectF(10, 390, 50, 20), window))

    def test_search_tries_the_opposite_side_then_the_backup_chain(self):
        tried: set[str] = set()
        self.assertEqual(popup.next_position("top center", tried), "bottom center")
        self.assertEqual(popup.next_position("bottom center", tried), "bottom left")
        # the opposite of `bottom left` is `top left`; once tried, the backup chain
        tried = {"top left"}
        self.assertEqual(popup.next_position("bottom left", tried), "left center")

    def test_find_position_flips_near_the_boundary_and_gives_up_when_nothing_fits(self):
        window = QRectF(0, 0, 400, 400)
        near_top = QRectF(140, 10, 80, 31)
        pos, box = popup.find_position(near_top, window, "top center", "medium", False, "Hi")
        self.assertEqual(pos, "bottom center")
        self.assertGreaterEqual(box.top(), 41)
        tiny_window = QRectF(0, 0, 40, 40)
        self.assertIsNone(popup.find_position(QRectF(5, 5, 30, 30), tiny_window, "top center",
                                              "medium", False, "Save changes"))

    def test_snap_rounds_halves_up(self):
        self.assertEqual([popup.snap(v) for v in (123.5, 2.5, 2.4999, -0.5)], [124, 3, 2, 0])


class ArrowTest(unittest.TestCase):
    def test_top_center_arrow_sits_on_the_bottom_edge_with_the_centring_margin(self):
        s = popup.resolve("top center")
        rect = QRectF(0, 0, 113, 45)
        c = popup.arrow_centre(s, rect, "top center")
        self.assertAlmostEqual(c.x(), 1 + 55.5 - 4.3 + 5)    # 50% of the padding box + margin
        self.assertAlmostEqual(c.y(), 44 + 4.3 - 5)          # bottom: -0.307em
        m = popup.arrow_metrics(s, rect, "top center")
        self.assertEqual((m["marginLeft"], m["marginTop"]), ("-4.3px", "0px"))
        self.assertEqual(m["bottom"], "-4.3px")
        self.assertEqual((m["width"], m["height"]), ("10px", "10px"))

    def test_left_aligned_arrow_is_one_em_from_the_edge(self):
        s = popup.resolve("bottom left")
        m = popup.arrow_metrics(s, QRectF(0, 0, 113, 45), "bottom left")
        self.assertEqual((m["left"], m["marginLeft"], m["top"]), ("14px", "0px", "-4.3px"))

    def test_side_arrows_are_centred_vertically(self):
        s = popup.resolve("right center")
        m = popup.arrow_metrics(s, QRectF(0, 0, 113, 45), "right center")
        self.assertEqual((m["left"], m["marginTop"]), ("-4.3px", "-4.3px"))


class PopupWidgetTest(unittest.TestCase):
    """The module's defaults: a 50 ms show delay, a 70 ms hide delay, a 200 ms scale."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        from PySide6.QtWidgets import QWidget
        self.win = QWidget()
        self.win.resize(400, 300)
        self.target = QWidget(self.win)
        self.target.setGeometry(150, 150, 80, 30)
        self.pop = popup.Popup(self.target, "Tip", parent=self.win)
        self.win.show()

    def tearDown(self):
        self.win.close()

    def test_defaults_are_the_popup_modules(self):
        self.assertEqual(popup.SETTINGS["delay"], {"show": 50, "hide": 70})
        self.assertEqual(popup.SETTINGS["duration"], 200)
        self.assertEqual(self.pop.animations()[0].duration(), 200)
        self.assertEqual(self.pop.phase(), "hidden")
        self.assertFalse(self.pop.isVisible())

    def test_show_animates_in_then_settles(self):
        self.assertTrue(self.pop.show_popup())
        self.assertEqual((self.pop.phase(), self.pop.state()), ("in", "visible"))
        self.assertEqual(self.pop.frame_values()["opacity"], "0")
        self.assertEqual(self.pop.frame_values()["transform"], "matrix(0.8, 0, 0, 0.8, 0, 0)")
        anim = self.pop.animations()[0]
        anim.setCurrentTime(anim.duration())
        self.assertEqual(self.pop.phase(), "shown")
        self.assertEqual(self.pop.frame_values()["transform"], "matrix(1, 0, 0, 1, 0, 0)")

    def test_hide_animates_out_to_nine_tenths(self):
        self.pop.show_popup()
        self.pop.animations()[0].setCurrentTime(200)
        self.pop.hide_popup()
        self.assertEqual(self.pop.phase(), "out")
        self.assertEqual(self.pop.frame_values()["transform"], "matrix(1, 0, 0, 1, 0, 0)")
        anim = self.pop.animations()[0]
        anim.setCurrentTime(anim.duration())
        self.assertEqual(self.pop.phase(), "hidden")
        self.assertFalse(self.pop.isVisible())

    def test_scale_in_is_eased_with_the_css_ease_curve(self):
        self.pop.show_popup()
        anim = self.pop.animations()[0]
        anim.pause()
        anim.setCurrentTime(100)   # ease(0.5) = 0.8024
        self.assertAlmostEqual(float(self.pop.frame_values()["opacity"]), 0.8024, places=3)

    def test_hover_shows_after_the_show_delay_and_hides_after_the_hide_delay(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        QApplication.sendEvent(self.target, QEvent(QEvent.Type.Enter))
        QTest.qWait(20)
        self.assertEqual(self.pop.phase(), "hidden")
        QTest.qWait(60)
        self.assertEqual(self.pop.phase(), "in")
        QApplication.sendEvent(self.target, QEvent(QEvent.Type.Leave))
        QTest.qWait(25)
        self.assertIn(self.pop.phase(), ("in", "shown"))
        QTest.qWait(80)
        self.assertEqual(self.pop.phase(), "out")

    def test_leaving_before_the_show_delay_cancels_the_show(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        QApplication.sendEvent(self.target, QEvent(QEvent.Type.Enter))
        QTest.qWait(15)
        QApplication.sendEvent(self.target, QEvent(QEvent.Type.Leave))
        QTest.qWait(120)
        self.assertEqual(self.pop.phase(), "hidden")

    def test_it_does_not_take_mouse_events_from_the_target(self):
        from PySide6.QtCore import Qt
        self.assertTrue(self.pop.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))

    def test_geometry_is_snapped_like_chromium_paints_it(self):
        self.pop.show_popup()
        r, o = self.pop.geometry(), popup.PAINT_OUTSET
        lay = popup.layout(popup.resolve(), "Tip")
        box = self.pop.target_rect()
        want = popup.place("top center", box, lay.width, lay.height, 10.0)
        left, top = popup.snap(want.left()), popup.snap(want.top())
        self.assertEqual((r.x() + o, r.y() + o), (left, top))
        self.assertEqual(r.width() - 2 * o, popup.snap(want.right()) - left)
        self.assertEqual(r.height() - 2 * o, popup.snap(want.bottom()) - top)

    def test_unplaceable_popup_is_not_shown(self):
        from PySide6.QtWidgets import QWidget
        small = QWidget()
        small.resize(30, 30)
        t = QWidget(small)
        t.setGeometry(5, 5, 20, 20)
        p = popup.Popup(t, "Save changes and quit", parent=small)
        small.show()
        self.assertFalse(p.show_popup())
        self.assertEqual(p.phase(), "hidden")
        small.close()


if __name__ == "__main__":
    unittest.main()
