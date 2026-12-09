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

Requires Python 3.10 or later, `PySide6-Essentials>=6.12` and `numpy`. Packaging details are in [docs/api.md](docs/api.md#installation-details); the harness, which is not packaged, is in [docs/harness.md](docs/harness.md).

To cut a release, see [docs/releasing.md](docs/releasing.md).

## API
Public entry points, with details in [docs/api.md](docs/api.md):

- `fomantic_qt.configure()`
- `width=None`
- Widget modules, such as `fomantic_qt.button`

## Licence

Apache-2.0 (see `LICENSE`). Fomantic-UI and Phosphor are MIT-licensed; derived values and bundled
assets carry their notices in `NOTICE`.
