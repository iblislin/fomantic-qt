# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 4: run YAML scenarios through both drivers and compare checkpoints.

Scenario file (``scenarios/<component>/*.yaml``)::

    fixture:            # name -> specimen id of the component's gallery
      a: {specimen: btn-default}
    steps:
      - press: Tab                      # a key from KEYS (aliases: ArrowDown, Esc, ...)
      - type: "ab"                      # text into the focused element
      - hover: a                        # pointer to the centre of a fixture member ...
      - click: {target: a, part: icon}  # ... or of one of its named parts
      - drag: {target: a, part: thumb, by: [40, 0]}  # press on the part, travel (dx, dy) px, release
      - act: {target: a, name: show}    # one of the component's `actions` (an API call)
      - wait_animation                  # settle every running animation
      - wait: 80                        # let 80 ms pass (timers, delays) on a clock that only the
                                        # steps move (BrowserDriver.pause_time, harness.qt_clock)
      - expect: {focused: a, clicks: {a: 0}, open: {a: true}}
      - expect: {focused: b}
        deviation: disabled-follows-qt  # skip exactly that deviation's keys

Checkpoint keys are the built-ins (``focused`` and ``hovered``: the fixture
member containing the focused / hovered element, or null; ``clicks``:
activations per member) plus the component's declared ``observables``
(``harness.component.Observable``), read per member. A per-member key takes
a mapping ``{member: value}``, or a bare value when the fixture has exactly
one member. Any other key is an error before anything runs: an unread key
would project to null on both sides and pass vacuously.

A checkpoint passes when, on every key it names that is not skipped, the
browser state, the Qt state and the expectation are all equal.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from harness import deviations as _dev

# Canonical key name -> Playwright key. harness.qt_driver.QT_KEYS maps the
# same names to Qt; a test keeps the two sets equal.
KEYS = {"Tab": "Tab", "Shift+Tab": "Shift+Tab", "Space": "Space", "Enter": "Enter",
        "Escape": "Escape", "Up": "ArrowUp", "Down": "ArrowDown", "Left": "ArrowLeft",
        "Right": "ArrowRight", "Home": "Home", "End": "End", "Backspace": "Backspace",
        "PageUp": "PageUp", "PageDown": "PageDown"}
KEY_ALIASES = {"ArrowUp": "Up", "ArrowDown": "Down", "ArrowLeft": "Left",
               "ArrowRight": "Right", "Esc": "Escape", "Return": "Enter"}
BUILTIN_OBSERVABLES = ("focused", "hovered", "clicks")
_MEMBER_SCALAR = ("focused", "hovered")  # value: a member name or null
OPS = ("press", "type", "click", "hover", "drag", "act", "wait_animation", "wait", "expect")


class ScenarioError(ValueError):
    pass


@dataclass(frozen=True)
class Step:
    index: int
    op: str
    arg: Any = None             # key | text | member name | normalised expect
    part: str | None = None     # click / hover / drag on a named part
    deviation: str | None = None
    by: tuple[float, float] | None = None   # drag: pointer travel in px (dx, dy)
    action: str | None = None   # act: the component's action name


# -- parsing and validation (before anything runs) ----------------------------

def _target(component, names, raw, where) -> tuple[str, str | None]:
    if isinstance(raw, str):
        name, part = raw, None
    elif isinstance(raw, dict) and set(raw) <= {"target", "part"} and "target" in raw:
        name, part = raw["target"], raw.get("part")
    else:
        raise ScenarioError(f"{where}: target must be a member name or "
                            f"{{target: <member>, part: <part>}}, got {raw!r}")
    if name not in names:
        raise ScenarioError(f"{where}: {name!r} is not a fixture member {sorted(names)}")
    if part is not None and part not in component.part_names():
        raise ScenarioError(f"{where}: {component.name} declares no part {part!r} "
                            f"(known: {sorted(component.part_names())})")
    return name, part


def _expect(component, names: list[str], raw, where) -> dict:
    if not isinstance(raw, dict) or not raw:
        raise ScenarioError(f"{where}: expect needs a non-empty mapping, got {raw!r}")
    declared = {o.name for o in component.observables}
    out = {}
    for k, v in raw.items():
        if k in _MEMBER_SCALAR:
            if v is not None and v not in names:
                raise ScenarioError(f"{where}: {k}: {v!r} is not a fixture member or null")
            out[k] = v
        elif k == "clicks" or k in declared:
            if isinstance(v, dict):
                extra = sorted(set(v) - set(names))
                if extra:
                    raise ScenarioError(f"{where}: {k}: {extra} are not fixture members")
                out[k] = dict(v)
            elif len(names) == 1:
                out[k] = {names[0]: v}
            else:
                raise ScenarioError(f"{where}: {k}: a bare value needs a one-member fixture; "
                                    f"use {{member: value}}")
        else:
            raise ScenarioError(f"{where}: unknown checkpoint key {k!r}; known: built-ins "
                                f"{list(BUILTIN_OBSERVABLES)} and {component.name}'s "
                                f"observables {sorted(declared)}")
    return out


def prepare(component, sc: dict, where: str) -> list[Step]:
    """Validate a loaded scenario and return its normalised steps."""
    names = list(sc["fixture"])
    steps = []
    for i, raw in enumerate(sc["steps"]):
        at = f"{where}: step {i}"
        if raw == "wait_animation":
            raw = {"wait_animation": None}
        if not isinstance(raw, dict):
            raise ScenarioError(f"{at}: unknown step {raw!r}")
        ops = [k for k in raw if k in OPS]
        extra = sorted(set(raw) - set(OPS) - {"deviation"})
        if len(ops) != 1 or extra:
            raise ScenarioError(f"{at}: a step has exactly one of {list(OPS)}, got {raw!r}")
        op, arg = ops[0], raw[ops[0]]
        if "deviation" in raw and op != "expect":
            raise ScenarioError(f"{at}: only an expect step may carry a deviation tag")
        if op == "press":
            key = KEY_ALIASES.get(arg, arg)
            if key not in KEYS:
                raise ScenarioError(f"{at}: unknown key {arg!r}; known: {sorted(KEYS)}")
            steps.append(Step(i, op, key))
        elif op == "type":
            if not isinstance(arg, str):
                raise ScenarioError(f"{at}: type needs a string, got {arg!r}")
            steps.append(Step(i, op, arg))
        elif op in ("click", "hover"):
            name, part = _target(component, names, arg, at)
            steps.append(Step(i, op, name, part))
        elif op == "drag":
            by = arg.get("by") if isinstance(arg, dict) else None
            if (not isinstance(arg, dict) or set(arg) != {"target", "part", "by"}
                    or not isinstance(by, (list, tuple)) or len(by) != 2
                    or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in by)):
                raise ScenarioError(f"{at}: drag needs {{target: <member>, part: <part>, "
                                    f"by: [dx, dy]}} (px the pointer travels), got {arg!r}")
            name, part = _target(component, names, {"target": arg["target"],
                                                    "part": arg["part"]}, at)
            if part is None:
                raise ScenarioError(f"{at}: drag needs a part to grab, got {arg!r}")
            steps.append(Step(i, op, name, part, by=(float(by[0]), float(by[1]))))
        elif op == "act":
            if (not isinstance(arg, dict) or set(arg) != {"target", "name"}
                    or not isinstance(arg["name"], str)):
                raise ScenarioError(f"{at}: act needs {{target: <member>, name: <action>}}, "
                                    f"got {arg!r}")
            name, _ = _target(component, names, arg["target"], at)
            if arg["name"] not in component.actions:
                raise ScenarioError(f"{at}: {component.name} declares no action {arg['name']!r} "
                                    f"(known: {sorted(component.actions)})")
            steps.append(Step(i, op, name, action=arg["name"]))
        elif op == "wait_animation":
            steps.append(Step(i, op))
        elif op == "wait":
            if isinstance(arg, bool) or not isinstance(arg, (int, float)) or not 0 < arg <= 5000:
                raise ScenarioError(f"{at}: wait needs a number of milliseconds in (0, 5000], "
                                    f"got {arg!r}")
            steps.append(Step(i, op, arg))
        else:
            steps.append(Step(i, op, _expect(component, names, arg, at),
                              deviation=raw.get("deviation")))
    return steps


def wants(expect: dict) -> dict[str, tuple[str, ...] | None]:
    """What a driver must read for a checkpoint: key -> members (None: scalar key)."""
    return {k: (None if k in _MEMBER_SCALAR else tuple(v)) for k, v in expect.items()}


# -- running --------------------------------------------------------------

def run_steps(driver, steps: list[Step], observed: list[dict] | None = None) -> list[dict]:
    """Drive one side; return the observed state at every checkpoint. They are added to ``observed``, so
    a caller has those before a step that raises."""
    observed = [] if observed is None else observed
    for st in steps:
        if st.op == "press":
            driver.press(st.arg)
        elif st.op == "type":
            driver.type(st.arg)
        elif st.op == "click":
            driver.click(st.arg, st.part)
        elif st.op == "hover":
            driver.hover(st.arg, st.part)
        elif st.op == "drag":
            driver.drag(st.arg, st.part, *st.by)
        elif st.op == "act":
            driver.act(st.arg, st.action)
        elif st.op == "wait_animation":
            driver.wait_animation()
        elif st.op == "wait":
            driver.wait(st.arg)
        elif st.op == "expect":
            observed.append({"step": st.index, "state": driver.observe(wants(st.arg))})
        else:  # prepare() admits nothing else
            raise ScenarioError(f"unknown step op {st.op!r}")
    return observed


def _project(expect: dict, state: dict) -> dict:
    """Project an observed state onto the keys a checkpoint names."""
    out = {}
    for k, v in expect.items():
        if isinstance(v, dict):
            out[k] = {kk: (state.get(k) or {}).get(kk) for kk in v}
        else:
            out[k] = state.get(k)
    return out


def compare_checkpoint(expect: dict, b_state: dict, q_state: dict,
                       skip: frozenset[str] = frozenset()) -> dict:
    """Compare one checkpoint, skipping exactly the keys in ``skip``."""
    skipped = sorted(k for k in expect if k in skip)
    kept = {k: v for k, v in expect.items() if k not in skip}
    bs, qs = _project(kept, b_state), _project(kept, q_state)
    return {"expect": expect, "browser": _project(expect, b_state),
            "qt": _project(expect, q_state), "skipped": skipped,
            "pass": bs == qs == kept}


def evaluate(file: str, exploratory: bool, steps: list[Step], skips: dict[int, frozenset],
             b_obs: list[dict], q_obs: list[dict]) -> dict:
    """Compare both sides' observations checkpoint by checkpoint."""
    by_index = {st.index: st for st in steps}
    rows, ok = [], True
    for b, q in zip(b_obs, q_obs, strict=True):
        st = by_index[b["step"]]
        row = compare_checkpoint(st.arg, b["state"], q["state"],
                                 skips.get(st.index, frozenset()))
        row["step"] = st.index
        row["deviation"] = st.deviation or ""
        ok &= row["pass"]
        rows.append(row)
    return {"file": file, "exploratory": exploratory, "pass": ok, "rows": rows,
            "skipped": sum(bool(r["skipped"]) for r in rows)}


class _BrowserAdapter:
    """Fixture names <-> gallery ids for the browser driver."""

    def __init__(self, drv, fixture, component):
        self.drv, self.component = drv, component
        self.ids = {k: v["specimen"] for k, v in fixture.items()}
        self.names = {v: k for k, v in self.ids.items()}
        drv.page.evaluate("() => document.activeElement && document.activeElement.blur()")
        drv.install_click_counters(list(self.ids.values()))
        drv.pause_time()  # page time moves only by the steps (BrowserDriver.pause_time)

    def _sel(self, part):
        return None if part is None else self.component.part_selector(part)

    def press(self, key):
        self.drv.press(KEYS[key])
        self.drv.step_time()

    def type(self, text):
        self.drv.type(text)
        self.drv.step_time()

    def click(self, name, part=None):
        self.drv.click(self.ids[name], self._sel(part))
        self.drv.step_time()

    def hover(self, name, part=None):
        self.drv.hover(self.ids[name], self._sel(part))
        self.drv.step_time()

    def drag(self, name, part, dx, dy):
        self.drv.drag(self.ids[name], self._sel(part), dx, dy)
        self.drv.step_time()

    def act(self, name, action):
        self.drv.act(self.ids[name], self.component.actions[action])
        self.drv.step_time()

    def wait_animation(self):
        self.drv.wait_animation()

    def wait(self, ms):
        self.drv.wait(ms)

    def observe(self, want):
        roots = list(self.ids.values())
        out = {}
        for k, members in want.items():
            if k == "focused":
                out[k] = self.names.get(self.drv.focused_root(roots))
            elif k == "hovered":
                out[k] = self.names.get(self.drv.hovered_root(roots))
            elif k == "clicks":
                clicks = self.drv.clicks()
                out[k] = {m: clicks[self.ids[m]] for m in members}
            else:
                js = self.component.observable(k).js
                out[k] = {m: self.drv.read(self.ids[m], js) for m in members}
        return out


def load(path: Path) -> dict:
    sc = yaml.safe_load(path.read_text())
    if not isinstance(sc, dict) or "fixture" not in sc or "steps" not in sc:
        raise ValueError(f"{path}: a scenario needs 'fixture' and 'steps'")
    return sc


def run_file(component, path: Path, browser_factory, devs=None) -> dict:
    """browser_factory() -> context manager yielding a fresh BrowserDriver."""
    from harness import qt_driver

    devs = _dev.load() if devs is None else devs
    sc = load(path)
    fixture = sc["fixture"]
    specs = {s.id: s for s in component.specimens()}
    unknown = sorted(v["specimen"] for v in fixture.values() if v["specimen"] not in specs)
    if unknown:
        raise ValueError(f"{path}: fixture names unknown specimens {unknown}")
    steps = prepare(component, sc, path.name)
    disabled = [specs[v["specimen"]].disabled for v in fixture.values()]
    # Resolve every tag before running anything: a bad tag is an error, not a skip.
    skips = {st.index: _dev.skipped_keys(st.deviation, devs, component.name, disabled)
             for st in steps if st.op == "expect" and st.deviation}

    with browser_factory() as drv:
        b_obs = run_steps(_BrowserAdapter(drv, fixture, component), steps)
    qpage = qt_driver.ScenarioPage(component, fixture)
    try:
        return run_qt(path.name, bool(sc.get("exploratory")), steps, skips, b_obs, qpage)
    finally:
        qpage.close()


def run_qt(file: str, exploratory: bool, steps: list[Step], skips: dict[int, frozenset],
           b_obs: list[dict], qpage) -> dict:
    """Drive the Qt side and compare. After a checkpoint that differs, a later step can be impossible
    (a click on a toast that is gone): the scenario then stops there and has failed. An error with no
    difference before it is an error."""
    q_obs: list[dict] = []
    try:
        run_steps(qpage, steps, q_obs)
    except Exception as error:  # noqa: BLE001 - raised again, or in the result
        done = evaluate(file, exploratory, steps, skips, b_obs[:len(q_obs)], q_obs)
        if done["pass"]:
            raise
        return {**done, "stopped": repr(error)}
    return evaluate(file, exploratory, steps, skips, b_obs, q_obs)
