# Harness feasibility spike: button

Date: 2026-12-05. Scope: prove each tier's instrument from `docs/acceptance-spec.md` on one
component, the Fomantic button (`.ui.button`, `.ui.primary.button`, `.ui.basic.button`).

## Verdict

| Tier | Status | One line |
|---|---|---|
| 1 tokens | **PROVEN** | The real `lessc` resolves 32 button-scope variables. All 32 equal the Qt table, and an off-by-one colour fails. |
| 2 static | **PROVEN** | 15/15 specimen×states pass on the correct implementation; a 3 px (and a 1 px) padding mutation fails 15/15. |
| 3 transitions | **PROVEN** | Declared timing is equal, and 15/15 frames match to ΔE 0.00. Duration and easing mutations both fail. Frame seeking had to be moved to absolute time first (see F6). |
| 4 behaviour | **PROVEN** | One YAML scenario passes on both drivers. Removing Enter activation makes it fail. |

Full run: about 3 s for all four tiers (`report/index.html`, `report/results.json`).

## Environment (measured)

- Fomantic-UI 2.9.4 and less 4.9.1, installed by npm under `reference/` (`--ignore-scripts`, 484
  packages, mostly Fomantic's gulp toolchain; `npm audit` warnings not reviewed).
- Chromium headless shell 159.0.8154.6 (Playwright 1.65.3). It launched on Arch without system
  packages: `playwright install-deps` fails (no `apt-get`), but it was not needed.
- PySide6 6.12.1, `offscreen` platform, logical DPI 96.0, devicePixelRatio 1.0. Venv
  `~/venv/fomantic-qt` (CPython 3.12) holds the pins in `requirements-harness.txt`.
- Fonts: the dist CSS loads `dist/themes/default/assets/fonts/LatoLatin-{Regular,Bold}.woff2`.
  The Qt side loads `fonts/lato/` copies, and the harness checks that their sha256 values match
  on every run (`f1a5932a…`, `d9521744…`). Chromium reports `Lato normal normal` and `Lato bold
  normal` as loaded. All non-`file://` requests are aborted, and 0 were blocked. Qt loads woff2
  directly (family `LatoLatin`).

Run it:

```
~/venv/fomantic-qt/bin/python -m harness.run_spike                  # correct implementation
~/venv/fomantic-qt/bin/python -m harness.run_spike --mutate padding  # token-colour|padding|padding-1px|duration|easing|behaviour
```

Clean run (final code):

```
mutation: none
TIER 1: PASS - 32/32 tokens equal
TIER 2: PASS - 15/15 specimen-states pass
TIER 3: PASS - declared timing equal; 15/15 frames pass
TIER 4: PASS - disabled-focus.exploratory.yaml: FAIL (exploratory); keyboard-and-disabled.yaml: pass
report: report/index.html (3.0s)
exit=0
```

Mutations are applied to the live library objects before any widget is built (`harness/mutations.py`).
To check that this is equivalent to a real bug, one was also made as a source edit: `tokens.py`
`horizontalPadding` 21px→24px gave `TIER 1: FAIL`, `TIER 2: FAIL - 0/15`, `exit=1`. After
restoring it, `git diff | wc -l` printed `0` and the run printed `TIER 1..4: PASS`, `exit=0`.

## Tier 1 — tokens

**Instrument.** `harness/tier1_tokens.py` builds a LESS entry that reproduces `src/theme.less` for
the default theme: default `site.variables`, then `_site` `site.variables`, then default
`button.variables`, then `_site` `button.variables`. It emits `fqt-<name>: @<name>;` for each
variable in `BUTTON_TOKENS`, compiles it with the pinned `lessc` and parses the output. em lengths
are resolved at the button font size (`@medium` = 14 px) and rem lengths at `@emSize`. The result
is compared with `fomantic_qt/tokens.py`. A token missing from either side counts as a failure.

**Why the compiler and not a parser.** Two things a hand parser gets wrong showed up at once:

- `@primaryColorHover: if(iscolor(@primaryColor), saturate(darken(@primaryColor, 5), 10, relative), …)`
  needs LESS colour functions. lessc gives `#1678c2`, which is exactly the colour in `dist/components/button.css`.
- `@primaryTextColor: @invertedTextColor`. Site defines `@invertedTextColor` as `rgba(255,255,255,0.9)`,
  but `button.variables` redefines it as `@white`. LESS lazy evaluation makes the later definition
  win, so the real value is `#fff`, which also matches dist. A top-down parser gets 0.9 alpha.

**Evidence** (clean): `32/32 tokens equal`. Excerpt:

```
OK  primaryColorHover | #1678c2 | (22, 120, 194, 1.0) | (22, 120, 194, 1.0)
OK  verticalPadding | 0.78571429em | 11.0 | 11.0
OK  primaryTextColor | #fff | (255, 255, 255, 1.0) | (255, 255, 255, 1.0)
```

**Mutation** `token-colour` (`primaryColor` #2185d0→#2185d1): `TIER 1: FAIL - 31/32`, row
`primaryColor (33,133,208,1.0) vs (33,133,209,1.0)`. Tier 2 still **passed** (ΔE2000 0.16). That
is by design, and it shows tier 1 must stay exact (see T1 below).

**Gaps.**
- `BUTTON_TOKENS` was written by hand from reading `button.less` for the three variants and five
  states. The spec's "every variable that affects a shipped component" needs this list generated
  from the variables `button.less` actually references, with `tokens/excluded.yaml` for the rest.
  Not attempted.
- Rounding: Fomantic stores em values to 8 digits (`0.78571429em` × 14 = 11.00000006). Lengths are
  compared after rounding to 3 decimals. "Exact in px" needs that rounding rule written down.
- A variable is not the same thing as a CSS property. The value that reaches the screen depends on
  `button.less` and the cascade (F4). Tier 1 cannot see that; only tier 2 can.

## Tier 2 — static appearance

**Instrument.**
- `harness/gallery.py` extracts the first `ui button`, `ui primary button` and `ui basic button`
  element from the pinned `examples/components/button.html` and writes `reference/gallery/button.html`.
  The page links only dist `reset.css`, `site.css` and `button.css`. Each specimen also gets a copy
  with Fomantic's documented `disabled` class. Specimens sit at x=16 and y=16+60k, so their top-left
  corners fall on integer pixels.
- `harness/browser_driver.py` forces `:hover` / `:focus` / `:active` with `CSS.forcePseudoState`,
  finishes running transitions, then reads `getComputedStyle` and `getBoundingClientRect` and crops
  a full-page screenshot.
- `harness/qt_driver.py` places the same specimens on a white 400×420 page widget at the same
  coordinates. It produces hover with a synthesized `QEnterEvent`, focus with `setFocus()`, pressed
  with `QTest.mousePress`, and disabled with `setEnabled(False)`. It settles animations and takes
  `page.grab(button.geometry())`.
- `harness/compare.py`:
  - pixel probes at the padding-area background `(pl/2, h/2)`, the top edge midpoint and the left
    edge midpoint, compared with ΔE2000 ≤ 1.0;
  - declared background and text colour (ΔE ≤ 1);
  - visible box-shadows as declared values;
  - padding per side and outer width/height (±1 px);
  - radius and font size (exact), weight and opacity (exact);
  - advisory SSIM and a diff heat-map.
- The triptychs are in `report/index.html`.

**Evidence** (clean): `15/15 specimen-states pass`. Every non-disabled probe has ΔE2000 = 0.00. The
disabled probes are 0.84 (default), 0.40 (primary) and 0.54 (basic), caused by different rounding
in opacity compositing (e.g. browser `(240,241,241)` against Qt `(241,241,242)`). Outer widths are
equal: 88/91/74 px on both sides.

**On the first run the instrument found two real Qt-side bugs**, both now fixed in `button.py`:

1. *basic + disabled*. The browser keeps the `rgba(34,36,38,.15)` ring. Qt dropped it: edge
   ΔE2000 = 3.05, and the box-shadow row failed. Cause: `.ui.disabled.button {box-shadow:none}`
   and `.ui.basic.button {box-shadow:…}` have equal specificity, and the basic rule comes later
   (F4).
2. *basic + active*. The second shadow, `0 1px 4px 0 rgba(34,36,38,.15) inset`, was not painted:
   edge ΔE 3.92 / 2.66. Qt now paints blurred inset shadows per CSS Backgrounds 3 (Gaussian,
   σ = blur/2, numpy in the spike). The top and left edges now match exactly: `(195,195,195)` and
   `(200,200,200)` on both sides.

**Mutations.**
- `padding` (21→24 px): `TIER 2: FAIL - 0/15`, with `paddingLeft/Right Δ=+3.00px` and
  `outer width 88→94 Δ=+6.00px`.
- `padding-1px` (21→22 px): also `0/15`, but only through `outer width Δ=+2.00px`. The padding rows
  themselves passed at Δ=+1 (see T2).

**SSIM (advisory)**: 0.883–0.991. The text is the whole difference; the diff heat-map is clean
outside the glyphs. Primary is lowest (0.93 enabled, 0.88 disabled), where white text on blue
shows rasterisation differences most.

**Gaps.**
- Not covered: `loading`, the `active` class state, `:focus-visible`, `error`. The icon part is not
  covered.
- Qt "declared" values come from the widget's own style table (`Button.style_now()`), not from an
  independent reading of what it painted. Pixel probes are the independent check for colours, and
  outer geometry for lengths. Radius and font size have no independent measurement.
- Only top and left edges are probed. Right edges can land on fractional pixels in the browser.
  Here they were integers only because the widths happened to be integers.

## Tier 3 — transitions

**Instrument.**
- Declared timing on the browser side: computed `transition-property / duration /
  timing-function / delay`, expanded per property, with keywords mapped to exact béziers.
- Declared timing on the Qt side: `declared_transitions()` reads the timing back from the live
  `QVariantAnimation` objects (`duration()`, and `easingCurve().toCubicSpline()` for the control
  points), not from the table.
- Frames: the browser forces `:hover` and then runs `getAnimations()` → `pause()` →
  `currentTime = f × duration` for f ∈ {0, .25, .5, .75, 1}. Qt seeks each animation to the
  **same absolute time** (`setCurrentTime`), then grabs. Tier 2 pixel probes run on every frame,
  plus the interpolated text alpha. Specimens: default, primary and basic, each default→hover.

**Evidence** (clean): the property sets are equal (`opacity, background-color, color, box-shadow,
background`), with 100 ms, 0 ms delay and bezier `(0.25, 0.1, 0.25, 1.0)` for each. All 15 frames
pass. The default button's background in the browser is 224→215→206→203→202 at 0/25/50/75/100 %,
and Qt matches it channel for channel (ΔE 0.00). Qt's `QEasingCurve.BezierSpline` reproduces
Chromium's `ease`.

**Mutations.**
- `duration` (background-color 150 ms): declared check `background-color duration_ms 100.0 vs
  150.0` fails. Frames: 13/15. Only the 50 % frames fail, at ΔE 1.19 (default) and 1.14 (primary).
- `easing` (background-color `linear`): declared bezier fails, `(0.25,0.1,0.25,1.0)` against
  `(0.0,0.0,1.0,1.0)`. Frames: 12/15. 50 % fails at ΔE 1.66 / 1.51 and 75 % at 1.31. The 25 %
  frames pass at 0.89 / 0.75.

**Gaps.**
- Frame sensitivity is weak (T3): a 50 % duration error clears the ΔE threshold only at one
  sample. The basic button's background animates transparent→white over a white page, so its
  frames cannot see timing at all; its ring is too thin to move ΔE much. The declared-timing
  check is the strong one.
- Keyframe animations (`loading` spinner) are not exercised. `getAnimations()` reports, for a CSS
  transition in Chromium 159, `effect.getTiming().easing = "ease"` and keyframe easing `linear`.
  The harness relies on the computed style for timing and uses `getAnimations()` only for
  seeking.
- In Qt the blurred inset shadow and the font-weight change jump rather than animate. Fomantic does
  transition `box-shadow`; the basic button's active shadow is the case that would show it. Not
  measured.

## Tier 4 — behaviour

**Instrument.** `scenarios/button/keyboard-and-disabled.yaml` has a fixture (`a` = `btn-default`,
`b` = `btn-default-disabled`), the steps `press: Tab|Space|Enter` and `click: b`, and `expect`
checkpoints `{focused, clicks}`.
- Browser: `page.keyboard.press`, and a raw `page.mouse.click` at the element centre (Playwright's
  `page.click` refuses an element with `pointer-events:none`). Click listeners are injected by the
  driver; the gallery markup is untouched.
- Qt: `QTest.keyClick` to the focus widget (or the page), `QTest.mouseClick`, and the `clicked`
  signal.
- A checkpoint passes when browser == Qt == expect.

**Evidence** (clean): all 5 checkpoints pass, for example step 6
`{'focused': 'a', 'clicks': {'a': 2, 'b': 0}}` on both sides.

**Mutation** `behaviour` (the `Button.keyPressEvent` Enter handling is removed, back to Qt's
default): step 6 shows browser `clicks a=2` against Qt `a=1`, and step 8 the same. Result:
`keyboard-and-disabled.yaml: FAIL`.

**Findings made along the way.**
- `QAbstractButton` does not activate on Enter. An HTML `<button>` does (on keydown), so the port
  needs explicit handling. Tier 4 is the only tier that sees this.
- Qt focuses the first child when a window activates, while a loaded page has nothing focused. The
  Qt driver clears focus after showing the page, to model page load.
- **The exploratory scenario fails, and the spec needs a decision here** (F8).
  `disabled-focus.exploratory.yaml` shows the following. Fomantic's documented disabled button is
  `<button class="ui disabled button">`. The `disabled` class only sets `pointer-events:none`, so
  in the browser Tab still reaches it and Enter still clicks it (`clicks b=1`). A Qt widget with
  `setEnabled(False)` is neither focusable nor activatable.

## Findings

- **F1. CDP node ids.** Calling `DOM.getDocument` again re-binds node ids. A `:hover` forced
  through the old id could then not be cleared, and later frames showed no transitions. The driver
  caches the document and node ids per page load.
- **F2. Fomantic emits invalid declarations.** Examples are `box-shadow: ""` in `.ui.button:focus`
  and `.ui.basic.active.button`, and `background-image: ""`. The browser drops them. Comparing
  against *computed* values is correct; parsing `button.css` source would get them wrong.
- **F3. Shadows that paint nothing.** The computed default shadow
  `rgba(0,0,0,0) 0 0 0 1px inset, rgba(34,36,38,.15) 0 0 0 0 inset` paints nothing. The comparator
  compares only *visible* shadows (alpha > 0 and some non-zero length). This normalisation must be
  written into the spec, or it reads as "declared values equal" and fails on every button.
- **F4. The cascade has to be ported, not just the variables.** The basic-disabled ring comes from
  rule order, not from any variable. Only tier 2 catches this class of bug, and it did, on the
  first run.
- **F5. Text metrics.** Headless Chromium on Linux lays text out with integer glyph advances. Qt
  `PreferFullHinting` gives identical advances on all 7 strings tried, for example
  `Lorem ipsum dolor sit amet, consectetur` at 246 vs 246 and `iiiiiiiiii` at 40 vs 40. Unhinted
  Qt is off by up to 4.5 px (35.47 vs 40) and starts at 1 px on `Default` (46.56 vs 46). But
  rendering *with* full hinting dropped SSIM to 0.83–0.88. The spike therefore lays out with
  full-hinted metrics and paints unhinted outlines (SSIM 0.93–0.99). This is platform-specific:
  Chromium on Windows/macOS will lay text out differently, and so will Qt on DirectWrite/CoreText.
- **F6. Frame time base.** The spec says "seek to 0/25/50/75/100 %". Seeking each side to a
  percentage of *its own* duration makes the frames blind to a wrong duration. Measured: the
  150 ms mutation passed 15/15 frames before the fix and fails 2/15 after.
- **F7. Hover in Qt offscreen** is driven by synthesized enter/leave events, and the widget tracks
  hover itself. Whether `underMouse()` works offscreen was not measured.
- **F8. A class-only `disabled` stays keyboard-reachable in the browser.** Fomantic documents
  `<button class="ui disabled button">` with no `disabled` attribute, so the button keeps focus
  and Enter activation. The Qt `setEnabled(False)` equivalent loses both. Evidence: browser
  `focused b`, `clicks b=1`; Qt `focused a`, `clicks b=0` (`disabled-focus.exploratory.yaml`).

## Tolerances that turned out wrong

- **T1. ΔE2000 ≤ 1 on declared colours** let `#2185d1` pass for `#2185d0` (ΔE 0.16). Tier 1 catches
  it only if the wrong colour goes through the token table. A colour hard-coded in a widget, or a
  wrong cascade choice between two close tokens, would pass tier 2. Declared values are not
  rasterised, so they carry no sampling noise.
- **T2. ±1 px on padding** let a 1 px-per-side padding error pass the padding rows. It was caught
  only because symmetric padding doubles in the outer width. An error on one side would pass
  everything. Like colours, declared paddings carry no noise.
- **T3. ΔE ≤ 1 per frame** is a weak timing check: one failing sample out of five for a 50 %
  duration error, and none for a transition whose colour change is small on the page background.
- Advisory SSIM: absolute values vary by variant (0.88–0.99), so only the spec's
  baseline-relative rule (a drop > 0.02) is usable. That rule is fine as written.

## Recommended spec changes

1. Tier 2: **declared values exact** (colours, paddings, radius, font, opacity). Use ΔE2000 ≤ 1.0
   only for pixel probes and ±1 px only for measured geometry (outer box, part rects).
2. Tier 2: define box-shadow equality as equality of the **visible** shadow list (F3).
3. Tier 3: frames are sampled at the **reference's absolute times**, not at per-side percentages
   (F6). Add a tight check on the interpolated *declared* values per frame, in addition to
   pixels: for example each colour channel within ±1 of 255 and alpha within ±0.01, which the
   spike already does for text alpha. Name the declared-timing check as the primary tier 3 gate.
4. Tier 2/§2: state the text-metrics rule (F5). The reference is headless Chromium on **Linux**,
   and the Qt harness lays out with full-hinted metrics. Rendered glyphs are advisory.
5. Tier 1: generate the per-component variable list from the variables the component's `.less`
   references (via lessc), with `tokens/excluded.yaml` for the rest. Round em/rem to 3 decimals
   of a px.
6. Tier 4: decide what the Qt equivalent of the class-only `disabled` is (F8). Option a: match
   the browser, which means a "disabled-looking" widget that stays focusable and keyboard-active.
   Option b: use `setEnabled(False)` and record the divergence in the coverage notes. Fomantic's
   own docs markup implies option a; accessibility practice implies option b.
7. §9 self-test: keep `harness/mutations.py`-style mutations in CI as standing tests of the
   instruments. Each tier must fail under its mutation.

## Files

- Library: `fomantic_qt/{tokens,button,fonts}.py`
- Harness: `harness/{tier1_tokens,gallery,browser_driver,qt_driver,compare,tier4_scenarios,mutations,run_spike,values,paths}.py`
- Scenarios: `scenarios/button/*.yaml`
- Reference pin: `reference/{VERSION,package.json,package-lock.json}`; fonts `fonts/lato/`; `NOTICE`
- Generated (gitignored): `reference/gallery/button.html`, `report/index.html`,
  `report/mutation-*/index.html`
