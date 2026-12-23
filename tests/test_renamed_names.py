# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Feed.size``, ``Comments.size`` and ``StateButton.toggle`` hid a method of Qt (#74). The values have the
names ``size_name`` and ``toggle_look`` now; the methods are those of Qt, and a write to an old name says
where the value went."""

import unittest

from PySide6.QtCore import QSize

from fomantic_qt.comment import Comments, CommentSpec
from fomantic_qt.feed import EventSpec, Feed
from fomantic_qt.form import FormField
from fomantic_qt.state import State, StateButton
from harness import qt_driver


def feed(**kw):
    return Feed([EventSpec(like="4 Likes")], **kw)


def comments(**kw):
    return Comments([CommentSpec("A name", text="a text")], **kw)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def track(self, w):
        self.addCleanup(qt_driver.dispose, w)
        return w


class SizeNameTest(Base):
    def test_size_is_the_size_of_the_widget(self):
        for make in (feed, comments):
            w = self.track(make(size="small"))
            self.assertIsInstance(w.size(), QSize)
            self.assertEqual((w.size().width(), w.size().height()), (w.width(), w.height()))
            self.assertEqual(w.size_name, "small")
            self.assertIsNone(self.track(make()).size_name)

    def test_a_field_can_have_one_in_its_label_row(self):
        """The label row asks each of its widgets for ``size()``, in calls that Qt makes."""
        for make in (feed, comments):
            field = self.track(FormField("Name", width=300))
            part = make()
            field.add_label_widget(part)
            self.assertGreater(field.sizeHint().height(), 0)
            self.assertGreater(field.minimumSizeHint().height(), 0)
            field.resize(field.sizeHint())
            field.show()
            qt_driver.app().processEvents()
            self.assertEqual(part.parent(), field)


class ToggleLookTest(Base):
    def test_toggle_is_the_method_of_the_button(self):
        button = self.track(StateButton("Vote", toggle=True))
        button.setCheckable(True)
        button.toggle()
        self.assertTrue(button.isChecked())
        button.toggle()
        self.assertFalse(button.isChecked())

    def test_the_argument_gives_the_look(self):
        plain, toggle = (self.track(StateButton("Vote", toggle=on)) for on in (False, True))
        self.assertIs(plain.toggle_look, False)
        self.assertIs(toggle.toggle_look, True)
        for button in (plain, toggle):
            State(button).activate()
        self.assertNotEqual(plain.style_now(), toggle.style_now())


class OldNameTest(Base):
    def test_a_write_to_an_old_name_names_the_new_one(self):
        for w, old, new, value in ((self.track(feed()), "size", "size_name", "small"),
                                   (self.track(comments()), "size", "size_name", "small"),
                                   (self.track(StateButton("Vote")), "toggle", "toggle_look", True)):
            with self.subTest(type(w).__name__):
                with self.assertRaisesRegex(AttributeError, f"{type(w).__name__}.{new}"):
                    setattr(w, old, value)
                self.assertNotIn(old, vars(w))
                w.another = 1                            # the control: other names are written
                self.assertEqual(w.another, 1)


if __name__ == "__main__":
    unittest.main()
