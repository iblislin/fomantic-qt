# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""What a screen reader gets from the components (``fomantic_qt._accessible``)."""

import gc
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import QApplication, QCheckBox, QWidget

from fomantic_qt import checkbox
from fomantic_qt.checkbox import Checkbox, CheckState
from tests.qt_cleanup import QtCleanup

ROOT = Path(__file__).resolve().parent.parent
Role, Text = QAccessible.Role, QAccessible.Text


def ask(widget):
    return QAccessible.queryAccessibleInterface(widget)


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()


class CheckboxTest(Base):
    """#102: the dash is "mixed", as for a ``QCheckBox``."""

    def same_as_qt(self, ours: Checkbox, qt: QCheckBox):
        a, b = ask(ours), ask(qt)
        self.assertEqual(a.role(), b.role())
        for name in ("checkable", "checked", "checkStateMixed", "disabled", "focusable", "invisible", "pressed"):
            self.assertEqual(getattr(a.state(), name), getattr(b.state(), name), name)
        for kind in (Text.Name, Text.Description, Text.Accelerator):
            self.assertEqual(a.text(kind), b.text(kind))
        self.assertEqual(a.actionInterface().actionNames(), b.actionInterface().actionNames())

    def test_each_state_is_that_of_a_qcheckbox(self):
        for variant in checkbox.VARIANTS:
            for enabled in (True, False):
                ours, qt = self.shown(Checkbox("Text", variant)), self.shown(QCheckBox("Text"))
                qt.setFocusPolicy(ours.focusPolicy())
                for w in (ours, qt):
                    w.setEnabled(enabled)
                    w.setAccessibleDescription("more")
                for state in (CheckState.Unchecked, CheckState.PartiallyChecked, CheckState.Checked):
                    with self.subTest(variant, enabled=enabled, state=state):
                        ours.setCheckState(state)
                        qt.setCheckState(state)
                        self.same_as_qt(ours, qt)

    def test_the_name_is_the_text_until_the_program_gives_one(self):
        w = self.track(Checkbox("Text"))
        w.setText("Another")
        self.assertEqual(ask(w).text(Text.Name), "Another")
        w.setAccessibleName("Name")
        self.assertEqual(ask(w).text(Text.Name), "Name")

    def test_the_actions_work(self):
        w = self.track(Checkbox("Text"))
        clicks = []
        w.clicked.connect(lambda: clicks.append(1))
        actions = ask(w).actionInterface()
        w.setCheckState(CheckState.PartiallyChecked)
        actions.doAction(actions.toggleAction())
        self.assertEqual((w.checkState(), clicks), (CheckState.Checked, []))
        actions.doAction(actions.toggleAction())
        self.assertEqual(w.checkState(), CheckState.Unchecked)
        w.setEnabled(False)
        actions.doAction(actions.toggleAction())
        self.assertEqual(w.checkState(), CheckState.Unchecked)

    def test_a_change_of_the_dash_sends_an_event(self):
        w = self.track(Checkbox("Text"))
        sent = []

        def update(event):
            if event.type() == QAccessible.Event.StateChanged:
                sent.append((event.object() is w, bool(event.changedStates().checkStateMixed)))
        with mock.patch.object(checkbox.QAccessible, "updateAccessibility", update):
            for state, events in ((CheckState.PartiallyChecked, 1), (CheckState.PartiallyChecked, 0),
                                  (CheckState.Unchecked, 1), (CheckState.PartiallyChecked, 1),
                                  (CheckState.Checked, 1), (CheckState.PartiallyChecked, 1)):
                w.setCheckState(state)
                self.assertEqual(sent, [(True, True)] * events, state)
                sent.clear()
            w.toggle()
            self.assertEqual(sent, [(True, True)])


class FactoryTest(Base):
    def test_other_widgets_keep_the_answer_of_qt(self):
        self.track(Checkbox("Text"))
        self.assertEqual(ask(self.track(QWidget())).role(), Role.Client)
        self.assertEqual(ask(self.track(QCheckBox())).role(), Role.CheckBox)

    def test_a_widget_can_die_before_or_after_the_question(self):
        """In a process of its own, with freed memory overwritten: the program ends with 0."""
        script = """
import gc
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import QApplication, QWidget
from fomantic_qt.checkbox import Checkbox
app = QApplication([])
QAccessible.setActive(True)
for n in range(400):
    top = QWidget()
    w = Checkbox("a", parent=top)
    if n % 2:
        top.show()
    if n % 3:
        interface = QAccessible.queryAccessibleInterface(w)
        interface.state(), interface.text(QAccessible.Text.Name)
        del interface
    if n % 5 == 0:
        w.setParent(None)
        del w
    elif n % 5 == 1:
        top.deleteLater()
    elif n % 5 == 2:
        cycle = [top]
        cycle.append(cycle)
        del cycle
    top = w = None
    if n % 20 == 0:
        gc.collect()
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
print("end")
"""
        done = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True,
                              env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "MALLOC_PERTURB_": "165"})
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "end"), done.stderr)
        self.assertNotIn("Error", done.stderr)

    def test_an_interface_does_not_keep_its_widget(self):
        import weakref
        w = Checkbox("Text")
        ask(w)
        gone = weakref.ref(w)
        del w
        gc.collect()
        QApplication.processEvents()
        self.assertIsNone(gone())


if __name__ == "__main__":
    unittest.main()
