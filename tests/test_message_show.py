# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A page with a message that comes back is laid out again only when something in it changed (#108)."""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from fomantic_qt.button import Button
from fomantic_qt.header import Header
from fomantic_qt.message import Message
from fomantic_qt.progress import Progress
from tests.qt_cleanup import QtCleanup

TEXT = "A longer text that needs more than one line in a page that is not very wide, as many texts do."


def row(*names: str) -> QWidget:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    for name in names:
        lay.addWidget(QPushButton(name))
    return box


KINDS = {
    "plain": lambda width: Message("Header", TEXT, width=width),
    "content": lambda width: Message("Header", TEXT, width=width, content=row("OK")),
    "wrapping content": lambda width: Message("Header", "", width=width, content=wrapping()),
    "rich": lambda width: Message("Header", f"<b>{TEXT}</b>", width=width, text_format="rich"),
    "selectable": lambda width: Message("Header", TEXT, width=width, selectable=True),
}


def wrapping() -> QLabel:
    label = QLabel(TEXT)
    label.setWordWrap(True)
    return label


class Requests(QObject):
    seen = 0

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        self.seen += obj.isWidgetType() and event.type() == QEvent.Type.LayoutRequest
        return False


class ShowTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    @staticmethod
    def events() -> None:
        for _ in range(5):
            QApplication.processEvents()

    def pages(self, widget: QWidget) -> QStackedWidget:
        """A stack with ``widget`` between two others on the first page, and nothing on the second, shown."""
        stack, page = self.track(QStackedWidget()), QWidget()
        column = QVBoxLayout(page)
        column.addWidget(Header("Above", width=None))
        column.addWidget(widget)
        column.addStretch(1)
        stack.addWidget(page)
        stack.addWidget(QWidget())
        stack.resize(360, 500)
        stack.show()
        self.events()
        return stack

    def back(self, widget: QWidget, times: int = 3) -> list[int]:
        """The LayoutRequest events of each time that the page comes back."""
        stack, seen = self.pages(widget), []
        for _ in range(times):
            stack.setCurrentIndex(1)
            self.events()
            count = Requests()
            QApplication.instance().installEventFilter(count)
            stack.setCurrentIndex(0)
            self.events()
            QApplication.instance().removeEventFilter(count)
            seen.append(count.seen)
        return seen

    def test_a_page_that_comes_back_is_not_laid_out_for_its_message(self):
        for width in (None, 300.0):
            none = self.back(KINDS["plain"](width))
            for name, make in KINDS.items():
                with self.subTest(name, width=width):
                    self.assertEqual(self.back(make(width)), none)

    def test_nor_for_a_button_or_a_bar(self):
        """(their ``showEvent`` starts a spinner or a clock)"""
        none = self.back(QWidget())
        for made in (Button("Text", icon="search"), Progress(40, "Label", width=None, active=True)):
            with self.subTest(type(made).__name__):
                self.assertEqual(self.back(made), none)

    def test_a_child_that_changes_on_a_hidden_page_has_its_place_when_that_comes(self):
        def more(w):
            w.layout().addWidget(QPushButton("Another"))

        def taller(w):
            w.setFixedHeight(90)

        def gone(w):
            w.hide()

        def longer(w):
            w.setText(TEXT * 3)

        def narrower(w):
            w.setFixedWidth(120)

        for width in (None, 300.0):
            for change, make in ((more, lambda: row("OK")), (taller, lambda: row("OK")), (gone, lambda: row("OK")),
                                 (longer, wrapping), (narrower, wrapping), (taller, wrapping)):
                with self.subTest(change.__name__, width=width, child=make.__name__):
                    message, twin = (Message("Header", TEXT, width=width, content=make()) for _ in range(2))
                    change(twin.content())
                    self.pages(twin)            # (what it is when the child was so from the start)
                    stack = self.pages(message)
                    before = message.sizeHint(), message.height()
                    stack.setCurrentIndex(1)
                    self.events()
                    change(message.content())
                    self.events()
                    stack.setCurrentIndex(0)
                    self.events()
                    self.assertEqual(message.geometry(), twin.geometry())
                    self.assertEqual(message.content().geometry() if change is not gone else None,
                                     twin.content().geometry() if change is not gone else None)
                    self.assertEqual(message.sizeHint(), twin.sizeHint())
                    if change is not narrower:      # (the message has its size from the text)
                        self.assertNotEqual((message.sizeHint(), message.height()), before)

    def test_a_child_that_was_hidden_comes_back(self):
        message = Message("Header", TEXT, width=None, content=row("OK"))
        stack = self.pages(message)
        with_child = message.height()
        for visible in (False, True):
            stack.setCurrentIndex(1)
            message.content().setVisible(visible)
            self.events()
            stack.setCurrentIndex(0)
            self.events()
            self.assertEqual(message.height() == with_child, visible)
            self.assertEqual("widget" in message.part_rects(), visible)

    def test_a_new_text_on_a_hidden_page(self):
        for name in ("rich", "selectable"):
            with self.subTest(name):
                message = KINDS[name](None)
                stack = self.pages(message)
                before = message.height()
                stack.setCurrentIndex(1)
                self.events()
                message.set_text(TEXT * 3)
                self.events()
                stack.setCurrentIndex(0)
                self.events()
                self.assertGreater(message.height(), before)


if __name__ == "__main__":
    import unittest
    unittest.main()
