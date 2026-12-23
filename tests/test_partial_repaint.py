# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A repaint of a part costs that part, shows the same pixels, and stops off screen.

A widget with a transparent background that repaints (the sheen of an active progress bar) makes Qt
repaint each widget under it, in its own few pixels. A table that then lays out the text of all its
rows takes a full core for one 7 px bar. The tests count work (pieces of text drawn, paths built,
repaints asked for), never milliseconds.
"""

from __future__ import annotations

import random
import unittest
from unittest import mock

from PySide6.QtCore import QAbstractAnimation, QCoreApplication, QPoint, QRect, Qt
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QLabel, QStackedWidget, QWidget

from fomantic_qt import _box, message, segment, table
from fomantic_qt._alive import stage
from fomantic_qt._endless import Endless
from fomantic_qt.accordion import Accordion
from fomantic_qt.button import Button
from fomantic_qt.contrib.centered_progress import CenteredProgress
from fomantic_qt.contrib.download import DownloadRow
from fomantic_qt.contrib.striped_progress import StripedProgress
from fomantic_qt.dimmer import Dimmer
from fomantic_qt.form import FormField
from fomantic_qt.loader import Loader
from fomantic_qt.message import Message
from fomantic_qt.modal import Modal
from fomantic_qt.placeholder import Placeholder, line
from fomantic_qt.progress import SHEEN_FRAME_MS, Progress
from fomantic_qt.search import Search
from fomantic_qt.segment import Segment
from fomantic_qt.table import RowSpec, Span, Table
from tests.qt_cleanup import QtCleanup

SCALES = (1.0, 1.25, 1.5)
HEADERS = ("Model", "Size", "State", "Action")
STATES = (None, "active", "positive", "negative", "error", "warning", "disabled")


def block(w: int = 300, h: int = 120) -> QWidget:
    c = QWidget()
    c.setMinimumSize(w, h)
    return c


def rows(n: int = 14) -> list[RowSpec]:
    return [RowSpec((f"r{i} glyph fj", f"{i}.4 GB", "Not downloaded, a text that wraps", "Get"),
                    STATES[i % len(STATES)] if i % 2 else None, indent=i % 3) for i in range(n)]


def grouped() -> list[RowSpec]:
    title = lambda text, **kw: RowSpec((Span(text, 4, bold=True),), collapsible=True, **kw)
    return [title("Newest", expanded=True, summary="2 models"), *rows(3),
            title("Older", summary="5 models, 1 downloaded"), *rows(5)]


def scenes() -> dict:
    """name -> a function that makes a widget at its size."""
    def placed(w, size=None):
        w.resize(size if size is not None else w.sizeHint())
        return w

    def modal():
        host = block(800, 600)
        host.resize(800, 600)
        m = Modal(host, "A title", "some words of a text " * 12, (("Cancel",), ("OK", "primary")))
        host.show()
        m.show_modal()
        for a in m.animations():
            a.setCurrentTime(a.duration())
        m._box._host_for_test = host        # (keeps it alive)
        return m._box

    def dimmer():
        host = block(400, 300)
        host.resize(400, 300)
        d = Dimmer(host, text="Please wait", radius=6.0)
        d.resize(400, 300)
        d._phase, d._opacity = "shown", 0.7
        d._host_for_test = host
        return d

    def segment_with_child(**kw):
        s = Segment(width=420, **kw)
        s.content_layout.addWidget(block())
        return placed(s)

    def prompt_field(**kw):
        return placed(FormField("A label of a field", error=True, required=True,
                                prompt="Please enter a value", width=360, **kw))

    def disabled_field():
        f = placed(FormField("A disabled field", required=True, width=360))
        f.setEnabled(False)
        return f

    def hovered_table():
        t = placed(Table(HEADERS, rows(), celled=True, striped=True, selectable=True, width=560))
        t._set_hover(3)
        for track in t.tracks():
            track.anim.setCurrentTime(track.anim.duration())
        return t

    def indeterminate(name, **kw):
        w = placed(Progress(43, "A label gjpqy", width=300, indeterminate=name, text="Installing",
                            **kw))
        w.loop_animation().pause()
        w.loop_animation().setCurrentTime(900)
        return w

    def striped():
        w = placed(StripedProgress(63, "A label gjpqy", width=300, color="blue"))
        w.loop_animation().pause()
        w.loop_animation().setCurrentTime(900)
        return w

    return {
        "table celled": lambda: placed(Table(HEADERS, rows(), celled=True, striped=True,
                                             compact=True, width=560)),
        "table hovered": hovered_table,
        "table very basic": lambda: placed(Table(HEADERS, rows(), very_basic=True, width=560)),
        "table groups": lambda: placed(Table(HEADERS, grouped(), celled=True, striped=True,
                                             width=560)),
        "segment text": lambda: placed(Segment("Some text gjpqy", width=300)),
        "segment child": segment_with_child,
        "segment attached": lambda: segment_with_child(attached="bottom"),
        "segment raised": lambda: segment_with_child(variant="raised"),
        "segment stacked": lambda: segment_with_child(variant="stacked"),
        "segment placeholder": lambda: placed(Segment(width=420, placeholder=True)),
        "field": lambda: placed(FormField("A label", required=True, width=360)),
        "field prompt": prompt_field,
        "field disabled": disabled_field,
        "message": lambda: placed(Message("A header", "A text gjpqy of the message " * 6,
                                          items=("one", "two gjpqy"), icon="inbox",
                                          closable=True, width=420)),
        "message child": lambda: placed(Message("A header", content=block(), width=420)),
        "accordion": lambda: placed(Accordion([(f"Title {i} gjpqy", f"Paragraph {i}")
                                               for i in range(5)], variant="styled", width=420)),
        "modal box": modal,
        "dimmer": dimmer,
        "progress": lambda: placed(Progress(43, "A label gjpqy", width=300)),
        "centered progress": lambda: placed(CenteredProgress(43, "A label", width=300)),
        "striped progress": striped,
        "progress sliding": lambda: indeterminate("sliding"),
        "progress pulsating": lambda: indeterminate("pulsating", color="blue", active=True),
    }


def render(w: QWidget, scale: float, region: QRegion | None = None) -> QImage:
    """``w`` drawn where it is, whole or only in ``region``, at device pixel ratio ``scale``."""
    img = QImage(round(w.width() * scale), round(w.height() * scale),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(scale)
    img.fill(0xffffffff)
    region = region if region is not None else QRegion(w.rect())
    w.render(img, region.boundingRect().topLeft(), region, QWidget.RenderFlag.DrawChildren)
    return img


def regions(w: QWidget, count: int = 40, seed: int = 7) -> list[QRegion]:
    """Small parts all over the widget: thin bars, blocks at the edges, pairs of rectangles."""
    rnd = random.Random(seed)
    W, H = w.width(), w.height()

    def one() -> QRect:
        rw, rh = rnd.choice(((40, 7), (3, 3), (120, 30), (W, 5), (9, H), (W // 2, H // 2)))
        rw, rh = max(1, min(rw, W)), max(1, min(rh, H))
        return QRect(rnd.randint(0, W - rw), rnd.randint(0, H - rh), rw, rh)
    out = [QRegion(QRect(0, 0, min(12, W), min(12, H))),
           QRegion(QRect(max(0, W - 12), max(0, H - 12), min(12, W), min(12, H)))]
    out += [QRegion(one()) for _ in range(count)]
    return out + [QRegion(one()) | QRegion(one()) for _ in range(count // 4)]


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def spin(self, passes: int = 3) -> None:
        for _ in range(passes):
            QCoreApplication.processEvents()


class SamePixelsTest(Base):
    scenes = staticmethod(scenes)       # (tests/test_container_repaint.py has more of them)
    parts = 40                          # random parts for each scene and scale
    qt_differs = {"field prompt"}       # see test_a_part_is_the_same_area_of_the_whole

    def scene(self, make) -> QWidget:
        w = make()
        if w.window() is not w:
            self.track(w.window())              # a modal's host is a shown window
        else:
            self.addCleanup(w.deleteLater)      # (Accordion.close() is not QWidget's)
        return w

    def test_what_is_left_out_never_changes_a_pixel(self):
        """The same part, drawn with nothing left out: bit for bit the same image."""
        for name, make in self.scenes().items():
            w = self.scene(make)
            for scale in SCALES:
                whole = render(w, scale)
                self.assertGreater(len({whole.pixel(x, y) for x in range(0, whole.width(), 3)
                                        for y in range(0, whole.height(), 3)}), 1, name)
                for region in regions(w, self.parts):
                    part = render(w, scale, region)
                    with mock.patch.object(_box.Exposed, "meets", lambda *a: True), \
                            mock.patch.object(_box.Exposed, "meets_text", lambda *a: True), \
                            mock.patch.object(_box.Exposed, "within", lambda *a: False):
                        everything = render(w, scale, region)
                    with self.subTest(scene=name, scale=scale, part=[r.getRect() for r in region]):
                        self.assertTrue(part == everything)

    def test_a_part_is_the_same_area_of_the_whole(self):
        """At scale 1. (At 1.25 and 1.5 Qt itself samples a scaled image a pixel off beside a clip
        edge, whatever is painted; and it draws the text of a prompt, which is under a painter
        transform, a level off there.)"""
        for name, make in self.scenes().items():
            if name in self.qt_differs:
                continue
            w = self.scene(make)
            whole = render(w, 1.0)
            for region in regions(w, self.parts):
                part = render(w, 1.0, region)
                for r in region:
                    with self.subTest(scene=name, part=r.getRect()):
                        self.assertTrue(part.copy(r) == whole.copy(r))


class OnlyWhatShowsTest(Base):
    def drawn(self, module, name: str, w: QWidget, region: QRegion) -> int:
        """How often painting ``region`` of ``w`` calls ``module.name``."""
        with mock.patch.object(module, name, wraps=getattr(module, name)) as spy:
            render(w, 1.0, region)
        return spy.call_count

    def test_a_table_draws_the_row_under_the_part_and_not_the_others(self):
        t = self.track(Table(HEADERS, rows(40), celled=True, striped=True, width=700))
        t.resize(t.sizeHint())
        everything = self.drawn(table, "draw_text", t, QRegion(t.rect()))
        self.assertGreaterEqual(everything, 4 + 40 * 4)             # the control
        cell = t.cell_rect(20, 2)
        bar = QRect(round(cell.center().x()) - 20, round(cell.center().y()) - 3, 40, 7)
        self.assertLessEqual(self.drawn(table, "draw_text", t, QRegion(bar)), 3)
        self.assertEqual(self.drawn(table, "rounded", t, QRegion(bar)), 0)

    def test_a_table_draws_what_lies_between_no_two_parts(self):
        t = self.track(Table(HEADERS, rows(40), celled=True, striped=True, width=700))
        t.resize(t.sizeHint())
        parts = QRegion()
        for row in (2, 35):
            c = t.cell_rect(row, 3).center()
            parts |= QRegion(QRect(round(c.x()) - 5, round(c.y()) - 3, 10, 6))
        self.assertLessEqual(self.drawn(table, "draw_text", t, parts), 4)

    def test_a_box_builds_no_path_for_a_part_inside_it(self):
        inside = QRegion(QRect(150, 80, 40, 7))
        s = self.track(scenes()["segment child"]())
        self.assertGreater(self.drawn(_box, "rounded", s, QRegion(s.rect())), 0)
        self.assertEqual(self.drawn(_box, "rounded", s, inside), 0)
        m = self.track(scenes()["message child"]())
        self.assertGreater(self.drawn(message, "draw_text", m, QRegion(m.rect())), 0)
        self.assertEqual(self.drawn(message, "draw_text", m, inside), 0)
        self.assertEqual(self.drawn(message, "rounded", m, inside), 0)

    def test_a_segments_text_is_drawn_only_where_it_shows(self):
        s = self.track(Segment("Some text", width=300))
        s.resize(300, 400)
        self.assertEqual(self.drawn(segment, "draw_text", s, QRegion(s.rect())), 1)
        self.assertEqual(self.drawn(segment, "draw_text", s, QRegion(QRect(100, 300, 40, 7))), 0)


class CountingProgress(Progress):
    """Counts the repaints it asks for, and keeps their rectangles."""

    def __init__(self, *args, **kw):
        self.asked: list[QRect | None] = []
        super().__init__(*args, **kw)

    def update(self, *args) -> None:
        self.asked.append(QRect(args[0]) if args else None)
        super().update(*args)


class ProgressRepaintsTest(Base):
    def test_the_sheen_asks_for_thirty_frames_a_second_of_the_bar(self):
        w = self.track(CountingProgress(50, "label", active=True, width=300))
        w.resize(w.sizeHint())
        sheen = w.sheen_animation()
        sheen.pause()
        w.asked.clear()
        for t in range(0, 2000, 16):            # the ticks of Qt's animation timer
            sheen.setCurrentTime(t)
        self.assertGreater(len(w.asked), 50)
        self.assertLessEqual(len(w.asked), 2000 // SHEEN_FRAME_MS + 1)
        self.assertEqual({r.getRect() for r in w.asked}, {(0, 0, 150, w.box_rect().toRect().height())})

    def test_a_report_that_moves_no_pixel_asks_for_no_repaint(self):
        w = self.track(CountingProgress(10, width=300, show_percent=False))
        w.resize(w.sizeHint())
        w.set_percent(10.0)
        w.asked.clear()
        width = w.track("width").anim
        for i in range(1, 101):                 # 10 % to 11 %: three pixels
            w.set_percent(10 + i / 100)
            for t in (0, 16, 50, 100):
                width.setCurrentTime(t)
        self.assertEqual(w.bar_rect().width(), 33.0)
        self.assertGreaterEqual(len(w.asked), 3)
        self.assertLessEqual(len(w.asked), 6)

    def test_what_the_owner_switches_is_painted_at_the_next_report(self):
        for w, name in ((CenteredProgress(0, show_text=False), "show_text"),
                        (Progress(0, show_percent=False), "show_percent")):
            self.track(w).resize(w.sizeHint())
            w.set_percent(0)
            with mock.patch.object(type(w), "update") as update:
                w.set_percent(0)
                self.assertEqual(update.call_count, 0)
                setattr(w, name, True)
                w.set_percent(0)
                self.assertEqual(update.call_count, 1, name)

    def test_after_a_resize_a_bar_that_comes_back_to_its_old_width_is_painted(self):
        w = self.track(CountingProgress(50, width=None, show_percent=False))
        w.resize(200, 30)
        w.set_percent(50)
        w.resize(100, 30)
        w.asked.clear()
        w.set_percent(100)                      # 100 px again, as before the resize
        w.track("width").anim.setCurrentTime(100)
        self.assertGreaterEqual(len(w.asked), 1)


class OffScreenTest(Base):
    def endless(self, w) -> Endless:
        return next(a for o in (w, *w.findChildren(QWidget)) for a in stage(o).findChildren(Endless))

    def makers(self) -> dict:
        def button():
            b = Button("Save")
            b.set_loading(True)
            return b
        return {"progress": lambda: Progress(40, active=True),
                "striped progress": lambda: StripedProgress(40),
                "progress indeterminate": lambda: Progress(40, indeterminate="sliding"),
                "loader": lambda: self.loader_host(),
                "placeholder": lambda: Placeholder([line(), line()]),
                "search": lambda: Search([], loading=True),
                "button": button}

    @staticmethod
    def loader_host() -> QWidget:
        host = QWidget()
        host.resize(100, 100)
        Loader(host)
        return host

    def test_an_endless_animation_stops_with_its_page_and_goes_on_with_it(self):
        Running, Paused = QAbstractAnimation.State.Running, QAbstractAnimation.State.Paused
        for name, make in self.makers().items():
            with self.subTest(name):
                stack, w = QStackedWidget(), make()
                stack.addWidget(w)
                stack.addWidget(QLabel("another page"))
                self.shown(stack)
                self.spin()
                a = self.endless(w)
                self.assertEqual(a.state(), Running)
                a.setCurrentTime(200)
                stack.setCurrentIndex(1)
                self.spin()
                self.assertEqual(a.state(), Paused)
                at = a.currentTime()
                stack.setCurrentIndex(0)
                self.spin()
                self.assertEqual(a.state(), Running)
                self.assertGreaterEqual(a.currentTime(), at)    # from where it was
                stack.hide()
                self.assertEqual(a.state(), Paused)

    def test_it_does_not_run_on_a_page_that_was_never_shown(self):
        Running, Paused = QAbstractAnimation.State.Running, QAbstractAnimation.State.Paused
        for name, make in self.makers().items():
            with self.subTest(name):
                stack, w = QStackedWidget(), make()
                stack.addWidget(QLabel("the first page"))
                stack.addWidget(w)
                a = self.endless(w)
                self.assertEqual(a.state(), Running)            # (no window yet)
                self.shown(stack)
                a.setCurrentTime(200)                           # a tick
                self.assertEqual(a.state(), Paused)
                stack.setCurrentIndex(1)
                self.spin()
                self.assertEqual(a.state(), Running)
                self.assertGreaterEqual(a.currentTime(), 200)

    def test_a_minimised_window_stops_it(self):
        w = self.shown(Progress(40, active=True))
        self.spin()
        w.setWindowState(Qt.WindowState.WindowMinimized)
        self.spin()
        # (the platform reports the window as not exposed, Qt sends a spontaneous hide)
        self.assertEqual(w.sheen_animation().state(), QAbstractAnimation.State.Paused)
        w.setWindowState(Qt.WindowState.WindowNoState)
        self.spin()
        self.assertEqual(w.sheen_animation().state(), QAbstractAnimation.State.Running)

    def test_it_starts_held_on_a_page_that_is_hidden_now(self):
        for lazy in (False, True):
            b = self.shown(Button("Save"))
            if not lazy:
                b.set_loading(True)
                b.set_loading(False)
            b.hide()
            b.set_loading(True)
            self.assertEqual(b.animations_running(), 0)
            b.show()
            self.assertEqual(b.animations_running(), 1)

    def test_one_a_caller_paused_stays_paused(self):
        w = self.shown(Progress(40, active=True))
        w.sheen_animation().pause()
        w.hide()
        w.show()
        self.assertEqual(w.sheen_animation().state(), QAbstractAnimation.State.Paused)

    def test_one_stopped_while_hidden_stays_stopped(self):
        w = self.shown(Progress(40, active=True))
        w.hide()
        w.set_state("error")
        w.show()
        self.assertEqual(w.sheen_animation().state(), QAbstractAnimation.State.Stopped)

    def test_a_widget_never_shown_moves(self):
        w = self.track(Progress(40, active=True))
        w.hide()
        self.assertEqual(w.sheen_animation().state(), QAbstractAnimation.State.Running)

    def test_the_download_row_too(self):
        row = self.shown(DownloadRow(compact=True))
        row.set_bytes(10, 100)
        self.spin()
        sheen = row._progress.sheen_animation()
        self.assertEqual(sheen.state(), QAbstractAnimation.State.Running)
        row.setWindowState(Qt.WindowState.WindowMinimized)
        self.spin()
        row.set_bytes(20, 100)
        row._paint_state()                      # a report arrives while it is minimised
        self.assertNotEqual(sheen.state(), QAbstractAnimation.State.Running)


if __name__ == "__main__":
    unittest.main()
