# fomantic-qt

[![PyPI](https://img.shields.io/pypi/v/fomantic-qt)](https://pypi.org/project/fomantic-qt/)
[![Python](https://img.shields.io/pypi/pyversions/fomantic-qt)](https://pypi.org/project/fomantic-qt/)
[![License](https://img.shields.io/pypi/l/fomantic-qt)](LICENSE)

An unofficial one-to-one port of [Fomantic-UI](https://fomantic-ui.com/) (pinned `2.9.4`) to Qt
Widgets for Python (PySide6). Icons: [Phosphor](https://phosphoricons.com/)
(MIT).

Status: **specification + acceptance harness.** Packaged as `fomantic-qt` (import package
`fomantic_qt`); see [Install](#install) and [Releasing](#releasing).

## Quick start

```
pip install fomantic-qt
```

```python
from PySide6.QtWidgets import QApplication
import fomantic_qt
from fomantic_qt.button import Button

app = QApplication([])
fomantic_qt.configure()          # 14 px em, Lato; see the API section
button = Button("Save", "primary")
button.show()
app.exec()
```

Python 3.10 or later; installs `PySide6-Essentials` and `numpy`. More in [Install](#install)
and [API](#api).

## Background

- What "one-to-one" means and how it is verified: [`docs/acceptance-spec.md`](docs/acceptance-spec.md)
- What the button spike proved: [`docs/spike-report.md`](docs/spike-report.md) (its
  `harness.run_spike` commands are superseded by `harness.run` below)

## Acceptance harness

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

Reports: `report/<component>/index.html` (browser | Qt | diff per state and per transition
frame, with every compared row), `report/<component>/mutation-<name>/` for mutation runs, and
`report/index.html` after `--all`.

### Tiers and tolerances (spec sections 3-6)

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

### Tier 4 scenario steps and observables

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
  - wait: 80                        # let 80 ms of REAL time pass on both sides (a module's
                                    # setTimeout delays, an animation in flight)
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

### Gallery markup policy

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

### Fomantic module JS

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
animation paused right after it started was painted a few percent in; and a module that
completes with a fail-safe timer (Fomantic's transition module, 100 ms after the animation) must
have it turned off in `init_js` (`$.fn.transition.settings.useFailSafe = false;`), or the timer
finishes an animation tier 3 has paused. A state whose entry is asynchronous returns a Promise
from `BrowserState.enter_js` (dropdown's `closing` waits 350 ms, then hides).

A module that animates with jQuery (`accordion`'s `slideDown`, `toast`'s `hide`) has no Web
Animation to seek. Its `init_js` may define `window.__fqtSeek(ms)`; the tier 3 seek calls it with
the same absolute time the Web Animations were seeked to. `accordion.py`'s harness module shows
the pattern: `Date.now` (which jQuery's effects read) is frozen when the state is entered and each
frame advances it and calls `jQuery.fx.tick()`.

A Qt page parks nothing but resets hover: every child the leftover offscreen pointer is "over"
when the page is shown is sent a Leave, so each page starts un-hovered.

### Deliberate deviations

`deviations.yaml` records behaviour the user decided to take from Qt rather than Fomantic. They
apply to tier 4 only (the loader rejects any other tier). A scenario checkpoint opts in with
`deviation: <id>`, which skips exactly that deviation's `checks` keys for that checkpoint; other
keys in it, and every untagged checkpoint, are still compared. A tag that is unknown or outside
the deviation's `components` / `applies_when` is an error, not a skip.

### Adding a component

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

## Install

```
pip install fomantic-qt
```

Runtime dependencies: `PySide6-Essentials>=6.12` and `numpy`; Python 3.10 or later. The wheel
holds only `fomantic_qt/`: the code and the runtime assets under `fomantic_qt/assets/` (Lato,
the Fomantic checkbox font, the divider line image), `fomantic_qt/icons/` (Phosphor) and
`fomantic_qt/noto/` (Noto emoji and flags), each with its licence text, plus `LICENSE` and
`NOTICE`. The harness, tests, scenarios and `reference/` are not packaged.

Build locally with `python -m build` (sdist and wheel into `dist/`).

## API

### `fomantic_qt.configure(em_px: float = 14.0, family: str | None = None) -> None`

Sets the root em size in px (Fomantic's `@emSize`, 14 px by default) and the text font family
(`None`: the bundled Lato) for the whole process:

```python
import fomantic_qt

fomantic_qt.configure(em_px=17.0, family="Noto Sans")   # before any widget exists
```

- **Call it before the first widget is created.** The configuration is frozen by its first
  read; a later call raises `RuntimeError` (a call with the values already in force is a
  no-op). There is no live re-layout.
- Every length Fomantic writes in `em` or `rem` is its value at 14 px scaled by `em_px / 14`,
  through one function, `fomantic_qt.config.css_px`, as changing `@emSize` does in Fomantic.
  Lengths Fomantic writes in `px` stay px, as they do in a browser: 1 px borders stay one
  pixel, shadows keep their offsets and blur, and fixed widths and breakpoints (a card's
  290 px, a container's widths, the checkbox's 17 px box) do not grow. The token tables mark
  those values (`fomantic_qt._css.CssPx`), and `tests/test_px_lengths.py` holds the marks to
  what lessc reports for each Fomantic variable. Nor do the `width` / `height` a caller passes
  (its geometry) or the paint margin a widget keeps around its border box for shadows
  (`PAINT_OUTSET` and its kin) scale. A length written as a bare number inside a layout
  function may not yet follow these rules, so a widget not covered by
  `tests/test_configure.py`'s sample should be checked at the size you use.
- Text whose metrics are rounded to whole pixels (Chromium-style hinted advances, an `<input
  size=N>` width) follows the font at the new size, so it is not exactly `em_px / 14` of the
  default.
- `family` replaces Lato wherever a widget sets a text font (italic text uses the family's own
  italic). It is not bundled or loaded for you: register it with `QFontDatabase` first, or name
  an installed family.
- **Pixel comparisons against Fomantic hold only at the defaults.** The acceptance harness
  never calls `configure()`.

### `width=None`: a widget that follows its layout

`Progress`, `Message`, `Table`, `Header`, `Slider`, `FormField` and `Segment` take
`width=None` to mean "the width the layout gives": the horizontal size policy is `Expanding`,
the widget lays itself out again on every resize, and `sizeHint().width()` (and
`minimumSizeHint()`) is Fomantic's shrink-to-fit width for the content. A number keeps the
fixed border-box width, as before (the acceptance harness passes numbers). A compact
`Message` shrinks to its content whatever the width; a message's or a table's height is set
from its layout at each width.

## Releasing

Releases are cut by tag; `.github/workflows/publish.yml` does the rest.

1. Once, before the first release: register a **pending publisher** on PyPI (Account settings →
   Publishing → Add a new pending publisher) with PyPI project name `fomantic-qt`, owner
   `iblislin`, repository `fomantic-qt`, workflow `publish.yml`, environment `pypi`; and create
   the `pypi` environment in the GitHub repository settings (optionally with required
   reviewers). Trusted Publishing uses GitHub's OIDC token, so no PyPI token is stored as a
   secret.
2. Set `version` in `pyproject.toml`, commit, then tag and push the tag:
   `git tag -a v0.1.0 -m 'fomantic-qt 0.1.0' && git push github v0.1.0`.
3. The workflow refuses a tag that differs from `v<version>`, builds the sdist and wheel once,
   attaches both to the GitHub release of the tag (creating it if needed), and publishes them
   to PyPI from the `pypi` environment.

A version number can be uploaded to PyPI only once; fix a bad release with a new version.

## Licence

Apache-2.0 (see `LICENSE`). Fomantic-UI and Phosphor are MIT-licensed; derived values and bundled
assets carry their notices in `NOTICE`.
