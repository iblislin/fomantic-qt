# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.comment: `.ui.comments` flattened from comment.css 2.9.4."""

import re
import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtWidgets import QApplication

from fomantic_qt import comment as K
from fomantic_qt._css import css_colour as rgba
from harness import paths
from harness.components import comment as hc


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class CommentCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "comment.css").read_text()

    def test_box_rules(self):
        self.assertEqual(decl(self.css, ".ui.comments", "max-width"), "650px")
        self.assertEqual(decl(self.css, ".ui.comments .comment", "margin"), "0.5em 0 0")
        self.assertEqual(decl(self.css, ".ui.comments .comment", "padding"), "0.5em 0 0")
        self.assertEqual(decl(self.css, ".ui.comments .comment", "line-height"), "1.2")
        self.assertEqual(decl(self.css, ".ui.comments .comment > .comments", "margin"),
                         "0 0 0.5em 0.5em")
        self.assertEqual(decl(self.css, ".ui.comments .comment > .comments", "padding"),
                         "1em 0 1em 1em")
        self.assertEqual(decl(self.css, ".ui.comments .comment .avatar", "width"), "2.5em")
        self.assertEqual(decl(self.css, ".ui.comments .comment .avatar", "margin"), "0.2em 0 0")
        self.assertEqual(decl(self.css, ".ui.comments .comment > .avatar ~ .content",
                              "margin-left"), "3.5em")

    def test_text_rules(self):
        self.assertEqual(decl(self.css, ".ui.comments .comment .text", "margin"),
                         "0.25em 0 0.5em")
        self.assertEqual(decl(self.css, ".ui.comments .comment .text", "line-height"), "1.3")
        self.assertEqual(decl(self.css, ".ui.comments .comment .metadata", "margin-left"),
                         "0.5em")
        self.assertEqual(decl(self.css, ".ui.comments .comment .metadata", "font-size"),
                         "0.875em")
        self.assertEqual(decl(self.css, ".ui.comments .comment .metadata > *", "margin"),
                         "0 0.5em 0 0")
        self.assertEqual(decl(self.css, ".ui.comments .comment .actions a", "margin"),
                         "0 0.75em 0 0")

    def test_colours_equal_the_rules(self):
        T = K.TOKENS
        pairs = ((".ui.comments .comment .author", "color", "authorColor"),
                 (".ui.comments .comment a.author:hover", "color", "authorHoverColor"),
                 (".ui.comments .comment .metadata", "color", "metadataColor"),
                 (".ui.comments .comment .actions a", "color", "actionLinkColor"),
                 (".ui.comments .comment .text", "color", "textColor"))
        for selector, prop, token in pairs:
            self.assertEqual(rgba(K.colour(decl(self.css, selector, prop))),
                             rgba(K.colour(T[token])), selector)
        self.assertEqual(rgba(K.colour("rgba(0, 0, 0, 0.8)")), rgba(K.colour(
            T["actionLinkHoverColor"])))

    def test_variation_rules(self):
        self.assertEqual(decl(self.css, ".ui.threaded.comments .comment > .comments", "margin"),
                         "-1.5em 0 -1em 1.25em")
        self.assertEqual(decl(self.css, ".ui.threaded.comments .comment > .comments", "padding"),
                         "3em 0 2em 2.25em")
        self.assertEqual(decl(self.css, ".ui.threaded.comments .comment > .comments",
                              "box-shadow"), "-1px 0 0 rgba(34, 36, 38, 0.15)")
        self.assertEqual(decl(self.css, ".ui.minimal.comments .comment .actions", "transition"),
                         "opacity 0.2s ease")
        self.assertEqual(decl(self.css, ".ui.minimal.comments .comment .actions",
                              "transition-delay"), "0.1s")
        self.assertEqual(decl(self.css, ".ui.mini.comments", "font-size"), "0.78571429rem")

    def test_the_table_equals_the_rules(self):
        self.assertEqual([(t["part"], t["property"]) for t in K.TRANSITIONS],
                         [("actions", "opacity")])
        self.assertEqual((K.TOKENS["minimalDuration"], K.TOKENS["minimalTransitionDelay"]),
                         ("0.2s", "0.1s"))


class LengthTest(unittest.TestCase):
    def test_a_unitless_line_height_truncates(self):
        self.assertEqual(K.line_height(1.2, 14.0), 16.796875)          # 16.8
        self.assertEqual(K.line_height(1.2, 12.25), 14.6875)           # 14.7
        self.assertEqual(K.line_height(1.3, 14.0), 18.1875)            # 18.2

    def test_sizes_are_rem_of_the_page(self):
        self.assertEqual(K.font_size(None), 14.0)
        self.assertAlmostEqual(K.font_size("mini"), 11.0, places=5)
        self.assertAlmostEqual(K.font_size("massive"), 24.0, places=5)
        with self.assertRaises(ValueError):
            K.font_size("gigantic")

    def test_margins_collapse_by_sign(self):
        self.assertEqual(K.collapse(7.0, 7.0), 7.0)
        self.assertEqual(K.collapse(7.0, 0.0), 7.0)
        self.assertEqual(K.collapse(7.0, -14.0), -7.0)
        self.assertEqual(K.collapse(-14.0, -21.0), -21.0)

    def test_text_wraps_and_cuts_a_long_word(self):
        self.assertEqual(K.wrap_break("a b", 1000.0, 14.0, 400), ["a b"])
        self.assertEqual(K.wrap_break("Matthew", 39.39, 18.0, 700), ["Matt", "hew"])


def spec(**kw) -> K.CommentSpec:
    base = dict(author="Matt", metadata=("Today at 5:42PM",), text="How artistic!",
                actions=("Reply",), avatar=QImage(35, 35, QImage.Format.Format_RGB32))
    return K.CommentSpec(**{**base, **kw})


class LayoutTest(unittest.TestCase):
    """The layout against what Chromium reported for the same markup (getBoundingClientRect on
    the gallery page)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def flat(self, specs, **kw):
        tops, height, width = K.layout_comments(specs, 800.0, **kw)
        return K.flatten(tops), height, width

    def test_a_comment_with_a_reply_against_chromium(self):
        reply = spec(author="Elliot Fu", metadata=("Yesterday at 12:30AM",), text="Yeah!")
        flat, height, width = self.flat([spec(replies=[reply]), spec()])
        c, r, c2 = flat
        self.assertEqual((width, height), (650.0, 222.515625))               # measured 222.516
        self.assertEqual(c.rect.getRect(), (0.0, 0.0, 650.0, 148.34375))
        self.assertEqual(c.avatar.getRect(), (0.0, 2.796875, 35.0, 35.0))
        self.assertEqual(c.content.getRect(), (49.0, 0.0, 601.0, 60.171875))
        self.assertEqual(c.author.getRect(), (49.0, -1.0, 30.0, 17.0))
        self.assertEqual(c.metadata.getRect(), (85.125, 2.0, 90.0, 14.6875))
        self.assertEqual(c.text.getRect(), (49.0, 20.296875, 601.0, 18.1875))
        self.assertEqual(c.actions.getRect(), (49.0, 45.484375, 601.0, 14.6875))
        self.assertEqual(c.nested.getRect(), (7.0, 60.171875, 643.0, 88.171875))
        self.assertEqual(r.rect.getRect(), (21.0, 74.171875, 629.0, 60.171875))
        self.assertEqual(c2.rect.getRect(), (0.0, 155.34375, 650.0, 67.171875))
        self.assertEqual(r.path, (1, 1))

    def test_the_second_comment_has_a_margin_and_a_padding_the_first_has_not(self):
        flat, _, _ = self.flat([spec(), spec()])
        self.assertEqual(flat[1].rect.y() - flat[0].rect.bottom(), 7.0)
        self.assertEqual(flat[1].content.y() - flat[1].rect.y(), 7.0)
        self.assertEqual(flat[0].content.y() - flat[0].rect.y(), 0.0)

    def test_a_comment_without_an_avatar_starts_at_the_left(self):
        flat, _, _ = self.flat([spec(avatar=None)])
        self.assertIsNone(flat[0].avatar)
        self.assertEqual(flat[0].content.x(), 0.0)

    def test_metadata_spans_are_inline_blocks_with_a_gap(self):
        flat, _, _ = self.flat([spec(metadata=("Today", "at 5pm"))])
        a, b = flat[0].meta_spans
        self.assertEqual(b.x() - a.right(), 6.125)

    def test_a_long_text_wraps_at_the_content_width(self):
        long = " ".join(["word"] * 60)
        wide = self.flat([spec(text=long)])[0][0].text.height()
        narrow = self.flat([spec(text=long, avatar=None)], size="massive")[0][0].text.height()
        self.assertGreater(narrow, wide)
        self.assertEqual(wide % 18.1875, 0.0)

    def test_collapsed_comments_take_no_room_but_still_count_as_children(self):
        flat, _, _ = self.flat([spec(), spec(collapsed=True), spec()])
        self.assertEqual([lay.path for lay in flat], [(1,), (3,)])
        self.assertEqual(flat[1].rect.y() - flat[0].rect.bottom(), 7.0)
        self.assertFalse(flat[1].first)
        first_hidden, _, _ = self.flat([spec(collapsed=True), spec()])
        self.assertFalse(first_hidden[0].first)          # `:first-child` is the hidden one
        self.assertEqual(first_hidden[0].rect.y(), 7.0)

    def test_threaded_replies_sit_under_the_avatar_with_a_line(self):
        flat, _, _ = self.flat([spec(replies=[spec(author="Elliot")])], threaded=True)
        c, r = flat
        # margin -1.5em: the replies' block starts 21 px above the content's bottom edge
        self.assertEqual(c.nested.y(), c.content.bottom() - 21.0)
        self.assertEqual(c.nested.x(), 17.5)                      # 1.25em
        self.assertEqual(r.rect.x(), 17.5 + 31.5)                 # 2.25em of padding
        self.assertEqual(r.rect.y(), c.nested.y() + 42.0)         # 3em of padding
        self.assertEqual(c.thread.getRect(), (16.5, c.nested.y(), 1.0, c.nested.height()))
        self.assertIsNone(r.thread)                   # the reply has no replies of its own

    def test_a_threaded_blocks_negative_margin_pulls_the_next_comment_up(self):
        flat, _, _ = self.flat([spec(replies=[spec(author="Elliot")]), spec()], threaded=True)
        # 7 (the next comment's margin) + -14 (the replies' bottom margin) = -7
        self.assertEqual(flat[2].rect.y(), flat[0].nested.bottom() - 7.0)

    def test_minimal_actions_leave_the_flow(self):
        plain = self.flat([spec(), spec()])[0]
        minimal = self.flat([spec(), spec()], minimal=True)[0]
        # the text's bottom margin (7) now collapses with the next comment's: 7, not 14
        self.assertEqual(plain[1].rect.y() - plain[0].rect.y() - (
            minimal[1].rect.y() - minimal[0].rect.y()), 14.6875 + 7.0)
        a = minimal[0].actions
        self.assertEqual((a.top(), a.right()), (minimal[0].rect.top(), 650.0))

    def test_sizes_scale_every_em(self):
        small = self.flat([spec()], size="mini")[0][0]
        base = self.flat([spec()])[0][0]
        self.assertAlmostEqual(small.avatar.width(), 27.5, places=3)
        self.assertLess(small.rect.height(), base.rect.height())
        self.assertAlmostEqual(small.font_px, 11.0, places=5)


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def move(self, w, pos: QPointF):
        QApplication.sendEvent(w, QMouseEvent(
            QEvent.Type.MouseMove, pos, w.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def test_the_author_and_an_action_link_change_colour_at_once(self):
        w = K.Comments([spec(actions=("Reply", "Save"))])
        lay = w.flat()[0]
        self.assertEqual(rgba(w.author_colour(0)), "rgba(0, 0, 0, 0.87)")
        self.move(w, lay.author.center())
        self.assertEqual((w.state(), rgba(w.author_colour(0))),
                         ("hover-author", "rgba(30, 112, 191, 1)"))
        self.move(w, lay.action_links[1].center())
        self.assertEqual((w.state(), rgba(w.action_colour(0, 1)), rgba(w.action_colour(0, 0))),
                         ("hover-action", "rgba(0, 0, 0, 0.8)", "rgba(0, 0, 0, 0.4)"))
        self.assertEqual(rgba(w.author_colour(0)), "rgba(0, 0, 0, 0.87)")
        self.move(w, QPointF(-5, -5))
        self.assertEqual(w.state(), "default")

    def test_minimal_actions_are_hidden_until_the_content_is_hovered(self):
        w = K.Comments([spec(actions=("Reply",)), spec()], minimal=True)
        self.assertEqual([w.actions_opacity(0), w.actions_opacity(1)], [0.0, 0.0])
        self.move(w, w.flat()[1].content.center())
        self.assertEqual((w.state(), w.hover_comment()), ("hover-content", 1))
        # the fade starts after its delay
        self.assertEqual(w.actions_opacity(1), 0.0)
        self.assertTrue(all(t.anim.state() == t.anim.State.Stopped for t in w.tracks()))

    def test_without_the_delay_the_fade_starts_at_once_and_takes_200_ms(self):
        w = K.Comments([spec()], minimal=True)
        w.set_hover(0, "content", delay=False)
        (track,) = w.tracks()
        self.assertEqual(track.anim.duration(), 200)
        track.anim.pause()
        track.anim.setCurrentTime(100)
        self.assertTrue(0.0 < w.actions_opacity(0) < 1.0)
        track.anim.setCurrentTime(200)
        self.assertEqual(w.actions_opacity(0), 1.0)

    def test_leaving_before_the_delay_cancels_the_fade(self):
        w = K.Comments([spec()], minimal=True)
        w.set_hover(0, "content")
        self.assertIn(0, w._pending)
        w.set_hover(None)
        self.assertNotIn(0, w._pending)
        self.assertEqual(w.actions_opacity(0), 0.0)

    def test_declared_transitions_read_back_the_live_timing(self):
        w = K.Comments([spec(), spec()], minimal=True)
        got = {d["part"]: (d["property"], d["duration_ms"], d["delay_ms"], d["easing_type"])
               for d in K.declared_transitions(w)}
        self.assertEqual(got, {"actions1": ("opacity", 200.0, 100.0, "BezierSpline"),
                               "actions2": ("opacity", 200.0, 100.0, "BezierSpline")})
        self.assertEqual(K.declared_transitions(K.Comments([spec()])), [])

    def test_a_click_reports_the_comment_it_landed_in(self):
        from PySide6.QtTest import QTest
        w = K.Comments([spec(), spec()])
        seen = []
        w.activated.connect(seen.append)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         w.flat()[1].content.center().toPoint())
        self.assertEqual(seen, [1])


class HarnessMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_every_variant_has_html_and_specs_of_the_same_size(self):
        def count(cs):
            return sum(1 + count(c["replies"]) for c in cs)
        for v, d in hc.VARIANTS.items():
            html = hc.inner_html(v)
            self.assertEqual(html.count('class="author"'), count(d["comments"]), v)

            def total(cs):
                return sum(1 + total(c.replies) for c in cs)
            self.assertEqual(total(hc.specs_of(v)), count(d["comments"]), v)

    def test_every_specimen_fits_its_cell(self):
        for v in hc.VARIANTS:
            _, height, _ = hc.layouts(v)
            self.assertLess(height, hc.CELL - 14, v)

    def test_a_collapsed_comment_is_left_out_of_the_layout_and_kept_in_the_markup(self):
        self.assertIn('class="collapsed comment"', hc.inner_html("collapsed"))
        self.assertEqual([lay.path for lay in hc.layouts("collapsed")[0]], [(1,), (3,)])
        self.assertIn(":not(.collapsed)", hc._sel((2,)))


if __name__ == "__main__":
    unittest.main()
