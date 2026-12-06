# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.card: `.ui.card` / `.ui.cards` flattened from card.css 2.9.4."""

import re
import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

from fomantic_qt import card as K
from fomantic_qt._css import css_colour as rgba
from harness import paths
from harness.components import card as hc


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class CardCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "card.css").read_text()

    def test_card_and_group_rules(self):
        self.assertEqual(decl(self.css, ".ui.card", "margin"), "1em 0")
        self.assertEqual(decl(self.css, ".ui.cards", "margin"), "-0.875em -0.5em")
        self.assertEqual(decl(self.css, ".ui.cards > .card", "margin"), "0.875em 0.5em")
        self.assertEqual(decl(self.css, ".ui.cards > .card,\n.ui.card", "width"), "290px")
        self.assertEqual(decl(self.css, ".ui.cards > .card,\n.ui.card", "box-shadow"),
                         "0 1px 3px 0 #d4d4d5, 0 0 0 1px #d4d4d5")

    def test_content_rules(self):
        self.assertEqual(decl(self.css, ".ui.cards > .card > .content,\n.ui.card > .content",
                              "padding"), "1em")
        self.assertEqual(decl(self.css, ".ui.cards > .card > .content > .header:not(.ui),\n"
                              ".ui.card > .content > .header:not(.ui)", "margin-top"),
                         "-0.21425em")
        self.assertEqual(decl(self.css, ".ui.cards > .card > .content > .meta + .description,\n"
                              ".ui.cards > .card > .content > .header + .description,\n"
                              ".ui.card > .content > .meta + .description,\n"
                              ".ui.card > .content > .header + .description", "margin-top"),
                         "0.5em")
        self.assertEqual(decl(self.css, ".ui.cards > .card > .extra,\n.ui.card > .extra",
                              "padding"), "0.75em 1em")

    def test_card_counts_equal_the_rules(self):
        for count, pct, spacing in (("three", "33.33333333333333%", "1em"),
                                    ("four", "25%", "0.75em"), ("ten", "10%", "0.5em")):
            self.assertEqual(decl(self.css, f".ui.{count}.cards > .card", "margin-left"),
                             spacing)
            self.assertTrue(decl(self.css, f".ui.{count}.cards > .card",
                                 "width").startswith(f"calc({pct} - "), count)
        self.assertEqual(decl(self.css, ".ui.eight.cards > .card", "font-size"), "11px")
        self.assertEqual(decl(self.css, ".ui.nine.cards > .card", "font-size"), "10px")
        self.assertEqual(K.COUNT_FONT_PX, {"eight": 11.0, "nine": 10.0})

    def test_transitions_equal_the_rules(self):
        self.assertEqual(decl(self.css, ".ui.cards > .card,\n.ui.card", "transition"),
                         "box-shadow 0.1s ease, transform 0.1s ease")
        self.assertEqual({(t["part"], t["property"]) for t in K.TRANSITIONS},
                         {("card", "box-shadow"), ("card", "transform"), ("header", "color")})

    def test_the_link_hover_rule(self):
        hover = ".ui.cards a.card:hover,\n.ui.link.cards .card:not(.icon):hover,\n" \
                "a.ui.card:hover,\n.ui.link.card:hover"
        self.assertEqual(decl(self.css, hover, "transform"), "translateY(-3px)")
        self.assertEqual(decl(self.css, hover, "box-shadow"),
                         "0 1px 3px 0 #bcbdbd, 0 0 0 1px #d4d4d5")
        self.assertEqual(K.resolve(link=True).lift, -3.0)
        self.assertEqual(K.resolve().lift, 0.0)


class LengthTest(unittest.TestCase):
    def test_a_negative_em_truncates_toward_zero(self):
        self.assertEqual(K.length("-0.21425em", 18.0), -3.84375)      # not -3.859375
        self.assertEqual(K._lu(-1.0001), -1.0)

    def test_float32_products_truncated_to_a_layout_unit(self):
        self.assertEqual(K.length("0.3em"), 4.1875)
        self.assertEqual(K.length("0.875em"), 12.25)
        self.assertEqual(K.length("0.28571429rem"), 4.0)

    def test_a_calc_percentage_is_summed_in_double_precision(self):
        """33.33333333333333% of 828 is 275.99999999999994: 247.984375 once 2em is taken, not
        the 248 a float32 product gives."""
        self.assertEqual(K.width_of("calc(33.33333333333333% - 2em)", 828.0, 14.0), 247.984375)
        self.assertEqual(K.width_of("calc(25% - 1.5em)", 828.0, 14.0), 186.0)
        self.assertEqual(K.width_of("100%", 800.0, 14.0), 800.0)
        self.assertEqual(K.width_of("290px", 800.0, 14.0), 290.0)
        with self.assertRaises(ValueError):
            K.width_of("calc(25% + 1em)", 800.0, 14.0)

    def test_shadows(self):
        s = K.shadows(K.TOKENS["raisedShadow"])
        self.assertEqual([(x.x, x.y, x.blur, x.spread) for x in s],
                         [(0, 0, 0, 1), (0, 2, 4, 0), (0, 2, 10, 0)])
        self.assertEqual(K.shadows("none"), [])
        mid = K.lerp_shadows(K.shadows("0 1px 3px 0 #000000"), K.shadows("0 3px 5px 0 #ffffff"),
                             0.5)
        self.assertEqual((mid[0].y, mid[0].blur, mid[0].colour.red()), (2.0, 4.0, 128))
        with self.assertRaises(ValueError):
            K.lerp_shadows(K.shadows("0 1px 3px 0 #000"), [], 0.5)

    def test_wrap_break_cuts_a_word_that_does_not_fit(self):
        self.assertEqual(K.wrap_break("a b", 1000.0, 14.0, 400), ["a b"])
        self.assertEqual(K.wrap_break("Matthew", 39.39, 18.0, 700), ["Matt", "hew"])
        self.assertEqual(K.wrap_break("", 100.0, 14.0, 400), [])
        # a word that fits a line of its own moves down whole, it is not cut
        two = K.wrap_break("Songs for friends.", 80.0, 14.0, 400)
        self.assertEqual(two, ["Songs for", "friends."])


class StyleTest(unittest.TestCase):
    def test_a_colour_card_keeps_a_two_pixel_line(self):
        s = K.resolve(colour_name="red")
        self.assertEqual([(x.y, x.blur, x.spread, rgba(x.colour)) for x in s.shadows],
                         [(0, 0, 1, "rgba(212, 212, 213, 1)"), (2, 0, 0, "rgba(219, 40, 40, 1)"),
                          (1, 3, 0, "rgba(212, 212, 213, 1)")])
        self.assertEqual(rgba(s.hover_shadows[1].colour), "rgba(208, 25, 25, 1)")
        self.assertEqual(rgba(s.hover_shadows[2].colour), "rgba(188, 189, 189, 1)")

    def test_the_primary_and_secondary_colours_come_from_their_own_tokens(self):
        self.assertEqual(rgba(K.resolve(colour_name="primary").shadows[1].colour),
                         "rgba(33, 133, 208, 1)")
        self.assertEqual(rgba(K.resolve(colour_name="secondary").hover_shadows[1].colour),
                         "rgba(39, 41, 42, 1)")
        with self.assertRaises(ValueError):
            K.resolve(colour_name="mauve")

    def test_basic_has_no_shadow_even_hovered(self):
        s = K.resolve(basic=True, link=True)
        self.assertEqual((s.shadows, s.hover_shadows), ([], []))

    def test_inverted_is_dark_with_light_text(self):
        s = K.resolve(inverted=True)
        self.assertEqual(rgba(s.background), "rgba(27, 28, 29, 1)")
        self.assertEqual(rgba(s.header), "rgba(255, 255, 255, 0.9)")
        self.assertEqual(rgba(s.extra_link), "rgba(255, 255, 255, 0.5)")

    def test_unported_combinations_are_refused(self):
        for kw in ({"raised": True, "basic": True}, {"inverted": True, "colour_name": "red"},
                   {"inverted": True, "link": True}):
            with self.assertRaises(ValueError, msg=str(kw)):
                K.resolve(**kw)


def spec(**kw) -> K.CardSpec:
    base = dict(header="Matthew", meta=("Friend", "Joined in 2015"),
                description=("Matthew is a musician living in Nashville, where he writes songs "
                             "for friends.",), extra=("22 Friends",))
    return K.CardSpec(**{**base, **kw})


class LayoutTest(unittest.TestCase):
    """The layout against what Chromium reported for the same markup (getBoundingClientRect on
    the gallery page)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def full(self):
        return spec(image=QImage(290, 90, QImage.Format.Format_RGB32))

    def test_a_full_card_against_chromium(self):
        lay = K.layout_card(self.full(), 14.0, 290.0)
        self.assertEqual(lay.height, 247.296875)                    # measured 247.297
        self.assertEqual(lay.image.getRect(), (0.0, 0.0, 290.0, 90.0))
        self.assertEqual(lay.content.getRect(), (0.0, 90.0, 290.0, 115.296875))
        self.assertEqual(lay.header.getRect(), (14.0, 101.15625, 262.0, 23.140625))
        self.assertEqual(lay.meta.getRect(), (14.0, 124.296875, 262.0, 20.0))
        self.assertEqual([s.getRect() for s in lay.meta_spans],
                         [(14.0, 125.296875, 38.0, 17.0), (56.1875, 125.296875, 91.0, 17.0)])
        self.assertEqual(lay.description.getRect(), (14.0, 151.296875, 262.0, 40.0))
        self.assertEqual(lay.extra.getRect(), (0.0, 205.296875, 290.0, 42.0))
        self.assertEqual(lay.extra_links[0].getRect(), (14.0, 217.796875, 64.0, 17.0))

    def test_the_first_child_has_no_divider(self):
        lay = K.layout_card(spec(), 14.0, 290.0)
        self.assertEqual(lay.content_border, 0.0)
        self.assertEqual(lay.content.y(), 0.0)
        self.assertEqual(K.layout_card(self.full(), 14.0, 290.0).content_border, 1.0)

    def test_a_card_without_a_description_has_no_gap_after_the_meta(self):
        a = K.layout_card(spec(description=()), 14.0, 290.0)
        b = K.layout_card(spec(), 14.0, 290.0)
        self.assertEqual(b.height - a.height, 7.0 + 40.0)

    def test_a_group_wraps_and_a_row_shares_its_height(self):
        arr = K.arrange([self.full()] * 3, avail=800.0)
        rects = [p.rect.getRect() for p in arr.cards]
        self.assertEqual(rects[0][:2], (0.0, 0.0))
        self.assertEqual(rects[1][:2], (304.0, 0.0))                 # 290 + 2 x 7 of margin
        self.assertEqual(rects[2][:2], (0.0, 271.796875))           # the next row: 2 x 12.25 down
        self.assertEqual(arr.group.getRect(), (-7.0, -12.25, 814.0, 543.59375))
        self.assertEqual(arr.box.getRect(), (0.0, 0.0, 800.0, 519.09375))

    def test_a_shorter_card_stretches_to_its_row(self):
        arr = K.arrange([self.full(), spec(meta=(), extra=())], avail=800.0)
        self.assertEqual(arr.cards[1].rect.height(), arr.cards[0].rect.height())
        short = arr.cards[1].layout
        self.assertGreater(short.content.height(), K.layout_card(
            spec(meta=(), extra=()), 14.0, 290.0).content.height())

    def test_the_extra_content_stays_at_the_bottom_of_a_stretched_card(self):
        arr = K.arrange([self.full(), spec()], avail=800.0)
        self.assertEqual(arr.cards[1].layout.extra.bottom(), arr.cards[1].rect.height())

    def test_counted_columns_against_chromium(self):
        arr = K.arrange([spec(meta=(), extra=())] * 3, avail=800.0, count="three")
        self.assertEqual([p.rect.x() for p in arr.cards], [0.0, 275.984375, 551.96875])
        self.assertEqual({p.rect.width() for p in arr.cards}, {247.984375})
        self.assertEqual(arr.group.width(), 828.0)

    def test_a_card_font_size_changes_every_em(self):
        arr = K.arrange([spec(meta=(), extra=())] * 3, avail=800.0, count="eight")
        self.assertEqual(arr.cards[0].margin, (9.625, 5.5, 9.625, 5.5))
        self.assertEqual(arr.cards[0].style.font_px, 11.0)

    def test_one_cards_shrink_to_make_room_for_their_margins(self):
        arr = K.arrange([spec(meta=(), extra=())] * 2, avail=800.0, count="one")
        self.assertEqual([(p.rect.x(), p.rect.width()) for p in arr.cards],
                         [(7.0, 786.0), (7.0, 786.0)])

    def test_a_long_word_is_cut_in_a_narrow_card(self):
        arr = K.arrange([spec(meta=(), extra=())] * 3, avail=800.0, count="ten")
        self.assertEqual([r.text for r in arr.cards[0].layout.runs if r.role == "header"],
                         ["Matt", "hew"])
        self.assertEqual(arr.cards[0].layout.header.height(), 2 * 23.140625)

    def test_centered_and_fluid_single_cards(self):
        c = K.arrange([spec()], avail=800.0, group=False, centered=True)
        self.assertEqual(c.cards[0].rect.x(), 255.0)
        f = K.arrange([spec()], avail=800.0, group=False, fluid=True)
        self.assertEqual(f.cards[0].rect.width(), 800.0)
        cs = K.arrange([spec(), spec()], avail=800.0, count="two", centered=True)
        self.assertEqual(cs.cards[0].rect.x(), 0.0)                  # a full row has no room left
        cs = K.arrange([spec(meta=(), extra=())], avail=800.0, centered=True)
        self.assertEqual(cs.cards[0].rect.x(), (814.0 - 304.0) / 2 - 7.0 + 7.0)

    def test_a_single_card_is_one_card(self):
        with self.assertRaises(ValueError):
            K.arrange([spec(), spec()], avail=800.0, group=False)
        with self.assertRaises(ValueError):
            K.arrange([spec()], avail=800.0, count="eleven")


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

    def test_a_link_card_lifts_under_the_pointer(self):
        w = K.Cards([spec(), spec()], count="two", link=True)
        self.assertEqual((w.hover_card(), w.state()), (-1, "default"))
        r = w.card_rect_now(1)
        self.move(w, r.center().x(), r.center().y())
        self.assertEqual((w.hover_card(), w.state()), (1, "hover"))
        for t in w.tracks():
            t.anim.setCurrentTime(t.anim.duration())
        self.assertEqual((w.lift_px(0), w.lift_px(1)), (0.0, -3.0))
        self.assertEqual(rgba(w.shadows_now(1)[0].colour), "rgba(188, 189, 189, 1)")
        self.assertEqual(w.card_rect_now(1).y(), K.PAINT_OUTSET - 3.0 + 0.0)

    def test_a_plain_card_does_not_react(self):
        w = K.Cards([spec()], group=False)
        r = w.card_rect_now(0)
        self.move(w, r.center().x(), r.center().y())
        self.assertEqual((w.hover_card(), w.state()), (0, "default"))
        self.assertEqual(w.lift_px(0), 0.0)
        self.assertEqual(w._lift_target(0), 0.0)

    def test_the_lift_takes_a_tenth_of_a_second_on_the_bezier(self):
        w = K.Cards([spec()], group=False, link=True)
        w.set_hover(0)
        track = w._lift[0]
        self.assertEqual(track.anim.duration(), 100)
        track.anim.pause()
        track.anim.setCurrentTime(50)
        self.assertTrue(0.5 < w.lift_progress(0) < 1.0)       # ease is ahead of linear at half
        self.assertAlmostEqual(w.lift_px(0), -3.0 * w.lift_progress(0))

    def test_a_link_header_fades_in_a_tenth_of_a_second(self):
        w = K.Cards([spec(header_link=True)], group=False)
        r = w.arrangement().cards[0].layout.header.translated(w.card_rect_now(0).topLeft())
        self.move(w, r.center().x(), r.center().y())
        self.assertEqual(w.state(), "hover-header")
        (track,) = [t for t in w.tracks() if t.prop == "header-colour"]
        self.assertEqual(track.anim.duration(), 100)
        track.anim.pause()
        track.anim.setCurrentTime(50)
        mid = w.header_colour(0)
        self.assertTrue(0 < mid.blue() < 191)
        self.assertEqual(rgba(w.header_target(0)), "rgba(30, 112, 191, 1)")

    def test_a_header_that_is_not_a_link_never_changes_colour(self):
        w = K.Cards([spec()], group=False)
        r = w.arrangement().cards[0].layout.header.translated(w.card_rect_now(0).topLeft())
        self.move(w, r.center().x(), r.center().y())
        self.assertEqual(w.state(), "default")
        self.assertEqual(rgba(w.header_colour(0)), "rgba(0, 0, 0, 0.85)")

    def test_declared_transitions_read_back_the_live_timing(self):
        w = K.Cards([spec(header_link=True)], group=False, link=True)
        got = {(d["part"], d["property"]): (d["duration_ms"], d["easing_type"])
               for d in K.declared_transitions(w)}
        self.assertEqual(got, {(None, "box-shadow"): (100.0, "BezierSpline"),
                               (None, "transform"): (100.0, "BezierSpline"),
                               ("header1", "color"): (100.0, "BezierSpline")})
        g = K.Cards([spec(), spec()], count="two")
        self.assertEqual({d["part"] for d in K.declared_transitions(g)}, {"card1", "card2"})

    def test_a_click_on_a_link_card_activates_it(self):
        from PySide6.QtTest import QTest
        w = K.Cards([spec(), spec()], count="two", link=True)
        seen = []
        w.activated.connect(seen.append)
        r = w.card_rect_now(1)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         r.center().toPoint())
        self.assertEqual(seen, [1])
        plain = K.Cards([spec(), spec()], count="two")
        plain.activated.connect(seen.append)
        QTest.mouseClick(plain, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         r.center().toPoint())
        self.assertEqual(seen, [1])

    def test_the_widget_has_room_for_the_shadow_and_the_lift(self):
        w = K.Cards([spec(image=QImage(290, 90, QImage.Format.Format_RGB32))], group=False)
        o = K.PAINT_OUTSET
        self.assertEqual((w.width(), w.height()), (800 + 2 * o, round(247.296875) + 2 * o))
        self.assertGreaterEqual(o, 3 + 3 + 12)          # lift, offset and a raised shadow's blur


class HarnessMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_every_variant_has_html_and_specs_of_the_same_length(self):
        for v, d in hc.VARIANTS.items():
            self.assertEqual(len(hc.specs_of(v)), len(d["cards"]), v)
            html = hc.inner_html(v)
            self.assertEqual(html.count('class="header"'), len(d["cards"]), v)
            if hc._is_group(v):
                self.assertEqual(len(re.findall(r'<div class="card[ "]', html)), len(d["cards"]), v)

    def test_a_header_link_is_an_anchor(self):
        self.assertIn('<a class="header">', hc.inner_html("header-link"))
        self.assertIn('<div class="header">', hc.inner_html("card"))

    def test_every_specimen_fits_its_cell_without_touching_the_next(self):
        """The screenshot of a specimen is its box plus the outset: nothing of the next cell's
        specimen may be in it."""
        for v in hc.VARIANTS:
            arr, _ = hc.arrangement(v)
            low = max(p.rect.bottom() for p in arr.cards)
            self.assertLess(low + hc.OUTSET, hc.CELL, v)

    def test_the_outset_is_the_librarys(self):
        self.assertEqual(hc.OUTSET, K.PAINT_OUTSET)

    def test_a_group_is_wrapped_in_a_flow_root(self):
        spec_ = [s for s in hc.COMPONENT.specimens() if s.variant == "cards"][0]
        self.assertEqual(spec_.attrs, {"style": "display: flow-root"})
        single = [s for s in hc.COMPONENT.specimens() if s.variant == "card"][0]
        self.assertEqual((single.classes, single.attrs), ("ui card", {}))


if __name__ == "__main__":
    unittest.main()
