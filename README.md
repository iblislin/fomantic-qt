# fomantic-qt

[![PyPI](https://img.shields.io/pypi/v/fomantic-qt)](https://pypi.org/project/fomantic-qt/)
[![Python](https://img.shields.io/pypi/pyversions/fomantic-qt)](https://pypi.org/project/fomantic-qt/)
[![License](https://img.shields.io/pypi/l/fomantic-qt)](LICENSE)

An unofficial one-to-one port of [Fomantic-UI](https://fomantic-ui.com/) (pinned `2.9.4`) to Qt
Widgets for Python (PySide6), checked against the real Fomantic-UI in a browser, widget by widget.
Icons: [Phosphor](https://phosphoricons.com/) (MIT).

## Quick start

```
pip install fomantic-qt
```

```python
from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt.button import Button
from fomantic_qt.form import FormField
from fomantic_qt.header import Header
from fomantic_qt.input import Input

app = QApplication([])
fomantic_qt.configure()

window = QWidget()
window.setStyleSheet("background: white")
layout = QVBoxLayout(window)
layout.addWidget(Header("Sign in", width=None))
layout.addWidget(FormField("Email", width=None,
                           control=Input(label_icon="mail", placeholder="you@example.com")))
password = Input(label_icon="lock", placeholder="At least 8 characters")
password.field.setEchoMode(QLineEdit.Password)
layout.addWidget(FormField("Password", required=True, width=None, control=password))
layout.addWidget(Button("Sign in", "primary"))
window.resize(360, window.sizeHint().height())
window.show()
app.exec()
```

<img src="docs/images/quickstart.png" width="360" alt="The quick-start window: a Sign in header, Email and Password fields with mail and lock icon labels and the grey placeholders you@example.com and At least 8 characters, and a blue Sign in button">

The icons need fomantic-qt 0.2.0 or later.

Python 3.10 or later; installs `PySide6-Essentials` and `numpy`. The same program is
[`examples/quickstart.py`](examples/quickstart.py).

## Documentation

- [API and installation details](docs/api.md): `configure()`, `width=None`, and `Popup`, a tip
  or click popup holding text or any widget (`Popup(target, widget=w, on="click")`)
- [How each widget is verified](docs/harness.md): the four tiers, the harness, adding a component
- [Acceptance specification](docs/acceptance-spec.md): what "one-to-one" means
- [Spike report](docs/spike-report.md): what the first (button) spike proved
- [Releasing](docs/releasing.md)

## Licence

Apache-2.0 (see `LICENSE`). Fomantic-UI and Phosphor are MIT-licensed; derived values and bundled
assets carry their notices in `NOTICE`.
