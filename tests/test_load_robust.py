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

    def test_an_enter_js_that_settles_in_real_time_still_settles(self):
        # toast's close-hover: enter_js waits for its own animation to end, then the
        # pointer arrives; the hold must come after that wait, not stop it.
        from harness import browser_driver
        from harness.component import BrowserState
        from tests import fake_component

        class Comp(fake_component.FakeComponent):
            def browser_state(self, state):
                return BrowserState(
                    force=((None, ("hover",)),),
                    enter_js="el.classList.add('on'); "
                             "return new Promise(r => setTimeout(r, 400));",
                    leave_js="el.classList.remove('on');")

        comp = Comp(**fake_component.make(scripts=("checkbox",),
                                          init_js=TWO_STEP_INIT).__dict__)
        with browser_driver.open_gallery(comp) as drv:
            frames = drv.capture_transition("fake-check", "x", [0.0, 0.5])
        self.assertEqual([f["style"]["opacity"] for f in frames], ["0.5", "0.25"])


if __name__ == "__main__":
    unittest.main()
