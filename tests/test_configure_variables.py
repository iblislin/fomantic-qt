# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.configure(variables=...): theme variables an application replaces.

The configuration is process-wide and frozen by its first read, so every test that sets a
variable runs in a fresh interpreter (``_run`` of test_configure).
"""

from __future__ import annotations

import unittest

from tests.test_configure import _run


class VariablesTest(unittest.TestCase):
    def test_a_variable_reaches_the_table_and_the_style(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import progress
            fomantic_qt.configure(variables={"progress.labelFontWeight": "normal"})
            style = progress.resolve()
            print(json.dumps({"after": style.label.font_weight,
                              "table": progress.TOKENS["labelFontWeight"],
                              "other": style.percent_weight}))
        """)
        self.assertEqual((res["after"], res["table"]), (400, "normal"))
        self.assertEqual(res["other"], 700)        # only the named variable changes

    def test_the_default_is_fomantics_bold(self):
        res = _run("""
            from fomantic_qt import progress
            print(json.dumps({"label": progress.resolve().label.font_weight}))
        """)
        self.assertEqual(res["label"], 700)

    def test_unknown_names_and_bad_values_are_refused_and_change_nothing(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import progress
            errors = {}
            for key, value in {"nothing.labelFontWeight": "normal",
                               "progress.noSuchVariable": "normal",
                               "progress": "normal",
                               "progress.": "normal",
                               "config.x": "1px",
                               "_css.x": "1px",
                               "progress.labelFontWeight": "heavy",
                               "progress.barHeight": "bold",
                               "progress.labelColor": "red"}.items():
                try:
                    fomantic_qt.configure(variables={key: value})
                    errors[key] = None
                except ValueError as error:
                    errors[key] = str(error)
            try:
                fomantic_qt.configure(variables={"progress.labelFontWeight": 400})
                errors["int"] = None
            except TypeError as error:
                errors["int"] = str(error)
            errors["table"] = progress.TOKENS["labelFontWeight"]
            print(json.dumps(errors))
        """)
        self.assertEqual(res.pop("table"), "bold")
        self.assertTrue(all(res.values()), res)       # every one raised
        self.assertIn("unknown component", res["nothing.labelFontWeight"])
        self.assertIn("unknown variable", res["progress.noSuchVariable"])
        self.assertIn("must be a weight", res["progress.labelFontWeight"])
        self.assertIn("must be a length", res["progress.barHeight"])

    def test_one_bad_name_applies_none_of_the_others(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import progress
            try:
                fomantic_qt.configure(variables={"progress.labelFontWeight": "normal",
                                                 "progress.noSuchVariable": "normal"})
            except ValueError:
                pass
            print(json.dumps({"label": progress.TOKENS["labelFontWeight"]}))
        """)
        self.assertEqual(res["label"], "bold")

    def test_a_length_and_a_colour_of_the_same_form_are_accepted(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import progress
            fomantic_qt.configure(variables={"progress.tinyBarHeight": "8px",
                                             "progress.barBackground": "#445566"})
            print(json.dumps({"h": progress.TOKENS["tinyBarHeight"],
                              "c": progress.TOKENS["barBackground"]}))
        """)
        self.assertEqual(res, {"h": "8px", "c": "#445566"})

    def test_a_second_call_replaces_the_set_and_the_rest_is_fomantics_again(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import progress
            fomantic_qt.configure(variables={"progress.labelFontWeight": "normal"})
            fomantic_qt.configure(variables={"progress.progressFontWeight": "normal"})
            print(json.dumps({"label": progress.TOKENS["labelFontWeight"],
                              "percent": progress.TOKENS["progressFontWeight"]}))
        """)
        self.assertEqual(res, {"label": "bold", "percent": "normal"})

    def test_the_same_call_twice_is_a_no_op_after_a_widget(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt.progress import Progress
            variables = {"progress.labelFontWeight": "normal"}
            fomantic_qt.configure(variables=variables)
            Progress(10)
            fomantic_qt.configure(variables=variables)
            print(json.dumps({"ok": True}))
        """)
        self.assertTrue(res["ok"])

    def test_a_change_after_a_widget_raises(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import progress
            from fomantic_qt.progress import Progress
            Progress(10)
            try:
                fomantic_qt.configure(variables={"progress.labelFontWeight": "normal"})
                raised = False
            except RuntimeError:
                raised = True
            print(json.dumps({"raised": raised, "label": progress.TOKENS["labelFontWeight"]}))
        """)
        self.assertEqual(res, {"raised": True, "label": "bold"})

    def test_a_widget_paints_with_the_new_value(self):
        """The instrument sees the change: a regular label has another painted width than a
        bold one (the tests above would pass if the table were never read)."""
        bold = _run("""
            import fomantic_qt
            from fomantic_qt.progress import Progress
            bar = Progress(40, label="Downloaded 49.5 / 109.8 MB")
            print(json.dumps({"label": bar.natural_width()}))
        """)
        normal = _run("""
            import fomantic_qt
            fomantic_qt.configure(variables={"progress.labelFontWeight": "normal"})
            from fomantic_qt.progress import Progress
            bar = Progress(40, label="Downloaded 49.5 / 109.8 MB")
            print(json.dumps({"label": bar.natural_width()}))
        """)
        self.assertGreater(bold["label"], 0)
        self.assertNotEqual(normal["label"], bold["label"])


if __name__ == "__main__":
    unittest.main()
