# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Extraction of documented markup from Fomantic example pages."""

import unittest

from harness import gallery, paths


class ExtractTest(unittest.TestCase):
    def test_first_match_by_exact_class_set(self):
        html = ('<button class="ui primary button">P</button>'
                '<button class="ui button">One</button><button class="ui button">Two</button>'
                '<button class="ui basic   button extra">X</button>')
        got = gallery.extract_elements(html, {"default": "ui button"})
        self.assertEqual(got["default"].tag, "button")
        self.assertEqual(got["default"].text, "One")

    def test_class_order_does_not_matter(self):
        got = gallery.extract_elements('<div class="button primary ui">P</div>',
                                       {"primary": "ui primary button"})
        self.assertEqual(got["primary"].text, "P")

    def test_nested_same_tag_keeps_whole_subtree(self):
        html = ('<div class="ui menu"><div class="item">A</div>'
                '<div class="item"><i class="home icon"></i>B</div></div><p>after</p>')
        got = gallery.extract_elements(html, {"menu": "ui menu"})["menu"]
        self.assertEqual(got.text, "AB")
        self.assertEqual(got.inner_html, '<div class="item">A</div>'
                                         '<div class="item"><i class="home icon"></i>B</div>')

    def test_void_element_inside(self):
        html = '<div class="ui input"><input type="text" placeholder="Search..."></div>'
        got = gallery.extract_elements(html, {"input": "ui input"})["input"]
        self.assertEqual(got.inner_html, '<input type="text" placeholder="Search...">')

    def test_missing_raises(self):
        with self.assertRaises(gallery.ExtractError):
            gallery.extract_elements('<b class="ui button">x</b>', {"p": "ui primary button"})

    @unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
    def test_pinned_button_example(self):
        text = (paths.FOMANTIC / "examples/components/button.html").read_text()
        got = gallery.extract_elements(text, {"default": "ui button",
                                              "primary": "ui primary button"})
        self.assertEqual((got["default"].tag, got["default"].text), ("button", "Default"))
        self.assertEqual(got["primary"].tag, "button")


class SpecimenHtmlTest(unittest.TestCase):
    def test_root_attributes_are_rendered(self):
        # e.g. `data-percent`, which progress.css selects on and the
        # progress module would have written
        from harness.component import Specimen
        s = Specimen(id="p", variant="v", tag="div", classes="ui progress",
                     inner_html='<div class="bar"></div>', text="", states=("default",),
                     attrs={"data-percent": "40"})
        self.assertEqual(gallery.specimen_html(s),
                         '<div id="p" class="ui progress" data-percent="40">'
                         '<div class="bar"></div></div>')

    def test_attribute_values_are_escaped(self):
        from harness.component import Specimen
        s = Specimen(id="p", variant="v", tag="a", classes="ui label", inner_html="x",
                     text="x", states=("default",), attrs={"title": 'say "hi"'})
        self.assertIn('title="say &quot;hi&quot;"', gallery.specimen_html(s))

    def test_reserved_attributes_are_refused(self):
        from harness.component import Specimen
        s = Specimen(id="p", variant="v", tag="a", classes="ui label", inner_html="x",
                     text="x", states=("default",), attrs={"class": "other"})
        with self.assertRaises(ValueError):
            gallery.specimen_html(s)


class OwnMarkupTest(unittest.TestCase):
    CSS = ".ui.checkbox input.hidden{z-index:-1}\n.ui.toggle.checkbox label{x:1}\n"

    def test_every_class_found_in_the_css(self):
        self.assertEqual(gallery.unknown_classes(
            '<div class="ui toggle checkbox"><input class="hidden"><label>L</label></div>',
            self.CSS), [])

    def test_invented_class_reported(self):
        self.assertEqual(gallery.unknown_classes(
            '<div class="ui checkbox fancy"><i class="tog"></i></div>', self.CSS),
            ["fancy", "tog"])

    def test_prefix_of_a_css_class_is_not_a_match(self):
        # `.ui.toggle` must not vouch for an invented `tog` or `toggl`.
        self.assertEqual(gallery.unknown_classes('<b class="toggl"></b>', self.CSS), ["toggl"])

    def test_extract_uses_own_markup(self):
        from tests import fake_component
        comp = fake_component.make()
        found = gallery.extract_for(comp, css_text=".ui.checkbox{} .ui.input{}")
        self.assertEqual(found["check"].inner_html, '<input type="checkbox"><label>Fake</label>')
        self.assertEqual(found["text"].inner_html, '<input type="text">')

    def test_own_markup_with_invented_class_is_refused(self):
        from tests import fake_component
        comp = fake_component.make(markup='<div class="ui checkbox sparkly"></div>',
                                   wanted={"check": "ui checkbox sparkly"})
        with self.assertRaises(gallery.ExtractError) as cm:
            gallery.extract_for(comp, css_text=".ui.checkbox{}")
        self.assertIn("sparkly", str(cm.exception))

    def test_no_markup_source_is_an_error(self):
        from tests import fake_component
        with self.assertRaises(gallery.ExtractError):
            gallery.extract_for(fake_component.make(markup=None), css_text="")

    @unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
    def test_fake_component_markup_against_pinned_css(self):
        from tests import fake_component
        found = gallery.extract_for(fake_component.make())
        self.assertEqual(set(found), {"check", "text"})


if __name__ == "__main__":
    unittest.main()
