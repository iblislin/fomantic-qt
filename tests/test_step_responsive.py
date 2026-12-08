# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.step's mobile stacking (issue #4) against the pinned step.css, and the layout it
gives (the numbers are the ones Chromium measured in the harness's step-responsive component)."""

import unittest

from fomantic_qt import step
from fomantic_qt.step import StepSpec
from harness import paths
from tests.test_container import media_blocks
from tests.test_grid_responsive import bounds


def steps3():
    return [StepSpec(icon="truck", title="Shipping"), StepSpec(icon="credit card", title="Billing"),
            StepSpec(icon="info", title="Confirm")]


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class StepMediaQueryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        css = (paths.FOMANTIC / "dist" / "components" / "step.css").read_text()
        cls.blocks = media_blocks(css)

    def test_the_default_stacking_ends_where_the_mobile_query_ends(self):
        mobile = [(c, b) for c, b in self.blocks
                  if ".ui.steps:not(.unstackable):not(.circular) .step {" in b]
        self.assertEqual(len(mobile), 1)
        lo, hi = bounds(mobile[0][0])
        self.assertEqual(lo, 0.0)
        self.assertTrue(step.is_stacked(hi))
        self.assertFalse(step.is_stacked(hi + 0.02))
        self.assertFalse(step.is_stacked(375.0, unstackable=True))

    def test_the_stacked_values_equal_the_css(self):
        body = [b for c, b in self.blocks if ".ui.steps:not(.unstackable):not(.circular) .step {"
                in b][0]
        for needle in ("flex-direction: column", "padding: 1.14285714em 2em",
                       "border-bottom: 1px solid rgba(34, 36, 38, 0.15)",
                       "border-radius: 0.28571429rem 0.28571429rem 0 0",
                       "border-radius: 0 0 0.28571429rem 0.28571429rem",
                       "bottom: -1.14285714em", "right: 50%",
                       "transform: translateY(-50%) translateX(50%) rotate(45deg)",
                       "text-align: center", "margin: 0 0 1rem 0"):
            self.assertIn(needle, body)
        self.assertEqual(step.TOKENS["verticalPadding"], "1.14285714em")
        self.assertEqual(step.TOKENS["horizontalPadding"], "2em")
        self.assertEqual(step.TOKENS["iconDistance"], "1rem")
        self.assertEqual(step.TOKENS["arrowSize"], "1.14285714em")


class StepStackingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def lay(self, vw, specs=None, **kw):
        return step.layout(specs or steps3(), available_width=vw - 48.0, viewport_width=float(vw),
                           **kw)

    def test_a_row_on_a_tablet_and_up_a_column_below(self):
        wide, narrow = self.lay(768), self.lay(767)
        self.assertFalse(wide.stacked)
        self.assertTrue(narrow.stacked)
        self.assertEqual(len({s.rect.y() for s in wide.steps}), 1)
        self.assertEqual([s.rect.x() for s in narrow.steps], [1.0, 1.0, 1.0])
        self.assertEqual(len({s.rect.width() for s in narrow.steps}), 1)

    def test_numbers_measured_in_chromium(self):
        lay = self.lay(375)          # three icon + title steps: the harness's `icons` variant
        self.assertEqual((lay.box.width(), lay.box.height()), (119.0, 301.84375))
        self.assertEqual([(s.rect.y(), s.rect.height()) for s in lay.steps],
                         [(1.0, 100.28125), (101.28125, 100.28125), (201.5625, 99.28125)])
        self.assertEqual((lay.steps[0].icon.x(), lay.steps[0].icon.y()), (37.5, 17.0))
        self.assertEqual((lay.steps[0].title.y(), lay.steps[0].title.width()), (66.0, 61.0))

    def test_the_content_is_centred_and_the_icon_sits_over_it(self):
        lay = self.lay(375)
        st = lay.steps[1]
        self.assertEqual(st.icon.y() + st.icon.height() + 14.0, st.title.y())
        step_mid = st.rect.x() + st.rect.width() / 2
        self.assertAlmostEqual(st.icon.center().x(), step_mid, delta=0.5)

    def test_the_arrow_is_on_the_bottom_rule_pointing_down(self):
        lay = self.lay(375)
        self.assertEqual([s.arrow is not None for s in lay.steps], [True, True, False])
        a = lay.steps[0].arrow
        self.assertEqual(a.angle, 45.0)
        bottom = lay.steps[0].rect.bottom() - 1.0            # the padding box's bottom edge
        self.assertAlmostEqual(a.centre.y(), bottom, delta=1.0)
        self.assertEqual(step.arrow_matrix(a.size, a.angle),
                         "matrix(0.707107, 0.707107, -0.707107, 0.707107, 8, -8)")

    def test_radii_follow_a_vertical_list_and_the_last_has_no_rule(self):
        lay = self.lay(375)
        r = [s.radii for s in lay.steps]
        self.assertEqual(r[0], (4.0, 4.0, 0.0, 0.0))
        self.assertEqual(r[1], (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(r[2], (0.0, 0.0, 4.0, 4.0))
        self.assertEqual([s.border_bottom for s in lay.steps], [1.0, 1.0, 0.0])
        self.assertEqual([s.border_right for s in lay.steps], [0.0] * 3)

    def test_an_ordered_step_stacks_its_counter_over_its_content(self):
        specs = [StepSpec(title="Shipping"), StepSpec(title="Billing")]
        lay = self.lay(375, specs, ordered=True)
        st = lay.steps[0]
        self.assertEqual(st.number.y() + st.number.height() + 14.0, st.title.y())

    def test_not_ported_combinations_are_refused_not_stacked_wrong(self):
        for kw in ({"vertical": True}, {"fluid": True}, {"attached": "top"}):
            with self.assertRaises(ValueError, msg=kw):
                self.lay(375, **kw)
        with self.assertRaises(ValueError):
            self.lay(375, [StepSpec(title="One")])

    def test_unstackable_steps_stay_a_row(self):
        self.assertFalse(self.lay(375, unstackable=True).stacked)


if __name__ == "__main__":
    unittest.main()
