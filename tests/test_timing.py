# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``configure(easing=..., animations=...)`` and the timing of every animation (``_timing``).

The configuration is process-wide and frozen by the first widget, so each case has a process of its
own: tests/animated.py makes every animation, and ``_run`` (test_configure) runs a short script."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

from fomantic_qt import _timing
from fomantic_qt._timing import ENDLESS, MOTION, NAMES, OWN
from harness import paths
from tests.test_configure import _run

# Every animation at the defaults: (ms, easing). Fomantic 2.9.4's CSS and JS, but for ``menu.glide``,
# ``menu.mark``, ``underline_link.line`` (the website's), ``striped_progress.stripes``, which are ours, and for the groups of a table, which
# are the accordion's. Read from 0.19.0 before the values had one home (`_timing`).
DEFAULTS = {
    "accordion.slide": (350, "easeOutQuad"), "accordion.fade": (350, "ease"),
    "accordion.chevron": (100, "ease"), "accordion.color": (100, "ease"),
    "accordion.background": (100, "ease"),
    "button.background-color": (100, "ease"), "button.color": (100, "ease"),
    "button.box-shadow": (100, "ease"), "button.opacity": (100, "ease"),
    "button.loading": (600, "straight"),
    "card.lift": (100, "ease"), "card.header": (100, "ease"),
    "checkbox.color": (100, "ease"), "checkbox.border": (100, "ease"),
    "checkbox.toggle": (300, "ease"),
    "comment.actions": (200, "ease"),
    "dimmer.fade": (500, "ease"),
    "dropdown.box-shadow": (100, "ease"), "dropdown.caret": (100, "ease"),
    "dropdown.clear": (100, "ease"), "dropdown.menu": (200, "ease"),
    "emoji.loading": (2000, "straight"),
    "feed.like": (200, "ease"),
    "flyout.panel": (500, "ease"),
    "form.color": (100, "ease"), "form.border-color": (100, "ease"), "form.prompt": (200, "ease"),
    "form_ui.loading": (600, "linear"),
    "icon.opacity": (100, "ease"), "icon.loading": (2000, "straight"),
    "input.border-color": (100, "ease"), "input.box-shadow": (100, "ease"),
    "input.color": (100, "ease"), "input.icon": (300, "ease"), "input.seam": (100, "ease"),
    "item.header": (100, "ease"),
    "label.background": (100, "ease"),
    "list.color": (100, "ease"), "list.padding-left": (100, "ease"),
    "list.background-color": (100, "ease"),
    "loader.turn": (600, "linear"),
    "menu.background": (100, "ease"), "menu.color": (100, "ease"),
    "menu.glide": (300, "ease-in-out"), "menu.mark": (300, "ease"),
    "message.opacity": (100, "ease"), "message.color": (100, "ease"),
    "message.background": (100, "ease"), "message.box-shadow": (100, "ease"),
    "message.close": (100, "ease"), "message.fade": (300, "ease"),
    "modal.dimmer": (500, "ease"), "modal.box": (500, "ease"),
    "nag.slide": (500, "easeOutQuad"), "nag.close": (200, "ease"),
    "placeholder.shimmer": (2000, "straight"),
    "popup.scale": (200, "ease"),
    "progress.width": (100, "ease"), "progress.background-color": (100, "ease"),
    "progress.sheen": (2000, "ease"), "progress.runner": (2000, "ease"),
    "rating.icon": (100, "ease"),
    "reveal.content": (500, "ease"), "reveal.move": (500, "cubic-bezier(0.175, 0.885, 0.32, 1)"),
    "search.border-color": (100, "ease"), "search.icon": (300, "ease"),
    "search.results": (200, "ease"), "search.loading": (600, "linear"),
    "shape.flip": (600, "ease-in-out"),
    "sidebar.panel": (500, "ease"),
    "slider.thumb": (300, "ease"),
    "step.background-color": (100, "ease"), "step.color": (100, "ease"),
    "step.opacity": (100, "ease"), "step.box-shadow": (100, "ease"),
    "striped_progress.stripes": (2000, "straight"),
    "table.header-background": (100, "ease"), "table.header-color": (100, "ease"),
    "table.row-background": (100, "ease"), "table.row-color": (100, "ease"),
    "table.slide": (350, "easeOutQuad"), "table.fade": (350, "ease"), "table.chevron": (100, "ease"),
    "toast.in": (500, "ease"), "toast.out": (500, "ease"), "toast.collapse": (500, "easeOutCubic"),
    "toast.close": (100, "ease"),
    "underline_link.line": (200, "ease"),
    "transition.presets": (300, "ease"), "transition.fly": (600, "ease"),
    "transition.drop": (400, "cubic-bezier(0.34, 1.61, 0.7, 1)"),
    "table.glow": (2000, "cubic-bezier(0.19, 1, 0.22, 1)"),
    "transition.glow": (2000, "cubic-bezier(0.19, 1, 0.22, 1)"),
}
WAIT = {"toast.wait": [[3000, "linear"]]}


def animated(**configured) -> dict:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    out = subprocess.run([sys.executable, str(paths.ROOT / "tests" / "animated.py"),
                          json.dumps(configured)], env=env, capture_output=True, text=True, timeout=180)
    if out.returncode != 0:
        raise AssertionError(f"subprocess failed:\n{out.stderr}")
    return json.loads(out.stdout.strip().splitlines()[-1])


class EveryAnimationTest(unittest.TestCase):
    maxDiff = None

    def check(self, want: dict, **configured) -> None:
        got = animated(**configured)
        self.assertEqual(got["bare"], [], "an animation with no Timing: use _timing.timing()")
        self.assertEqual(got["twice"], [], "the curve comes in twice")
        self.assertEqual(got["seen"], {**{n: [list(v)] for n, v in want.items()}, **WAIT})

    def test_the_names_and_the_table_are_the_same_set(self):
        self.assertEqual(set(NAMES), set(DEFAULTS))
        kinds = list(NAMES.values())
        self.assertEqual([kinds.count(k) for k in (MOTION, ENDLESS, OWN)], [81, 8, 4])

    def test_with_nothing_configured_each_has_fomantics_time_and_curve(self):
        self.check(DEFAULTS)

    def test_the_default_curve_reaches_each_one_but_the_endless_and_those_with_their_own(self):
        # (no animation has `ease-in` at the defaults, so each one that has it got it here)
        self.assertNotIn("ease-in", {easing for _ms, easing in DEFAULTS.values()})
        self.check({n: (ms, "ease-in" if NAMES[n] == MOTION else easing)
                    for n, (ms, easing) in DEFAULTS.items()}, easing="ease-in")

    def test_each_name_sets_its_own_animation_and_no_other(self):
        own = {n: (1001 + i, f"cubic-bezier(0.{100 + i}, 0, 0.5, 1)") for i, n in enumerate(NAMES)}
        self.check({n: (ms, _timing_text(easing)) for n, (ms, easing) in own.items()},
                   easing="ease-in", animations={n: f"{ms}ms {easing}" for n, (ms, easing) in own.items()})


def _timing_text(easing: str) -> str:
    """`cubic-bezier(0.100, ...)` as animated.py prints it."""
    return f"cubic-bezier({', '.join(f'{v:g}' for v in _timing.bezier(easing))})"


class ConfigureTest(unittest.TestCase):
    def test_one_animation_wins_over_its_component_then_the_variable_then_the_default(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt._timing import timing
            from fomantic_qt import menu, modal
            fomantic_qt.configure(
                easing="ease-in-out", variables={"menu.defaultEasing": "ease", "menu.defaultDuration": "0.2s"},
                animations={"modal": "300ms ease-out", "modal.box": "linear", "menu.color": "150ms",
                            "message": "ease-in", "loader.turn": "1s"})
            def of(name, ms=100.0, easing="ease"):
                t = timing(name, ms, easing)
                return [t.ms, t.easing]
            m = menu.Menu(("a", "b"))
            print(json.dumps({
                "box": of("modal.box"), "dimmer": of("modal.dimmer"), "popup": of("popup.scale"),
                "message": of("message.fade"), "loader": of("loader.turn", 600.0, "linear"),
                "ring": of("button.loading", 600.0, "straight"),
                "menu": [[t._planned[1].ms, t._planned[1].easing] for t in (m._bg[0], m._fg[0])]}))
        """)
        self.assertEqual(res, {
            "box": [300.0, "linear"], "dimmer": [300.0, "ease-out"], "popup": [100.0, "ease-in-out"],
            "message": [100.0, "ease-in"], "loader": [1000.0, "linear"], "ring": [600.0, "straight"],
            # a variable that the application set is not replaced by its default curve
            "menu": [[200.0, "ease"], [150.0, "ease"]]})

    def test_a_named_animation_wins_over_a_variable(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt.checkbox import Checkbox
            fomantic_qt.configure(variables={"checkbox.defaultEasing": "ease-in"},
                                  animations={"checkbox.toggle": "ease-out"})
            box = Checkbox("x", "toggle")
            print(json.dumps([t._planned[1].easing for t in (box._left, box._label)]))
        """)
        self.assertEqual(res, ["ease-out", "ease-in"])

    def test_a_duration_that_the_caller_gives_wins(self):
        res = _run("""
            import fomantic_qt
            from PySide6.QtWidgets import QWidget
            from fomantic_qt.contrib.striped_progress import StripedProgress
            from fomantic_qt.modal import Modal
            from fomantic_qt.progress import Progress
            from fomantic_qt.transition import TransitionBox
            fomantic_qt.configure(easing="ease-in", animations={
                "modal": "111ms", "transition": "222ms", "progress.runner": "333ms",
                "striped_progress.stripes": "444ms"})
            host = QWidget()
            boxes = [TransitionBox(80, 40) for _ in range(2)]
            for box, ms in zip(boxes, (None, 70)):
                box.transition.animate("fade out", ms)
            bars = [make(indeterminate=True, speed=speed) for make in (Progress, StripedProgress)
                    for speed in ("default", "slow")]
            modals = [Modal(host, "a", "b", (("OK", "primary"),), duration=ms) for ms in (None, 0, 50)]
            print(json.dumps({
                "modal": [m._box_anim.duration() for m in modals],
                "transition": [b.transition._run.anim.duration() for b in boxes],
                "bars": [b.loop_animation().duration() for b in bars]}))
        """)
        self.assertEqual(res, {"modal": [111, 0, 50], "transition": [222, 70],
                               "bars": [333, 4000, 444, 4000]})

    def test_a_step_function_applies_the_curve_once(self):
        """Half of the time is half of the way with `ease-in-out`, and 0.8024 with `ease`."""
        code = """
            import fomantic_qt
            from fomantic_qt import progress, transition
            from fomantic_qt.contrib.striped_progress import StripedProgress
            from fomantic_qt.flyout import FlyoutContext
            from fomantic_qt.sidebar import Pushable
            fomantic_qt.configure({configured})
            out = []
            for context in (Pushable(), FlyoutContext(None, "left", "A title", "a text")):
                context.resize(600, 400)
                context.show_panel()
                context._anim.pause()
                context._anim.setCurrentTime(250)
                out.append(context._q)
            box = transition.TransitionBox(80, 40)
            box.transition.animate("fade out")
            box.transition._run.anim.setCurrentTime(150)
            out.append(1.0 - box.transition.values()[0])
            out.append(progress.runner_values("pulsating", 0.5)["scale"])
            bar = StripedProgress(100)
            out.append(bar._offset_at(200) / bar.stripe_period())      # a tenth of 2 periods
            print(json.dumps(out))
        """
        for configured, want in (("", [0.8024] * 4 + [0.2]),
                                 ("easing='ease-in-out'", [0.5] * 4 + [0.2]),
                                 ("animations={'striped_progress.stripes': 'ease-in'}",
                                  [0.8024] * 4 + [0.034])):
            with self.subTest(configured):
                got = _run(code.format(configured=configured))
                for g, w in zip(got, want, strict=True):
                    self.assertAlmostEqual(g, w, delta=0.04 if w is want[-1] else 0.001)

    def test_a_wrong_value_is_refused_and_changes_nothing(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import config
            errors = []
            for wrong in (dict(easing="nonsense"), dict(easing=""), dict(easing="easeOutQuad"),
                          dict(easing="cubic-bezier(1.2, 0, 0.5, 1)"), dict(easing="cubic-bezier(0, 0, 1)"),
                          dict(easing=(0.42, 0, 0.58, 1)),
                          dict(animations={"modal.nothing": "ease"}), dict(animations={"nothing": "ease"}),
                          dict(animations={"loader": "ease"}), dict(animations={"toast.wait": "1s"}),
                          dict(animations={"modal": ""}), dict(animations={"modal": "ease ease"}),
                          dict(animations={"modal": "300"}), dict(animations={"modal": "0ms"}),
                          dict(animations={"modal": 300}), dict(animations={"modal": "300ms nonsense"}),
                          dict(variables={"progress.defaultEasing": "nonsense"}),
                          dict(variables={"progress.defaultEasing": "300ms"}),
                          dict(variables={"button.defaultEasing": "ease", "tokens.defaultEasing": "linear"})):
                try:
                    fomantic_qt.configure(**{"easing": "ease-in", **wrong})
                    errors.append(f"accepted: {wrong}")
                except (TypeError, ValueError) as error:
                    errors.append(type(error).__name__)
            print(json.dumps({"errors": errors, "after": [config.easing(), config.animations()]}))
        """)
        want = ["ValueError"] * 19
        want[5] = want[14] = "TypeError"
        self.assertEqual(res, {"errors": want, "after": [None, {}]})

    def test_a_component_with_only_an_endless_turn_names_it(self):
        with self.assertRaisesRegex(ValueError, "loader.turn"):
            _timing.parse_animation("loader", "ease")

    def test_what_a_browser_writes_is_read(self):
        for text, want in (("300ms", (300.0, None)), (".3s", (300.0, None)), ("ease", (None, "ease")),
                           ("0.3s ease-in-out", (300.0, "ease-in-out")), ("linear 1s", (1000.0, "linear")),
                           ("300ms cubic-bezier(0.42, 0, .58, 1)", (300.0, "cubic-bezier(0.42, 0, .58, 1)")),
                           ("cubic-bezier(.3,-0.5,.7,1.5)", (None, "cubic-bezier(.3,-0.5,.7,1.5)"))):
            with self.subTest(text):
                self.assertEqual(_timing.parse_animation("modal.box", text), want)
        self.assertEqual(_timing.bezier("cubic-bezier(.3,-0.5,.7,1.5)"), (0.3, -0.5, 0.7, 1.5))

    def test_the_variables_of_the_button_the_sidebar_and_the_flyout_work(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import flyout, sidebar
            from fomantic_qt.button import Button
            fomantic_qt.configure(easing="ease-out", variables={
                "button.defaultEasing": "cubic-bezier(0.1, 0, 0.5, 1)", "button.defaultDuration": "0.25s",
                "sidebar.duration": "0.7s", "sidebar.easing": "linear", "flyout.duration": "800ms"})
            button = Button("x")
            timings = [button._bg._planned[1], sidebar.panel_timing(), flyout.panel_timing()]
            print(json.dumps([[t.ms, t.easing] for t in timings]))
        """)
        self.assertEqual(res, [[250.0, "cubic-bezier(0.1, 0, 0.5, 1)"], [700.0, "linear"],
                               [800.0, "ease-out"]])

    def test_a_timing_that_was_read_freezes_the_configuration(self):
        res = _run("""
            import fomantic_qt
            from PySide6.QtWidgets import QWidget
            from fomantic_qt.transition import Transition
            fomantic_qt.configure(easing="ease-in", animations={"modal": "ease"})
            Transition(QWidget()).animate("fade out")     # (a widget of Qt: it reads no length)
            fomantic_qt.configure(easing="ease-in", animations={"modal": "ease"})   # the same: no-op
            out = []
            for other in (dict(easing="ease-in"), dict(easing="ease", animations={"modal": "ease"})):
                try:
                    fomantic_qt.configure(**other)
                    out.append("accepted")
                except RuntimeError:
                    out.append("refused")
            print(json.dumps(out))
        """)
        self.assertEqual(res, ["refused", "refused"])

    def test_no_answer_outlives_a_configuration_that_a_test_puts_back(self):
        """The tests of an application run in one process, and unfreeze the configuration."""
        res = _run("""
            import fomantic_qt
            from fomantic_qt import _timing, config
            out = []
            for configured in ({}, dict(easing="ease-in", animations={"popup": "1s"}), {}):
                config._frozen = False
                fomantic_qt.configure(**configured)
                t = [_timing.timing(name, 200, "ease") for name in ("modal.box", "popup.scale")]
                out.append([[x.ms, x.easing] for x in t])
            print(json.dumps(out))
        """)
        fomantics = [[200, "ease"], [200, "ease"]]
        self.assertEqual(res, [fomantics, [[200, "ease-in"], [1000.0, "ease-in"]], fomantics])

    def test_a_second_call_replaces_the_first(self):
        res = _run("""
            import fomantic_qt
            from fomantic_qt import _timing, config
            fomantic_qt.configure(easing="ease-in", animations={"modal": "1s"},
                                  variables={"menu.defaultEasing": "linear"})
            fomantic_qt.configure(easing="ease-out")
            from fomantic_qt.menu import TOKENS
            t = _timing.timing("modal.box", 500, "ease")
            print(json.dumps([t.ms, t.easing, TOKENS["defaultEasing"], type(TOKENS["defaultEasing"]).__name__]))
        """)
        self.assertEqual(res, [500, "ease-out", "ease", "str"])


if __name__ == "__main__":
    unittest.main()
