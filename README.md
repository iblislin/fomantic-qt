# fomantic-qt

[![PyPI](https://img.shields.io/pypi/v/fomantic-qt)](https://pypi.org/project/fomantic-qt/)
[![Python](https://img.shields.io/pypi/pyversions/fomantic-qt)](https://pypi.org/project/fomantic-qt/)
[![License](https://img.shields.io/pypi/l/fomantic-qt)](LICENSE)

An unofficial one-to-one port of [Fomantic-UI](https://fomantic-ui.com/) (pinned `2.9.4`) to Qt
Widgets for Python (PySide6). Icons: [Phosphor](https://phosphoricons.com/) (MIT). Status:
**specification + acceptance harness.** Packaged as `fomantic-qt` (import package
`fomantic_qt`); see [Install](#install) and [Releasing](docs/releasing.md).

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

## How it is verified
Each component is checked against the pinned Fomantic-UI reference, in four tiers:

- **Tier 1**: the Fomantic tokens, resolved by the pinned `lessc`, must equal the Qt token table exactly.
- **Tier 2**: declared values must match exactly; sampled pixels and measured boxes match within tolerance.
- **Tier 3**: transitions must match in declared timing and in frames sampled at the same times.
- **Tier 4**: scripted interactions run in the browser and in Qt; every checkpoint must match on both sides.

- `python -m harness.run --all`: every registered component, all four tiers.
- `python -m harness.run --mutations`: every registered mutation must be caught.

- What "one-to-one" means and how it is verified: [`docs/acceptance-spec.md`](docs/acceptance-spec.md)
- What the button spike proved: [`docs/spike-report.md`](docs/spike-report.md) (its `harness.run_spike` commands are superseded by `harness.run` above)

Setup, reports, tolerances, scenario steps and adding a component: [`docs/harness.md`](docs/harness.md).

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

To cut a release, see [docs/releasing.md](docs/releasing.md).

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

## Licence

Apache-2.0 (see `LICENSE`). Fomantic-UI and Phosphor are MIT-licensed; derived values and bundled
assets carry their notices in `NOTICE`.
