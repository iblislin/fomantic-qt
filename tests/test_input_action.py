# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The button attached to an ``Input`` (`ui action input`, #75): who owns it, how it comes and goes,
its place and its height, the keyboard, and the states. The look is compared with the browser in
harness/components/input_action.py."""

from __future__ import annotations

import gc
import subprocess
import sys
import unittest
import weakref
from unittest import mock

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QStackedWidget, QVBoxLayout, QWidget

from fomantic_qt import button as button_module
from fomantic_qt._box import Memo
from fomantic_qt.button import Button
from fomantic_qt.form import FormField
from fomantic_qt.input import Input
from fomantic_qt.number_input import NumberInput
from harness import paths, qt_driver
from tests.qt_cleanup import QtCleanup

SCALES = (1.0, 1.25, 1.5, 2.0)


def picture(widget: QWidget, scale: float) -> QImage:
    img = QImage(round(widget.width() * scale), round(widget.height() * scale),
                 QImage.Format.Format_RGB32)
    img.setDevicePixelRatio(scale)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    widget.render(p, QPoint(), renderFlags=QWidget.RenderFlag.DrawChildren)
    p.end()
    return img


def inked_rows(img: QImage, x: int) -> tuple[int, int]:
    """The first and the last row of column ``x`` that is not white."""
    rows = [y for y in range(img.height()) if img.pixelColor(x, y) != QColor("#ffffff")]
    return rows[0], rows[-1]


def deleted() -> None:
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


class Case(QtCleanup):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def input(self, *buttons, show=True, **kwargs) -> Input:
        w = Input(action=buttons if len(buttons) != 1 else buttons[0], **kwargs)
        self.track(w)
        w.resize(w.sizeHint())
        if show:
            w.show()
            QApplication.processEvents()
        return w


class OwnerTest(Case):
    def test_the_input_is_the_parent_and_deletes_the_button(self):
        button = Button("Add")
        w = Input(action=button)
        self.assertIs(button.parentWidget(), w)
        self.assertEqual((w.action(), w.actions(), w.action_side()), (button, (button,), "right"))
        w.deleteLater()
        deleted()
        self.assertFalse(shiboken6.isValid(button))

    def test_a_button_that_is_taken_away_belongs_to_the_application(self):
        button = Button("Add")
        w = self.input(button)
        width = w.width()
        w.set_action(None)
        self.assertIsNone(w.action())
        self.assertIsNone(button.parentWidget())
        self.assertFalse(button.isVisible())                # (no window opens)
        self.assertEqual(button.corners, (True,) * 4)
        self.assertEqual(w.sizeHint().width(), width - button.sizeHint().width())
        deleted()
        self.assertTrue(shiboken6.isValid(button))
        self.assertEqual(w.tracks(), w.tracks()[:2])
        button.deleteLater()

    def test_a_replaced_button_that_nobody_refers_to_is_deleted(self):
        w = self.input(Button("Old"))
        old = weakref.ref(w.action())
        w.set_action(Button("New"))
        QTest.qWait(1)
        gc.collect()
        self.assertIsNone(old())
        self.assertEqual(w.action().text(), "New")
        self.assertTrue(w.action().isVisible())

    def test_a_button_can_take_itself_away_in_its_own_signal(self):
        """In a process of its own, with freed memory overwritten: a use after free ends it."""
        code = """
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
app = QApplication([])
from fomantic_qt.button import Button
from fomantic_qt.input import Input
window = QWidget()
w = Input()
QVBoxLayout(window).addWidget(w)
window.show()
window.activateWindow()
QTest.qWait(20)
for signal in ("clicked", "pressed", "released"):
    for key in (False, True):
        for _ in range(20):
            w.set_action(Button("Add"))
            QTest.qWait(1)
            at = w.action().mapTo(window, w.action().rect().center())
            getattr(w.action(), signal).connect(lambda *_: w.set_action(None))
            if key:
                w.action().setFocus()
                QTest.keyClick(window.windowHandle(), Qt.Key.Key_Space)
            else:       # through the window, as the pointer of a user
                QTest.mouseClick(window.windowHandle(), Qt.MouseButton.LeftButton,
                                 Qt.KeyboardModifier.NoModifier, at)
            assert w.action() is None, (signal, key)
            QTest.qWait(1)
print("done")
"""
        import os
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                              cwd=paths.ROOT, timeout=120,
                              env={**os.environ, "MALLOC_PERTURB_": "165",
                                   "QT_QPA_PLATFORM": "offscreen"})
        self.assertEqual((done.returncode, done.stdout.split()), (0, ["done"]), done.stderr[-2000:])

    def test_a_button_that_the_application_deletes_or_moves_leaves_by_itself(self):
        def delete(button):
            button.deleteLater()
            deleted()

        def move(button):
            button.setParent(self.track(QWidget()))
        for away in (delete, move):
            with self.subTest(away.__name__):
                button = Button("Add")
                w = self.input(button, error=True)
                away(button)
                self.assertIsNone(w.action())
                self.assertIsNone(w.action_rect())
                self.assertEqual(w.sizeHint(), self.input(show=False).sizeHint())
                w.set_error(False)
                w.grab()
                if shiboken6.isValid(button):
                    self.assertEqual((button.corners, button._joint), ((True,) * 4, None))

    def test_a_button_that_was_taken_away_can_come_back(self):
        button = Button("Add")
        w = self.input(button)
        w.set_action(None)
        w.set_action(button)
        self.assertTrue(button.isVisible())
        button.hide()                       # by the application: that stays
        w.set_action(None)
        w.set_action(button)
        self.assertFalse(button.isVisible())

    def test_a_button_goes_from_one_input_to_another(self):
        button = Button("Add")
        one, other = self.input(button), self.input()
        other.set_action(button)
        self.assertEqual((one.action(), other.action()), (None, button))
        self.assertEqual(button.corners, (False, True, True, False))
        self.assertTrue(button.isVisible())

    def test_what_is_not_possible_is_an_error_and_changes_nothing(self):
        w = self.input(Button("Add"))
        kept = w.action()
        for error, call in (
                (TypeError, lambda: w.set_action(QLineEdit())),
                (TypeError, lambda: w.set_action([Button("a"), "b"])),
                (ValueError, lambda: w.set_action(kept, "top")),
                (ValueError, lambda: w.set_action([kept, kept])),
                (ValueError, lambda: Input(action_side="middle")),
                (ValueError, lambda: Input(icon="search", icon_side="top")),
                (ValueError, lambda: Input(label="km", label_side="right", action=Button("a"))),
                (ValueError, lambda: Input(label="km", action=Button("a"), action_side="left")),
                (ValueError, lambda: Input(label="a", right_label="b", action=Button("a"))),
                (ValueError, lambda: w.set_right_label("km"))):
            with self.assertRaises(error):
                call()
        self.assertEqual((w.actions(), w.right_label_text), ((kept,), None))
        w.set_label("http://")              # the other side is free
        self.assertEqual(w.label_text, "http://")


class ButtonTest(Case):
    """The button stays the application's."""

    def test_signals_tooltip_and_accessible_name(self):
        button = Button("Add")
        button.setToolTip("Add the word")
        button.setAccessibleName("Add a word")
        clicks = []
        button.clicked.connect(lambda: clicks.append(1))
        w = self.input(button)
        inner = []
        w.clicked.connect(lambda: inner.append(1))
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertEqual((clicks, inner), ([1], []))
        self.assertEqual((button.toolTip(), button.accessibleName()), ("Add the word", "Add a word"))

    def test_enter_in_the_text_is_the_applications(self):
        button = Button("Add")
        w = self.input(button)
        heard, clicks = [], []
        w.field.returnPressed.connect(lambda: heard.append(w.value()))
        button.clicked.connect(lambda: clicks.append(1))
        w.field.setFocus()
        QTest.keyClicks(w.field, "word")
        QTest.keyClick(w.field, Qt.Key.Key_Return)
        self.assertEqual((heard, clicks), (["word"], []))

    def test_a_new_text_or_icon_makes_a_new_place(self):
        button = Button("Add")
        for show in (True, False):
            w = self.input(button, show=show, fluid=True)
            w.resize(400, w.height())
            button.setText("Add this word")
            QApplication.processEvents()
            w.show()
            QApplication.processEvents()
            self.assertEqual(button.width(), button.sizeHint().width())
            self.assertEqual((button.geometry().right() + 1, w.field_rect().right()),
                             (400, float(button.x())))
            button.setText("Add")
            w.set_action(None)
            QApplication.processEvents()

    def pages(self, field: Input) -> QStackedWidget:
        """A stack with ``field`` on the first page and nothing on the second, shown."""
        stack, page = self.track(QStackedWidget()), QWidget()
        row = QHBoxLayout(page)
        row.addWidget(field)
        if not field.fluid:
            row.addStretch(1)       # (the field has the width of its hint)
        stack.addWidget(page)
        stack.addWidget(QWidget())
        stack.resize(500, 100)
        stack.show()
        self.events()
        return stack

    @staticmethod
    def events() -> None:
        for _ in range(5):
            QApplication.processEvents()

    def test_a_page_that_comes_back_is_not_laid_out_for_its_button(self):                   # (#107)
        class Count(QObject):
            seen = 0

            def eventFilter(self, obj, event) -> bool:  # noqa: N802
                self.seen += obj.isWidgetType() and event.type() == QEvent.Type.LayoutRequest
                return False

        def requests(field) -> list[int]:
            stack, seen = self.pages(field), []
            for _ in range(3):
                stack.setCurrentIndex(1)
                self.events()
                count = Count()
                QApplication.instance().installEventFilter(count)
                stack.setCurrentIndex(0)
                self.events()
                QApplication.instance().removeEventFilter(count)
                seen.append(count.seen)
            return seen
        alone = requests(Input(fluid=True))
        for error in (False, True):
            field = Input(fluid=True, action=(Button("Add"), Button("Clear")))
            field.set_error(error)
            self.assertEqual(requests(field), alone, f"error={error}")

    def test_a_button_that_changes_on_a_hidden_page_has_its_place_when_that_comes(self):    # (#107)
        def text(field, button):
            button.setText("Add this word")

        def icon(field, button):
            button.set_icon("search")

        def font(field, button):
            big = button.font()
            big.setPixelSize(24)
            button.setFont(big)

        def base_font(field, button):           # (a button has a face and a size of its own: no change)
            self.addCleanup(QApplication.setFont, QApplication.font())
            QApplication.setFont(QFont("Noto Sans CJK TC", 30))

        def new_faces(field, button):           # the same font with wider letters: no event says it
            real = button_module.font_text_width
            patch = mock.patch.object(button_module, "font_text_width", lambda *a: 1.5 * real(*a))
            patch.start()
            self.addCleanup(Memo.clear_all)
            self.addCleanup(patch.stop)
            Memo.clear_all()                    # (as at QGuiApplication.fontDatabaseChanged)

        def error(field, button):
            field.set_error(True)

        def other(field, button):
            button.hide()

        changes = (text, icon, font, base_font, error, other)
        for change, fluid in (*((c, f) for f in (False, True) for c in changes), (new_faces, False)):
            with self.subTest(change.__name__, fluid=fluid):
                button, last = Button("Add"), Button("Clear")
                field = Input(fluid=fluid, action=(button, last))
                stack = self.pages(field)
                before = field.action_width()
                stack.setCurrentIndex(1)
                self.events()
                change(field, button)
                self.events()
                stack.setCurrentIndex(0)
                self.events()
                (self.assertEqual if change is base_font else self.assertNotEqual)(field.action_width(), before)
                if not fluid:
                    self.assertEqual(field.width(), field.sizeHint().width())
                shown = [b for b in (button, last) if b.isVisible()]
                self.assertEqual([b.width() for b in shown], field._action_widths())
                self.assertEqual(last.geometry().right() + 1, field.width())
                self.assertEqual(field.field_rect().right(), field.width() - field.action_width())

    def test_a_hidden_button_takes_no_room(self):
        button = Button("Add")
        w = self.input(button)
        alone = self.input(show=False).sizeHint()
        button.hide()
        QApplication.processEvents()
        self.assertEqual(w.sizeHint(), alone)
        self.assertIsNone(w.style_now().field.side_colors)          # all four borders are there
        button.show()
        QApplication.processEvents()
        self.assertEqual(w.sizeHint().width(), alone.width() + button.width())
        hidden = Button("Add")
        hidden.hide()
        self.assertEqual(self.input(hidden).sizeHint(), alone)      # hidden before


class PlaceTest(Case):
    def test_the_heights_are_equal_and_nothing_is_between(self):
        """At each ratio, with Latin and CJK text: the parts touch on the same device pixel, from the
        first row to the last."""
        for scale in SCALES:
            for text in ("Add", "新增", "追加する", "추가"):
                for side in ("right", "left"):
                    with self.subTest(scale=scale, text=text, side=side):
                        button = Button(text, "primary")
                        w = self.input(button, action_side=side)
                        self.assertEqual((button.y(), button.height()), (0, w.height()))
                        self.assertEqual(w.height(), self.input(show=False).height())
                        f, b = w.field_rect(), button.geometry()
                        self.assertEqual(f.right() if side == "right" else f.left(),
                                         float(b.left() if side == "right" else b.right() + 1))
                        img = picture(w, scale)
                        # (38 px are 47.5 at 1.25: half a pixel of both parts is on the last row)
                        rows = [inked_rows(img, round((left + 6) * scale))
                                for left in (b.left(), f.left())]
                        self.assertEqual(rows[0], rows[1])
                        self.assertEqual(rows[0], (0, img.height() - 1))

    def test_a_fluid_input_takes_what_the_button_leaves(self):
        window = self.track(QWidget())
        row = QHBoxLayout(window)
        row.setContentsMargins(0, 0, 0, 0)
        button = Button("Add")
        w = Input(action=button, fluid=True)
        row.addWidget(w)
        for width in (320, 500):
            window.resize(width, 40)
            window.show()
            QApplication.processEvents()
            self.assertEqual(w.width(), width)
            self.assertEqual(button.width(), button.sizeHint().width())
            self.assertEqual(w.field_rect().width() + button.width(), width)

    def test_the_error_border_is_on_the_outer_side_and_adds_its_width(self):
        for side, border in (("right", (1, 1, 1, 0)), ("left", (1, 0, 1, 1))):
            button = Button("Add")
            w = self.input(button, action_side=side)
            before = w.sizeHint().width()
            w.set_error(True)
            self.assertEqual(button._joint.border, border)
            self.assertEqual(w.sizeHint().width(), before + 1)
            w.set_error(False)
            self.assertEqual((button._joint.border, w.sizeHint().width()), ((0, 0, 0, 0), before))

    def test_another_side(self):
        button = Button("Add")
        w = self.input(button)
        w.set_action(button, "left")
        self.assertEqual((button.x(), button.corners), (0, (True, False, False, True)))
        self.assertEqual(w.field_rect().left(), button.width())
        w.set_action(button)                    # the side stays
        self.assertEqual(w.action_side(), "left")

    def test_the_layout_of_a_free_button_is_not_changed(self):
        """The layout of a button is remembered by its text and shared."""
        self.input(Button("Shared 75")).grab()
        free = self.track(Button("Shared 75"))
        self.assertEqual(free.sizeHint().height(), 36)
        free.resize(free.sizeHint())
        again = self.track(Button("Shared 75"))
        again.resize(again.sizeHint())
        w = self.input(again)
        w.set_action(None)
        again.resize(again.sizeHint())
        self.assertEqual(picture(again, 1.0), picture(free, 1.0))


class SeveralTest(Case):
    def test_only_the_outer_corners_are_round_and_a_line_divides_them(self):
        one, other = Button("Browse"), Button("Clear")
        for side, corners in (("right", ((False,) * 4, (False, True, True, False))),
                              ("left", ((True, False, False, True), (False,) * 4))):
            w = self.input()
            w.set_action([one, other], side)
            w.set_error(True)
            self.assertEqual((one.corners, other.corners), corners)
            self.assertEqual(one.geometry().right() + 1, other.x())
            self.assertEqual((one._joint.divider is None, other._joint.divider is None),
                             (True, False))
            outer, inner = (other, one) if side == "right" else (one, other)
            self.assertEqual((sum(outer._joint.border), sum(inner._joint.border)), (3, 2))
            w.set_action(None)

    def test_a_disabled_button_keeps_the_outline_of_several_and_fades_its_own(self):
        error = QColor("#e0b4b4")
        for several in (True, False):
            last = Button("Clear")
            last.setEnabled(False)
            w = self.input(*([Button("Browse")] if several else []), last, error=True)
            for part in (w, *w.actions()):
                for track in part.tracks():
                    track.anim.setCurrentTime(track.anim.duration())
            img = picture(w, 1.0)
            x = last.geometry().center().x()
            for y in (0, img.height() - 1):
                self.assertEqual(img.pixelColor(x, y) == error, several)
            self.assertNotEqual(img.pixelColor(x, 0), QColor("#ffffff"))        # control

    def test_the_outermost_that_shows_has_the_corners(self):
        one, other = Button("Browse"), Button("Clear")
        w = self.input(one, other)
        other.hide()
        QApplication.processEvents()
        self.assertEqual(one.corners, (False, True, True, False))


class KeyboardTest(Case):
    def walk(self, window, first, count):
        window.activateWindow()
        QApplication.processEvents()
        first.setFocus()
        seen = []
        for _ in range(count):
            seen.append(QApplication.focusWidget())
            self.assertIsNotNone(seen[-1], seen)
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
        return seen

    def test_the_tab_order_in_a_window(self):
        """Whenever the button comes: before the input has a window, after it, or as a new one."""
        for late in (False, True):
            for side in ("right", "left"):
                with self.subTest(late=late, side=side):
                    window = QWidget()
                    column = QVBoxLayout(window)
                    before, after, button = Button("before"), Button("after"), Button("Add")
                    w = Input() if late else Input(action=button, action_side=side)
                    for part in (before, w, after):
                        column.addWidget(part)
                    if late:
                        w.set_action(button, side)
                    self.shown(window)
                    middle = [w.field, button] if side == "right" else [button, w.field]
                    self.assertEqual(self.walk(window, before, 4), [before, *middle, after])

    def test_the_focus_goes_to_the_text_when_its_button_goes(self):
        w = self.input(Button("Add"))
        w.activateWindow()
        w.action().setFocus()
        self.assertTrue(w.action().hasFocus())              # control
        w.set_action(None)
        self.assertTrue(w.field.hasFocus())


class StateTest(Case):
    def test_a_disabled_input_fades_the_button_once(self):
        button = Button("Add")
        w = self.input(button, disabled=True)
        self.assertFalse(button.isEnabled())
        self.assertEqual((button.state(), button.style_now().opacity), ("default", 1.0))
        clicks = []
        button.clicked.connect(lambda: clicks.append(1))
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [])
        w.setEnabled(True)
        self.assertTrue(button.isEnabled())
        button.setEnabled(False)                            # only the button
        self.assertEqual((button.state(), w.state()), ("disabled", "default"))

    def test_a_loading_button_keeps_its_place(self):
        button = Button("Add")
        w = self.input(button)
        place = button.geometry()
        button.set_loading(True)
        QApplication.processEvents()
        self.assertEqual((button.geometry(), w.action_rect().toRect()), (place, place))
        ring = button.spinner_ring()
        self.assertAlmostEqual(ring.center().x(), button.width() / 2, delta=0.5)
        self.assertAlmostEqual(ring.center().y(), button.height() / 2, delta=0.5)
        button.set_loading(False)


class OtherWidgetsTest(Case):
    def test_in_a_form_field(self):
        button = Button("Add")
        field = self.track(FormField("Word", width=None, control=Input(action=button)))
        field.resize(400, field.heightForWidth(400))
        field.show()
        QApplication.processEvents()
        self.assertEqual(button.geometry().right() + 1, 400)
        field.set_error(True, "Too long")
        self.assertEqual(sum(button._joint.border), 3)

    def test_with_a_number_input(self):
        w = NumberInput(0, 10, 1)
        self.track(w)
        before = w.sizeHint().width()
        button = Button("Set")
        w.set_action(button)
        self.assertEqual(w.sizeHint().width(), before + button.sizeHint().width())


if __name__ == "__main__":
    unittest.main()
