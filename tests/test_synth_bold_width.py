# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Bold text in a face with no Bold is as wide as in Chromium (issue #22).

Every expected width is measured in the reference browser, in this run, in the families of
``tests.cjk_faces``: the fonts of the machine play no part."""

import unittest

from tests import cjk_faces
from tests.cjk_faces import MIXED, SIZES, TEXT, in_browser, in_family, rows


def setUpModule():
    cjk_faces.load()


class WidthTest(unittest.TestCase):
    def test_text_is_as_wide_as_in_the_browser(self):
        from fomantic_qt._box import text_width
        for family in (cjk_faces.NO_BOLD, cjk_faces.WITH_BOLD):
            for weight in (400, 700):
                for text in (TEXT, MIXED, "Wafer"):
                    rects = in_browser(rows(family, weight, text))["rects"]
                    with in_family(family):
                        got = [text_width(text, px, weight) for px in SIZES]
                    with self.subTest(family=family, weight=weight, text=text):
                        self.assertEqual(got, [rects[f"s{i}"]["width"]
                                               for i in range(len(SIZES))])

    def test_a_button_is_as_wide_as_in_the_browser(self):
        from fomantic_qt.button import Button
        from harness import paths
        link = (paths.FOMANTIC / "dist" / "components" / "button.css").as_uri()
        for family in (cjk_faces.NO_BOLD, cjk_faces.WITH_BOLD):
            page = in_browser(
                f'<link rel="stylesheet" href="{link}"><button id="b" class="ui button">{TEXT}'
                f"</button>", f"html {{ font-size: 14px; }} "
                f"#b {{ font-family: '{cjk_faces.latin(family)}', '{family}' !important; }}")
            with in_family(family):
                button = Button(TEXT)
                width = button.sizeHint().width()
                button.deleteLater()
            with self.subTest(family=family):
                self.assertEqual(width, round(page["rects"]["b"]["width"]))


class CacheTest(unittest.TestCase):
    def test_a_change_of_the_fonts_forgets_every_answer(self):
        from PySide6.QtGui import QGuiApplication

        from fomantic_qt import _box, _synth_bold
        with in_family(cjk_faces.NO_BOLD):
            f = _box.font(14, 700, hinting=True)
            self.assertGreater(_synth_bold.excess(f, TEXT), 0)
            self.assertTrue(_synth_bold._layouts)
            QGuiApplication.instance().fontDatabaseChanged.emit()
            self.assertFalse(_synth_bold._layouts)


if __name__ == "__main__":
    unittest.main()
