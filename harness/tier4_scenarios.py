# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 4: run one YAML scenario through both drivers and compare checkpoints."""

from __future__ import annotations

from pathlib import Path

import yaml


def _run_steps(driver, steps: list[dict], name_to_id) -> list[dict]:
    observed = []
    for i, step in enumerate(steps):
        if "press" in step:
            driver.press(step["press"])
        elif "click" in step:
            driver.click(name_to_id(step["click"]))
        elif "expect" in step:
            observed.append({"step": i, "expect": step["expect"], "state": driver.observe()})
        else:
            raise ValueError(f"unknown step {step}")
    return observed


def _subset(expect: dict, state: dict) -> dict:
    """Project an observed state onto the keys a checkpoint names."""
    out = {}
    for k, v in expect.items():
        if isinstance(v, dict):
            out[k] = {kk: state.get(k, {}).get(kk) for kk in v}
        else:
            out[k] = state.get(k)
    return out


class _BrowserAdapter:
    """Translate fixture names <-> gallery ids for the browser driver."""

    def __init__(self, drv, fixture):
        self.drv, self.fixture = drv, fixture
        self.ids = {k: v["specimen"] for k, v in fixture.items()}
        self.names = {v: k for k, v in self.ids.items()}
        drv.page.evaluate("() => document.activeElement && document.activeElement.blur()")
        drv.install_click_counters(list(self.ids.values()))

    def press(self, key):
        self.drv.press(key)

    def click(self, element_id):
        self.drv.click(element_id)

    def observe(self):
        st = self.drv.observe()
        return {"focused": self.names.get(st["focused"], st["focused"]),
                "clicks": {self.names[k]: v for k, v in st["clicks"].items()}}


def run_file(path: Path, browser_factory) -> dict:
    """browser_factory() -> context manager yielding a fresh BrowserDriver."""
    from harness import qt_driver

    sc = yaml.safe_load(path.read_text())
    fixture, steps = sc["fixture"], sc["steps"]
    with browser_factory() as drv:
        b_obs = _run_steps(_BrowserAdapter(drv, fixture), steps, lambda n: fixture[n]["specimen"])
    qpage = qt_driver.ScenarioPage(fixture)
    try:
        q_obs = _run_steps(qpage, steps, lambda n: n)
    finally:
        qpage.close()
    rows, ok = [], True
    for b, q in zip(b_obs, q_obs):
        bs, qs = _subset(b["expect"], b["state"]), _subset(q["expect"], q["state"])
        passed = bs == qs == b["expect"]
        ok &= passed
        rows.append({"step": b["step"], "expect": b["expect"], "browser": bs, "qt": qs,
                     "pass": passed})
    return {"file": str(path.name), "exploratory": bool(sc.get("exploratory")),
            "pass": ok, "rows": rows}
