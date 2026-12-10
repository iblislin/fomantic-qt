# Changelog

## Unreleased (0.3.0)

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
