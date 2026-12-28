# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``left floated content`` and ``right floated content`` in a list item (#109).

The numbers were measured in the pinned reference (Chromium with reset, site, list and icon.css) with a box
of 92 x 36 px as the floated content, in lists of 368 and 200 px."""

import gc
import unittest

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from fomantic_qt.button import Button
from fomantic_qt.list import ItemSpec, List
from fomantic_qt.progress import Progress
from tests.qt_cleanup import QtCleanup
from tests.test_detached_parts import in_layout, measure_arrival

LONG = "A longer text that has to go on more than one line beside the button when there is little room"
TEXT = {"text": "A text"}
ICON = {"icon": "search", "header": "Header", "description": "A description"}
ICON_LONG = {**ICON, "description": LONG}


def box(width: int = 92, height: int = 36) -> QWidget:
    w = QWidget()
    w.setFixedSize(width, height)
    return w


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, width, variant="plain", side="right", child=None, **item) -> List:
        w = self.track(List([ItemSpec(**item, **{f"{side}_floated": child or box()}), "next"], variant, width=width))
        w.resize(w.sizeHint())
        return w

    @staticmethod
    def events() -> None:
        for _ in range(5):
            QApplication.processEvents()


class LayoutTest(Base):
    def test_the_height_of_the_item_and_the_lines(self):
        """variant, width, item -> (the height of the item, the y of each line, the place of the float)"""
        for variant, width, item, height, lines, at in (
                ("plain", 368, {"text": "A text"}, 39, [0], (276, 0)),
                ("plain", 368, {"text": LONG}, 51, [0, 16, 32], (276, 0)),
                ("plain", 200, {"text": LONG}, 83, [0, 16, 32, 48, 64], (108, 0)),
                ("divided", 200, {"text": LONG}, 83, [0, 16, 32, 48, 64], (108, 0)),
                ("relaxed", 368, {"text": "A text"}, 42, [0], (276, 0)),
                ("selection", 368, {"text": "A text"}, 50, [0], (269, 7)),
                ("selection", 200, {"text": LONG}, 110, [0, 16, 32, 48, 64, 80], (101, 7)),
                ("bulleted", 200, {"text": LONG}, 99, [0, 16, 32, 48, 64, 80], (90.5, 0))):
            with self.subTest(variant, width=width, text=item["text"][:8]):
                it = self.make(width, variant, **item).layout_now().items[0]
                self.assertEqual((it.rect.height(), [y for _, y in it.places], (it.right.x(), it.right.y())),
                                 (height, lines, at))

    def test_the_text_goes_round_a_widget_at_the_left(self):
        it = self.make(200, side="left", text=LONG).layout_now().items[0]
        self.assertEqual(it.left, QRectF(0, 0, 92, 36))
        self.assertEqual(it.places, [(106.0, 0.0), (106.0, 16.0), (106.0, 32.0), (0.0, 48.0), (0.0, 64.0)])
        self.assertEqual(" ".join(it.lines), LONG)

    def test_an_icon_and_its_content_stay_beside_it_or_go_under_it(self):
        for width, side, item, height, icon, lines in (
                (368, "right", ICON, 39, (0, 0), 2), (368, "left", ICON, 39, (106, 0), 2),
                (368, "right", ICON_LONG, 67, (0, 0), 4), (200, "right", ICON, 71, (0, 36), 2),
                (200, "left", ICON, 71, (0, 36), 2), (200, "right", ICON_LONG, 195, (0, 0), 12)):
            with self.subTest(width=width, side=side, description=item["description"][:8]):
                it = self.make(width, side=side, **item).layout_now().items[0]
                self.assertEqual((it.rect.height(), (it.icon.x(), it.icon.y()),
                                  len(it.header_lines) + len(it.description_lines)), (height, icon, lines))
                self.assertEqual(it.icon.height(), it.content.height())

    def test_one_at_each_end(self):
        w = self.track(List([ItemSpec(LONG, left_floated=box(40, 20), right_floated=box(60, 36))], width=300))
        it = w.layout_now().items[0]
        self.assertEqual((it.left.getRect(), it.right.getRect()), ((0, 0, 40, 20), (240, 0, 60, 36)))
        self.assertEqual([x for x, _ in it.places][:3], [54.0, 54.0, 0.0])      # (the third is under the left one)

    def test_a_word_that_has_no_room_goes_down(self):
        it = self.make(110, text="Incomprehensibilities").layout_now().items[0]
        self.assertEqual((it.places, it.rect.height()), ([(0.0, 36.0)], 36 + 16 + 3))

    def test_the_widths_for_a_layout(self):
        plain, floated = (self.track(List([ItemSpec("A text", right_floated=w)], width=None)) for w in (None, box()))
        self.assertEqual(floated.preferred_width(), plain.preferred_width() + 92 + 14)
        self.assertEqual(floated.minimum_width(), 92 + 14)
        self.assertEqual(floated.heightForWidth(400), 36)

    def test_an_item_without_one_did_not_change(self):
        for item in (TEXT, ICON):
            it = self.track(List([ItemSpec(**item)], width=200)).layout_now().items[0]
            self.assertEqual((it.left, it.right, it.rect.height()), (None, None, 16 if item is TEXT else 32))


class WidgetTest(Base):
    def test_the_widget_is_in_its_place_and_works(self):
        button = Button("Browse")
        clicks = []
        button.clicked.connect(lambda: clicks.append(1))
        w = self.shown(List([ItemSpec("A text", right_floated=button), "next"], "bulleted", width=None))
        w.resize(300, w.heightForWidth(300))
        self.events()
        self.assertIs(button.parentWidget(), w)
        self.assertEqual(button.geometry(), QRect(QPoint(300 - button.sizeHint().width(), 0), button.sizeHint()))
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [1])

    def test_the_list_follows_a_widget_that_changes(self):
        button = Button("Go")
        page = QWidget()
        column = QVBoxLayout(page)
        w = List([ItemSpec(LONG, right_floated=button), "next"], width=None)
        column.addWidget(w)
        column.addStretch(1)
        page.resize(240, 300)
        self.shown(page)
        self.events()

        def right():
            return button.geometry().right() + 1, button.width()
        self.assertEqual(right(), (w.width(), button.sizeHint().width()))
        for visible in (True, False):           # (a list on a hidden page posts no request)
            page.setVisible(visible)
            button.setText("Browse the folders" if visible else "Go on")
            page.show()
            self.events()
            self.assertEqual(right(), (w.width(), button.sizeHint().width()))
            self.assertEqual(w.height(), w.heightForWidth(w.width()))
        tall = w.height()
        button.hide()
        self.events()
        self.assertLess(w.height(), tall)
        self.assertIsNone(w.layout_now().items[0].right)

    def test_a_widget_that_goes_leaves_its_place(self):
        def delete(child):
            child.deleteLater()

        def away(child):
            child.hide()
            child.setParent(None)
        for go in (delete, away):
            with self.subTest(go.__name__):
                child = box()
                w = self.shown(List([ItemSpec("A text", right_floated=child)], width=None))
                w.resize(300, 100)
                self.events()
                self.assertEqual(w.heightForWidth(300), 36)
                go(child)
                QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                w.repaint()
                self.events()
                self.assertEqual(w.heightForWidth(300), 16)
                del child
                gc.collect()
                w.repaint()

    def test_a_hidden_widget_stays_hidden(self):
        child = box()
        child.hide()
        w = self.shown(List([ItemSpec("A text", right_floated=child)]))
        self.assertTrue(child.isHidden())
        self.assertEqual(w.sizeHint().height(), 16)

    def test_the_widget_is_never_a_window(self):
        def scene(part):
            window, column = in_layout()
            return window, lambda: column.addWidget(List([ItemSpec("A text", right_floated=part)])), None
        self.assertEqual(measure_arrival(self, scene), (0, 0))

    def test_the_item_is_hovered_when_the_pointer_comes_in_over_the_widget(self):
        w = self.shown(List([ItemSpec("A text", right_floated=box()), "next"], "selection", width=300))
        w.resize(w.sizeHint())
        self.events()
        QTest.mouseMove(w.windowHandle(), QPoint(250, 20))
        self.events()
        self.assertEqual(w.state(), "hover-1")

    def test_a_page_that_comes_back_is_not_laid_out_again(self):
        class Requests(QObject):
            seen = 0

            def eventFilter(self, obj, event) -> bool:  # noqa: N802
                self.seen += obj.isWidgetType() and event.type() == QEvent.Type.LayoutRequest
                return False
        counts = []
        for child in (None, box()):
            page = QWidget()
            QVBoxLayout(page).addWidget(List([ItemSpec("A text", right_floated=child)], width=None))
            self.shown(page)
            self.events()
            page.hide()
            self.events()
            count = Requests()
            QApplication.instance().installEventFilter(count)
            page.show()
            self.events()
            QApplication.instance().removeEventFilter(count)
            counts.append(count.seen)
        self.assertEqual(counts[0], counts[1])

    def test_a_bar_in_an_item_paints_one_item(self):
        """(see .claude/rules/repaint-cost.md)"""
        from fomantic_qt import list as lst
        bar = Progress(40, width=100, active=True)
        w = self.shown(List([ItemSpec("A text", right_floated=bar), *["next"] * 30], width=300))
        w.resize(w.sizeHint())
        self.events()
        drawn = []
        real = lst.draw_text

        def draw_text(p, at, text):
            drawn.append(text)
            real(p, at, text)
        lst.draw_text = draw_text
        self.addCleanup(setattr, lst, "draw_text", real)
        bar.repaint()
        self.events()
        self.assertLessEqual(len(drawn), 2)


if __name__ == "__main__":
    unittest.main()
