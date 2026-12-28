# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A subclass with a ``style_now()`` of its own (#106).

Some constructors ask for the style: the size and the first colours come from it. So the style of a
subclass counts from the start, and the subclass must set the attributes that it needs before
``super().__init__()``. ``docs/api.md`` says so. A class that is not in ``ASK`` must not ask: then both
orders work, as for ``Segment`` (``SubclassTest`` in ``test_segment_colour.py``)."""

import importlib
import inspect
import pkgutil
import unittest
from dataclasses import replace

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

import fomantic_qt
from fomantic_qt import breadcrumb
from fomantic_qt.button import Button
from tests.qt_cleanup import QtCleanup

ARGS = {"Emoji": ("smile",), "Flag": ("tw",), "Icon": ("search",), "NumberInput": (0, 100, 1),
        "Breadcrumb": ([breadcrumb.Section("Here")],),
        **{name: () for name in ("Input", "Progress", "CenteredProgress", "StripedProgress", "FilePathField")}}
ASK = {"Checkbox", "Emoji", "Flag", "FormField", "InlineFormField", "Icon", "Input", "Label", "NumberInput",
       "Progress", "Statistic", "CenteredProgress", "FilePathField", "StripedProgress"}
# (not to be subclassed by a program: ``GlyphBox`` is the base of two, and ``_Line`` is private)
LEFT_OUT = {"GlyphBox", "_Line"}


def classes() -> dict[str, type]:
    found = {}
    for module in pkgutil.walk_packages(fomantic_qt.__path__, "fomantic_qt."):
        for name, cls in vars(importlib.import_module(module.name)).items():
            if inspect.isclass(cls) and issubclass(cls, QWidget) and hasattr(cls, "style_now") \
                    and cls.__module__ == module.name and name not in LEFT_OUT:
                found[name] = cls
    return found


class OrderTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, cls: type, name: str) -> QWidget:
        if name in ("CalendarPopup", "Popup"):
            target = self.track(Button("Target"))
            if name == "CalendarPopup":
                from fomantic_qt.calendar import CalendarField
                target = self.track(CalendarField())
            return self.track(cls(target))
        if name == "Reveal":
            return self.track(cls(QWidget(), QWidget()))
        return self.track(cls(*ARGS.get(name, ("Text",))))

    def test_these_constructors_ask_for_the_style_and_no_others(self):
        asked = set()
        for name, cls in classes().items():
            def style_now(self, _cls=cls, _name=name):
                if "ready" not in self.__dict__:
                    asked.add(_name)
                return _cls.style_now(self)

            def init(self, *args, _cls=cls):
                _cls.__init__(self, *args)
                self.ready = True
            with self.subTest(name):
                self.make(type(f"My{name}", (cls,), {"style_now": style_now, "__init__": init}), name)
        self.assertEqual(asked, ASK)

    def test_an_attribute_that_is_set_first_is_there(self):
        for name, cls in classes().items():
            def init(self, *args, _cls=cls):
                self.used = 0           # before the constructor of the library
                _cls.__init__(self, *args)

            def style_now(self, _cls=cls):
                self.used += 1
                return _cls.style_now(self)
            with self.subTest(name):
                w = self.make(type(f"My{name}", (cls,), {"style_now": style_now, "__init__": init}), name)
                w.style_now()
                self.assertGreater(w.used, 1 if name in ASK else 0)

    def test_the_style_of_the_subclass_counts_from_the_start(self):
        """What a repair that asks for the style later would take away from the subclasses of today."""
        from fomantic_qt.label import Label

        class Tinted(Label):
            def __init__(self, text: str, tint: str):
                self.tint = QColor(tint)
                super().__init__(text)

            def style_now(self):
                s = super().style_now()
                return replace(s, box=replace(s.box, background=self.tint))
        w = self.track(Tinted("Text", "#123456"))
        w.resize(w.sizeHint())
        self.assertEqual(w.grab().toImage().pixelColor(4, 2).name(), "#123456")


if __name__ == "__main__":
    unittest.main()
