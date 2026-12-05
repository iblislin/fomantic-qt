# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The plug-in contract: what a component module declares to the harness.

A component is one module ``harness/components/<name>.py`` exposing
``COMPONENT``, an instance of a :class:`Component` subclass, plus scenario
files under ``scenarios/<name>/``. The harness never names a component; it
discovers the modules (``harness.registry``) and drives every tier through
the declarations below.

What a component declares:

- **gallery**: ``example`` (a documented example page in the pinned package),
  ``wanted`` (variant -> Fomantic class list to extract from it) and
  ``specimens()`` (the extracted markup x documented state classes);
- **states**: per specimen (``Specimen.states``) and how the browser forces
  each one (``pseudo_for``);
- **parts / probe points**: ``parts`` (named sub-elements, ``kind`` box or
  icon) and ``probe_points`` (where tier 2 samples pixels; never text);
- **tokens**: ``token_specs`` resolved by lessc in the component's Fomantic
  scope, compared with ``qt_tokens()``;
- **transitions**: ``transitions`` sampled in tier 3, ``timing_specimen``
  whose computed transition list is compared with
  ``qt_declared_transitions``;
- **scenarios**: ``scenarios/<name>/*.yaml`` (tier 4);
- **mutations**: at least one per applicable tier (``mutations``);
- **Qt adapter**: the ``qt_*`` methods that build a widget for a specimen,
  put it in a state and read back what it declares.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

STATES_ALL = ("default", "hover", "focus", "active", "disabled", "error", "loading",
              "checked", "indeterminate")
PART_KINDS = ("box", "icon")


@dataclass(frozen=True)
class TokenSpec:
    name: str
    kind: str  # colour | length | duration | easing | weight | number


@dataclass(frozen=True)
class Specimen:
    id: str
    variant: str
    tag: str
    classes: str
    inner_html: str
    text: str
    states: tuple[str, ...]
    disabled: bool = False


@dataclass(frozen=True)
class Part:
    """A named sub-element measured in tier 2.

    ``selector`` is a CSS selector relative to the specimen root. Parts of
    kind ``icon`` are Phosphor glyphs on the Qt side and Font Awesome in the
    reference: their box, colour and vertical alignment are compared, the
    glyph shape is n/a and their area is masked out of pixel comparison.
    """
    name: str
    selector: str
    kind: str = "box"

    def __post_init__(self):
        if self.kind not in PART_KINDS:
            raise ValueError(f"part {self.name!r}: kind must be one of {PART_KINDS}")


@dataclass(frozen=True)
class TransitionSample:
    specimen: str
    to_state: str


@dataclass(frozen=True)
class Mutation:
    """A deliberate bug that tier ``tier`` must catch (FAIL)."""
    name: str
    tier: int
    apply: Callable[[], str]
    note: str = ""


@dataclass
class Component:
    name: str
    fomantic_type: str           # element | collection | module | view
    fomantic_name: str           # e.g. button
    example: str                 # path under the pinned fomantic-ui package
    wanted: dict[str, str]       # variant -> class list to extract
    css: tuple[str, ...] = ()    # dist/components/<css>.css, in load order
    viewport: tuple[int, int] = (400, 420)
    cell_px: int = 60
    page_pad_px: int = 16
    font_px: float = 14.0        # em base for tier 1 lengths
    root_px: float = 14.0        # rem base (@emSize)
    token_specs: tuple[TokenSpec, ...] = ()
    parts: tuple[Part, ...] = ()
    transitions: tuple[TransitionSample, ...] = ()
    timing_specimen: str | None = None
    mutations: tuple[Mutation, ...] = field(default_factory=tuple)

    # -- gallery ----------------------------------------------------------
    def specimens(self) -> list[Specimen]:
        raise NotImplementedError

    def plan(self) -> list[tuple[str, str]]:
        """Every (specimen id, state) tier 2 compares."""
        return [(s.id, st) for s in self.specimens() for st in s.states]

    def pseudo_for(self, state: str) -> list[str]:
        """CSS pseudo-classes the browser forces for a state (CDP)."""
        return [] if state in ("default", "disabled") else [state]

    def probe_points(self, img, style: dict) -> dict[str, tuple[int, int]]:
        raise NotImplementedError

    # -- tier 1 -------------------------------------------------------------
    def qt_tokens(self) -> dict[str, str]:
        raise NotImplementedError

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen: Specimen, parent):
        raise NotImplementedError

    def qt_set_state(self, widget, state: str) -> None:
        raise NotImplementedError

    def qt_state(self, widget) -> str:
        raise NotImplementedError

    def qt_measure(self, widget) -> dict:
        """{'style': {css prop: value}, 'parts': {name: {'rect', 'style'}}}."""
        raise NotImplementedError

    def qt_animations(self, widget) -> list:
        """Every QAbstractAnimation that may run on the widget."""
        return []

    def qt_declared_transitions(self, widget) -> list[dict]:
        return []

    def qt_frame_values(self, widget) -> dict:
        """Interpolated values tier 3 checks per frame (e.g. {'color': '#AARRGGBB'})."""
        return {}

    def qt_activated(self, widget):
        """The signal tier 4 counts as a 'click' (activation)."""
        raise NotImplementedError

    # -- declarations per tier -------------------------------------------
    def declares(self, tier: int) -> bool:
        """Whether this component declares anything for a tier."""
        from harness import paths
        if tier == 1:
            return bool(self.token_specs)
        if tier == 2:
            return bool(self.plan())
        if tier == 3:
            return bool(self.transitions) and self.timing_specimen is not None
        if tier == 4:
            return bool(sorted((paths.SCENARIOS / self.name).glob("*.yaml")))
        raise ValueError(tier)


def validate(component: Component, tier_na: Callable[[int], str | None]) -> list[str]:
    """Contract problems: every applicable tier needs >= 1 registered mutation."""
    problems = []
    tiers_with_mutation = {m.tier for m in component.mutations}
    for tier in (1, 2, 3, 4):
        if tier_na(tier) is None and tier not in tiers_with_mutation:
            problems.append(f"{component.name}: no mutation registered for tier {tier}")
    names = [m.name for m in component.mutations]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        problems.append(f"{component.name}: duplicate mutation names {dupes}")
    return problems
