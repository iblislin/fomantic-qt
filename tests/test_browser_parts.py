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


if __name__ == "__main__":
    unittest.main()
