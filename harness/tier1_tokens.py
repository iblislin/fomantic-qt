# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 1: resolve the pinned Fomantic LESS variables and compare with a
component's Qt token table.

Resolution is done by the real LESS compiler (the `less` npm package pinned in
reference/package-lock.json) over Fomantic's own import chain for an element,
so lazy evaluation, scope overrides and colour functions such as
``saturate(darken(@primaryColor, 5), 10, relative)`` are evaluated exactly as
Fomantic's build evaluates them. A hand-written parser would have to
re-implement all of that and would silently diverge.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from harness import paths
from harness.values import normalise, parse_px


def _less_entry(element_type: str, element: str, names: list[str]) -> str:
    themes = paths.FOMANTIC / "src" / "themes"
    site = paths.FOMANTIC / "src" / "_site"
    # Mirrors src/theme.less for theme 'default' with the stock _site folder.
    lines = [
        f'@import "{themes}/default/globals/site.variables";',
        f'@import (optional) "{site}/globals/site.variables";',
        f'@import "{themes}/default/{element_type}s/{element}.variables";',
        f'@import (optional) "{site}/{element_type}s/{element}.variables";',
        ".fqt-tokens {",
    ]
    lines += [f"  fqt-{n}: @{n};" for n in names]
    lines.append("}")
    return "\n".join(lines) + "\n"


def resolve_less(names: list[str], element_type: str, element: str) -> dict[str, str]:
    """Return {name: resolved CSS text} as emitted by lessc."""
    src = _less_entry(element_type, element, names)
    with tempfile.TemporaryDirectory() as tmp:
        entry = Path(tmp) / "tokens.less"
        entry.write_text(src)
        proc = subprocess.run(["node", str(paths.LESSC), str(entry)],
                              capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"lessc failed:\n{proc.stderr}")
    out: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("fqt-"):
            key, _, value = line.partition(":")
            out[key[4:]] = value.strip().rstrip(";").strip()
    missing = set(names) - set(out)
    if missing:
        raise RuntimeError(f"lessc did not emit {sorted(missing)}")
    return out


def _normalise_less(value: str, kind: str, font_px: float, root_px: float):
    if kind == "length":
        return round(parse_px(value, font_px=font_px, root_px=root_px), 3)
    return normalise(value, kind)


def compare_tokens(specs, resolved: dict[str, str], tokens: dict[str, str],
                   font_px: float = 14.0, root_px: float = 14.0, own=()) -> dict:
    """Compare resolved LESS values with a Qt token table.

    A token missing from either side is a failure: the Qt table must hold
    exactly the variables the component declares in ``token_specs``, and the library's ``own``
    ones (``OwnToken``) at exactly the value of their entry.
    """
    names = [t.name for t in specs]
    rows, ok = [], True
    for spec in specs:
        ref_raw = resolved[spec.name]
        ref = _normalise_less(ref_raw, spec.kind, font_px, root_px)
        if spec.name not in tokens:
            rows.append({"name": spec.name, "kind": spec.kind, "less": ref_raw,
                         "reference": repr(ref), "qt": "MISSING", "pass": False})
            ok = False
            continue
        qt = normalise(tokens[spec.name], spec.kind)
        passed = qt == ref
        ok &= passed
        rows.append({"name": spec.name, "kind": spec.kind, "less": ref_raw,
                     "reference": repr(ref), "qt": repr(qt), "pass": passed})
    for t in own:
        if t.name in names:
            raise ValueError(f"{t.name!r} is a Fomantic variable and an own token")
        passed = tokens.get(t.name) == t.value
        ok &= passed
        rows.append({"name": t.name, "kind": "own", "less": f"(our own, #{t.issue}: {t.why})",
                     "reference": repr(t.value), "qt": repr(tokens.get(t.name, "MISSING")),
                     "pass": passed})
    for name in sorted(set(tokens) - set(names) - {t.name for t in own}):
        rows.append({"name": name, "kind": "?", "less": "(not in token_specs)",
                     "reference": "-", "qt": tokens[name], "pass": False})
        ok = False
    return {"tier": 1, "pass": ok, "rows": rows,
            "summary": f"{sum(r['pass'] for r in rows)}/{len(rows)} tokens equal"}


def run(component) -> dict:
    """Tier 1 for one component."""
    specs = component.token_specs
    resolved = resolve_less([t.name for t in specs], component.fomantic_type,
                            component.fomantic_name)
    return compare_tokens(specs, resolved, component.qt_tokens(),
                          component.font_px, component.root_px, component.own_tokens)
