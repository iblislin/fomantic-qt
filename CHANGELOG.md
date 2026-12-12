# Changelog

## Unreleased

- **`Input(placeholder=...)` with Fomantic's placeholder colours** (#12). `Input` (and
  `NumberInput`, through its inner line edit) takes `placeholder=` and has
  `set_placeholder()` / `placeholder()`. `_apply()` now sets the `PlaceholderText` palette role,
  so the text is no longer Qt's default grey: `rgba(191, 191, 191, 0.87)`, `rgba(115, 115, 115,
  0.87)` while focused, `#e7bdbc` / `#da9796` for an `error` input (blurred / focused), exactly
  input.css 2.9.4's `::placeholder` rules; a disabled input keeps the default colour (its
  0.45 opacity fades it). The harness compares the `::placeholder` colour per state and the
  placeholder's pixels at 4x against the reference, with a tier 4 scenario for typing. The
  README quick start and `docs/images/quickstart.png` show the placeholders.
- Fix: a garbage-collected `Input` could raise `AttributeError: '_FocusWatch' object has no
  attribute 'owner'` from its focus filter while Qt deleted the focused editor.

- **`configure(families=[...])`: a font family list** (#10). `configure(family=...)` took one
  family, so a CJK string in a `Button`, `ButtonGroup` or any other component fell back to
  whatever the system picked (WenQuanYi Zen Hei on Linux). `families` takes a list or tuple in
  priority order; every component font is now built with `QFont.setFamilies()`, so Qt falls back
  per glyph in that order. `family="X"` works as before (it is `families=["X"]`); passing both
  raises `ValueError`. Sizes, weights and metrics are unchanged.

## 0.3.1

- **Fix: the bundled font did not load on Windows.** 0.3.0 shipped Lato as WOFF2, which Qt's
  Windows font path cannot decode: `QFontDatabase.addApplicationFont` returned -1 for all three
  files (by path and from memory) while `C:\Windows\Fonts\arial.ttf` loaded in the same process
  (PySide6 6.12.1, GitHub Windows runner), so `fonts.load_fonts()` raised
  `RuntimeError: Qt could not load font ...` and an application using the library could not
  start there. Linux was unaffected.
- The text font is now plain TrueType: `FQTLatin-{Regular,Bold,Italic}.ttf`, decoded losslessly
  from the very WOFF2 files of Fomantic-UI 2.9.4 (`tools/vendor_lato.py`; every table but `name`
  is byte-identical to the decoded WOFF2, so metrics and glyphs do not change).
- **The family is now named "FQT Latin"**, not "LatoLatin": Lato's licence (SIL OFL 1.1) reserves
  the name "Lato", and a format conversion is a Modified Version, which may not use it.
  `fonts.load_fonts()` and `fonts.load_italic()` return `"FQT Latin"`; code that looked the
  family up by the old name `LatoLatin` must use the returned name. The copyright and licence
  records are kept in the font's name table; NOTICE and docs/licence-audit.md state the
  modification.
- Tests: `tests/test_fonts.py` checks that every shipped font file is an sfnt container (never
  WOFF2), that the families register with `QFontDatabase`, and that no font name contains
  "Lato"; the new `fonts` workflow runs it on `windows-latest` as well as Linux.
- Harness: `gallery.verify_fonts()` pins Fomantic's WOFF2 and the converted TrueType by sha256
  instead of comparing the two files byte for byte.

## 0.3.0

- `Popup` is a container (GitHub issue 8): besides its text it holds any QWidget
  (`widget=` / `set_widget()`), sized like Fomantic's shrink-to-fit popup from the widget's
  max- and min-content widths and its height for the width, and laid out again when the
  widget's size hint changes. New: `width` (`wide`, `very wide`, `flowing`), `hoverable`,
  `on="click"` (toggles on a click, takes focus, closes on Esc or a click outside),
  `top_level` (a `Qt.ToolTip` / `Qt.Popup` window), `accessible_text`, `toggle()`. The text
  popup's API and rendering are unchanged.
- `List`: text items wrap at the list's width; `List(width=None)` takes its geometry's width
  and reports `preferred_width()`, `minimum_width()` and `height_for_width()` (and Qt's
  height-for-width).
- Harness: a `popup-content` component compares a popup holding a bulleted list (default,
  shrink-to-fit, `wide`, `very wide`, with a header) with Fomantic 2.9.4, and the `hoverable`
  and click behaviour in tier 4.
