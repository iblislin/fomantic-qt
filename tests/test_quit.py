# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""No component keeps the application alive (issue #68).

``QApplication.quit()`` asks the top-level windows one after the other to close and gives up at the
first that refuses. Each scene runs the real event loop in a process of its own, with a watchdog
that ends a loop which ``quit()`` did not end."""

import unittest

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from fomantic_qt import popup
from fomantic_qt.calendar import CalendarField
from tests.qt_cleanup import QtCleanup
from tests.test_alive import run

PRELUDE = """
import os, sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget
app = QApplication([])
asked = []

class Window(QWidget):
    def __init__(self, name):
        super().__init__()
        self.setObjectName(name)
        self.resize(500, 400)
    def closeEvent(self, event):
        super().closeEvent(event)
        asked.append(self.objectName())

def quit_when(ready):
    # The watchdog counts from the call of quit(), so a slow start is not a failure.
    def poll():
        if ready():
            timer.stop()
            QTimer.singleShot(3000, lambda: app.exit(3))
            app.quit()
    timer = QTimer()
    timer.timeout.connect(poll)
    timer.start(5)
    QTimer.singleShot(60000, lambda: app.exit(4))
    code = app.exec()
    print("exit", code, *asked, flush=True)
    os._exit(0)      # nothing here is about the teardown of the interpreter
"""

# Qt asks the windows in the order of `topLevelWidgets()`, which does not follow from their
# creation: make new ones until the order is the wanted one. The window `other` comes last, so a
# popup that refuses always leaves a window open.
TOP_LEVEL = """
from fomantic_qt.popup import Popup

class Asked(Popup):
    def closeEvent(self, event):
        super().closeEvent(event)
        asked.append("popup")

kept = []
for _ in range(2000):
    owner, other = Window("owner"), Window("other")
    target = QWidget(owner)
    target.setGeometry(150, 150, 80, 30)
    pop = Asked(target, "Tip", on=ON, top_level=True)
    kept.append((owner, other, pop))
    order = [w.objectName() or "popup" for w in app.topLevelWidgets() if w in (owner, other, pop)]
    if order == ORDER:
        break
else:
    sys.exit("the wanted order did not come up")
owner.show()
other.show()
pop.show_popup()
quit_when(lambda: pop.phase() == PHASE)
"""

CREATED = """
from fomantic_qt.popup import Popup
windows = {}
for name in ORDER:
    windows[name] = Window(name)
    windows[name].show()
target = QWidget(windows["owner"])
target.setGeometry(150, 150, 80, 30)
target.show()
pop = Popup(target, "Tip", on=ON, top_level=True)
pop.show_popup()
quit_when(lambda: pop.phase() == PHASE)
"""

# Each scene leaves `ready`; `win` is an ordinary window that owns the component, or the component
# is itself the window.
COMPONENTS = {
    "child popup": """
from fomantic_qt.popup import Popup
target = QWidget(win)
target.setGeometry(150, 150, 80, 30)
c = Popup(target, "Tip", on="click")
win.show()
c.show_popup()
ready = lambda: c.phase() == "shown"
""",
    "calendar": """
from fomantic_qt.calendar import CalendarField
c = CalendarField(parent=win)
win.show()
c.show_popup()
ready = lambda: c.popup.phase() == "shown"
""",
    "calendar window": """
from fomantic_qt.calendar import CalendarField
c = CalendarField()
c.resize(500, 400)
c.show()
c.show_popup()
ready = lambda: c.popup.phase() == "shown"
""",
    "dropdown": """
from fomantic_qt.dropdown import Dropdown
c = Dropdown(["One", "Two"], parent=win)
win.show()
c.open()
ready = c.is_open
""",
    "dropdown window": """
from fomantic_qt.dropdown import Dropdown
c = Dropdown(["One", "Two"])
c.show()
c.open()
ready = c.is_open
""",
    "modal": """
from fomantic_qt.modal import Modal
c = Modal(win, "Delete file", "Sure?", [], "tiny")
win.show()
c.show_modal()
ready = lambda: c.phase() == "shown"
""",
    "flyout": """
from fomantic_qt.flyout import FlyoutContext
c = FlyoutContext(win, "left", "Flyout", "Flyout content.", [])
c.resize(500, 400)
win.show()
c.toggle_flyout()
ready = lambda: c.flyout.isVisible()
""",
    "flyout window": """
from fomantic_qt.flyout import Flyout
c = Flyout()
c.show()
ready = c.isVisible
""",
    "toast": """
from fomantic_qt.toast import Toast
c = Toast(428, 330, "top right", parent=win)
win.show()
c.show_toast("Saved.", "Saved", "success", display_time=0)
ready = c.isVisible
""",
    "toast window": """
from fomantic_qt.toast import Toast
c = Toast(428, 330, "top right")
c.show()
c.show_toast("Saved.", "Saved", "success", display_time=0)
ready = c.isVisible
""",
    "nag window": """
from fomantic_qt.nag import Nag
c = Nag("We use cookies", width=368)
c.show()
ready = c.isVisible
""",
    "accordion window": """
from fomantic_qt.accordion import Accordion
c = Accordion([("Title", "Content")])
c.show()
ready = c.isVisible
""",
    "progress window": """
from fomantic_qt.contrib.centered_progress import CenteredProgress
c = CenteredProgress(40, active=True)
c.show()
ready = c.isVisible
""",
    "striped progress window": """
from fomantic_qt.contrib.striped_progress import StripedProgress
c = StripedProgress(40, active=True)
c.show()
ready = c.isVisible
""",
    "download window": """
from fomantic_qt.contrib.download import DownloadRow
c = DownloadRow()
c.show()
ready = c.isVisible
""",
}


class QuitTest(unittest.TestCase):
    def quits(self, code: str) -> list[str]:
        done = run(PRELUDE + code)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        words = done.stdout.split()
        self.assertEqual(words[:2], ["exit", "0"], done.stdout + done.stderr)
        return words[2:]

    def test_a_popup_that_is_a_window_in_each_order(self):
        orders = (["popup", "owner", "other"], ["owner", "popup", "other"])
        for on in popup.TRIGGERS:
            for phase in ("in", "shown"):
                for order in orders:
                    with self.subTest(on=on, phase=phase, order=order):
                        asked = self.quits(f"ON, PHASE, ORDER = {on!r}, {phase!r}, {order!r}\n"
                                           + TOP_LEVEL)
                        self.assertEqual(asked, order)      # each one time, in this order

    def test_two_windows_in_both_creation_orders(self):
        for on in popup.TRIGGERS:
            for order in (("owner", "other"), ("other", "owner")):
                with self.subTest(on=on, order=order):
                    self.quits(f"ON, PHASE, ORDER = {on!r}, 'shown', {order!r}\n" + CREATED)

    def test_the_other_components(self):
        for name, scene in COMPONENTS.items():
            with self.subTest(name):
                self.quits("win, other = Window('win'), Window('other')\nother.show()\n"
                           + scene + "quit_when(ready)\n")


class CloseTest(QtCleanup):
    """An accepted close leaves the popup as the end of a fade-out does."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        self.win = self.track(QWidget())
        self.win.resize(500, 400)
        self.target = QWidget(self.win)
        self.target.setGeometry(150, 150, 80, 30)
        self.win.show()

    def popup(self, **options):
        pop = self.track(popup.Popup(self.target, "Tip", **options))
        pop.seen = []
        pop.phaseChanged.connect(pop.seen.append)
        return pop

    def finish(self, pop):
        for a in pop.animations():
            a.setCurrentTime(a.duration())

    def each(self, check):
        """Call ``check(popup)`` for an open popup of each kind, in each visible phase."""
        for on in popup.TRIGGERS:
            for top_level in (True, False):
                for phase in ("in", "shown", "out"):
                    with self.subTest(on=on, top_level=top_level, phase=phase):
                        pop = self.popup(on=on, top_level=top_level)
                        self.assertTrue(pop.show_popup())
                        if phase != "in":
                            self.finish(pop)
                        if phase == "out":
                            pop.hide_popup()
                        self.assertEqual(pop.phase(), phase)
                        check(pop)

    def test_the_close_is_accepted_and_hides_at_once(self):
        def check(pop):
            self.assertTrue(pop.close())
            self.assertEqual((pop.phase(), pop.state()), ("hidden", "hidden"))
            self.assertFalse(pop.isVisible())
            self.assertEqual(pop.frame_values(),
                             {"opacity": "1", "transform": "matrix(1, 0, 0, 1, 0, 0)"})
        self.each(check)

    def test_the_animation_and_the_timers_stop(self):
        def check(pop):
            pop._show_timer.start(10000)
            pop._hide_timer.start(10000)
            pop.close()
            self.assertEqual(pop.animations()[0].state(), popup.QVariantAnimation.State.Stopped)
            self.assertFalse(pop._show_timer.isActive())
            self.assertFalse(pop._hide_timer.isActive())
        self.each(check)

    def test_the_application_filter_goes(self):
        for phase in ("in", "shown"):
            with self.subTest(phase):
                seen = []

                class Watched(popup.Popup):
                    def eventFilter(self, obj, event):
                        seen.append(obj)
                        return super().eventFilter(obj, event)

                other = QWidget(self.win)       # neither the target nor the content
                pop = self.track(Watched(self.target, "Tip", on="click", top_level=True))
                pop.show_popup()
                if phase == "shown":
                    self.finish(pop)
                other.setObjectName("one")
                other.resize(20, 20)
                other.show()
                self.assertIn(other, seen)      # the control: it sees the events of all widgets
                pop.close()
                seen.clear()
                other.hide()
                other.show()
                self.assertEqual(seen, [])

    def test_the_phase_is_announced_one_time(self):
        def check(pop):
            pop.seen.clear()
            states = []
            pop.phaseChanged.connect(lambda _p: states.append((pop.phase(), pop.isVisible())))
            pop.close()
            QTest.qWait(1)
            self.assertEqual(pop.seen, ["hidden"])
            self.assertEqual(states, [("hidden", False)])
        self.each(check)

    def test_it_can_be_shown_again_with_its_widget(self):
        for top_level in (True, False):
            for phase in ("in", "shown"):
                with self.subTest(top_level=top_level, phase=phase):
                    content = QWidget()
                    content.setMinimumSize(60, 30)
                    pop = self.popup(on="click", top_level=top_level, widget=content)
                    pop.show_popup()
                    if phase == "shown":
                        self.finish(pop)
                        self.assertTrue(content.isVisible())
                    pop.close()
                    self.assertTrue(content.isHidden())
                    pop.seen.clear()
                    self.assertTrue(pop.show_popup())
                    self.assertTrue(pop.isVisible())
                    self.assertEqual(pop.phase(), "in")
                    self.finish(pop)
                    self.assertEqual(pop.phase(), "shown")
                    self.assertTrue(content.isVisible())
                    self.assertEqual(pop.seen, ["in", "shown"])
                    pop.hide_popup()
                    self.finish(pop)
                    self.assertEqual((pop.phase(), pop.isVisible()), ("hidden", False))

    def test_a_listener_cannot_show_it_during_the_close(self):
        # Qt hides the window after closeEvent: the popup would say "in" and be invisible.
        pop = self.popup(top_level=True)
        pop.show_popup()
        answers = []
        pop.phaseChanged.connect(lambda phase: phase == "hidden"
                                 and answers.append(pop.show_popup()))
        pop.close()
        self.assertEqual((answers, pop.phase(), pop.isVisible()), ([False], "hidden", False))
        self.assertTrue(pop.show_popup())

    def test_a_hidden_popup_announces_nothing(self):
        pop = self.popup(top_level=True)
        self.assertTrue(pop.close())
        self.assertEqual(pop.seen, [])

    def test_the_triggers_of_the_popup_still_fade(self):
        for top_level in (True, False):
            with self.subTest("escape", top_level=top_level):
                pop = self.popup(on="click", top_level=top_level)
                pop.show_popup()
                self.finish(pop)
                QTest.keyClick(pop, Qt.Key.Key_Escape)
                self.assertEqual((pop.phase(), pop.isVisible()), ("out", True))
                self.finish(pop)
            with self.subTest("leave", top_level=top_level):
                pop = self.popup(top_level=top_level)
                pop.show_popup()
                self.finish(pop)
                pop._end()
                phases = []
                pop.phaseChanged.connect(lambda p, pop=pop, phases=phases:
                                         phases.append((p, pop.isVisible())))
                for _ in range(500):            # the module's delay, then the 200 ms animation
                    if pop.phase() == "hidden":
                        break
                    QTest.qWait(10)
                self.assertEqual(phases, [("out", True), ("hidden", False)])
                self.finish(pop)
        with self.subTest("click outside"):     # (Qt itself closes a `Qt.Popup` window: below)
            pop = self.popup(on="click")
            pop.show_popup()
            self.finish(pop)
            QTest.mousePress(self.win, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
            self.assertEqual((pop.phase(), pop.isVisible()), ("out", True))
            self.finish(pop)

    def test_a_click_on_the_target_does_not_open_a_window_popup_again(self):
        # Qt gives a press outside a `Qt.Popup` window to the popup and closes it there. The
        # release can reach the target, whose click toggles: only the phase "out" stops it.
        pop = self.popup(on="click", top_level=True)
        pop.show_popup()
        self.finish(pop)
        on_target = self.target.mapToGlobal(QPointF(40, 28))
        where = pop.mapFromGlobal(on_target).toPoint()
        self.assertFalse(pop.rect().contains(where))
        QTest.mousePress(pop, Qt.MouseButton.LeftButton, pos=where)
        self.assertEqual((pop.phase(), pop.isVisible()), ("out", False))
        QTest.mouseRelease(self.target, Qt.MouseButton.LeftButton, pos=QPoint(40, 28))
        self.assertEqual(pop.phase(), "out")
        self.finish(pop)
        self.assertEqual((pop.phase(), pop.isVisible()), ("hidden", False))

    def test_the_calendar_field_follows_the_close_of_its_popup(self):
        field = CalendarField(parent=self.win)
        field.show()
        field.show_popup()
        self.finish(field.popup)
        self.assertTrue(field.popup.close())
        self.assertFalse(field.is_open())
        self.assertFalse(field.input.field.hasFocus())
        field.show_popup()
        self.assertTrue(field.is_open())


if __name__ == "__main__":
    unittest.main()
