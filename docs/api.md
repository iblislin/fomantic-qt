# API

## `fomantic_qt.configure(em_px: float = 14.0, family: str | None = None) -> None`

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

## `width=None`: a widget that follows its layout

`Progress`, `Message`, `Table`, `Header`, `Slider`, `FormField` and `Segment` take
`width=None` to mean "the width the layout gives": the horizontal size policy is `Expanding`,
the widget lays itself out again on every resize, and `sizeHint().width()` (and
`minimumSizeHint()`) is Fomantic's shrink-to-fit width for the content. A number keeps the
fixed border-box width, as before (the acceptance harness passes numbers). A compact
`Message` shrinks to its content whatever the width; a message's or a table's height is set
from its layout at each width.

## Installation details

Runtime dependencies: `PySide6-Essentials>=6.12` and `numpy`; Python 3.10 or later. The wheel
holds only `fomantic_qt/`: the code and the runtime assets under `fomantic_qt/assets/` (Lato,
the Fomantic checkbox font, the divider line image), `fomantic_qt/icons/` (Phosphor) and
`fomantic_qt/noto/` (Noto emoji and flags), each with its licence text, plus `LICENSE` and
`NOTICE`. The harness, tests, scenarios and `reference/` are not packaged.

Build locally with `python -m build` (sdist and wheel into `dist/`).
