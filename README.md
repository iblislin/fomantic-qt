# fomantic-qt

An unofficial one-to-one port of [Fomantic-UI](https://fomantic-ui.com/) (pinned `2.9.4`) to Qt
Widgets for Python (PySide6 first, PyQt6 via `qtpy`). Icons: [Phosphor](https://phosphoricons.com/)
(MIT).

Status: **specification + acceptance harness.** Not published; local repository.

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
- Tier 3: declared timing (property set, duration, delay, exact cubic-bezier) plus Tier 2
  probes on frames sampled at the reference's absolute times.
- Tier 4: `scenarios/<component>/*.yaml` run on Playwright and on QTest; every checkpoint must
  be equal on both sides and to its `expect`.

### Deliberate deviations

`deviations.yaml` records behaviour the user decided to take from Qt rather than Fomantic. They
apply to tier 4 only (the loader rejects any other tier). A scenario checkpoint opts in with
`deviation: <id>`, which skips exactly that deviation's `checks` keys for that checkpoint; other
keys in it, and every untagged checkpoint, are still compared. A tag that is unknown or outside
the deviation's `components` / `applies_when` is an error, not a skip.

### Adding a component

1. Add `harness/components/<name>.py` (`-` becomes `_`) exposing `COMPONENT`, an instance of a
   `harness.component.Component` subclass. Declare the documented example page and the class
   lists to extract (`example`, `wanted`), `specimens()` with their states, `probe_points`,
   `parts`, `token_specs`, `transitions` + `timing_specimen`, the `qt_*` adapter methods, and
   `mutations` — at least one per tier that is not n/a. `harness/components/button.py` is the
   worked example.
2. Add `scenarios/<name>/*.yaml`.
3. Set the component's row in `coverage.yaml` to `in-progress` (and any tier n/a reasons).

No harness module changes: `harness.registry` discovers the module, and the runner refuses to run
if the module and `coverage.yaml` disagree or a tier lacks a mutation.

## Licence

Apache-2.0 (see `LICENSE`). Fomantic-UI and Phosphor are MIT-licensed; derived values and bundled
assets carry their notices in `NOTICE`.
