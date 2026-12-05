# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A fake component for the tier 4 tests: own markup, two observables, one part.

Its markup is written here from Fomantic's class names (``ui checkbox``,
``ui input``) and checked against the pinned dist CSS by the gallery, which is
exactly the own-markup path a real component would use. The Qt side is a
plain QCheckBox / QLineEdit; nothing in ``fomantic_qt`` is involved.
"""

from __future__ import annotations

from harness.component import Component, Observable, Specimen

MARKUP = """
<div class="ui checkbox"><input type="checkbox"><label>Fake</label></div>
<div class="ui input"><input type="text"></div>
"""


class FakeComponent(Component):
    def specimens(self):
        found = self.extract()
        return [
            Specimen(id="fake-check", variant="check", tag=found["check"].tag,
                     classes=self.wanted["check"], inner_html=found["check"].inner_html,
                     text=found["check"].text, states=("default",)),
            Specimen(id="fake-text", variant="text", tag=found["text"].tag,
                     classes=self.wanted["text"], inner_html=found["text"].inner_html,
                     text="", states=("default",)),
        ]

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from PySide6.QtWidgets import QCheckBox, QLineEdit
        w = QCheckBox(specimen.text, parent) if specimen.variant == "check" else QLineEdit(parent)
        w.resize(w.sizeHint())
        return w

    def qt_activated(self, widget):
        from PySide6.QtWidgets import QCheckBox
        return widget.clicked if isinstance(widget, QCheckBox) else widget.returnPressed

    def qt_part_at(self, widget, part):
        from PySide6.QtWidgets import QStyle, QStyleOptionButton
        if part != "box":
            return super().qt_part_at(widget, part)
        opt = QStyleOptionButton()
        widget.initStyleOption(opt)
        r = widget.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, opt, widget)
        return widget, r.center()

    def qt_checked(self, widget):
        return widget.isChecked()

    def qt_value(self, widget):
        return widget.text()


def make(**over) -> FakeComponent:
    kw = dict(
        name="fake-tier4", fomantic_type="module", fomantic_name="checkbox",
        markup=MARKUP, wanted={"check": "ui checkbox", "text": "ui input"},
        css=("reset", "site", "checkbox", "input"), viewport=(300, 160),
        scenario_parts={"box": "input"},
        observables=(
            Observable("checked", js="el.querySelector('input').checked", qt="qt_checked"),
            Observable("value", js="el.querySelector('input').value", qt="qt_value"),
        ),
    )
    kw.update(over)
    return FakeComponent(**kw)
