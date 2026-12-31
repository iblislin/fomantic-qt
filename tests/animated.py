# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Make every animation of the library and print how long each runs, and on which curve.

    python tests/animated.py '{"easing": "ease-in"}'      # the arguments of configure()

tests/test_timing.py runs this in a process of its own, because the configuration is frozen by the
first widget. The last line is JSON:

- ``seen``: animation -> [[ms, curve], ...], without repeats, read back from Qt's animations; for an
  animation whose curve a step function applies, from what that function uses;
- ``bare``: the animations of Qt that got no ``Timing`` (a new component that does it alone);
- ``twice``: those with a curve of their own under a step function that applies one too.
"""

from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "soak")]

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QVariantAnimation  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from shiboken6 import getCppPointer  # noqa: E402

import components as soak  # noqa: E402
import fomantic_qt  # noqa: E402
from fomantic_qt import _alive, _timing  # noqa: E402


def curve_name(curve) -> str:
    """An easing for a curve: a name of ``EASINGS`` or ``QT_CURVES``, or a `cubic-bezier(...)`."""
    if isinstance(curve, _timing.CubicBezier):
        points = (curve.x1, curve.y1, curve.x2, curve.y2)
    elif curve.type() != QEasingCurve.Type.BezierSpline:
        return next((n for n, t in _timing.QT_CURVES.items() if t == curve.type()), curve.type().name)
    else:
        points = _timing.bezier_of(curve)
    points = tuple(round(v, 4) for v in points)
    return next((n for n, p in _timing.EASINGS.items() if p == points),
                f"cubic-bezier({', '.join(f'{v:g}' for v in points)})")


def main(configured: dict) -> dict:
    app = QApplication([])
    fomantic_qt.configure(**configured)
    given, tracks, clocked = {}, [], set()
    apply, clock, plan = _timing.Timing.apply, _timing.Timing.clock, _alive.LateAnimation._plan

    def applied(self, animation):
        given[getCppPointer(animation)[0]] = self.name
        clocked.discard(getCppPointer(animation)[0])
        apply(self, animation)

    def clocked_by(self, animation, share=None):
        given[getCppPointer(animation)[0]] = self.name
        clocked.add(getCppPointer(animation)[0])
        clock(self, animation, share)

    def planned(self, *args):
        tracks.append(self)
        plan(self, *args)
    _timing.Timing.apply, _timing.Timing.clock = applied, clocked_by
    _alive.LateAnimation._plan = planned

    # -- every component, and what only an argument or a call starts
    from fomantic_qt import card, progress, table
    from fomantic_qt.contrib.underline_link import UnderlineLink
    from fomantic_qt.input import Input
    from fomantic_qt.menu import ItemSpec, Menu
    from fomantic_qt.reveal import Reveal
    from fomantic_qt.search import layout_results
    from fomantic_qt.transition import TransitionBox
    more = {
        "card link": lambda: card.Cards([card.CardSpec(header="A card", header_link=True)]),
        "input icon": lambda: Input(icon="search"),
        "menu glide": lambda: Menu([ItemSpec("a", mark="blue"), ItemSpec("b")], "vertical", 0,
                                   glide=True),
        "progress unknown": lambda: progress.Progress(indeterminate=True),
        "reveal move": lambda: Reveal(soak.picture(), soak.picture(), "move"),
        **{f"transition {name}": lambda: TransitionBox(80, 40) for name in ("drop", "fly", "glow")},
        "table glow": lambda: table.Table(("a",), (("b",),), width=200.0),
        "underline link": lambda: UnderlineLink("A link"),
    }
    shown = {name: soak.shown(make) for name, make in {**soak.components(), **more}.items()}
    of = {name: widget for name, (_window, widget) in shown.items()}
    app.processEvents()
    of["menu glide"].set_item_mark(0, None, animate=True)
    of["sidebar"].show_panel()
    of["flyout"].show_panel()
    of["search"]._panel.set_layout(layout_results([], "standard", None))
    of["search"].show_results()
    for name, preset in (("transition", "fade"), ("transition drop", "drop"), ("transition fly", "fly")):
        of[name].transition.animate(preset + " out")
    of["transition glow"].transition.animate("glow")
    of["table glow"].glow_row(0)
    for track in tracks:
        track.anim                      # (made at its first use)

    # -- what the step functions use, for the animations that are only clocks
    steps = {
        "sidebar.panel": of["sidebar"]._ease, "flyout.panel": of["flyout"]._ease,
        "search.results": of["search"]._scale._run.curve,
        "transition.presets": of["transition"].transition._run.curve,
        "transition.drop": of["transition drop"].transition._run.curve,
        "transition.fly": of["transition fly"].transition._run.curve,
        "transition.glow": of["transition glow"].transition._run.curve,
        "table.glow": of["table glow"]._glow_curve,
        "progress.runner": progress._between(),
        "striped_progress.stripes": of["striped progress"]._stripes().curve,
    }
    seen, bare, twice = {}, [], []
    for a in app.findChildren(QAbstractAnimation):
        at = getCppPointer(a)[0]
        if at in given:
            curve = a.easingCurve()
            if at in clocked:
                if curve.type() != QEasingCurve.Type.Linear:
                    twice.append(given[at])
                curve = steps[given[at]]
            entry = [a.duration(), curve_name(curve)]
            if entry not in seen.setdefault(given[at], []):
                seen[given[at]].append(entry)
        elif isinstance(a, QVariantAnimation):
            bare.append(type(a.parent()).__name__)
    return {"seen": seen, "bare": bare, "twice": twice}


if __name__ == "__main__":
    print(json.dumps(main(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})))
