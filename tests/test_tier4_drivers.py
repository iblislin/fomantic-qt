# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The new tier 4 steps and observables on the REAL drivers (Playwright + Qt).

Slower than the other tests (a few seconds): each case launches Chromium.
Skipped when the pinned reference is not installed.
"""

import tempfile
import textwrap
import unittest
from pathlib import Path

from harness import paths

HAVE_REFERENCE = paths.FOMANTIC.exists()


def _scenario(text: str) -> Path:
    d = Path(tempfile.mkdtemp(prefix="fqt-t4-"))
    p = d / "s.yaml"
    p.write_text(textwrap.dedent(text))
    return p


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class FakeComponentEndToEnd(unittest.TestCase):
    """Own markup + declared observables + every new step, both sides."""

    SCENARIO = """
        fixture:
          c: {specimen: fake-check}
          t: {specimen: fake-text}
        steps:
          - expect: {focused: null, hovered: null, checked: {c: false}, value: {t: ""}}
          - hover: c
          - expect: {hovered: c}
          - click: {target: c, part: box}
          - expect: {checked: {c: true}, focused: c, clicks: {c: 1}}
          - press: Space
          - expect: {checked: {c: false}}
          - press: Tab
          - expect: {focused: t}
          - type: "abc"
          - press: Home
          - type: "X"
          - press: End
          - type: "Y"
          - press: ArrowLeft
          - type: "Z"
          - press: Backspace
          - press: Escape
          - wait_animation
          - expect: {focused: t, value: {t: "XabcY"}}
          - press: Shift+Tab
          - expect: {focused: c}
        """

    def _run(self, text):
        from harness import browser_driver, tier4_scenarios
        from tests import fake_component
        comp = fake_component.make()
        return tier4_scenarios.run_file(comp, _scenario(text),
                                        lambda: browser_driver.open_gallery(comp))

    def test_every_checkpoint_equal_on_both_sides(self):
        r = self._run(self.SCENARIO)
        failing = [(row["step"], row["browser"], row["qt"]) for row in r["rows"]
                   if not row["pass"]]
        self.assertEqual(failing, [])
        self.assertTrue(r["pass"])
        self.assertEqual(len(r["rows"]), 7)

    def test_a_wrong_observable_expectation_fails(self):
        # Same run, one declared observable expected wrong: must FAIL, with
        # both sides reporting the real value.
        r = self._run(self.SCENARIO.replace('value: {t: "XabcY"}', 'value: {t: "XabcZY"}'))
        self.assertFalse(r["pass"])
        bad = [row for row in r["rows"] if not row["pass"]]
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0]["browser"]["value"], {"t": "XabcY"})
        self.assertEqual(bad[0]["qt"]["value"], {"t": "XabcY"})


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class FomanticModuleJs(unittest.TestCase):
    """The gallery runs Fomantic's real checkbox module when a component asks.

    The fake checkbox's <label> has no `for`, so a click on it does nothing
    in a plain page; Fomantic's module toggles the checkbox on a click
    anywhere on `.ui.checkbox`. The same click, with and without the
    module, separates "JS loaded and initialised" from "not loaded".
    """

    def _checked_after_label_click(self, **over):
        from harness import browser_driver
        from tests import fake_component
        comp = fake_component.make(**over)
        with browser_driver.open_gallery(comp) as drv:
            drv.click("fake-check", "label")
            return drv.read("fake-check", "el.querySelector('input').checked")

    def test_without_the_module_a_label_click_does_nothing(self):
        self.assertFalse(self._checked_after_label_click())

    def test_with_the_module_a_label_click_toggles(self):
        self.assertTrue(self._checked_after_label_click(
            scripts=("checkbox",), init_js="$('.ui.checkbox').checkbox();"))

    def test_a_failing_init_is_an_error_not_a_silent_page(self):
        from harness import browser_driver
        from tests import fake_component
        comp = fake_component.make(scripts=("checkbox",), init_js="$('.ui.checkbox').nope();")
        with self.assertRaises(RuntimeError) as cm:
            with browser_driver.open_gallery(comp):
                pass
        self.assertIn("nope", str(cm.exception))


class HoverAfterAPressedCapture(unittest.TestCase):
    """Tier 2 leaves no mouse grab behind: a captured pressed state used to
    keep Qt's implicit grab, and tier 4 hover then reached nothing."""

    def test_hover_reaches_a_child_member_after_capturing_a_press(self):
        from harness import qt_driver
        from harness.components.button_group import COMPONENT
        qt_driver.app()
        qt_driver.capture_states(COMPONENT, [("bg-group", "pressed")])
        page = qt_driver.ScenarioPage(COMPONENT, {"g": {"specimen": "bg-group"}})
        try:
            page.hover("g", "m1")
            self.assertEqual(page.observe({"hovered": None}), {"hovered": "g"})
        finally:
            page.close()


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class WaitAnimationOnButton(unittest.TestCase):
    """hover starts the button's declared transition; wait_animation ends it."""

    def test_browser(self):
        from harness import browser_driver
        from harness.components.button import COMPONENT
        with browser_driver.open_gallery(COMPONENT) as drv:
            drv.hover("btn-default")
            running = drv.page.evaluate("() => document.getAnimations().length")
            drv.wait_animation()
            after = drv.page.evaluate(
                "() => document.getAnimations().filter(a => a.playState !== 'finished').length")
            self.assertEqual(drv.hovered_root(["btn-default", "btn-primary"]), "btn-default")
        self.assertGreater(running, 0)
        self.assertEqual(after, 0)

    def test_qt(self):
        from PySide6.QtCore import QAbstractAnimation

        from harness import qt_driver
        from harness.components.button import COMPONENT
        page = qt_driver.ScenarioPage(COMPONENT, {"a": {"specimen": "btn-default"},
                                                  "b": {"specimen": "btn-primary"}})
        try:
            w = page.page.widgets["btn-default"]

            def running():
                return sum(a.state() == QAbstractAnimation.State.Running
                           for a in COMPONENT.qt_animations(w))
            page.hover("a")
            before = running()
            page.wait_animation()
            after = running()
            self.assertEqual(page.observe({"hovered": None}), {"hovered": "a"})
            self.assertEqual(w.state(), "hover")
            page.hover("b")
            self.assertEqual(page.observe({"hovered": None}), {"hovered": "b"})
        finally:
            page.close()
        self.assertGreater(before, 0)
        self.assertEqual(after, 0)


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class SeekAbsoluteTime(unittest.TestCase):
    """Tier 3 seeks every animation of a specimen to the SAME absolute time
    (fraction x the longest duration), as the Qt side does; seeking each one
    to a fraction of its own duration desynchronised an icon input's 300 ms
    icon fade from its 100 ms border transition."""

    def test_animations_of_different_durations(self):
        from harness import browser_driver
        from harness.components.input import COMPONENT
        with browser_driver.open_gallery(COMPONENT) as drv:
            frame = drv.capture_transition("input-icon", "focus", [0.25])[0]
        anims = frame["animations"]
        # four border-*-color longhands at 100 ms, the icon's opacity at 300 ms
        self.assertEqual({a["duration"] for a in anims}, {100, 300})
        self.assertEqual({round(a["time"] - (a["delay"] or 0)) for a in anims}, {75})


class PointerLeftOverAnotherPage(unittest.TestCase):
    """A new page larger than the previous one can cover the spot where the
    previous page left the pointer: it must still start un-hovered (a 900 px
    modal scene on the third component of `--all` raised "start hovered")."""

    def test_page_opens_unhovered_over_a_stale_pointer(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QWidget

        from harness import qt_driver
        from harness.components.modal import COMPONENT
        qt_driver.app()
        old = QWidget()
        old.resize(500, 400)
        old.show()
        QApplication.processEvents()
        QTest.mouseMove(old, QPoint(399, 331))      # inside the modal scene of the next page
        QApplication.processEvents()
        old.close()
        page = qt_driver.ScenarioPage(COMPONENT, {"m": {"specimen": "modal-tiny"}})
        try:
            self.assertEqual(page.observe({"hovered": None}), {"hovered": None})
        finally:
            page.close()


class WaitStepOnTheRealDrivers(unittest.TestCase):
    """`wait: <ms>` lets real time pass on each side, so a timer set by the
    previous step fires (a module's setTimeout delay, a QTimer)."""

    @unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
    def test_browser(self):
        import time

        from harness import browser_driver
        from tests import fake_component
        with browser_driver.open_gallery(fake_component.make()) as drv:
            drv.page.evaluate("() => { window.__fired = false; "
                              "setTimeout(() => { window.__fired = true; }, 40); }")
            self.assertFalse(drv.page.evaluate("window.__fired"))
            t0 = time.monotonic()
            drv.wait(120)
            self.assertGreaterEqual(time.monotonic() - t0, 0.1)
            self.assertTrue(drv.page.evaluate("window.__fired"))

    def test_qt(self):
        import time

        from PySide6.QtCore import QTimer

        from harness import qt_driver
        from tests import fake_component
        page = qt_driver.ScenarioPage(fake_component.make(), {"c": {"specimen": "fake-check"}})
        try:
            fired = []
            QTimer.singleShot(40, lambda: fired.append(True))
            page.wait(5)
            self.assertEqual(fired, [])
            t0 = time.monotonic()
            page.wait(120)
            self.assertGreaterEqual(time.monotonic() - t0, 0.1)
            self.assertEqual(fired, [True])
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
