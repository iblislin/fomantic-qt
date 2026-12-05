# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 4: run YAML scenarios through both drivers and compare checkpoints.

Scenario file (``scenarios/<component>/*.yaml``)::

    fixture:            # name -> specimen id of the component's gallery
      a: {specimen: btn-default}
    steps:
      - press: Tab      # Tab | Space | Enter
      - click: a
      - expect: {focused: a, clicks: {a: 0}}
      - expect: {focused: b}
        deviation: disabled-follows-qt   # skip exactly that deviation's keys

A checkpoint passes when, on every key it names that is not skipped, the
browser state, the Qt state and the expectation are all equal.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from harness import deviations as _dev


def _run_steps(driver, steps: list[dict]) -> list[dict]:
    observed = []
    for i, step in enumerate(steps):
        if "press" in step:
            driver.press(step["press"])
        elif "click" in step:
            driver.click(step["click"])
        elif "expect" in step:
            observed.append({"step": i, "state": driver.observe()})
        else:
            raise ValueError(f"unknown step {step}")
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


class _BrowserAdapter:
    """Fixture names <-> gallery ids for the browser driver."""

    def __init__(self, drv, fixture):
        self.drv = drv
        self.ids = {k: v["specimen"] for k, v in fixture.items()}
        self.names = {v: k for k, v in self.ids.items()}
        drv.page.evaluate("() => document.activeElement && document.activeElement.blur()")
        drv.install_click_counters(list(self.ids.values()))

    def press(self, key):
        self.drv.press(key)

    def click(self, name):
        self.drv.click(self.ids[name])

    def observe(self):
        st = self.drv.observe()
        return {"focused": self.names.get(st["focused"], st["focused"]),
                "clicks": {self.names[k]: v for k, v in st["clicks"].items()}}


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
    fixture, steps = sc["fixture"], sc["steps"]
    specs = {s.id: s for s in component.specimens()}
    unknown = sorted(v["specimen"] for v in fixture.values() if v["specimen"] not in specs)
    if unknown:
        raise ValueError(f"{path}: fixture names unknown specimens {unknown}")
    disabled = [specs[v["specimen"]].disabled for v in fixture.values()]
    # Resolve every tag before running anything: a bad tag is an error, not a skip.
    skips = {i: (_dev.skipped_keys(st["deviation"], devs, component.name, disabled)
                 if st.get("deviation") else frozenset())
             for i, st in enumerate(steps) if "expect" in st}

    with browser_factory() as drv:
        b_obs = _run_steps(_BrowserAdapter(drv, fixture), steps)
    qpage = qt_driver.ScenarioPage(component, fixture)
    try:
        q_obs = _run_steps(qpage, steps)
    finally:
        qpage.close()

    rows, ok = [], True
    for b, q in zip(b_obs, q_obs, strict=True):
        i = b["step"]
        row = compare_checkpoint(steps[i]["expect"], b["state"], q["state"], skips[i])
        row["step"] = i
        row["deviation"] = steps[i].get("deviation") or ""
        ok &= row["pass"]
        rows.append(row)
    exploratory = bool(sc.get("exploratory"))
    return {"file": path.name, "exploratory": exploratory, "pass": ok, "rows": rows,
            "skipped": sum(bool(r["skipped"]) for r in rows)}
