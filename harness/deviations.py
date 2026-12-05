# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Load deviations.yaml and resolve which tier 4 checks a tag may skip.

Deviations are excluded from tier 4 only (acceptance spec section 6); the
loader refuses any entry naming another tier, so a deviation can never hide
an appearance or timing difference.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from harness import paths

KNOWN_CONDITIONS = ("fixture_has_disabled",)


class DeviationError(ValueError):
    pass


@dataclass(frozen=True)
class Deviation:
    id: str
    decided: str
    tiers: tuple[int, ...]
    components: frozenset[str]
    checks: frozenset[str]
    applies_when: dict
    decision: str


def _one(dev_id: str, raw: dict) -> Deviation:
    where = f"deviations.yaml: {dev_id}"
    if not raw.get("decided"):
        raise DeviationError(f"{where}: missing 'decided: <date>'")
    tiers = tuple(raw.get("tiers") or ())
    if tiers != (4,):
        raise DeviationError(f"{where}: tiers must be [4] (deviations never apply to "
                             f"tiers 1-3), got {list(tiers)}")
    checks = frozenset(raw.get("checks") or ())
    if not checks:
        raise DeviationError(f"{where}: 'checks' must name at least one observation key")
    cond = dict(raw.get("applies_when") or {})
    unknown = set(cond) - set(KNOWN_CONDITIONS)
    if unknown:
        raise DeviationError(f"{where}: unknown applies_when {sorted(unknown)}")
    return Deviation(id=dev_id, decided=str(raw["decided"]), tiers=tiers,
                     components=frozenset(raw.get("components") or ("all",)),
                     checks=checks, applies_when=cond,
                     decision=str(raw.get("decision") or ""))


def parse(data: dict) -> dict[str, Deviation]:
    return {k: _one(k, v) for k, v in ((data or {}).get("deviations") or {}).items()}


def load(path: Path = paths.DEVIATIONS) -> dict[str, Deviation]:
    return parse(yaml.safe_load(path.read_text()))


def skipped_keys(dev_id: str, devs: dict[str, Deviation], component: str,
                 fixture_disabled: list[bool]) -> frozenset[str]:
    """Observation keys a checkpoint tagged `deviation: dev_id` may skip.

    Raises DeviationError if the tag is unknown or used outside the
    deviation's declared scope, so a tag cannot silently widen.
    """
    if dev_id not in devs:
        raise DeviationError(f"unknown deviation {dev_id!r} (not in deviations.yaml)")
    d = devs[dev_id]
    if "all" not in d.components and component not in d.components:
        raise DeviationError(f"deviation {dev_id!r} does not list component {component!r}")
    if d.applies_when.get("fixture_has_disabled") and not any(fixture_disabled):
        raise DeviationError(f"deviation {dev_id!r} applies only when the fixture has a "
                             f"disabled specimen")
    return d.checks
