# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form.FormField follows a later change of the size of its control or of a widget in
its label row (issue #49): the parent layout is told, so it does not keep a stale height."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication, QLabel, QSizePolicy, QVBoxLayout, QWidget

from fomantic_qt import form
from fomantic_qt.label import Label


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def host_with(self, field):
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(field)
        lay.addStretch(1)
        host.resize(400, 600)
        host.show()
        self.addCleanup(host.deleteLater)
        QApplication.processEvents()
        return host, lay


class ControlTest(Base):
    def make_control(self):
        ctl = QWidget()
        inner = QVBoxLayout(ctl)
        inner.setContentsMargins(0, 0, 0, 0)
        first = QLabel("one")
        first.setFixedHeight(30)
        inner.addWidget(first)
        return ctl, inner

    def test_a_child_added_to_the_control_reaches_the_parent_layout(self):
        # the issue's repro: the field's hint is right, the parent layout was never told
        ctl, inner = self.make_control()
        field = form.FormField("Name", width=None, control=ctl)
        host, lay = self.host_with(field)
        before = (field.sizeHint().height(), lay.sizeHint().height(), field.height())
        extra = QLabel("two")
        extra.setFixedHeight(60)
        inner.addWidget(extra)
        ctl.updateGeometry()
        QApplication.processEvents()
        QApplication.processEvents()
        grown = field.sizeHint().height() - before[0]
        self.assertGreaterEqual(grown, 60)                          # the control's hint grew
        self.assertEqual(lay.sizeHint().height(), before[1] + grown)         # was stale
        self.assertEqual(host.minimumSizeHint().height(), lay.minimumSize().height())
        self.assertGreaterEqual(field.height(), before[2] + grown)
        self.assertEqual(ctl.geometry().height(), field.height() - 24)

    def test_the_layout_of_the_control_alone_is_enough(self):
        # no explicit updateGeometry(): the control's own layout asks for a new layout
        ctl, inner = self.make_control()
        field = form.FormField("Name", width=None, control=ctl)
        host, lay = self.host_with(field)
        before = lay.sizeHint().height()
        extra = QLabel("two")
        extra.setFixedHeight(60)
        inner.addWidget(extra)
        QApplication.processEvents()
        self.assertGreaterEqual(lay.sizeHint().height(), before + 60)

    def test_a_control_that_changes_its_own_hint_reaches_the_layout(self):
        ctl = QLabel("one")
        field = form.FormField("Name", width=None, control=ctl)
        host, lay = self.host_with(field)
        before = lay.sizeHint().height()
        ctl.setText("one\ntwo\nthree")              # a QLabel calls updateGeometry() itself
        QApplication.processEvents()
        self.assertGreater(lay.sizeHint().height(), before)

    def test_a_fixed_width_field_follows_the_control_too(self):
        ctl, inner = self.make_control()
        field = form.FormField("Name", width=300, control=ctl)
        host, lay = self.host_with(field)
        before = lay.sizeHint().height()
        extra = QLabel("two")
        extra.setFixedHeight(60)
        inner.addWidget(extra)
        ctl.updateGeometry()
        QApplication.processEvents()
        self.assertGreaterEqual(lay.sizeHint().height(), before + 60)

    def test_the_height_for_width_of_the_control_changing_reaches_the_layout(self):
        class Wrap(QWidget):
            rows = 1

            def __init__(self):
                super().__init__()
                policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
                policy.setHeightForWidth(True)
                self.setSizePolicy(policy)

            def sizeHint(self):
                return QSize(300, 38 * self.rows)

            def minimumSizeHint(self):
                return QSize(100, 38)

            def heightForWidth(self, w):
                return 38 * self.rows

        ctl = Wrap()
        field = form.FormField("Name", width=None, control=ctl)
        host, lay = self.host_with(field)
        before = lay.sizeHint().height()
        ctl.rows = 3
        ctl.updateGeometry()
        QApplication.processEvents()
        self.assertEqual(lay.sizeHint().height(), before + 76)
        self.assertEqual(lay.heightForWidth(400), 24 + 3 * 38)


class LabelWidgetTest(Base):
    def test_a_label_widget_that_changes_its_size_reaches_the_layout(self):
        badge = Label("Needs restart", basic=True)
        field = form.FormField("Name", width=None)
        field.add_label_widget(badge, "after")
        host, lay = self.host_with(field)
        before = lay.sizeHint().height()
        badge.setFixedHeight(60)                      # a taller badge: a taller row
        badge.updateGeometry()
        QApplication.processEvents()
        self.assertGreater(lay.sizeHint().height(), before)
        self.assertEqual(field.sizeHint().height(), lay.sizeHint().height())

    def test_a_label_widget_changing_its_text_moves_what_follows_it(self):
        badge = Label("Short", basic=True)
        end = Label("End", basic=True)
        field = form.FormField("Name", width=None)
        field.add_label_widget(badge, "after")
        field.add_label_widget(end, "after")
        host, lay = self.host_with(field)
        x = end.geometry().x()
        badge.set_text("A much longer badge text")
        QApplication.processEvents()
        self.assertGreater(end.geometry().x(), x)

    def test_a_removed_widget_is_not_watched_any_more(self):
        badge = Label("x", basic=True)
        field = form.FormField("Name", width=None)
        field.add_label_widget(badge, "after")
        field.remove_label_widget(badge)
        host, lay = self.host_with(field)
        before = lay.sizeHint().height()
        badge.setFixedHeight(80)
        badge.updateGeometry()
        QApplication.processEvents()
        self.assertEqual(lay.sizeHint().height(), before)
        badge.deleteLater()


if __name__ == "__main__":
    unittest.main()
