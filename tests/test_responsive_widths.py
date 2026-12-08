# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The viewport widths of the responsive components straddle every media query edge of the
pinned CSS they compare (issue #4): one width either side of each, and one in each range."""

import importlib
import math
import re
import unittest

from harness import paths
from tests.test_container import media_blocks
from tests.test_grid_responsive import bounds

# component module -> (dist css files it compares, the edges (min-width of a media block) it
# must straddle; a `min-width` an unported variant uses (a scrolling container's 1920 px,
# step's tablet stackable) is left out)
COMPONENTS = {
    "container_responsive": (("container",), (768.0, 992.0, 1200.0)),
    "grid_responsive": (("grid", "container"), (768.0, 992.0, 1200.0, 1920.0)),
    "card_responsive": (("card",), (768.0,)),
    "step_responsive": (("step",), (768.0,)),
}


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class WidthsStraddleTheEdgesTest(unittest.TestCase):
    def test_every_edge_has_a_width_on_each_side(self):
        for name, (css_files, edges) in COMPONENTS.items():
            widths = importlib.import_module(f"harness.components.{name}").WIDTHS
            css_edges = set()
            for f in css_files:
                text = (paths.FOMANTIC / "dist" / "components" / f"{f}.css").read_text()
                for cond, _ in media_blocks(text):
                    lo, hi = bounds(cond)
                    # a `max-width: 767.98px` block ends where a `min-width: 768px` one starts
                    css_edges |= {e for e in (lo, math.ceil(hi) if hi < 1e9 else 0.0) if e > 0}
            for edge in edges:
                self.assertIn(edge, css_edges, f"{name}: the CSS has no media block at {edge}")
                self.assertIn(int(edge), widths, f"{name}: no width at {edge}")
                self.assertIn(int(edge) - 1, widths, f"{name}: no width below {edge}")

    def test_the_mobile_range_has_a_width_well_inside_it(self):
        # the narrowest real screens: below every edge, not next to one
        for name in COMPONENTS:
            widths = importlib.import_module(f"harness.components.{name}").WIDTHS
            self.assertTrue(any(w < 500 for w in widths), name)

    def test_widths_are_ascending_distinct_integers(self):
        for name in COMPONENTS:
            widths = importlib.import_module(f"harness.components.{name}").WIDTHS
            self.assertEqual(list(widths), sorted(set(widths)), name)
            self.assertTrue(all(isinstance(w, int) for w in widths), name)

    def test_the_css_edges_are_what_the_widths_assume(self):
        # a `767.98px` maximum is the pixel before `768px`: the integer widths 767 and 768
        for name, (css_files, _) in COMPONENTS.items():
            for f in css_files:
                text = (paths.FOMANTIC / "dist" / "components" / f"{f}.css").read_text()
                for cond, _ in media_blocks(text):
                    lo, hi = bounds(cond)
                    if hi < 1e9:
                        self.assertTrue(re.fullmatch(r"\d+\.98", f"{hi}"), (f, cond))
                        self.assertEqual(math.floor(hi), int(hi), (f, cond))


if __name__ == "__main__":
    unittest.main()
