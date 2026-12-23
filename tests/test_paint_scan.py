# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Each ``paintEvent`` that has a loop looks at the exposed region, or says here why not (#53).

This reads the source. It cannot see what a repaint costs: tests/test_container_repaint.py does."""

from __future__ import annotations

import ast
import pathlib
import unittest

import fomantic_qt

# The loop runs a few times whatever the application puts in the widget.
NEED_NOT = {
    "Button": "its shadows: three at most",
    "CenteredProgress": "the characters of a percentage: four at most",
    "Divider": "the two lines beside the text of a vertical divider",
    "Icon": "its shadows: one at most",
    "Label": "the four borders of its arrow",
    "Loader": "the lines of its text; its ring turns all the time, and most of it with the ring",
    "Search": "the two sides of an arc",
    "Shape": "the two sides that a turn shows",
    "Statistic": "the lines of its value",
}
# The loop does run over the content: these are still to be corrected. Do not add one.
NOT_YET = {
    "Calendar": "the cells of a page: 49 at most",
    "Flyout": "the lines of its content",
    "Popup": "the lines of its content",
    "_Panel": "the rows of an open dropdown menu, which lies over the page",
    "_Results": "the rows of the open results of a search, which lie over the page",
}
REGION = {"Exposed", "exposed_now"}
PAINTERS = {"p", "lp", "painter"}


def paint_events(sources: dict[str, str]) -> dict[str, tuple[bool, bool]]:
    """class -> (its paintEvent has a loop, it looks at the exposed region). The functions of the
    same module that it gives its painter to count as a part of it."""
    out = {}
    for text in sources.values():
        tree = ast.parse(text)
        classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        # (by name alone: `_Results` gives its painter to a method of the `Search` it belongs to)
        functions = {n.name: n for where in (*classes, tree) for n in where.body
                     if isinstance(n, ast.FunctionDef) and n.name != "paintEvent"}
        for cls in classes:
            methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
            if "paintEvent" not in methods:
                continue
            seen, todo = set(), [methods["paintEvent"]]
            loop = region = False
            while todo:
                f = todo.pop()
                if f.name in seen:
                    continue
                seen.add(f.name)
                for n in ast.walk(f):
                    loop |= isinstance(n, (ast.For, ast.While))
                    region |= isinstance(n, ast.Name) and n.id in REGION
                    if not isinstance(n, ast.Call) or not any(
                            isinstance(a, ast.Name) and a.id in PAINTERS for a in n.args):
                        continue
                    name = getattr(n.func, "attr", getattr(n.func, "id", ""))
                    called = methods.get(name) or functions.get(name)
                    if called is not None:
                        todo.append(called)
            out[cls.name] = (loop, region)
    return out


def library() -> dict[str, str]:
    root = pathlib.Path(fomantic_qt.__file__).parent
    return {str(path.relative_to(root)): path.read_text(encoding="utf-8")
            for path in sorted(root.rglob("*.py"))}


class ScanTest(unittest.TestCase):
    def test_a_paint_event_with_a_loop_looks_at_the_exposed_region(self):
        found = paint_events(library())
        self.assertGreater(len(found), 50)                          # the scan sees them
        self.assertEqual(found["Table"], (True, True))
        blind = {name for name, (loop, region) in found.items() if loop and not region}
        known = {**NEED_NOT, **NOT_YET}
        self.assertEqual(blind - set(known), set(),
                         "draw only the items that touch _box.Exposed(event.region())")
        self.assertEqual(set(known) - blind, set(), "remove these from the lists above")

    def test_the_scan_sees_a_loop_in_a_function_that_gets_the_painter(self):
        source = """
class Direct:
    def paintEvent(self, event):
        for x in self.items: self.draw(x)
class Method:
    def paintEvent(self, event):
        self._paint(p)
    def _paint(self, p):
        while self.more(): p.drawText(x)
class Function:
    def paintEvent(self, event):
        paint_it(p, self.items)
class Guarded:
    def paintEvent(self, event):
        exposed = Exposed(event.region())
        for x in self.items: self.draw(x)
class NoLoop:
    def paintEvent(self, event):
        self.layout()
    def layout(self):
        for x in self.items: self.place(x)
def paint_it(p, items):
    for x in items: p.drawText(x)
"""
        self.assertEqual(paint_events({"x.py": source}), {
            "Direct": (True, False), "Method": (True, False), "Function": (True, False),
            "Guarded": (True, True), "NoLoop": (False, False)})


if __name__ == "__main__":
    unittest.main()
