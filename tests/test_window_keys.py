# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The keys while a modal or a flyout is open, also when no widget has the focus (#92).

Each key goes to the window (``QTest.keyClick(window.windowHandle(), ...)``), and Qt selects the widget. A
key that a test sends to the modal itself does not show the fault."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

from fomantic_qt.dropdown import Dropdown
from fomantic_qt.flyout import FlyoutContext
from fomantic_qt.modal import Modal
from tests.qt_cleanup import QtCleanup

Key = Qt.Key
BUTTONS = (("Cancel", "basic", "cancel"), ("OK", "primary", "ok"))


class Window(QWidget):
    """An application window that acts on the keys it gets."""

    def __init__(self):
        super().__init__()
        self.keys = []

    def keyPressEvent(self, event):
        self.keys.append(event.key())

    def keyReleaseEvent(self, event):
        self.keys.append(-event.key())


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def window(self) -> Window:
        w = Window()
        w.resize(1000, 500)
        w.edit = QLineEdit(w)
        w.edit.setGeometry(0, 0, 100, 30)
        self.shown(w)
        w.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(w))
        w.edit.setFocus()
        return w

    def key(self, window, *keys, modifier=Qt.KeyboardModifier.NoModifier):
        for k in keys:
            QTest.keyClick(window.windowHandle(), k, modifier)

    @staticmethod
    def finish(overlay):
        for a in overlay.animations():
            a.setCurrentTime(a.duration())
            a.stop()
        QApplication.processEvents()

    def modal(self, parent, **kw) -> Modal:
        m = Modal(parent, "A title", "a text", kw.pop("buttons", BUTTONS), **kw)
        m.show_modal()
        self.finish(m)
        self.assertEqual(m.phase(), "shown")
        return m

    def click_title(self, m):
        at = m.box_geometry().topLeft().toPoint() + QPoint(30, 30)
        window = m.window()
        QTest.mouseClick(window.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         m.mapTo(window, at))
        self.assertIsNone(QApplication.focusWidget())


class ModalTest(Base):
    def test_escape_closes_it_after_a_click_on_the_title(self):
        w = self.window()
        m = self.modal(w)
        self.click_title(m)
        self.key(w, Key.Key_Escape)
        self.assertEqual((m.phase(), w.keys), ("out", []))

    def test_escape_closes_a_modal_with_closable_off_too(self):
        w = self.window()
        m = self.modal(w, closable=False)
        self.click_title(m)
        self.key(w, Key.Key_Escape)
        self.assertEqual((m.phase(), w.keys), ("out", []))

    def test_the_window_gets_no_key_until_the_modal_is_gone(self):
        w = self.window()
        m = Modal(w, "A title", "a text", BUTTONS)
        keys = Key.Key_Return, Key.Key_A, Key.Key_F5
        w.edit.clearFocus()
        m.show_modal()
        self.key(w, Key.Key_Escape, *keys)
        self.assertEqual((m.phase(), w.keys), ("in", []))
        self.finish(m)
        self.key(w, *keys)                              # from the button that has the focus
        self.assertEqual((m.phase(), w.keys), ("shown", []))
        self.click_title(m)
        self.key(w, *keys)
        self.assertEqual((m.phase(), w.keys), ("shown", []))
        m.hide_modal()
        self.key(w, Key.Key_Escape, *keys)
        self.assertEqual((m.phase(), w.keys), ("out", []))
        self.finish(m)
        w.setFocus()
        self.key(w, Key.Key_F5)
        self.assertEqual((m.phase(), w.keys), ("hidden", [Key.Key_F5, -Key.Key_F5]))

    def test_a_page_between_the_modal_and_the_window_gets_no_key(self):
        w = self.window()
        page = Window()
        page.setParent(w)
        page.setGeometry(0, 40, 1000, 460)
        page.show()
        m = self.modal(page)
        self.key(w, Key.Key_F5)
        self.click_title(m)
        self.key(w, Key.Key_F5, Key.Key_Escape)
        self.assertEqual((m.phase(), w.keys, page.keys), ("out", [], []))

    def test_what_is_beside_the_page_of_the_modal_keeps_its_keys(self):
        w = self.window()
        page = QWidget(w)
        page.setGeometry(0, 40, 1000, 460)
        page.show()
        m = self.modal(page)
        w.edit.setFocus()
        self.key(w, Key.Key_X, Key.Key_F5)
        self.assertEqual(w.edit.text(), "x")
        self.assertIn(Key.Key_F5, w.keys)
        w.keys.clear()
        self.key(w, Key.Key_Escape)                     # the document has it in Fomantic
        self.assertEqual(m.phase(), "out")
        self.assertNotIn(Key.Key_Escape, w.keys)

    def test_only_the_front_modal_closes(self):
        w = self.window()
        back, front = self.modal(w), self.modal(w)
        self.click_title(front)
        self.key(w, Key.Key_Escape)
        self.assertEqual((back.phase(), front.phase()), ("shown", "out"))
        self.key(w, Key.Key_Escape)                     # (the front one fades out)
        self.assertEqual((back.phase(), front.phase()), ("shown", "out"))
        self.finish(front)
        self.click_title(back)
        self.key(w, Key.Key_Escape)
        self.assertEqual((back.phase(), w.keys), ("out", []))

    def test_the_one_that_opened_last_is_the_front_one(self):
        w = self.window()
        first, second = Modal(w, "1", "a text", BUTTONS), Modal(w, "2", "a text", BUTTONS)
        for m in (second, first):
            m.show_modal()
            self.finish(m)
        self.click_title(first)
        self.key(w, Key.Key_Escape)
        self.assertEqual((first.phase(), second.phase()), ("out", "shown"))

    def test_tab_goes_into_the_modal(self):
        w = self.window()
        m = self.modal(w)
        self.click_title(m)
        self.key(w, Key.Key_Tab)
        self.assertEqual(m.focus_part(), "cancel")
        self.click_title(m)
        self.key(w, Key.Key_Backtab, modifier=Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(m.focus_part(), "ok")

    def test_tab_goes_to_the_box_of_a_modal_without_actions(self):
        w = self.window()
        m = self.modal(w, buttons=())
        self.click_title(m)
        self.key(w, Key.Key_Tab)
        self.assertEqual(m.focus_part(), "modal")

    def test_a_modal_that_does_not_block_leaves_the_keys_to_the_window(self):
        w = self.window()
        m = self.modal(w, blocking=False)
        self.click_title(m)
        self.key(w, Key.Key_F5, Key.Key_Escape)
        self.assertEqual(m.phase(), "shown")
        self.assertEqual([k for k in w.keys if k > 0], [Key.Key_F5, Key.Key_Escape])

    def test_a_modal_that_nobody_sees_takes_no_key(self):
        w = self.window()
        page = QWidget(w)
        page.setGeometry(0, 40, 1000, 460)
        page.show()
        m = self.modal(page)
        page.hide()
        w.setFocus()
        self.key(w, Key.Key_Escape)
        self.assertEqual((m.phase(), w.keys), ("shown", [Key.Key_Escape, -Key.Key_Escape]))

    def test_a_closed_dropdown_in_it_lets_escape_through(self):
        for search in (False, True):
            with self.subTest(search=search):
                w = self.window()
                d = Dropdown(["a", "b"], search=search)
                m = self.modal(w, content=d)
                d.setFocus()
                d.open()
                self.key(w, Key.Key_Escape)
                self.assertEqual((d.is_open(), m.phase()), (False, "shown"))
                self.key(w, Key.Key_Escape)
                self.assertEqual((m.phase(), w.keys), ("out", []))


class ShortcutTest(Base):
    def shortcut(self, parent, keys: str) -> list:
        found = []
        s = QShortcut(QKeySequence(keys), parent)
        s.activated.connect(lambda: found.append(keys))
        return found

    def test_a_shortcut_of_the_window_waits_for_the_modal(self):
        w = self.window()
        found = self.shortcut(w, "Ctrl+S")
        m = self.modal(w)
        self.key(w, Key.Key_S, modifier=Qt.KeyboardModifier.ControlModifier)
        self.click_title(m)
        self.key(w, Key.Key_S, modifier=Qt.KeyboardModifier.ControlModifier)
        self.assertEqual((found, w.keys), ([], []))
        m.hide_modal()
        self.finish(m)
        self.key(w, Key.Key_S, modifier=Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(found, ["Ctrl+S"])

    def test_a_shortcut_in_the_modal_works(self):
        w = self.window()
        content = QWidget()
        QVBoxLayout(content).addWidget(QLineEdit())
        found = self.shortcut(content, "Ctrl+K, Ctrl+S")
        action = QAction(content)
        action.setShortcut(QKeySequence("F6"))
        action.triggered.connect(lambda: found.append("F6"))
        content.addAction(action)
        self.modal(w, content=content)
        self.key(w, Key.Key_K, Key.Key_S, modifier=Qt.KeyboardModifier.ControlModifier)
        self.key(w, Key.Key_F6)
        self.assertEqual(found, ["Ctrl+K, Ctrl+S", "F6"])


class FlyoutTest(Base):
    def flyout(self, buttons=BUTTONS):
        w = self.window()
        ctx = FlyoutContext(w, "left", "A title", "a text", buttons)
        ctx.setGeometry(0, 40, 1000, 460)
        ctx.show()
        ctx.show_flyout()
        self.finish(ctx)
        self.assertEqual(ctx.phase(), "shown")
        return w, ctx

    def click_title_of(self, w, ctx):
        QTest.mouseClick(w.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         ctx.mapTo(w, QPoint(30, 30)))
        self.assertIsNone(QApplication.focusWidget())

    def test_escape_closes_it_after_a_click_on_the_title(self):
        w, ctx = self.flyout()
        self.click_title_of(w, ctx)
        self.key(w, Key.Key_Return, Key.Key_Escape)
        self.assertEqual((ctx.phase(), w.keys), ("out", []))
        self.finish(ctx)
        w.setFocus()
        self.key(w, Key.Key_F5)
        self.assertEqual((ctx.phase(), w.keys), ("hidden", [Key.Key_F5, -Key.Key_F5]))

    def test_tab_goes_into_the_flyout(self):
        for buttons, part in ((BUTTONS, "cancel"), ((), "flyout")):
            w, ctx = self.flyout(buttons)
            self.click_title_of(w, ctx)
            self.key(w, Key.Key_Tab)
            self.assertEqual(ctx.focus_part(), part)

    def test_a_flyout_that_is_the_window_has_its_keys_once(self):
        ctx = self.shown(FlyoutContext(None, "left", "A title", "a text", BUTTONS))
        ctx.resize(800, 400)
        ctx.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(ctx))
        for click in (False, True):
            ctx.show_flyout()
            self.finish(ctx)
            if click:
                self.click_title_of(ctx, ctx)
            self.key(ctx, Key.Key_Escape)
            self.assertEqual(ctx.phase(), "out")
            self.finish(ctx)


if __name__ == "__main__":
    unittest.main()
