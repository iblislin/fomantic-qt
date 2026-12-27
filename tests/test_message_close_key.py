# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Message(closable=True, focusable_close=True)``: the close icon with the keyboard and for a screen reader (#103).

The default is Fomantic's `i.close.icon`, which no key reaches (deviation `message-focusable-close`)."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QAccessible, QAccessibleActionInterface, QImage, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QVBoxLayout, QWidget

from fomantic_qt import message
from fomantic_qt.message import Message
from harness import qt_driver
from tests.qt_cleanup import QtCleanup


def tab(back: bool = False) -> None:
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Backtab if back else Qt.Key.Key_Tab)


def picture(w, ratio: float = 1.0) -> QImage:
    img = QImage(w.size() * ratio, QImage.Format.Format_RGB32)
    img.setDevicePixelRatio(ratio)
    img.fill(Qt.GlobalColor.white)
    w.render(img, QPoint(0, 0))
    return img


class CloseKeyTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def page(self, content: QWidget | None = None, after: bool = True, **kw):
        """(a field, the message, the field after it or None) in a window that has the focus."""
        host = self.track(QWidget())
        lay = QVBoxLayout(host)
        before, end = QLineEdit(), QLineEdit() if after else None
        m = Message("Header", "Text", closable=True, content=content, **{"focusable_close": True, **kw})
        for w in (before, m, end):
            if w is not None:
                lay.addWidget(w)
        host.resize(500, 300)
        host.show()
        host.activateWindow()
        QApplication.processEvents()
        before.setFocus()
        return before, m, end

    @staticmethod
    def finish(m: Message) -> None:
        m._fade.setCurrentTime(m._fade.duration())
        QApplication.processEvents()

    def ring(self, m: Message, ratio: float = 1.0) -> list[tuple[int, int]]:
        img, blue = picture(m, ratio), message.colour(message.EXTRA_TOKENS["focusRingColor"]).rgb()
        return [(x, y) for x in range(img.width()) for y in range(img.height()) if img.pixel(x, y) == blue]

    def test_the_default_has_no_tab_stop_and_no_object(self):
        before, m, after = self.page(focusable_close=False)
        self.assertEqual(m.findChildren(QWidget), [])
        self.assertEqual(QAccessible.queryAccessibleInterface(m).childCount(), 0)
        tab()
        self.assertTrue(after.hasFocus())

    def test_without_the_focus_the_picture_is_that_of_the_default(self):
        for ratio in (1.0, 1.5, 2.0):
            shots = [picture(self.page(focusable_close=on)[1], ratio) for on in (False, True)]
            self.assertEqual(shots[0], shots[1])

    def test_the_option_needs_a_close_icon(self):
        with self.assertRaises(ValueError):
            Message("Header", focusable_close=True)

    def test_tab_goes_to_the_close_icon_and_on(self):
        before, m, after = self.page()
        tab()
        self.assertTrue(m.close_focused())
        self.assertFalse(before.hasFocus())
        tab()
        self.assertTrue(after.hasFocus())
        self.assertFalse(m.close_focused())
        tab(back=True)
        self.assertTrue(m.close_focused())
        tab(back=True)
        self.assertTrue(before.hasFocus())

    def test_the_close_icon_comes_before_the_content_as_in_the_markup(self):
        inside = QPushButton("Inside")
        before, m, after = self.page(content=inside)
        tab()
        self.assertTrue(m.close_focused())
        tab()
        self.assertTrue(inside.hasFocus())

    def test_enter_and_space_do_what_a_click_does(self):
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, None):
            with self.subTest(key=key):
                before, m, after = self.page()
                said = []
                m.closeClicked.connect(lambda said=said, m=m: said.append(("close", m.phase())))
                m.clicked.connect(lambda said=said: said.append("clicked"))
                m.closed.connect(lambda said=said: said.append("closed"))
                if key is None:
                    QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=m.layout().close.center().toPoint())
                else:
                    tab()
                    QTest.keyClick(QApplication.focusWidget(), key)
                self.assertEqual(said, [("close", "out"), "clicked"])       # at once, not after 300 ms
                self.finish(m)
                self.assertEqual((said[2:], m.phase()), (["closed"], "hidden"))

    def test_a_key_during_the_fade_does_nothing(self):
        """(a second click fades it in again: that is Fomantic's transition('fade'), not for our keyboard)"""
        def screen_reader(b):
            QAccessible.queryAccessibleInterface(b).actionInterface().doAction(
                QAccessibleActionInterface.pressAction())
            QTest.qWait(200)                            # (Qt lets the button up after 100 ms)

        press = {"Enter": lambda b: QTest.keyClick(b, Qt.Key.Key_Return),
                 "Space": lambda b: QTest.keyClick(b, Qt.Key.Key_Space), "screen reader": screen_reader}
        for name, again in press.items():
            with self.subTest(name):
                before, m, after = self.page()
                said = []
                m.closeClicked.connect(lambda said=said, m=m: (said.append("close"), m._fade.pause()))
                m.clicked.connect(lambda said=said: said.append("clicked"))
                tab()
                button = QApplication.focusWidget()
                again(button)
                self.assertEqual((said, m.phase()), (["close", "clicked"], "out"))
                again(button)
                self.finish(m)
                self.assertEqual((said, m.phase()), (["close", "clicked"], "hidden"))
                m.dismiss()                             # the program fades it in: nor then
                m._fade.pause()
                again(button)
                self.finish(m)
                self.assertEqual((said, m.phase()), (["close", "clicked"], "visible"))

    def test_a_double_click_brings_it_back_as_in_fomantic_and_closes_once(self):
        for option in (False, True):
            with self.subTest(focusable_close=option):
                before, m, after = self.page(focusable_close=option)
                said, at = [], m.layout().close.center().toPoint()
                m.closeClicked.connect(lambda said=said: said.append("close"))
                m.clicked.connect(lambda said=said: said.append("clicked"))
                for _ in range(2):
                    QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=at)
                self.assertEqual(said, ["close", "clicked", "clicked"])
                self.finish(m)                          # out, and the queued fade in begins
                self.assertEqual(m.phase(), "in")
                self.finish(m)
                self.assertEqual(m.phase(), "visible")

    def test_another_key_and_a_held_key_do_nothing_more(self):
        before, m, after = self.page()
        tab()
        button, said = QApplication.focusWidget(), []
        m.closeClicked.connect(lambda: said.append(1))
        for key in (Qt.Key.Key_A, Qt.Key.Key_Escape, Qt.Key.Key_Down):
            QTest.keyClick(button, key)
            self.assertTrue(m.close_focused())
        self.assertEqual((said, m.phase()), ([], "visible"))
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Space):       # (a repeat would bring it back)
            QApplication.sendEvent(button, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier,
                                                     "", True))
        self.assertEqual((said, m.phase()), ([], "visible"))

    def test_the_signal_is_there_without_the_option(self):
        before, m, after = self.page(focusable_close=False)
        said = []
        m.closeClicked.connect(lambda: said.append(1))
        QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
        m.dismiss()
        self.assertEqual(said, [])          # only the close icon, not each click and not the program

    def test_a_program_may_hide_the_message_in_the_signal(self):
        before, m, after = self.page()
        m.closeClicked.connect(m.hide_now)
        tab()
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Return)
        self.assertEqual((m.phase(), m.isHidden()), ("hidden", True))

    def test_the_focus_goes_to_the_next_tab_stop_after_the_message(self):
        for content in (None, "button"):
            with self.subTest(content=content):
                before, m, after = self.page(content=QPushButton("Inside") if content else None)
                tab()
                QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Return)
                self.assertTrue(m.close_focused())      # it stays until the message has gone
                self.finish(m)
                self.assertIs(QApplication.focusWidget(), after)

    def test_the_last_message_gives_the_focus_to_the_first_tab_stop(self):
        before, m, _ = self.page(after=False, content=QPushButton("Inside"))
        tab()
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Return)
        self.finish(m)
        self.assertIs(QApplication.focusWidget(), before)

    def test_the_focus_of_somebody_else_stays(self):
        before, m, after = self.page()
        m.dismiss()
        self.finish(m)
        self.assertIs(QApplication.focusWidget(), before)

    def test_a_click_does_not_take_the_focus(self):
        before, m, after = self.page()
        QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=m.layout().close.center().toPoint())
        self.assertTrue(before.hasFocus())

    def test_the_hover_is_that_of_the_icon(self):
        before, m, after = self.page()
        QTest.mouseMove(m.window(), m.mapTo(m.window(), m.layout().close.center().toPoint()))
        self.assertTrue(m.close_hovered())

    def test_a_ring_marks_the_icon_that_has_the_focus(self):
        for size in ("mini", "medium", "massive"):
            for ratio in (1.0, 2.0):
                with self.subTest(size=size, ratio=ratio):
                    before, m, after = self.page(size=size)
                    self.assertEqual(self.ring(m, ratio), [])
                    tab()
                    hits, c = self.ring(m, ratio), m.layout().close
                    self.assertGreater(len(hits), 20)
                    xs, ys = [x / ratio for x, _ in hits], [y / ratio for _, y in hits]
                    # round the icon, not over it, and inside the message
                    self.assertTrue(0 < min(xs) < c.left() + 1 and c.right() - 1 < max(xs) < m.width() - 1)
                    self.assertTrue(0 < min(ys) < c.top() + 1 and c.bottom() - 1 < max(ys) < m.height() - 1)
                    after.setFocus()
                    self.assertEqual(self.ring(m, ratio), [])

    def test_a_screen_reader_finds_a_button_with_a_name(self):
        before, m, after = self.page()
        (button,) = [QAccessible.queryAccessibleInterface(m).child(i) for i in
                     range(QAccessible.queryAccessibleInterface(m).childCount())]
        self.assertEqual(button.role(), QAccessible.Role.PushButton)
        self.assertEqual(button.text(QAccessible.Text.Name), "Close")
        self.assertTrue(button.state().focusable)
        c = m.layout().close
        self.assertTrue(button.rect().contains(m.mapToGlobal(c.center().toPoint())))
        m.set_close_name("關閉")
        self.assertEqual(button.text(QAccessible.Text.Name), "關閉")
        _, other, _ = self.page(close_name="Dismiss")
        self.assertEqual(QAccessible.queryAccessibleInterface(other).child(0).text(QAccessible.Text.Name),
                         "Dismiss")

    def test_the_button_follows_the_icon(self):
        before, m, after = self.page(width=None)
        m.window().resize(700, 300)
        QApplication.processEvents()
        tab()
        c = m.layout().close
        self.assertTrue(QApplication.focusWidget().geometry().contains(c.center().toPoint()))
        m.set_text("Another text " * 30)
        c = m.layout().close
        self.assertTrue(QApplication.focusWidget().geometry().contains(c.center().toPoint()))


if __name__ == "__main__":
    unittest.main()
