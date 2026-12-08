# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A specimen at its own viewport width (issue #4): the expansion, the gallery cell, the browser
driver's resize and the Qt page's placement."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from harness import gallery, paths  # noqa: E402
from harness.component import Component, Specimen, at_widths, width_id  # noqa: E402

HAVE_REFERENCE = paths.FOMANTIC.exists()


def _spec(sid="s", **kw):
    return Specimen(id=sid, variant="v", tag="div", classes="ui container",
                    inner_html="<p>x</p>", text="x", states=("default",), **kw)


class AtWidthsTest(unittest.TestCase):
    def test_one_specimen_per_width_named_after_it(self):
        out = at_widths([_spec("a"), _spec("b")], (375, 768))
        self.assertEqual([s.id for s in out], ["a-w375", "a-w768", "b-w375", "b-w768"])
        self.assertEqual([s.viewport_w for s in out], [375, 768, 375, 768])
        self.assertEqual(width_id("a", 375), "a-w375")

    def test_everything_else_is_kept(self):
        s = _spec("a", attrs={"data-x": "1"})
        out = at_widths([s], (375,))[0]
        self.assertEqual((out.variant, out.classes, out.inner_html, out.attrs),
                         (s.variant, s.classes, s.inner_html, {"data-x": "1"}))

    def test_a_cell_height_per_specimen_and_width(self):
        out = at_widths([_spec("a")], (375, 768), cell_px=lambda s, w: w // 3)
        self.assertEqual([s.cell_px for s in out], [125, 256])

    def test_widths_must_be_distinct_ascending_integers(self):
        for bad in ((), (768, 375), (375, 375), (375.5,), (0, 5)):
            with self.assertRaises(ValueError, msg=bad):
                at_widths([_spec()], bad)

    def test_a_specimen_cannot_be_expanded_twice(self):
        with self.assertRaises(ValueError):
            at_widths(at_widths([_spec()], (375,)), (768,))


class CellTest(unittest.TestCase):
    def comp(self, **kw):
        return Component(name="x", fomantic_type="element", fomantic_name="x", cell_px=60,
                         page_pad_px=16, viewport=(800, 400), **kw)

    def test_cells_stack_from_the_page_padding(self):
        c = self.comp()
        specs = [_spec("a"), _spec("b", cell_px=100), _spec("c")]
        self.assertEqual(c.cell_tops(specs), [16, 76, 176])
        self.assertEqual([c.cell_for(s) for s in specs], [60, 100, 60])

    def test_the_default_is_the_component_viewport(self):
        c = self.comp()
        self.assertEqual(c.viewport_for(_spec()), (800, 400))
        self.assertEqual(c.viewport_for(_spec(viewport_w=375)), (375, 400))

    def test_gallery_gives_only_a_tall_cell_its_own_height(self):
        c = self.comp(markup='<div class="ui container"><p>x</p></div>',
                      wanted={"v": "ui container"}, css=("container",))
        page = gallery.render_page(c, [_spec("a"), _spec("b", cell_px=120)])
        self.assertIn('<div class="cell"><div id="a"', page)
        self.assertIn('<div class="cell" style="height: 120px"><div id="b"', page)


class _Wide(Component):
    """Two containers; the Qt side is a plain widget whose width records what it was built for."""

    def specimens(self):
        return at_widths([_spec("c")], (375, 1024), cell_px=lambda s, w: 90)

    def qt_build(self, specimen, parent):
        from PySide6.QtWidgets import QLabel
        w = QLabel(f"{specimen.viewport_w}", parent)
        w.resize(specimen.viewport_w - 32, 20)
        return w


def _wide(**over):
    return _Wide(name="wide", fomantic_type="element", fomantic_name="container",
                 markup='<div class="ui container"><p>x</p></div>',
                 wanted={"v": "ui container"}, css=("reset", "site", "container"),
                 viewport=(1024, 600), cell_px=60, page_pad_px=16, **over)


class QtPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_every_specimen_sits_at_the_top_of_its_cell(self):
        from harness import qt_driver
        c = _wide()
        page = qt_driver.Page(c, c.specimens())
        try:
            self.assertEqual([(w.x(), w.y()) for w in page.widgets.values()],
                             [(16, 16), (16, 106)])
        finally:
            qt_driver.dispose(page)

    def test_a_lazy_page_builds_one_widget_at_the_same_place(self):
        from harness import qt_driver
        c = _wide(lazy_page=True)
        page = qt_driver.Page(c, c.specimens(), only="c-w1024")
        try:
            self.assertEqual(list(page.widgets), ["c-w1024"])
            w = page.widgets["c-w1024"]
            self.assertEqual((w.x(), w.y()), (16, 106))
            self.assertEqual((page.width(), page.height()), (1024, 106 + 90 + 16))
        finally:
            qt_driver.dispose(page)


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class BrowserResizeTest(unittest.TestCase):
    """The reference viewport follows the specimen: container.css's media queries answer to it."""

    def test_each_specimen_is_measured_at_its_own_width_in_any_order(self):
        from harness import browser_driver
        c = _wide()
        with browser_driver.open_gallery(c) as drv:
            got = {}
            for sid in ("c-w1024", "c-w375", "c-w1024"):
                got.setdefault(sid, []).append(drv.capture_state(sid, "default")["rect"]["width"])
        # 1024 px is a small monitor (933 px); 375 px a mobile screen: 375 - 2 x 16 (the page)
        # - 2 x 14 (the container's 1em margins)
        self.assertEqual(got["c-w1024"], [933.0, 933.0])
        self.assertEqual(got["c-w375"], [315.0])

    def test_a_component_without_widths_keeps_its_one_viewport(self):
        from tests import fake_component
        from harness import browser_driver
        comp = fake_component.make()
        with browser_driver.open_gallery(comp) as drv:
            self.assertIsNone(drv._widths)
            size = drv.page.viewport_size
        self.assertEqual((size["width"], size["height"]), tuple(comp.viewport))


if __name__ == "__main__":
    unittest.main()
