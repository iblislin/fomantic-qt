# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Pseudo-element parts and per-state browser actions on the REAL browser.

Uses the fake component's own `ui checkbox` markup and Fomantic's pinned
checkbox.css: `label::before` is the 17 px box at the label's origin.
Skipped when the pinned reference is not installed.
"""

import unittest

from harness import paths
from harness.component import BrowserState, Part

HAVE_REFERENCE = paths.FOMANTIC.exists()


def _comp(**over):
    from tests import fake_component

    class WithStates(fake_component.FakeComponent):
        def browser_state(self, state):
            if state == "checked-hover":
                return BrowserState(force=(("label", ("hover",)),),
                                    enter_js="el.querySelector('input').checked = true;",
                                    leave_js="el.querySelector('input').checked = false;")
            return super().browser_state(state)

    base = fake_component.make(parts=(Part("box", "label::before"),
                                      Part("mark", "label::after")), **over)
    return WithStates(**{f: getattr(base, f) for f in base.__dataclass_fields__})


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class PseudoPartTest(unittest.TestCase):
    def test_box_rect_and_declared_style(self):
        from harness import browser_driver
        with browser_driver.open_gallery(_comp()) as drv:
            m = drv.measure("fake-check")
            label = drv.page.evaluate(
                "() => { const r = document.querySelector('#fake-check label')"
                ".getBoundingClientRect(); return [r.x, r.y]; }")
        box = m["parts"]["box"]
        self.assertEqual((box["rect"]["x"], box["rect"]["y"]), tuple(label))
        self.assertEqual((box["rect"]["width"], box["rect"]["height"]), (17.0, 17.0))
        self.assertEqual(box["style"]["borderTopColor"], "rgb(212, 212, 213)")
        # Unchecked: the mark's content is `none`, so there is no box at all.
        self.assertNotIn("mark", m["parts"])

    def test_state_forces_a_descendant_and_runs_js_then_undoes_both(self):
        from harness import browser_driver
        with browser_driver.open_gallery(_comp()) as drv:
            drv.enter("fake-check", "checked-hover")
            drv.finish_animations()
            during = drv.measure("fake-check")["parts"]
            drv.leave("fake-check", "checked-hover")
            drv.finish_animations()
            after = drv.measure("fake-check")["parts"]
        self.assertEqual(during["box"]["style"]["borderTopColor"], "rgba(34, 36, 38, 0.35)")
        self.assertIn("mark", during)
        self.assertEqual(during["mark"]["style"]["opacity"], "1")
        self.assertEqual(after["box"]["style"]["borderTopColor"], "rgb(212, 212, 213)")
        self.assertNotIn("mark", after)

    def test_a_transformed_pseudo_element_is_refused(self):
        from harness import browser_driver
        with browser_driver.open_gallery(_comp()) as drv:
            drv.page.add_style_tag(content=".ui.checkbox label::before{transform:scale(2)}")
            with self.assertRaises(Exception) as cm:
                drv.measure("fake-check")
        self.assertIn("untransformed", str(cm.exception))


class CaptureTransitionOrderTest(unittest.TestCase):
    """The animation is started, rendered, sought, rendered again (see capture_transition)."""

    def test_frames_render_before_and_after_seeking(self):
        from harness import browser_driver
        calls = []

        class Page:
            def evaluate(self, js, *args):
                calls.append("seek" if js is browser_driver._SEEK_JS else
                             "frames" if js is browser_driver._FRAMES_JS else "other")
                return []

        drv = object.__new__(browser_driver.BrowserDriver)
        drv.page = Page()
        drv.leave = lambda *a: calls.append("leave")
        drv.enter = lambda *a, hold=False: calls.append("enter held" if hold else "enter")
        drv.release = lambda: calls.append("release")
        drv.finish_animations = lambda: calls.append("finish")
        drv.measure = lambda *a: {"rect": {"x": 0, "y": 0, "width": 1, "height": 1}}
        drv.screenshot = lambda: None
        drv.crop = lambda *a: None
        drv.capture_transition("x", "hover", [0.0])
        # entered held, released once sought: tests/test_load_robust.py
        self.assertEqual(calls[:8], ["leave", "finish", "enter held", "frames", "seek",
                                     "release", "frames", "leave"])


class TransitionHoldTest(unittest.TestCase):
    """Component.transition_hold: when tier 3 holds the timeline around enter_js (issues #1, #2)."""

    def test_the_default_is_after_enter_and_the_early_holders_are_listed(self):
        from harness import registry
        from tests import fake_component
        self.assertEqual(fake_component.make().transition_hold, "after_enter")
        early = sorted(c.name for c in registry.discover().values()
                       if c.transition_hold == "before_enter")
        self.assertEqual(early, ["accordion", "calendar", "dropdown"])

    def test_an_unknown_hold_is_refused(self):
        from tests import fake_component
        with self.assertRaises(ValueError):
            fake_component.make(transition_hold="before")

    def _enter_calls(self, transition_hold: str, hold: bool) -> list[str]:
        from harness import browser_driver
        from tests import fake_component
        calls = []

        class Comp(fake_component.FakeComponent):
            def browser_state(self, state):
                return BrowserState(force=((None, ("hover",)),), enter_js="go();")

        class Locator:
            def evaluate(self, js):
                calls.append("enter_js")

        class Page:
            def locator(self, sel):
                return Locator()

        class Cdp:
            def send(self, method, params=None):
                if method == "Animation.setPlaybackRate":
                    calls.append(f"rate {params['playbackRate']}")
                elif method == "CSS.forcePseudoState":
                    calls.append("force")

        drv = object.__new__(browser_driver.BrowserDriver)
        drv.page, drv.cdp = Page(), Cdp()
        drv.component = Comp(**fake_component.make(transition_hold=transition_hold).__dict__)
        drv._forced = {}
        drv._node_id = lambda *a: 1
        drv.enter("x", "hover", hold=hold)
        return calls

    def test_after_enter_holds_once_enter_js_resolved(self):
        self.assertEqual(self._enter_calls("after_enter", True), ["enter_js", "rate 0", "force"])

    def test_before_enter_holds_before_enter_js_runs(self):
        self.assertEqual(self._enter_calls("before_enter", True), ["rate 0", "enter_js", "force"])

    def test_an_unheld_entry_never_touches_the_timeline(self):
        for th in ("after_enter", "before_enter"):
            self.assertEqual(self._enter_calls(th, False), ["enter_js", "force"])


class CaptureStateOrderTest(unittest.TestCase):
    """A static state is entered, finished, given frames for the module's end
    events, finished again (what those events started), measured, then captured."""

    def test_order(self):
        from harness import browser_driver
        calls = []
        drv = object.__new__(browser_driver.BrowserDriver)
        drv.enter = lambda *a: calls.append("enter")
        drv.leave = lambda *a: calls.append("leave")
        drv.finish_animations = lambda: calls.append("finish")
        drv.settle_frames = lambda: calls.append("frames")
        drv.measure = lambda *a: calls.append("measure") or {"rect": {}}
        drv.stable_screenshot = lambda: calls.append("shot")
        drv.crop = lambda *a: None
        drv.capture_state("x", "open")
        self.assertEqual(calls, ["enter", "finish", "frames", "finish", "measure", "shot",
                                 "leave", "finish"])


class StableScreenshotTest(unittest.TestCase):
    def _driver(self, shots):
        from PIL import Image

        from harness import browser_driver
        drv = object.__new__(browser_driver.BrowserDriver)
        frames = []
        images = iter(Image.new("RGB", (2, 1), c) for c in shots)
        drv.screenshot = lambda: next(images)
        drv.settle_frames = lambda: frames.append(1)
        return drv, frames

    def test_returns_the_first_image_that_repeats(self):
        drv, frames = self._driver([(0, 0, 0), (9, 9, 9), (9, 9, 9), (1, 1, 1)])
        self.assertEqual(drv.stable_screenshot().getpixel((0, 0)), (9, 9, 9))
        self.assertEqual(len(frames), 2)  # one frame per comparison

    def test_an_image_that_never_settles_is_an_error(self):
        drv, _ = self._driver([(i, i, i) for i in range(30)])
        with self.assertRaises(RuntimeError):
            drv.stable_screenshot(max_tries=5)


if __name__ == "__main__":
    unittest.main()
