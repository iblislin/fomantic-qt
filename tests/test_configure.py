# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.configure: the root em size and the font family.

The configuration is process-wide and frozen by its first read, so everything that configures a
non-default value runs in a fresh interpreter (``_run``); the in-process tests only read the
defaults.
"""

from __future__ import annotations

import ast
import importlib
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import textwrap
import tokenize
import unittest

from PySide6.QtWidgets import QApplication

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "fomantic_qt"

# sizeHint() of a sample of widgets at the defaults, recorded at 7d2d4c6 (before configure()
# existed). (module.Class, constructor args) -> (width, height).
DEFAULT_HINTS = {
    ("button.Button", ()): (42, 36),
    ("calendar.Calendar", ()): (252, 273),
    ("checkbox.Checkbox", ()): (26, 17),
    ("dropdown.Dropdown", ("Okay text",)): (208, 50),
    ("header.Header", ()): (368, 23),
    ("icon.Icon", ()): (17, 14),
    ("input.Input", ()): (201, 38),
    ("label.Label", ()): (20, 26),
    ("menu.Menu", ("Okay text",)): (358, 50),
    ("message.Message", ()): (300, 28),
    ("nag.Nag", ()): (380, 53),
    ("progress.Progress", ()): (300, 25),
    ("rating.Rating", ()): (70, 14),
    ("segment.Segment", ()): (336, 86),
    ("slider.Slider", ()): (316, 65),
    ("statistic.Statistic", ()): (0, 76),
    ("text.Text", ()): (0, 17),
}

# How a sample widget's sizeHint follows the em: the axes that are content (a fixed `width`
# argument is the caller's geometry, not content; an axis that is all CSS px is not scaled
# either) and the fixed paint margin on each side (shadow room, which is not scaled).
SCALED = {
    "button.Button": ("wh", 0),
    "calendar.Calendar": ("wh", 0),
    "checkbox.Checkbox": ("w", 0),          # the box is `17px` tall: only the label pad scales
    "icon.Icon": ("wh", 0),
    "label.Label": ("wh", 0),
    "rating.Rating": ("wh", 0),
    "statistic.Statistic": ("h", 0),
    "text.Text": ("h", 0),
    "header.Header": ("h", 0),
    "message.Message": ("h", 0),
    "progress.Progress": ("h", 0),
    "nag.Nag": ("h", 6),
    "segment.Segment": ("h", "PAINT_OUTSET"),
    "slider.Slider": ("h", "PAINT_OUTSET"),
}
# CSS px inside a sample's content (width, height), which stays px: the calendar table's
# 1 px frame on each side and, at height, its weekday rule plus one rule above each of the
# five body rows after the first.
FIXED_PX = {"calendar.Calendar": (2, 8)}
# Samples whose height is all CSS px (`.ui.checkbox` box and line height are `17px`).
PX_HEIGHT = {"checkbox.Checkbox"}


def _make(spec: str, args: tuple):
    mod, cls = spec.split(".")
    return getattr(importlib.import_module(f"fomantic_qt.{mod}"), cls)(*args)


def _run(code: str) -> dict:
    """Run ``code`` in a fresh interpreter (offscreen Qt, this checkout first on sys.path) and
    return the JSON object it prints last."""
    prelude = textwrap.dedent(f"""\
        import json, sys
        sys.path.insert(0, {str(ROOT)!r})
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
        """)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    out = subprocess.run([sys.executable, "-c", prelude + textwrap.dedent(code)], env=env,
                         capture_output=True, text=True, timeout=120, cwd=ROOT)
    if out.returncode != 0:
        raise AssertionError(f"subprocess failed:\n{out.stderr}")
    return json.loads(out.stdout.strip().splitlines()[-1])


HINTS_CODE = """
    import importlib, fomantic_qt
    {configure}
    res = {{}}
    for spec, args in {specs!r}:
        mod, cls = spec.split(".")
        m = importlib.import_module("fomantic_qt." + mod)
        s = getattr(m, cls)(*args).sizeHint()
        res[spec] = [s.width(), s.height()]
    print(json.dumps(res))
"""


class DefaultsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_the_defaults_are_fomantics_own(self):
        from fomantic_qt import config
        self.assertEqual(config.FOMANTIC_EM_PX, 14.0)
        self.assertEqual(config.root_px(), 14.0)
        self.assertEqual(config.css_px(11.0), 11.0)
        self.assertTrue(config.is_default())

    def test_size_hints_are_unchanged_at_the_defaults(self):
        for (spec, args), want in DEFAULT_HINTS.items():
            with self.subTest(spec):
                s = _make(spec, args).sizeHint()
                self.assertEqual((s.width(), s.height()), want)

    def test_the_default_family_is_the_bundled_lato(self):
        from fomantic_qt._box import font
        from fomantic_qt.button import Button
        from fomantic_qt.fonts import load_fonts
        self.assertEqual(Button("OK").font().family(), load_fonts())
        self.assertEqual(font(14.0, 400).family(), load_fonts())


class ConfiguredTest(unittest.TestCase):
    """configure(em_px=17, family=...) in a fresh interpreter."""

    @classmethod
    def setUpClass(cls):
        specs = [(s, a) for (s, a) in DEFAULT_HINTS if s in SCALED]
        cls.hints = _run(HINTS_CODE.format(
            configure="fomantic_qt.configure(em_px=17.0)", specs=specs))
        cls.defaults = _run(HINTS_CODE.format(configure="", specs=specs))

    def test_defaults_in_a_fresh_interpreter_match_the_record(self):
        for (spec, _), want in DEFAULT_HINTS.items():
            if spec in SCALED:
                self.assertEqual(tuple(self.defaults[spec]), want, spec)

    def test_sizes_scale_with_the_em(self):
        """Content sizes are 17/14 of the defaults, within 1 px."""
        ratio = 17.0 / 14.0
        for (spec, _), (w0, h0) in DEFAULT_HINTS.items():
            if spec not in SCALED:
                continue
            axes, margin = SCALED[spec]
            if isinstance(margin, str):
                mod = importlib.import_module("fomantic_qt." + spec.split(".")[0])
                margin = getattr(mod, margin)
            w1, h1 = self.hints[spec]
            fw, fh = FIXED_PX.get(spec, (0, 0))
            with self.subTest(spec):
                if "w" in axes:
                    self.assertLessEqual(
                        abs((w1 - 2 * margin - fw) - (w0 - 2 * margin - fw) * ratio), 1.0,
                        (w0, w1))
                else:
                    self.assertEqual(w1, w0)        # the caller's width, or all CSS px
                if "h" in axes:
                    self.assertLessEqual(
                        abs((h1 - 2 * margin - fh) - (h0 - 2 * margin - fh) * ratio), 1.0,
                        (h0, h1))
                elif spec in PX_HEIGHT:
                    self.assertEqual(h1, h0)        # all CSS px: a browser keeps it

    def test_the_family_reaches_text_bearing_widgets(self):
        got = _run("""
            import fomantic_qt
            fomantic_qt.configure(em_px=17.0, family="Noto Sans")
            from fomantic_qt._box import font
            from fomantic_qt.button import Button
            from fomantic_qt.checkbox import Checkbox
            from fomantic_qt._inline_glyph import italic_font
            print(json.dumps({"button": Button("OK").font().family(),
                              "checkbox": Checkbox("x").font().family(),
                              "box_font": font(17.0, 400).family(),
                              "italic": italic_font(17.0, False).family(),
                              "button_px": Button("OK").font().pixelSize()}))
            """)
        self.assertEqual(got, {"button": "Noto Sans", "checkbox": "Noto Sans",
                               "box_font": "Noto Sans", "italic": "Noto Sans",
                               "button_px": 17})

    def test_a_family_list_reaches_every_component_font_in_order(self):
        names = ["FQT Latin", "Noto Sans CJK TC", "Noto Sans TC", "Microsoft JhengHei"]
        got = _run(f"""
            import fomantic_qt
            fomantic_qt.configure(families={names!r})
            from fomantic_qt._box import font
            from fomantic_qt.button import Button
            from fomantic_qt.button_group import ButtonGroup
            from fomantic_qt.checkbox import Checkbox
            from fomantic_qt._inline_glyph import italic_font
            group = ButtonGroup(["一", "Two"])
            member = group.members()[0]
            print(json.dumps({{"group_member": member.font().families(),
                              "button": Button("OK").font().families(),
                              "checkbox": Checkbox("x").font().families(),
                              "box_font": font(17.0, 400).families(),
                              "box_font_layout": font(17.0, 700, hinting=True).families(),
                              "italic": italic_font(17.0, False).families(),
                              "primary": Button("OK").font().family()}}))
            """)
        for key in ("group_member", "button", "checkbox", "box_font", "box_font_layout", "italic"):
            self.assertEqual(got[key], names, key)
        self.assertEqual(got["primary"], names[0])

    BUNDLED = """
        import fomantic_qt
        from fomantic_qt import fonts
        from PySide6.QtGui import QFontDatabase, QRawFont
        from unittest import mock
        fomantic_qt.configure(families={names!r})
        loaded = lambda: "FQT Latin" in QFontDatabase.families()
        before = loaded()
        with mock.patch.object(fonts, "QFontDatabase", wraps=QFontDatabase) as database:
            from fomantic_qt.button import Button
            from fomantic_qt._box import font
            for _ in range(3):
                Button("OK").sizeHint()
            files = database.addApplicationFont.call_count
        faces = [QRawFont.fromFont(font(14.0, w)) for w in (400, 700)]
        print(json.dumps({{"before": before, "after": loaded(), "files": files,
                          "faces": [[f.familyName().lower(), f.styleName()] for f in faces]}}))
        """

    def test_the_bundled_font_in_a_list_is_loaded(self):
        """The example of docs/api.md, with no ``load_fonts()`` (issue #28)."""
        for names in (["FQT Latin", "No Such Family"], ["No Such Family", "fqt latin"]):
            with self.subTest(names):
                self.assertEqual(_run(self.BUNDLED.format(names=names)),
                                 {"before": False, "after": True, "files": 2,
                                  "faces": [["fqt latin", "Regular"], ["fqt latin", "Bold"]]})

    def test_a_list_without_the_bundled_font_loads_nothing(self):
        got = _run(self.BUNDLED.format(names=["No Such Family"]))
        self.assertEqual((got["after"], got["files"]), (False, 0))

    def test_a_question_before_the_application_does_not_lose_the_font(self):
        code = ("import fomantic_qt\nfrom fomantic_qt import config\n"
                "fomantic_qt.configure(families=['FQT Latin', 'X'])\n"
                "assert config.families() == ['FQT Latin', 'X']\n"
                "from PySide6.QtGui import QFontDatabase, QGuiApplication\n"
                "app = QGuiApplication([])\n"
                "config.families()\n"
                "assert 'FQT Latin' in QFontDatabase.families()\n")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, cwd=ROOT,
                             timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_family_alone_still_works(self):
        got = _run("""
            import fomantic_qt
            fomantic_qt.configure(family="Noto Sans")
            from fomantic_qt.button import Button
            print(json.dumps(Button("OK").font().families()))
            """)
        self.assertEqual(got, ["Noto Sans"])

    def test_family_and_families_together_are_refused(self):
        from fomantic_qt.config import configure
        with self.assertRaisesRegex(ValueError, "either family= or families="):
            configure(family="Noto Sans", families=["Noto Sans"])

    def test_malformed_families_are_refused(self):
        from fomantic_qt.config import configure
        with self.assertRaises(TypeError):
            configure(families="Noto Sans")
        with self.assertRaises(ValueError):
            configure(families=[])

    def test_the_default_font_is_the_bundled_family_alone(self):
        got = _run("""
            from fomantic_qt.button import Button
            print(json.dumps(Button("OK").font().families()))
            """)
        self.assertEqual(got, ["FQT Latin"])

    def test_configure_after_a_widget_exists_raises(self):
        got = _run("""
            import fomantic_qt
            from fomantic_qt.button import Button
            Button("OK")
            fomantic_qt.configure()               # the values in force: a no-op
            try:
                fomantic_qt.configure(em_px=17.0)
                print(json.dumps({"raised": False}))
            except RuntimeError as e:
                print(json.dumps({"raised": True, "msg": str(e)}))
            """)
        self.assertTrue(got["raised"])
        self.assertIn("before the first widget", got["msg"])

    def test_a_non_positive_em_is_refused(self):
        from fomantic_qt import configure
        with self.assertRaises(ValueError):
            configure(em_px=0)


# -- every em -> px conversion goes through fomantic_qt.config ----------------------------------

# Patterns that convert a length without the configured root: a px token parsed by hand, a
# `px` unit factor of 1, the emSize token parsed by hand.
FORBIDDEN = [
    (re.compile(r"return float\(v\[:-2\]\)\s*$", re.M), "a px token parsed without css_px"),
    (re.compile(r'\("px", 1\.0\)'), "a px unit factor of 1 (use css_px(1.0))"),
    (re.compile(r'float\((?:T|TOKENS)\["emSize"\]\[:-2\]\)'), "@emSize parsed by hand (root_px())"),
]
# A numeric literal 14 is the old root em; these lines are 14 for another reason.
ALLOWED_14 = {
    ("config.py", "FOMANTIC_EM_PX = 14.0"),
    ("search.py", "PAINT_OUTSET = 14"),      # shadow room around the results box, not an em
}


def scan(name: str, src: str) -> list[str]:
    """Findings for one module's source: forbidden patterns and numeric literals equal to 14."""
    out = [f"{name}: {why}" for rx, why in FORBIDDEN if rx.search(src)]
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type == tokenize.NUMBER and ast.literal_eval(t.string) == 14:
            line = t.line.strip()
            if not any(name == n and line.startswith(p) for n, p in ALLOWED_14):
                out.append(f"{name}:{t.start[0]}: literal 14: {line}")
    return out


class SourceScanTest(unittest.TestCase):
    def test_the_scan_catches_each_pattern(self):
        """Control: each forbidden form, planted in a synthetic module, is found."""
        bad = {
            "a": 'def f(v):\n    return float(v[:-2])\n',
            "b": 'X = (("rem", 1), ("px", 1.0))\n',
            "c": 'B = float(T["emSize"][:-2])\n',
            "d": 'def f(em: float = 14.0):\n    return em\n',
            "e": 'ROOT = 14\n',
        }
        for name, src in bad.items():
            with self.subTest(name):
                self.assertTrue(scan(name + ".py", src), src)
        self.assertEqual(scan("ok.py", 'def f(v):\n    return css_px(float(v[:-2]))\n'), [])

    def test_no_module_converts_a_length_on_its_own(self):
        modules = sorted(PKG.glob("*.py"))
        self.assertGreater(len(modules), 40)      # the corpus is the package
        findings = [f for p in modules for f in scan(p.name, p.read_text())]
        self.assertEqual(findings, [])

    def test_the_conversions_import_the_one_function(self):
        """A positive count: the modules that convert lengths take css_px / root_px from
        fomantic_qt.config (directly, or through _css.px / _len)."""
        users = [p.name for p in PKG.glob("*.py")
                 if re.search(r"^from fomantic_qt\.config import", p.read_text(), re.M)]
        self.assertGreaterEqual(len(users), 30, sorted(users))
        css = (PKG / "_css.py").read_text()
        self.assertIn("return float(v[:-2]) * px_unit(value)", css)
        self.assertIn("return 1.0 if isinstance(value, CssPx) else css_px(1.0)", css)


if __name__ == "__main__":
    unittest.main()
