# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 1: resolve the pinned Fomantic LESS variables and compare with TOKENS.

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
from dataclasses import dataclass
from pathlib import Path

from harness import paths
from harness.values import normalise, parse_px

# The button's font size is `@medium` (1rem); em lengths resolve against it.
BUTTON_FONT_PX = 14.0


@dataclass(frozen=True)
class TokenSpec:
    name: str
    kind: str  # colour | length | duration | easing | weight | number


# Every LESS variable the spike button (default / primary / basic; default,
# hover, focus, down, disabled) depends on. A token in TOKENS but not here, or
# here but not in TOKENS, is itself a failure.
BUTTON_TOKENS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("medium", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("disabledOpacity", "number"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("selectedBorderColor", "colour"),
    TokenSpec("hoveredTextColor", "colour"),
    TokenSpec("pressedTextColor", "colour"),
    TokenSpec("primaryColor", "colour"),
    TokenSpec("primaryColorHover", "colour"),
    TokenSpec("primaryColorFocus", "colour"),
    TokenSpec("primaryColorDown", "colour"),
    TokenSpec("backgroundColor", "colour"),
    TokenSpec("textColor", "colour"),
    TokenSpec("fontWeight", "weight"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("verticalPadding", "length"),
    TokenSpec("horizontalPadding", "length"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("hoverBackgroundColor", "colour"),
    TokenSpec("hoverColor", "colour"),
    TokenSpec("focusBackgroundColor", "colour"),
    TokenSpec("focusColor", "colour"),
    TokenSpec("downBackgroundColor", "colour"),
    TokenSpec("downColor", "colour"),
    TokenSpec("invertedTextColor", "colour"),
    TokenSpec("primaryTextColor", "colour"),
    TokenSpec("basicFontWeight", "weight"),
    TokenSpec("basicBorderSize", "length"),
    TokenSpec("basicHoverBackground", "colour"),
    TokenSpec("basicDownBackground", "colour"),
)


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


def resolve_less(names: list[str], element_type: str = "element",
                 element: str = "button") -> dict[str, str]:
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


def _normalise_less(value: str, kind: str):
    if kind == "length":
        return round(parse_px(value, font_px=BUTTON_FONT_PX, root_px=14.0), 3)
    return normalise(value, kind)


def run(tokens: dict[str, str]) -> dict:
    """Compare a Qt token table against the resolved reference."""
    names = [t.name for t in BUTTON_TOKENS]
    resolved = resolve_less(names)
    rows, ok = [], True
    for spec in BUTTON_TOKENS:
        ref_raw = resolved[spec.name]
        ref = _normalise_less(ref_raw, spec.kind)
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
    extra = sorted(set(tokens) - set(names))
    for name in extra:
        rows.append({"name": name, "kind": "?", "less": "(not in spec list)",
                     "reference": "-", "qt": tokens[name], "pass": False})
        ok = False
    return {"tier": 1, "pass": ok, "rows": rows,
            "summary": f"{sum(r['pass'] for r in rows)}/{len(rows)} tokens equal"}
