# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""No module but ``_timing`` makes or sets a curve or a duration, so ``configure()`` reaches a new
animation too, and each name in the source is a name of ``_timing.NAMES``.

This reads the source. tests/test_timing.py makes the animations and reads the values back."""

from __future__ import annotations

import ast
import pathlib
import unittest

import fomantic_qt
from fomantic_qt._timing import NAMES, WAITS

ROOT = pathlib.Path(fomantic_qt.__file__).parent
CURVES = {"QEasingCurve", "CubicBezier", "addCubicBezierSegment", "easing_curve", "bezier"}
SETTERS = {"setEasingCurve", "setDuration"}
# What starts an animation, and the argument that must be its Timing. ``Endless`` and the tracks take
# it themselves; an ``animation(...)`` gets it in the function that makes it.
TIMED = {"Track": 3, "LateRun": 1, "Endless": 1}
MAKERS = {"animation", "QVariantAnimation", "QPropertyAnimation"}
NOT_HERE = {"_timing.py", "_alive.py"}


def name_of(node: ast.AST) -> str:
    f = node.func if isinstance(node, ast.Call) else node
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def asked(text: str) -> list[str]:
    """The names that this source gives to ``timing()``: a text, or its fixed start and a ``*``."""
    out = []
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Call) and name_of(n) == "timing" and n.args:
            first = n.args[0]
            if isinstance(first, ast.Constant):
                out.append(first.value)
            elif isinstance(first, ast.JoinedStr) and isinstance(first.values[0], ast.Constant):
                out.append(first.values[0].value + "*")
    return out


def faults(text: str) -> list[str]:
    """What this source does with a curve, a duration or an animation without ``_timing``."""
    out, tree = [], ast.parse(text)
    functions = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    # What the harness reads (a transition that is only declared) and the solver of `sample()`.
    free = {id(x) for f in functions if f.name in ("declared_transitions", "_curve")
            for x in ast.walk(f)}
    for n in ast.walk(tree):
        if id(n) in free or not isinstance(n, ast.Call):
            continue
        name = name_of(n)
        if name in CURVES:
            out.append(f"{n.lineno}: {name}() makes a curve")
        elif name in SETTERS:
            out.append(f"{n.lineno}: {name}()")
        elif name in TIMED:
            if len(n.args) <= TIMED[name] or not isinstance(n.args[TIMED[name]], (ast.Call, ast.Name,
                                                                                 ast.Subscript)):
                out.append(f"{n.lineno}: {name}() without a Timing")
        elif name == "Timing":
            out.append(f"{n.lineno}: a Timing that timing() did not make")
    for f in functions:
        inner = {id(x) for g in ast.walk(f) if isinstance(g, ast.FunctionDef) and g is not f
                 for x in ast.walk(g)}
        calls = [name_of(x) for x in ast.walk(f) if isinstance(x, ast.Call) and id(x) not in inner]
        if MAKERS & set(calls) and not {"apply", "clock"} & set(calls):
            out.append(f"{f.lineno}: {f.name}() makes an animation and gives it no Timing")
    return out


class ScanTest(unittest.TestCase):
    def sources(self) -> dict[str, str]:
        found = {str(f.relative_to(ROOT)): f.read_text(encoding="utf-8")
                 for f in sorted(ROOT.rglob("*.py")) if f.name not in NOT_HERE}
        self.assertGreater(len(found), 50)
        return found

    def test_no_module_has_a_curve_or_a_duration_of_its_own(self):
        found = {name: faults(text) for name, text in self.sources().items()}
        self.assertEqual({k: v for k, v in found.items() if v}, {},
                         "take both from _timing.timing(name, ...)")

    def test_the_names_in_the_source_are_those_of_the_table(self):
        names = [n for text in self.sources().values() for n in asked(text)]
        self.assertGreater(len(names), 50)                     # the scan sees them
        for name in names:
            with self.subTest(name):
                self.assertTrue(name in NAMES or name in WAITS or (
                    name.endswith("*") and any(n.startswith(name[:-1]) for n in NAMES)))

    def test_the_scan_sees_each_way_round_it(self):
        for bad in ("c = QEasingCurve(QEasingCurve.Type.OutQuad)", "a.setEasingCurve(c)",
                    "a.setDuration(200)", "c = _css.easing_curve('ease')", "s = CubicBezier(0, 0, 1, 1)",
                    "t = Track(self, 'x', 0.0, 200, 'ease', self.update)", "t = Timing('x', 200, 'ease')",
                    "s = Endless(self, 600, self.update)", "r = LateRun(self)",
                    "def f(self):\n    a = animation(self)\n    a.start()",
                    "def f(self):\n    a = animation(self)\n    def g():\n        t.apply(a)"):
            self.assertEqual(len(faults(bad)), 1, bad)
        for good in ("t = Track(self, 'x', 0.0, timing('x.y', 200, 'ease'), self.update)",
                     "t = Track(self, 'x', 0.0, fade, self.update)",
                     "s = Endless(self, timing('x.y', 600, 'linear'), self.update)",
                     "def f(self):\n    a = animation(self)\n    timing('x.y', 1, 'ease').apply(a)",
                     "def declared_transitions(w):\n    return easing_curve('ease')"):
            self.assertEqual(faults(good), [], good)
        self.assertEqual(asked("timing('a.b', 1, 'ease'); timing(f'c.{p}', 1, 'ease')"), ["a.b", "c.*"])


if __name__ == "__main__":
    unittest.main()
