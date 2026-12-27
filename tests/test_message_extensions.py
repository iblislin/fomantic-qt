# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.message: the options that Fomantic's message has no counterpart for (issue #37).

A content widget inside the box, rich text with links, and selectable text. The names are those
of ``Modal`` (``content``, ``text_format``, ``selectable``, ``open_links``, ``linkActivated``).
Each option has Fomantic's behaviour as its default: ``test_message.py`` and ``test_message_set.py``
keep testing that default.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from fomantic_qt import message
from fomantic_qt.message import Message
from fomantic_qt.testing import WorkCounter
from tests.qt_cleanup import QtCleanup

TEXT = "The recording could not be transcribed because the model is still loading."
RICH = "Open the <a href='https://example.org/help'>help page</a> for <b>more</b> details."


def buttons(*names):
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    for name in names:
        lay.addWidget(QPushButton(name))
    lay.addStretch(1)
    return row


def wrapping_label(text):
    label = QLabel(text)
    label.setWordWrap(True)
    return label


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        cls.app = qt_driver.app()

    def host(self, *messages, width=420, height=700):
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        for m in messages:
            lay.addWidget(m)
        lay.addStretch(1)
        self.track(host)
        host.resize(width, height)
        host.show()
        lay.activate()
        self.settle()
        return host

    def settle(self):
        """A change posts a layout request to the window, and that posts the next one: turn the
        event loop until it is quiet."""
        for _ in range(4):
            self.app.processEvents()

    def labels(self, m):
        return m.findChildren(QLabel)


class DefaultsTest(Base):
    def test_a_message_with_no_option_has_no_child_widget(self):
        m = Message("Header", TEXT, width=None)
        self.host(m)
        self.assertEqual(m.children() and m.findChildren(QWidget), [])
        self.assertIsNone(m.content())

    def test_an_unknown_text_format_is_an_error(self):
        with self.assertRaises(ValueError):
            Message("", TEXT, text_format="markdown")

    def test_the_option_names_are_those_of_the_modal(self):
        from fomantic_qt import modal
        import inspect
        modal_names = set(inspect.signature(modal.Modal).parameters)
        mine = set(inspect.signature(Message).parameters)
        for name in ("content", "text_format", "selectable", "open_links"):
            self.assertIn(name, mine)
            self.assertIn(name, modal_names)
        self.assertTrue(hasattr(Message, "linkActivated") and hasattr(modal.Modal, "linkActivated"))
        self.assertTrue(hasattr(Message, "set_content") and hasattr(modal.Modal, "set_content"))


class ShowTest(Base):
    def pages(self, m):
        stack = self.track(QStackedWidget())
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(m)
        lay.addStretch(1)
        stack.addWidget(page)
        stack.addWidget(QWidget())
        stack.resize(420, 500)
        stack.show()
        self.settle()
        return stack

    def test_an_unchanged_child_causes_no_extra_layout_request_on_return(self):
        def requests(**options):
            stack = self.pages(Message("", TEXT, width=None, **options))
            stack.setCurrentIndex(1)
            self.settle()
            with WorkCounter(self.app) as work:
                stack.setCurrentIndex(0)
                self.settle()
            return work.total("layouts")

        plain = requests()
        for options in (
            {"content": buttons("Retry")},
            {"text_format": "rich"},
            {"selectable": True},
        ):
            with self.subTest(option=next(iter(options))):
                self.assertEqual(requests(**options), plain)

    def test_a_child_that_changed_on_a_hidden_page_has_its_place_on_return(self):
        child = wrapping_label("Short")
        child.setFixedWidth(350)  # the new text changes only the height
        m = Message(width=None, content=child)
        stack = self.pages(m)

        def away(change):
            stack.setCurrentIndex(1)
            self.settle()
            change()
            stack.setCurrentIndex(0)
            self.settle()

        before = m.height()
        away(lambda: child.setText(TEXT * 3))
        self.assertGreater(m.height(), before)
        self.assertEqual(child.height(), round(m.part_rects()["widget"].height()))
        away(lambda: child.setFixedSize(150, 60))
        self.assertEqual(m.part_rects()["widget"].height(), 60)
        width = m.sizeHint().width()
        away(lambda: child.setFixedWidth(210))
        self.assertEqual(m.sizeHint().width(), width + 60)
        away(child.hide)
        self.assertNotIn("widget", m.part_rects())
        away(child.show)
        self.assertEqual(m.part_rects()["widget"].height(), 60)

    def test_a_child_can_grow_at_a_narrower_width_only(self):
        class Child(QWidget):
            narrow_height = 30

            def heightForWidth(self, width):
                return self.narrow_height if width < 250 else 30

        child = Child()
        child.setMinimumWidth(120)
        policy = child.sizePolicy()
        policy.setHeightForWidth(True)
        child.setSizePolicy(policy)
        m = Message(width=None, content=child)
        stack = self.pages(m)
        before = m.heightForWidth(210)
        stack.setCurrentIndex(1)
        self.settle()
        child.narrow_height = 105
        child.updateGeometry()
        stack.setCurrentIndex(0)
        self.settle()
        self.assertEqual(child.height(), 30)  # no change at this width
        self.assertGreater(m.sizeHint().height(), before)
        self.assertGreater(m.heightForWidth(210), before)
        stack.resize(228, 500)
        self.settle()
        self.assertEqual(child.height(), 105)
        self.assertEqual(m.height(), round(m.box_height()))


class ContentTest(Base):
    def test_the_widget_is_inside_the_box_under_the_text(self):
        row = buttons("Retry", "Cancel")
        m = Message("", TEXT, kind="warning", width=None, content=row)
        self.host(m)
        text = m.part_rects()["text"]
        box = m.part_rects()["widget"]
        self.assertIs(m.content(), row)
        self.assertIs(row.parentWidget(), m)
        self.assertEqual(row.geometry(), QRect(round(box.x()), round(box.y()), round(box.width()),
                                               round(box.height())))
        self.assertGreater(box.top(), text.bottom())                      # under the text
        self.assertLessEqual(row.geometry().bottom() + 1, m.height())      # inside the box
        self.assertEqual(round(box.left()), round(text.left()))            # same left edge
        self.assertTrue(row.isVisible())

    def test_the_gap_is_that_of_a_following_paragraph(self):
        m = Message("", TEXT, width=None, content=buttons("OK"))
        self.host(m)
        gap = m.part_rects()["widget"].top() - m.part_rects()["text"].bottom()
        self.assertEqual(gap, message.px(message.TOKENS["messageParagraphMargin"]))

    def test_the_message_grows_by_the_widget_and_its_gap(self):
        plain = Message("", TEXT, width=None)
        row = buttons("OK")
        with_row = Message("", TEXT, width=None, content=row)
        self.host(plain, with_row)
        gap = message.px(message.TOKENS["messageParagraphMargin"])
        self.assertEqual(with_row.height() - plain.height(),
                         round(row.sizeHint().height() + gap))

    def test_a_message_with_a_widget_and_no_text(self):
        m = Message("", "", width=None, content=buttons("Only"))
        self.host(m)
        self.assertNotIn("text", m.part_rects())
        pad = message.px(message.TOKENS["verticalPadding"])
        self.assertEqual(m.part_rects()["widget"].top(), pad)             # no gap above the first block

    def test_a_widget_after_a_header_takes_the_header_gap(self):
        m = Message("Header", "", width=None, content=buttons("OK"))
        self.host(m)
        gap = m.part_rects()["widget"].top() - m.part_rects()["header"].bottom()
        self.assertEqual(gap, message.px(message.TOKENS["headerParagraphDistance"]))

    def test_a_hidden_widget_takes_no_place_and_comes_back_when_shown(self):
        row = buttons("OK")
        m = Message("", TEXT, width=None, content=row)
        plain = Message("", TEXT, width=None)
        self.host(m, plain)
        shown_height = m.height()
        row.hide()
        self.settle()
        self.assertEqual(m.height(), plain.height())
        self.assertNotIn("widget", m.part_rects())
        row.show()
        self.settle()
        self.assertEqual(m.height(), shown_height)
        self.assertIn("widget", m.part_rects())

    def test_a_widget_changed_while_the_message_is_hidden_is_laid_out_when_it_shows(self):
        row = buttons("OK")
        m = Message("", TEXT, width=300.0, content=row)
        plain = Message("", TEXT, width=300.0)
        self.assertEqual(m.height(), round(m.layout().height))
        row.hide()                                  # the message is not shown: no request is posted
        host = self.host(m)
        self.assertEqual(m.height(), plain.height())
        self.assertFalse(m.isHidden())
        row.show()
        host.hide()
        row.hide()
        host.show()
        self.settle()
        self.assertEqual(m.height(), plain.height())
        self.assertNotIn("widget", m.part_rects())

    def test_a_widget_the_caller_hid_stays_hidden_when_it_is_given(self):
        row = buttons("OK")
        row.hide()
        m = Message("", TEXT, width=None, content=row)
        self.host(m)
        self.assertTrue(row.isHidden())
        self.assertNotIn("widget", m.part_rects())

    def test_the_message_follows_a_widget_whose_layout_changes(self):
        row = buttons("OK")
        m = Message("", TEXT, width=None, content=row)
        self.host(m)
        before = m.height()
        row.layout().addWidget(QPushButton("A new button"))     # same height: nothing changes
        self.settle()
        self.assertEqual(m.height(), before)
        tall = QWidget()
        tall.setFixedHeight(80)
        row.layout().addWidget(tall)
        self.settle()
        self.assertGreater(m.height(), before)

    def test_the_message_follows_a_widget_that_calls_update_geometry(self):
        """A content widget with no layout of its own tells its parent that its hint changed."""
        box = QWidget()
        box.setFixedHeight(30)
        m = Message("", TEXT, width=None, content=box)
        self.host(m)
        before = m.height()
        box.setFixedHeight(90)
        box.updateGeometry()
        self.settle()
        self.assertEqual(m.height(), before + 60)
        self.assertEqual(box.geometry().height(), 90)

    def test_the_height_of_a_wrapping_widget_follows_the_width(self):
        label = wrapping_label(TEXT * 2)
        m = Message("", "", width=None, content=label)
        host = self.host(m, width=500)
        wide = m.height()
        host.resize(200, 700)
        host.layout().activate()
        self.settle()
        self.assertGreater(m.height(), wide)
        self.assertEqual(label.geometry().width(), round(m.part_rects()["widget"].width()))

    def test_the_minimum_width_counts_the_widget(self):
        wide = QPushButton("A button that is wide")
        wide.setFixedWidth(260)
        m = Message("", "ok", width=None, content=wide)
        pad = 2 * message.px(message.TOKENS["horizontalPadding"])
        self.assertGreaterEqual(m.minimumSizeHint().width(), 260 + pad)
        self.assertGreaterEqual(m.sizeHint().width(), 260 + pad)

    def test_a_message_of_a_fixed_width_holds_the_widget(self):
        row = buttons("OK")
        m = Message("", TEXT, width=300.0, content=row)
        self.host(m)
        self.assertEqual(m.width(), 300)
        self.assertEqual(m.height(), round(m.layout().height))
        self.assertLessEqual(row.geometry().right(), 300)
        self.assertGreater(m.height(), Message("", TEXT, width=300.0).height())

    def test_set_content_replaces_and_removes_a_widget_without_deleting_it(self):
        first, second = buttons("one"), buttons("two")
        m = Message("", TEXT, width=None)
        self.host(m)
        bare = m.height()
        m.set_content(first)
        self.settle()
        self.assertGreater(m.height(), bare)
        m.set_content(second)
        self.settle()
        self.assertIsNone(first.parentWidget())
        self.assertFalse(first.isVisible())
        self.assertIs(m.content(), second)
        m.set_content(None)
        self.settle()
        self.assertEqual(m.height(), bare)
        self.assertIsNone(m.content())
        self.assertEqual(second.findChildren(QPushButton)[0].text(), "two")     # still alive
        first.deleteLater()
        second.deleteLater()

    def test_the_widget_works_after_the_message_is_laid_out_again(self):
        clicks = []
        button = QPushButton("Retry")
        button.clicked.connect(lambda: clicks.append(1))
        m = Message("", TEXT, width=None, content=button)
        host = self.host(m)
        host.resize(300, 700)
        self.settle()
        from PySide6.QtTest import QTest
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [1])

    def test_dismissing_the_message_hides_the_widget_when_the_fade_ends(self):
        row = buttons("OK")
        m = Message("", TEXT, width=None, content=row, closable=True)
        self.host(m)
        m.dismiss()
        for a in m.animations():
            a.setCurrentTime(a.duration())
        self.settle()
        self.assertEqual(m.phase(), "hidden")
        self.assertFalse(row.isVisible())

    def test_a_set_text_keeps_the_widget_in_place(self):
        row = buttons("OK")
        m = Message("", "short", width=None, content=row)
        self.host(m)
        m.set_text(TEXT * 3)
        self.settle()
        text, widget = m.part_rects()["text"], m.part_rects()["widget"]
        self.assertGreater(widget.top(), text.bottom())
        self.assertEqual(row.geometry().top(), round(widget.top()))


class RichTextTest(Base):
    def test_a_rich_text_is_drawn_by_a_label_with_a_link(self):
        m = Message("Header", RICH, kind="info", width=None, text_format="rich")
        self.host(m)
        [label] = self.labels(m)
        self.assertEqual(label.textFormat(), Qt.TextFormat.RichText)
        self.assertIn("href='https://example.org/help'", label.text())
        self.assertTrue(label.openExternalLinks())
        flags = label.textInteractionFlags()
        self.assertTrue(flags & Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.assertFalse(flags & Qt.TextInteractionFlag.TextSelectableByMouse)

    def test_the_label_sits_on_the_text_block(self):
        m = Message("Header", RICH, width=None, text_format="rich")
        self.host(m)
        [label] = self.labels(m)
        block = m.part_rects()["text"]
        self.assertEqual(label.geometry(), QRect(round(block.x()), round(block.y()),
                                                 round(block.width()), round(block.height())))
        self.assertTrue(label.isVisible())

    def test_open_links_false_emits_link_activated_and_opens_nothing(self):
        m = Message("", RICH, width=None, text_format="rich", open_links=False)
        self.host(m)
        seen = []
        m.linkActivated.connect(seen.append)
        [label] = self.labels(m)
        self.assertFalse(label.openExternalLinks())
        label.linkActivated.emit("https://example.org/help")
        self.assertEqual(seen, ["https://example.org/help"])

    def test_a_link_has_the_link_colour(self):
        m = Message("", RICH, width=None, text_format="rich")
        self.host(m)
        [label] = self.labels(m)
        self.assertIn(message.EXTRA_TOKENS["linkColor"], label.text())
        self.assertEqual(label.palette().color(label.palette().ColorRole.Link).name(),
                         message.EXTRA_TOKENS["linkColor"])

    def test_the_tags_do_not_count_in_the_width(self):
        plain = Message("", "Open the help page for more details.", width=None)
        rich = Message("", "Open the <a href='https://example.org/some/long/address'>help page</a> "
                           "for <b>more</b> details.", width=None, text_format="rich")
        selectable = Message("", "Open the help page for more details.", width=None, selectable=True)
        self.assertEqual(rich.sizeHint().width(), plain.sizeHint().width())
        self.assertEqual(rich.minimumSizeHint().width(), selectable.minimumSizeHint().width())

    def test_a_rich_text_of_one_line_is_as_tall_as_the_painted_one(self):
        painted = Message("Header", "Saved.", width=None)
        rich = Message("Header", "Saved.", width=None, text_format="rich")
        self.host(painted, rich)
        self.assertEqual(rich.height(), painted.height())
        self.assertEqual(rich.part_rects()["text"].height(), painted.part_rects()["text"].height())

    def test_the_text_wraps_to_the_width_and_the_height_follows(self):
        m = Message("", TEXT + " " + TEXT, width=None, text_format="rich")
        host = self.host(m, width=600)
        wide = m.height()
        host.resize(260, 700)
        host.layout().activate()
        self.settle()
        self.assertGreater(m.height(), wide)
        [label] = self.labels(m)
        self.assertLessEqual(label.geometry().bottom() + 1, m.height())

    def test_set_text_and_set_header_change_a_message_that_shows(self):
        m = Message("One", RICH, width=None, text_format="rich")
        self.host(m)
        [label] = self.labels(m)
        before = m.height()
        m.set_text("A <b>different</b> text " + TEXT)
        self.settle()
        self.assertIn("different", label.text())
        self.assertGreater(m.height(), before)
        m.set_header("")
        self.settle()
        self.assertNotIn("header", m.part_rects())
        self.assertEqual(label.geometry().top(), round(m.part_rects()["text"].top()))
        m.set_text("")
        self.settle()
        self.assertFalse(label.isVisible())
        self.assertNotIn("text", m.part_rects())

    def test_the_text_colour_follows_the_type(self):
        m = Message("", RICH, kind="warning", width=None, text_format="rich")
        [label] = self.labels(m)
        warning = label.palette().color(label.foregroundRole()).name()
        m.set_kind("positive")
        positive = label.palette().color(label.foregroundRole()).name()
        self.assertNotEqual(warning, positive)
        self.assertEqual(positive, m._label_colour("positive").name())

    def test_a_rich_label_and_a_widget_together(self):
        row = buttons("OK")
        m = Message("Header", RICH, width=None, text_format="rich", content=row)
        self.host(m)
        [label] = self.labels(m)
        self.assertGreater(row.geometry().top(), label.geometry().bottom())
        self.assertLessEqual(row.geometry().bottom() + 1, m.height())


class LongWordTest(Base):
    PATH = "/home/someone/.local/share/application/secrets/keys/very-long-file-name-without-a-space.json"

    def test_a_label_breaks_a_word_that_is_wider_than_its_line(self):
        for options in (dict(selectable=True), dict(text_format="rich")):
            with self.subTest(**options):
                m = Message("", "The key is kept in " + self.PATH, width=None, **options)
                word = message.text_width(self.PATH, message.px(message.TOKENS["medium"]), 400)
                self.assertLess(m.minimumSizeHint().width(), word / 3)      # not the word's width
                host = self.host(m, width=300)
                self.assertEqual(m.width(), 300 - 2 * host.layout().contentsMargins().left())
                [label] = self.labels(m)
                self.assertLessEqual(label.geometry().right() + 1, m.width())
                self.assertGreater(m.part_rects()["text"].height(), 2 * 20)    # it wraps

    def test_a_quote_is_not_escaped_in_a_plain_selectable_text(self):
        m = Message("", "Sav Bell's \"zh\" & co", width=None, selectable=True)
        [label] = self.labels(m)
        self.assertIn("Sav Bell's \"zh\" &amp; co", label.text())


class SelectableTest(Base):
    def test_a_selectable_text_is_drawn_by_a_label_the_user_can_select(self):
        m = Message("Error", "Connection reset <by> peer\nsecond line", kind="negative", width=None,
                    selectable=True)
        self.host(m)
        [label] = self.labels(m)
        flags = label.textInteractionFlags()
        self.assertTrue(flags & Qt.TextInteractionFlag.TextSelectableByMouse)
        self.assertFalse(flags & Qt.TextInteractionFlag.LinksAccessibleByMouse)

    def test_a_plain_selectable_text_is_not_read_as_html_and_keeps_its_lines(self):
        m = Message("", "a <b>not bold</b> text\nsecond line", width=None, selectable=True)
        self.host(m)
        [label] = self.labels(m)
        self.assertIn("&lt;b&gt;not bold&lt;/b&gt;", label.text())
        self.assertIn("<br>", label.text())
        self.assertEqual(m.part_rects()["text"].height() // 20, 2)          # two lines of 20 px

    def test_selecting_does_not_need_a_rich_text(self):
        m = Message("", TEXT, width=None, selectable=True)
        self.host(m)
        [label] = self.labels(m)
        self.assertFalse(m._rich)
        self.assertTrue(label.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse)

    def test_the_default_text_is_painted_and_cannot_be_selected(self):
        m = Message("", TEXT, width=None)
        self.host(m)
        self.assertEqual(self.labels(m), [])


if __name__ == "__main__":
    unittest.main()
