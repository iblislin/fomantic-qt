# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The plug-in contract: what a component module declares to the harness.

A component is one module ``harness/components/<name>.py`` exposing
``COMPONENT``, an instance of a :class:`Component` subclass, plus scenario
files under ``scenarios/<name>/``. The harness never names a component; it
discovers the modules (``harness.registry``) and drives every tier through
the declarations below.

What a component declares:

- **gallery**: exactly one markup source, ``example`` (a documented example
  page in the pinned npm package) or ``markup`` (the component's OWN minimal
  markup, see below); ``wanted`` (variant -> Fomantic class list to extract
  from it) and ``specimens()`` (the extracted markup x documented state
  classes, usually built from ``self.extract()``);
- **states**: per specimen (``Specimen.states``) and how the browser forces
  each one (``pseudo_for``);
- **parts / probe points**: ``parts`` (named sub-elements, ``kind`` box or
  icon) and ``probe_points`` (where tier 2 samples pixels; never text);
- **tokens**: ``token_specs`` resolved by lessc in the component's Fomantic
  scope, compared with ``qt_tokens()``;
- **transitions**: ``transitions`` sampled in tier 3, ``timing_specimen``
  whose computed transition list is compared with
  ``qt_declared_transitions``;
- **scenarios**: ``scenarios/<name>/*.yaml`` (tier 4), with
  ``observables`` (component-specific checkpoint keys such as ``open`` or
  ``value``, each read by a JS expression in the browser and a ``qt_*``
  method in Qt) and ``scenario_parts`` (named sub-elements a ``click`` /
  ``hover`` step may target, located in Qt by ``qt_part_at``);
- **mutations**: at least one per applicable tier (``mutations``);
- **Qt adapter**: the ``qt_*`` methods that build a widget for a specimen,
  put it in a state and read back what it declares.

Markup policy. The Fomantic documentation repository carries no licence, so
its HTML is never copied. Gallery markup comes from either

1. ``example``: an example page shipped in the pinned ``fomantic-ui`` npm
   package (MIT), extracted by class set (``harness.gallery``); or
2. ``markup``: an HTML fragment written in the component module itself,
   from Fomantic's class names and the rules in
   ``reference/node_modules/fomantic-ui/dist/components/<css>.css``. The
   gallery refuses it if it uses a class that none of the component's
   ``css`` files mentions, so invented classes cannot slip in. Keep it
   minimal: the elements the CSS selectors need, nothing else.

Module JS. A module component (checkbox, dropdown, ...) takes its reference
behaviour from Fomantic's own jQuery module: ``scripts`` names the modules
(``dist/components/<name>.js``), the gallery loads jQuery (MIT, from the
pinned reference install) and then those files, and runs ``init_js`` once.
The browser driver waits for it to finish and fails if it threw.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable

STATES_ALL = ("default", "hover", "focus", "active", "disabled", "error", "loading",
              "checked", "indeterminate")
PART_KINDS = ("box", "icon")


@dataclass(frozen=True)
class TokenSpec:
    name: str
    kind: str  # colour | length | duration | easing | weight | number | shadow | percent | text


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
    # Extra attributes of the root element (e.g. {"data-percent": "40"}),
    # rendered by the gallery after id and class.
    attrs: dict[str, str] = field(default_factory=dict, hash=False, compare=False)
    # The viewport width (CSS px) this specimen is rendered and laid out at. None: the
    # component's own ``viewport``. A responsive variant is one Specimen per width
    # (``at_widths``): the browser resizes its viewport to this width before it measures the
    # specimen, and the Qt adapter reads it from the specimen to lay the widget out at the
    # same width (a media query is a function of the viewport, not of the widget's parent).
    viewport_w: int | None = None
    # The height (CSS px) of the specimen's gallery cell; None: the component's ``cell_px``.
    # A specimen that grows taller at a narrow width needs more room than its neighbours.
    cell_px: int | None = None


WIDTH_TAG = "-w"   # a specimen at a width is named ``<id>-w<width>``


def width_id(specimen_id: str, width: int) -> str:
    """The id of ``specimen_id`` rendered at ``width`` px (it names the width in a report)."""
    return f"{specimen_id}{WIDTH_TAG}{width}"


def at_widths(specs: list["Specimen"], widths: tuple[int, ...],
              cell_px: Callable[["Specimen", int], int | None] | None = None) -> list["Specimen"]:
    """Every specimen of ``specs`` once per viewport width, widths innermost: the expansion a
    responsive component's ``specimens()`` returns. ``cell_px(spec, width)`` may give each one
    a gallery cell of its own height."""
    if not widths or list(widths) != sorted(set(widths)) or any(
            not isinstance(w, int) or w < 1 for w in widths):
        raise ValueError(f"widths must be distinct positive integers in ascending order, "
                         f"got {widths!r}")
    out = []
    for s in specs:
        if s.viewport_w is not None:
            raise ValueError(f"{s.id} already has a viewport width")
        for w in widths:
            out.append(replace(s, id=width_id(s.id, w), viewport_w=w,
                               cell_px=cell_px(s, w) if cell_px else s.cell_px))
    return out


@dataclass(frozen=True)
class RingProbe:
    """A circular track with an arc on it (a loader's ring), sampled along its circumference.

    All lengths are px of the image the probe is applied to. ``(cx, cy)`` is the ring's centre
    (a continuous coordinate: a pixel boundary is an integer), ``radius`` the circle through
    the middle of the border band, ``track`` the band's colour all round and ``arc`` the colour
    of the sector the animation paints over it (both CSS text, composited over the pixel at the
    centre), ``arc_share`` the fraction of the circumference that sector covers. Tier 2 requires,
    on each side, the track colour over at least ``RING_MIN_TRACK`` of the circumference the arc
    does not cover: a point probe at the compass points cannot see a track drawn in fragments.
    """
    name: str
    cx: float
    cy: float
    radius: float
    track: str
    arc: str
    arc_share: float = 0.25


@dataclass(frozen=True)
class Part:
    """A named sub-element measured in tier 2.

    ``selector`` is a CSS selector relative to the specimen root; an empty
    selector names the root itself (useful with ``pseudo``). Parts of kind
    ``icon`` are Phosphor glyphs on the Qt side and Font Awesome in the
    reference: their box, colour and vertical alignment are compared, the
    glyph shape is n/a and their area is masked out of pixel comparison.

    ``pseudo`` (``"::before"`` / ``"::after"`` / ``"::placeholder"``) makes the part that
    pseudo-element of the selected element. A pseudo-element has no DOM rect,
    so its geometry is compared through ``measured`` instead.

    ``declared``: extra computed-style properties compared exactly (colours
    exactly, lengths to 0.001 px, anything else as text). ``measured``: extra
    length properties compared as measured geometry (+-1 px), for values the
    browser reports as layout results (e.g. a pseudo-element's used width).
    The Qt side must report every listed property; a missing one fails.

    Two spellings of a pseudo-element part exist. ``pseudo=`` (above) has no
    rect. A selector that itself ends in ``::before`` / ``::after``
    (``".label::before"``) gets a rect computed from the pseudo-element's own
    style, which the browser driver refuses unless it is absolutely positioned
    and untransformed. Either way, every property in ``compare.PART_DECLARED``
    is compared exactly for every part, so the Qt side reports all of them.
    """
    name: str
    selector: str
    kind: str = "box"
    pseudo: str | None = None
    declared: tuple[str, ...] = ()
    measured: tuple[str, ...] = ()
    # An ``icon`` part's n/a row: (reference set, Qt set, why the shape is n/a). The default
    # is the icon fonts; emoji and flags name the Twemoji images and the Noto ones.
    shape_na: tuple[str, str, str] = ("Font Awesome", "Phosphor", "different icon set")

    def target(self) -> tuple[str, str | None, bool]:
        """(host selector, pseudo-element or None, whether a rect is computed)."""
        if self.pseudo:
            return self.selector, self.pseudo, False
        for suffix in ("::before", "::after"):
            if self.selector.endswith(suffix):
                return self.selector[:-len(suffix)].strip(), suffix, True
        return self.selector, None, True

    @property
    def has_rect(self) -> bool:
        return self.target()[2]

    def __post_init__(self):
        if self.kind not in PART_KINDS:
            raise ValueError(f"part {self.name!r}: kind must be one of {PART_KINDS}")
        if self.pseudo not in (None, "::before", "::after", "::placeholder"):
            raise ValueError(f"part {self.name!r}: pseudo must be '::before', '::after' or "
                             "'::placeholder'")
        if self.pseudo and self.kind == "icon":
            raise ValueError(f"part {self.name!r}: an icon part cannot be a pseudo-element")


@dataclass(frozen=True)
class Observable:
    """A component-specific tier 4 checkpoint key, read per fixture member.

    ``js`` is a JavaScript expression over ``el``, the member's root element
    in the reference page (e.g. ``el.classList.contains('active')``); ``qt``
    names a method of the component, ``qt(widget) -> value``, returning the
    same JSON-comparable value from the Qt widget.
    """
    name: str
    js: str
    qt: str


@dataclass(frozen=True)
class TransitionSample:
    """A transition tier 3 samples. ``fractions`` (of the longest animation, default: five
    steps from 0 to 1) may stop short of 1.0 for an animation whose end removes the element
    from the page (a fade out that ends in `display: none` has nothing left to capture)."""
    specimen: str
    to_state: str
    fractions: tuple[float, ...] | None = None


FRAME_KINDS = ("alpha", "colour", "px")
TRANSITION_HOLDS = ("after_enter", "before_enter")  # Component.transition_hold


@dataclass(frozen=True)
class FrameValue:
    """An interpolated value tier 3 compares on every sampled frame.

    The browser value is the computed ``prop`` of ``part`` (None: the
    specimen root); the Qt value is ``qt_frame_values(widget)[name]``
    (a colour as '#AARRGGBB' or CSS text, a length as a number of px).
    ``kind``: 'alpha' (colour alpha, +-0.01), 'colour' (dE2000 <= 1.0),
    'px' (+-FRAME_PX_TOL px).
    """
    name: str
    part: str | None
    prop: str
    kind: str

    def __post_init__(self):
        if self.kind not in FRAME_KINDS:
            raise ValueError(f"frame value {self.name!r}: kind must be one of {FRAME_KINDS}")


@dataclass(frozen=True)
class BrowserState:
    """How the reference page enters one tier 2/3 state of a specimen.

    ``force``: (selector relative to the specimen root, or None for the
    root itself; pseudo-classes forced through CDP). ``enter_js`` /
    ``leave_js``: JavaScript statements over ``el`` (the specimen root) for
    a state no pseudo-class reaches, such as a checked input.
    """
    force: tuple[tuple[str | None, tuple[str, ...]], ...] = ()
    enter_js: str = ""
    leave_js: str = ""


@dataclass(frozen=True)
class OwnToken:
    """A token of the library that Fomantic does not have (tier 1). Its value is held to ``value``,
    so a change of it fails until this entry says so too."""
    name: str
    value: str
    issue: int
    why: str


@dataclass(frozen=True)
class KnownDifference:
    """A measured value that differs from Chromium on purpose (tier 2). The row ``metric`` passes
    only while BOTH sides have exactly these values (px): a change on either side fails, and so
    does an entry for a row that does not exist. Never for a fault: that is repaired."""
    specimens: tuple[str, ...]
    metric: str                  # the name of the row in the report, e.g. "outer width"
    browser: float
    qt: float
    issue: int
    why: str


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
    example: str | None = None   # documented example page in the pinned package
    wanted: dict[str, str] = field(default_factory=dict)  # variant -> class list
    markup: str | None = None    # own minimal markup (see the markup policy)
    css: tuple[str, ...] = ()    # dist/components/<css>.css, in load order
    viewport: tuple[int, int] = (400, 420)
    cell_px: int = 60
    page_pad_px: int = 16
    font_px: float = 14.0        # em base for tier 1 lengths
    root_px: float = 14.0        # rem base (@emSize)
    token_specs: tuple[TokenSpec, ...] = ()
    own_tokens: tuple[OwnToken, ...] = ()
    known: tuple[KnownDifference, ...] = ()
    parts: tuple[Part, ...] = ()
    transitions: tuple[TransitionSample, ...] = ()
    timing_specimen: str | None = None
    mutations: tuple[Mutation, ...] = field(default_factory=tuple)
    observables: tuple[Observable, ...] = ()
    scenario_parts: dict[str, str] = field(default_factory=dict)  # name -> selector
    # Tier 4 ``act`` steps: name -> JavaScript over ``el`` (the member's root element) that
    # does what the app's code does (a toast is shown by an API call, not by the
    # pointer); the Qt side implements the same names in ``qt_act``.
    actions: dict[str, str] = field(default_factory=dict)
    # Fomantic module JS for the gallery (see harness.gallery): module names
    # in dist/components/<name>.js, loaded after jQuery, then ``init_js``
    # runs once with ``$`` = jQuery, e.g. "$('.ui.checkbox').checkbox();".
    scripts: tuple[str, ...] = ()
    init_js: str = ""
    # Tier 3: parts whose own transition list is compared too (the root
    # always is), and the values interpolated per frame.
    timing_parts: tuple[str, ...] = ()
    frame_values: tuple[FrameValue, ...] = ()
    # Extra root computed-style properties tier 2 compares exactly (e.g.
    # borderTopColor); qt_measure must report each one.
    declared_extra: tuple[str, ...] = ()
    # state -> selector (relative to the root) of the descendant whose
    # pseudo-class the browser forces for that state, e.g. {"focus": "input"}
    # for a wrapper whose focusable element is a child. Default: the root.
    # Used by the default ``browser_state``.
    state_selector: dict[str, str] = field(default_factory=dict)
    # Pixels around the root's border box included in both sides' images, for
    # paint outside the box (outer shadows, a pointing label's arrow). A Qt
    # widget larger than its box reports the box through qt_measure()["box"].
    capture_outset: int = 0
    # Tier 3: when the reference page's document timeline is held still while a
    # transition is entered (BrowserDriver.enter, hold=True). "after_enter" (the
    # default): after the state's enter_js resolves, so an enter_js that settles on
    # the real clock (toast's close-hover) still settles.
    # "before_enter": before enter_js runs, for an entry whose animation starts
    # inside enter_js and could end on the wall clock before an after-enter hold
    # (calendar's 200 ms popup, issue #1; accordion's and dropdown's slides, issue
    # #2); its enter_js must not wait on the timeline, which does not move: it
    # finishes what it needs settled, or waits on tasks and events.
    transition_hold: str = "after_enter"
    # Build only the specimen a Qt capture is about (at its own cell's position) instead of
    # every specimen of the page. For a component with many specimens whose widgets do not
    # depend on each other (the responsive ones: one per variant x width).
    lazy_page: bool = False

    def viewport_for(self, specimen: Specimen) -> tuple[int, int]:
        """The browser viewport (and the Qt page's size) a specimen is captured at."""
        return (specimen.viewport_w or self.viewport[0], self.viewport[1])

    def cell_for(self, specimen: Specimen) -> int:
        """The height of a specimen's gallery cell."""
        return specimen.cell_px or self.cell_px

    def cell_tops(self, specs: list[Specimen]) -> list[int]:
        """The top of each specimen's cell, in page coordinates (same on both sides)."""
        tops, y = [], self.page_pad_px
        for s in specs:
            tops.append(y)
            y += self.cell_for(s)
        return tops

    def has_widths(self) -> bool:
        """Whether any specimen is captured at a viewport width of its own."""
        return any(s.viewport_w is not None for s in self.specimens())

    def __post_init__(self):
        if self.transition_hold not in TRANSITION_HOLDS:
            raise ValueError(f"component {self.name!r}: transition_hold must be one of "
                             f"{TRANSITION_HOLDS}")

    # -- gallery ----------------------------------------------------------
    def extract(self):
        """{variant: gallery.Extracted} from ``markup`` or ``example``."""
        from harness import gallery
        return gallery.extract_for(self)

    def markup_source(self) -> str:
        if self.markup is not None:
            return f"own markup in harness/components/{self.name.replace('-', '_')}.py"
        return str(self.example)

    def specimens(self) -> list[Specimen]:
        raise NotImplementedError

    def plan(self) -> list[tuple[str, str]]:
        """Every (specimen id, state) tier 2 compares."""
        return [(s.id, st) for s in self.specimens() for st in s.states]

    def pseudo_for(self, state: str) -> list[str]:
        """CSS pseudo-classes the browser forces for a state (CDP)."""
        return [] if state in ("default", "disabled") else [state]

    def browser_state(self, state: str) -> BrowserState:
        """How the reference enters ``state``; default: ``pseudo_for`` on the root,
        or on the descendant ``state_selector`` names for that state."""
        return BrowserState(force=((self.state_selector.get(state),
                                    tuple(self.pseudo_for(state))),))

    def timing_targets(self) -> list[str]:
        """Specimens whose declared timing tier 3 compares, in first-seen order."""
        out: list[str] = []
        for s in ([self.timing_specimen] if self.timing_specimen else []) + \
                 [t.specimen for t in self.transitions]:
            if s not in out:
                out.append(s)
        return out

    def probe_points(self, img, style: dict) -> dict[str, tuple[int, int]]:
        raise NotImplementedError

    def probe_points_for(self, specimen_id: str, img, style: dict) -> dict[str, tuple[int, int]]:
        """The probe points of one specimen. Default: ``probe_points`` (which cannot
        see which specimen it is); a component whose specimens are laid out
        differently (a popup around its target) overrides this one."""
        return self.probe_points(img, style)

    def frame_probe_points_for(self, specimen_id: str, img, style: dict) -> dict[str, tuple[int, int]]:
        """The probe points of one specimen on a tier 3 frame. Default: the static ones. A
        component whose animation is a transform (a box scaling in) overrides it to leave out
        the points on 1 px lines, curved edges and soft shadows, whose anti-aliasing a
        re-rasterised scaled layer in the browser and a resampled pixmap in Qt render
        differently; the flat areas stay."""
        return self.probe_points_for(specimen_id, img, style)

    def ring_probes_for(self, specimen_id: str, scale: int, img, style: dict,
                        state: str = "default") -> tuple["RingProbe", ...]:
        """The ring probes of one specimen x state in its ``scale``-x capture ``img`` (``scale``
        1 is the ordinary capture), in that image's own device pixels. Called on each side's
        own image and style; both sides must yield the same names (a side that yields none
        while the other does fails, and so does a ring that lies outside the capture).
        Default: none (the specimen draws no ring)."""
        return ()

    # -- tier 2 at a larger device pixel ratio (spec: small-text pixels) ---------
    def probe_scales_for(self, specimen_id: str) -> tuple[int, ...]:
        """The device pixel ratios (integers > 1) at which a specimen is captured AGAIN, on
        both sides, for probes whose pixels the two rasterisers cannot agree on at 1x
        (regular text under ~14 px, a thin diagonal, a sharp vertex). Default: none."""
        return ()

    def scaled_probe_points_for(self, specimen_id: str, scale: int, img,
                                style: dict) -> dict[str, tuple]:
        """Probe points on the ``scale``-x capture of a specimen, in that image's own device
        pixels (the 1x capture's area times ``scale``). Compared with the same dE2000 as
        every other probe. Called once per scale ``probe_scales_for`` names."""
        raise NotImplementedError(f"{self.name}: probe_scales_for names a scale but "
                                  f"scaled_probe_points_for is not implemented")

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
        """{'style': {css prop: value}, 'parts': {name: {'rect', 'style'}}, 'box': rect}.

        Rects are dicts ``{x, y, width, height}`` in the WIDGET's own
        coordinates; the driver maps them to page coordinates. ``box`` (the
        border box) is optional and defaults to the whole widget; a pseudo
        part has a style and no rect.
        """
        raise NotImplementedError

    def qt_animations(self, widget) -> list:
        """Every QAbstractAnimation that may run on the widget."""
        return []

    def qt_declared_transitions(self, widget) -> list[dict]:
        return []

    def qt_frame_values(self, widget) -> dict:
        """Interpolated values tier 3 checks per frame (e.g. {'color': '#AARRGGBB'})."""
        return {}

    def qt_frame_parts(self, widget) -> dict[str, dict[str, str]]:
        """{part: {css prop: value}} of interpolated part values tier 3 compares
        per frame with the browser's computed value of the same part (each
        prop must be in the part's ``declared`` or ``measured`` list)."""
        return {}

    def qt_activated(self, widget):
        """The signal tier 4 counts as a 'click' (activation)."""
        raise NotImplementedError

    # -- tier 4 parts and observables ------------------------------------
    def part_selector(self, part: str) -> str:
        """CSS selector (relative to the specimen root) of a named part."""
        if part in self.scenario_parts:
            return self.scenario_parts[part]
        for p in self.parts:
            if p.name == part:
                return p.selector
        raise KeyError(part)

    def part_names(self) -> set[str]:
        return set(self.scenario_parts) | {p.name for p in self.parts}

    def qt_part_at(self, widget, part: str):
        """(QWidget, QPoint in its coordinates) where a click/hover on ``part`` lands."""
        raise NotImplementedError(f"{self.name}: no Qt location for part {part!r} "
                                  f"(implement qt_part_at)")

    def qt_act(self, widget, name: str) -> None:
        """Do what the browser side's ``actions[name]`` does, to ``widget``."""
        raise NotImplementedError(f"{self.name}: no Qt implementation of action {name!r} "
                                  f"(implement qt_act)")

    def observable(self, name: str) -> Observable:
        return next(o for o in self.observables if o.name == name)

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
    from harness.tier4_scenarios import BUILTIN_OBSERVABLES
    obs_names = [o.name for o in component.observables]
    for o in component.observables:
        if o.name in BUILTIN_OBSERVABLES:
            problems.append(f"{component.name}: observable {o.name!r} shadows a built-in")
        if not callable(getattr(component, o.qt, None)):
            problems.append(f"{component.name}: observable {o.name!r} names Qt method "
                            f"{o.qt!r}, which the component does not define")
    if len(set(obs_names)) != len(obs_names):
        problems.append(f"{component.name}: duplicate observable names")
    if component.example and component.markup is not None:
        problems.append(f"{component.name}: declare one markup source, 'example' or 'markup', "
                        f"not both")
    if component.init_js and not component.scripts:
        problems.append(f"{component.name}: init_js without scripts; declare the Fomantic "
                        f"modules it initialises in 'scripts'")
    names = [m.name for m in component.mutations]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        problems.append(f"{component.name}: duplicate mutation names {dupes}")
    return problems
