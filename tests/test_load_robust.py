# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The reference driver's timing must not depend on how fast the machine is.

On 2026-12-07, at load ~20, ``state`` failed tier 3 and ``transition`` tier 4 with
nothing changed. These cases put the slowness in on purpose (a sleep where a
starved machine stalls) and check the result is the one a fast machine gets.

Slower than the pure-logic tests: each case launches Chromium.
"""

import time
import unittest

from harness import paths

HAVE_REFERENCE = paths.FOMANTIC.exists()

# Two transitions on the same property, entered by two style changes: a class
# (enter_js), then a forced :hover. Default opacity 1, `.on` 0.5, `.on:hover` 0.
TWO_STEP_INIT = """
const s = document.createElement('style');
s.textContent = '#fake-check { transition: opacity 200ms linear; } '
              + '#fake-check.on { opacity: 0.5; } #fake-check.on:hover { opacity: 0; }';
document.head.appendChild(s);
"""


def _two_step_component():
    from harness.component import BrowserState
    from tests import fake_component

    class Comp(fake_component.FakeComponent):
        def browser_state(self, state):
            return BrowserState(force=((None, ("hover",)),),
                                enter_js="el.classList.add('on');",
                                leave_js="el.classList.remove('on');")

    return Comp(**fake_component.make(scripts=("checkbox",), init_js=TWO_STEP_INIT).__dict__)


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class TransitionFramesIgnoreAStallBetweenStyleChanges(unittest.TestCase):
    """A stall between the two style changes of one state entry must not move the frames."""

    def _opacities(self, before_s: float, after_s: float = 0.0) -> list[str]:
        from harness import browser_driver
        comp = _two_step_component()
        with browser_driver.open_gallery(comp) as drv:
            force = drv.force

            def stalled_force(element_id, pseudo, selector=None):
                if pseudo:  # the second change of the entry
                    time.sleep(before_s)
                force(element_id, pseudo, selector)
                if pseudo:
                    time.sleep(after_s)

            drv.force = stalled_force
            frames = drv.capture_transition("fake-check", "x", [0.0, 0.5])
            return [f["style"]["opacity"] for f in frames]

    def test_a_stall_as_long_as_the_transition_changes_nothing(self):
        # Control first: no stall gives the frames of one style change from 1 to 0.
        self.assertEqual(self._opacities(0.0), ["1", "0.5"])
        self.assertEqual(self._opacities(0.25), ["1", "0.5"])

    def test_a_stall_after_the_last_change_does_not_end_the_transition(self):
        # The transition the forced :hover starts must still be there for the seek.
        self.assertEqual(self._opacities(0.0, 0.3), ["1", "0.5"])

    def test_a_settle_js_that_settles_in_real_time_still_settles(self):
        # toast's close-hover: settle_js waits for its own animation to end, then the
        # pointer arrives; the hold must come after that wait, not stop it.
        from harness import browser_driver
        from harness.component import BrowserState
        from tests import fake_component

        class Comp(fake_component.FakeComponent):
            def browser_state(self, state):
                return BrowserState(
                    force=((None, ("hover",)),),
                    settle_js="el.classList.add('on'); "
                              "return new Promise(r => setTimeout(r, 400));",
                    leave_js="el.classList.remove('on');")

        comp = Comp(**fake_component.make(scripts=("checkbox",),
                                          init_js=TWO_STEP_INIT).__dict__)
        with browser_driver.open_gallery(comp) as drv:
            frames = drv.capture_transition("fake-check", "x", [0.0, 0.5])
        self.assertEqual([f["style"]["opacity"] for f in frames], ["0.5", "0.25"])


# A 300 ms CSS fade whose animationend handler marks the element done, and a
# 250 ms timer: the two clocks tier 4 runs the page on.
CLOCK_INIT = """
const s = document.createElement('style');
s.textContent = '@keyframes fqtfade { from { opacity: 1 } to { opacity: 0 } } '
              + '#fake-check.go { animation: fqtfade 300ms linear both; }';
document.head.appendChild(s);
const el = document.getElementById('fake-check');
el.addEventListener('animationend', () => el.dataset.ended = 'yes');
window.__go = () => {
  el.classList.add('go');
  setTimeout(() => el.dataset.timer = 'yes', 250);
};
"""
_READ = "() => { const d = document.getElementById('fake-check').dataset; " \
        "return [d.ended || 'no', d.timer || 'no']; }"


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class ScenarioWaitIsPageTime(unittest.TestCase):
    """A tier 4 ``wait: N`` is N ms of page time, whatever the round trips around it cost."""

    def _readings(self, stall_s: float) -> list[list[str]]:
        from harness import browser_driver
        from tests import fake_component
        comp = fake_component.make(scripts=("checkbox",), init_js=CLOCK_INIT)
        with browser_driver.open_gallery(comp) as drv:
            drv.pause_time()
            drv.page.evaluate("() => window.__go()")
            drv.step_time()
            out = []
            for ms in (190, 100, 110):  # 190: neither; 290: the timer; 400: both
                time.sleep(stall_s)     # a starved machine between steps
                drv.wait(ms)
                out.append(drv.page.evaluate(_READ))
            return out

    def test_stalls_between_steps_change_nothing(self):
        want = [["no", "no"], ["no", "yes"], ["yes", "yes"]]
        self.assertEqual(self._readings(0.0), want)    # control
        self.assertEqual(self._readings(0.35), want)   # each stall longer than the fade


def _stalled_calendar(enter_stall_ms: int):
    """calendar with ``enter_stall_ms`` of real time added at the end of its enter_js, where a
    starved machine stretched the frames the old enter_js waited for (issue #1)."""
    from harness.components import calendar

    return _stalled(calendar.COMPONENT, enter_stall_ms)


def _stalled(component, enter_stall_ms: int):
    """``component`` with ``enter_stall_ms`` of real time added at the end of each enter_js."""
    import copy
    import dataclasses

    comp = copy.copy(component)
    browser_state = comp.browser_state

    def stalled(state):
        bs = browser_state(state)
        if not bs.enter_js or not enter_stall_ms:
            return bs
        return dataclasses.replace(bs, enter_js=(
            f"return (async () => {{ await (async () => {{ {bs.enter_js} }})(); "
            f"await new Promise(r => setTimeout(r, {enter_stall_ms})); }})();"))

    comp.browser_state = stalled
    return comp


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class CalendarPopupFramesIgnoreAStall(unittest.TestCase):
    """Issue #1: calendar's popup scales in for 200 ms. A stall in its entry longer than that
    ended the animation before the hold, and a stall after it let the transition module's
    fail-safe timer (duration + 100 ms, wall clock) complete it behind the seek."""

    def _frames(self, enter_stall_ms: int = 0, settle_stall_s: float = 0.0):
        from harness import browser_driver
        with browser_driver.open_gallery(_stalled_calendar(enter_stall_ms)) as drv:
            settle = drv.settle_frames
            stalled = []

            def stalled_settle():
                if not stalled:  # the first settle: between the entry and the seek
                    stalled.append(True)
                    time.sleep(settle_stall_s)
                settle()

            drv.settle_frames = stalled_settle
            frames = drv.capture_transition("cal-popup", "open", [0.0, 0.5])
        return [(len(f["animations"]), f["parts"]["popup"]["style"]["opacity"],
                 f["parts"]["popup"]["style"].get("transform")) for f in frames]

    def test_a_stall_in_the_entry_longer_than_the_animation_changes_nothing(self):
        control = self._frames()
        self.assertTrue(all(n > 0 for n, *_ in control), control)  # the control samples
        self.assertEqual(self._frames(enter_stall_ms=400), control)

    def test_a_stall_past_the_fail_safe_changes_nothing(self):
        control = self._frames()
        self.assertTrue(all(n > 0 for n, *_ in control), control)
        self.assertEqual(self._frames(settle_stall_s=0.4), control)


def _held_frames(component, samples, readings, enter_stall_ms=0, settle_stall_s=0.0):
    """Tier 3 frames (fractions 0 and 0.5) of each (specimen, to_state) in ``samples``, with
    ``enter_stall_ms`` added to each enter_js and ``settle_stall_s`` slept between each entry
    and its seek. Each frame reads to (animation count, {part: (prop values)}) for the parts
    and properties in ``readings``, a part the page does not show reading None."""
    from harness import browser_driver
    with browser_driver.open_gallery(_stalled(component, enter_stall_ms)) as drv:
        enter, settle, entered = drv.enter, drv.settle_frames, []

        def stalled_enter(*a, **kw):
            enter(*a, **kw)
            entered.append(True)

        def stalled_settle():
            if entered:  # the settle between an entry and its seek
                entered.clear()
                time.sleep(settle_stall_s)
            settle()

        drv.enter, drv.settle_frames = stalled_enter, stalled_settle
        out = []
        for sid, to_state in samples:
            for f in drv.capture_transition(sid, to_state, [0.0, 0.5]):
                parts = {p: (tuple(f["parts"][p]["style"].get(k) for k in props)
                             if p in f["parts"] else None)
                         for p, props in readings.items()}
                out.append((sid, to_state, f["fraction"], len(f["animations"]), parts))
    return out


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class AccordionFramesIgnoreAStall(unittest.TestCase):
    """Issue #2: the accordion's icon turns in 100 ms and its content fades in 350 ms. A stall
    in the entry ended both before an after-enter hold, the old `closing` entry waited 500 ms
    of real time to settle the open (nothing moves on a held timeline), and the module asks
    for the fail-safe timer (350 + 100 ms, wall clock) on each fade, which completed the held
    fade behind the seek."""

    SAMPLES = (("ac-accordion", "opening"), ("ac-accordion", "closing"))
    READINGS = {"i1": ("transform",), "p1": ("opacity",), "c1": ("height",)}

    def _frames(self, **stall):
        from harness.components import accordion
        return _held_frames(accordion.COMPONENT, self.SAMPLES, self.READINGS, **stall)

    def _control(self):
        control = self._frames()
        self.assertTrue(all(n > 0 for *_, n, _ in control), control)  # the control samples
        return control

    def test_a_stall_in_the_entry_longer_than_the_animations_changes_nothing(self):
        control = self._control()
        self.assertEqual(self._frames(enter_stall_ms=400), control)

    def test_a_stall_past_the_fail_safe_changes_nothing(self):
        control = self._control()
        self.assertEqual(self._frames(settle_stall_s=0.5), control)


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class DropdownFramesIgnoreAStall(unittest.TestCase):
    """Issue #2: the dropdown's menu slides for 200 ms. A stall in the entry ended the slide
    before an after-enter hold, and the old `closing` entry waited 350 ms of real time to
    settle the show (nothing moves on a held timeline)."""

    SAMPLES = (("dd-selection", "open"), ("dd-selection", "closing"))
    READINGS = {"menu": ("opacity", "transform"), "icon": ("opacity",)}

    def test_a_stall_in_the_entry_longer_than_the_animation_changes_nothing(self):
        from harness.components import dropdown
        control = _held_frames(dropdown.COMPONENT, self.SAMPLES, self.READINGS)
        self.assertTrue(all(n > 0 for *_, n, _ in control), control)  # the control samples
        self.assertEqual(_held_frames(dropdown.COMPONENT, self.SAMPLES, self.READINGS,
                                      enter_stall_ms=400), control)


if __name__ == "__main__":
    unittest.main()
