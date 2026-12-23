# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A small animation in a container costs the same whatever the container holds (#53).

The pixels: what a container leaves out never changes one (the test of tests/test_partial_repaint.py,
with more scenes). The run: an active ``Progress`` in each container, and the ink of one of its
frames, with few items and with many. Add each new container to ``scenes()`` and ``CONTAINERS``."""

from __future__ import annotations

import sys
import time
import unittest
from collections import Counter
from datetime import datetime

from PySide6.QtCore import QCoreApplication, QObject, QPointF, QRect, QVariantAnimation
from PySide6.QtGui import QColor, QImage, QPaintEvent, QPainter, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from fomantic_qt import _box, _painting
from fomantic_qt._alive import stage
from fomantic_qt.accordion import Accordion
from fomantic_qt.breadcrumb import Breadcrumb, Divider, Section
from fomantic_qt.calendar import Calendar
from fomantic_qt.card import Cards, CardSpec
from fomantic_qt.comment import Comments, CommentSpec
from fomantic_qt.container import Container
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.feed import EventSpec, Feed
from fomantic_qt.flyout import FlyoutContext
from fomantic_qt.grid import Column, Grid, Row
from fomantic_qt.header import Header, IconHeader
from fomantic_qt.image import Image
from fomantic_qt.item import Items, ItemSpec
from fomantic_qt.list import ItemSpec as ListItem
from fomantic_qt.list import List
from fomantic_qt.menu import ItemSpec as MenuItem
from fomantic_qt.menu import Menu
from fomantic_qt.message import Message
from fomantic_qt.placeholder import Placeholder, line
from fomantic_qt.popup import Popup
from fomantic_qt.progress import Progress
from fomantic_qt.rail import RailScene, RailSpec
from fomantic_qt.rating import Rating
from fomantic_qt.search import Search
from fomantic_qt.slider import Slider
from fomantic_qt.step import Steps, StepSpec
from fomantic_qt.table import Table
from fomantic_qt.toast import Toast
from tests import test_partial_repaint as partial

LONG = "Averyveryverylongwordgjpqythatleavesitsboxattheside"
HEBREW = "\u05e9\u05dc\u05d5\u05dd \u05e2\u05d5\u05dc\u05dd"


def picture(w: int = 60, h: int = 40) -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    for y in range(h):
        for x in range(w):
            img.setPixelColor(x, y, QColor(4 * x, 6 * y, 120))
    return img


def cards(n: int, **kw) -> Cards:
    colours = (None, "red", "blue")
    return Cards([CardSpec(f"Card {i} gjpqy", picture() if i % 3 == 0 else None, bool(i % 2),
                           ("2 days ago",), ("Some words of a text that wraps " * 2, HEBREW),
                           ("22 friends", LONG), None if kw else colours[i % 3], not kw and i % 3 == 0)
                  for i in range(n)], **kw)


def feed(n: int, **kw) -> Feed:
    return Feed([EventSpec(picture(40, 40) if i % 2 else "search", f"{i} days ago", (),
                           "Some words of a text gjpqy " * 8, (picture(), picture()), "4 Likes")
                 for i in range(n)], **kw)


def comments(n: int, **kw) -> Comments:
    reply = CommentSpec("Reply gjpqy", ("now",), "short " + HEBREW, ("Reply",), picture(35, 35))
    return Comments([CommentSpec(f"Author {i}", ("today", "5 faves"), "Some words of a text " * 6,
                                 ("Reply", "Hide"), picture(35, 35), [reply] if i % 2 else [])
                     for i in range(n)], **kw)


def items(n: int, **kw) -> Items:
    return Items([ItemSpec(f"Item {i} gjpqy", picture() if i % 2 else None, True, ("meta", "more"),
                           ("Some words of a text " * 5, LONG * 2), ("extra",)) for i in range(n)],
                 **kw)


def list_of(n: int, variant: str = "plain", **kw) -> List:
    kinds = (lambda i: ListItem(f"Item {i} gjpqy"), lambda i: ListItem(LONG * 2 + " and words " * 9),
             lambda i: ListItem(None, "search", f"Header {i}", "A description gjpqy"))
    return List([kinds[i % 3](i) for i in range(n)], variant, **kw)


def grid_of(n: int, cls: str = "ui celled grid", **kw) -> Grid:
    return Grid(tuple(Row((Column((f"Row {i} gjpqy", LONG), "four wide column"),
                           Column(("words " * 30,), "eight wide red column"),
                           Column((HEBREW,), "four wide column"))) for i in range(n)), cls,
                available_width=600.0, **kw)


def steps(n: int, **kw) -> Steps:
    return Steps([StepSpec(f"Step {i} gjpqy", "A description", "truck" if i % 2 else None,
                           active=i == 1, completed=i == 3) for i in range(n)], **kw)


def crumbs(n: int, **kw) -> Breadcrumb:
    out: list = []
    for i in range(n):
        out += [Section(f"Section {i} gjpqy", link=True), Divider(icon="right angle" if i % 2 else None)]
    return Breadcrumb([*out, Section("Last", active=True)], **kw)


def slider(n: int, **kw) -> Slider:
    return Slider(0, n, 2, 1, labels=tuple((i, f"{i}g") for i in range(n + 1)), ticked=True,
                  width=30.0 * n, **kw)


def toasts(n: int) -> Toast:
    t = Toast(500, 90 * n)
    for i in range(n):
        t.show_toast("Some words of a text gjpqy", f"Toast {i}", "success", True, 0)
    for a in t.animations():
        a.setCurrentTime(a.duration())
    return t


def sections(n: int, **kw) -> Menu:
    """A menu with everything it can have: headers, dots, hidden items, a ring for the keys."""
    specs = [MenuItem("First header", header=True)]
    for i in range(n):
        specs += [MenuItem(f"Item {i} gjpqy" if i % 4 else LONG, mark=(None, "red", "blue")[i % 3]),
                  MenuItem(f"Hidden {i}", hidden=True)]
        if i % 3 == 2:
            specs.append(MenuItem(f"Header {i}", header=True))
    return Menu(specs, "vertical-tabular", 3, selectable=True, glide=True, mark_room=True, **kw)


def gliding(n: int, **kw) -> Menu:
    """... with the active box on its way, two items above the place it goes to."""
    m = sections(n, **kw)
    m._glide.start = m._glide.value = -61.3
    return m


def overlays(n: int) -> dict:
    """name -> (what is open over a page, with ``n`` items or lines)."""
    def page() -> QWidget:
        p = QWidget()
        p.resize(900, 1400)
        return p

    def shown(p: QWidget, w: QWidget) -> QWidget:
        """Its animations are at their end."""
        for o in (p, *p.findChildren(QObject)):     # (a Transition is no widget)
            for a in stage(o).findChildren(QVariantAnimation):
                if a.loopCount() == 1 and a.state() == QVariantAnimation.State.Running:
                    a.setCurrentTime(a.duration())
        w._page_for_test = p            # (keeps it alive)
        return w

    def dropdown():
        p = page()
        d = Dropdown([f"Item {i} gjpqy" for i in range(n)], parent=p)
        p.show()
        d.open()
        return shown(p, d._panel)

    def search():
        p = page()
        s = Search([{"title": f"Alpha {i}", "description": "gjpqy"} for i in range(n)], parent=p)
        s._max = 0                      # (all of them)
        p.show()
        s.field.setText("Alpha")
        s.query()
        return shown(p, s._panel)

    def popup():
        p = page()
        target = QWidget(p)
        target.setGeometry(300, 40, 40, 20)
        w = Popup(target, "Some words gjpqy " * n, "A title gjpqy " * n, "bottom left", parent=p)
        p.show()
        w.show_popup()
        return shown(p, w)

    def flyout():
        p = FlyoutContext(None, "left", "A title", "Some words gjpqy " * 9 * n)
        p.resize(900, 1400)
        p.show()
        p.show_flyout()
        return shown(p, p.flyout)
    return {"dropdown menu": dropdown, "search results": search, "popup": popup, "flyout": flyout}


def scenes() -> dict:
    """name -> a function that makes a widget at its size."""
    def placed(make, *args, **kw):
        def scene():
            w = make(*args, **kw)
            w.resize(w.sizeHint())
            return w
        return scene

    def lifted():
        w = cards(6, link=True)
        w.resize(w.sizeHint())
        w._lift[2].retarget(1.0)
        w._lift[2].anim.setCurrentTime(40)
        return w

    def off(make):
        w = make()
        w.setEnabled(False)
        return w

    def wide(w, extra: int = 300):
        w.resize(w.width() + extra, w.height())     # (the long word leaves its item, not the widget)
        return w

    def in_flight():
        w = overlays(9)["popup"]()
        w._scale, w._opacity = 0.8, 0.7
        return w

    def sliding():
        w = overlays(9)["dropdown menu"]()
        w.owner._slide.value = 0.5
        return w

    return {
        "popup in flight": in_flight, "dropdown menu that slides": sliding,
        **overlays(9), "calendar": placed(Calendar, None, datetime(2026, 5, 14)),
        "menu of sections": lambda: wide(placed(sections, 7)()),
        "menu of sections, narrow": placed(sections, 7, width=130.0, icon_side="left"),
        "menu that glides": placed(gliding, 7, width="content"),
        "menu in a wide place": lambda: wide(placed(Menu, ["Home", LONG + LONG], "vertical")()),
        "list in a wide place": lambda: wide(placed(list_of, 5, width=200.0)()),
        "cards": placed(cards, 7), "cards, horizontal": placed(cards, 4, horizontal=True),
        "card lifted": lifted, "cards, inverted": placed(cards, 5, inverted=True),
        "feed": placed(feed, 4, width=360.0), "feed, large": placed(feed, 3, size="large"),
        "comments": placed(comments, 4, width=400.0),
        "comments, threaded": placed(comments, 4, threaded=True, size="large"),
        "items": placed(items, 4, divided=True), "items, relaxed": placed(items, 3, relaxed="relaxed"),
        **{f"list {v}": placed(list_of, 8, v, active=2, width=200.0)
           for v in ("plain", "bulleted", "ordered", "divided", "relaxed", "selection")},
        "grid celled": placed(grid_of, 5), "grid divided": placed(grid_of, 5, "ui divided grid"),
        "grid vertically divided": placed(grid_of, 4, "ui vertically divided grid"),
        "grid of columns": lambda: placed(Grid, tuple(
            Column((f"Column {i}", LONG)) for i in range(9)), "ui four column grid", 500.0)(),
        **{f"menu {v}": placed(Menu, ["Home", "Messages gjpqy", LONG + LONG, "Friends"], v, 1)
           for v in ("menu", "vertical", "tabular", "vertical-tabular", "secondary-pointing")},
        "steps": placed(steps, 5), "steps, vertical": placed(steps, 5, vertical=True),
        "steps, ordered": placed(steps, 4, ordered=True, size="large"),
        "steps, stacked": placed(steps, 4, viewport_width=500.0, available_width=400.0),
        "breadcrumb": placed(crumbs, 5), "breadcrumb, large": placed(crumbs, 3, size="large"),
        "container": placed(Container, "some words gjpqy " * 90, align="justified",
                            text_container=True, available_width=800.0),
        "container, centred": placed(Container, "some words gjpqy " * 60, align="center",
                                     available_width=800.0),
        "header": placed(Header, "Some words gjpqy " * 9, icon="settings", dividing=True,
                         sub_text="More words gjpqy " * 9, width=300),
        "header, disabled": placed(Header, LONG * 2, disabled=True, width=300),
        "icon header": placed(IconHeader, "Some words " * 5, "settings", "More words " * 9, width=260),
        "rating": placed(Rating, 8, 3.5, size="huge"),
        "rating, heart": placed(Rating, 8, 3, "heart", size="large"),
        "slider": placed(slider, 8), "slider, disabled": lambda: off(placed(slider, 8)),
        "rail": placed(RailScene, [RailSpec("left", LONG, dividing=True), RailSpec("right", "Right")]),
        "images": placed(Image, picture(), "ui tiny images", "images", count=5,
                         available_width=500.0),
        "placeholder": lambda: still(placed(Placeholder, [line() for _ in range(6)])()),
        "toasts": lambda: placed(toasts, 3)(),
    }


def still(w: Placeholder) -> Placeholder:
    for a in w.animations():
        a.pause()
        a.setCurrentTime(700)
    return w


class ContainerPixelsTest(partial.SamePixelsTest):
    scenes = staticmethod(scenes)
    parts = 12
    qt_differs = {"items", "items, relaxed"}        # (their pictures are scaled)


# -- the run ---------------------------------------------------------------------------------------

INK = {"drawText", "drawImage", "drawPixmap", "drawPath", "drawPolygon", "drawRoundedRect",
       "fillPath", "fillRect"}
# container -> (number of items) -> the widget. The first items are at the same place for each number.
CONTAINERS = {
    "table": lambda n: Table(("a", "b"), [(f"r{i}", "x") for i in range(n)], celled=True),
    "accordion": lambda n: Accordion([(f"Title {i}", "text") for i in range(n)], "styled"),
    "message": lambda n: Message("Header", "Text", tuple(f"item {i}" for i in range(n))),
    "cards": lambda n: cards(4 * n), "feed": feed, "comments": comments, "items": items,
    "list": list_of, "grid": grid_of, "menu": lambda n: Menu([f"Item {i}" for i in range(n)]),
    "vertical menu": lambda n: Menu([f"Item {i}" for i in range(n)], "vertical"),
    "menu of sections": sections,
    "steps": lambda n: steps(n, available_width=200.0 * n),
    "vertical steps": lambda n: steps(n, vertical=True),
    "breadcrumb": crumbs, "container": lambda n: Container("some words gjpqy " * 60 * n),
    "header": lambda n: Header("some words gjpqy " * 9 * n, width=300),
    "icon header": lambda n: IconHeader("some words " * 9 * n, "search", "more words " * 9 * n,
                                        width=300),
    "rating": lambda n: Rating(n, 2, size="massive"), "slider": slider,
    "images": lambda n: Image(picture(), "ui tiny images", "images", count=n,
                              available_width=160.0 * n),
    "placeholder": lambda n: still(Placeholder([line() for _ in range(n)])),
}


class Ink:
    """Counts the calls that put something on a painter while the block runs."""

    def __enter__(self) -> Counter:
        self.count: Counter = Counter()
        self._before = sys.getprofile()
        sys.setprofile(self._see)
        return self.count

    def _see(self, _frame, what, function) -> None:
        if what == "c_call" and getattr(function, "__name__", "") in INK:
            self.count[function.__name__] += 1

    def __exit__(self, *_error) -> None:
        sys.setprofile(self._before)


class SameCostTest(partial.Base):
    def frame(self, make, n: int) -> int:
        """The ink of one frame of an active ``Progress`` on top of the container's first items."""
        window = self.track(QWidget())
        host = make(n)
        host.setParent(window)
        host.resize(host.sizeHint())
        window.resize(host.width(), host.height())      # (`Feed.size` is its size name)
        bar = Progress(50, active=True, show_percent=False, width=40, size="tiny", parent=host)
        bar.move(30, 14)
        window.show()
        self.assertTrue(QTest.qWaitForWindowExposed(window))
        sheen = bar.sheen_animation()
        sheen.pause()
        sheen.setCurrentTime(300)
        self.settle()
        with Ink() as ink:
            sheen.setCurrentTime(900)
            QCoreApplication.processEvents()
        self.assertGreater(ink.total(), 0)
        with Ink() as whole:
            partial.render(host, 1.0)
        self.whole = whole.total()
        window.close()          # (what it still has to paint is not counted for the next one)
        return ink.total()

    def settle(self) -> None:
        """Nothing waits to be painted: on a busy machine that takes more than a few passes."""
        quiet = 0
        for _ in range(400):
            with Ink() as ink:
                QCoreApplication.processEvents()
            quiet = 0 if ink.total() else quiet + 1
            if quiet == 10:
                return
            time.sleep(0.005)

    def test_a_frame_costs_the_same_with_many_items(self):
        for name, make in CONTAINERS.items():
            with self.subTest(name):
                few = self.frame(make, 6)
                all_of_few = self.whole
                many = self.frame(make, 30)
                self.assertLessEqual(many, few)
                self.assertGreater(self.whole, all_of_few)      # the control: all of it costs more


    def test_what_lies_over_the_page_paints_the_part_too(self):
        part = QRegion(QRect(60, 60, 40, 7))
        cost = {}
        for n in (6, 24):
            for name, make in overlays(n).items():
                w = make()
                self.track(w.window())
                self.spin()
                with Ink() as ink:
                    partial.render(w, 1.0, part)
                with Ink() as whole:
                    partial.render(w, 1.0)
                cost[name, n] = ink.total(), whole.total()
        for name in overlays(1):
            with self.subTest(name):
                self.assertGreater(cost[name, 24][1], cost[name, 6][1])         # the control
                self.assertLessEqual(cost[name, 24][0], cost[name, 6][0])

    def test_a_calendar_paints_the_cells_in_the_part(self):
        c = self.track(Calendar(None, datetime(2026, 5, 14)))
        c.resize(c.sizeHint())
        with Ink() as ink:
            partial.render(c, 1.0, QRegion(QRect(60, 100, 40, 7)))
        with Ink() as whole:
            partial.render(c, 1.0)
        self.assertLess(ink.total(), whole.total() / 2)


class ExposedTest(partial.Base):
    def test_a_helper_outside_a_paint_event_paints_everything(self):
        shown = _box.exposed_now()
        self.assertTrue(shown.meets(QRect(0, 0, 1, 1)))
        self.assertTrue(shown.meets_text(0.0, 0.0, "x", 14.0, 400))
        self.assertFalse(shown.within(QRect(-9, -9, 99, 99)))

    def test_it_is_the_region_of_the_innermost_paint_event(self):
        seen = []

        class Inner(QWidget):
            @_painting.paints
            def paintEvent(self, event):  # noqa: N802
                seen.append(_box.exposed_now().region.boundingRect().getRect())

        class Outer(QWidget):
            @_painting.paints
            def paintEvent(self, event):  # noqa: N802
                inner.paintEvent(QPaintEvent(QRegion(1, 2, 3, 4)))
                seen.append(_box.exposed_now().region.boundingRect().getRect())
                raise ValueError

        inner, outer = self.track(Inner()), self.track(Outer())
        with self.assertRaises(ValueError):
            outer.paintEvent(QPaintEvent(QRegion(5, 6, 7, 8)))
        self.assertEqual(seen, [(1, 2, 3, 4), (5, 6, 7, 8)])
        self.assertIsNone(_painting.event_now())        # also after the exception

    def test_the_ink_of_a_text_is_inside_what_meets_text_says(self):
        for text in ("gjpqy\u00c5\u1ea4", LONG, HEBREW, "\u4e2d\u6587\u5b57"):
            for px, weight in ((10.5, 400), (14.0, 700), (28.0, 400)):
                img = QImage(1400, 200, QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(0)
                p = QPainter(img)
                p.setFont(_box.font(px, weight))
                _box.draw_text(p, QPointF(100.0, 100.0), text)
                p.end()
                ink = [(x, y) for y in range(200) for x in range(0, 1400) if img.pixel(x, y)]
                self.assertTrue(ink)
                left, right = min(x for x, _ in ink), max(x for x, _ in ink)
                top, bottom = min(y for _, y in ink), max(y for _, y in ink)
                for x, y in ((left, top), (right, bottom), (left, bottom), (right, top)):
                    with self.subTest(text=text, px=px, at=(x, y)):
                        self.assertTrue(_box.Exposed(QRegion(x, y, 1, 1)).meets_text(
                            100.0, 100.0, text, px, weight))


if __name__ == "__main__":
    unittest.main()
