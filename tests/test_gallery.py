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


if __name__ == "__main__":
    unittest.main()
