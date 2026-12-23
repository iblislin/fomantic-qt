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

    def test_overflow_wrap_anywhere_also_wraps_a_header(self):
        header = "x" * 80
        lay = popup.layout(popup.resolve(), "Tip", header, overflow_wrap="anywhere")
        self.assertGreater(len(lay.header_lines), 1)
        self.assertEqual(popup.layout(popup.resolve(), "Tip", header).header_lines, [header])

    def test_overflow_wrap_anywhere_leaves_cjk_text_alone(self):
        self.assertEqual(popup.layout(popup.resolve(), self.CJK, overflow_wrap="anywhere"),
                         popup.layout(popup.resolve(), self.CJK))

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


def _sized(w: int, h: int, minimum: int = 0):
    """A plain QWidget whose size hints are (w, h) and (minimum, h)."""
    from PySide6.QtCore import QSize
    from PySide6.QtWidgets import QWidget

    class Sized(QWidget):
        def __init__(self):
            super().__init__()
            self.hint, self.min_w = QSize(w, h), minimum

        def sizeHint(self):  # noqa: N802
            return self.hint

        def minimumSizeHint(self):  # noqa: N802
            return QSize(self.min_w, self.hint.height())
    return Sized()


LONG_ITEM = ("A longer item whose text is long enough to wrap onto a second line even "
             "inside the very wide popup, which is 550 px")


class WidgetLayoutTest(unittest.TestCase):
    """Content mode: the popup's chrome around any QWidget, sized like a shrink-to-fit
    `.ui.popup` (max-content, at most the max width, never below min-content)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    CHROME_W = 2 + 2 * 14
    CHROME_H = 2 + 2 * 11.65625

    def test_a_widget_that_fits_sets_the_width_and_height(self):
        lay = popup.widget_layout(popup.resolve(), _sized(120, 40))
        self.assertEqual((lay.width, lay.height), (120 + self.CHROME_W, 40 + self.CHROME_H))
        self.assertEqual((lay.content.x(), lay.content.y()), (15.0, 1 + 11.65625))
        self.assertEqual((lay.content.width(), lay.content.height()), (120.0, 40.0))

    def test_a_wide_widget_is_capped_at_the_max_width(self):
        lay = popup.widget_layout(popup.resolve(), _sized(400, 40))
        self.assertEqual(lay.width, 250.0)
        self.assertEqual(lay.content.width(), 250.0 - self.CHROME_W)

    def test_min_content_wins_over_the_max_width(self):
        lay = popup.widget_layout(popup.resolve(), _sized(400, 40, minimum=300))
        self.assertEqual(lay.width, 300 + self.CHROME_W)

    def test_the_height_follows_the_width_it_is_given(self):
        from fomantic_qt import list as lst
        items = lst.List(["Short", LONG_ITEM, "Last"], "bulleted", width=None)
        lay = popup.widget_layout(popup.resolve(), items)
        self.assertEqual(lay.width, 250.0)
        self.assertEqual(lay.content.height(), items.height_for_width(250.0 - self.CHROME_W))
        self.assertGreater(lay.content.height(), items.height_for_width(1000.0))
        self.assertEqual(lay.height, self.CHROME_H + lay.content.height())

    def test_wide_very_wide_and_flowing_max_widths(self):
        for width, cap in (("wide", 350.0), ("very wide", 550.0), ("flowing", 1000.0 + 30)):
            s = popup.resolve()
            s.max_width = popup.max_width(width, viewport_w=1024)
            lay = popup.widget_layout(s, _sized(1000, 40))
            self.assertEqual(lay.width, cap, msg=width)

    def test_wide_popups_are_250_px_on_a_mobile_viewport(self):
        # popup.css: @media (max-width: 767.98px) { .ui.wide.popup, .ui.very.wide.popup
        # { max-width: 250px } }
        self.assertEqual(popup.max_width("wide", viewport_w=767), 250.0)
        self.assertEqual(popup.max_width("very wide", viewport_w=767.98), 250.0)
        self.assertEqual(popup.max_width("very wide", viewport_w=768), 550.0)
        self.assertEqual(popup.max_width("default", viewport_w=2000), 250.0)
        with self.assertRaises(ValueError):
            popup.max_width("huge")

    def test_a_header_sits_above_the_widget_with_the_header_gap(self):
        lay = popup.widget_layout(popup.resolve(), _sized(120, 40), header="Heads up")
        self.assertEqual(lay.header_lines, ["Heads up"])
        self.assertEqual(lay.content.y(), 1 + 11.65625 + 19.1875 + 7)
        self.assertEqual(lay.height, self.CHROME_H + 19.1875 + 7 + 40)


class _PopupFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        from PySide6.QtWidgets import QLineEdit, QWidget
        self.win = QWidget()
        self.win.resize(500, 400)
        self.target = QWidget(self.win)
        self.target.setGeometry(150, 150, 80, 30)
        self.other = QLineEdit(self.win)
        self.other.setGeometry(10, 360, 100, 24)
        self.win.show()
        self.win.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(self.win))
        self.other.setFocus()

    def tearDown(self):
        from PySide6.QtGui import QCursor
        self.win.close()
        QCursor.setPos(5000, 5000)

    def finish(self, pop):
        anim = pop.animations()[0]
        anim.setCurrentTime(anim.duration())


class WidgetPopupTest(_PopupFixture):
    def test_set_widget_hosts_it_in_the_content_box(self):
        content = _sized(120, 40)
        pop = popup.Popup(self.target, parent=self.win)
        pop.set_widget(content)
        self.assertIs(pop.widget(), content)
        self.assertIs(content.parentWidget(), pop)
        pop.show_popup()
        self.finish(pop)
        o = popup.PAINT_OUTSET
        self.assertEqual((content.x(), content.y()), (o + 15, o + 13))   # 12.65625 rounded
        self.assertEqual((content.width(), content.height()), (120, 40))
        self.assertTrue(content.isVisible())
        self.assertEqual(pop.geometry().width() - 2 * o, 120 + 30)

    def test_the_widget_is_painted_into_the_scaled_layer_while_animating(self):
        content = _sized(120, 40)
        pop = popup.Popup(self.target, widget=content, parent=self.win)
        pop.show_popup()
        self.assertEqual(pop.phase(), "in")
        self.assertFalse(content.isVisible())      # drawn by the popup, scaled and faded
        self.finish(pop)
        self.assertTrue(content.isVisible())

    def test_relayout_when_the_widgets_size_hint_changes(self):
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QApplication
        content = _sized(120, 40)
        pop = popup.Popup(self.target, widget=content, parent=self.win)
        pop.show_popup()
        self.finish(pop)
        o = popup.PAINT_OUTSET
        content.hint = QSize(160, 60)
        content.updateGeometry()
        QApplication.processEvents()
        self.assertEqual(pop.geometry().width() - 2 * o, 160 + 30)
        self.assertEqual((content.width(), content.height()), (160, 60))

    def test_a_text_popup_has_no_widget_and_keeps_its_layout(self):
        pop = popup.Popup(self.target, "Tip", parent=self.win)
        self.assertIsNone(pop.widget())
        self.assertEqual(pop.layout().content_lines, ["Tip"])

    def test_a_long_word_overflows_by_default_and_wraps_with_overflow_wrap_anywhere(self):
        from fomantic_qt._box import text_width
        path = "/home/iblis/projects/fomantic-qt/some_very_long_directory-name/recording.wav"
        s = popup.resolve()
        inner = s.max_width - 2 * 1 - 2 * 14
        plain = popup.Popup(self.target, path, parent=self.win)
        self.assertEqual(plain.layout().content_lines, [path])
        self.assertGreater(text_width(path, 14, 400), inner)
        pop = popup.Popup(self.target, path, overflow_wrap="anywhere", parent=self.win)
        lay = pop.layout()
        self.assertEqual(lay.width, 250.0)
        self.assertGreater(len(lay.content_lines), 1)
        self.assertEqual("".join(lay.content_lines), path)
        for line in lay.content_lines:
            self.assertLessEqual(text_width(line, 14, 400), inner + 1e-6)
        pop.show_popup()
        self.assertEqual(pop.geometry().width() - 2 * popup.PAINT_OUTSET, 250)

    def test_an_unknown_overflow_wrap_is_refused(self):
        with self.assertRaises(ValueError):
            popup.Popup(self.target, "Tip", overflow_wrap="break-word", parent=self.win)

    def test_the_width_variation_applies_to_text_too(self):
        text = "word " * 60
        pop = popup.Popup(self.target, text, width="wide", parent=self.win)
        self.assertEqual(pop.layout().width, 250.0)    # a 500 px window is a mobile viewport
        self.win.resize(800, 400)
        self.assertEqual(pop.layout().width, 350.0)
        with self.assertRaises(ValueError):
            popup.Popup(self.target, text, width="enormous", parent=self.win)

    def test_accessible_text(self):
        pop = popup.Popup(self.target, "Saves the file", "Save", parent=self.win)
        self.assertEqual((pop.accessibleName(), pop.accessibleDescription()),
                         ("Save", "Saves the file"))
        tip = popup.Popup(self.target, "Saves the file", parent=self.win)
        self.assertEqual(tip.accessibleName(), "Saves the file")
        w = popup.Popup(self.target, header="Modes", widget=_sized(10, 10), parent=self.win,
                        accessible_text="Continuous; push to talk")
        self.assertEqual((w.accessibleName(), w.accessibleDescription()),
                         ("Modes", "Continuous; push to talk"))


class TipBehaviourTest(_PopupFixture):
    """A non-interactive tip (the default) never takes focus and closes on leave; with
    ``hoverable`` the pointer over the popup keeps it open (popup.js binds the popup's
    mouseenter / mouseleave to the same start / end as the target's)."""

    def enter(self, w):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        QApplication.sendEvent(w, QEvent(QEvent.Type.Enter))

    def leave(self, w):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        QApplication.sendEvent(w, QEvent(QEvent.Type.Leave))

    def test_a_tip_never_takes_focus(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        pop = popup.Popup(self.target, widget=_sized(50, 20), parent=self.win)
        self.assertEqual(pop.focusPolicy(), Qt.FocusPolicy.NoFocus)
        before = QApplication.focusWidget()
        self.enter(self.target)
        QTest.qWait(80)
        self.finish(pop)
        self.assertEqual(pop.phase(), "shown")
        self.assertIs(QApplication.focusWidget(), before)
        self.assertTrue(pop.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))

    def test_a_tip_closes_when_the_pointer_leaves_for_the_popup(self):
        pop = popup.Popup(self.target, "Tip", parent=self.win)
        self.enter(self.target)
        QTest.qWait(80)
        self.finish(pop)
        self.leave(self.target)
        self.enter(pop)          # it is transparent for the mouse: this never happens...
        QTest.qWait(100)
        self.assertEqual(pop.phase(), "out")   # ...and even if it did, a tip closes

    def test_hoverable_keeps_it_open_while_the_pointer_is_over_the_popup(self):
        from PySide6.QtCore import Qt
        pop = popup.Popup(self.target, "Tip", parent=self.win, hoverable=True)
        self.assertFalse(pop.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
        self.enter(self.target)
        QTest.qWait(80)
        self.finish(pop)
        self.leave(self.target)
        self.enter(pop)
        QTest.qWait(150)
        self.assertEqual(pop.phase(), "shown")
        self.leave(pop)
        QTest.qWait(40)
        self.assertEqual(pop.phase(), "shown")   # the 70 ms hide delay
        QTest.qWait(60)
        self.assertEqual(pop.phase(), "out")


class ClickBehaviourTest(_PopupFixture):
    """``on='click'``: an interactive popup. A click on the target toggles it, it takes
    focus, and Esc or a click outside closes it."""

    def click(self, w, pos=None):
        from PySide6.QtCore import Qt
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=pos) if pos is not None else \
            QTest.mouseClick(w, Qt.MouseButton.LeftButton)

    def test_a_click_on_the_target_shows_it_at_once_and_it_takes_focus(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        pop = popup.Popup(self.target, widget=_sized(60, 20), parent=self.win, on="click")
        self.assertEqual(pop.focusPolicy(), Qt.FocusPolicy.StrongFocus)
        self.assertFalse(pop.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
        self.click(self.target)
        self.assertEqual(pop.phase(), "in")         # no show delay for a click
        self.assertIs(QApplication.focusWidget(), pop)

    def test_hover_does_nothing_for_a_click_popup(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        pop = popup.Popup(self.target, "Tip", parent=self.win, on="click")
        QApplication.sendEvent(self.target, QEvent(QEvent.Type.Enter))
        QTest.qWait(80)
        self.assertEqual(pop.phase(), "hidden")

    def test_escape_closes_it_and_gives_focus_back_to_the_target(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        self.target.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        pop = popup.Popup(self.target, "Tip", parent=self.win, on="click")
        self.click(self.target)
        self.finish(pop)
        QTest.keyClick(pop, Qt.Key.Key_Escape)
        self.assertEqual(pop.phase(), "out")
        self.assertIs(QApplication.focusWidget(), self.target)

    def test_a_click_outside_closes_it_and_a_click_inside_does_not(self):
        content = _sized(60, 20)
        pop = popup.Popup(self.target, widget=content, parent=self.win, on="click")
        self.click(self.target)
        self.finish(pop)
        self.click(content)
        self.assertEqual(pop.phase(), "shown")
        self.click(self.other)
        self.assertEqual(pop.phase(), "out")

    def test_a_second_click_on_the_target_toggles_it_closed(self):
        pop = popup.Popup(self.target, "Tip", parent=self.win, on="click")
        self.click(self.target)
        self.finish(pop)
        self.click(self.target)
        self.assertEqual(pop.phase(), "out")

    def test_unknown_trigger_is_an_error(self):
        with self.assertRaises(ValueError):
            popup.Popup(self.target, "Tip", parent=self.win, on="focus")


class TopLevelTest(_PopupFixture):
    """``top_level=True``: a window of its own, so it may extend past its target's window."""

    def test_window_types(self):
        from PySide6.QtCore import Qt
        tip = popup.Popup(self.target, "Tip", top_level=True)
        self.assertEqual(tip.windowType(), Qt.WindowType.ToolTip)
        self.assertTrue(tip.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
        menu = popup.Popup(self.target, "Tip", top_level=True, on="click")
        self.assertEqual(menu.windowType(), Qt.WindowType.Popup)

    def test_placed_in_screen_coordinates(self):
        tip = popup.Popup(self.target, "Tip", top_level=True)
        self.assertTrue(tip.show_popup())
        self.finish(tip)
        o = popup.PAINT_OUTSET
        g = tip.geometry()
        target = self.target.mapToGlobal(self.target.rect().topLeft())
        lay = popup.layout(popup.resolve(), "Tip")
        self.assertEqual(g.y() + o + g.height() - 2 * o, popup.snap(target.y() - 10.0))
        self.assertEqual(g.height() - 2 * o, popup.snap(target.y() - 10.0)
                         - popup.snap(target.y() - 10.0 - lay.height))
        tip.hide_popup()
        self.finish(tip)


class SubclassInterfaceTest(_PopupFixture):
    """#72: target(), boundary(), measure() and find_place(), for an application that places its popup."""

    NAMES = ("target", "boundary", "measure", "find_place")

    def box(self, pop):
        """The popup's border box in its parent's coordinates, as it is on the screen."""
        o = popup.PAINT_OUTSET
        return pop.geometry().adjusted(o, o, -o, -o)

    def test_the_names_are_free(self):
        # a method must not hide a name of Qt, and no component may hide the method with an attribute
        from PySide6.QtWidgets import QWidget
        from fomantic_qt.calendar import CalendarField
        for name in self.NAMES:
            self.assertFalse(hasattr(QWidget, name), name)
        for pop in (popup.Popup(self.target, "Tip", parent=self.win), CalendarField(parent=self.win).popup):
            for name in self.NAMES:
                self.assertTrue(callable(getattr(pop, name)), name)
                self.assertNotIn(name, vars(pop))

    def test_target_is_the_widget_it_was_made_for(self):
        self.assertIs(popup.Popup(self.target, "Tip", parent=self.win).target(), self.target)

    def test_boundary_is_the_window_and_the_screen_for_a_top_level_popup(self):
        self.assertEqual(popup.Popup(self.target, "Tip", parent=self.win).boundary(), QRectF(0, 0, 500, 400))
        self.assertEqual(popup.Popup(self.target, "Tip", top_level=True).boundary(),
                         QRectF(self.target.screen().availableGeometry()))

    def test_a_popup_stays_in_the_boundary_of_a_subclass(self):
        class Low(popup.Popup):
            def boundary(self):
                return super().boundary().adjusted(0, 140, 0, 0)     # no room above the target

        for more in ({}, {"widget": _sized(120, 40)}, {"width": "wide"}):       # the short way and the long one
            with self.subTest(**more):
                plain = popup.Popup(self.target, "Tip", parent=self.win, **more)
                self.assertTrue(plain.show_popup())
                self.assertEqual(plain.position(), "top center", "control: there is room without the override")
                low = Low(self.target, "Tip", parent=self.win, **more)
                self.assertTrue(low.show_popup())
                self.assertEqual(low.position(), "bottom center")
                self.assertGreaterEqual(self.box(low).top(), 180)

    def test_find_place_decides_at_the_show_and_at_each_new_layout(self):
        class Placed(popup.Popup):
            place = ("bottom left", QRectF(20, 200, 120, 60))

            def find_place(self):
                return self.place

        pop = Placed(self.target, "Tip", parent=self.win)
        self.assertTrue(pop.show_popup())
        self.assertEqual((pop.position(), QRectF(self.box(pop))), pop.place)
        pop.place = ("top left", QRectF(30, 40, 90, 50))
        pop.relayout_popup()
        self.assertEqual((pop.position(), QRectF(self.box(pop))), pop.place)
        pop.place = None
        pop.relayout_popup()
        self.assertEqual(QRectF(self.box(pop)), QRectF(30, 40, 90, 50), "no place: it stays where it is")

    def test_no_place_shows_nothing(self):
        class Nowhere(popup.Popup):
            def find_place(self):
                return None

        pop = Nowhere(self.target, "Tip", parent=self.win)
        self.assertFalse(pop.show_popup())
        self.assertEqual((pop.phase(), pop.isVisible()), ("hidden", False))

    def test_measure_is_the_size_that_the_popup_has_at_that_position(self):
        for more in ({"text": "Tip"}, {"text": "Tip", "header": "Head", "width": "wide"},
                     {"widget": _sized(120, 40), "header": "Head"}):
            for position in ("top left", "right center"):
                with self.subTest(position=position, **more):
                    pop = popup.Popup(self.target, position=position, parent=self.win, **more)
                    style, width, height = pop.measure(position)
                    self.assertGreater(width * height, 0)
                    self.assertTrue(pop.show_popup())
                    self.assertEqual(pop.position(), position)
                    self.assertEqual((width, height), (pop.layout().width, pop.layout().height))
                    self.assertEqual(style.distance, pop.style_now().distance)
                    place, box = pop.find_place()
                    self.assertEqual((place, box.width(), box.height()), (position, width, height))

    def test_measure_does_not_need_a_popup_that_is_shown_and_changes_nothing(self):
        pop = popup.Popup(self.target, "Tip", parent=self.win)
        before = (pop.position(), pop.phase(), pop.geometry())
        self.assertEqual(pop.measure("bottom left")[0].arrow, popup.resolve("bottom left").arrow)
        self.assertEqual((pop.position(), pop.phase(), pop.geometry()), before)

    def test_the_popup_of_a_calendar_measures_its_table(self):
        from fomantic_qt.calendar import CalendarField
        self.win.resize(700, 700)
        field = CalendarField(parent=self.win)
        field.move(20, 20)
        pop = field.popup
        position, box = pop.find_place()
        _style, width, height = pop.measure(position)
        self.assertEqual((width, height), (box.width(), box.height()))
        self.assertEqual(width, pop.table_size().width())

    def test_a_subclass_that_overrides_the_private_names_still_works(self):
        # applications did this before the public names (#72); a private name keeps its meaning
        class Old(popup.Popup):
            def _boundary(self):
                return super()._boundary().adjusted(0, 140, 0, 0)

        class Older(popup.Popup):
            def _find_position(self):
                return "bottom left", QRectF(20, 200, 120, 60)

        old = Old(self.target, "Tip", parent=self.win)
        self.assertTrue(old.show_popup())
        self.assertEqual(old.position(), "bottom center")
        self.assertEqual(old.boundary(), old._boundary())
        older = Older(self.target, "Tip", parent=self.win)
        self.assertTrue(older.show_popup())
        self.assertEqual(QRectF(self.box(older)), QRectF(20, 200, 120, 60))

    def test_a_text_popup_keeps_its_short_way(self):
        # no style and no layout more than before for a popup without overrides
        from unittest import mock
        pop = popup.Popup(self.target, "Tip", parent=self.win)
        with mock.patch.object(pop, "measure", side_effect=AssertionError("the long way")), \
                mock.patch.object(popup, "find_position", wraps=popup.find_position) as short:
            self.assertTrue(pop.show_popup())
        self.assertEqual(short.call_count, 1)


if __name__ == "__main__":
    unittest.main()
