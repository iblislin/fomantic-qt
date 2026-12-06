# Acceptance specification — one-to-one Fomantic-UI for Qt

Status: draft, agreed in discussion 2026-12-05. Implementation starts 2026-12-07 04:00 (+08:00).

## 1. Goal and the meaning of "one-to-one"

Build an open-source Qt Widgets component library (Python, PySide6 first; PyQt6 via `qtpy`) that
reproduces **Fomantic-UI** component by component, so an app built with it looks and behaves like
the same app built with Fomantic-UI in a browser (e.g. a Tauri app).

"One-to-one" is defined at the **specification level**, not the pixel level: browser text and
anti-aliasing (Skia) and Qt text rendering (FreeType / DirectWrite) never produce identical pixels.
Concretely, a component is one-to-one when it passes tiers 1–4 below for every state in its
coverage row. Pixel similarity is reported but is advisory.

## 2. The reference

- **Fomantic-UI, pinned to `2.9.4`** (npm `fomantic-ui`, MIT). The pin is a config value
  (`reference/VERSION`); upgrading it is a deliberate change that re-runs the whole suite and
  records the diff.
- Rendered in headless **Chromium via Playwright** at device-pixel-ratio 1, fixed viewport, no
  system fonts: both sides load the **same font files** (Fomantic default **Lato**, OFL) from the
  repo, so font metrics are not a source of difference.
- CSS `px` maps 1:1 to Qt logical pixels at 96 DPI; the Qt side runs offscreen with
  `QT_FONT_DPI=96` and scale factor 1.
- The reference is generated from **Fomantic's own documented examples** (one gallery page per
  component listing every variant), never from hand-written HTML that could drift from upstream.

## 3. Tier 1 — tokens

- Every Fomantic theme variable that affects a shipped component (`site.variables` and each
  component's `.variables`) maps to a token in the library, or is listed in `tokens/excluded.yaml`
  with a reason.
- Check: a script parses the pinned Fomantic LESS variables, resolves them, and compares with the
  library's token table. **Pass = every resolved value equal** (colours exact; lengths exact in px).

## 4. Tier 2 — static appearance (component × variant × state)

States: `default, hover, focus, active/pressed, disabled, error, loading, checked/selected,
indeterminate` — whichever apply to the component.

- **Browser side:** force each state through CDP `CSS.forcePseudoState` (`:hover`, `:focus`,
  `:active`, `:focus-visible`) or the documented state class (`disabled`, `error`, `loading`,
  `active`); read `getComputedStyle` and `getBoundingClientRect` for the element and named parts.
- **Qt side:** put the widget in the same state (synthesised enter/press events, `setFocus`,
  `setEnabled(False)`, the library's state API), render with `QWidget.grab()`, read geometry from
  the widget and colours by sampling pixels at part-specific probe points (border edge midpoints,
  background centre, text baseline area excluded).
- **Metrics compared:** background colour, border colour/width per side, border radius, padding,
  outer width/height (for fixed-size variants), font size/weight, text colour, box shadow
  (colour, offsets, blur — compared as declared values), opacity.
- **Pass (tightened after the button spike, 2026-12-05):** **declared values are compared
  exactly** — colours, paddings, radii, shadows, font sizes as resolved CSS values vs the Qt
  declaration; **ΔE2000 ≤ 1.0 applies only to sampled pixels** and **±1 px only to measured
  geometry**. (A 1-unit colour error and a 1 px one-side padding error both slipped through the
  loose rule in the spike.)
- **Advisory:** whole-image SSIM per state, written to the report; regressions in SSIM fail CI
  only once a baseline exists (a drop larger than 0.02 against the last accepted run).

## 5. Tier 3 — transitions and animations

- **Declared timing:** from the browser read `transition-property/duration/timing-function/delay`
  and, for keyframe animations, `document.getAnimations()` (keyframes + `effect.getTiming()`).
  Each Qt component declares its animations in a machine-readable table (property, duration ms,
  easing, delay). **Pass:** same set of animated properties, equal durations and delays, equal
  easing — CSS keywords map to exact cubic-béziers (`ease` = `0.25,0.1,0.25,1`, etc.) and Qt
  must use the identical `QEasingCurve.BezierSpline` control points.
- **Sampled frames:** pause each animation and seek to 0 / 25 / 50 / 75 / 100 % (Web Animations
  `currentTime`; Qt `QAbstractAnimation.setCurrentTime`), then run the Tier 2 metrics on every
  frame. **Pass:** each frame passes Tier 2 tolerances.
- Hover/focus colour fades (CSS transitions) are tested by triggering the state change and
  sampling the transition the same way.

## 6. Tier 4 — interactive behaviour

- Behaviour is written once as **scenario files** (`scenarios/<component>/*.yaml`): a sequence of
  input steps (`click`, `hover`, `press: Down`, `type: "ab"`, `wait_animation`) and checkpoints
  (`expect: {open: false, value: "b", focused: "item-2"}`, optional `snapshot: name`).
- The same file is executed by a **Playwright driver** against the Fomantic page (Fomantic's own
  jQuery modules supply the reference behaviour) and by a **QTest driver** against the Qt widget.
- **Pass:** every checkpoint's state equal on both sides; snapshots pass Tier 2.
- Scenario sources: Fomantic's documented behaviours and settings for the module (dropdown,
  checkbox/toggle, modal, popup, accordion, tab, search, calendar, …), including keyboard
  handling. Behaviour Fomantic does not define (e.g. Qt focus chain) follows the platform and is
  listed in the coverage row's notes.
- **Deliberate deviations** (decided by the user, recorded in `deviations.yaml` and excluded from
  Tier 4, never from Tiers 1–3):
  - 2026-12-05 — **disabled controls follow Qt**: a `.disabled` element is neither focusable nor
    activatable (Fomantic's class-only disabled stays Tab-focusable and Enter-activatable in the
    browser). Appearance stays one-to-one.

## 7. Coverage matrix

- `coverage.yaml` lists every Fomantic component and variant of the pinned version, each marked
  `done`, `in-progress`, or `n/a: <reason>` (e.g. responsive grid breakpoints, `sticky`,
  `visibility`, `api` — browser-only concerns).
- **The library is one-to-one at a version when no row is unmarked and every `done` row passes
  tiers 2–4.** The report shows the percentage and the list of `n/a` reasons.

## 8. Human review

Everything the tiers cannot judge ("does it feel right") goes into a generated **side-by-side
gallery** (browser image | Qt image | diff heat-map, per state and per animation frame). A
component moves to `done` only after its gallery page has been looked at; the review is recorded
in `coverage.yaml` (`reviewed: <date>`).

## 9. Deliverables for the harness itself (built before components)

1. Reference generator: pinned Fomantic + fonts → gallery pages → per-state metric JSON and PNGs.
2. Qt renderer: same gallery from the library → metric JSON and PNGs.
3. Comparator + report (HTML gallery, JUnit XML for CI).
4. Scenario runner with both drivers.
5. Token extractor (LESS variables → resolved values).
6. A **self-test**: a deliberately wrong token/colour/duration must make the corresponding tier
   fail (each tier is mutation-tested before it is trusted).

## 9b. Schema-driven forms (`fomantic_qt.forms`) — in scope, deliberately small

Agreed 2026-12-05: generate a Fomantic-styled form from a **pydantic v2 model** (via its JSON
Schema) plus UI hints on the fields. First consumer: WhisperWriter's settings window.

In scope: type/metadata → widget per a rules table (toggle, button group, dropdown, editable
combo, textarea, number input, list editor, path); nested models → sections/tabs; field order and
`display_after`; `applies_when` as **data** (field ∈ values, combined with all/any — no expression
language) with live greying; per-field validation errors + a form-level "has errors" signal;
read/write the model instance; a **custom widget registry** for app-specific editors.

Out of scope (Form.io / JSON Forms territory, not needed): visual form builder, expression or
scripting language for logic, calculated fields, wizards/multi-page flows, remote data sources,
submission backends, free-form layout beyond stacked + explicitly configured inline rows.

## 10. Open items (decide before or during implementation)

- Project name: `semantic-qt` is a working name. Findings 2026-12-05: Fomantic-UI (MIT, repo has
  no trademark/naming policy file; FAQ calls itself "the official community fork" of Semantic-UI)
  states no rule on derivative names; MIT grants no trademark rights either way. `fomantic-qt` is
  free on PyPI and GitHub; `semantic-qt` collides with an unrelated GitHub `Semantic-Qt` and points
  at the frozen Semantic UI rather than the reference we track. Proposal: ask the Fomantic
  maintainers (GitHub Discussion) before publishing; describe the project as unofficial either way.
- Icons — DECIDED 2026-12-05: ship **Phosphor Icons** (`@phosphor-icons/core` 2.1.1, MIT)
  instead of Fomantic's Font Awesome Free (OFL/CC BY 4.0 + brand trademarks). Consequence for
  one-to-one: the `icon` element keeps Fomantic's API (names, sizes, colours, alignment) through a
  Fomantic-name → Phosphor-glyph mapping table; Tier 2 compares icon box metrics, colour and
  baseline alignment, while **glyph shape is `n/a: different icon set`**. In the reference pages
  icons are masked out of pixel comparison.
- Emoji and flags — DECIDED 2026-12-06: Fomantic's `emoji.css` (3808 images) and `flag.css`
  (264) are MIT but carry no images: every one is a `url()` to Twemoji on a CDN at `@latest`
  (graphics CC-BY 4.0, unpinned, fetched at run time). fomantic-qt does not use them. Instead,
  as with the icons: **emoji** draw from **Noto Emoji, monochrome** (line glyphs that follow
  the text colour, the closest match to Phosphor), **flags** from **Noto Color Emoji's flags**
  (a flag needs its colours). Both pinned to one version and bundled (only what is used), never
  fetched at run time. Before any implementation, verify the licence of each part used (the
  noto-emoji images, the font, and the flag images, which come from a separate project) and
  record it in NOTICE. Tier 2 compares box metrics, alignment and colour; **glyph shape is
  `n/a: different emoji set`**, and the reference pages mask the Twemoji images. Scheduled
  after milestone 3's third batch, as a batch of its own.
- Small-text pixels — DECIDED 2026-12-07 (user): where Chromium and Qt cannot agree on a fully
  covered pixel (regular text under ~14 px, a thin diagonal such as a small "/", a sharp
  arrow point), do NOT skip the pixel probe and do NOT loosen a tolerance: compare at a scale
  large enough that rasterisation no longer differs — the reference at a higher
  `deviceScaleFactor` and the Qt side at the same device pixel ratio — and accept the result
  there. Rationale: the library only relies on Qt's own scaling below that, so exactness at a
  large scale is the guarantee that matters. Boxes, fonts and colours stay compared exactly at
  1x as today. Pick the scale per probe as the smallest that makes the pixels agree, record it
  next to the probe, and give each such probe a mutation that turns it red at that scale.
  Applies to the probes milestone 3 skipped (m3h: small text, the "/" diagonal, the step
  arrow's point; earlier batches' notes list theirs); harness change in a batch of its own.
- Name — DECIDED 2026-12-05: **fomantic-qt** (Python package `fomantic_qt`); ask the Fomantic
  maintainers before publishing and describe it as unofficial.
- Licence: library code Apache-2.0; bundled Fomantic-derived values and any copied assets keep
  their MIT notice (`NOTICE`); Lato under OFL.
- Python floor and Qt floor (proposal: Python 3.10+, Qt 6.5+).
- Which components form the first milestone (proposal: button, input, toggle/checkbox, button
  group, dropdown, form field + error state, label, segment, menu, tooltip/popup, modal).
