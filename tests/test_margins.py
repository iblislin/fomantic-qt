# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``margins`` has one form in all components: an attribute with a tuple (#63). The method that
``Checkbox`` had, and classes of an application with such a method, go on working."""

import importlib
import inspect
import pkgutil
import unittest

from PySide6.QtWidgets import QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt._box import BoxWidget
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.label import Label
from fomantic_qt.progress import Progress
from harness import qt_driver


class Six:
    """A mixin of an application, in front of a component."""

    def margins(self):
        return (6, 6, 6, 6)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def track(self, w):
        self.addCleanup(qt_driver.dispose, w)
        return w


class OneFormTest(Base):
    def test_no_component_has_a_method(self):
        found = {}
        for info in pkgutil.walk_packages(fomantic_qt.__path__, "fomantic_qt."):
            module = importlib.import_module(info.name)
            for name, cls in inspect.getmembers(module, inspect.isclass):
                if issubclass(cls, QWidget) and cls.__module__.startswith("fomantic_qt"):
                    for c in cls.__mro__:
                        if "margins" in c.__dict__:
                            found[name] = c.__dict__["margins"]
                            break
        self.assertGreater(len(found), 30)              # (the control: it looked at the library)
        self.assertIn("Checkbox", found)
        self.assertEqual([n for n, v in found.items() if inspect.isfunction(v)], [])

    def test_a_checkbox_has_the_tuple_and_can_still_be_asked(self):
        for variant, none in (("checkbox", True), ("toggle", False)):
            w = self.track(Checkbox("x", variant))
            self.assertIsInstance(w.margins, tuple)
            self.assertEqual(w.margins == (0, 0, 0, 0), none)
            self.assertEqual(w.margins(), w.margins)
            self.assertEqual(w.ink_margins(), w.margins)
            self.assertEqual(w.box_rect().topLeft().toTuple(), (w.margins[3], w.margins[0]))

    def test_the_plain_margins_of_a_box_can_be_asked_too(self):
        self.assertEqual(BoxWidget.margins(), (0.0, 0.0, 0.0, 0.0))


class ApplicationClassTest(Base):
    """What raised in a size hint before, in the middle of Qt's layout pass."""

    def test_a_method_in_front_of_a_component(self):
        class Bar(Six, BoxWidget):
            pass

        class Toggle(Six, Checkbox):
            pass

        for w in (self.track(Bar()), self.track(Toggle("x", "toggle"))):
            w.resize(100, 40)
            self.assertEqual((w.margins, w.margins()), ((6, 6, 6, 6),) * 2)
            self.assertEqual(w.box_rect().getRect(), (6.0, 6.0, 88.0, 28.0))
        plain = self.track(Checkbox("x", "toggle"))
        t, r, b, left = plain.margins
        toggle = self.track(Toggle("x", "toggle"))
        self.assertEqual(toggle.sizeHint().width(), plain.sizeHint().width() - left - r + 12)
        host = self.track(QWidget())
        column = QVBoxLayout(host)
        column.addWidget(Toggle("x", "toggle"))
        self.assertGreater(column.sizeHint().width(), 12)

    def test_a_method_of_the_class_itself_and_super(self):
        class Wider(Checkbox):
            def margins(self):
                t, r, b, left = super().margins()       # as with the method of 0.15.0
                return (t, r + 10, b, left)

        class More(BoxWidget):
            def margins(self):
                return tuple(v + 2 for v in super().margins())

        w = self.track(Wider("x", "toggle"))
        plain = self.track(Checkbox("x", "toggle"))
        self.assertEqual(w.margins, (*plain.margins[:1], plain.margins[1] + 10, *plain.margins[2:]))
        self.assertEqual(w.sizeHint().width(), plain.sizeHint().width() + 10)
        self.assertEqual(self.track(More()).margins, (2, 2, 2, 2))

        class Again(Wider):                              # a class of a class of the application
            pass
        self.assertEqual(self.track(Again("x", "toggle")).margins, w.margins)

    def test_what_a_component_or_an_application_sets_wins(self):
        class Bar(Six, Progress):                       # Progress sets its own in __init__
            pass
        self.assertEqual(self.track(Bar(40, "x")).margins, Progress(40, "x").margins)
        w = self.track(Checkbox("x", "toggle"))
        w.margins = (1, 2, 3, 4)
        self.assertEqual((w.margins, w.ink_margins()), ((1, 2, 3, 4),) * 2)
        self.assertEqual(self.track(Checkbox("x")).margins, (0, 0, 0, 0))   # (of that one alone)

    def test_the_components_that_had_a_tuple_have_it(self):
        for w in (Dropdown(["a"]), Label("x"), Progress(40, "x")):
            self.assertIsInstance(self.track(w).margins, tuple)
            self.assertEqual(len(w.margins), 4)


if __name__ == "__main__":
    unittest.main()
