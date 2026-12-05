# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Load and validate coverage.yaml (acceptance spec section 7)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from harness import paths

STATUSES = ("done", "in-progress", "pending")
TIERS = (1, 2, 3, 4)
# Statuses that require a component module under harness/components/.
IMPLEMENTED = ("done", "in-progress")


class CoverageError(ValueError):
    pass


def _na_reason(text: str, where: str) -> str:
    if not isinstance(text, str) or not text.startswith("n/a:"):
        raise CoverageError(f"{where}: expected 'n/a: <reason>', got {text!r}")
    reason = text[len("n/a:"):].strip()
    if not reason:
        raise CoverageError(f"{where}: 'n/a' needs a reason")
    return reason


@dataclass(frozen=True)
class Row:
    name: str
    fomantic: tuple[str, ...]  # one or more '<group>/<name>' definitions
    status: str            # done | in-progress | pending | n/a
    na_reason: str | None = None
    milestone: int | None = None
    tiers: dict[int, str] = field(default_factory=dict)  # tier -> n/a reason
    reviewed: str | None = None
    notes: str = ""

    @property
    def is_na(self) -> bool:
        return self.status == "n/a"

    def tier_na(self, tier: int) -> str | None:
        """The recorded n/a reason for one tier, or None if the tier applies."""
        return self.tiers.get(tier)


@dataclass(frozen=True)
class Coverage:
    version: str
    rows: dict[str, Row]


def _row(name: str, raw: dict) -> Row:
    where = f"coverage.yaml: {name}"
    if not isinstance(raw, dict) or not raw.get("fomantic"):
        raise CoverageError(f"{where}: missing 'fomantic: <group>/<name>'")
    status = raw.get("status")
    na = None
    if isinstance(status, str) and status.startswith("n/a"):
        na = _na_reason(status, where)
        status = "n/a"
    elif status not in STATUSES:
        raise CoverageError(f"{where}: status must be one of {STATUSES} or 'n/a: <reason>', "
                            f"got {status!r}")
    if status == "done" and not raw.get("reviewed"):
        raise CoverageError(f"{where}: 'done' requires 'reviewed: <date>' (spec section 8)")
    tiers = {}
    for t, text in (raw.get("tiers") or {}).items():
        if int(t) not in TIERS:
            raise CoverageError(f"{where}: unknown tier {t!r}")
        tiers[int(t)] = _na_reason(text, f"{where} tier {t}")
    fom = raw["fomantic"]
    fom = tuple(fom) if isinstance(fom, list) else (str(fom),)
    return Row(name=name, fomantic=fom, status=status, na_reason=na,
               milestone=raw.get("milestone"), tiers=tiers,
               reviewed=str(raw["reviewed"]) if raw.get("reviewed") else None,
               notes=str(raw.get("notes") or ""))


def parse(data: dict) -> Coverage:
    if not isinstance(data, dict) or "components" not in data:
        raise CoverageError("coverage.yaml: missing 'components'")
    rows = {name: _row(name, raw) for name, raw in data["components"].items()}
    return Coverage(version=str(data.get("fomantic", "")), rows=rows)


def load(path: Path = paths.COVERAGE) -> Coverage:
    return parse(yaml.safe_load(path.read_text()))


def definitions_in(fomantic_root: Path) -> set[str]:
    """Every '<group>/<name>' under src/definitions of a Fomantic package."""
    base = fomantic_root / "src" / "definitions"
    return {f"{p.parent.name}/{p.stem}" for p in base.glob("*/*")
            if p.suffix in (".less", ".js")}


def missing_definitions(cov: Coverage, definitions: set[str]) -> list[str]:
    claimed = {d for r in cov.rows.values() for d in r.fomantic}
    return sorted(definitions - claimed)


def registry_problems(cov: Coverage, registered: set[str]) -> list[str]:
    """Rows and component modules must agree."""
    problems = []
    for name in sorted(registered):
        row = cov.rows.get(name)
        if row is None:
            problems.append(f"component module {name!r} has no coverage.yaml row")
        elif row.is_na:
            problems.append(f"component module {name!r} exists but its row is n/a")
    for name, row in sorted(cov.rows.items()):
        if row.status in IMPLEMENTED and name not in registered:
            problems.append(f"coverage row {name!r} is {row.status} but has no "
                            f"harness/components/{name.replace('-', '_')}.py")
    return problems


def counts(cov: Coverage) -> dict[str, int]:
    out = {s: 0 for s in (*STATUSES, "n/a")}
    for r in cov.rows.values():
        out[r.status] += 1
    return out
