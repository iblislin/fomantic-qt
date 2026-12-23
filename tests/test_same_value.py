# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Nothing changed: no new layout (#54).

``updateGeometry()`` in one widget lays out all of its parents again, so a setter that gets the value
it already has must not call it, and a page at rest asks for no layout at all."""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtWidgets import QVBoxLayout, QWidget

from fomantic_qt.button import Button, LabeledButton
from fomantic_qt.dropdown import Dropdown, DropdownItem
from fomantic_qt.form import FormField
from fomantic_qt.input import Input
from fomantic_qt.label import Label
from tests.qt_cleanup import QtCleanup


class Requests(QObject):
    """Counts the LayoutRequests of the widgets it watches."""

    seen = 0

    def eventFilter(self, _watched, event) -> bool:  # noqa: N802
        self.seen += event.type() == QEvent.Type.LayoutRequest
        return False


class SameValueTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def page(self, *widgets) -> tuple[QWidget, Requests]:
        host = self.track(QWidget())
        column = QVBoxLayout(host)
        for w in widgets:
            column.addWidget(w)
        host.show()
        self.spin()
        requests = Requests(host)
        for w in (host, *host.findChildren(QWidget)):
            w.installEventFilter(requests)
        return host, requests

    @staticmethod
    def spin(passes: int = 6) -> None:
        for _ in range(passes):
            QCoreApplication.processEvents()

    def test_a_setter_with_the_value_it_has_starts_no_layout(self):
        for name, make, change in (
                ("label", lambda: Label("A"), Label.set_text),
                ("labeled button", lambda: LabeledButton("A", "A"), LabeledButton.set_text),
                ("its label", lambda: LabeledButton("A", "A"), LabeledButton.set_label),
                ("button", lambda: Button("A"), Button.setText),
                ("input", lambda: Input(label="A"), Input.set_label),
                ("prompt", lambda: FormField("L", error=True, prompt="A", width=200),
                 lambda w, text: w.set_error(True, text if text == "A" else text * 30)),
                ("items", lambda: Dropdown([DropdownItem("A", "A", tooltip="t"), "b"]),
                 lambda w, text: w.set_items([DropdownItem(text, "A", tooltip="t"), "b"]))):
            with self.subTest(name):
                w = make()
                _host, requests = self.page(w)
                change(w, "A")
                self.spin()
                self.assertEqual(requests.seen, 0)
                change(w, "Other")                              # the control
                self.spin()
                self.assertGreater(requests.seen, 0)

    def test_the_same_error_after_another_change_still_has_the_new_lines(self):
        """The prompt wraps: with another width it needs another height, whatever was set before."""
        text = "The address must have a street, a number, a town and a country"
        f = FormField("Address", error=True, prompt=text, width=None)
        host, requests = self.page(f)
        heights, lines = [], []
        for width in (600, 200, 600):
            host.resize(width, 400)
            f.set_error(True, text)
            self.spin()
            heights.append(f.heightForWidth(f.width()))
            lines.append(len(f.prompt_lines()))
            self.assertGreaterEqual(f.height(), heights[-1])
        self.assertGreater(lines[1], lines[0])
        self.assertGreater(heights[1], heights[0])
        self.assertEqual((heights[2], lines[2]), (heights[0], lines[0]))
        # and a prompt that goes away or comes back is no equal value
        requests.seen = 0
        f.set_error(False)
        self.spin()
        self.assertGreater(requests.seen, 0)
        self.assertLess(f.heightForWidth(f.width()), heights[2])
        f.set_error(True, text)
        self.spin()
        self.assertEqual(f.heightForWidth(f.width()), heights[2])

    def test_an_item_that_the_caller_changed_is_another_one(self):
        items = [DropdownItem("A", "a"), DropdownItem("B", "b")]
        d = self.track(Dropdown(items, value="b"))
        items[0].text = "Other"
        d.set_items(items)
        self.assertEqual((d._items[0].text, d.value()), ("Other", "b"))
        d.set_items(items, "a")             # the same items, but another choice
        self.assertEqual(d.value(), "a")

    def test_a_page_of_fields_at_rest_starts_no_layout(self):
        fields = [FormField(f"The label of field {i}", width=None) for i in range(8)]
        host, requests = self.page(*fields)
        self.spin(50)
        self.assertEqual(requests.seen, 0)
        host.hide()
        host.show()
        self.spin()
        self.assertEqual(requests.seen, 0)
