# Acceptance harness

Setup (once): the venv `~/venv/fomantic-qt` holds `requirements-harness.txt` plus
`playwright install chromium`; the reference (`reference/package-lock.json`) is installed by npm
under `reference/` with `--ignore-scripts` (see the spike report). A git worktree may symlink
`reference/node_modules` to the main checkout's install instead.

```
python -m harness.run --all                    # every registered component, all four tiers
python -m harness.run --component button       # one component
python -m harness.run --mutations              # every registered mutation must be caught
python -m harness.run --component button --mutate padding   # one mutation, by hand
python -m unittest discover -s tests -t .      # the harness's own logic
```

`--all` prints one line per component,
`<name>  TIER 1: PASS|FAIL|n/a  TIER 2: …  TIER 3: …  TIER 4: …`, then a summary of
`coverage.yaml`. A tier prints `n/a` only when `coverage.yaml` records `tiers: {N: "n/a:
<reason>"}` for the component; a component that declares nothing for a tier without such a reason
FAILS that tier. Exit status is non-zero if any component fails.

`--mutations` first runs each component clean (the baseline), then runs every registered mutation
in a fresh process and checks that the mutation's target tier FAILS. It prints
`N/N mutations caught` and exits non-zero if any mutation survives, crashes instead of failing, or
targets a tier whose baseline is not PASS.

A mutation that stops with an error of its own prints `BROKEN` with that error, and is not caught. The
usual reason: the function that it replaces has new parameters. Give the replacement `*args, **kw`, and
pass them on. This also applies when the tier fails: Qt only prints an error in a `paintEvent`, and the
picture is wrong because nothing was painted.

Reports: `report/<component>/index.html` (browser | Qt | diff per state and per transition
frame, with every compared row), `report/<component>/mutation-<name>/` for mutation runs, and
`report/index.html` after `--all`.

## Tiers and tolerances (spec sections 3-6)

- Tier 1: the pinned `lessc` resolves the component's `token_specs` in its Fomantic scope; every
  value must equal the Qt token table exactly.
- Tier 2: declared values (colours, paddings, radius, visible box-shadows, font size/weight,
  opacity) are compared **exactly**; dE2000 <= 1.0 applies only to sampled pixels and +-1 px only
  to measured geometry (outer box, part rects).
- Icon parts (`Part(kind="icon")`): Phosphor glyphs on the Qt side, Font Awesome in the
  reference. Box, declared colour and vertical alignment are compared; glyph shape is reported
  `n/a: different icon set`, and icon areas are masked out of the diff image and SSIM.
- Parts (`Part(name, selector)`) may be pseudo-elements (`label::before`); their box comes from
  the computed style and is refused unless absolutely positioned and untransformed (a
  `Part(pseudo="::before"|"::after")` part has no rect, so its size goes through `measured`).
  Every declared part style (colour, background colour and image, top border width/colour, top
  radii, visible box-shadows, opacity) is compared exactly whenever either side reports it, so
  the Qt side reports all of them (a percentage radius such as the slider thumb's `100%` is
  compared as text). A part rendered on neither side (`content: none`, or absent
  on both) agrees; on one side only it fails. A `display: none` element still has a (zero) rect
  in the browser, so a part that must be "absent" while hidden needs a selector that only
  matches while it is shown (accordion's `.content:is(.active, .animating)`).
- More declared values: `declared_extra` (root properties such as borders and margins) and
  a part's `declared` (exact) / `measured` (+-1 px) properties.
- States the root's pseudo-classes cannot reach (`:hover` on a label, a checked input) come
  from `browser_state(state) -> BrowserState(force=((selector, pseudos), ...), enter_js,
  leave_js)`; the default forces `pseudo_for(state)` on the root. `state_selector` forces a
  state on one descendant (an input wrapper's `<input>`); `capture_outset` widens both images
  for paint outside the border box (outer shadows, arrows), with the Qt box reported as
  `qt_measure()["box"]`; `Specimen.attrs` adds root attributes (`data-percent`).
  A static state's reference screenshot is taken once it is pixel-identical two frames later
  (an element that just finished animating is re-rasterised for a few frames), after the
  module's end events have run and their own transitions have been finished. A component whose
  specimens need different probe points (a popup around its target) overrides
  `probe_points_for(specimen_id, img, style)`; the default calls `probe_points`.
  A picture can hold a part of the next specimen. Before a Qt capture, the harness brings each
  such specimen to rest, as the reference page is at rest (#105).
  A component whose animation is a transform (a box scaling in, a 3D turn) may also override
  `frame_probe_points_for(specimen_id, img, style)` for tier 3 frames, to leave out the points on
  1 px lines, curved edges and soft shadows, whose anti-aliasing a re-rasterised layer in the
  browser and a resampled one in Qt render differently (the reference image is passed, so it may
  pick the flat areas of that frame); the default calls `probe_points_for`.
- Viewport widths (issue #4): a specimen may be rendered at a viewport width of its own, because
  a media query is a function of the viewport and not of the widget's parent.
  `harness.component.at_widths(specs, widths, cell_px)` makes one `Specimen` per width, named
  `<id>-w<width>` (so a report row says which width failed): `Specimen.viewport_w` is the width
  the browser's viewport is resized to before the specimen is measured, and the width the Qt
  adapter reads from the specimen in `qt_build` (`viewport_width=`, `available_width=`).
  `Specimen.cell_px` gives a specimen a gallery cell of its own height: every specimen of a page
  is laid out again at every width, so a cell must hold the specimen at its TALLEST width, or the
  next one spills into its image. `Component(lazy_page=True)` builds only the specimen a Qt
  capture is about. A browser screenshot of such a page is a `full_page` clip, so its viewport
  stays small. Use the widths on both sides of every edge of the component's media queries
  (767 / 768, 991 / 992, 1199 / 1200, 1919 / 1920) and one inside each range;
  `tests/test_responsive_widths.py` checks them against the pinned CSS. The responsive
  components are `container-responsive`, `grid-responsive`, `card-responsive` and
  `step-responsive`; their mutations move one edge by 1 px, which only the rows at that width see.
- Small-text pixels (spec, decided 2026-12-07): where Chromium and Qt cannot agree on a fully
  covered pixel at 1x (regular text under ~14 px, a thin `/`, a sharp vertex), the probe is
  not skipped and no tolerance is loosened: the component names a device pixel ratio per
  specimen, `probe_scales_for(specimen_id) -> (4,)`, and both sides capture that specimen's
  tier 2 states again at that ratio (Chromium: a page with that `deviceScaleFactor`, the 1x
  capture's CSS area screenshotted as a clip; Qt: the same page area rendered into a pixmap
  of that device pixel ratio). `scaled_probe_points_for(specimen_id, scale, img, style)`
  places probes in the scaled image's device pixels, and they are compared with the same
  dE2000 <= 1.0 as every other probe (rows `pixel @4x <name>`; the images are saved as
  `<stem>@4x-browser.png` / `-qt.png`). A scale captured on one side only, or a scale with no
  probe, fails. Pick the smallest scale whose pixels agree and record it next to the probe.
  Chromium lays the page out again at that ratio and snaps text to the finer grid, while Qt
  renders its 1x layout finer, so a glyph can sit up to 1 CSS px (vertically) to 2 CSS px
  (along a run) away from where the 1x layout put it: scaled probes compare paint, not
  position (`_ink.scaled_run_probes`: a run's solid ink pixel and the mean colour of its
  padded box); position stays with the 1x rects and probes.
- Rings (GitHub issue 5): a loader's ring is a circle, and point probes at the compass points
  cannot tell a whole track from four strips round them (every probe sits where a fragment
  still is). A component draws no ring unless it overrides `ring_probes_for(specimen_id, scale,
  img, style, state) -> (RingProbe(name, cx, cy, radius, track, arc),)`: the circle through the
  middle of the border band, the track colour and the arc colour (CSS text, composited over the
  pixel at the centre). Tier 2 then walks the circle at 720 angles on each side's own capture
  (the strongest pixel within +-0.5 px of the radius counts), classifies every angle as arc,
  track or missing, and requires per side the track over >= 90 % of the circumference the arc
  does not cover (`ring <name> track`) and the arc over its declared quarter +- 0.06
  (`ring <name> arc`). A ring outside the capture, or declared on one side only, fails: an
  empty read never passes. Declared on `form-loading` (also at 2x), every `loader` specimen
  and `se-loading`.
- Tier 3: declared timing (property set, duration, delay, exact cubic-bezier) for every
  transition specimen, on the root and each of `timing_parts` (names of `Part`s, so a
  descendant such as an input's `<input>` is one; `transition: all 0s` is no transition; the Qt
  declaration names its part with a `part` key), plus Tier 2 probes and the declared
  `frame_values` (`FrameValue(name, part, prop, kind)`) on frames sampled at the reference's
  absolute times; every animation of a specimen is seeked to the same absolute time (fraction
  x the longest duration), on both sides. `qt_frame_parts` adds interpolated part values per
  frame. An infinite animation is held paused at 0 for static captures and sought like any
  other in tier 3. A transition is started and given two rendered frames before and after it is sought
  (an opacity animation paused in the task that started it was screenshotted a frame in).
  `TransitionSample(specimen, state, fractions=(...))` samples fewer than the default five
  steps (0, .25, .5, .75, 1) for an animation whose end removes the element from the page (a
  fade out that finishes in `display: none` has nothing left to capture at 1.0).
- Tier 4: `scenarios/<component>/*.yaml` run on Playwright and on QTest; every checkpoint must
  be equal on both sides and to its `expect`.

## Tier 4 scenario steps and observables

```yaml
fixture: {c: {specimen: fake-check}, t: {specimen: fake-text}}
steps:
  - hover: c                        # pointer to a member's centre ...
  - click: {target: c, part: box}   # ... or to a named part (scenario_parts / parts)
  - drag: {target: c, part: box, by: [40, 0]}  # press on the part, move 40 px right in 4
                                    # pointer moves, release (dx, dy in px; a part is required)
  - act: {target: c, name: show}    # one of the component's `actions`: JavaScript over the
                                    # member's element in the browser, `qt_act(widget, name)` in
                                    # Qt (what the app's own code does: a toast is shown by an
                                    # API call, not by the pointer)
  - press: Down                     # Tab Shift+Tab Space Enter Escape Up Down Left Right
                                    # Home End PageUp PageDown Backspace
                                    # (aliases ArrowDown, Esc, Return)
  - type: "abc"                     # into the focused element
  - wait_animation                  # finish every running animation on both sides
  - wait: 80                        # let 80 ms pass on both sides (a module's setTimeout
                                    # delays, an animation in flight); see "The clock" below
  - expect: {focused: t, hovered: c, clicks: {c: 1}, checked: {c: true}, value: {t: "abc"}}
```

Built-in checkpoint keys: `focused` / `hovered` (the member containing the focused / hovered
element, or `null`) and `clicks` (activations per member). A component adds its own with
`observables=(Observable("open", js="el.classList.contains('visible')", qt="qt_open"), ...)`:
`js` is an expression over `el`, the member's root element, and `qt` names a component method
`qt_open(widget)` returning the same value. Per-member keys take `{member: value}`, or a bare
value when the fixture has one member. **An unknown key, key name, member or part is an error
before anything runs** — an unread key would read `null` on both sides and pass vacuously.
`click` / `hover` on a part use the part's selector in the browser and `qt_part_at(widget,
part) -> (QWidget, QPoint)` in Qt. `tests/fake_component.py` is a worked example of all of it.

### The clock

In tier 4, only the steps of a scenario move the time. Real time changes nothing, so a busy machine
gives the same result as an idle one.

- **Browser:** `BrowserDriver.pause_time` stops the timers and the animations of the page.
- **Qt:** `harness/qt_clock.py` does the same from the creation of a `ScenarioPage` to its `close()`. It
  controls each `QVariantAnimation`, and each `QTimer` that Python starts.

`wait: N` moves both clocks by N ms. In Qt, a timer fires at its exact time, and an animation ends at its
exact time. In the browser, the difference is 10 ms or less.

Rules for a `wait`:

1. Put the check near the end that it must see, for example 50 ms after it. A long wait does not make the
   check safer. It hides a component that is too slow.
2. Check one time before the end also. This finds a component that is too fast.
3. Keep 20 ms or more between the check and the event. This is more than the step of the browser.

The clock cannot move a time that a component reads itself, for example with `time.monotonic()`.
`tests/test_qt_clock.py` finds such code in the library.

## Gallery markup policy

The Fomantic documentation repository has **no licence**, so its HTML is never copied. A
component takes its gallery markup from exactly one of:

- `example=`: a page shipped in the pinned `fomantic-ui` npm package (MIT,
  `examples/components/*.html`); the gallery extracts the elements whose class set equals each
  `wanted` entry (button does this);
- `markup=`: the component module's **own** minimal HTML, written from Fomantic's class names
  and the rules in `reference/node_modules/fomantic-ui/dist/components/<css>.css`. The same
  extractor picks the `wanted` elements from it, and the gallery refuses it if any class in it
  is named by none of the component's `css` files (a `.class` selector, or a word of a
  `[class*="very basic"]` attribute selector, which is how Fomantic spells `very`).

`specimens()` gets the extracted elements from `self.extract()` either way; the generated page's
header comment records which source was used.

## Fomantic module JS

A module component takes its reference behaviour from Fomantic's own jQuery module:

```python
COMPONENT = CheckboxComponent(..., scripts=("checkbox",),
                              init_js="$('.ui.checkbox').checkbox();")
```

`scripts` names `dist/components/<name>.js` files of the pinned package; the gallery loads jQuery
(`reference/node_modules/jquery`, MIT) first, then those files, then runs `init_js` once. The
browser driver waits for it and fails if it threw; a module the package lacks, or `init_js`
without `scripts`, is refused.

Animations in the reference page: finishing them (`finish_animations`) and seeking them (tier 3)
each wait two frames afterwards, because a jQuery module completes a transition in an
`animationend` handler that runs after `finish()` returns; Chromium runs with
`--disable-threaded-animation` (`browser_driver.CHROMIUM_ARGS`), because a compositor-driven
animation paused right after it started was painted a few percent in. It also runs with
`--disable-partial-raster`, because a part of a tile that Chromium did not paint again kept one
pixel of an earlier state (the toggle, #80). A module that
completes with a fail-safe timer (Fomantic's transition module, 100 ms after the animation) must
have it turned off in `init_js` (`$.fn.transition.settings.useFailSafe = false;`), or the timer
finishes an animation tier 3 has paused. A state whose entry is asynchronous returns a Promise
from `BrowserState.enter_js` (dropdown's `closing` waits 350 ms, then hides).

Tier 3 holds the timeline of the page before `enter_js`. An animation that starts later then stays
at its start, also when a module starts it after `enter_js` returns. The rules:

1. `enter_js` does not wait for an animation to end, because the timeline does not move. It can wait
   for a timer, or it can call `finish()` on an animation.
2. Put the part of an entry that must end in real time in `BrowserState.settle_js`. It runs before
   the hold (toast's `close-hover`).

The seek can end an animation, and the end can start new ones (the button of a flyout gets the focus
and fades). The seek holds each of them and gives it the same absolute time, as Qt's side does. A
jQuery effect that starts there must stand still too (`toast`'s collapse: its `Date.now` is frozen).

Before each frame, the harness changes the zoom of the page and changes it back
(`BrowserDriver.raster_again`). Chromium then paints each layer anew, so a frame does not depend on
how long ago an earlier one moved a layer.

A module that animates with jQuery (`accordion`'s `slideDown`, `toast`'s `hide`) has no Web
Animation to seek. Its `init_js` may define `window.__fqtSeek(ms)`; the tier 3 seek calls it with
the same absolute time the Web Animations were seeked to. `accordion.py`'s harness module shows
the pattern: `Date.now` (which jQuery's effects read) is frozen when the state is entered and each
frame advances it and calls `jQuery.fx.tick()`.

A Qt page parks nothing but resets hover: every child the leftover offscreen pointer is "over"
when the page is shown is sent a Leave, so each page starts un-hovered.

## Deliberate deviations

`deviations.yaml` records behaviour the user decided to take from Qt rather than Fomantic. They
apply to tier 4 only (the loader rejects any other tier). A scenario checkpoint opts in with
`deviation: <id>`, which skips exactly that deviation's `checks` keys for that checkpoint; other
keys in it, and every untagged checkpoint, are still compared. A tag that is unknown or outside
the deviation's `components` / `applies_when` is an error, not a skip.

## Deliberate differences in tiers 1 and 2

No component may be red without a reason. A fault is repaired. A difference that we want has an entry
in the module of the component, with the number of its issue and with its exact value:

- `own_tokens` (tier 1): an `OwnToken` is a token that Fomantic does not have. Its value must be the
  value of the entry.
- `known` (tier 2): a `KnownDifference` names a row of the report, and the value of Chromium and of
  Qt. The row passes only while both sides have exactly these values.

An entry skips no check. When a value changes, the tier fails, also when the two sides become equal.
An entry for a row or a specimen that does not exist fails too.

## Adding a component

1. Add `harness/components/<name>.py` (`-` becomes `_`) exposing `COMPONENT`, an instance of a
   `harness.component.Component` subclass. Declare the markup source and the class lists to
   extract (`example` or `markup`, and `wanted`; see the markup policy), `specimens()` with
   their states, `probe_points`, `parts`, `token_specs`, `transitions` + `timing_specimen`,
   tier 4 `observables` / `scenario_parts`, the `qt_*` adapter methods, and `mutations` — at
   least one per tier that is not n/a. `harness/components/button.py` is the worked example;
   `label.py` (pseudo part, outset), `input.py` (state selector, icon part, scenarios) and
   `progress.py` (infinite animation, frame parts) show the other declarations; `popup.py` and
   `modal.py` are overlay components: a scene wrapper as the specimen, per-specimen probes,
   timers observed with `wait` steps, and Qt-side layers composited the way the browser does.
2. Add `scenarios/<name>/*.yaml`.
3. Set the component's row in `coverage.yaml` to `in-progress` (and any tier n/a reasons).

No harness module changes: `harness.registry` discovers the module, and the runner refuses to run
if the module and `coverage.yaml` disagree or a tier lacks a mutation.
