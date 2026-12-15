# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Message.set_text()`` / ``set_header()`` / ``set_items()`` change the content in place (#20).

Each setter must leave the message exactly as a freshly constructed one with the same content
is: the same layout, the same size hints, the same painted pixels; and it must not create or
destroy a widget, interrupt a fade or a colour transition, show a hidden message or take the
keyboard focus.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QEvent, QObject, QPoint
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

from fomantic_qt import message
from fomantic_qt.message import Message
from tests.qt_cleanup import QtCleanup

SHORT = "Saved."
LONG = "The recording could not be transcribed because the model is still loading. " * 3
HEADER = "A header that is long enough to need a second line as well"
ITEMS = ("The first list item is long enough to wrap in a narrow window",
         "A second item that also wraps when the window is this narrow")
ICON_ITEMS = ("one", "two")

# every shape of message a setter has to cope with: (constructor keywords, the setter calls)
SHAPES = {
    "plain": dict(),
    "icon": dict(icon="inbox"),
    "compact": dict(compact=True),
    "dismissible": dict(closable=True),
    "typed": dict(kind="warning"),
    "everything": dict(icon="inbox", closable=True, kind="error", size="large"),
}
WIDTHS = {"fixed": 300.0, "layout": None}


class SetCase(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        cls.app = qt_driver.app()

    def host(self, m, width=400, height=700):
        h = QWidget()
        lay = QVBoxLayout(h)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(m)
        lay.addStretch(1)
        self.track(h)
        h.resize(width, height)
        h.show()
        lay.activate()
        self.app.processEvents()
        return h

    def settle(self, h):
        h.layout().activate()
        self.app.processEvents()

    def picture(self, m):
        img = QImage(m.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        m.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img

    def assertSame(self, a: Message, b: Message, what=""):
        """``a`` (changed in place) is what ``b`` (built with that content) is."""
        self.settle(a.parentWidget())
        self.settle(b.parentWidget())
        self.assertEqual(a.layout(), b.layout(), what)
        self.assertEqual(a.sizeHint(), b.sizeHint(), what)
        self.assertEqual(a.minimumSizeHint(), b.minimumSizeHint(), what)
        self.assertEqual(a.size(), b.size(), what)
        for w in (120, 200, 300, 500):
            self.assertEqual(a.heightForWidth(w), b.heightForWidth(w), f"{what} hfw {w}")
        self.assertEqual((a.text(), a.header(), a.items()), (b.text(), b.header(), b.items()))
        self.assertEqual(a.accessibleName(), b.accessibleName(), what)
        self.assertTrue(self.picture(a) == self.picture(b), f"{what}: painted differently")

    def pair(self, width, start, end, change):
        """A message built with ``start`` and changed by ``change(m)``, and one built with
        ``end``, each in its own window."""
        a = Message(width=width, **start)
        self.host(a)
        change(a)
        b = Message(width=width, **end)
        self.host(b)
        return a, b


class TheIssueTest(SetCase):
    def test_changing_the_text_of_a_layout_message_updates_its_height_without_a_widget(self):
        m = Message(text=SHORT, width=None)
        h = self.host(m, width=300)
        before_height = m.height()
        self.assertEqual(before_height, m.heightForWidth(300))
        widgets = set(map(id, QApplication.allWidgets()))
        children = set(map(id, m.findChildren(QWidget)))
        window_hint = h.layout().totalHeightForWidth(300)

        m.set_text(LONG)
        self.settle(h)

        self.assertGreater(m.height(), before_height)
        self.assertEqual(m.height(), m.heightForWidth(300))
        self.assertGreater(h.layout().totalHeightForWidth(300), window_hint)
        self.assertEqual(set(map(id, QApplication.allWidgets())), widgets)
        self.assertEqual(set(map(id, m.findChildren(QWidget))), children)

    def test_a_shorter_text_gives_the_room_back(self):
        m = Message(text=LONG, width=None)
        h = self.host(m, width=300)
        tall = m.height()
        m.set_text(SHORT)
        self.settle(h)
        self.assertLess(m.height(), tall)
        self.assertEqual(m.height(), m.heightForWidth(300))

    def test_the_layout_is_told(self):
        m = Message(text=SHORT, width=None)
        h = self.host(m, width=300)
        seen = []

        class Watch(QObject):
            def eventFilter(self, obj, event):          # noqa: N802
                if event.type() == QEvent.Type.LayoutRequest:
                    seen.append(obj)
                return False
        watch = Watch()
        h.installEventFilter(watch)
        self.app.processEvents()
        seen.clear()
        m.set_text(LONG)
        self.app.processEvents()
        self.assertTrue(seen, "no LayoutRequest after set_text")
        h.removeEventFilter(watch)

    def test_a_free_message_with_no_layout_takes_the_size_of_a_new_one(self):
        m = Message(text=SHORT, width=None)
        self.track(m)
        m.set_text(LONG)
        self.assertEqual(m.size(), Message(text=LONG, width=None).size())


class ReadBackTest(SetCase):
    def test_what_was_given_is_read_back(self):
        m = Message("Head", "Body", ("a", "b"))
        self.assertEqual((m.header(), m.text(), m.items()), ("Head", "Body", ("a", "b")))
        m.set_header("Other")
        m.set_text("Else")
        m.set_items(["c"])                  # any sequence of str; read back as a tuple
        self.assertEqual((m.header(), m.text(), m.items()), ("Other", "Else", ("c",)))

    def test_nothing_is_read_back_from_an_empty_message(self):
        m = Message()
        self.assertEqual((m.header(), m.text(), m.items()), ("", "", ()))

    def test_a_bare_string_is_not_a_list_of_items(self):
        with self.assertRaises(TypeError):
            Message().set_items("abc")

    def test_the_names_were_free(self):
        # set_* / text / header / items are not Qt API and not members of the base classes
        from PySide6.QtWidgets import QWidget as W
        for name in ("set_text", "set_header", "set_items", "text", "header", "items"):
            self.assertFalse(hasattr(W, name), name)
            self.assertIn(name, vars(Message), name)


class LikeANewMessageTest(SetCase):
    """The core of the issue: change it, and it is the message you would have built."""

    def test_set_text(self):
        for shape, kw in SHAPES.items():
            for wname, width in WIDTHS.items():
                start = dict(header=HEADER, text=SHORT, items=ITEMS, **kw)
                for new in (LONG, "x", ""):
                    with self.subTest(shape=shape, width=wname, text=new[:6]):
                        a, b = self.pair(width, start, {**start, "text": new},
                                         lambda m, t=new: m.set_text(t))
                        self.assertSame(a, b)

    def test_set_header(self):
        for shape, kw in SHAPES.items():
            for wname, width in WIDTHS.items():
                start = dict(header="Done", text=LONG, items=ITEMS, **kw)
                for new in (HEADER, "Hi", ""):
                    with self.subTest(shape=shape, width=wname, header=new[:6]):
                        a, b = self.pair(width, start, {**start, "header": new},
                                         lambda m, t=new: m.set_header(t))
                        self.assertSame(a, b)

    def test_set_items(self):
        for shape, kw in SHAPES.items():
            for wname, width in WIDTHS.items():
                start = dict(header="Done", text=LONG, items=("one",), **kw)
                for new in (ITEMS, ICON_ITEMS + ("three", "four"), ()):
                    with self.subTest(shape=shape, width=wname, items=len(new)):
                        a, b = self.pair(width, start, {**start, "items": new},
                                         lambda m, t=new: m.set_items(t))
                        self.assertSame(a, b)

    def test_from_and_to_an_empty_message(self):
        for wname, width in WIDTHS.items():
            with self.subTest(width=wname, case="fill"):
                a, b = self.pair(width, {}, dict(header="H", text="T", items=("i",)),
                                 lambda m: (m.set_header("H"), m.set_text("T"),
                                            m.set_items(("i",))))
                self.assertSame(a, b)
            with self.subTest(width=wname, case="empty"):
                a, b = self.pair(width, dict(header="H", text="T", items=("i",)), {},
                                 lambda m: (m.set_header(""), m.set_text(""), m.set_items(())))
                self.assertSame(a, b)

    def test_a_header_or_items_are_removed_by_an_empty_value(self):
        m = Message("H", "T", ("a", "b"), width=300)
        self.host(m)
        self.assertIsNotNone(m.layout().block("header"))
        self.assertIsNotNone(m.layout().block("li1"))
        m.set_header("")
        self.assertIsNone(m.layout().block("header"))
        m.set_items(())
        self.assertIsNone(m.layout().block("li1"))
        self.assertIsNone(m.layout().block("list"))
        self.assertEqual([b.name for b in m.layout().blocks], ["text"])

    def test_a_fixed_width_message_changes_its_height_and_keeps_its_width(self):
        m = Message(text=SHORT, width=300)
        self.host(m)
        short = (m.width(), m.height())
        m.set_text(LONG)
        self.assertEqual(m.width(), short[0])
        self.assertGreater(m.height(), short[1])
        self.assertEqual((m.width(), m.height()),
                         (message.snap(m.layout().width), message.snap(m.layout().height)))

    def test_the_size_hints_are_not_stale(self):
        m = Message(text=SHORT, width=None)
        self.host(m, width=300)
        old = (m.sizeHint(), m.minimumSizeHint(), m.heightForWidth(150))
        m.set_text(LONG)
        self.assertNotEqual(m.sizeHint(), old[0])
        self.assertNotEqual(m.minimumSizeHint(), old[1])
        self.assertNotEqual(m.heightForWidth(150), old[2])

    def test_many_changes_in_a_row(self):
        a = Message(width=None)
        self.host(a)
        for i in range(5):
            a.set_header(f"H{i}")
            a.set_text(LONG[: 20 * (i + 1)])
            a.set_items(ICON_ITEMS[: i % 3])
        b = Message(header="H4", text=LONG[:100], items=ICON_ITEMS[:1], width=None)
        self.host(b)
        self.assertSame(a, b)


class SameValueTest(SetCase):
    def test_setting_the_same_value_does_nothing(self):
        for width in (None, 300.0):
            m = Message("H", "T", ("a",), icon="inbox", width=width)
            h = self.host(m, width=300)
            layout_before, hints_before = m.layout(), m._hints
            m._hints["probe"] = 1
            seen = []

            class Watch(QObject):
                def eventFilter(self, obj, event):          # noqa: N802
                    if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.UpdateRequest,
                                        QEvent.Type.Paint):
                        seen.append(event.type())
                    return False
            watch = Watch()
            for w in (h, m):
                w.installEventFilter(watch)
            self.app.processEvents()
            seen.clear()
            m.set_text("T")
            m.set_header("H")
            m.set_items(["a"])              # a list equal to the tuple is the same value
            self.app.processEvents()
            self.assertEqual(seen, [], f"width={width}")
            self.assertIs(m.layout(), layout_before)
            self.assertEqual(m._hints.get("probe"), 1, "the size hint cache was cleared")
            self.assertIs(m._hints, hints_before)
            for w in (h, m):
                w.removeEventFilter(watch)


class RunningStateTest(SetCase):
    def test_a_running_fade_goes_on(self):
        m = Message("H", SHORT, closable=True, width=300)
        self.host(m)
        m.dismiss()
        m._fade.pause()
        m._fade.setCurrentTime(100)
        self.assertEqual(m.phase(), "out")
        value = m.fade_opacity()
        m._fade.resume()
        m.set_text(LONG)
        m.set_header("Other")
        m.set_items(("x",))
        self.assertEqual(m.phase(), "out")
        self.assertEqual(m._fade.state().name, "Running")
        self.assertGreaterEqual(m._fade.currentTime(), 100)     # not restarted
        self.assertLessEqual(m.fade_opacity(), value)           # still fading out
        self.assertEqual(m.layout().block("text").lines[0][:3], LONG[:3])
        m._fade.setCurrentTime(m._fade.duration())
        self.app.processEvents()
        self.assertEqual(m.phase(), "hidden")

    def test_a_running_colour_transition_goes_on(self):
        m = Message("H", SHORT, width=300)
        self.host(m)
        m.set_kind("error")
        for name in ("color", "background", "box-shadow"):
            self.assertEqual(m.track(name).anim.state().name, "Running", name)
        m.set_text(LONG)
        m.set_header("")
        m.set_items(("x",))
        for name in ("color", "background", "box-shadow"):
            self.assertEqual(m.track(name).anim.state().name, "Running", name)
        end = m.style_now()
        for name in ("color", "background", "box-shadow"):
            m.track(name).anim.setCurrentTime(m.track(name).anim.duration())
        self.assertEqual(m.track("color").value, end.color)
        self.assertEqual(m.track("background").value, end.background)

    def test_a_dismissed_message_stays_dismissed(self):
        m = Message("H", SHORT, closable=True, width=None)
        h = self.host(m)
        m.hide_now()
        self.assertTrue(m.isHidden())
        m.set_text(LONG)
        m.set_header("Other")
        m.set_items(("a",))
        self.settle(h)
        self.assertTrue(m.isHidden())
        self.assertEqual(m.phase(), "hidden")
        m.show_now()                                  # and it shows the new content
        self.settle(h)
        self.assertEqual(m.text(), LONG)
        self.assertEqual(m.height(), m.heightForWidth(m.width()))

    def test_a_message_that_faded_out_stays_hidden(self):
        m = Message("H", SHORT, closable=True, width=300)
        self.host(m)
        m.dismiss()
        m._fade.setCurrentTime(m._fade.duration())
        self.app.processEvents()
        self.assertEqual(m.phase(), "hidden")
        m.set_text(LONG)
        self.assertTrue(m.isHidden())
        self.assertEqual(m.phase(), "hidden")

    def test_a_message_that_was_never_shown_stays_unshown(self):
        m = Message("H", SHORT, width=None)
        self.track(m)
        before = (m.isVisible(), m.isHidden())
        m.set_text(LONG)
        self.assertFalse(m.isVisible())
        self.assertEqual((m.isVisible(), m.isHidden()), before)

    def test_keyboard_focus_elsewhere_is_kept(self):
        m = Message("H", SHORT, closable=True, width=None)
        field = QLineEdit()
        win = QWidget()
        lay = QVBoxLayout(win)
        lay.addWidget(m)
        lay.addWidget(field)
        self.track(win)
        win.resize(300, 300)
        win.show()
        win.activateWindow()
        field.setFocus()
        self.app.processEvents()
        self.assertIs(QApplication.focusWidget(), field)
        m.set_text(LONG)
        m.set_header("Other")
        m.set_items(("x", "y"))
        self.app.processEvents()
        self.assertIs(QApplication.focusWidget(), field)


class AccessibleNameTest(SetCase):
    def test_the_name_is_the_content(self):
        m = Message("Saved", "Your changes were saved.", ("one", "two"))
        self.assertEqual(m.accessibleName(), "Saved. Your changes were saved. one. two")
        self.assertEqual(Message(text="Only text").accessibleName(), "Only text")
        self.assertEqual(Message().accessibleName(), "")

    def test_the_name_follows_the_setters(self):
        m = Message("Saved", "Your changes were saved.")
        m.set_text("Failed.")
        self.assertEqual(m.accessibleName(), "Saved. Failed.")
        m.set_header("")
        self.assertEqual(m.accessibleName(), "Failed.")
        m.set_items(("a", "b"))
        self.assertEqual(m.accessibleName(), "Failed. a. b")
        m.set_text("")
        self.assertEqual(m.accessibleName(), "a. b")

    def test_a_name_the_application_set_is_not_overwritten(self):
        m = Message(text="x")
        m.setAccessibleName("Status")
        m.set_text("y")
        self.assertEqual(m.accessibleName(), "Status")

    def test_assistive_technology_is_told_once_per_change(self):
        # QWidget.setAccessibleName sends QAccessible::NameChanged itself (as Popup relies on);
        # PySide6 cannot install an update handler, so count the calls that reach it.
        calls = []

        class Counting(Message):
            def setAccessibleName(self, name):          # noqa: N802
                calls.append(name)
                super().setAccessibleName(name)
        m = Counting(text="a")
        calls.clear()
        m.set_text("b")
        m.set_text("b")                                  # the same value: no second event
        m.set_header("h")
        self.assertEqual(calls, ["b", "h. b"])


if __name__ == "__main__":
    unittest.main()
