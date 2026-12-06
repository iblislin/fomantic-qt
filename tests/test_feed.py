# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.feed: `.ui.feed` flattened from feed.css 2.9.4."""

import re
import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

from fomantic_qt import feed as K
from fomantic_qt._css import css_colour as rgba
from harness import paths
from harness.components import feed as hf


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class FeedCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "feed.css").read_text()

    def test_event_and_label_rules(self):
        self.assertEqual(decl(self.css, ".ui.feed > .event", "padding"), "0.21428571rem 0")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .label", "width"), "2.5em")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .label .icon", "font-size"), "1.5em")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .label .icon", "padding"), "0.25em")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .label img", "border-radius"),
                         "500rem")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .label + .content", "margin"),
                         "0.5em 0 0.35714286em 1.14285714em")

    def test_content_rules(self):
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .date", "margin"),
                         "-0.5rem 0 0")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .summary", "font-weight"),
                         "bold")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .summary > .date",
                              "margin"), "0 0 0 0.5em")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .summary > .date",
                              "font-size"), "0.85714286em")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .extra", "margin"),
                         "0.5em 0 0")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .extra.images img",
                              "width"), "6em")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .extra.text", "max-width"),
                         "500px")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .meta", "margin"),
                         "0.5em 0 0")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .meta", "font-size"),
                         "0.85714286em")

    def test_colours_equal_the_rules(self):
        T = K.TOKENS
        pairs = ((".ui.feed > .event > .content .date", "dateColor"),
                 (".ui.feed > .event > .content .summary", "summaryColor"),
                 (".ui.feed > .event > .content .extra", "extraColor"),
                 (".ui.feed > .event > .content .meta", "metadataColor"),
                 (".ui.feed > .event > .label .icon", "iconLabelColor"))
        for selector, token in pairs:
            self.assertEqual(rgba(K.colour(decl(self.css, selector, "color"))),
                             rgba(K.colour(T[token])), selector)
        self.assertEqual(rgba(K.colour(decl(
            self.css, ".ui.feed > .event > .content .meta a,\n"
            ".ui.feed > .event > .content .meta > i.icon", "color"))),
            rgba(K.colour(T["metadataActionColor"])))
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .meta .like:hover i.icon",
                              "color"), T["likeHoverColor"])

    def test_the_like_fade_is_the_more_specific_rule(self):
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .meta .like",
                              "transition"), "0.2s color ease")
        self.assertEqual(decl(self.css, ".ui.feed > .event > .content .meta a,\n"
                              ".ui.feed > .event > .content .meta > i.icon", "transition"),
                         "color 0.1s ease")
        self.assertEqual([(t["part"], t["property"], t["duration"]) for t in K.TRANSITIONS],
                         [("like", "color", 0.2)])


class LengthTest(unittest.TestCase):
    def test_a_line_is_20_px_at_every_size(self):
        self.assertEqual(K.page_line_height(), 20.0)

    def test_sizes_are_rem_of_the_page(self):
        self.assertEqual(K.font_size(None), 14.0)
        self.assertAlmostEqual(K.font_size("mini"), 11.0, places=5)
        with self.assertRaises(ValueError):
            K.font_size("tall")

    def test_a_negative_rem_truncates_toward_zero(self):
        self.assertEqual(K.length("-0.5rem"), -7.0)
        self.assertEqual(K.length("0.21428571rem"), 3.0)
        self.assertEqual(K.length("1.14285714em"), 16.0)

    def test_a_piece_has_a_known_kind_and_an_icon_label_is_a_mapped_glyph(self):
        with self.assertRaises(ValueError):
            K.Piece("heading", "x")
        with self.assertRaises(ValueError):
            K.EventSpec(label="no-such-icon")
        self.assertEqual(K.EventSpec(label="file").label, "file")


P = K.Piece


def img(n: int = 35) -> QImage:
    return QImage(n, n, QImage.Format.Format_RGB32)


FRIEND = (P("user", "Elliot Fu"), P("text", " added you as a friend"), P("date", "1 Hour Ago"))


class LayoutTest(unittest.TestCase):
    """The layout against what Chromium reported for the same markup (getBoundingClientRect on
    the gallery page)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def feed(self, specs, **kw):
        return K.layout_feed(specs, 800.0, **kw)

    def test_an_event_with_an_image_label_and_a_like_against_chromium(self):
        (e,), height = self.feed([K.EventSpec(img(), None, FRIEND, like="4 Likes")])
        self.assertEqual(height, 59.0)         # one event: no padding at all
        e, _ = self.feed([K.EventSpec(img(), None, FRIEND, like="4 Likes"),
                          K.EventSpec(img(), None, (P("text", "x"),))])
        e = e[0]
        self.assertEqual(e.rect.getRect(), (0.0, 0.0, 800.0, 62.0))
        self.assertEqual(e.label.getRect(), (0.0, 0.0, 35.0, 59.0))
        self.assertEqual(e.label_img.getRect(), (0.0, 0.0, 35.0, 35.0))
        self.assertEqual(e.content.getRect(), (51.0, 7.0, 749.0, 47.0))
        self.assertEqual(e.summary.getRect(), (51.0, 7.0, 749.0, 21.0))
        self.assertEqual(e.user.getRect(), (51.0, 7.0, 50.0, 20.0))
        self.assertEqual(e.summary_date.getRect(), (240.0, 8.0, 61.0, 20.0))
        self.assertEqual(e.meta.getRect(), (51.0, 34.0, 56.65625, 20.0))
        self.assertEqual(e.like.getRect(), (51.0, 36.0, 56.65625, 15.0))
        self.assertEqual(e.like_icon.getRect(), (51.0, 38.0, 14.15625, 12.0))

    def test_an_icon_label_event_with_extra_text_against_chromium(self):
        group = (P("text", "You added "), P("link", "Jenny Hess"), P("text", " to your "),
                 P("link", "coworker"), P("text", " group."), P("date", "3 days ago"))
        evs, _ = self.feed([K.EventSpec(img(), None, FRIEND), K.EventSpec(
            "file", None, group, extra_text="Ours is a life of constant reruns. We are always "
            "circling back to where we were before and it is difficult to know.")])
        e = evs[1]
        self.assertEqual(e.rect.getRect(), (0.0, evs[0].rect.bottom(), 800.0, 83.0))   # the
        # last event has no bottom padding: 86 px in the middle of a feed
        self.assertEqual(e.label_icon.getRect(), (0.0, e.rect.y() + 3.0, 35.0, 21.0))
        self.assertEqual(e.label.height(), 80.0)
        self.assertEqual(e.extra_text.getRect()[2:], (500.0, 40.0))
        self.assertEqual(e.summary_date.x(), 343.0)

    def test_a_block_date_pulls_up_and_extra_images_make_a_tall_line(self):
        evs, _ = self.feed([K.EventSpec(img(), None, FRIEND), K.EventSpec(
            img(), "2 Days Ago", (P("text", "Helen Troy added 2 new illustrations"),),
            extra_images=(img(84), img(84)))])
        e = evs[1]
        top = e.rect.y() + 3.0
        self.assertEqual(e.date.y(), top + 7.0 - 7.0)             # content margin, date -7
        self.assertEqual(e.summary.y(), e.date.y() + 20.0)
        self.assertEqual(e.extra_images.height(), 89.0)            # 84 + the strut's 5
        self.assertEqual([i.x() for i in e.images], [51.0, 138.5])  # 84 + 0.25em
        self.assertEqual(e.content.height(), 129.0)
        self.assertEqual(e.rect.height(), 3.0 + 141.0)             # last event: no bottom padding

    def test_the_label_decides_the_height_of_a_short_event(self):
        (short,), height = self.feed([K.EventSpec(img(), None, (P("text", "Hi"),))])
        self.assertEqual(height, 40.0)               # 35 image + 5 below the baseline
        (icon,), h2 = self.feed([K.EventSpec("file", None, (P("text", "Hi"),))])
        self.assertEqual(h2, 32.0)                   # the content's 7 + 20 + 5: the icon fits

    def test_no_label_means_no_content_margin(self):
        (e,), _ = self.feed([K.EventSpec(None, None, (P("text", "Hi"),))])
        self.assertEqual((e.content.x(), e.content.y()), (0.0, 0.0))

    def test_sizes_scale_the_label_and_the_margins_but_not_the_lines(self):
        base = self.feed([K.EventSpec(img(), None, FRIEND, like="4 Likes")])[0][0]
        big = self.feed([K.EventSpec(img(), None, FRIEND, like="4 Likes")], size="massive")[0][0]
        self.assertAlmostEqual(big.label.width(), 60.0, places=3)
        self.assertGreater(big.content.x(), base.content.x())
        self.assertEqual(K.page_line_height(), 20.0)

    def test_extra_text_wraps_at_500_px(self):
        (e,), _ = self.feed([K.EventSpec(None, None, (), extra_text=" ".join(["word"] * 80))])
        self.assertEqual(e.extra_text.width(), 500.0)
        self.assertGreater(e.extra_text.height(), 20.0)
        self.assertEqual(e.extra_text.height() % 20.0, 0.0)


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def move(self, w, pos: QPointF):
        QApplication.sendEvent(w, QMouseEvent(
            QEvent.Type.MouseMove, pos, w.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def widget(self):
        return K.Feed([K.EventSpec(img(), None, FRIEND, like="4 Likes"),
                       K.EventSpec(img(), None, (P("text", "x"),))])

    def test_the_like_link_darkens_over_two_tenths_of_a_second_and_the_heart_turns_red(self):
        w = self.widget()
        ev = w.events()[0]
        self.assertEqual((w.state(), rgba(w.like_colour(0)), rgba(w.icon_colour(0))),
                         ("default", "rgba(0, 0, 0, 0.5)", "rgba(0, 0, 0, 0.5)"))
        self.move(w, ev.like.center())
        self.assertEqual((w.state(), w.hover_like()), ("hover-like", 0))
        (track,) = w.tracks()
        self.assertEqual(track.anim.duration(), 200)
        track.anim.pause()
        track.anim.setCurrentTime(100)
        mid = w.like_colour(0).alphaF()
        self.assertTrue(0.5 < mid < 0.95)
        self.assertEqual(rgba(w.icon_colour(0)), "rgba(255, 39, 51, 1)")      # at once
        track.anim.setCurrentTime(200)
        self.assertEqual(rgba(w.like_colour(0)), "rgba(0, 0, 0, 0.95)")

    def test_the_pointer_elsewhere_in_the_event_does_not_hover_the_link(self):
        w = self.widget()
        self.move(w, w.events()[0].rect.center())
        self.assertEqual((w.state(), w.hover_like()), ("default", -1))

    def test_declared_transitions_read_back_the_live_timing(self):
        got = {(d["part"], d["property"]): (d["duration_ms"], d["delay_ms"], d["easing_type"])
               for d in K.declared_transitions(self.widget())}
        self.assertEqual(got, {("like1", "color"): (200.0, 0.0, "BezierSpline")})

    def test_a_click_on_the_like_link_activates_its_event(self):
        from PySide6.QtTest import QTest
        w = self.widget()
        seen = []
        w.activated.connect(seen.append)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         w.events()[0].like.center().toPoint())
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         w.events()[1].rect.center().toPoint())
        self.assertEqual(seen, [0])


class HarnessMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_every_variant_has_html_and_specs_of_the_same_length(self):
        for v, d in hf.VARIANTS.items():
            self.assertEqual(len(hf.specs_of(v)), len(d["events"]), v)
            self.assertEqual(hf.inner_html(v).count('class="event"'), len(d["events"]), v)
            self.assertLessEqual(len(d["events"]), hf.MAX_EVENTS, v)

    def test_every_specimen_fits_its_cell(self):
        for v in hf.VARIANTS:
            _, height = hf.layouts(v)
            self.assertLess(height, hf.CELL - 14, v)

    def test_a_size_variant_has_the_size_class_on_its_root(self):
        self.assertEqual(hf.root_class("size-mini"), "ui mini feed")
        self.assertEqual(hf.root_class("events"), "ui feed")
        roots = {s.variant: s.classes for s in hf.COMPONENT.specimens()}
        self.assertEqual(roots["size-massive"], "ui massive feed")

    def test_the_like_markup_is_a_link_with_the_heart_and_a_space(self):
        self.assertIn('<a class="like"><i class="like icon"></i> 4 Likes</a>',
                      hf.inner_html("like"))


if __name__ == "__main__":
    unittest.main()
