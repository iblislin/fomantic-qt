# API

## `fomantic_qt.configure(em_px: float = 14.0, family: str | None = None, families: Sequence[str] | None = None, variables: Mapping[str, str] | None = None, easing: str | None = None, animations: Mapping[str, str] | None = None) -> None`

Sets the root em size in px (Fomantic's `@emSize`, 14 px by default), the text font family
(`None`: the bundled Lato, registered as the family "FQT Latin"), the theme variables and the timing
of the animations for the whole process:

```python
import fomantic_qt

fomantic_qt.configure(em_px=17.0, family="Noto Sans")   # before any widget exists

# a priority list: the first is the primary face, Qt falls back per glyph in this order
fomantic_qt.configure(families=["FQT Latin", "Noto Sans CJK TC", "Noto Sans TC",
                                "Microsoft JhengHei", "PingFang TC"])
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
  italic). The library loads one text font only, the bundled "FQT Latin", and only when
  the configuration uses it: by default, or by its name in `family` or `families`. It loads the
  font when the first widget asks for a font, not when you import the library. This takes about
  2 ms, one time. For each other family, register it with `QFontDatabase` first, or name an
  installed family.
- `families` is a list or tuple of family names in priority order (the first is the primary
  face). Every widget font is built with `QFont.setFamilies()`, so Qt falls back per glyph in
  that order: a CJK string inside a `Button`, `ButtonGroup` or any other widget gets the
  application's CJK face, not whatever the system picks. `family="X"` is the same as
  `families=["X"]` and behaves as before; passing both raises `ValueError`, and so does an
  empty list (a bare string raises `TypeError`). Sizes, weights and metrics are unchanged.
- **Known difference: the first family has no Bold.** For bold text, Qt then takes the Regular of
  all the later families too, also of a family that has a Bold. The library makes these letters
  bold itself, with their Regular widths. A browser selects the face for each family separately,
  and uses the real Bold. No property of `QFont` changes this (measured with Qt 6.12.1). The
  library does not change the order of the families for bold text: a letter that two families have
  would then have a different design in regular text and in bold text. To get the real Bold, put a
  family with a Bold first, for example `"FQT Latin"`, or register a Bold file for the first family.
- **Not measured: the bold that the library makes, on Windows and macOS.** The library draws the
  bold of a face that has no Bold as Chromium does. This is measured on Linux only. To measure it on
  your computer, run `python tools/measure_synth_bold.py` in a checkout. The exit code is 0 when all
  the checks hold.
- `variables` changes theme variables, as a Fomantic theme does in a `<component>.variables`
  file. The call is `configure(variables={"progress.labelFontWeight": "normal"})`. A name is
  `<component>.<variable>`: the component is the module name (`progress`, `button`, `modal`) and
  the variable is a key of that module's `TOKENS` table. The new value must have the form of the
  default: a weight stays `bold` or `normal`, a length stays a length (`7px`, `0.5em`), a colour
  stays a colour, an easing stays an easing. A duration is in `ms` or in `s`. An unknown component,
  an unknown variable or a value of another form raises `ValueError` (a value that is not a string
  raises `TypeError`). The call applies nothing when one name is wrong.
- `variables` is the whole set in force. A variable that an earlier call set and a later call
  leaves out has Fomantic's value again. The values apply to every widget created after the
  call, and the call must come before the first widget, as for `em_px`. One table can copy a
  variable from another table when the module loads (the text colours in the progress table);
  `variables` does not change the copy.
- `easing` and `animations` change the curve and the duration of the animations. See the next
  section.
- **Pixel comparisons against Fomantic hold only at the defaults.** The acceptance harness
  never calls `configure()`.

## `configure(easing=..., animations=...)`: the curve and the duration of the animations

Without these arguments, each animation has the curve and the duration of Fomantic.

```python
fomantic_qt.configure(
    easing="ease-in-out",                       # the default curve of your application
    animations={"popup": "ease-out",            # all the animations of a component
                "modal.box": "300ms ease",      # one animation: a duration, an easing or both
                "progress.width": "ease"})
```

- **An easing** is `ease`, `ease-in`, `ease-out`, `ease-in-out`, `linear` or
  `cubic-bezier(x1, y1, x2, y2)`. `x1` and `x2` are from 0 to 1, as in CSS.
- **A duration** is in `ms` or in `s`. The minimum is 1 ms.
- **`easing`** changes each animation of the first table. It does not change a duration.
- **`animations`** maps a name to a value. The name is `<component>.<animation>`, or only
  `<component>` for all its animations in the first table.
- An unknown name or a wrong value raises `ValueError`. A value that is not a string raises
  `TypeError`. The call then changes nothing.
- Each argument is the whole set in force, as for `variables`. Call `configure` before the first
  widget. The first animation that a widget prepares also freezes the configuration.

When more than one value applies to an animation, the library uses the first of these:

1. A duration that an argument gives: `Modal(duration=...)`, a `speed` that is not `default`.
2. The animation in `animations`.
3. The component in `animations`.
4. A variable in `variables`, for example `menu.defaultEasing`.
5. `easing`.
6. The value of Fomantic.

**The animations that `easing` changes:**

| Component | Animations |
|---|---|
| `accordion` | `slide`, `fade`, `chevron`, `color`, `background` |
| `button` | `background-color`, `color`, `box-shadow`, `opacity` |
| `card` | `lift`, `header` |
| `checkbox` | `color`, `border`, `toggle` |
| `comment` | `actions` |
| `dimmer` | `fade` |
| `dropdown` | `box-shadow`, `caret`, `clear`, `menu` |
| `feed` | `like` |
| `flyout` | `panel` |
| `form` | `color`, `border-color`, `prompt` |
| `icon` | `opacity` |
| `input` | `border-color`, `box-shadow`, `color`, `icon`, `seam` |
| `item` | `header` |
| `label` | `background` |
| `list` | `color`, `padding-left`, `background-color` |
| `menu` | `background`, `color`, `glide`, `mark` |
| `message` | `opacity`, `color`, `background`, `box-shadow`, `close`, `fade` |
| `modal` | `dimmer`, `box` |
| `nag` | `slide`, `close` |
| `popup` | `scale` |
| `progress` | `width`, `background-color`, `sheen`, `runner` (the block of an indeterminate bar) |
| `rating` | `icon` |
| `reveal` | `content` |
| `search` | `border-color`, `icon`, `results` |
| `shape` | `flip` |
| `sidebar` | `panel` |
| `slider` | `thumb` |
| `step` | `background-color`, `color`, `opacity`, `box-shadow` |
| `table` | `header-background`, `header-color`, `row-background`, `row-color`, `slide`, `fade`, `chevron` |
| `toast` | `in`, `out`, `collapse`, `close` |
| `transition` | `presets`, `fly` |

`table.glow` and `transition.glow` change only when you name them (the next table).

**The animations that change only when you name them:**

| Animation | Reason |
|---|---|
| `button.loading`, `form_ui.loading`, `search.loading`, `loader.turn`, `icon.loading`, `emoji.loading` | A turn without an end. With another curve it stops and starts in each round. |
| `placeholder.shimmer`, `striped_progress.stripes` | An even movement without an end. |
| `transition.drop`, `reveal.move` | The curve is the effect. `drop` goes past its end and comes back. |
| `table.glow`, `transition.glow` | The curve is the effect: the light comes fast and leaves slowly. |

- **A bar that follows a value.** Each new value starts `progress.width` again. With `ease-in-out`, a
  start is slow. Measured with a new value each 25 ms: the bar is 214 ms late, and 67 ms with `ease`.
  With a new value each 100 ms, the difference is 17 ms.
- The time that a toast stays on the screen is not an animation. Use `display_time`.

## `fomantic_qt.frames`: the screen sets the frame rate

```python
from fomantic_qt.frames import FrameAnimation, frame_rate, screen_rate

frame_rate(144)                 # 72.0
screen_rate(widget)             # the same for the screen of the widget

glide = FrameAnimation(widget)  # use it as a QVariantAnimation
glide.setStartValue(0.0)
glide.setEndValue(1.0)
glide.setDuration(200)
glide.valueChanged.connect(widget.move_to)
glide.start()
```

The animation timer of Qt has steps of 16 ms on each screen. This does not fit a screen with 60 Hz or
144 Hz. A `FrameAnimation` uses the rate of the screen of its widget.

- **`frame_rate(refresh_rate)`** divides the refresh rate by a whole number. The result is at most 90
  frames each second: 60 Hz gives 60, 144 Hz gives 72, and 165 Hz gives 82.5. It is 60 when the value is
  `None`, less than 30 or more than 500.
- **`screen_rate(widget)`** gives this rate for the screen that the widget is on now.
- **`FrameAnimation(owner, parent=None)`** is a `QVariantAnimation`. `owner` is a widget, or an object
  below a widget. The animation follows the widget to a different screen. `parent` is the Qt parent, and
  the default is `owner`.
- **A slow computer** leaves frames out. The animation still ends in its time.
- **`set_soft_rate(most)`** gives fewer frames: the rate of the screen divided by a whole number, near
  `most`. Use it only for a soft effect without an edge that moves. The sheen of `Progress` uses it.
- **One timer** moves all the animations with the same rate. It stops when no animation runs.
- **`FrameSequence(owner, parent=None)`** is the same for a `QSequentialAnimationGroup`, for example a
  delay before an animation. In a group of Qt itself, a `FrameAnimation` has the steps of Qt.
- **In a test**, `fomantic_qt.testing.FrameClock` moves a `FrameAnimation` too.

All the animations of this library use it. `python tools/frame_gaps.py` shows how equal the gaps are on
your computer.

## Keep a reference to each window that you show

Python must refer to each top-level widget of this library as long as it is on the screen. Keep it in
an attribute or in a list. This rule applies to all PySide applications.

- A window without a reference goes at once. Before 0.21.0, most components of this library stayed on the
  screen until the garbage collector of Python ran.
- If a reference cycle of your application refers to a window, the window stays until the collector runs.
  The collector can run inside an event handler of a child of that window. Qt then continues with
  deleted objects, and the application can crash.
- You can remove your last reference in a slot of a component in the window. The window lives until Qt
  is through with the event.
- To remove a window, call `close()` and `deleteLater()`. Then remove your reference.

## Hidden pages: the first fade can stop the window

The first fade in a window can stop the window for a moment if the window has many hidden widgets, for
example the pages of a `QStackedWidget` that nobody opened. The library cannot prevent this.

The cause is in Qt. A fade uses a `QGraphicsEffect`, which asks Qt for a picture of the widget. Before Qt
makes this picture, it sends all the resize events that wait in the window. Hidden widgets also have such
events. `QWidget.grab()` and `QWidget.render()` of a visible widget do the same. Each event comes one time
only, so the subsequent fades are fast.

There are two ways to prevent the stop:

- **Make a page when the user opens it.** This is the best way, because hidden widgets then do not exist.
- **Prepare each page before you add it to the window.** The page must not have a parent. Set the margins of
  its layout, because Qt has other default margins for a window than for a page:

```python
page.layout().setContentsMargins(9, 9, 9, 9)
page.grab(QRect(0, 0, 1, 1))    # Qt sends the resize events of this page now
stack.addWidget(page)
```

The work is then in small steps, one for each page. Measured with 6 pages of 100 labels: the first fade sent
606 resize events before, and none after. To call `grab()` on the full window before you show it does not
help.

## Subpixel antialiasing of text

Some computers paint text with subpixel antialiasing: the edges of the letters have colours. Qt does this only
for a painter on a widget. It paints grey text in an image, and also on a widget while the opacity of the
painter is less than 1.

A `Message` keeps subpixel text while it fades, as Chromium does with Fomantic-UI (#117).

These texts are grey while they move. The edges of their letters change when the movement ends:

| Text | When | In Chromium, with Fomantic-UI's page |
|---|---|---|
| `Popup`, `Modal`, the menu of a `Dropdown` | while it appears | grey during and after the movement |
| the popup of a `CalendarField` | while it appears | subpixel during and after |
| the content of an `Accordion` | while it opens | subpixel during and after |
| the prompt of a `FormField` | while it appears | subpixel during and after |

The text of a `Toast` and of a `Nag` is always grey. The position of the text does not change in each case
that we measured (`Message`).

The measurements used Linux, PySide6 6.12.1 and the headless Chromium of the harness.

## Make a subclass of a component

`style_now()` gives the style of a component. A subclass can replace it. It is not a stable interface: a new
version can change the style classes.

**Set the attributes that your `style_now()` needs before you call `super().__init__()`.**

```python
from dataclasses import replace
from fomantic_qt.label import Label

class Tinted(Label):
    def __init__(self, text, tint):
        self.tint = tint                # first
        super().__init__(text)          # this constructor can call style_now()

    def style_now(self):
        style = super().style_now()
        return replace(style, box=replace(style.box, background=self.tint))
```

These constructors call `style_now()`, because the size and the first colours come from it: `Checkbox`,
`Emoji`, `Flag`, `FormField`, `InlineFormField`, `Icon`, `Input`, `Label`, `NumberInput`, `Progress`,
`Statistic`, `CenteredProgress`, `FilePathField` and `StripedProgress`. With the other order, the result is an
`AttributeError`. The same is true for each other method of a component that a subclass replaces.

## `width=None`: a widget that follows its layout

`Progress`, `Message`, `Table`, `Header`, `Slider`, `FormField`, `Segment` and `Accordion` take
`width=None` to mean "the width the layout gives": the horizontal size policy is `Expanding`,
the widget lays itself out again on every resize, and `sizeHint().width()` is Fomantic's
shrink-to-fit width for the content (its max-content). `minimumSizeHint()` is the same, except
for the widgets whose text wraps (`Message`, `Header`, `FormField`, `Table`, below). A number keeps the fixed border-box width, as before (the acceptance
harness passes numbers); a table's height is set from its layout at each width.

`Message(width=None)` wraps its text to the width the layout gives, as a CSS block does:

- `sizeHint().width()` is the max-content width (header, paragraph and items each on one line,
  plus the padding and the icon); `minimumSizeHint().width()` is the min-content width (the
  widest unbreakable word, a CJK character or a run kinsoku keeps together, plus the padding
  and the icon; a list item also its 1em indent; the close icon is absolutely positioned and
  adds nothing). A layout can make the message as narrow as that and no narrower.
- `hasHeightForWidth()` is true and `heightForWidth(w)` is the height of the wrapped text at
  `w`, so a layout makes the message taller as it makes it narrower. The vertical size policy
  stays `Preferred` (a `Fixed` one would cap the height at one line), so a layout with nothing
  else to stretch may give the widget more height than its box: the box is painted at its
  content height at the top, and the rest of the widget is transparent.
- A `compact` message is an inline-block: as wide as its max-content when the layout gives it
  that, narrower (down to its min-content) when it does not. A compact message with a fixed
  `width=` ignores it, as before.
- A number keeps the fixed box and size policy it always had; `hasHeightForWidth()` is false.

`Header`, `FormField` and `Table` wrap their text too, at the width the layout gives and at a
fixed `width=` alike. `sizeHint().width()` is the one-line width; a text that fits is laid out as
it is, its white space included.

- `Header`: the minimum is the widest word. Beside an icon the icon cell keeps its width and the
  text and the sub header wrap in what is left. `heightForWidth(w)` is the wrapped height.
- `FormField`: the label wraps and the input moves down; the `*` of a required field goes to a
  line of its own when it does not fit after the last word. The minimum is the input's own width
  (a control's size hint) or the widest word of the label, whichever is wider: a layout does not
  squeeze the input, which a browser would do. `heightForWidth(w)` is the height at `w`. An error
  prompt wraps too. The field becomes taller, not wider, and `prompt_lines()` returns the lines. A
  word of the prompt that is wider than the field breaks. In a browser it would leave the field.
- `Table`: the columns are those of a browser's automatic table layout. Each column has a
  min-content width (its widest word) and a max-content width (its text on one line). Where there
  is room for neither all the texts nor only the words, every column gets the same part of the
  way between the two, so a column of long texts gives way and one of short words hardly does.
  A `Span` wider than its columns widens them, at both ends. The minimum is the sum of the
  min-contents; a fixed `width=` below it makes the table that wide (it used to raise a
  `ValueError`). A widget in a cell keeps its size hint. The table sets its own height at each
  width (`setFixedHeight`), so a layout never stretches it. A width of a column's own (px or
  percent), `fixed` and `collapsing` tables are not ported.
- A `Button` keeps its label on one line and is never narrower than it.

## `icon.register`: your own SVG icons

```python
from pathlib import Path
import fomantic_qt.icon as icon

icon.register("camera", regular=Path("camera.svg"), thin=Path("camera-thin.svg"))  # thin optional
Button("Take a photo", icon="camera")          # and every other component that takes an icon name
```

`fomantic_qt.icon.register(name, regular, thin=None)` makes `name` an icon name that every
component taking one accepts: `Icon`, `Button` (its icon-only, inline and labeled forms),
`Header`, `Input` (`icon` and `label_icon`), `List` and `Menu` items, `Message`, `Statistic`
values, `Steps`, `Feed` events and a `Breadcrumb` icon `Divider`.

- **Weight, as for the built-in icons.** The thin file is used from 24 CSS px and the
  regular one below, at every scale of the screen; without a thin file the regular one is used at
  every size. `icon.render(name, size, colour, device_pixel_ratio)` applies the rule, and
  `icon.svg_path(name, weight)` answers with the file.
- **Sharp at each scale of the screen.** `icon.draw(painter, position, name, size, colour)` paints
  the icon with the pixels of the painter's device. The components use it. Use it also in a
  `paintEvent` of your own: `render()` alone does not know the scale.
- **Tinted with the component's colour.** The SVG is rendered as a mask and tinted, as the
  built-in glyphs are, so only its *shape* counts: a `currentColor`, black or green fill all
  give the same glyph, and a background rectangle would give a solid square. Draw it as a glyph
  on a transparent ground, like Phosphor's.
- **`str` or `Path`; the content is remembered.** The files are read at registration and their
  content kept, so a later change of the working directory (a relative path), or of the files,
  does not matter.
- **Refused with a `ValueError`**: a built-in name (`icon.PHOSPHOR`, which is never modified), an
  empty or non-string name, a file that does not exist or is not a file, a file Qt's SVG renderer
  cannot load or that has no size (no `viewBox`, nor `width` and `height`), and a name already
  registered with other files. Registering a name again with the same files (the same resolved
  paths) does nothing. `icon.registered()` lists the names, in order.
- **An unknown name raises where it always did** (the component's constructor), now with a hint:
  `no Phosphor glyph mapped for icon 'x'; to use your own SVG, call
  fomantic_qt.icon.register('x', regular=<path to an SVG>)`.
- **Nothing is registered by the library**, at import or later; registration is process-wide.
  Register before building the widgets that use the name (a name must be registered when a
  component is constructed). There is no public unregister call.
- **Layout metrics.** The built-in glyphs carry the measured advance of Font Awesome's glyph
  (`icon.ADVANCE_EM`, and `message.ICON_ADVANCE_EM` for the one icon a message may hold), which
  a registered glyph has no counterpart for. Where a layout needs a glyph's advance (a `List`
  item's, a `Statistic` value's, a `Steps` step's and a `Header`'s icon cell, a `Message`'s icon
  and an `Input` label's icon) a registered icon is `icon.REGISTERED_ADVANCE_EM` = **1.0 em**
  wide, the width of a glyph drawn in a square em box, which is how icon sets draw theirs.
  `icon.advance_em(name)` answers for either kind. Everything else (`Button`, `Menu`,
  `Breadcrumb`, `Feed`, `Icon`) uses the icon element's own `1.18em` box, as before.
- A `Message` accepts a registered icon; of the built-in names it still accepts `inbox` only
  (the one whose advance was measured).
- `Rating` is not covered: its glyphs are Phosphor's *fill* weight (`star`, `heart`), which a
  registered icon, having a regular and a thin weight, cannot stand in for.

## `Message`: change the text, header and items in place

```python
msg = Message(text="Recording...", kind="info", width=None)
layout.addWidget(msg)
msg.set_text("Transcribing...")          # same widget, laid out again; no flicker
msg.set_header("Status")                 # "" removes the header
msg.set_items(("Model: small", "Language: en"))      # () removes the list
msg.text(), msg.header(), msg.items()    # read back: str, str, tuple[str, ...]
```

- `set_text(text)`, `set_header(header)` and `set_items(items)` replace one part of the content;
  `text()`, `header()` and `items()` read them back (`""`, `""` and `()` when a part is absent;
  `items()` is a tuple whatever sequence was given). A bare string is not a sequence of items
  (`TypeError`). `Message(header, text, items, ...)` is unchanged.
- The message is laid out again **in place**: no child or wrapper widget is created or
  destroyed, so a layout, a focus and a fade are left as they are. The result is what a
  `Message` constructed with the new content would be: the same layout, size hints and pixels.
- A fixed-width message changes its height and keeps its width. A `width=None` message lays out
  at the width it has and tells its layout its size hints changed (`updateGeometry()`), so the
  layout (and a window sized by it) follows: a longer text makes the message taller, a shorter
  one gives the room back. A `width=None` message that no layout manages is resized to its new
  `sizeHint()`, as the constructor sizes it.
- A fade out, a fade in or a colour transition in progress (`dismiss()`, `set_kind()`) is not
  interrupted; a dismissed or hidden message stays hidden (the new content shows when it is
  shown again); keyboard focus is not touched. Setting the value the message already has does
  nothing.
- Accessibility: the accessible name is the header, the paragraph and the items in reading
  order, separated by a full stop (`"Saved. Your changes were saved."`), and follows every
  change; `QWidget.setAccessibleName` sends the `NameChanged` event, as `Popup` relies on. A
  name the application set with `setAccessibleName()` is not replaced.

## `Message`: a content widget, rich text and selectable text

```python
from fomantic_qt.message import Message

msg = Message("Update ready", "Read the <a href='https://example.org/notes'>release notes</a>.",
              kind="info", width=None, text_format="rich", content=row_of_buttons)
msg.linkActivated.connect(show_page)      # only with open_links=False
```

`Message(header, text, items, icon, closable, kind, size, compact, width, parent, *, content=None,
text_format="plain", selectable=False, open_links=True, focusable_close=False, close_name="Close")`.
The first four keyword arguments have the names and the meaning that they have in `Modal`. The default
of each argument is the behaviour of Fomantic's message.

- **A content widget.** `content=` or `set_content(widget)` puts a widget inside the box, under
  the text. `set_content(None)` removes it. `content()` returns it. The message does not delete a
  widget that it removes. The widget has the width of the text. Its height is `heightForWidth()`
  where it has one, else `sizeHint()`. The widget follows the gap of a following paragraph
  (0.75 em), or the gap of a text after a header (0.25 em) when the widget comes after a header
  with no text.
- **A hidden widget has no place.** The message lays itself out again when the widget is shown or
  hidden, or when its layout changes. A widget that the caller hid before `set_content` stays
  hidden. A widget with no layout of its own calls `updateGeometry()` after a change of its size.
- **The width counts the widget.** The minimum width of a `width=None` message is at least the
  minimum width of the widget, and the natural width is at least the size hint of the widget.
- **Rich text.** `text_format="rich"` draws the text with a `QLabel`. The text can have links and
  bold (the HTML subset of Qt). A link has the colour of Fomantic's links, `#4183c4`
  (`EXTRA_TOKENS["linkColor"]`). By default a click on a link opens it in the browser
  (`open_links=True`). With `open_links=False` the message emits `linkActivated(str)` and opens
  nothing. The widths of the message come from the words that the user reads, not from the tags.
  The label breaks a word that is wider than its line (a file path), so the minimum width of the
  message is not the width of that word.
- **Selectable text.** `selectable=True` lets the user select the text with the mouse and copy
  it, for example an error message. It also draws the text with a `QLabel`. A plain text keeps its
  newlines in this form.
- **The label has the line height of the painted text.** A line of a rich or selectable text is
  as tall as a line of a painted text. The height of a one-line text is the same in both forms.
- **`set_text`, `set_header` and `set_items`** work on a message that shows, with every option.
  `set_kind` changes the colour of the label at once, without the transition of 0.1 s.
- **The close icon with the keyboard.** With `closable=True, focusable_close=True`, Tab goes to the
  close icon. Enter and Space do the same as a click on it, but nothing while the message fades. A ring of 1 px (`#96c8da`) marks the icon
  that has the focus. After the message has gone, the focus is on the next tab stop outside it. A
  screen reader finds a button with the name `close_name`. `set_close_name(name)` changes the name,
  for example for a translation. `focusable_close=True` without `closable=True` is a `ValueError`.
  Fomantic's close icon takes no focus, so the default is `False` (deviation
  `message-focusable-close` in `deviations.yaml`).
- **`closeClicked`** comes at the moment when the user closes the message with the icon, by mouse or by
  keyboard. `closed` comes after the fade of 300 ms. Save in `closeClicked` that the user read the
  message: the program can end before the fade does. A mouse click during the fade does not emit it:
  the message comes back after the fade, as in Fomantic.
- **Limits.** The label and the content widget are children of the message. They do not fade
  with the message after `dismiss()`. They disappear when the fade ends. A click on the label or
  on the widget does not emit `clicked`. A click on the box emits it, as before.
- `content_widths(...)` has the new keyword arguments `text_widths` and `widget_widths`.
  `layout(...)` has the new keyword arguments `text_widths`, `text_height`, `widget_widths` and
  `widget_height`. The block of the content widget is named `"widget"` in `Layout.blocks` and in
  `part_rects()`.

## `Loader`: a text of several lines, and `set_text`

```python
loader = Loader(window, "Reloading the engine\n4 s", context="inverted-dimmer")
loader.set_text("Reloading the engine\n5 s\nlast time 6 s")     # the ring keeps turning
```

- **Several lines.** A newline in the text starts a new line. Each line is centred under the ring.
  The width of the loader is the width of the widest line, or the size of the ring if that is
  larger. The text does not wrap. A text of one line is as it was.
- **`set_text(text)`** changes the text in place. The rotation does not restart. The loader lays
  itself out again and updates its size hint. `""` removes the text. The same text does nothing.
- A loader that centres itself in its parent stays centred. Its ring moves when the number of
  lines changes, because the ring and the text are one box. Place an `inline` loader yourself if
  the ring must not move.
- `layout(size, text, line_height)` counts the lines. `Layout` has the new field `lines`, and
  `text_width` is the width of the widest line.

## `Popup`: a tip or an interactive popup holding text or any widget

```python
from fomantic_qt.list import List
from fomantic_qt.popup import Popup

Popup(button, "Saves the file", header="Save")                 # a text tip
tip = Popup(button, header="Recording mode", width="wide", hoverable=True,
            widget=List(["Continuous", "Push to talk"], "bulleted", width=None),
            accessible_text="Continuous or push to talk")
menu = Popup(button, widget=my_form, on="click", position="bottom left")
```

`Popup(target, text="", header="", position="top center", size="medium", inverted=False,
parent=None, hover=True, *, widget=None, width="default", on="hover", hoverable=False,
top_level=False, accessible_text=None, overflow_wrap="normal")`; `set_widget(w)` / `widget()`
swap the content, `show_popup()` / `hide_popup()` / `toggle()` drive it from code.

- Content: the text, or `widget` (a widget popup still takes a `header`). The widget gets
  its max-content width (`preferred_width()` if it defines one, else `sizeHint()`), capped by
  `width`'s max width (`default` 250 px, `wide` 350 px, `very wide` 550 px, `flowing` none;
  the wide ones are 250 px in a window of 767.98 px or less, as in popup.css), never below its
  min-content width (`minimum_width()` / `minimumSizeHint()`), and the height it has at that
  width (`height_for_width()` / `heightForWidth()`). The popup re-lays itself out when the
  widget calls `updateGeometry()`. `List(width=None)` wraps its items to fit.
- `on="hover"` (default): shown 50 ms after the pointer enters the target, hidden 70 ms after
  it leaves; it never takes focus. `hoverable=True` keeps it open while the pointer is over the
  popup.
- `on="click"`: a click on the target toggles it at once; it takes focus; Esc (focus returns
  to the target) or a click outside closes it.
- `top_level=True`: a window of its own (`Qt.ToolTip` / `Qt.Popup`) that may extend past the
  target's window. The default child widget stays inside the target's window but is placed
  exactly on every platform; on Wayland a top-level popup is positioned by the compositor
  relative to its parent window, which may move it to keep it on screen. The popup accepts each
  close event and hides immediately, so it never prevents `QApplication.quit()`. `hide_popup()`
  uses the fade-out.
- Accessibility: the popup's accessible name is the header (else a text tip's text), its
  description `accessible_text` (else a text popup's text under a header).
- `overflow_wrap`: a word wider than the popup (a long file path) is, by default, **not
  broken**: it stays whole on its own line and is painted past the content box, which is what a
  browser does without `overflow-wrap` (Fomantic sets none on `.ui.popup`), so the default
  keeps that. `overflow_wrap="anywhere"` opts in to CSS `overflow-wrap: anywhere` for the text
  and the header: a word that does not fit a line is broken so that no line is wider than the
  popup, after a `/`, `\`, `-`, `_` or `.` when the line has one and otherwise between
  graphemes (never inside a combining sequence or an emoji). Words that fit and CJK text wrap
  as before. The same option is `overflow_wrap=` on `fomantic_qt._textflow.wrap` and
  `min_content` (private module; `"normal"` | `"anywhere"`, anything else is a `ValueError`).

### A subclass that places its popup

These methods are the interface for a subclass of `Popup`. Do not use the private names (`_target`,
`_boundary`, `_find_position` and others) for this purpose. A new version can change them.

| Method | Result | Override |
|---|---|---|
| `target()` | The widget that the popup belongs to | no |
| `target_rect()` | The rectangle that the popup points at | yes |
| `boundary()` | The area in which the popup must stay | yes |
| `measure(position)` | `(style, width, height)` of the popup at `position`. The popup does not change | no |
| `find_place()` | `(position, box)` for the next placement. `None`: there is no room | yes |

All the rectangles use the coordinates of `target_rect()`: the parent of the popup, or the screen for a
popup with `top_level=True`. `box` is the border box, without the shadow and the arrow.

`show_popup()` and `relayout_popup()` call `find_place()`. If the result is `None`, `show_popup()` returns
`False`, and a visible popup stays at its place. An override must not raise an exception, because Qt can
call `relayout_popup()`.

This subclass keeps the popup in the available area of the screen:

```python
class OnScreen(Popup):
    def boundary(self):
        screen, parent = self.target().screen().availableGeometry(), self.parentWidget()
        visible = QRectF(parent.mapFromGlobal(screen.topLeft()), screen.size())
        return super().boundary().intersected(visible)
```

## `Toast`: stacked toasts, multi-line messages, actions and a width

```python
from fomantic_qt.toast import Toast, ToastAction

area = Toast(width=428, height=330, position="top right", parent=window)   # the container's area
area.show_toast("Your changes were saved.", "Saved", "success")
tid = area.show_toast(
    "The transcription failed.\nCheck the microphone, then try again.",   # two lines
    "Failed", "error", close_icon=True, display_time=0,                  # until dismissed
    actions=[ToastAction("Details", open_diagnostics),                   # closes the toast after
             ToastAction("Retry", retry, variant="primary")],            # returns None / True
    width=450)
area.close_toast(tid)            # one toast; area.close_toast() closes every open toast
```

`Toast(width=428.0, height=130.0, position="top right", parent=None, *, toast_width=None)` is
the area a Fomantic toast container occupies (`position`: `"top right"` or `"bottom right"`);
`toast_width` is the width of every toast of the container (default 350 px, Fomantic's
`.compact`). `show_toast(message, title="", cls="neutral", close_icon=False, display_time=None,
*, actions=(), width=None) -> int` is `$('body').toast({...})`; `cls` is `info`, `success`,
`warning`, `error` or `neutral`, `display_time` is in ms (`None`: 3000, `0`: until dismissed).

- **Stacking.** Every call adds a toast; it does not replace the one on screen (it used to,
  and returned `None`). Toasts are in the order they were shown, 7 px apart, each with
  its own timer: hovering a toast pauses its timer only, and a toast closes (and collapses, the
  500 ms that moves the ones after it up) on its own. At the bottom the container hangs from the
  bottom edge, so its first toast moves up as more are added. Toasts that do not fit in the area
  are clipped by it: make it as tall as the stack you expect.
- **Multi-line text.** The message and the title wrap at the toast's width, and at every `\n`.
  An empty message is no line. A close icon sits over the text, as in Fomantic.
- **`actions`.** `ToastAction(text, click=None, variant="default")` is a button in the `.actions`
  band under the message (`variant`: `default`, `primary` or `basic`; others raise
  `ValueError`). A click calls `click()`; the toast closes afterwards unless it returned
  `False`. A toast with actions is not closed by a click on its text, like one with a close
  icon. `actionTriggered(toast_id, index)` is emitted for every click. The buttons are not
  keyboard focusable (as the close icon is not).
- **Width.** `width` (px, at least 30) overrides `toast_width` for one toast; boxes are right
  aligned, so toasts of different widths share a right edge. Nothing clips a width wider than
  the area.
- `close_toast(toast_id=None)`; `phase(toast_id=None)` (`in`, `shown`, `out`, `collapse`, or
  `gone` once removed; no id: the newest toast's); `is_open(toast_id=None)`; `boxes()` is how
  many toasts are in the container.
- **Transparency.** A toast is painted by the widget itself inside its area (the shadow
  included, 18 px outside the box), so the area must be transparent to show the shadow over
  what is behind it. As a child of an ordinary window that always works, with or without a
  compositor. As a top-level frameless window (`WA_TranslucentBackground`) it needs a
  compositing window manager on X11: without one (checked under Xvfb) the transparent part of
  the window is painted black, and masking the window to the box (`setMask`) leaves a hard
  rectangle with no shadow. The library does not detect that; keep the toast area inside the
  window it belongs to, or accept the missing shadow there.

## `Table`: column spans

```python
from fomantic_qt.table import RowSpec, Span, Table

t = Table(("Name", "Status", "Owner"), (
    RowSpec((Span("Latest", 3, bold=True),)),          # a full-width group row
    RowSpec(("John", "Pending", "Ann")),
    RowSpec(("Jamie", Span("Approved by the committee", 2))),
), celled=True)
t.set_text(0, 2, "Newest")          # any column a span covers addresses it
t.cell(1, 0)                        # "John"; t.cell(0, 1) is the span's text, "Latest"
```

`Span(content, columns, bold=False)` is an HTML `colspan` (`content` is a string or a widget,
`columns` at least 2, `bold` draws and measures the text at weight 700). The cells of a body row
(strings, widgets or spans) must cover exactly the headers: a row with a span is never padded,
and a wrong count is a `ValueError`. A span wider than its columns widens them in proportion to
their max-content; a narrower one changes nothing. Its padding and borders are those of its first
column on the left and its last column on the right. Row spans and Fomantic's `structured` class
(its `border-collapse` model) are not ported.

## `Table(definition=True)`: the first column names the row

```python
from fomantic_qt.table import RowSpec, Table

t = Table(("", "Value", "Unit"), (
    ("Memory", "1.2", "GB"),
    RowSpec(("not a name", "3", "files"), ignored=True),
    RowSpec(("Size", "874", "MB"), definition=(2,)),
), definition=True, compact=True, celled=True, striped=True, selectable=True)
t.set_text(0, 1, "1.3")
```

This is `.ui.definition.table` of Fomantic. The other forms of `Table` work with it.

- **First cell of a row:** its text is bold. It has a tint over the background of the row, so a stripe,
  a row state or the hover stays visible. Its text colour is always the same: no row state changes it.
- **Second cell:** it has a left border, also in a table that is not `celled`.
- **First title:** it has the colour of the page, a normal weight and a grey text. It hides the border
  of the table at that corner. An empty first title shows no tooltip.
- **`full_width_head=True`** is `thead.full-width`: the first title looks like the other titles. With
  `head=False` it is a `ValueError`.
- **`RowSpec(..., ignored=True)`** is `td.ignored` on the first cell: the cell has no highlight.
- **`RowSpec(..., definition=(2,))`** is `td.definition` on the cells in these columns. A column that
  does not exist is an `IndexError`.
- **Widget cells:** the tint shows behind a transparent widget. The widget keeps its own font: make the
  text of a label bold yourself.
- **A page with a different colour:** set the variables `table.definitionPageBackground` and
  `table.definitionHeaderBackground` with `configure(variables=...)`. The default is white, as in Fomantic.
- A browser paints a white edge of about 3 px outside the table at that corner. The library does not: a
  widget cannot paint outside its box.

**`Table(headers, rows, head=False)`** is a table without a `thead`, with or without `definition`. The
headers then only give the number of columns.

## `Table`: collapsible rows, column widths and hidden rows

```python
from fomantic_qt.table import RowSpec, Span, Table

t = Table(("Model", "Size", "State"), (
    RowSpec((Span("Newest", 3, bold=True),)),
    RowSpec(("r6 q8_0", "874 MB", "In use")),
    RowSpec((Span("Older", 3, bold=True),), collapsible=True,
            summary="4 models, 1 downloaded"),
    RowSpec(("r4 q8_0", "800 MB", "Downloaded")),
), compact=True, width=None, collapsing=(0, 1))
t.open_group(2, animate=False)      # open at once, with no slide
t.set_summary(2, "4 models, 2 downloaded")
```

**Collapsible row.** A collapsible row is a group title row that opens and closes the rows
under it. These rows are its group. Fomantic has no such row. The behaviour is the accordion's.

- The row is one `Span` over every column. Any other collapsible row is a `ValueError`.
- The group is the rows under the collapsible row, up to the next group title row or the end.
  A group title row is a row with one span over every column.
- The group stays in the same table. It has the same columns and the same column widths.
- A closed row still counts for the column widths, so the columns do not move when a group opens.
  This is the CSS `visibility: collapse` behaviour.
- The row starts closed. `RowSpec(..., expanded=True)` starts it open.
- The text starts after the accordion's chevron. The chevron turns 90 degrees while the group is
  open.
- `summary` is a muted text after the title. It is the accordion's summary. `set_summary(row, text)`
  changes it, and `summary(row)` reads it.
- A click on the row toggles the group and emits `groupClicked(row)`.
- The table takes the keyboard focus once for each collapsible row (Tab, Shift+Tab). Enter and
  Space toggle the focused row. A ring marks it.
- `open_group(row, animate=True)`, `close_group(row, animate=True)` and `toggle_group(row)` change
  the state from code. `group_phase(row)` gives `"closed"`, `"opening"`, `"open"` or `"closing"`.
- The slide is the accordion's: 350 ms, `easeOutQuad`. The rows of the group fade over the same
  350 ms. The rows above the group do not move. The rows below the group move with it.
- `sizeHint()` and the height follow each frame of the slide, so a parent layout moves too.
- The widgets of a closed group are hidden. They take no focus.
- `group_animation(row)` gives the slide animation. Use it to step a frame in a test.

**Column widths.**

- `Table(..., collapsing=(0, 1))` is Fomantic's `collapsing` on these columns. A collapsing column
  is as wide as its longest text on one line, the header included. Its text does not wrap.
- `set_column_width(column, px)` gives a column a width in px. The column is at least that wide.
  Use it to align a column in two tables. `None` removes the width.
- A column with a width (collapsing, or in px) gets no part of the excess width. The other columns
  get it.
- `Table(..., overflow_wrap="anywhere")` is CSS `overflow-wrap: anywhere` on the cells. A long word,
  for example a file path, can break. The break is after a path separator when possible. Then the
  word does not make the table wider than its layout.

**Block cell.** `Block(widget)` is a widget cell that is a block, as CSS `display: block` in a
`td`. A plain widget cell keeps its size hint.

- A block fills the width of its cell.
- Its min-content width is the widget's `minimumSizeHint()` width. Its max-content width is its
  `sizeHint()` width.
- Its height is its `heightForWidth()` at the width it gets. A wrapping label in it wraps with the
  column.

**A widget cell that changes its size.** Call the widget's `updateGeometry()` when its size hint
changes. The widgets of Qt and of this library do this. The table then makes a new layout.

- Many changes in one turn of the event loop make one layout.
- A call without a new size makes no layout.
- The table sees a change in a hidden table, or in a closed group, when it is shown again.
- A hidden widget cell is CSS `display: none`. The cell stays, but it is empty. It keeps its
  paddings, and the column can become narrower.
- To keep the place of a hidden widget cell, use `QSizePolicy.setRetainSizeWhenHidden(True)`. This
  is CSS `visibility: hidden`.
- A cell can have a size hint that depends on its own width. For one change, the table makes two
  layouts at most for such a cell.

**Hidden row.** `set_row_hidden(row, True)` is CSS `display: none` on the row. The row has no
height and no part in the column widths. The table keeps its cells and hides its widgets.

**Cells under the pointer.** `cell_at(pos)` gives `(row, column)` of the cell at a point, or
`(-1, -1)`. `cell_rect(row, column)` gives the shown rect of a cell. Use them for a tooltip on one
cell.

## `glow`: a light behind a widget or a row

`glow` is the transition of Fomantic-UI: the background lights up once and fades. It takes 2000 ms.
The light is full at 30 % of the time (`#fff6cd`).

```python
from fomantic_qt.transition import Transition

Transition(label).animate("glow")   # a widget
table.glow_row(3)                   # one body row of a Table
table.glow_row(3, animate=False)    # no motion: no light, and a light that runs ends
```

- The glow begins and ends with the background that is there: a stripe, a row state, the hover or
  the colour of your window. Fomantic-UI sets `#fcfcfd` at the start and the end. On a different
  background that shows a step.
- On a dark background the light has 20 % of its strength.
- A second glow on the same widget or row starts again. It does not wait in the queue.
- `glow` has no direction. `"glow in"` raises `ValueError`. It does not show or hide the widget.
- On a widget, the light is behind what the widget paints. A widget that paints its full area hides
  the light. `Transition.light()` gives the strength now, from 0 to 1.
- On a table, `glow_animation(row)` gives the animation, and `row_glow(row)` the strength now. A row
  keeps its glow when `set_rows` gives the same cells at the same place. A different row there ends it.
- The library does not read a setting of the system for less motion. Your application decides: it
  calls `glow_row(row, animate=False)`, or it does not call `animate("glow")`.

## `Table`: column titles and new columns

```python
t.set_header_tooltip(1, "The size of the file")
t.set_headers(("Model", "Size"), rows=[("r6 q8_0", "874 MB"), ("r6 f16", "1.6 GB")])
```

**The tooltip of a column title.** `set_header_tooltip(column, text)` sets it. An empty text removes
it. `header_tooltip(column)` returns it.

- The text is plain text. The table shows HTML tags as text.
- The tooltip stays when `set_rows` changes the rows.
- Over a title without a tooltip, Qt shows the tooltip of the table, if there is one.
- `header_rect(column)` gives the rect of a title. `header_at(pos)` gives the column of the title at a
  point, or -1. Use them to show a tooltip of your own.
- The constructor makes the first layout. `header_rect` and `cell_rect` thus give the real rect before
  the table is shown.

**New columns.** `set_headers(titles, collapsing=None, *, rows=None, indents=None)` changes the columns.

- Give the new rows in the same call. The table then makes one layout.
- Without `rows`, the table keeps its rows. Each row must cover the new columns. If a row does not, the
  call raises a `ValueError`. `rows=()` removes all rows.
- A widget cell that is also in the new rows stays, and it keeps the keyboard focus. The table deletes
  the other widgets of the old rows.
- The rects are correct when the call returns. Do not ask for them in a slot that runs during the call,
  for example a slot of `QApplication.focusChanged`: the table can have the new titles and the old layout there.
- The new rows give the row states, for example `active`.
- `collapsing=None` keeps the collapsing columns that still exist. The width of `set_column_width` stays
  with its column number.
- The tooltip of a title stays only when the column number and the title are the same. After a change of
  the language, the application sets the tooltips of the titles again.
- An error changes nothing in the table.
- A call with no change makes no layout and no repaint.

**A column for wide windows only.** Do these steps when the width of the window changes:

1. Compare the available width with the natural width of the table with all its columns. Keep this
   value from the time when all the columns were in the table.
2. Call `set_headers` only when the number of columns changes.

Do not compare with `natural_width()` of the table with fewer columns. The column then appears and
disappears again and again.

**Keyboard and screen reader.** A column title takes no focus. A screen reader does not get the titles,
the text cells or the tooltips. Give the same text to a widget in the column, or to the accessible
description of the table.

**A column that does not exist.** `set_column_width`, `column_width`, `set_collapsing`,
`set_header_tooltip`, `header_tooltip`, `header_rect` and the `collapsing` arguments raise an
`IndexError`. A negative number is also an error. The table does not change.

## `FormField`: the disabled look

`field.setEnabled(False)` is `.ui.form .disabled.field`. Chromium on Fomantic-UI 2.9.4 shows:

- The field is at opacity 0.45 as one group, with `pointer-events: none`. The label is at 0.45
  again, so the label, its `*` mark and a badge inside it end at 0.2025 (a label of
  `rgb(159, 58, 56)` shows as `rgb(235, 215, 215)` on white).
- The input is at 0.45 only: `.field.disabled :disabled { opacity: 1 }` stops a disabled input
  from being faded by its own rule as well. The prompt is at 0.45.
- The own input (`control=None`) is the field's: its box and its text, and its placeholder, are
  at 0.45. The editor's text keeps its colour at that opacity.
- **A wrapped `control` keeps its own disabled look** (an `Input`'s 0.45): the field does not fade
  it a second time. A control without a disabled look is just disabled.
- **Label widgets** are at the label's two fades, 0.45 x 0.45. A `Button`, `Checkbox`, `Dropdown`
  or `Input` fades itself when it is disabled, and gets the rest of the opacity from the field. A
  widget that has no disabled look gets the whole 0.2025. This is a graphics effect: a widget that
  has its own graphics effect loses it while the field is disabled, and gets nothing back.
- `setEnabled(True)` puts everything back.

## `FormField`: widgets in the label row

```python
field = FormField("Name", required=True)
field.add_label_widget(Label("Needs restart", basic=True), "after")      # a badge after the text
field.add_label_widget(Checkbox("No limit", "toggle"), "end")            # at the right end
```

`add_label_widget(widget, where="after")` makes `widget` a child of the field and puts it in the
label row. `remove_label_widget(widget)` takes it out (hidden, no parent, not deleted).
`label_widgets()` lists them. The values below were read in headless Chromium on Fomantic-UI 2.9.4
(a 368 px wide field, a basic label after the text "Name").

- **`where="after"`** follows the text, one space of the label's font after it (38 px from the
  left for "Name"). Several `"after"` widgets keep their order, one space apart. When the text
  wraps, they stay on its last line if they fit there, and else they take a row of their own at
  `x = 0`, as inline blocks do.
- **`where="end"`** is a float at the right end: at the top of the first row, with its box's right
  edge at the field's right edge (Chromium: a toggle at y 0, the row stays 20 px, the input at
  y 24). Several `"end"` widgets keep their order, one space apart. The text wraps in the width
  that they leave. An end widget is not in the row's height, so it does not move the text. When it
  is taller than the row and the 4 px gap, the row grows so that it stops short of the input.
- **The row** is as tall as the text line (20 px) or the tallest `"after"` widget. Each of those
  items is aligned on its baseline. A widget gives its baseline with a `baseline()` method (the distance from the top
  of its box to its text's baseline). `Label` and `Checkbox` have one. A widget without it is
  centred on the middle of the text's line. The basic label above makes the row 26 px high and the
  text 2 px lower than in a field without it, and the input starts at `y = 30`, as in Chromium.
- **A widget's box** is its `box_rect()` when it has one (the widget may be larger than its box by
  an ink margin, like a toggle), else the whole widget. Alignment and the row's height use the box.
- **`label_rect()`** stays the text: the rectangle of its lines, at the height of the first line's
  box. `label_lines()` is the text only.
- **The `required` mark** follows the last inline content, the `"after"` widgets (`label::after`),
  and goes to a line of its own when nothing fits after them.
- **`label=None`** with label widgets is a row of widgets only. The label's gap stays under it.
- `natural_width()` counts the text, the widgets and the mark on one line. The minimum width is the
  widest of the widest word beside the `"end"` widgets and the widest widget.
- `InlineFormField` (the inline fields of `Form`) has no label row for widgets.

## `FormField`: a control that paints outside its box

A toggle paints its knob outside its CSS box, and a dropdown paints a shadow there. A browser shows
this ink. A Qt widget cannot paint outside its rectangle, so such a widget is larger than its box by
an ink margin. `FormField` uses the box for its layout:

- The field puts the box of the control where the input of a different field is. Their left edges line
  up. This is also true for the widgets in the label row.
- In a layout, the size hint of the field is the size of its box. The ink margin makes no row taller.
- In a layout, the field is larger than the place that the layout gives it, by the ink margin. The ink
  hangs over the space around the field. `box_rect()` is the box of the field, and `margins` is the
  ink margin.
- Without a layout, the size hint contains the ink margin. Give the field that size.
- **Keep space around the field.** A parent cuts the ink when its contents margins are smaller than
  the ink margin. A toggle needs 1 px at the top and 3 px at the left and at the bottom.
- `label_rect()`, `input_rect()` and `prompt_rect()` are in widget coordinates. Subtract
  `box_rect().topLeft()` to get the position in the box.

These components have an ink margin that the field uses: `Checkbox(variant="toggle")`, `Dropdown`,
`Slider`, `Accordion`, `Menu`, `Tab` and `FormField`. The field puts a different component, for
example a `Segment`, in its place as a whole. The shadow room of a segment is 18 px, and it would
hang over the next field.

To give your own control an ink margin, add the method `ink_margins()`. It returns
`(top, right, bottom, left)` in whole px. For example, a container with a toggle at its left edge
returns `toggle.ink_margins()`.

## `FormField`: a control whose height depends on its width

A control that wraps its content (a row of buttons that goes under the input when the row is
narrow) has `hasHeightForWidth()` and a `heightForWidth(width)`. `FormField(control=...)` uses
them:

- The control's box is as tall as `control.heightForWidth(w)`, where `w` is the width it gets: the
  field's width when the control stretches, else its size hint's width held to the field's. A
  negative answer means "no opinion", and the size hint's height is used. `input_rect()`, the
  control's geometry, the prompt under it and `sizeHint()` all follow.
- `FormField.heightForWidth(width)` adds the control's height at that width to the label's lines at
  that width. The field's `hasHeightForWidth()` is true for such a control, also with a fixed
  `width` (the answer is then the same at every width).
- A field that follows its layout (`width=None`) may be as narrow as the control's
  `minimumSizeHint().width()`. For a control without height for width the minimum stays its size
  hint's width, as before.
- Give the control a size policy with height for width, or override `hasHeightForWidth()` and
  `heightForWidth()` in its class. The field makes its own size policy follow the control's.

## `FormField`: a field without a label

```python
toggle = FormField(None, control=Checkbox("Use the API", "toggle"))
```

`FormField(label=None, ...)` is `<div class="field"><div class="ui checkbox">`: the field has no
`<label>`, so no label block and no `margin-bottom` gap sit above the control.

- `label_lines()` returns `[]` and `label_rect()` is empty (zero height). `has_label()` is `False`.
  The control or the input starts at `y = 0`, and the prompt follows it as before.
- The `required` mark belongs to the label. A field without a label has none, and `required=True`
  changes nothing about its look.
- `label=""` (the default) is a label that is empty: it keeps its 20 px line and its 4 px gap, so
  the pixels of an earlier version do not change.
- `InlineFormField` (the `Form` class's inline fields) always has a label.

## `Segment(variant="placeholder")`: the empty-state block

```python
from fomantic_qt.button import Button
from fomantic_qt.segment import Segment

seg = Segment(variant="placeholder", width=None)
seg.set_header("No transcripts yet", icon="folder", sub_text="Record something to see it here")
seg.add_action(Button("Record", "primary"))        # a button under the header, centred
# or a row of actions:  seg.add_actions(Button("Record", "primary"), Button("Import"))
layout.addWidget(seg)                              # any width: the text and the row wrap
```

`ui placeholder segment` (Fomantic 2.9.4): a light box with an inset shadow, at least 18rem
(252 px) tall, whose content is centred vertically.

- `set_header(text, icon=None, sub_text=None)` is the `ui icon header`: `icon` (a Fomantic icon
  name, or one registered with `icon.register`) stacked over `text`, both centred, with an
  optional `sub_text` (`.sub.header`) under it. Called again it changes the header **in place**
  (the same `header.IconHeader`, returned by `set_header()` and `header()`); `clear_header()`
  removes it. The header is always the first thing in the box.
- `add_action(widget)` adds a `.button`, `.field` or `> .ui.input`: as wide as it is, at most 15rem
  (210 px; a widget that cannot be narrower than that, such as a long `Button` label or an `Input`
  with its 224 px, keeps its minimum), centred, one under another. `add_actions(*widgets)` adds a row (`.inline`): centred,
  5 px apart, wrapped onto the next line when the box is too narrow; the lines are left aligned
  and as tall as their tallest widget. `add_content(widget)` adds any widget as the box's width
  (`align-items: stretch`), with no margins (a `ui search`, a label, your own widget). All three
  take any `QWidget` and return it; the widgets become children of the segment, and **Tab visits
  them in the order they were added**.
- `remove_widget(widget)` takes a widget out (hidden, no parent, not deleted) and returns it;
  `widgets()` lists them; `clear()` removes and deletes the header and every widget. A widget
  hidden with `hide()` takes no room, as `display: none` does.
- Sizes. The box is at least 252 px tall, and grows with its content; with `width=None`,
  `sizeHint().width()` is the max-content width (the header on one line, a row on one line),
  `minimumSizeHint().width()` the min-content width (the widest unbreakable word or the widest
  action), and `content_layout` (a `PlaceholderLayout`) has height for width, so a parent layout
  asks for and gives the height the content needs at the width it gives (the header wraps, a
  row of actions wraps, and the box grows taller as the window narrows). A fixed `width=` is the
  box's width and the height is the one its content needs there. A box given less height than its
  content needs starts the content at the top (flex's `justify-content: center` would also cut
  the top off).
- Accessibility: the segment's accessible name is the header's text and its sub header (`"No
  transcripts yet. Record something to see it here"`), kept up to date by `set_header()`; the
  header widget's accessible name is its text and its description the sub header. A name set with
  `setAccessibleName()` is not replaced.
- Variants: `variant="placeholder"` is the default segment as a placeholder. Add `placeholder=True`
  to `basic`, `raised`, `stacked` or `padded`, or give `attached="top"` / `"bottom"`, as in
  `Segment(variant="basic", placeholder=True)`; the cascade is segment.css's (each variant keeps
  what it sets itself: `basic` has no background, border or shadow, `raised` its own shadow).
  Not ported: `vertical`, `disabled`, `inverted`, `.tab`, `textarea`, and a button wider than
  15rem wrapping its text (see `coverage.yaml`).
- `header.IconHeader(text, icon=None, sub_text=None, width=None)` is `ui icon header` on its own:
  it wraps its text, has height for width, and carries none of the margins (2rem above unless first
  child, 1rem below, 0.5rem under the icon): those are the container's.

## `Header` and `IconHeader`: a colour, and disabled

```python
from fomantic_qt.header import Header, IconHeader

head = IconHeader("Drop a file here", "folder", "or choose one")
head.set_colour("blue")         # `ui blue icon header`
head.set_colour(None)
head.set_disabled(True)         # `ui disabled icon header`
title = Header("Status", dividing=True, colour="red")
```

- **The colours** are `primary`, `secondary`, `red`, `orange`, `yellow`, `olive`, `green`, `teal`, `blue`,
  `violet`, `purple`, `pink`, `brown`, `grey` and `black` (`header.COLOURS`). A different name is a
  `ValueError`.
- **What gets the colour:** the text and the icon. The sub header keeps its grey, as in Fomantic.
- **`dividing`:** the line is 2 px in the colour of the header. Without a colour it is 1 px. This is the only
  form whose height changes with the colour.
- **`disabled=True`** shows all of the header at an opacity of 0.45. It is a look only.
- **At run time:** `set_colour(colour)` and `set_disabled(disabled)` change the look of the same widget.
  `colour()` returns the name, or `None`. `state()` returns `"disabled"` or `"default"`.
- **In a placeholder segment:** use the widget that `set_header()` or `header()` returns. A new text keeps
  the colour.

## What a screen reader gets

Each component has a role in the accessibility interface of Qt. `Client` is the role of a widget that Qt does
not know. A screen reader does not say what such a widget is.

| Component | Role | Name | Description |
|---|---|---|---|
| `Header` | `Heading` | the text | the sub header |
| `IconHeader` | `Heading` | the text | the sub header |
| `Checkbox` | `CheckBox` | the text | none |
| `Button` | `Button` | the text | none |
| `Message` | `Client` | the header, the text and the items | none |
| `Segment` | `Client` | only for a placeholder segment | none |
| `Label` | `Client` | none | none |
| `Statistic` | `Client` | none | none |
| `Text` | `Client` | none | none |
| `List` | `Client` | none | none |
| `Divider` | `Client` | none | none |

`setAccessibleName()` and `setAccessibleDescription()` give a component another name and another description.
Use `setAccessibleName()` for a component that has none, if its text is important.

## Links: `Link` and `LinkText`

```python
from fomantic_qt.link import Link, LinkText, TextLink

help_link = Link("Read the manual", "https://example.org/manual")
help_link.linkActivated.connect(open_address)       # your function: the library opens nothing

text = LinkText(["Read the ", TextLink("manual", "manual"), " first, then ask ",
                 TextLink("the forum", "forum"), "."])
text.linkActivated.connect(show_page)               # gets "manual" or "forum"
```

| Widget | What it is | `width=None` (the default) |
|---|---|---|
| `Link(text, target, width=None, context_px=None)` | a link alone | as wide as the text; it wraps when it gets less |
| `LinkText(parts, width=None, inverted=False, context_px=None)` | strings and `TextLink`s, as one paragraph | follows the layout and wraps |

- **The look** is that of `a` in Fomantic-UI 2.9.4: `#4183c4`, `#1e70bf` under the pointer, no underline. A link
  on a dark background has the same colours. Fomantic-UI has no rule for it.
- **Underline.** A link without an underline is difficult to see in the middle of a sentence. There, use an
  underline or a different place: give the link a line of its own, or put it at the end of the text. The
  library has no underline at rest. `contrib.underline_link` draws a line under the pointer and the focus.
- **Size.** `context_px` is the size of the text round the link. The default is the size of the page (14 px).
  The height of a line is 1.4285 times that size.
- **The size of the widget.** The widget is 3 px larger than its box on each side, for the focus ring.
  `box_rect()` is the box. The box of a `Link` is as high as its text (17 px). The box of a `LinkText` is its
  lines (20 px each).
- **Pointer.** A hand on each line of a link. A click that starts and ends on the link opens it.
- **Keyboard.** Tab and Shift+Tab go to each link. Enter opens it. Space does not, as in a browser.
  `Link.setFocus()` and `text.link_widget(i).setFocus()` give a link the focus.
- **Focus ring.** The ring is that of Chromium, because Fomantic-UI does not change it. It shows after the
  keyboard or `setFocus()`, not after a click. A link over two lines has one ring for each line.
- **Screen reader.** Each link has the role Link, its text as the name, and the action press.
  `Link.setAccessibleName()` changes the name. A `LinkText` is a static text with all of its text.
- **At run time.** `Link`: `set_text()`, `set_target()`. `LinkText`: `set_parts()`.
- **Disabled.** `setEnabled(False)` takes the focus and the clicks away. The colours do not change, because
  Fomantic-UI has no disabled link.
- **Not there.** A link with an icon or in bold. The links of `Message` and `Modal` (`text_format="rich"`) did
  not change.

## `List`: a widget at an end of an item

```python
from fomantic_qt.button import Button
from fomantic_qt.list import ItemSpec, List

browse = Button("Browse")
folders = List([
    ItemSpec("The folder for the recordings", right_floated=browse),
    ItemSpec(icon="folder", header="Models", description="1.2 GB", right_floated=Button("Open")),
], "divided", width=None)
```

`right_floated` is `right floated content` of Fomantic, and `left_floated` is `left floated content`. An item can
have both.

- **The list takes the widget.** It becomes a child of the list and has the size that it asks for (`sizeHint()`,
  or its fixed size). A hidden widget takes no place. The list lays itself out again when the widget changes its
  size, or when it is hidden, shown or deleted.
- **The place.** The widget is at the end of the item, at the top of its content. The distance to the text is 1 em.
  The item is as tall as the taller of the text and the widget.
- **A narrow list.** As in CSS, the text goes round the widget: the lines beside it are shorter, and the lines
  below it have all the width. An icon with its header and description stays beside the widget, and its texts
  wrap. It goes below the widget when its longest word has no room.
- Fomantic's `middle aligned` list is not there. The text starts at the top of the item.

## `Accordion`: a widget as the content, a summary, a title icon, focusable titles

```python
from fomantic_qt.accordion import Accordion

older = QWidget()                       # your own block of rows, with a layout of its own
acc = Accordion([("Older", older, "5 models, 1 downloaded")], width=None, exclusive=False)
acc.open(0, animate=False)              # start open, no slide
acc.set_summary(0, "5 models, 2 downloaded")
layout.addWidget(acc)
```

An item is `(title, content)` or `(title, content, summary)`; `content` is a text (the module's
paragraph, as before) or a `QWidget`. Fomantic's `.content` holds arbitrary HTML, so a block of
widgets in it is the same box with other children.

- **A widget as the content.** The accordion takes the widget over (it is reparented and deleted
  with the accordion; `content_widget(i)` returns it). It is placed at the content's padding
  (`.5em` above, none at the sides, `1em` below unless it is the last item; `styled`: `.5em 1em
  1.5em`) and its natural height is what the slide runs to: `heightForWidth()` at the content
  width where it has one, else `sizeHint()`. During the slide it is clipped to the animated
  height, shifted down by the animated top padding, and faded with the same 350 ms track as a
  text. While the content is `display: none` (closed, and after a slide up) the widget is hidden,
  so it takes no focus and no tab stop; open, Tab visits it after the titles. It follows the
  accordion's width, and its own size hint: a row added to it, a label that wraps differently or
  a text that changes grows or shrinks the open accordion. Nothing changes for a text content (the
  painting is the same pixels as before).
- **Reflow.** `sizeHint()` and `heightForWidth()` give the height the accordion has *now*, slide
  included, and every frame of the slide calls `updateGeometry()`, so a parent `QVBoxLayout`
  moves what is under it as the content slides. A box that is in no layout resizes itself.
- **`width=None`** takes the width the layout gives (see above): `sizeHint().width()` is the
  widest title row or content, `minimumSizeHint().width()` the narrowest a widget content can be,
  and its height follows its width (`heightForWidth()`), so a content that wraps grows taller as
  the page narrows. `styled` keeps its 600 px. A number is the fixed width, as before.
- **`open(i, animate=False)`** opens an item at once, with no slide and no fade (the state a page
  starts in); with `exclusive` it closes the others the same way. `open(i)` is the animated
  open it was. A single item with `exclusive=False` that starts closed is the "one title over a
  block of rows" use.
- **`icon="name"`** draws another icon than the dropdown caret on every title: a Fomantic name or
  one registered with `icon.register`, else `ValueError`. It is the same single icon turned by
  the same 90 degrees, 100 ms track; nothing is swapped. The default is the Phosphor caret-right.
- **A summary** is a muted text on the title row after the title: `(title, content, summary)` or
  `set_summary(i, text)` (`""` removes it, `summary(i)` reads it). It is 0.875em, `rgba(0, 0, 0,
  0.4)`, `0.5em` after the title (a comment's `metadataFontSize`, `metadataColor` and
  `metadataSpacing`), regular weight on the title's baseline, and is cut with an ellipsis to what
  is left of the row. A click on it is a click on the title (the whole row toggles, and the
  title's hover styles apply to the row; the summary keeps its colour). Fomantic has no such slot; the tokens are `summaryFontSize`, `summaryColor` and `summarySpacing`.
- **`focusable_titles=True`** makes the titles keyboard-reachable: Tab visits each title in turn
  (Shift+Tab comes in at the last), Enter and Space toggle the focused one (emitting
  `titleClicked`), and a 1 px `#96c8da` ring (the blue of the dropdown's and the checkbox's
  focus border) marks it. A click does not focus the accordion, but moves the ring when it already has
  the focus. Off by default: Fomantic's title is a `div` that no key reaches. It is recorded as
  the opt-in deviation `accordion-focusable-titles` in `deviations.yaml`; the default behaviour is
  the one the acceptance harness compares.
- Not done: arrow-key movement between titles, `aria` roles.

## `Progress(color=...)`: the coloured bars

```python
from fomantic_qt.progress import Progress

bar = Progress(40, "Uploading files", color="primary")   # ui primary progress
bar.set_color("teal")                                    # the background transitions over 100 ms
bar.set_color(None)                                      # back to the plain grey bar
```

`color` is one of `progress.COLOURS`, the 15 colours of progress.css (`primary`, `secondary`, `red`,
`orange`, `yellow`, `olive`, `green`, `teal`, `blue`, `violet`, `purple`, `pink`, `brown`, `grey`,
`black`), or `None` (the default), the plain grey bar, unchanged. It is `.ui.<colour>.progress .bar`:
only the bar's background. The `success` and `error` states win over it (`.ui.ui.progress.success
.bar` outweighs it), so a primary bar that reaches 100 % turns green, and the active sheen, the
width transition, the label and the percentage text are the plain bar's. `color()` reads it back.
The colour values are the text module's table (`text.TOKENS`), not a second copy. Not ported:
`inverted`, and the colour class on the bar itself (`.ui.progress .primary.bar`).

`Progress(active=True)` shows the sheen of a task that goes on (`.ui.active.progress`).
`set_active(True)` and `set_active(False)` start and stop it later.

## `Progress(indeterminate=...)`: a task that gives no percentage

```python
bar = Progress(label="Please wait", color="primary", indeterminate=True, text="Installing")
bar.set_indeterminate("sliding", speed="fast")    # another animation, one round in 1 s
bar.set_percent(40)                               # the bar keeps the value and does not show it
bar.set_indeterminate(None)                       # the bar moves to 40 % in 100 ms
```

`indeterminate=True` gives `pulsating`, the default animation of Fomantic. A name from
`progress.INDETERMINATE` selects one of the four animations. `None` (the default) or `False` gives
the bar with a percentage. This is `.ui.indeterminate.progress`:

| Name | Picture |
|---|---|
| `pulsating` | The bar has its colour on the full track. A white pulse grows from the middle and fades. |
| `sliding` | A block moves from left to right. It is widest in the middle of the round. |
| `swinging` | A block moves to the right and back. |
| `filling` | A block grows from the middle to the full width, and then fades. |

- **Speed:** `speed` is `"default"` (2 s for one round), `"slow"` (4 s) or `"fast"` (1 s).
  `set_indeterminate(name)` keeps the speed. A new name or a new speed starts at the first frame.
- **Text:** `text` and `set_text()` give the text in the middle of the bar. The bar shows it only in
  this state. `text()`, `indeterminate()` and `speed()` read the values.
- **Colour:** `color` is the colour of the block, or of the bar for `pulsating`. A block without a
  colour is grey, as the plain bar. This is different from Fomantic 2.9.4: its CSS gives such a block
  no background, so a browser shows an empty track.
- **States:** `success` and `error` do not stop the animation, as in the CSS. They change the colour of
  a `pulsating` bar and of the label. They do not change the colour of a block.
- **Percentage:** `percent()` keeps the last value. `percent_text()` is empty. The widget gives no
  value to a screen reader, in this state or in any other. Give the state in the label or with
  `setAccessibleName()`.
- **Reduced motion:** the bar moves also when the system asks for reduced motion
  (`QAccessibilityHints.motionPreference`). Fomantic 2.9.4 does not know this setting, and the library
  does what Fomantic does. No part of the library reads the setting. See "Less motion" below.
- **Cost:** the screen sets the frame rate (see `fomantic_qt.frames`). A frame repaints only the pixels
  that change. The animation stops when the widget is not on the screen. The sheen of an `active` bar
  uses the same clock. The sheen alone has a lower rate, about 30 frames each second. With the sheen,
  each frame repaints the full bar.
- **`CenteredProgress`** has `set_indeterminate()` and `set_text()` too. It draws no percentage in this
  state.

## Less motion

No part of the library reads the setting of the system for less motion
(`QAccessibilityHints.motionPreference`). Fomantic-UI 2.9.4 does not know the setting. The effects
that Fomantic-UI does not have do not read it too (0.29.0, #93).

A program that needs less motion must not use these options when the setting is on:

| Option | Use this instead |
|---|---|
| `contrib.underline_link.UnderlineLink`, `UnderlineLinkText` | `Link`, `LinkText` |
| `contrib.striped_progress.StripedProgress` | the core `Progress` without `active` |
| `StripedProgress(..., indeterminate=True)` | `bar.set_active(False)`: the stripes stand still |
| `Menu(..., glide=True)` | `glide=False` |
| `Menu.set_item_mark(i, None, animate=True)` | `animate=False` |

The program reads the setting itself:

```python
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

hints = QGuiApplication.styleHints()    # keep this object while you use accessibility()
less = hints.accessibility().motionPreference() == Qt.MotionPreference.ReducedMotion
menu = Menu(items, "vertical-tabular", glide=not less)
```

## `contrib.striped_progress.StripedProgress`: a bar with moving stripes

```python
from fomantic_qt.contrib.striped_progress import StripedProgress

bar = StripedProgress(60, "Uploading files", color="primary")
bar.set_percent(70)                         # as the core Progress
bar.set_indeterminate(True, speed="fast")   # the full track, no percentage
bar.set_indeterminate(False)                # back to 70 %
bar.set_active(False)                       # the stripes stand still
```

`StripedProgress` is the core `Progress` with diagonal stripes on its bar. The stripes move to the
right. Fomantic has no striped bar, so the harness does not compare this widget with a browser.

- **From the core:** the colours, the height, the radius, the texts, the states and the transitions.
  All arguments of `Progress` are valid, with the two differences below.
- **`indeterminate`** is `True` or `False`. The name of a core animation raises `ValueError`, because
  the stripes are the animation.
- **`active`** is `True` by default. It tells if the stripes move. This widget has no sheen.
- **Stripes:** a stripe and the gap after it are 1 em wide each, at 45 degrees. A stripe is white at the
  opacity of the core sheen (0.3), so it is a lighter tone of the bar.
- **Speed:** the stripes move 4 em in one round. `speed` is `"default"` (2 s), `"slow"` (4 s) or
  `"fast"` (1 s). A new speed does not make the stripes jump.
- **States:** a bar in the `success` or `error` state has no stripes and no animation.
- **Reduced motion:** the stripes move also when the system asks for reduced motion. See "Less
  motion" below.
- **Cost:** each step of the stripes changes the full bar. The stripes move in whole device pixels, and
  a frame that moves them by less than one pixel paints nothing. At a scale of 1 there are thus at most
  28 frames each second, or 56 with `"fast"`. There are none when the bar is not on the screen.

## `contrib.underline_link`: links with an animated underline

```python
from fomantic_qt.contrib.underline_link import UnderlineLink, UnderlineLinkText

link = UnderlineLink("Read the manual", "manual")
text = UnderlineLinkText(["Read the ", TextLink("manual", "manual"), " first."])
```

The two widgets are `Link` and `LinkText` (see "Links") with a line under the pointer. All that is said
there is true for them.

The line is not part of Fomantic-UI. Its source is the style sheet of the website
[fomantic-ui.com](https://fomantic-ui.com) (`stylesheets/docs.css`). The library takes the values from
there, and no code:

- A line of 1 px, 1 px above the bottom of the box of the link, as wide as the text.
- It grows from the middle to both ends in 0.2 s with the curve `ease`, and goes back the same way. Its
  colour goes from `#4183c4` to `#2c76bf`.
- It shows while the pointer is on the link or the link has the focus.
- Each line of a link over two lines has its own line.
- A frame repaints only the lines of that link.
- It runs also when the system asks for reduced motion. See "Less motion". A program that needs less motion
  uses `Link` and `LinkText`.

`configure(animations={"underline_link.line": "300ms ease-in"})` changes the time and the curve.

## `contrib.download.DownloadRow`: a download row

```python
from fomantic_qt.contrib.download import DownloadRow, format_progress

row = DownloadRow(locale="zh-TW", texts={"retry": "再試一次"})   # compact=True: one line, no button
row.cancelRequested.connect(worker.cancel)       # the button only asks; the row changes
row.retryRequested.connect(worker.start)         # when you call the next set_*
row.set_bytes(49_500_000, 109_800_000)           # 49.5 / 109.8 MB; GUI thread only
format_progress(400_000_000, 1_600_000_000)      # '0.4 / 1.6 GB'
```

`fomantic_qt.contrib` is not part of the one-to-one port: it is built from the core's components
and tokens (`Progress`, `Text`, `Button`), has no Fomantic counterpart to compare against, and the
core never imports it. `DownloadRow` draws a download and does not run one.

- States (`row.state`): `waiting`, `running`, `checking`, `done`, `failed`, `cancelled`. The
  methods are `set_waiting()`, `set_bytes(done, total)` (`total` 0 or `None`: unknown),
  `set_checking()`, `set_done()`, `set_failed(reason)` and `set_cancelled()`. `row.percent` is the
  last percentage given. The button is Cancel while waiting or running and Retry after a failure
  (the signals `cancelRequested` and `retryRequested`); `checking`, `done` and `cancelled` have
  none. A `set_bytes` after the download has ended is ignored, `set_waiting()` starts a new one.
- Repaint limit: the text, the bar and the accessible text change at most every 100 ms, from a
  single-shot `QTimer` that runs only while a value waits. The first value of a download and every
  change of state show at once, and the last value is never lost. Call `set_bytes` on the GUI
  thread, as often as you like.
- Text: `format_size(n)` and `format_progress(done, total)` write decimal units (1 MB =
  1,000,000 bytes) with one decimal and one unit for both numbers, chosen from the total after
  rounding (999,949 bytes is `999.9 kB`, 999,950 is `1.0 MB`): `49.5 / 109.8 MB`, `0.4 / 1.6 GB`,
  and `49.5 MB` for an unknown total. The line keeps the width of the widest text for the total
  (the widest digit in every place), so it does not move while the digits change. Speed and time
  left are not shown.
- Language: the core has no language selection, so `locale` is `"en"` (default) or `"zh-TW"`, and
  `texts` replaces any of `waiting`, `downloaded`, `cancel`, `retry`, `checking`, `done`, `failed`,
  `cancelled`.
- Line: in the normal form the text line is centred under the bar, as Fomantic's
  `.ui.progress > .label` (`text-align: center`). This is true for both `percent_position` values.
  A text wider than the row starts at the left edge. The line is bold, as the label is: its weight
  is the variable `progress.labelFontWeight`, and the centred percentage in the bar uses
  `progress.progressFontWeight` (see `configure(variables=...)`). The compact line is regular.
- Cancel: the Cancel button is the grey default `Button`. `cancel_variant="basic"` makes it the white
  outline button. The Retry button is `primary`.
- Compact: `compact=True` is a 6 px bar with one short text beside it (the percentage, or the
  state's word) and no button; the text of the download is its tooltip.
- Colour: `DownloadRow(color="primary")` gives the core `Progress` that colour (`progress.COLOURS`;
  `None`, the default, is the plain grey bar). Done and failed stay green and red.
- Percentage in the middle: `DownloadRow(percent_position="center")` (default `"end"`, the core's
  text at the bar's end) uses `contrib.centered_progress.CenteredProgress`, the core `Progress`
  with its percentage centred on the whole track, in the core's font, size and weight. The text is
  drawn twice at the same place, clipped to the bar (white) and to the rest of the track (the
  core's dark text), so its colour changes exactly where the bar passes under it, also in the
  middle of a digit; the clips follow the animated width and the rounded end, and share one edge on
  a whole device pixel, so no pixel is drawn twice. Every digit is centred in a cell of the widest
  digit's width, so the text does not move while the digits change (it is centred again when 9
  becomes 10). White is used on every colour, success and error, except yellow (contrast 1.70) and
  olive (1.81), where white would be unreadable and the core's dark text is used on the bar too
  (10.3 and 9.7). There is no text for an unknown total or while waiting, and the bar has no
  minimum width. The compact row ignores the option. `CenteredProgress(percent, ..., show_text=)`
  also works alone.
- Animation: the bar's sheen runs while the row is waiting, running or checking and visible, and
  not after done, failed or cancelled or while hidden.
- Accessibility: as the core's `Message`, `Header` and `Segment`, the row sets its accessible name
  (`Downloaded 49.5 / 109.8 MB`, or the state's text) and description (`45%`); the core has no
  `QAccessibleValueInterface` for any component, so there is no value interface.
- Literal text: the reason of `set_failed()` may come from a server or a file name, so it is
  never interpreted. The line draws it as plain text, the accessible name is a plain string, and
  every tooltip of the row is escaped into explicit rich text (Qt shows a tooltip that looks like
  markup as HTML, which would load an `<img>`), so it shows exactly the string. The reason never
  reaches a button; a `&` in a button text you give is the core `Button`'s mnemonic, as anywhere.
- `examples/download_row.py` runs a simulated download.

## `contrib.file_path.FilePathField`: a field to select a file or a folder

```python
from fomantic_qt.contrib.file_path import FilePathField

field = FilePathField("folder", settings.folder, label="Recordings",
                      default_text=lambda: f"Default (now: {default_folder()})",
                      start_folder=default_folder)
field.chosen.connect(lambda path: settings.save(folder=path or None))
```

The user selects the path with the dialog of the platform. The user does not type it. The user can
select the text of the path and copy it. Fomantic has no such component, so the harness does not
compare it with a browser.

- **Modes:** `"folder"` (the default), `"open"` (a file that exists) and `"save"` (a file to write).
- **Value:** `value()` returns the path, or `None`. `set_value(path)` changes it and sends no signal.
- **`chosen(str)`** comes when the user selects a path, also when it is the same path again. The Clear
  button sends `chosen("")`.
- **Default:** `default_text` is a function that returns the text for the default. Only a field with this
  function has a Clear button. The button is enabled when there is a path. `refresh()` calls the function
  again.
- **`empty`** is the text when there is no path and no default. Its colour is that of a placeholder.
- **Label:** `label` and `required` are those of `FormField`. The field has the methods of `FormField`
  too.
- **Width:** the field takes the width of its layout. `width=` sets a fixed width.

**Where the dialog opens** (`start_path()`):

1. At the current path, if it exists.
2. At the nearest parent that exists. A root (`/` or `D:\`) is not used here, because each path has one.
   In the mode `"save"`, the dialog keeps the name of the file.
3. At `start_folder`, or at its nearest parent that exists. `start_folder` is a path, or a function that
   returns one. The field calls the function each time the dialog opens.
4. At the home folder.

The dialog never opens at the working directory. For a relative path, the field starts at step 3.

**The check of a path.** A folder on a network drive that is not available can block for many seconds.

- `validate(path)` returns a text for a problem, or `None`. The field calls it on the GUI thread. It must
  return immediately.
- `set_problem(text)` shows a problem that the application found later. `None` removes it. Call it on the
  GUI thread.
- A new value removes the problem. The value that the field already has does not remove it, but a
  selection of the user does.
- The user can select another path while a slow check runs. Compare the paths before you show the result:

```python
def on_checked(path, problem):          # a slot on the GUI thread
    if path == field.value():
        field.set_problem(problem)
```

- The field itself reads the disk only when the dialog opens. That can also block for a drive that is not
  available.

**The dialog.** `filters` are the file types, as in `QFileDialog`: `"Models (*.bin);;All files (*)"`.
`caption` is the title. `picker` replaces the dialog. It is a function with the arguments
`(parent, mode, caption, start, filters)` that returns the path, or `""` when the user cancelled. A test
of an application gives its own function, so that no dialog opens.

**Texts.** `locale` is `"en"` (default) or `"zh-TW"`. `texts` replaces any of `browse`, `clear`, `folder`,
`open`, `save` (the three titles), `empty_folder` and `empty_file`. The path and the problem are shown
literally, also in the tooltip.

`examples/file_path_field.py` checks a folder in a thread.

## `Modal`: a content widget, rich text, changing text, scrolling and a modal that does not block

```python
from fomantic_qt.modal import Modal

m = Modal(window, "Sign out", "Sign out of this computer?",
          (("Cancel", "default", "cancel"), ("Sign out", "primary", "ok")),
          content=QCheckBox("Also revoke the key on the server"),
          default_button="ok", width_follows_em=True)
m.buttons[1].clicked.connect(on_sign_out)
m.show_modal()
```

`Modal(parent, title="", text="", buttons=(), size="tiny", *, content=None, text_format="plain",
selectable=False, open_links=True, closable=True, duration=None, dimmer=True, blocking=True,
scrolling=True, default_button=None, hard_breaks=False, overflow_wrap="normal",
width_follows_em=False)`. Every argument after `size` is new. The default of each one is the
behaviour that the modal had before, and that Fomantic defines.

- **A content widget.** `content=` or `set_content(widget)` puts a widget under the text.
  `set_content(None)` removes it. The modal does not delete a widget that it removes. The widget
  has the width of the content area. Its height is `heightForWidth()` where it has one, else
  `sizeHint()`. A gap of 1 em separates the text from the widget.
- **Rich text.** `text_format="rich"` draws the text with a `QLabel`. The text can have links and
  bold (the HTML subset of Qt). A link has the colour of Fomantic's links, `#4183c4`. By default a
  click on a link opens it in the browser (`open_links=True`). With `open_links=False` the modal
  emits `linkActivated(str)` and opens nothing.
- **Selectable text.** `selectable=True` lets the user select the text with the mouse and copy
  it. It also draws the text with a `QLabel`. A plain text keeps its newlines in this form.
- **Change the text.** `set_title(str)` and `set_text(str)` change the header and the text. An open
  modal lays itself out again at once. `title()` and `text()` return the current values.
- **Actions.** `add_button(text, variant="default", name="")` adds an action at the right end and
  returns the `Button`. `set_button_visible(button, visible)` shows or hides an action. A hidden
  action has no place in the row and no stop in the Tab order. `buttons` is the list of all
  actions. `default_button` (a `Button`, an index or an object name) is the action that takes the
  focus when the modal is open. Without it, the first stop takes the focus: the first focusable
  widget of the content, else the first action. This is the `autofocus` of modal.js.
- **Tab order.** In a modal that blocks, Tab and Shift+Tab go through the focusable widgets of the
  content (in the focus order of the window), then through the actions, and then start again.
- **Keys.** While a modal that blocks is open, its window gets no key, also when no widget has the
  focus (after a click on the title). Escape closes the modal, and Tab goes into it. Of two open
  modals, the one that opened last has the keys. A shortcut of the window does nothing until the
  modal is gone. A shortcut of a widget in the modal works. The modal must cover the focused widget:
  a widget beside the parent of the modal keeps its keys, and only Escape goes to the modal.
- **Scrolling.** The whole modal is at most 80% of the height of its parent. The content area has
  the height that is left after the header, the actions and a margin of 10 em. A content area that
  is taller scrolls, and the header and the actions stay in view. This is the idea of Fomantic's
  `scrolling content`. The limit is a choice of this library: no browser comparison measured it.
  A plain text that does not fit is drawn with a `QLabel` and scrolls too. `scrolling=False`
  turns it off.
- **A modal that does not block.** `blocking=False` draws no dimmer and does not trap the focus.
  The mouse reaches the window outside the box. The box still scales in and out. Use it for a
  notice that must not stop the application.
- **`closable`.** A click on the dimmer closes a modal. This is Fomantic's `closable` and the
  default. `closable=False` keeps the modal open. The Esc key still closes it. This is a difference
  to Fomantic, where `closable: false` also turns off the Esc key.
- **`duration`.** The scale and the fade last `duration` ms. The default is
  `SETTINGS["duration"]`, 500 ms as in Fomantic. A duration of 0 shows and hides the modal at
  once. `phaseChanged` now emits `in` before `shown`, also when the duration is 0.
- **`dimmer=False`** draws only the box, with its scale and fade, and keeps the modal blocking.
  Use it when the modal has a window of its own and no page to dim.
- **Text breaks.** `hard_breaks=True` ends a line at a newline of a painted text.
  `overflow_wrap="anywhere"` breaks a word that is wider than a line (a long path). These are the
  arguments of `_textflow.wrap`. The defaults are the browser's.
- **`width_follows_em=True`.** The widths of a window of 992 px or more are px values in Fomantic.
  They do not grow with `configure(em_px=...)`. With this argument they grow as other lengths do,
  up to 95% of the parent. Three actions in a row need it at a larger root em.
- **`box_size(context=None)`** returns the border box (`QSizeF`) for a parent of the size
  `context`, or for the real parent. A program that shows the modal in a window of its own makes
  that window `box_size()` plus `OUTSET` on every side.
- `modal_width(size, window_width, container_width, follows_em=False)` and `layout(...)` take the
  same extensions. `layout` has the new keyword arguments `width`, `hard_breaks`, `overflow_wrap`,
  `body_height` and `max_content_height`, and `Layout` has the new field `scrolls`.

## `Checkbox(variant="toggle")`: the ink margin

Fomantic's toggle paints its knob 0.05rem to the left of the lane, with a `0 1px 2px` shadow, and
a browser shows all of it (`overflow: visible`). A widget cannot paint outside its rectangle, so a
toggle widget holds the room for that ink inside its geometry (issue #45).

- **`margins`** is `(top, right, bottom, left)` in whole px: `(1, 0, 3, 3)` at em 14 and
  `(1, 0, 4, 3)` at em 17. The numbers come from the shadow image (all ink with alpha 1/255 or
  more) and the knob's two positions. The right side is 0, because the label starts further right
  than the checked knob's shadow. A plain checkbox has `(0, 0, 0, 0)`. All components have this
  attribute. Up to 0.15.0 it was a method here; `toggle.margins()` continues to work.
- **The widget is that much larger.** `sizeHint()` counts the margin, and the label box starts at
  `(left, top)` in the widget. `box_rect()` is the label box (Fomantic's `.ui.toggle.checkbox`),
  and `part_rect()` and `measure()` report the parts in widget coordinates, moved by the margin.
  The lane, the knob and the text have the same places relative to the label box as before.
- **To line up a toggle with other widgets in a layout**, use
  `FormField(None, control=toggle, width=None)`. The field puts the label box in the column, and
  the ink hangs over the space around it. Without a layout, move the widget by `(-left, -top)`.
- **A press in the margin does not toggle**: `hitButton()` is the label box.
- `toggle_ink_margins(label_x=None)` gives the same numbers without a widget.
- `paint_toggle` is not changed. It paints in the rectangle that the caller gives. Give it a
  rectangle with room around the lane (at least the margins above), or the same cut shows.

## `paint_checkbox`: a checkbox without a widget

```python
from PySide6.QtCore import Qt
from fomantic_qt.checkbox import checkbox_size, paint_checkbox

def paint(self, painter, option, index):        # an item delegate
    state = "hover" if option.state & QStyle.StateFlag.State_MouseOver else "default"
    paint_checkbox(painter, option.rect, Qt.CheckState(index.data(Qt.ItemDataRole.CheckStateRole)), state)
```

A table with many rows does not need a widget in each row.

- `paint_checkbox(p, rect, value, state="default")` paints the box with its check or its dash. It paints no
  text. The `Checkbox` widget uses the same code, so the pixels are the same.
- With subpixel antialiasing, the check and the dash depend on the painter. On a widget, their pixels are those
  of the `Checkbox`. In an image, their edges are grey.
- `value` is a `Qt.CheckState` or a `bool`. `Qt.CheckState.PartiallyChecked` is the dash.
- `state` is `"default"`, `"hover"`, `"focus"`, `"active"` (pressed) or `"disabled"`. Your program knows
  the row under the pointer and the row with the keyboard. Another value is a `ValueError`.
- `checkbox_size()` is the size of the box, 17 x 17 px. The box is in the middle of `rect`.
- `paint_toggle(p, rect, checked, state="default")` and `toggle_size()` do the same for a toggle.

## `Checkbox`: the dash

`setCheckState(Qt.CheckState.PartiallyChecked)` shows the dash of `ui indeterminate checkbox`. A click, the
keyboard, `toggle()` and `setChecked(True)` change the dash to a check. A screen reader hears "mixed" for the
dash, as for a `QCheckBox`.

## `Dropdown`: the caret

The caret of the box (`.ui.selection.dropdown > .dropdown.icon`) is the solid down triangle of the
Fomantic `Dropdown` icon font. `Button` with a menu draws the same triangle with the same code
(`button.caret_polygon`). Chromium gives the icon element 29 x 36.6 px (11 px of padding round the
glyph's 7 px advance). The ink of the glyph spans 6.9 px from the left edge of that content box, and
5.1 to 9.0 px under its top. `Dropdown.caret_box()` is the 12 px box (1 em of the icon's font) that
the triangle is drawn in: it is centred on the content box and 0.9 px under its top. The colour is
the text colour at the opacity of the icon (0.5, and 1 when the box has the focus or is open), or
the error colour of an `error` dropdown.

## `Dropdown`: a clear icon

```python
model = Dropdown(models, "Model", search=True, clearable=True)
model.clear()                       # the same as a click on the icon
```

`Dropdown(..., clearable=False)` is `.ui.clearable.dropdown`. The behaviour was read in headless
Chromium on Fomantic-UI 2.9.4 and in the module's source.

- **The icon** is a 22 px square, at 3em of its 12 px font from the right padding edge. It
  overlaps the left 5 px of the caret's box. The glyph is the `remove` icon (a heavy x, drawn as
  two bars) in an 8.25 px square, in the text colour (the error colour of an `error` dropdown).
  Its opacity is 0.5, and 1 under the pointer (0.1 s). The text of a box with a value gets
  `margin-right: 1.5em`, so a long text makes the box 21 px wider.
- **It shows** when the box has a value and is not disabled. `has_clear()` says so, and
  `clear_rect()` is its box.
- **A click on the icon** empties the box: the placeholder shows again, the typed text of a search
  box goes, and `changed("")` is emitted. The menu does not open or close. In a search box the
  editor stops at the icon, so the icon gets the click.
- **`clear()`** does the same from code, also when `clearable` is off. `set_clearable(bool)`
  changes the class later.
- **No key clears the box.** The module has no key for a single selection: Backspace and Delete
  only act on the labels of a `multiple` dropdown, and in a search box they edit the typed text.
  The port does the same. To empty a box from the keyboard, call `clear()` from your own shortcut.

## `Dropdown`: a label next to the box

```python
url = Dropdown(["http", "https"], "Scheme", label="Protocol")
size = Dropdown(units, "Unit", label_icon="search", label_side="right")
```

`Dropdown(..., label=None, label_icon=None, label_side="left")`. This is `.ui.labeled.input` (or
`.ui.right.labeled.input`) around a `.ui.selection.dropdown`, read in headless Chromium.

- **`label`** is the text of a `.ui.label`. **`label_icon`** is a Fomantic icon name for a label
  that holds only that icon. Use one of them. A wrong icon name or a wrong ``label_side`` raises
  `ValueError`. ``label_side`` is `"left"` or `"right"`.
- The label has the box and the colours of the `Input` label: fill `rgb(232,232,232)`, text
  `rgba(0,0,0,.6)`, a 4 px radius on its outer corners, as tall as the box. It is 64 px wide for
  `http://` and 37 px for an icon. A click on the label does nothing.
- The box keeps its width (196 px at least). The widget is wider than the box by the label:
  `sizeHint()` counts it. When the widget is wider still, the box takes the extra room.
- **The side at the label is square**: both corners on that side have radius 0 and the border on
  that side is transparent in every state (focus, open, hover and `error`). An open box has the
  radius `0 4px 0 0` (left label).
- The open menu has the width of the box and starts at its edge, not at the label's.
- A disabled dropdown dims the box and not the label.
- Only the filled label is available. `.ui.basic.label` is not ported.
- **`set_label(text)`** and **`set_label_icon(name)`** change the label of a dropdown that exists:
  each one replaces the other kind, and `None` removes the label. `set_label_icon` raises
  `ValueError` for a wrong name and changes nothing. The size hint, the editor and an open menu
  follow the new width.
- The label icon is a Phosphor glyph (the library's icon set), so it is thinner than the Font
  Awesome glyph of Fomantic. The caret of the box is not an icon of that set: it is the solid triangle
  of the Fomantic `Dropdown` font (see the next section).
- `box_rect()` is the box without the label, `label_rect()` is the label (or `None`),
  `label_width()` is its width, and `measure()` adds a `label` part.

## `Dropdown`: a search box and `allow_additions`

```python
model = Dropdown(models, "Model", search=True, allow_additions=True, add_on_blur=True)
model.changed.connect(on_model)            # also for a text that the user typed
```

`Dropdown(items, placeholder, value, parent, *, error=False, scrolling=False, max_menu_height=None,
direction="auto", search=False, allow_additions=False, add_on_blur=False,
no_results_text="No results found.", add_text="Add ")`. The behaviour was read in headless Chromium
on Fomantic-UI 2.9.4.

- **`search=True`** puts a text editor over the text of the box. The editor is the focus proxy of
  the dropdown, so `hasFocus()`, `setFocus()` and the focus look work as before. It has a stylesheet
  of its own (see `Input`), so an application stylesheet does not restyle it. The text of the box is
  1 px to the right of a plain dropdown's (`.ui.search.dropdown > .text { left: 1px }`). The text of
  the chosen item (or the placeholder) is hidden while the editor has text. The placeholder is
  `rgba(115,115,115,.87)` while the editor has the focus. `search_text()` is the typed text.
- **Filtering.** Typing opens the menu. The menu shows the items whose text or value contain the
  typed text, in any case (`an` finds Banana and Orange), and the first row is highlighted. The
  highlighted row is not the chosen item: it has the `.selected` fill and the chosen item is bold.
  A search menu has the maximum height of `.ui.search.dropdown .menu` (the same four steps as
  `scrolling`), and its items keep their top border. An open menu shows the chosen item as the
  highlighted row.
- **Keys.** Down opens a closed menu. When it is open, Down and Up move the highlight over the rows
  that are not disabled, choose the item, and clear the text; the menu stays open. Enter chooses the
  highlighted row, closes the menu, clears the text and takes the focus away, as an item click does.
  Enter with no row does nothing. Escape closes the menu and clears the text, and keeps the focus
  and the value (with `allow_additions` the text stays, see below). A letter is text: there is no type-ahead in a search box. A click on the box
  opens the menu, and a second click on the text keeps it open.
- **No result.** The menu is one line, `no_results_text` (36 px high, `rgba(0,0,0,.4)`).
- **Leaving the box** (the focus, a press outside) clears the typed text and closes the menu. It
  chooses nothing: the module's `forceSelection` did not choose anything in the pinned build.
  With `allow_additions` the typed text stays in the box, as in Fomantic (measured in Chromium):
  the value does not change, and the menu shows the same filter when it opens again. Escape keeps
  the text in the same way. Enter, a click on a row and the arrow keys clear it.
- **`allow_additions=True`** is `allowAdditions` with `hideAdditions: false`. When the typed text is
  not the text of an item (any case), the first row is `Add <b>text</b>`: `add_text` and the
  text in bold. It is highlighted. Enter or a click adds an item with the text for text and value,
  and chooses it, so `changed(text)` is emitted. An item with that text is never added twice.
  Up and Down only highlight the row (they do not add). `allow_additions` needs `search=True`.
- **`add_on_blur=True`** is an extension that Fomantic does not have, for a field whose value is
  free text with suggestions. When the box loses the focus, the typed text becomes the value: the
  item with that text, or a new item, and the text is cleared. The default is `False`. It needs
  `allow_additions=True`.
- **`add_item(text, value=None)`** appends an item and returns its index (the index of the item with
  that text, if there is one).
- `ADDITION` is the row value of the addition row in `_rows()`, and `visible_count()` counts it.
  `resolve_item` has the argument `selected`, and `resolve_root` the argument `search_focus`.

## `Dropdown`: a scrolling menu and the upward direction

```python
languages = Dropdown(items, "Language", scrolling=True)       # 101 items
device = Dropdown(items, "Device", direction="auto")           # the default
```

`Dropdown(items, placeholder, value, parent, *, error=False, scrolling=False, max_menu_height=None,
direction="auto")`. The measured values are from headless Chromium on Fomantic-UI 2.9.4 at a 14 px
root (a `.scrolling` dropdown of 101 items in a window 1280 px wide: menu 194 x 224.39, items
182 x 36; an `upward` dropdown: menu 196 x 223 above a box at y = 320 in a window 420 px high).

- **`scrolling=True`** is `.ui.scrolling.dropdown`. The menu is at most
  `.ui.selection.dropdown .menu`'s `max-height` of the viewport's width: 8.01428571 rem below
  768 px, 10.68571429 rem from 768 px, 16.02857143 rem from 992 px and 21.37142857 rem (299 px,
  8 rows) from 1920 px. It is 2 px narrower than the box. The items have no top border (36 px high instead of 37 px). A menu
  that fits has no scroll bar.
- **`viewport_width`** picks the tier. Fomantic's media queries read the width of the viewport, and
  a desktop program has none. The default is the width of the screen that the widget is on, so a
  narrow dialog on a 1920 px screen still gets 8 rows. Give `viewport_width=px` (or call
  `set_viewport_width(px)`; `None` goes back to the screen) to choose the tier yourself. The window
  width is not used. The vendored CSS also has `.ui.scrolling.dropdown .menu` rules (10.29, 15.43,
  20.57 and 20.57 rem), but in Chromium the more specific `.ui.selection.dropdown:not(.unlimited)
  .menu` rule above wins for a selection dropdown (measured: 224.39 px at 1280 px), so the port
  follows the second one.
- **`max_menu_height=px`** is the maximum height in px, and it turns the scrolling on by itself.
  Without `scrolling` and `max_menu_height` the menu is as tall as its items. Fomantic's plain
  selection dropdown has the same maximum, and this port does not apply it, to keep the earlier
  pixels.
- **The scroll bar** is the one of site.css `body ::-webkit-scrollbar`: 10 px wide, the track
  `rgba(0,0,0,.1)`, the thumb `rgba(0,0,0,.25)` with a radius of 5 px (`rgba(128,135,139,.8)` under
  the pointer). It takes 10 px of the width of the items. Headless Chromium draws overlay scroll
  bars by default, so the values are the CSS's and the 10 px is measured with
  `--hide-scrollbars` off. The wheel scrolls 100 px a notch. The thumb is dragged, and a click
  on the track scrolls one page. `scroll_offset()`, `max_scroll()`, `set_scroll(px)`,
  `has_scrollbar()`, `viewport_height()` and `content_height()` read and set the scroll.
- **The scroll follows the chosen item.** When the menu opens, the chosen item is scrolled to the top
  (Chromium: `scrollTop` 1800 for item 50). The arrow keys and type-ahead scroll by the least
  that shows the item.
- **`direction`** is `"auto"`, `"downward"` or `"upward"` (`ValueError` otherwise). `auto` opens
  the menu below the box if it fits there. Otherwise it opens above if it fits there, or if there
  is more room above. The side is chosen at each open. `is_upward()` says which. An explicit side
  with no room for even one item gives way to the other.
- **The menu stays inside the window.** It is never taller than the room on its side. A menu that
  is cut this way scrolls, also without `scrolling`.
- **Upward looks** (`.ui.upward.selection.dropdown`): the menu has the top border and no bottom
  border, the top corners round, and the shadow `0 -2px 3px rgba(0,0,0,.08)`. The box loses its top
  corners instead of its bottom ones, and its raised shadow is `0 0 3px rgba(0,0,0,.08)`
  (`.05` under the pointer). The slide animation grows from the bottom edge.
  `resolve_root` and `resolve_menu` take the argument `upward`.
- `menu_box()` and `item_rect(i)` are in the dropdown's coordinates and follow the side, the height
  and the scroll position now.

## `Dropdown`: disabled and hidden items, `set_items`, the error state and type-ahead

```python
from fomantic_qt.dropdown import Dropdown, DropdownItem

d = Dropdown([DropdownItem("CPU", "cpu"),
              DropdownItem("GPU", "gpu", disabled=True, tooltip="No GPU found")],
             "Device", error=False)
d.set_item_hidden("cpu")                   # out of the menu
d.set_items([("CPU", "cpu"), ("GPU", "gpu")], value="cpu")     # the same widget, new items
d.set_error(True)
```

`Dropdown(items, placeholder, value, parent, *, error=False)`. An item is a text,
a `(text, value)` pair or a `DropdownItem`. The defaults are the behaviour of 0.11.0.

- **`DropdownItem(text, value, disabled=False, hidden=False, tooltip="")`.**
  `item(value)` returns a copy of the item with that value.
- **A disabled item** is `.disabled.item`: opacity 0.45 and `pointer-events: none`. The arrow keys
  and the type-ahead skip it. A click on it does nothing, and the menu stays open. It shows no hover.
  Its `tooltip` is the tooltip of the menu while the pointer is over the item, also when the item
  is disabled, so that it can say why. `set_item_disabled(value, disabled=True, tooltip=None)`
  changes it. `tooltip=None` keeps the text.
- **A hidden item** is not in the menu and not reached by the keys. A hidden item that is chosen
  stays chosen and shows its text. `set_item_hidden(value, hidden=True)` changes it, and
  `set_item_tooltip(value, text)` sets a tooltip. `count()` counts all items and `visible_count()`
  the items in the menu. `item_rect(i)` is empty for a hidden item.
- **`set_items(items, value=None)`** replaces the items in place. The widget, its focus, its menu
  and its place in a layout stay, and an open menu is laid out again. The chosen value stays when
  one of the new items has it. Otherwise nothing is chosen and `changed("")` is emitted. `value`
  chooses an item of the new list (`ValueError` when there is none). The list may be empty.
- **`set_error(bool)` and `error=True`** draw `.ui.selection.dropdown.error`, as Chromium reads it:
  the fill `#fff6f6`, the border `#e0b4b4` and the text `#9f3a38` in every state. The icon and the
  items have the text colour. The hover fill of an item is `#fbe7e7`, and the chosen item has
  `#fdcfcf`. The menu border is `#e0b4b4` until the dropdown is open or has the focus, and then it
  has the blue border of those states. An open box with a value keeps its visible text colour.
  `resolve_root`, `resolve_menu` and `resolve_item` take the argument `error`.
- **Type-ahead.** A printable letter key (no Ctrl, Alt or Meta) chooses an item that starts with
  the letter, ignoring case. When the chosen item starts with the letter and the next item does too,
  the next item is chosen. Otherwise the first item with the letter is chosen. A letter with no
  item does nothing. It works when the menu is open and when it is closed, and it emits
  `changed`.
- `EXTRA_TOKENS` has the error colours.

## `Segment(colour="red")`: a coloured line on top

```python
seg = Segment(width=None, colour="red")
seg.set_colour(None)        # the line goes
seg.set_colour("red")       # and comes back
```

This is `ui red segment` of Fomantic: a line of 2 px in place of the border on top.

- **The colours** are `red`, `orange`, `yellow`, `olive`, `green`, `teal`, `blue`, `violet`, `purple`,
  `pink`, `brown`, `grey` and `black` (`segment.COLOURS`). A different name is a `ValueError`. Fomantic has
  no `primary` segment.
- **The line is in each form** of the segment: `basic`, `raised`, `stacked`, `padded`, `vertical`,
  `placeholder` and the attached forms.
- **The height:** the box is 1 px taller than with its usual border. A form that has no border on top is
  2 px taller. A placeholder segment keeps its minimum height.
- **`set_colour(colour)`** changes the line at run time. The widgets in the segment stay, and they move
  down by that pixel. The same colour again does nothing. `colour()` returns the name, or `None`.

## `Segment(flush=True)`: no outset round the box

```python
group = ButtonGroup(["One", "Two"], attached="top")
seg = Segment(attached="bottom", follows_attached=True, width=None, flush=True)
```

A `Segment` widget is larger than its border box by `PAINT_OUTSET` (18 px) on every side, for its
shadows and its stacked pages. A `bottom attached` segment under a `top attached` button group
therefore sits 17 px in from the group's edges. `flush=True` shrinks that room to the ink that the
segment draws outside its box.

- **Attached.** A `top` attached segment has no shadow, so no room at all. A `bottom` attached one
  has the shadow `0 2px 1px -1px`: 2 px under the box. The sides have none: the little the blur
  leaks to them (under 1 px) is cut off. `box_rect()` is `(0, 0, width, height)` of the widget less
  that room, so the box's edges are the widget's edges, as the group's are.
- **The overhang.** Fomantic's attached segment is `width: calc(100% + 2px); margin: 0 -1px`: it
  sticks out 1 px on each side of its container, and so does the group above it. A flush widget
  does not do that itself: give it `width=402` in a 400 px container (or place it with a
  margin of -1 px a side, as for the group). Chromium: the group is 402 x 36 at x -1, the segment
  402 x 49 at y 36, and `follows_attached=True` drops its top border.
- **Other variants.** A `raised` segment keeps the room its shadow needs on each side (less than 18
  px). A `basic` one has none. The text, the content layout and a placeholder's minimum height
  follow the smaller room. A `stacked` segment draws its pages outside its box: `ValueError`.
- `shadow_reach(shadows)` returns (top, right, bottom, left): the whole px where a list of outer
  shadows has ink (alpha 1/255 or more) outside the box. `flush=False` (the default) is as before.

## `Input`: a label on each side, and an icon as a QIcon

```python
stat = Input(label_icon=QIcon(pixmap), right_label="kg", right_label_basic=True)
url = Input(label="http://", right_label=".com")
```

`Input(..., label=None, label_icon=None, label_side="left", right_label=None,
right_label_basic=False)`. The values are from headless Chromium on Fomantic-UI 2.9.4
(`<div class="ui right labeled input">` with a label as first and last child).

- **`right_label`** is the text of a second label, after the value. The `label` or `label_icon` is
  then the first label, on the left. `right_label` with `label_side="right"` raises `ValueError`.
  Without a left label `right_label` is the old right label.
- **The input** has square corners on both sides and a clear border on both (the border is the
  labels' seam). When it has the focus, both seams are the blue focus colour. The labels have the
  outer corners: `4px 0 0 4px` and `0 4px 4px 0`.
- **The widths** are those of Chromium: an icon label 37.31 px, a `http://` label 64.31 px, a
  `.com` label 53.31 px, a basic `kg` label 37.31 px, the input 201 px. A fluid input takes what
  both labels leave. A click on a label does not focus the input.
- **`right_label_basic=True`** is `.ui.basic.label`: white, with the border of the input on all
  four sides, and the padding less that border (so it is as wide as the grey one). The default is
  the grey fill, as the left label has.
- **`label_icon`** is a Fomantic icon name (checked), a `QIcon` or a `QPixmap`. A label holds text or
  an icon, not both. An application icon is drawn in a 1 em square (14 px by default), centred in
  the label, with the label's padding on both sides (37 px wide). `QIcon.pixmap(size, ratio)` gives
  the picture, and it is drawn 1:1 on physical pixels: an icon made at twice the size, with a pixmap
  ratio of 2, keeps the width of its strokes on a 2x screen. The icon keeps its own colours.
- **Setters.** `set_label(text)`, `set_label_icon(icon)` and `set_right_label(text)` change the
  labels of an input that exists, as `Dropdown`'s setters do. `set_label` and `set_label_icon`
  replace each other, and `None` (or `""`) removes the label; `set_label_icon` takes a Fomantic icon
  name (a wrong one raises `ValueError` and changes nothing), a `QIcon` or a `QPixmap`.
  `set_right_label` with `label_side="right"` raises `ValueError`. The corners and borders of the
  <input>, the size hint and the picture follow. The widget keeps its size: a layout asks for the
  new hint, and a fluid input gives the field what the labels leave.
- **The `error` state** gives the labels a border of the error colour (`#e0b4b4`, 1 px), for one
  label or two (`.ui.labeled.input.error > .ui.label`): on top, at the bottom and on the outer side
  of each, the left of the first label and the right of the last one. The border adds to a label's
  width (a `http://` label is 65 px, not 64) and moves its text and icon 1 px right and down. A basic
  last label has its own border already: its top, right and bottom turn to the error colour, and its
  left stays grey. Phosphor's icons are thinner than Font Awesome's glyphs.

## `Input`: an attached button

```python
add = Button("Add", "primary")
word = Input(action=add, fluid=True, placeholder="A new word")
add.clicked.connect(on_add)
word.field.returnPressed.connect(on_add)            # Enter in the text
word.set_action(Button(icon="search"), "left")      # another button, on the left
word.set_action(None)                               # no button
```

<img src="images/input-action.png" width="640" alt="Inputs with an attached button in two columns: a grey Add button on the right, a blue one with an icon, a red one on the left, a basic one, an input in the error state with a red outline around both parts, a pale disabled one, a button with a spinner, and an input with a label on the left and a search button on the right">

`Input(..., action=None, action_side="right", icon_side="right")` and `set_action(action, side=None)` are
`ui action input` and `ui left action input` of Fomantic. The values are from headless Chromium on
Fomantic-UI 2.9.4.

- **The look.** The button has the height of the input. The corners where the parts touch are square. The
  input has no border there, but it has the focus colour there when it has the focus. In the error state,
  the button gets a border of 1 px at the top, at the bottom and on its outer side.
- **The button stays yours.** Each variant, icon and state of `Button` is possible, also `loading`. Its
  signals, its tooltip and its accessible name do not change.
- **Who owns the button.** The input is its parent and deletes it with itself. A button that you replace or
  take away is hidden and has no parent. The input does not delete it. Keep a reference to it if you
  want to use it again.
- **A button that leaves.** If you delete the button or give it to another parent, the input removes it. A
  hidden button takes no room.
- **The keyboard.** The Tab key goes from the left to the right: the text, then a button on the right. A
  button on the left comes before the text. Enter in the text does not click the button: connect
  `field.returnPressed`.
- **A disabled input** makes the button pale and disables it. You can also disable only the button.
- **`fluid`:** the button keeps its width, and the input takes the rest.
- **The other side** can have a label or an icon. `icon_side="left"` puts the icon on the left. A label on the
  side of the button raises `ValueError`.
- **More than one button:** give a list, from the left to the right. This is not compared with Fomantic. A line
  divides the buttons, and the outermost button has the outer side of the error border.
- **To read:** `action()`, `actions()`, `action_side()` and `action_rect()`.
- **Not available:** the sizes of Fomantic (`mini` to `massive`), a `loading` input and a dropdown as the
  action.

## `Input`: an application stylesheet does not restyle the editor

`Input` paints its box, its label and its icon, and hosts a frameless editor (a `QLineEdit`, or a
spin box in `NumberInput`) over the text. The editor has a stylesheet of its own. It sets the
border, border radius, background, padding, margin, minimum size, font family, size, weight and
style, and the colours. The editor paints the placeholder itself, in the `PlaceholderText` colour of its
palette. A widget's own stylesheet wins over the application's for every property it
sets, in every state. A `QLineEdit` rule in the application stylesheet therefore draws no second
box and changes no size, font or colour in the editor. `tests/test_input_stylesheet.py` compares
what the widget paints with and without a hostile application stylesheet.

## `Input`: one baseline for the text and the placeholder

The typed text and the placeholder are on the baseline of the main font, as in a browser. This is also so
when some characters come from a fallback font, for example Chinese after a Latin font. A `QLineEdit` moves
such a text up and such a placeholder down.

- **Where:** the editor of `Input`, `NumberInput`, `CalendarField`, `Search` and `FormField`, and of a
  `Dropdown` with a search box. The text of an input method is on the same baseline before it is complete.
- **Limit:** typed text with a character of a fallback font can be one device pixel away. Qt rounds the
  ascent of the line. The placeholder is exact.
- **The vertical alignment** of the editor is always `AlignTop`. `Input` gives the line its place.
  `field.setAlignment()` changes the horizontal alignment only.

## `Menu`: a vertical menu as the tab column of an application

```python
from fomantic_qt.menu import ItemSpec, Menu

tabs = Menu([ItemSpec("Status", "home"),
             ItemSpec("Settings", header=True),
             ItemSpec("Audio", "inbox", mark="orange", mark_text="2 changes"),
             ItemSpec("Model", hidden=True)],
            "vertical-tabular", active=0,
            width=None, icon_side="left", selectable=True, glide=True)
tabs.activeChanged.connect(pages.setCurrentIndex)
tabs.set_item_mark(2, None, animate=True)     # the dot fades out
tabs.set_item_hidden(3, False)
```

`Menu(items, variant, active, parent, attached, *, icon_side="right", width="15rem",
mark_room=False, selectable=False, glide=False, place_text="{text}, tab {number} of {count}")`. An item is a text or an
`ItemSpec(text, icon=None, header=False, hidden=False, mark=None, mark_text="")`. The default of
each new option is the behaviour of 0.16.0. An index counts all the items, also the headers and the
hidden items.

These parts are Fomantic's, and the acceptance harness compares them with the browser:

- **Icons.** An item of a vertical menu can have an icon. menu.css floats the icon to the right end
  of the item, and this is the default. `icon_side="left"` puts the icon before the text, with a
  margin of 0.5em. Fomantic does this for an icon that comes after a label.
- **`width`** is the width of a vertical menu. A horizontal menu refuses it with a `ValueError`.

  | `width` | Fomantic | The width of the menu |
  |---|---|---|
  | `"15rem"` | `ui vertical menu` | 15rem |
  | `None` | `ui fluid vertical menu` | the width that the layout gives; the size hint and the minimum are the content width |
  | `"content"` | `ui compact vertical menu` | the content width |
  | a number | | this number of px |

  A compact tabular menu has a divider line over its last item, as in menu.css. To get the content
  width without this line, use `width=None` and align the menu in its layout:
  `layout.addWidget(menu, 0, Qt.AlignLeft)`.
- **A header** (`header=True`) is a `.header.item` of a vertical menu. Its text is bold. It cannot be
  the active item (`ValueError`), and a click on it emits no signal.
- **A dot** (`mark`) is a `ui empty circular label` at the right end of an item of a vertical menu.
  Its colour is a Fomantic colour name (`"blue"`) or a CSS colour (`"#f2711c"`). Its position is
  that of a label in menu.css, a little above the middle of the text. `set_item_mark(i, mark, text="",
  animate=False)` shows, changes or removes the dot (`None`). `item_mark(i)` returns its colour.
  `text` tells a screen reader what the dot means.

These parts are not in Fomantic. They are additions of this library:

- **The content width counts the active weight of each item.** An active tab is bold. The menu keeps
  its width when a different item becomes active. In CSS, the width changes. The dot of an item
  also adds to the content width. `mark_room=True` always keeps the room for a dot, so the width
  does not change when a dot comes or goes.
- **A hidden item** (`hidden=True`, `set_item_hidden(i, hidden)`, `is_item_hidden(i)`) is not in the
  menu. The keyboard and the pointer do not reach it, and `item_rect(i)` is empty. The menu looks the same as a
  menu without this item. A header goes away when all the items of its group are hidden. The group
  is the items up to the next header. The active item stays active when you hide it. Select a
  different item in your application.
- **`selectable=True`** makes the menu a control with one selected item. A click selects the item. The
  menu is one Tab stop. Up and Down select the previous or the next item; Left and Right do this in a
  horizontal menu. They skip headers and hidden items, and they stop at the ends. Home selects the
  first item and End selects the last item. A click does not give the focus to the menu. A 1 px ring
  (`#96c8da`) marks the active item while the menu has the focus. Without `selectable`, a click only
  emits `itemClicked`, as before. `deviations.yaml` records this as `menu-selection`.
- **The accessible name of a selectable menu** is the text of the active item and its place, for
  example "Audio, tab 2 of 3". The accessible description is the `mark_text` of the item. If you set
  an accessible name, the menu keeps it. The description then starts with the text and the place.
  `place_text` gives the words. It is a format string with `{text}`, `{number}` and `{count}`.
  Headers and hidden items do not count. To translate the words, give your own string. To say the
  text only, give `"{text}"`. You can also set `menu.place_text`. The accessible name changes at
  once. The constructor and the property raise a `ValueError` for a string that they cannot format
  with these three fields.
- **Right-to-left** layout does not change the menu. The items stay in the same order. Left selects
  the item on the left.
- **`activeChanged(int)`** reports each change of the active item, also a change by
  `set_active_index`. The value is -1 when no item is active.
- **`glide=True`** moves the box of the active item from the old item to the new one, in 300 ms with
  `ease-in-out`. The box is below the texts. The active index, the bold text and the signal change
  at once. A new selection during the glide starts where the box is. Each frame repaints only the
  area that the box crosses. At rest, the pixels are those of a menu without `glide`. Only a vertical
  menu accepts it.
- **`animate=True` in `set_item_mark(i, None, animate=True)`** fades the dot out in 300 ms. Without
  it, the dot goes at once.
- **No animation runs without a reason.** The glide and the fade go to their end at once when the
  menu is hidden or its window is minimized. The glide also does not run for a key that the user holds down.
- **Less motion:** both effects run also when the system asks for reduced motion. See "Less motion".

A menu with many items does not scroll. Put it in a `QScrollArea`, and use `item_rect(i)` to show the
active item.

## `Button`: `set_icon`, a red variant, active, circular and a menu

```python
from fomantic_qt.button import Button

delete = Button("Delete", "red", icon="close")
delete.set_icon(None)                      # the same button, with no icon
choice = Button("Fast", "primary")
choice.set_active(True)                    # the chosen member of a group
add = Button("", icon="heart", circular=True)     # a circle
more = Button("More")
more.set_menu(menu)                        # a click opens `menu` under the button
```

`Button(text, variant, parent, *, icon=None, labeled=False, icon_side="left", circular=False)`.
`circular` is new. The default of each new option is the behaviour of 0.9.0.

- **`set_icon(name)`** changes the icon of a button that exists. `None` removes it. The button keeps
  its variant, its state and its place in a layout, and it tells the layout that its size changed.
  The result is the button that `Button(..., icon=name)` makes: the same size, icon box and pixels.
  A name that is not an icon is a `ValueError`, and the button does not change.
  `icon_name()` returns the current name.
- **`labeled=True`** asks for `ui labeled icon button`. The button has this form while it has an icon and
  a text. They can come later, in any order: `setText(text)` and `set_icon(name)`. Without an icon it is a
  plain button. Without a text it is an icon button.
- **The `red` variant** is `.ui.red.button`. The colours are `#db2828`, hover `#d01919`, focus
  `#ca1010`, down `#b21e1e`, and `#d41515` when the button is active. The text is white, and a
  disabled button is faded to 0.45. The size is that of a primary button. `VARIANTS` has the new
  name `"red"`, so a `Toast` action can be red too. The values are in `button.EXTRA_TOKENS`.
- **`active` on a primary or a red button.** `set_active(True)` draws `.ui.primary.active.button`
  (`#1279c6`, white text) or `.ui.red.active.button` (`#d41515`). The colour does not change on
  hover, focus or press, because the rule comes after those rules with the same specificity. A
  disabled active button keeps its colour and is faded. `resolve_style(variant, state, active)`
  takes the same arguments. An active `basic` button is still a `ValueError`.
- **`circular=True`** is `.ui.circular.button`: `border-radius: 10em` and `min-width: 2.5em`. The
  box clamps the radius to half of its shorter side. An icon button is a circle (36 px at the
  default root em), and a button with text is a pill. The icon of a circular button is 1 em wide
  (the default is 1.18 em). `set_circular(bool)` and `is_circular()` change and read it. In a
  group, a circular button keeps its radius on every corner.
- **`set_menu(menu)`** attaches a `QMenu`. `None` detaches it. `menu()` returns it. The button
  does not own the menu. A press (the mouse, Space or Enter) opens the menu, and its top left
  corner is at the bottom left corner of the button. A caret follows the text: the solid down
  triangle of the `Dropdown` icon font, in a box of 1 em of its own size (12 px at a 14 px root)
  that is 1 em from the text, as in `.ui.dropdown > .dropdown.icon`. A button with a menu is 24 px
  wider than the same button without one, as in Chromium.
  The button is not held down while the menu is open. A press that closes the open menu does not
  open it again.
  As with `QPushButton`, the mouse release belongs to the menu, so a mouse click on a button with a
  menu emits `pressed` and not `clicked`. The keyboard emits both.
- `Style` and `resolve_style` accept the variant `"red"`. `Button.corner_radius(corner)` returns
  the radius of a circular button.

## `Button(size=...)`: the sizes `mini` to `massive`

```python
small = Button("Add", size="mini")
search = Button(icon="search", size="large")
choice = ButtonGroup(["One", "Two"], size="tiny")
```

`size` is the size class of Fomantic, for example `ui mini button`. `size_name` has the name. A size cannot change
later. An unknown name is a `ValueError`.

| `size` | Font | Height | Padding at the top, at the side |
|---|---|---|---|
| `mini` | 11 px | 28.29 px | 8.64 px, 16.5 px |
| `tiny` | 12 px | 30.86 px | 9.43 px, 18 px |
| `small` | 13 px | 33.43 px | 10.21 px, 19.5 px |
| `medium` (default) | 14 px | 36 px | 11 px, 21 px |
| `large` | 16 px | 41.14 px | 12.57 px, 24 px |
| `big` | 18 px | 46.29 px | 14.14 px, 27 px |
| `huge` | 20 px | 51.43 px | 15.71 px, 30 px |
| `massive` | 24 px | 61.71 px | 18.86 px, 36 px |

The numbers are for a root em of 14 px. A widget has whole pixels, so `sizeHint()` rounds the height.

- **What changes:** the font, the padding, the icon, the square of a labeled icon, the ring of a loading button and
  the caret of a menu. Fomantic writes them in `em`.
- **What stays:** the corner radius (`rem`) and the ring of a basic button (`px`).
- **Another root em:** the lengths follow it exactly. The font size is a whole number of pixels, as before.
- **In an `Input`**, a button of each size is as tall as the input.
- **`ButtonGroup(..., size="mini")`** is `ui mini buttons`. Each member has the size, also with `attached="top"`.

## `LabeledButton`: a button and its label

```python
from fomantic_qt.button import LabeledButton

like = LabeledButton("Like", "2,048")                          # the label is at the right
votes = LabeledButton("Vote", "12", "primary", label_side="left")
notice = LabeledButton("Restart", "A new version is there", label_colour="orange", label_link=False)
like.clicked.connect(on_like)
```

`LabeledButton(text, label, variant, parent, *, label_side="right", label_colour=None,
label_link=True, icon=None, size="medium")` is `ui labeled button`. The parts are `button` (a `Button`) and `label_widget` (a basic
`Label`). `set_text()` and `set_label()` change the texts.

- **`label_side="left"`** is `ui left labeled button`. The label has the round corners at the left, and the
  button has them at the right. `label_side()` returns the side.
- **`label_colour="orange"`** is `ui basic orange label`: the text and the border have the colour. All colours
  of `Label` are possible. `set_label_colour(colour)` changes it, and `None` gives the usual colours.
- **`label_link=False`** is a label that is not a link. A click on it does nothing. By default, a click on the
  label emits `clicked`, as a click on the button does.
- **A wider widget.** The label keeps its width at its edge. The button takes the rest.
- **One pixel more at the left.** In CSS, the label has a margin of -1 px on both sides of the button. At the
  right, it overlaps the button. At the left, it is 1 px outside of the pair and overlaps nothing. A widget
  cannot paint outside of itself, so the left form is 1 px wider than the right form.
- **`icon="heart"`** is the icon of the button, as for `Button`. With no text, the button has the icon alone.
- **`size="mini"`** is `ui mini labeled button` with a `ui mini button` in it. The label has the font size of the
  button. The names are those of `Button`. `size_name` has the name.

### A label between two buttons

```python
pager = LabeledButton("", "1/3", icon="chevron left", label_link=False, size="mini")
forward = pager.add_button(icon="chevron right")
pager.button.setAccessibleName("Previous page")
forward.setAccessibleName("Next page")
pager.clicked.connect(previous_page)
forward.clicked.connect(next_page)

def show_page(page, pages):
    pager.set_label(f"{page}/{pages}")
    pager.button.setEnabled(page > 1)
    forward.setEnabled(page < pages)
```

`add_button(text="", variant="default", *, icon=None)` puts a second button on the other side of the label. It
returns a `Button` with the size of the pair. `second_button` is this button, or `None`.

- **Fomantic has no such example**, in its documentation and in its test pages. The joins are those of its CSS.
  The label covers the last pixel column of the button at its left (`.ui.labeled.button > .label`). The button at
  its right starts where the label ends, as in `ui left labeled button`. Only the outer corners are round.
- **Each button is a widget of its own.** It has its own `clicked`, its own state and its own accessible name. Each
  is one tab stop, and Tab goes from the left to the right.
- **`pager.clicked` is the signal of the first button.** By default, a click on the label emits it too. Use
  `label_link=False` when the label only shows something.
- **The label shows one line at each join.** A `basic` button at the right of the label has its own ring next to
  that line. Fomantic draws `ui left labeled button` with a basic button in the same way.
- **A wider widget.** The label keeps its width. The two buttons get equal parts of the rest.
- **Give the text of the second button to `add_button()`.** The pair does not learn of a later `setText()` on it.
  A later `set_icon()` with another icon is no problem, because each icon has the same width.
- A pair has one second button. A second call is a `ValueError`.

## `Button`: a label that is taller than the line box

The label of a button is not clipped to the line box. A line box is one em tall, and Lato needs
1.2 em. The tails of `g`, `p`, `q` and `y` were cut at every em, and most at a large em or at a
device pixel ratio of 1.5. The label now draws as in a browser. The button keeps its size.


Runtime dependencies: `PySide6-Essentials>=6.12` and `numpy`; Python 3.10 or later. The wheel
holds only `fomantic_qt/`: the code and the runtime assets under `fomantic_qt/assets/` (Lato as TrueType,
the Fomantic checkbox font, the divider line image), `fomantic_qt/icons/` (Phosphor) and
`fomantic_qt/noto/` (Noto emoji and flags), each with its licence text, plus `LICENSE` and
`NOTICE`. The harness, tests, scenarios and `reference/` are not packaged.

Build locally with `python -m build` (sdist and wheel into `dist/`).
