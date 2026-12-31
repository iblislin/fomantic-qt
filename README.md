# fomantic-qt

[![PyPI](https://img.shields.io/pypi/v/fomantic-qt)](https://pypi.org/project/fomantic-qt/)
[![Python](https://img.shields.io/pypi/pyversions/fomantic-qt)](https://pypi.org/project/fomantic-qt/)
[![License](https://img.shields.io/pypi/l/fomantic-qt)](LICENSE)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fiblislin%2Ffomantic-qt%2Fbadges%2Fcoverage.json)](https://github.com/iblislin/fomantic-qt/actions/workflows/tests.yml)

The coverage badge counts the lines and branches of `fomantic_qt/` that the unit tests run on `main`.
It does not count the comparison with the browser.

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

## The contrib layer

`fomantic_qt.contrib` holds widgets that Fomantic-UI does not have, composed from the core
components. They are not ports: nothing in it makes the one-to-one claim, and the core never
imports it. The first is `DownloadRow`, a progress bar with the size of a download and a Cancel or
Retry button. It draws a download and does not run one: no network, no thread, no file.

```python
from fomantic_qt.contrib.download import DownloadRow

row = DownloadRow()                           # locale="zh-TW", compact=True, texts={...}
row.cancelRequested.connect(on_cancel)        # it only asks; you answer with set_cancelled()
row.set_bytes(49_500_000, 109_800_000)        # as often as you like, on the GUI thread
row.set_checking()                            # then set_done(), or set_failed("why")
```

<img src="docs/images/contrib-download.png" width="380" alt="A download row running at 45 percent with the text Downloaded 49.5 / 109.8 MB and a Cancel button, a compact row with a thin bar and 45%, a full grey bar with Checking, a green one with Done, and a red bar at 64 percent with the reason Disk full and a blue Retry button">

The second is `StripedProgress`, the core `Progress` with diagonal stripes that move to the right:

```python
from fomantic_qt.contrib.striped_progress import StripedProgress

bar = StripedProgress(60, "Uploading files", color="primary")
wait = StripedProgress(label="Please wait", color="teal", indeterminate=True, text="Installing")
```

<img src="docs/images/contrib-striped.png" width="380" alt="A blue striped bar at 60 percent with the label Uploading files, a teal striped bar on the full track with the text Installing and the label Please wait, and a thin green striped bar at 45 percent">

The third is `FilePathField`, a field to select a file or a folder. The user does not type the path:

```python
from fomantic_qt.contrib.file_path import FilePathField

field = FilePathField("folder", label="Recordings", default_text=lambda: "Default (now: /srv/recordings)")
field.chosen.connect(save_setting)            # only what the user selects; "" is the default
field.set_problem("This folder does not exist.")
```

<img src="docs/images/contrib-file-path.png" width="460" alt="Four fields with a label. The first shows Default (now: /srv/recordings) with a Browse button and a pale Clear button. The second shows /home/user/recordings with both buttons. The third is red and shows /mnt/archive/2026, with the text This folder does not exist under it. The fourth shows No file selected and has only a Browse button">

The fourth is `UnderlineLink` and `UnderlineLinkText`: the core `Link` and `LinkText` with the animated
underline of the website fomantic-ui.com. See [docs/api.md](docs/api.md).

The rules of the layer are in [docs/contrib.md](docs/contrib.md).

## Documentation

- [API and installation details](docs/api.md): `configure()`, `width=None`, and `Popup`, a tip
  or click popup holding text or any widget (`Popup(target, widget=w, on="click")`), and the
  contrib `DownloadRow`, `StripedProgress` and `FilePathField`
- [Count the work of an interaction](docs/testing.md): `fomantic_qt.testing`, for the tests of your
  application
- [How each widget is verified](docs/harness.md): the four tiers, the harness, adding a component
- [Acceptance specification](docs/acceptance-spec.md): what "one-to-one" means
- [Spike report](docs/spike-report.md): what the first (button) spike proved
- [Releasing](docs/releasing.md)

## Licence

Apache-2.0 (see `LICENSE`). Fomantic-UI and Phosphor are MIT-licensed; derived values and bundled
assets carry their notices in `NOTICE`.
