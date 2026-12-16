# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.contrib.centered_progress (#26): a percentage centred on the track that changes
colour exactly where the bar passes under it, and DownloadRow's ``percent_position``.

Not a port of a Fomantic module (its progress has no such style), so these tests are its whole
acceptance."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from fomantic_qt import progress
from fomantic_qt._css import colour
from fomantic_qt.contrib import centered_progress as cp
from fomantic_qt.contrib.centered_progress import CenteredProgress, contrast_ratio
from fomantic_qt.contrib.download import PERCENT_POSITIONS, DownloadRow
from tests.qt_cleanup import QtCleanup

WIDTH = 302                 # 50 % is 151 px: an odd edge, which sits mid pixel at a ratio of 1.5
RED, BLUE = QColor(255, 0, 0), QColor(0, 0, 255)


def render(widget: QWidget, scale: float) -> QImage:
    """The widget painted into a pixmap of that device pixel ratio (what the harness does)."""
    pm = QPixmap(widget.size() * scale)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.GlobalColor.white)
    widget.render(pm, QPoint(), QRegion(QRect(QPoint(0, 0), widget.size())),
                  QWidget.RenderFlag.DrawChildren)
    return pm.toImage()


def lum(c: QColor) -> float:
    return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()


class Case(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def bar(self, percent=50, **kwargs) -> CenteredProgress:
        w = self.track(CenteredProgress(percent, width=WIDTH, **kwargs))
        w.resize(w.sizeHint())
        return w

    def text_pixels(self, w, scale, x0, x1):
        """The colours of the pixels in the text's rows between logical x0 and x1, as
        (device x, QColor)."""
        img = render(w, scale)
        pr = w.percent_rect()
        rows = range(int(pr.top() * scale), int((pr.top() + pr.height()) * scale) + 1)
        return [(x, img.pixelColor(x, y)) for y in rows
                for x in range(int(x0 * scale), int(x1 * scale))]


class ColourRuleTest(Case):
    def test_the_decision_for_yellow_and_olive(self):
        white = colour("#ffffff")
        ratios = {c: contrast_ratio(white, colour(progress.TOKENS[progress.colour_token(c)]))
                  for c in progress.COLOURS}
        self.assertAlmostEqual(ratios["yellow"], 1.70, places=2)
        self.assertAlmostEqual(ratios["olive"], 1.81, places=2)
        self.assertAlmostEqual(ratios["primary"], 3.94, places=2)
        self.assertGreater(min(r for c, r in ratios.items() if c not in ("yellow", "olive")), 2.5)
        self.assertAlmostEqual(contrast_ratio(colour("#000000"), white), 21.0)

    def test_white_on_every_colour_but_yellow_and_olive_which_get_the_dark_text(self):
        for name in (*progress.COLOURS, None):
            w = self.bar(color=name)
            on_bar, on_track = w.text_colours()
            with self.subTest(colour=name):
                if name in ("yellow", "olive"):
                    self.assertEqual(on_bar, w.style_now().track.color)
                else:
                    self.assertEqual(on_bar, QColor(255, 255, 255))
                self.assertEqual(on_track, colour("rgba(0, 0, 0, 0.87)"))   # the core's text

    def test_white_on_success_and_error(self):
        for state in ("success", "error"):
            self.assertEqual(self.bar(state=state, color="yellow").text_colours()[0],
                             QColor(255, 255, 255))

    def test_the_text_on_the_bar_is_readable_everywhere(self):
        for name in (*progress.COLOURS, None):
            w = self.bar(color=name)
            self.assertGreaterEqual(
                contrast_ratio(w.text_colours()[0], w.style_now().bar.background), 2.0, name)


class EdgeTest(Case):
    """White inside the bar, dark outside it, with the change exactly at the bar's edge."""

    def check_edge(self, w, scale, *, slack=0, both_sides=False):
        edge = w.bar_rect().right()
        bar_lum = lum(w.style_now().bar.background)
        track_lum = 229.0                       # rgba(0,0,0,.1) over the white page
        ink_bar = ink_track = 0
        for x, c in self.text_pixels(w, scale, edge - 14, edge + 14):
            device_edge = edge * scale
            if x + 1 <= device_edge - slack:                    # wholly in the bar
                self.assertGreaterEqual(lum(c), bar_lum - 2, f"dark ink in the bar at {x}")
                ink_bar += lum(c) > bar_lum + 20
            elif x >= device_edge + slack:                      # wholly on the track
                self.assertLessEqual(lum(c), track_lum + 2, f"white ink on the track at {x}")
                ink_track += lum(c) < track_lum - 20
        # the controls: the ink was found (both sides of the edge, when it is mid text)
        self.assertGreater(ink_bar + ink_track, 20)
        if both_sides:
            self.assertGreater(ink_bar, 20)
            self.assertGreater(ink_track, 20)

    def test_the_colour_changes_at_the_edge_at_49_50_and_51_percent(self):
        for percent in (49, 50, 51):
            for scale in (1.0, 1.5):
                w = self.bar(percent, color="primary")
                w.track("width").anim.setCurrentTime(100)
                with self.subTest(percent=percent, scale=scale):
                    self.check_edge(w, scale, slack=1 if scale != 1.0 else 0, both_sides=True)

    def test_in_the_middle_of_a_digit(self):
        w = self.bar(50, color="primary")
        digit_x = [x for c, x in w.glyphs() if c.isdigit()]
        edge = w.bar_rect().right()
        self.assertTrue(any(x < edge < x + w.digit_cell() for x in digit_x))

    def test_all_white_at_100_and_all_dark_at_0(self):
        full, empty = self.bar(100, color="primary"), self.bar(0, color="primary")
        bar_lum = lum(full.style_now().bar.background)
        for x, c in self.text_pixels(full, 1.0, 100, 200):
            self.assertGreaterEqual(lum(c), bar_lum - 2)
        for x, c in self.text_pixels(empty, 1.0, 100, 200):
            self.assertLessEqual(lum(c), 229.0 + 2)

    def test_the_two_drawings_never_share_a_pixel(self):
        # each side in a pure colour on a transparent image: a pixel with both red and blue ink
        # was drawn by both clips
        for scale in (1.0, 1.5, 2.0):
            w = self.bar(50, color="primary")
            w.track("width").anim.setCurrentTime(100)
            img = QImage(w.size() * scale, QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(scale)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            w.paint_text(p, RED, BLUE)
            p.end()
            reds = blues = both = 0
            for y in range(img.height()):
                for x in range(img.width()):
                    c = img.pixelColor(x, y)
                    r, b = c.red() > 0, c.blue() > 0
                    reds += r
                    blues += b
                    both += r and b
            with self.subTest(scale=scale):
                self.assertGreater(reds, 50)
                self.assertGreater(blues, 50)
                self.assertEqual(both, 0)

    def test_the_edge_follows_the_animated_width(self):
        w = self.bar(40, color="primary")
        w.set_percent(60)
        anim = w.track("width").anim
        seen, checked = [], 0
        for t in range(0, 101, 5):
            anim.setCurrentTime(t)
            edge = w.bar_rect().right()
            seen.append(edge)
            if abs(edge - WIDTH / 2) < 12:                  # the edge is under the text
                self.check_edge(w, 1.0)
                checked += 1
        self.assertEqual(seen, sorted(seen))
        self.assertLess(seen[0], WIDTH / 2 - 20)            # the animation really crosses it
        self.assertGreater(seen[-1], WIDTH / 2 + 20)
        self.assertGreaterEqual(checked, 2, seen)           # and was checked in the middle

    def test_the_rounded_end_is_the_clip(self):
        # the clip is the core's rounded bar: the corner of the bar's bounding box is outside it
        w = self.bar(50, color="primary")
        r = w.bar_rect()
        bar_path = cp.rounded(r, w.style_now().bar.radius)
        self.assertTrue(bar_path.contains(r.center()))
        self.assertFalse(bar_path.contains(QPointF(r.right() - 0.3, r.top() + 0.3)))
        self.assertFalse(bar_path.contains(QPointF(r.right() - 0.3, r.bottom() - 0.3)))


class PlacementTest(Case):
    def test_the_text_is_centred_on_the_track_from_0_to_100(self):
        for percent in range(0, 101):
            w = self.bar(percent)
            g = w.glyphs()
            span_l = g[0][1] - (w.digit_cell() - self.own(w, g[0][0])) / 2
            last_c, last_x = g[-1]
            span_r = last_x + self.own(w, last_c)
            centre = (span_l + span_r) / 2
            with self.subTest(percent=percent):
                self.assertAlmostEqual(centre, WIDTH / 2, delta=0.01)

    @staticmethod
    def own(w, char):
        s = w.style_now()
        return cp.text_width(char, s.percent_font_px, s.percent_weight)

    def test_a_digit_stays_where_it_is_while_the_digits_change(self):
        for count, values in ((1, range(0, 10)), (2, range(10, 100))):
            cells = set()
            for v in values:
                w = self.bar(v)
                cell = w.digit_cell()
                # the left edge of each digit's cell, and of the %, is the same for every value
                cells.add(tuple(round(x - ((cell - self.own(w, c)) / 2 if c.isdigit() else 0), 6)
                                for c, x in w.glyphs()))
            with self.subTest(digits=count):
                self.assertEqual(len(cells), 1)

    def test_a_digit_is_centred_in_its_cell(self):
        w1, w2 = self.bar(11), self.bar(88)
        cell = w1.digit_cell()
        self.assertAlmostEqual(w1.glyphs()[0][1] + self.own(w1, "1") / 2,
                               w2.glyphs()[0][1] + self.own(w2, "8") / 2, places=6)
        self.assertGreaterEqual(cell, max(self.own(w1, d) for d in "0123456789") - 1e-9)

    def test_the_inked_text_is_centred_in_pixels_too(self):
        for percent in (0, 7, 11, 48, 50, 88, 99, 100):
            w = self.bar(percent)
            img = QImage(w.size(), QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            w.paint_text(p, RED, RED)
            p.end()
            xs = [x for y in range(img.height()) for x in range(img.width())
                  if img.pixelColor(x, y).alpha() > 40]
            with self.subTest(percent=percent):
                self.assertAlmostEqual((min(xs) + max(xs) + 1) / 2, WIDTH / 2, delta=2.0)

    def test_the_font_size_weight_and_line_are_the_cores(self):
        w = self.bar(100)
        s = w.style_now()
        self.assertEqual((s.percent_font_px, s.percent_weight), (13.0, 700))
        # the same rows carry the ink as in the core's own percentage text
        core = self.track(progress.Progress(100, width=WIDTH))
        core.resize(core.sizeHint())

        def ink_rows(widget, x0):       # the core's text is at the bar's end, ours in the middle
            img = render(widget, 1.0)
            base = lum(img.pixelColor(5, 12))             # the bar, which fills the track here
            rows = [y for y in range(img.height())
                    if any(lum(img.pixelColor(x, y)) > base + 15 for x in range(x0, x0 + 50))]
            return rows[0], rows[-1]
        mine, theirs = ink_rows(w, WIDTH // 2 - 25), ink_rows(core, WIDTH - 60)
        self.assertEqual(mine, theirs)
        self.assertGreater(mine[1] - mine[0], 8)                 # a real run of text, not a row


class NoTextTest(Case):
    def test_show_text_off_is_the_core_bar(self):
        w = self.bar(50, color="primary", show_text=False)
        ref = self.track(progress.Progress(50, width=WIDTH, show_percent=False, color="primary"))
        ref.resize(ref.sizeHint())
        self.assertEqual(render(w, 1.0), render(ref, 1.0))

    def test_the_core_text_is_never_drawn_and_the_bar_has_no_minimum_width(self):
        w = self.bar(1)
        self.assertFalse(w.show_percent)
        self.assertEqual(w.bar_rect().width(), 3.0)         # 1 % of 302, not the core's 35 px
        self.assertEqual(self.bar(0).bar_rect().width(), 0.0)

    def test_the_core_keeps_doing_the_rest(self):
        w = self.bar(40, color="red", active=True)
        self.assertEqual(w.sheen_animation().state().name, "Running")
        w.set_state("success")
        self.assertEqual(w.state(), "success")
        self.assertEqual(w.text_colours()[0], QColor(255, 255, 255))
        with self.assertRaises(TypeError):
            CenteredProgress(size="tiny")


class RowTest(Case):
    def row(self, **kwargs):
        r = self.shown(DownloadRow(**kwargs))
        r.resize(360, r.sizeHint().height())
        QTest.qWait(0)
        return r

    def test_the_default_is_the_cores_bar_unchanged(self):
        self.assertEqual(PERCENT_POSITIONS, ("end", "center"))
        r = self.row()
        self.assertIs(type(r._progress), progress.Progress)
        r.set_bytes(1, 10)
        self.assertTrue(r._progress.show_percent)

    def test_center_uses_the_centred_bar(self):
        r = self.row(percent_position="center", color="primary")
        self.assertIs(type(r._progress), CenteredProgress)
        self.assertEqual(r._progress.color(), "primary")
        self.assertFalse(r._progress.show_percent)          # the core's own text stays off

    def test_the_text_follows_the_states(self):
        cases = {                   # name: (what happens, is there text in the bar)
            "waiting": (lambda r: r.set_waiting(), False),
            "0 %": (lambda r: r.set_bytes(0, 100), True),
            "unknown total": (lambda r: r.set_bytes(5, 0), False),
            "running": (lambda r: r.set_bytes(40, 100), True),
            "checking": (lambda r: r.set_checking(), True),
            "done": (lambda r: r.set_done(), True),
            "failed": (lambda r: (r.set_bytes(40, 100), r.set_failed("x")), True),
        }
        for name, (call, text) in cases.items():
            r = self.row(percent_position="center")
            call(r)
            with self.subTest(name):
                self.assertEqual(r._progress.show_text, text)
                self.assertFalse(r._progress.show_percent)

    def test_the_compact_row_ignores_it(self):
        r = self.row(percent_position="center", compact=True)
        self.assertIs(type(r._progress), progress.Progress)
        self.assertEqual(r._progress.size_name, "tiny")
        self.assertFalse(r._progress.show_percent)

    def test_an_unknown_position_is_an_error(self):
        with self.assertRaises(ValueError):
            DownloadRow(percent_position="left")


if __name__ == "__main__":
    unittest.main()
