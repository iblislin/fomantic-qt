# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Each store that keeps values for later has a limit, or says here why it needs none.

A cache of shadow images that kept every image made a process grow past 1 GB (0.20.1). This reads
the source and looks for the same shape: an ``lru_cache`` without a size, ``functools.cache``, and a
dict, list or set of a module or a class that a function adds to. A store is limited when each
function that adds to it also empties it, or takes entries out after a comparison, or calls a function
that does so, or when it is a ``deque`` with a ``maxlen``.

It does not see the stores of one object (``self._cache = {}``): for one of those, ask what makes a
new key."""

from __future__ import annotations

import ast
import pathlib
import unittest

import fomantic_qt

# The store has no limit of its own. The reason says what bounds it.
NO_LIMIT_NEEDED = {
    "_accessible.py:_made": "one for each widget that a screen reader asked for; PySide itself keeps them all too",
    "_box.py:Memo._all": "one for each Memo(), and each is a name of a module",
    "_box.py:_inset_tiles": "one tile for each inset shadow of a style and its corner radius",
    "checkbox.py:_REACH_CACHE": "one for each size of the toggle's knob: the root em",
    "checkbox.py:_SHADOW_CACHE": "the knob's size and one colour: the root em",
    "config.py:_defaults": "the variables of the components",
    "flag.py:_bitmap": "the flags in the package: ten",
    "fonts.py:_loaded": "the font files in the package: five",
    "frames.py:_clocks": "one for each frame rate: the refresh rates of the screens",
    "icon.py:_REGISTRY": "the icons that the application registers",
    "segment.py:_REACH_CACHE": "the outer shadows of the styles of a segment",
    "_synth_bold.py:_ascii_plain": "the fonts that draw bold text",
    "_painting.py:_events": "a stack: each paintEvent takes its entry away",
    "_painting.py:_open": "a stack: each paintEvent takes its entry away",
}

CONTAINERS = {"dict", "list", "set", "OrderedDict", "defaultdict", "deque", "Counter",
              "WeakKeyDictionary", "WeakValueDictionary", "WeakSet"}
ADDS = {"add", "append", "appendleft", "extend", "insert", "setdefault", "update"}
TAKES = {"pop", "popitem", "popleft"}


def _name(node) -> str:
    return getattr(node, "attr", getattr(node, "id", ""))


def _container(value) -> bool:
    if isinstance(value, (ast.Dict, ast.List, ast.Set, ast.DictComp, ast.ListComp, ast.SetComp)):
        return True
    if not isinstance(value, ast.Call) or _name(value.func) not in CONTAINERS:
        return False
    return not any(k.arg == "maxlen" for k in value.keywords)


def _unbounded_decorator(node) -> bool:
    if _name(node) == "cache":
        return True
    if not isinstance(node, ast.Call):
        return False
    if _name(node.func) == "cache":
        return True
    sizes = node.args[:1] + [k.value for k in node.keywords if k.arg == "maxsize"]
    return _name(node.func) == "lru_cache" and any(
        isinstance(s, ast.Constant) and s.value is None for s in sizes)


def _bound(body) -> dict[str, ast.expr]:
    out = {}
    for node in body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    out[target.id] = node.value
    return out


def _changes(function, is_store) -> tuple[bool, bool]:
    """(the function adds to the store, it also keeps the store in a limit)."""
    adds = empties = takes = compares = False
    for node in ast.walk(function):
        if isinstance(node, ast.Compare) and not all(
                isinstance(op, (ast.In, ast.NotIn, ast.Is, ast.IsNot)) for op in node.ops):
            compares = True
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and is_store(node.func.value):
            adds |= node.func.attr in ADDS
            empties |= node.func.attr == "clear"
            takes |= node.func.attr in TAKES
        elif isinstance(node, ast.Subscript) and is_store(node.value):
            adds |= isinstance(node.ctx, ast.Store) and not isinstance(node.slice, ast.Slice)
            takes |= isinstance(node.ctx, ast.Del)
        elif isinstance(node, ast.AugAssign) and is_store(node.target):
            adds = True
    return adds, empties or (takes and compares)


def _calls(function) -> set[str]:
    return {_name(n.func) for n in ast.walk(function) if isinstance(n, ast.Call)}


def stores(source: str) -> dict[str, bool]:
    """name -> it is limited, for the stores of one module that grow."""
    tree = ast.parse(source)
    out = {}
    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    for function in functions:
        if any(_unbounded_decorator(d) for d in function.decorator_list):
            out[function.name] = False
    for node in ast.walk(tree):         # f = functools.cache(g)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) \
                and _unbounded_decorator(node.value.func):
            out[_name(node.targets[0])] = False

    def look(key: str, is_store, where) -> None:
        found = [(f, *_changes(f, is_store)) for f in where]
        trims = {f.name for f, _adds, limited in found if limited}
        if any(adds for _f, adds, _limited in found):
            out[key] = all(limited or _calls(f) & trims for f, adds, limited in found if adds)

    for name, value in _bound(tree.body).items():
        if not _container(value):
            continue
        # (a function that binds the name itself, without ``global``, has a store of its own)
        see = [f for f in functions
               if any(isinstance(n, ast.Global) and name in n.names for n in ast.walk(f))
               or not any(isinstance(n, ast.Name) and n.id == name
                          and isinstance(n.ctx, ast.Store) for n in ast.walk(f))]
        look(name, lambda n, name=name: isinstance(n, ast.Name) and n.id == name, see)
    for cls in classes:
        methods = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        own = {t.attr for f in methods for t in ast.walk(f)      # self.x = ... hides the class's
               if isinstance(t, ast.Attribute) and isinstance(t.ctx, ast.Store)
               and isinstance(t.value, ast.Name) and t.value.id == "self"}
        for name, value in _bound(cls.body).items():
            if _container(value) and name not in own:
                owners = {"self", "cls", cls.name}
                look(f"{cls.name}.{name}",
                     lambda n, name=name, owners=owners: isinstance(n, ast.Attribute)
                     and n.attr == name and _name(n.value) in owners, methods)
    return out


def library() -> dict[str, bool]:
    root = pathlib.Path(fomantic_qt.__file__).parent
    return {f"{path.relative_to(root).as_posix()}:{name}": limited
            for path in sorted(root.rglob("*.py"))
            for name, limited in stores(path.read_text(encoding="utf-8")).items()}


PLANTED = """
import functools
from collections import OrderedDict, deque

_images = {}
_recent = deque(maxlen=8)
_kept: OrderedDict = OrderedDict()


@functools.lru_cache(maxsize=None)
def picture(size):
    return size


@functools.cache
def mask(size):
    return size


@functools.lru_cache(maxsize=4)
def small(size):
    return size


def draw(size):
    _images[size] = picture(size)
    _recent.append(size)


def keep(size):
    _kept[size] = size
    if len(_kept) > 8:
        _kept.popitem(last=False)


_trimmed = {}
_counted = {}


def keep_and_trim(size):
    _trimmed[size] = _counted[size] = size
    trim()
    count()


def trim():
    while len(_trimmed) > 8:
        _trimmed.pop(next(iter(_trimmed)))


def count():
    return len(_counted) > 8


def own_names():
    _images = {}
    _images[1] = 1


class Widget:
    seen = set()

    def paint(self):
        self.seen.add(self.width())
"""


class CacheScanTest(unittest.TestCase):
    def test_a_planted_store_is_found(self):
        self.assertEqual(stores(PLANTED), {"picture": False, "mask": False, "_images": False,
                                           "_kept": True, "_trimmed": True, "_counted": False,
                                           "Widget.seen": False})

    def test_each_store_has_a_limit_or_a_reason(self):
        found = library()
        # (controls: a store with a limit and one without that are known to be there)
        self.assertIs(found.get("_box.py:_SHADOW_CACHE"), True)
        self.assertIs(found.get("flag.py:_bitmap"), False)
        without = {name for name, limited in found.items() if not limited}
        self.assertEqual(sorted(without - set(NO_LIMIT_NEEDED)), [],
                         "give it a limit (see _SHADOW_CACHE), or say here what bounds it")
        self.assertEqual(sorted(set(NO_LIMIT_NEEDED) - without), [],
                         "no longer there, or it has a limit now: remove the line")


if __name__ == "__main__":
    unittest.main()
