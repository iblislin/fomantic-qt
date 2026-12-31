# Changelog

## 0.29.0

New:

- **`Link` and `LinkText` are the `a` of Fomantic-UI (#97).** `Link` is a link alone. `LinkText` is a text with links
  in it, which wraps. The pointer is a hand, Tab goes to each link, Enter opens it, and a screen reader reads a link.
  Your program opens the target: connect `linkActivated(target)`. See "Links" in `docs/api.md`.
- **`contrib.underline_link.UnderlineLink` and `UnderlineLinkText` have the animated underline of the website
  fomantic-ui.com (#97).** The line grows from the middle in 0.2 s. It is not part of Fomantic-UI.

Changed:

- **No part of the library reads the setting of the system for less motion (#93).** Fomantic-UI 2.9.4 does not know
  the setting. Three effects read it until now. They run now with each value of the setting:
  `contrib.StripedProgress`, `Menu(glide=True)` and `Menu.set_item_mark(i, None, animate=True)`.
- **A program that needs less motion must not use these options when the setting is on.** Read the setting in the
  program. See "Less motion" in `docs/api.md`. The private functions `reduced_motion()` and `on_motion_change()`
  went away.

Corrected:

- **With subpixel antialiasing, the text of a `Message` does not change at the end of its fade (#117).** The text
  was grey during the fade. See `docs/api.md` for the components where it still is.

## 0.28.0

New:

- **`Button(..., size="mini")` has the sizes of Fomantic, `mini` to `massive` (#116).** The font, the padding and the
  icon change. The corner radius stays. The default is `medium`, and its pixels did not change.
  `LabeledButton` and `ButtonGroup` have the same parameter. See `docs/api.md`.
- **`LabeledButton.add_button()` puts a second button on the other side of the label (#116).** Use it for a control
  that turns pages: a button, a label with "1/3", and a button. Each button has its own signal and its own state.
- **`LabeledButton(..., icon="heart")` gives the button an icon (#116).** Without a text, the button has the icon
  alone.

## 0.27.0

New:

- **`LabeledButton(..., label_side="left")` is `ui left labeled button` (#113).** The label is at the left of the
  button. The default is the right side. See `docs/api.md`.
- **`LabeledButton` takes the colour of its label (#114).** Use `label_colour="orange"`, and
  `set_label_colour()` to change it at run time. `Label.set_colour()` is new too.
- **`LabeledButton(..., label_link=False)` has a label that is not a link (#114).** A click on the label does
  not emit `clicked`. The default did not change: a click on the label emits it.
- **`paint_checkbox()` and `checkbox_size()` paint a checkbox without a widget (#102).** Use them in an item
  delegate, for a table with many rows. All states of the pointer and the keyboard are there. See `docs/api.md`.
- **A list item can have a widget at its right or at its left (#109).** `ItemSpec("A text", right_floated=button)`
  is `right floated content` of Fomantic. The text goes round the widget. See `docs/api.md`.

Corrected:

- **Chinese text in a `Button` and in the label of a `Checkbox` is on the correct baseline (#99).** It was
  0.75 px too low at 14 px. The cause is the same as in `Input` (#96). Latin text and the sizes did not
  change. A program that compares pictures of Chinese buttons or checkboxes must make them again.
- **An open `Modal` has the keyboard, also after a click on its title or on the dimmer (#92).** No widget has
  the focus then, and Qt gave each key to the window behind the modal.
  - Escape closes the modal, and Tab goes into it. Of two modals, only the front one closes.
  - The window gets no key and no shortcut until the modal is gone. A shortcut of a widget in the modal works.
    A program that uses its own shortcut while a modal is open must put it into the modal.
  - `Flyout` had the same fault and has the same repair.
  - `blocking=False` did not change. `closable=False` did not change: Escape still closes the modal.
- **A closed `Dropdown` lets Escape through (#92).** Before, it accepted the key and did nothing. Now a modal
  round it closes.
- **A screen reader hears "mixed" for the dash of a `Checkbox` (#102).** Before, it heard "not checked". It also
  gets an event when the dash comes or goes.
- **A `Header` and an `IconHeader` are headings for a screen reader (#104).** The text is the name, and the sub
  header is the description. Before, they had no role, and a `Header` had no name. A name that the program gives
  has priority. `docs/api.md` lists the roles of the components that show text.
- **`toggle()` and `setChecked(True)` remove the dash of a `Checkbox` (#102).** The box is then checked, as after a
  click. Before, `isChecked()` was true and the dash stayed.
- **A page with a `Message` that has a content widget, or a rich or selectable text, is not laid out again each
  time it is shown (#108).** Now this occurs only when the content asks for another size than before. In a test, a
  page that came back had three `LayoutRequest` events. Now it has one, as with a plain message.
- **A disabled toggle of `paint_toggle()` is sharp at 125 % and 150 % (#102).** The pixels at 100 % and 200 % did
  not change.

Documentation:

- **`docs/api.md` says how to make a subclass with its own `style_now()` (#106).** Set the attributes that it needs
  before `super().__init__()`. The constructors of 14 classes call this method. The code did not change.

## 0.26.0

New:

- **The transition `glow` (#112).** The background lights up once and fades. `Transition(widget).animate("glow")`
  does it for a widget, and `Table.glow_row(row)` for one row of a table. See `examples/glow.py`.

## 0.25.1

Corrected:

- **A checked `Checkbox` does not end the program on Windows (#110).** Qt on Windows did not load the font
  of the check and the dash, because it was a WOFF file. The error came in a `paintEvent`, and the process
  ended. The font is now a TrueType file, `Checkbox.ttf`. Its glyphs are the same.
- **A font of the library that does not load raises no exception (#110).** The log has one line for the file,
  from the logger `fomantic_qt.fonts`. `Checkbox` then draws the check and the dash as paths, and a text has
  the font that Qt selects. An `Emoji` is empty. Before, `load_fonts()` raised a `RuntimeError`. The same is
  true for the picture of a `Flag`: the logger is `fomantic_qt.flag`, and the flag is empty.

## 0.25.0

New:

- **`icon.draw(painter, position, name, size, colour)` paints an icon that is sharp at each scale of the
  screen (#101).** Use it in a `paintEvent` of your own.
- **`Button(labeled=True)` does not need an icon at once (#100).** The labeled form starts when the button has
  an icon and a text. Before, `labeled=True` without an icon was a `ValueError`.
- **`Message(closable=True, focusable_close=True)` can be closed with the keyboard (#103).** Tab goes to the
  close icon, and Enter and Space close the message. A screen reader finds a button. `close_name` and
  `set_close_name()` give its name. The default is that of Fomantic: no key reaches the icon.
- **`Message.closeClicked` comes when the user closes the message with the icon (#103).** `closed` comes after the fade
  of 300 ms.

Corrected:

- **A `Button` with `labeled=True` that gets its text after its icon has the labeled form (#100).** Before,
  `Button("", icon="search", labeled=True)` and then `setText("Search")` gave a button without the darker
  square.
- **Icons are sharp on a screen with a scale of more than 100 % (#101).** Before, each component made the
  image of its icon for 100 %, and Qt enlarged it. This was so in 20 modules, for example `Button`, `Menu`,
  `Input`, `Message` and `IconHeader`. The place and the size of the icons did not change.
- **The text of `Nag`, `Toast` and `Shape` is sharp on a screen with a scale of more than 100 % (#101).**
  Before, it was never sharp there: these components painted themselves for 100 %, and Qt enlarged the
  picture.
- **Text that fades is sharp on a screen with a scale of more than 100 % (#101).** The cause was the same.
  - A disabled `Checkbox`, `Slider` and `Dropdown` were not sharp.
  - `Dimmer`, `Message`, `Modal`, `Popup`, the menu of a `Dropdown` and a page behind a `scale down` sidebar
    were not sharp during their animation.
- **The first title of a `Table(definition=True)` never has a frame, also in a narrow column.** In 0.24.0 the
  border of the table stayed on the left or on top at some widths of the column.
- **A page with an `Input` that has a button is not laid out again each time it is shown (#107).** Now this
  occurs only when a button changed its width while the page was hidden.
- **A subclass of `Segment` can have a `style_now()` that needs an attribute of the subclass.** In 0.24.0 the
  constructor of `Segment` called this method. The attribute did not exist at that time, and the result was
  an `AttributeError`. `DimmableSegment` had this fault before 0.24.0 too.

Changed:

- **`icon.weight_for()` and `icon.render()` select the thin or the regular glyph by the size in CSS px
  (#101).** Before, they used the physical pixels: an icon of 14 px was thin at 200 %. Now an icon has the
  same weight on each screen. At 100 % nothing changed.

## 0.24.0

New:

- **`Table(definition=True)` is `.ui.definition.table` (#94).** The first cell of a row names the row: it is
  bold and has a tint. It works with `celled`, `striped`, `compact`, `selectable` and the row states.
  `full_width_head=True`, `RowSpec(ignored=True)` and `RowSpec(definition=(2,))` are `thead.full-width`,
  `td.ignored` and `td.definition`. See `docs/api.md`.
- **`Table(head=False)` is a table without column titles (#94).**
- **`Segment(colour="red")` is `ui red segment` (#95).** It is a line of 2 px on top, in one of the 13 colours
  of Fomantic. `set_colour()` changes it at run time. The box is then 1 px taller, as in Fomantic.
- **`Header` and `IconHeader` have the 15 colours of Fomantic (#98).** `IconHeader(colour="red")` is
  `ui red icon header`: the text and the icon have the colour. `IconHeader` can also be disabled.
  `set_colour()` and `set_disabled()` change the look at run time.

Corrected:

- **The hover over an `active` row of a `striped selectable` table has its own colours (#94).** They are
  `#efefef` and a darker text, as in Fomantic. Before, the row did not change.
- **`Table.set_rows(rows, indents)` keeps all the values of a `RowSpec` (#94).** Before, a row with an indent
  lost `hidden`, `collapsible`, `expanded` and `summary`.
- **Chinese text in an `Input` is on the correct baseline (#96).** A Chinese placeholder was too low, and
  typed Chinese text was too high. The cause: Qt centres the line in the field, and a line with a fallback
  font is higher. Now the baseline is that of the main font, as in a browser. Latin text did not move. The
  height of the field is the same.
  - This is also so for `NumberInput`, `CalendarField`, `Search`, `FormField`, a `Dropdown` with a search
    box, and an input with a button.
  - Typed text with a glyph of a fallback font can be one device pixel away from the baseline, because Qt
    rounds the ascent of the line.
  - **What can change in your program:** the editor (`Input.field`) now has the vertical alignment
    `AlignTop`. The editor paints its placeholder itself, in the colour of its palette. `palette()` and
    `setPalette()` of the editor work as before from Python.

## 0.23.0

Changed:

- **A large box with an outer shadow is painted faster when its size changes (#88).** The library now draws the
  shadow from parts of a small image. It does not make an image of the full box for each new size. The pixels
  are the same.
- **An indeterminate `Progress` does not read the reduced motion setting of the system (#90).** Fomantic-UI
  2.9.4 does not know that setting, and this library does what Fomantic does. Since 0.15.0, the bar showed a
  still block with that setting. Now it moves, as in a browser. The glide and the dot of `Menu` and
  `contrib.StripedProgress` are not Fomantic's. They obey the setting as before.

Corrected:

- **A slot can ask a question and then drop the window (#86).** The process crashed when a slot ran an event
  loop, for example of a dialog, and then dropped the last reference to the window. This was so for five
  signals: `LabeledButton.clicked`, `State.textChanged`, `Popup.phaseChanged`, `Search.queried` and
  `Dimmer.phaseChanged`. It was also so for a text editor that takes itself out of a `Message`, `FormField`,
  `Modal` or `Popup` in its own signal, when the slot then ran an event loop.
- **A program does not crash when widgets beside an `Accordion` or a `FormField` with margins go (#91).** The
  component was in a layout that is in a different layout. The library read the items of the outer layout with
  `QLayout.itemAt()`, and PySide keeps such an item after Qt deletes it. A later object at the same address
  crashed the process. `Message` read the items in the same way. If your program calls `itemAt()` and then
  takes a widget out with `setParent(None)` or `deleteLater()`, it has the same problem. `takeAt()` does not.

## 0.22.0

New:

- **The screen sets the frame rate of an animation (#89).** The animation timer of Qt has steps of 16 ms on
  each screen. On a screen with 144 Hz, a picture then stays for two refreshes or for three. The new module
  `fomantic_qt.frames` uses the refresh rate divided by a whole number, with a maximum of 90 frames each
  second. `frame_rate()` and `screen_rate()` give the rate. `FrameAnimation` is a `QVariantAnimation` that
  runs at this rate. See `docs/api.md`.

Changed:

- **All the animations of the library run at this rate (#89).** They follow the widget to a different screen.
  A slow computer leaves frames out, and the animation still ends in its time. The sheen of `Progress` has a
  lower rate, about 30 frames each second.
- **What to do in your program:** change your own `QVariantAnimation` to a `FrameAnimation`. Until then, it
  keeps the 16 ms steps of Qt.
- **`fomantic_qt.testing.FrameClock` moves these animations too.** They continue after the `with` block.

## 0.21.1

Corrected:

- **An indeterminate `Progress` moves smoothly (#89).** Before, it had at most 30 frames each second. That
  limit was for the soft sheen of an `active` bar, but the moving block obeyed it too. Now the block has a
  frame at each tick of the animation timer of Qt, about 60 each second. The sheen alone keeps its limit.
- **The stripes of `StripedProgress` make no jumps (#89).** The same limit made steps of two pixels or more in
  a `fast` bar and on a screen with a scale of 2. Now the stripes move by one device pixel in each frame
  if the animation timer is fast enough.

## 0.21.0

**To upgrade from 0.20.0:**

- **A window without a reference goes at once (#77).** Before, a reference cycle kept most components on the
  screen until the garbage collector of Python ran. If your program shows a component as a window, keep a
  reference to it (`docs/api.md`, "Keep a reference to each window that you show").
- **This applies to each component without a parent.** For example, a `FormField` deletes its `control` when
  it goes. Keep the field, or put it in a layout, before you use the control.

New:

- **`fomantic_qt.testing` counts the work of an interaction (#84).** `WorkCounter` counts paints, painted
  pixels, layouts, resizes and calls of your methods. `FrameClock` moves each animation one frame at a
  time. A test then gets the same counts on a slow computer. The module uses only PySide6 and the standard
  library, and `import fomantic_qt` does not load it. See `docs/testing.md`.

Corrected:

- **Reference cycles are gone from the components (#77).** A component is deleted when its last reference
  goes. Before, the collector deleted it later, perhaps while Qt handled an event of it, and the process
  could crash. Three exceptions stay: a button with a `State`, a widget with a `Transition`, and a widget
  that refers to its own `Popup`.
- **`Icon`, `Emoji`, `Form`, `Tab` and `Toast` did not go at all when they were a window (#77).**
- **A widget that a component gives back can ask for that in its own signal (#77).** This applies to the
  content of `Message`, `Modal`, `Popup` and `Segment`, and to a label widget of `FormField`.
- **An application can drop its last reference to a window inside a signal of a component in it (#79).**
  Before, the process could crash, or an exception went back into Qt. This was so for most components
  with a signal, for example `textEdited` of an `Input` and `toggled` of a `Checkbox`. The window now
  lives until Qt is through with the event. Then it goes, as before.
  There is one exception (#86). A slot can run an event loop, for example a dialog, before it drops the
  window. The process can then still crash for five signals: `LabeledButton.clicked`, `State.textChanged`,
  `Popup.phaseChanged`, `Search.queried` and `Dimmer.phaseChanged`. The text editors are safe there.
- **A `Search` keeps the results of 100 terms.** Before, it kept the results of each term that the user
  typed, for as long as the widget existed. With `max_results=0` one term can hold the whole source.
- **The outer shadow of a large box costs less time (#82).** Before, the library blurred the full box for
  each new size. An animation of the height of a large box was thus slow. Now the library blurs a small
  box and repeats its edges. The pixels do not change.

Documents:

- **The first fade can stop a window that has many hidden pages (#83).** The cause is in Qt. `docs/api.md`,
  "Hidden pages: the first fade can stop the window", tells you how to prevent it.

For developers of this library:

- **Twelve mutations of the harness work again (#81).** A mutation that stops with an error of its own now
  prints `BROKEN` and the error. Before, it printed `SURVIVED`, or it was counted as caught.
- **The memory test does not fail by chance (#85).** The test reported a leak of a `Nag` or a `Shape` in some
  runs. No widget stayed in memory. The test counted two things that have a limit: the images of the
  shadows, and the threads that Qt uses to paint. It now removes both before it counts.

## 0.20.1

This release puts a limit on the memory that the shadows use. The API does not change.

Corrected:

- **The transitions of a shadow no longer use more and more memory.** The library kept the image of each
  outer shadow that it painted. A transition mixes a new shadow for each frame, so the number of images
  had no end. In a long test of an application, a dropdown added about 250 KB at each opening. The images
  now have a limit of 32 MB, or three times the size of the largest image if this is more. The library
  removes the image that it did not use for the longest time. A shadow that it paints again stays.

For developers of this library:

- **A busy machine does not change the Qt frames of tier 3 (#78).** The harness now stops the animations
  of a Qt component before it handles an event. Before, an animation could end in real time before the
  harness measured it. The component then failed, although it had no fault.

## 0.20.0

An application can now give all the animations its own curve, and change the curve and the duration of
single animations.

**To upgrade from 0.19.0:**

- **`configure(variables=...)` examines an easing.** Before, it accepted each text, and the first widget
  raised a `KeyError`. Now a text that is not an easing raises a `ValueError` in `configure`.
- `accordion.SETTINGS["slide_easing"]` is `"easeOutQuad"` (before: `"OutQuad"`), and
  `nag.SLIDE["easing"]` is `"easeOutQuad"` (before: a value of `QEasingCurve.Type`). The curves are the
  same.
- `button.easing_curve`, `button.EASINGS`, `reveal.curve` and `placeholder.shimmer_curve` are gone. They
  were copies of one function.

New:

- **`configure(easing="ease-in-out")` sets the default curve of the application.** It changes each
  animation of the library, except the movements that have no end and the two whose curve is the effect.
- **`configure(animations={"modal.box": "300ms ease"})` changes one animation, or all those of a
  component.** The value is a duration, an easing or both. `docs/api.md` lists the names of the 90
  animations.
- An easing in `variables` can be a `cubic-bezier(x1, y1, x2, y2)`. A duration can be in `ms` or in `s`.
- `variables` accepts the name `button`, for example `button.defaultEasing`. Before, only the name
  `tokens` had an effect.

Corrected:

- **Four animations did not follow their settings.** These are the slide of an accordion, the like link of
  a feed, the end of a toast (`toast.SETTINGS["closeEasing"]` is new), and the block of an indeterminate
  bar, which did not follow `progress.defaultEasing`.
- The variables `duration` and `easing` of `sidebar` and `flyout` have an effect now.

Not changed: without the new arguments, each animation has the curve and the duration that it had in
0.19.0. A test compares all 90.

## 0.19.0

An `Input` can now have a button that is attached to it, and there is a field to select a file or a folder.

**To upgrade from 0.18.0:**

- **Three attributes have new names (#74).** The old names hid a method of Qt.

  | Component | Old attribute | New attribute | The old name now |
  |---|---|---|---|
  | `Feed` | `size` | `size_name` | `QWidget.size()` |
  | `Comments` | `size` | `size_name` | `QWidget.size()` |
  | `StateButton` | `toggle` | `toggle_look` | `QAbstractButton.toggle()` |

  - Change each place that reads an old attribute as a value. Such a read does not raise. It gives the
    method, so `feed.size == "small"` is always `False` and `if button.toggle:` is always true.
  - A write to an old name raises an `AttributeError` that names the new attribute.
  - The arguments `size=` and `toggle=` of the constructors do not change.

New:

- **A button that is attached to an `Input` (#75, `ui action input`).** Use `Input(action=Button("Add"))` or
  `set_action(button, side)`. The button and the input look like one control, on the right or on the
  left. The button stays a normal `Button` with its signals. An `Input` without a button does not change.
- **`Input(icon=..., icon_side="left")`** puts the icon on the left (`ui left icon input`).
- **`contrib.file_path.FilePathField`, a field to select a file or a folder (#73).** The user selects the
  path with the dialog of the platform and does not type it. `validate` checks a path immediately.
  `set_problem()` shows a problem that a slow check found later, for example for a network drive.

Changed:

- **A widget that never moved has no animation (#69).** A component makes the animation of a transition
  when the transition runs for the first time. The time and the pixels of a transition do not change.
  Measured with 200 buttons: to build them takes 49 ms (before: 97 ms), and to delete them takes 4 ms
  (before: 18 ms).
- **To delete many animated widgets takes much less time (#69).** Before, the time for each deleted
  animation increased with the number of animations in the program. Measured: to delete 20,000
  animations takes 0.2 s (before: 7.5 s).
- **A `Table` with widget cells reads its rows less often (#76).** The layout around a table asks for its width
  many times. The table now asks its widget cells each time, and reads all its rows again only when a
  widget cell gives another width. A cell that changes its size hint and sends no event has the correct
  width, as before.

Repaired:

- **`feed.size()`, `comments.size()` and `button.toggle()` work as in Qt (#74).** Before, each call
  raised a `TypeError`. A `FormField` with a `Feed` or a `Comments` in its label row raised it in calls
  that Qt makes.

## 0.18.0

An application can now place a `Popup` itself and change the columns of a `Table` with public names only.

**To upgrade from 0.17.0:**

- The accessible name of a `Menu(selectable=True)` now ends with the place of the active item, for
  example "Audio, tab 2 of 3". If your code or your tests read `accessibleName()`, change them. To
  keep the text only, use `place_text="{text}"`.
- `Table.column_width(column)` raises an `IndexError` for a column that does not exist. Before, it
  returned `None`.
- A subclass of `Popup` that uses private names still works. Use the public names below, because a new
  version can change the private names.

New:

- **Public names for a subclass of `Popup` that places the popup (#72):** `target()`, `boundary()`,
  `measure(position)` and `find_place()`. A popup without overrides does not change.
- **A tooltip for a column title of a `Table`, and new columns in a table that exists (#70).**
  - `set_header_tooltip(column, text)` sets the tooltip of a column title. It stays when the rows change.
  - `header_rect(column)` gives the rect of a title, and `header_at(pos)` gives the column at a point.
  - `set_headers(titles, collapsing=None, *, rows=None, indents=None)` changes the columns and the rows in
    one layout. A widget that is also in the new rows stays and keeps the keyboard focus.
- **Home and End select the first and the last item of a selectable `Menu` (#71).** They work in
  horizontal and vertical menus.
- **A screen reader gets the place of the active item of a selectable `Menu` (#71).** `place_text`
  gives the words, so that an application can translate them.

Repaired:

- **In a `Table`, a column that does not exist changes nothing (#70).** `set_column_width`,
  `set_collapsing` and `Table(collapsing=...)` raise an `IndexError` for such a column. Before, the table
  kept the wrong number, and each later layout failed. A negative number is an error now too. Before, some
  negative numbers had a part of the effect on a column from the right.
- **A component without a size does not raise when it paints its shadow.** For example, a `Modal` can
  paint before a layout gives it a size. Before, `paintEvent` raised a `TypeError`, and an exception in
  `paintEvent` can crash the process.

For developers of this library:

- A memory test for each component (#69, `docs/memory.md`), rules and scans for the lifetime of Qt
  objects, and the rules of the contrib layer (`docs/contrib.md`).

## 0.17.0

This release repairs a crash and a program that did not end. It makes repaints cheaper in almost all
containers, and a vertical `Menu` can now be the tab column of an application.

**To upgrade from 0.16.0:**

- `popup.close()` hides a `Popup` immediately. To hide it with the fade-out, call `hide_popup()`.
- A stylesheet or a placeholder colour that you set on the text field of a `Search`, or on the text
  field that a `FormField` makes, has no effect now. Before, it changed the text field. To change the
  placeholder of a `FormField`, set the palette of the `FormField`.
- `widget.findChildren(QVariantAnimation)` does not find the animations of a component now. They are not
  children of the widget (see the first item).

Repaired:

- **An animation is not deleted while it runs its own frame (#60).** Before, the garbage collector of
  Python could delete a window during a frame of a transition in it. The process then crashed. This
  could occur only for a window that no variable referred to. A transition of an `Input` whose text field
  was deleted raised a `RuntimeError`. Now it stops.
- **An open `Popup` does not prevent `QApplication.quit()` (#68).** `quit()` stops at the first window
  that refuses to close, and an open popup with `top_level=True` refused. Now a `Popup` accepts each
  close event and hides immediately. Escape and a pointer that leaves start the fade-out as before.
  `show_popup()` returns `False` during a close event.
- **A `QLineEdit` rule of the application does not change `Search` or `FormField` (#67).** Before, the
  rule changed the text field of a `Search` and the text field that a `FormField` makes. Now they have
  the colours of the component. The text of this `FormField` field takes a new colour immediately,
  without a transition, as an `Input` in a form does. A control that you give to a `FormField` keeps
  its stylesheet.
- **A long error prompt in a `FormField` wraps (#28).** Before, it stayed on one line and the widget cut
  it. The field becomes taller, not wider. A word that is wider than the field, for example a path,
  breaks. `prompt_lines()` returns the lines.
- **`configure()` loads the bundled font when you name it (#28).** `families=["FQT Latin", ...]` now works
  without `load_fonts()`. The font loads with the first widget, not at import. This takes about 2 ms,
  one time.
- **A `Message(width=None)` does not wrap at its own size hint (#28).** Before, a message could take a
  second line when its width rounded down. A rich or selectable text did this more often. Its size hint
  can now be some px wider.

New:

- **A vertical `Menu` can be the tab column of an application (#33).** Each option is off by default, and a
  menu without them has the same pixels as before.
  - An item can have an icon. It is at the right end of the item, as in Fomantic. `icon_side="left"` puts
    it before the text. Before, an icon in a vertical menu raised a `ValueError`.
  - `width=None` follows the layout, `width="content"` is Fomantic's `compact`, and a number is a width in
    px. The default is 15rem, as before.
  - `ItemSpec(text, header=True)` is a header between groups. `set_item_hidden(i)` takes an item out of
    the menu. A header goes away when all the items of its group are hidden.
  - `set_item_mark(i, "blue")` shows a dot on an item. With `animate=True`, a removed dot fades out.
  - `selectable=True` makes the menu one Tab stop. Up and Down select an item, and so does a click. A
    screen reader gets the text of the active item. `activeChanged` reports the new item.
  - `glide=True` moves the box of the active item to the new item in 300 ms. The glide and the fade do not
    run in a hidden window or with the reduced motion setting.
- **`tools/measure_synth_bold.py` measures the bold that the library makes (#28).** Nobody has measured it on
  Windows or macOS yet.

Faster:

- **Almost all containers paint only the part that Qt asks for (#53).** Before, an active progress bar on
  top of a container made it paint all its items for each frame. The cost does not increase with the
  number of items now. This is true for `Cards`, `Feed`, `Comments`, `Items`, `List`, `Grid`, `Menu`,
  `Steps`, `Breadcrumb`, `Container`, `Header`, `Rating`, `Slider`, `Image`, `Placeholder` and `Toast`. It is
  also true for `Popup`, `Flyout`, `Calendar`, the open menu of a `Dropdown` and the results of a `Search`.
- **An endless animation does not run on a page that was never shown (#53).** Before, a loading button or an
  active progress bar on such a page ran until the application closed. It starts when the page is shown.
- **A loading `Form` repaints only its ring, and a loading `Emoji` keeps its outline (#53).** The pixels are
  the same as before.
- **The question for a size is cheaper for more components (#54).** `Accordion`, `Container`, `Divider`, `Emoji`,
  `Flag`, `List`, `Menu`, `Tab`, a `Dropdown` with a label, the inline fields of a `Form` and `DownloadRow` parse
  no colour and measure no text again for it.
- **A setter that gets the value it has does nothing (#54).** This is now true for `Label.set_text()`, the
  setters of `LabeledButton`, `FormField.set_error()` and `Dropdown.set_items()`. Before, each call started
  a new layout of all the parents.

Documentation: `docs/api.md` describes a known difference for bold text (#28). When the first family has no
Bold, Qt uses the Regular of the later families too.

## 0.16.0

This release repairs the colours of an `Input` and the sizes of a `Table`. It makes the size hints of
all components cheaper, and adds a progress bar with moving stripes.

**To upgrade from 0.15.0:** a `Table` with `width=None` and a `collapsing` column, or a column with a
width of its own, reports a larger minimum width. This is the width that it needs. Remove a
correction that your application makes for the height or for the minimum width of a `Table`.

- **`contrib.striped_progress.StripedProgress` is a progress bar with moving diagonal stripes (#57).**
  It is the core `Progress` with stripes on its bar. It works with a percentage and, with
  `indeterminate=True`, without one. Fomantic has no such bar, so the widget is in `contrib`. The
  stripes stand still with the reduced motion setting. A bar without a percentage then shows a still
  block in the middle of the track. The success and error states have no stripes.
- **`Progress.set_active()` starts and stops the sheen.** Before, an application had to set `active`
  and to call the private `_sync_sheen()`. This name stays, but use `set_active()`.
- **`margins` is an attribute in all components (#63).** Before, it was a method in `Checkbox` and a
  tuple in the other components. `toggle.margins()` continues to work. A class of an application that
  has `margins` as a method continues to work too, now also in front of a `BoxWidget`.
- **A `paintEvent` that raises ends its `QPainter` (#61).** Before, the painter stayed open. Qt then
  printed errors, and the process could crash later. The exception is reported as before.
- **The question for a size is cheaper (#62).** `Progress`, `CenteredProgress`, `Checkbox`, `Segment`,
  `Icon` and `Text` keep the answer, and parse no colour and measure no text for it. One question to a
  `Progress` with a label takes 17 µs and not 77 µs, and one to a `Checkbox` 21 µs and not 53 µs. The
  other components are faster too, because the name of the font is no import at each question.
- **An `Input` has its colours before its first focus (#66).** Since 0.12.0, the text of an `Input` or a
  `NumberInput` was painted black from the first show, also in an error field, and the placeholder
  was too dark until the first focus. Now the text and the placeholder have the colours of Fomantic
  at once: normal, error, focus and disabled.
- **A `Table` that follows its container has one fixed height (#64).** Before, a layout inside a layout
  could make its minimum height larger than its maximum height. A layout then put the next widget over
  the last rows of the table.
- **`Table.min_layout_width()` counts the `collapsing` columns and the column widths (#65).**
  `natural_width()` and `minimumSizeHint()` do too. Before, a table reported a minimum width that was
  too small, and its last column was cut.
- **A `Container` with a text of one or two words works.** Before, its size hint raised an
  `IndexError`. A `Table` without a column, `Steps` without a step and `Items` without an item raise a
  clear `ValueError`.

## 0.15.0

This release adds the indeterminate state of `Progress`. It makes a `Table` follow the size of its
widget cells, and it lines up the controls of a `FormField`.

**To upgrade from 0.14.1:** a `FormField` with a `Dropdown`, a `Slider`, an `Accordion`, a `Menu`, a
`Tab` or a toggle as its control moves this control 3 to 8 px to the left. The field is 4 to 16 px
less tall. Remove a correction that your application makes for this.

- **`Progress` has the indeterminate state, for a task that gives no percentage (#56).**
  `Progress(indeterminate=True)` starts it with `pulsating`, the default animation of Fomantic. The
  names `sliding`, `swinging` and `filling` select the other three. `set_indeterminate(name)` starts
  it on a bar that exists. `set_indeterminate(None)` goes back to the last percentage. `speed` is
  `"default"` (2 s), `"slow"` (4 s) or `"fast"` (1 s). `text` is the text in the middle of the bar.
  The keyframes are those of progress.css, and the harness compares 10 frames of each variant with
  Chromium.
- **An indeterminate bar claims no percentage.** `percent_text()` is empty, and `CenteredProgress`
  draws no percentage.
- **An indeterminate bar obeys the reduced motion setting of the system.** It then shows a still block
  in the middle of the track. It follows a change of the setting immediately.
- **One difference from Fomantic:** a `sliding`, `swinging` or `filling` bar without a colour has a
  grey block. In Fomantic 2.9.4 this block has no background, so the browser shows an empty track.
- **A `Table` makes a new layout when a widget cell changes its size (#58).** Before, a button that
  lost its text kept its old width, and its column did too, until the window changed its size. Now
  the table compares the size hints of its widget cells when one of them calls `updateGeometry()`.
  A new size makes one layout for all the changes in one turn of the event loop. The same sizes make
  none, so a download that reports its progress causes no layout. The table sees a change in a hidden
  table, or in a closed group, when it is shown again.
- **A hidden widget cell takes no place in a `Table` (#58).** This is CSS `display: none`: the cell
  stays, but it is empty, and its column can become narrower. This is now also true for a `Block`.
  Use `QSizePolicy.setRetainSizeWhenHidden(True)` to keep the place.
- **The layout of a `Table` with widget cells is cheaper.** One layout asks each widget cell for its
  size one time. Before, it asked three times or more. For 24 rows with a button and a state, one
  layout takes 18 ms and not 33 ms.
- **A `Button` keeps its size hint (#59).** Before, each call resolved the colours two times and
  measured the text two times. Now a call without a change does neither. A new text, icon, font,
  variant or menu gives a new size hint. The check of a table with 24 buttons takes 3.5 ms and not
  8.7 ms.
- **A `FormField` lines up a control by its box, and cuts no ink (#55).** A toggle paints its knob
  outside its box, and a dropdown paints a shadow there. Before, a toggle was 3 px to the right of
  the inputs, a dropdown was 6 px to the right, and their fields were taller. A toggle in the label
  row lost 1 px at its top. Now the box is in line with the inputs, and the field has room for the
  ink. In a layout, this room hangs over the space around the field, and the size hint does not count
  it. Keep some space around the field: 3 px for a toggle, 6 px for a dropdown.
- **`ink_margins()` tells a `FormField` which part of a control is ink (#55).** `Checkbox`,
  `Dropdown`, `Slider`, `Accordion`, `Menu`, `Tab` and `FormField` have it. Add it to your own
  control when the control paints outside its box.
- **A window with a focused field can be destroyed without an exception or a crash (#60).** Qt sends
  events to a widget while it destroys the widget. The event filters of `Input`, `Search`,
  `FormField` and `Form` then used objects that did not exist, and raised an exception. They ignore
  such events now, and so do the event handlers of 14 more components.
- **Python can collect a window that the application shows but does not refer to.** If this occurred
  in the focus handler of a field, the application crashed. The field now holds its window for that
  time. An application must refer to each window that it shows; see `docs/api.md`.

## 0.14.1

This release makes animated widgets and the layout of forms cheaper. The sizes and the full picture of
each component are the same as before.

- **A page with many `FormField` widgets is laid out much faster.** A layout asks each widget for its
  size many times. Before, each question to a field resolved all its colours and measured its label
  again. Now a question about the size of a `FormField`, a `Header`, a `Label` or an `Input` reads
  only lengths, and the library keeps the measurement of a text. To show a page of 16 fields again
  makes 8 styles and not 7110.

- **A widget paints only the part that Qt asks for.** An active progress bar repaints many times a
  second, and Qt then repaints each widget under it. Before, a `Table` drew all its rows each time.
  Now it draws only the header, the rows and the cells that the part shows. For a table of 40 rows,
  one such repaint takes 0.08 ms and not 4.8 ms. `Segment`, `FormField`, `Message`, `Accordion` and
  the box of a `Modal` also skip the text and the borders outside the part.
- **`Progress` asks for fewer repaints.** The sheen has at most 30 frames each second, and it
  repaints only the bar. A new value causes a repaint only when it changes the picture. Before, the
  width transition of a slow download repainted the widget about 60 times each second, but the bar
  did not move. `CenteredProgress` and `DownloadRow` have the same behaviour.
- **An endless animation stops when its widget is not on the screen.** This applies to a hidden
  widget, to a page behind another tab and to a minimised window. The animation continues from the
  same position when the widget is visible again. The components are `Progress`, `Loader`,
  `Placeholder`, `Search`, `Form` and a loading `Button`. `Icon` had this behaviour before.

## 0.14.0

- **`Segment(flush=True)`: the widget is the border box (#52).** A segment has room for its shadow
  and its pages on every side, 18 px each, so an attached segment could not sit flush under the
  buttons of a `top attached` group. With `flush=True` the room is what the segment's shadow draws
  outside its box, measured on a painted box: none for a `top` attached segment, 2 px under a
  `bottom` attached one, none at the sides. `box_rect()` starts at the widget's corner, so its
  edges are the edges of the group above it (Chromium: a 402 x 36 group, then a 402 x 49 segment
  that follows it). A stacked segment cannot be flush. `shadow_reach(shadows)` gives the room. The
  default is the same as before.
- **`Input` can have a label on each side, and the icon of a label can be a `QIcon` (#51).**
  `Input(label=..., right_label="kg")` is Fomantic's `.ui.right.labeled.input` with a label as its
  first and its last child. The input has square corners and a clear border on both sides, and the
  focus colour on both when it has the focus. `right_label_basic=True` makes the last label a
  `.basic` one. `label_icon` takes a Fomantic icon name, a `QIcon` or a `QPixmap`: the application's
  own icon is drawn 1:1 on the device's physical pixels in a 1 em square, so a coloured icon keeps
  the weight of its strokes. `right_label_rect()`, `right_label_width()` and `has_right_label()`
  are new.
- **`Input.set_label()`, `set_label_icon()` and `set_right_label()` change the labels in place
  (#51).** `set_label_icon` takes an icon name, a `QIcon` or a `QPixmap`, and `None` removes a
  label. The corners, the size hint and the picture follow.
- **A labeled `Input` in the `error` state draws the labels' error border (#51).** For one label or
  two, a label has a 1 px border of the error colour on top, at the bottom and on its outer side, as
  `.ui.labeled.input.error > .ui.label` has in Chromium. It makes the label 1 px wider and moves its
  text and icon 1 px right and down. A basic last label keeps its own grey left border. Before, the
  labels had no border in the `error` state.

## 0.13.0

- **A disabled `FormField` has Fomantic's disabled look (#50).** `.ui.form .disabled.field` fades
  the field to 0.45, and its label once more, so the label, its `*` mark and the label widgets are
  at 0.2025 (read in Chromium). Its own input and the prompt are at 0.45. A wrapped control keeps
  its own disabled look: nothing fades it a second time. Nothing in the field takes the pointer or
  the keys.
- **`FormField` follows a later change of its control's or label widgets' size (#49).** A control
  that changes its size hint or its height for width later (a child added, buttons that wrap, a
  call of `updateGeometry()`) now reaches the layout above the field. Before, the field's own
  `sizeHint()` was right and the parent layout kept the old height. The same holds for a widget in
  the label row.
- **`FormField.add_label_widget(widget, where="after" | "end")` puts widgets in the label row
  (#47).** `"after"` follows the label's text (a badge), `"end"` sits at the right end of the row (a
  companion control). The text wraps in the width that the end widgets leave. The `"after"` widgets
  sit on the text's baseline and make the row as tall as the tallest of them, as inline content of a
  `<label>` does in Chromium; an `"end"` widget floats at the top of the row, as in Chromium (a basic label after "Name": 38, 0, 89 x 26 px, the input
  at 30 px). `label_rect()` stays the text. `remove_label_widget()` and `label_widgets()` are new,
  and so is `baseline()` on `Label` and `Checkbox`.
- **`FormField` uses `heightForWidth` of its control (#48).** A control whose height depends on its
  width (buttons that wrap under the input in a narrow row) is as tall as `heightForWidth()` of the
  width it gets, in `input_rect()`, `sizeHint()` and the field's own `heightForWidth()`. The field
  reports `hasHeightForWidth()` for such a control, also with a fixed `width`, and a layout may
  make it as narrow as the control's `minimumSizeHint()`.
- **`FormField(label=None)` is a field without a label (#46).** This is `.field > .ui.checkbox`:
  there is no label block and no gap above the control. `label_lines()` is `[]`, `label_rect()` is
  empty, and `has_label()` is false. `label=""` still keeps its empty line, as before.

## 0.12.0

- **`Checkbox(variant="toggle")` no longer cuts its knob and its shadow (#45).** Fomantic's knob
  starts 0.05rem left of the lane and has a `0 1px 2px` shadow, and a browser shows all of it. A
  widget cannot paint outside its rectangle, so the toggle now holds an ink margin inside its
  geometry: `margins()` gives (top, right, bottom, left), 1, 0, 3 and 3 px at em 14 (1, 0, 4, 3 at
  em 17). The label box, the lane, the knob and the text keep their places relative to each other.
  The widget is that margin larger than before. `box_rect()` is the label box, and
  `toggle_ink_margins()` gives the same numbers without a widget. A press in the margin does not
  toggle. A plain checkbox has no margin.
- **`Dropdown(label=..., label_icon=..., label_side=...)` joins a label to the box (#41).** This is
  Fomantic's `.ui.labeled.input` (and `.ui.right.labeled.input`) around a dropdown. The label has
  the look of the `Input` label. The box has square corners and no border on the label side, in
  every state. The menu is as wide as the box and starts at its edge.
- **`Dropdown(clearable=True)` is `.ui.clearable.dropdown`.** A clear icon shows when the box has a
  value. A click on it empties the box and the typed text, and emits `changed("")`. `clear()` does
  the same from code. Fomantic has no key that clears a single selection, so the port has none.
- **`Dropdown.set_label(text)` and `set_label_icon(name)` change the label in place.**
- **The maximum height of a scrolling or search menu follows the screen's width, not the
  window's.** Fomantic's media queries read the viewport, and a desktop program has none. A narrow
  dialog on a 1920 px screen now gets 8 rows. `viewport_width=px` (and `set_viewport_width`) picks
  the tier yourself.
- **`Dropdown(search=True)` is `.ui.search.selection.dropdown` (#42).** A text editor in the box
  filters the items while the user types, to the items whose text or value contain the text, in any
  case. Typing opens the menu, and the first result is highlighted. Enter chooses it, Escape closes
  the menu, and leaving the box clears the text (with `allow_additions` the text stays, as in
  Fomantic). Up and Down move the highlight and choose the item.
  A text that matches nothing shows `No results found.`. The menu has the maximum height of
  Fomantic's search menu. `search_text()` and `is_typing()` read the editor, and the editor ignores an
  application stylesheet (#44).
- **`Dropdown(allow_additions=True)` offers the typed text as a new item (#42).** The first row is
  `Add <b>text</b>`, highlighted. Enter or a click adds the text as an item and chooses it.
  Leaving the box or pressing Escape keeps the typed text. `add_on_blur=True` is an extension that
  Fomantic does not have: it makes the typed text the value when the box loses the focus.
  `add_item(text, value)` adds an item.
- **The caret of `Dropdown` is the solid down triangle of Fomantic's `Dropdown` font.** It has the
  position and the size that Chromium gives it. `Button` with a menu already drew this triangle,
  and both use the same code.
- **`Dropdown` has a scrolling menu with a maximum height (#40).** `Dropdown(scrolling=True)` is
  `.ui.scrolling.dropdown`: the menu is no taller than Fomantic's `max-height` for the width of the
  window (8.01, 10.69, 16.03 or 21.37 rem), and the items scroll with the wheel, the arrow keys
  and a 10 px scroll bar as site.css draws it. The items have no top border. Opening the menu
  scrolls the chosen item to the top, as the module does. `max_menu_height=px` sets the height
  itself. Without these arguments the menu is as tall as its items, as before.
- **`Dropdown` opens upward when there is no room below (#40).** `direction="auto"` (the default)
  puts the menu above the box when it does not fit below and fits above, or when there is more room
  above. The radii, the borders and the shadows flip as in `.ui.upward.selection.dropdown`. The menu
  is never taller than the room on its side, so it stays inside the window (and scrolls).
  `direction="downward"` and `"upward"` choose the side.
- **`Dropdown` items can be disabled, hidden and have a tooltip (#43).** `DropdownItem(text, value,
  disabled, hidden, tooltip)` is an item. `set_item_disabled(value, disabled, tooltip)`,
  `set_item_hidden(value, hidden)` and `set_item_tooltip(value, text)` change one. A disabled item is
  `.disabled.item`: faded to 0.45, skipped by the arrow keys, no hover and no click. Its tooltip says
  why. A hidden item is not in the menu.
- **`Dropdown.set_items(items, value=None)` replaces the items of a dropdown that exists (#43).**
  The widget, its focus, its menu and its place in a layout stay. The chosen value stays when an
  item has it still.
- **`Dropdown` has the `error` state (#43).** `Dropdown(error=True)` and `set_error(bool)`. The
  fill, the border and the text are the colours of `.ui.selection.dropdown.error`, as Chromium
  reads them.
- **`Dropdown` has type-ahead (#43).** A letter key chooses the next item that starts with it,
  open or closed, as the `selectedLetter` of the module does.
- **`Input` ignores an application stylesheet (#44).** The editor of an `Input` (and of a
  `NumberInput`) has a stylesheet of its own that sets its border, background, padding, margin,
  minimum size, font and colours. A `QLineEdit` rule of the application no longer draws a second
  box inside the input or moves the text. The colours are the editor's palette, so the states
  look as before.

## 0.11.0

- **`Button.set_icon(name)` changes the icon of a button that exists (#39).** The result is the
  button that `Button(..., icon=name)` makes. `None` removes the icon.
- **`Button` has a `red` variant (#39).** It is `.ui.red.button`: `#db2828`, with its hover, focus
  and down shades. `Toast` actions can be red.
- **`Button.set_active` works on `primary` and `red` buttons (#39).** An active primary button is
  `#1279c6` and an active red one `#d41515`, in every state, as in Fomantic.
- **`Button(circular=True)` is a circle or a pill (#39).** It is `.ui.circular.button`. An icon
  button is a 36 px circle at the default root em.
- **`Button.set_menu(menu)` attaches a `QMenu` (#39).** A press opens the menu under the button,
  and a caret follows the text. The caret is the solid triangle of Fomantic's `Dropdown` font in
  a box of 1 em of its own size, as Chromium measures it for `.ui.dropdown.button`.

## 0.10.0

- **`Message` can hold a widget (#37).** `Message(..., content=widget)` and `set_content(widget)`
  put a widget inside the box, under the text, for example a row of buttons. The message uses the
  `heightForWidth()` or the size hint of the widget. It lays itself out again when the widget is
  shown or hidden or changes its size. A hidden widget has no place.
- **`Message` draws rich and selectable text (#37).** `text_format="rich"` allows links and bold.
  `selectable=True` lets the user select and copy the text. `open_links=False` makes the message
  emit `linkActivated(str)` and open nothing. The names and the meaning are those of `Modal`. The
  defaults keep the painted text and the pixels of 0.9.0. A label breaks a word that is wider than
  its line, such as a file path.
- **`Loader` can show several lines and change its text (#38).** A newline in the text starts a
  new line, and each line is centred under the ring. `Loader.set_text(text)` changes the text in
  place and does not restart the rotation. A text of one line looks as before.
- **`Modal` and `Message` share the code of the label that draws rich text.** The link colour,
  the escape of plain text and the flags of the label are the same in both.

## 0.9.0

- **`Modal` can hold a widget (#34).** `Modal(..., content=widget)` and `set_content(widget)` put
  a widget under the text, for example a form or a list of choices. Tab goes through the
  focusable widgets of the content, and then through the actions. The first stop takes the focus
  when the modal is open, as the `autofocus` of modal.js does. `default_button` chooses an action
  for the focus instead.
- **`Modal` draws rich and selectable text (#34).** `text_format="rich"` allows links and bold.
  `selectable=True` lets the user select and copy the text, for example an error message.
  `open_links=False` makes the modal emit `linkActivated(str)` and open nothing.
- **`Modal` changes after it exists (#34).** `set_title`, `set_text`, `add_button` and
  `set_button_visible` change the header, the text and the actions of a modal that is open. The
  modal lays itself out again at once.
- **`Modal` scrolls a tall content area (#34).** The whole modal is at most 80% of the height of
  its parent. A content area that is taller scrolls, and the header and the actions stay in view.
  `scrolling=False` turns this off.
- **`Modal` can stop blocking (#34).** `blocking=False` draws no dimmer, does not trap the focus,
  and lets the mouse reach the window outside the box. `dimmer=False` draws only the box.
- **`Modal` has options for what Fomantic fixes (#34).** `closable=False` keeps the modal open on a
  click on the dimmer (the default is Fomantic's `True`). `duration` sets the time of the scale
  and the fade in ms (the default is 500). `width_follows_em=True` makes the width follow
  `configure(em_px=...)`. `hard_breaks` and `overflow_wrap` set how a painted text breaks.
  `box_size()` returns the size of the box.
- **`Modal.phaseChanged` emits `in` before `shown`.** With a duration of 0 the signals came in
  the other order.
- **`Button` does not clip its label (#35).** The text was clipped to a line box of one em, and
  Lato needs 1.2 em. The tails of `g`, `p`, `q` and `y` were cut, most at a large root em or at a
  device pixel ratio of 1.5. The label now draws as in a browser, and the button keeps its size.
- **`Checkbox` is as wide as its label (#36).** The widget measured the label with full-hinting
  (integer) advances, as Chromium does, but it paints the label with no hinting. At a root em
  that is not 14 px, the painted label could be up to 3 px wider than the widget, and the last
  glyph was cut. The width is now the wider of the two advances, rounded up. At the default root
  em the widget has the same width as before.

## 0.8.1

- **`Checkbox` emits `toggled` for a click and for a key (#27).** A click, Space and Enter changed
  the state but did not emit `toggled(bool)`. Only `stateChanged(int)` fired. Now `toggled` fires
  once for each change of `isChecked()`, from a click, a key, `setChecked` or `setCheckState`.
  `stateChanged` also fires once for each change of the state. A change between unchecked and
  indeterminate emits `stateChanged` only, because `isChecked()` does not change. When a slot of
  `toggled` runs, `checkState()` already has the new value.
- **`Checkbox` is as tall as its label (#27).** The box has a height of 17 px (a toggle lane,
  21 px), and a label that was taller than the box lost its top and bottom. This happens at a
  larger root em (`configure(em_px=...)`) or with a tall font, for example a CJK font. The
  widget now grows to the height of one line of its text, and the box stays in the middle. The
  toggle lane now rounds its height up, so a lane of 25.5 px is not cut. A label of the
  default size, and a widget without text, keep their size.

## 0.8.0

- **`DownloadRow`'s Cancel button is the grey default button.** It was the `basic` (white outline)
  button. Grey is the usual look of a cancel action in Fomantic. New: `cancel_variant="basic"` gives
  the old look back. The Retry button stays `primary`.
- **`DownloadRow`'s text line is bold, as Fomantic's progress label.** The line of the normal
  form follows the variable `progress.labelFontWeight`. The default is `bold`. An application
  sets `normal` with `configure(variables={"progress.labelFontWeight": "normal"})`. The centred
  percentage follows `progress.progressFontWeight` in the same way. The compact line stays
  regular. New: `progress.label_font_weight()`.
- **`configure(variables=...)` changes theme variables.** An application can now do what a
  Fomantic theme does in a `<component>.variables` file. Example:
  `configure(variables={"progress.labelFontWeight": "normal"})`. A name is
  `<component>.<variable>`. The value must have the form of the default (a weight, a length, a
  colour). An unknown component, an unknown variable or a value of another form raises an error.
  The call must come before the first widget, as for `em_px`.
- **`DownloadRow` centres its text line under the bar.** The line was at the left edge. In the
  normal form it is now centred, as Fomantic's `.ui.progress > .label` is. This applies to both
  values of `percent_position`. A text wider than the row starts at the left edge. The compact
  form does not change.
- **`Table` has collapsible rows.** A collapsible row is a group title row (one `Span` over every
  column) with `RowSpec(..., collapsible=True)`. It opens and closes the rows under it in the same
  table. The behaviour is the accordion's: the chevron, the summary, the 350 ms slide and the
  keyboard focus. The rows above the group do not move during the slide. New: `open_group`,
  `close_group`, `toggle_group`, `group_phase`, `group_open`, `group_rows`, `groups`,
  `set_summary`, `summary`, `focused_group`, `group_animation` and the signal `groupClicked(int)`.
  This is the opt-in deviation `table-collapsible-rows`.
- **`Table` takes column widths from the application.** `Table(..., collapsing=(...))` is
  Fomantic's `collapsing` column: its text is on one line and the column gets no excess width.
  `set_column_width(column, px)` gives a column a minimum width in px, for example to align a
  column in two tables.
- **`Table(..., overflow_wrap="anywhere")`** is CSS `overflow-wrap: anywhere` on the cells. A long
  file path can break, so the table can be narrower.
- **`Table` has block cells.** `Block(widget)` is a widget cell that fills its cell. It can be
  narrower than its size hint, and its height follows its width (CSS `display: block`).
- **`Table` has hidden rows.** `set_row_hidden(row, True)` is CSS `display: none` on the row. The
  table keeps the cells and hides their widgets.
- **`Table.cell_at(pos)` and `Table.cell_rect(row, column)`** find the cell at a point.
- `RowSpec` has the new fields `hidden`, `collapsible`, `expanded` and `summary`. `set_text` keeps
  them.
- **A release checks its milestone.** The `publish` workflow has a new first job,
  `milestone-gate`. It fails the run if the milestone with the title of the version (`v0.8.0`
  gives `0.8.0`) has an open issue. It warns if no milestone has that title. It skips a
  pre-release. The last job closes the milestone after the release is published. See
  `docs/releasing.md` and `tools/release_milestone.py`.

## 0.7.0

- **`Accordion` takes a widget as an item's content** (#29). `Accordion([("Older", widget)])`:
  the widget is placed at the content's padding, its height drives the slide, it is clipped and
  faded with the text's tracks, hidden (no focus, no tab stop) while closed, and follows the
  accordion's width and its own size hint. `sizeHint()` / `heightForWidth()` report the animated
  height so a parent layout reflows. New: `Accordion(width=None)` (the layout's width),
  `open(i, animate=False)`, `content_widget(i)`. Text contents paint as before.
  Opt-in additions, off by default: `icon="name"` for the title icon (same 90 degree turn), a
  summary on the title row (`(title, content, summary)`, `set_summary(i, text)`, elided), and
  `focusable_titles=True` (Tab per title, Enter / Space toggle, a focus ring; deviation
  `accordion-focusable-titles`).

## 0.6.0

- **`DownloadRow(percent_position="center")`: the percentage in the middle of the track** (#26).
  New `contrib.centered_progress.CenteredProgress`, the core `Progress` with its percentage
  centred on the whole track at a fixed position (every digit in a cell of the widest digit) and
  drawn twice at the same place, white on the bar and the core's dark text on the rest of the
  track, so it changes colour exactly where the bar passes, in the middle of a digit too. The
  clips follow the animated width and the rounded end and share one edge on a whole device pixel
  (no pixel is drawn by both, at a ratio of 1.5 too). White is used on every colour, success and
  error but yellow and olive (contrast 1.70 and 1.81), which keep the dark text. The default
  (`"end"`) is the core's bar, unchanged; the compact row ignores the option.
- **`Header`, the label of a `FormField` and the cells of a `Table` wrap** (#21). With `width=None`
  a long text forced the window as wide as its one line; now a layout can make the widget as
  narrow as its widest word (`minimumSizeHint()`), and it grows taller. It wraps as `Message`
  does: at spaces, between CJK characters, with kinsoku. A header's text beside an icon wraps in
  what the icon leaves, the `*` of a required field has a line of its own when it does not fit,
  and a table shares its width out as a browser's automatic table layout does, between every
  column's min-content and max-content width (column widths equal to Chromium's to 1/64 px in the
  new harness components `header-narrow`, `form-field-narrow` and `table-narrow`). New:
  `header.content_widths()`, `table.column_widths()`, `FormField.label_lines()`.
  **What changes for an application**:
  - A window that could not be narrower than such a text now can be, and a layout short of room
    takes it from these widgets first. Where the old width was wanted, set it
    (`setMinimumWidth(widget.sizeHint().width())`). A field keeps the width of its input as its
    minimum, as before, so one with a short label does not change.
  - With a fixed `width=`, a header or a label too long for it wraps and the widget is taller; it
    was cut off at the edge. `Table(width=...)` narrower than its texts wraps them, and below its
    widest words it is as wide as those; it raised a `ValueError`.
  - Text that fits looks as it did. Three corrections show without any wrapping: a standalone
    `Header(sub=True, width=None)` is as wide as its uppercase text (it was measured in lower
    case), a required field's `*` counts in the width of its label, and a table with spans of two
    and of three columns gives way to the narrow ones first, as Chromium does. Widget cells
    passed to `Table(...)` itself, not by `set_rows()`, count in its first layout.
  - A `Button` keeps its label on one line, as before.
- **Bold text in a face with no Bold is as wide as in the browser** (#22). When the face that has
  the characters has no Bold (Droid Sans Fallback, WenQuanYi Zen Hei), Qt makes one and adds the
  extra weight to the width of every glyph: `新` at 14 px measured 15 px. Chromium keeps the
  regular width, and so does the library now, in every text it measures (`_box.text_width`, and
  `Button`, which measured its own): a `Button("新增文件")` is 98 px wide, not 102, and wrapped bold
  lines break where the browser breaks them. **What changes for an application**: on a system
  whose CJK face has no Bold, bold CJK texts are 1 px per character narrower (2 px from 36 px
  up). With a real Bold (Noto Sans CJK, Source Han Sans) nothing changes.
- **Bold text in a face with no Bold is bold at every size, and as bold as in the browser** (#23).
  It was painted regular weight at a fractional font size (after `configure(em_px=15)`, most
  em-derived sizes), and at any size whose glyphs are larger than 64 device px (a 36 px header on
  a 2x display): Qt draws those from the outlines, without the weight it makes for the others.
  The library now paints such a glyph itself, the way Chromium does (the regular outline under a
  pen of 1/24 to 1/32 of the size, centred, on a whole device px), at whole sizes too: there Qt's
  own bold sat up to 1 px up and to the right of the browser's. **What changes for an
  application**: the pixels of bold CJK text on a system whose CJK face has no Bold. Regular text
  and text in a face with a real Bold are drawn exactly as before.
- **`Progress(color=...)`: the 15 coloured bars** (#25). `ui primary progress`, `ui blue progress`
  and the rest of progress.css's colours (`progress.COLOURS`: primary, secondary, red, orange,
  yellow, olive, green, teal, blue, violet, purple, pink, brown, grey, black), as a constructor
  option and `set_color()` / `color()`. A colour sets the bar's background; success and error win
  over it, as `.ui.ui.progress.success .bar` does in the browser, and the sheen, the width
  transition and the background transition work with every colour. `color=None` (the default) is
  the plain grey bar, unchanged. The colour values are read from the text module's table, not
  copied. The harness compares each colour against the browser (new variants, 42 tokens now,
  two new mutations, `coverage.yaml`). Not ported: `inverted` and `indeterminate`.
  `contrib.download.DownloadRow(color=...)` passes it on.

- **`fomantic_qt.contrib`, a layer for widgets Fomantic does not have, and its first module, a
  download row** (#14, #24). `fomantic_qt.contrib.download.DownloadRow` is a core `Progress`, the
  text of a download below it and a Cancel or Retry button. It draws a download and does not run
  one (no network, no thread, no file): `set_waiting()`, `set_bytes(done, total)`,
  `set_checking()`, `set_done()`, `set_failed(reason)`, `set_cancelled()`, the signals
  `cancelRequested` and `retryRequested`, and the read-only `state` and `percent`. The text is
  `49.5 / 109.8 MB`: decimal units, one unit for both numbers chosen from the total, one decimal
  (`format_progress`, `format_size`; 999,950 bytes is `1.0 MB`, never `1000.0 kB`), and its width
  is that of the widest text for the total, so it does not jitter. `set_bytes` may be called
  thousands of times a second on the GUI thread: the text, the bar and the accessible text change
  at most every 100 ms, from a single-shot timer that runs only while a value waits; the first
  value and every change of state show at once and the last value is never lost. The bar animates
  while the download is in progress and the row is visible, and not otherwise. `compact=True` is
  the one-line form for a table cell (a thin bar and the percentage, no button). The texts come
  from a `texts` mapping over the built-in English and zh-TW (`locale="zh-TW"`; the core has no
  language selection of its own). The layer is not a port: it is built from the core's components
  and tokens, makes no one-to-one claim, is not in the acceptance harness, and the core never
  imports it (a test checks that). The reason of a failure is shown literally (the tooltips are
  escaped into explicit rich text, so markup in it loads nothing). See `docs/api.md` and
  `examples/download_row.py`. Not done: speed and time left.

## 0.5.0

- **`Segment(variant="placeholder")`: Fomantic's empty-state block** (#17). A light box with
  Fomantic's inset shadow, at least 18rem (252 px) tall, with its content centred vertically: an
  icon header (`set_header(text, icon, sub_text)`, the icon stacked over the centred text and an
  optional sub header), and any widgets under it (`add_action(widget)`: as wide as it is, at most
  15rem, centred; `add_actions(*widgets)`: a centred `.inline` row, 5 px apart, wrapped when the
  box is narrow; `add_content(widget)`: the box's width). `remove_widget()`, `clear()` and
  `set_header()` change the content at run time (the header in place), and Tab visits the actions
  in the order they were added. With `width=None` the box takes the width its layout gives and
  the height its content needs there: the header wraps (CJK between characters), a row of
  actions wraps and the box grows taller as the window narrows (`heightForWidth`, a
  `PlaceholderLayout` as `content_layout`; `minimumSizeHint()` is the min-content width). The
  accessible name is the header and its sub header. It combines with `basic`, `raised`, `stacked`,
  `padded` and `attached` as segment.css's cascade does (`Segment(variant="basic",
  placeholder=True)`); `vertical`, `disabled`, `inverted`, `.tab` and a button wrapping its
  label at 15rem are not ported. New `header.IconHeader` (`ui icon header`) is the header it
  holds, also usable alone. The harness compares a placeholder segment against Fomantic's markup
  per part (new component `segment-placeholder`: Latin and CJK, an icon header alone, with a
  button, with a sub header and two inline actions, the combinations above, and containers of
  282, 322 and 382 px).
- **A bold `Header` paints its CJK text bold.** A header whose size an em token leaves a rounding
  error away from a whole number (`.ui.header` is 1.28571429em: 18.00000006 px; every content
  size too) was drawn at 1000 px and scaled down, and Qt draws glyphs that large as outlines
  without the synthesised bold it gives a bold request for a face that has no Bold (a CJK
  fallback font): the header's CJK text was painted regular weight. The header's sizes are now
  the whole numbers they are meant to be. A fractional size that is really fractional (a
  configured root em of 17 px) still loses the synthesised bold; a CJK face with a real Bold is
  not affected.
- **The blurred inset shadow (a button's, a placeholder segment's) is built once.** It is now one
  small render of the corners and edges (`_box.inset_shadow`) that a box of any larger size is
  assembled from by copying, with the pixels of the whole render (`_box.inset_shadow_full`,
  compared byte for byte at odd and even sizes and at a device pixel ratio of 1.5): a 1920 x 1000
  box costs 8 ms instead of 305 ms, and dragging a window through 100 widths no longer re-blurs
  the box at each. Its caches are bounded.

## 0.4.2

- **An application can register its own SVG icons** (#19). `fomantic_qt.icon.register(name,
  regular, thin=None)` makes `name` an icon name that every component taking one accepts
  (`Icon`, `Button` in its three icon forms, `Header`, `Input`, `List`, `Menu`, `Message`,
  `Statistic`, `Steps`, `Feed`, a `Breadcrumb` icon `Divider`), with the weight rule of the
  built-in icons (Thin from 24 physical px, else Regular; Regular when no Thin was given), tinted
  with the component's colour. It raises a `ValueError` for a built-in name, an empty or
  non-string name, a file that does not exist or that Qt's SVG renderer cannot load, and a name
  already registered with other files (the same files again do nothing). The files are read at
  registration, so a later change of the working directory does no harm. The error for an unknown
  name now says how to register one. Where a layout needs a glyph's advance, a registered icon is
  `icon.REGISTERED_ADVANCE_EM` = 1 em wide (new `icon.advance_em()`, `message.icon_advance_em()`).
  The library registers nothing itself. `Rating` is not covered (its glyphs are the fill weight).
- **`Message` changes its text, header and items in place** (#20). `set_text()`, `set_header()`
  and `set_items()` (read back with `text()`, `header()`, `items()`) lay the message out again
  without creating or destroying a widget, so a status line whose text changes no longer has to
  be rebuilt in its layout (which flickered and lost the accessibility focus). The result is what
  a `Message` built with the new content is (same layout, size hints and pixels); a `width=None`
  message tells its layout through `updateGeometry()`, so its height, and the window's, follow; a
  fade or colour transition in progress goes on, a hidden message stays hidden, and setting the
  same value does nothing. The accessible name (the header, text and items in reading order) is
  new, and follows the content.

## 0.4.1

- **`Message(width=None)` wraps at the width the layout gives** (#18). It reported its whole
  text on one line as `minimumSizeHint()`, so a layout could never make it narrower and one
  long message forced the window wide (1428 px in a 400 px window, measured in the issue's
  program). Now, as in CSS, `minimumSizeHint().width()` is the min-content width (the widest
  unbreakable word of the header, paragraph and list items, a CJK text breaking between
  characters, plus the padding, the item indent and the icon), `sizeHint()` stays the
  max-content width, and `hasHeightForWidth()` / `heightForWidth()` give the height of the
  wrapped text, so the message grows taller as the window narrows. A `compact` message is an
  inline-block: its max-content width, or the layout's if that is narrower. A fixed `width=` is
  unchanged. New `message.content_widths()` returns the (min-content, max-content) widths. The
  vertical size policy stays `Preferred`, so a layout may give the widget more height than its
  box (painted at the top). The harness compares a message in containers of 288, 328 and 388 px
  against Fomantic's markup (new component `message-narrow`: Latin, CJK, header, list, icon,
  close icon, compact). `Header`, `FormField` and `Table` do not wrap text at all yet, so they
  keep their one-line minimum.

## 0.4.0

- **Table column spans** (#16). `Span(content, columns, bold=False)` in `fomantic_qt.table` is an
  HTML `colspan`: a body cell over several columns, for a full-width group row. The cells of a row
  must cover exactly the headers (a `ValueError` otherwise). A span wider than its columns widens
  them in proportion to their max-content; its padding and borders are those of its first column
  on the left and its last column on the right; `bold` is weight 700. `Table.cell(row, column)`
  reads a cell (a span answers for every column it covers) and `set_text` changes one in place.
  The harness compares a `ui table` and a `ui celled table` with a full-width bold group row
  against Fomantic's markup, per part. Row spans and the `structured` class (its `border-collapse`
  model) are not ported.
- **The PyPI description's links work** (#15). PyPI renders `README.md` as the project page, where
  the relative links broke (measured on 0.3.1: the quick-start screenshot and the links to
  `docs/api.md`, `docs/harness.md`, `docs/acceptance-spec.md`, `docs/spike-report.md`,
  `docs/releasing.md`, `examples/quickstart.py` and `LICENSE`). The build now rewrites them to
  absolute URLs pinned to the release tag `v<version>` (files: `github.com/.../blob/v<version>/`,
  images: `raw.githubusercontent.com/.../v<version>/`) through `hatch-fancy-pypi-readme`;
  `README.md` itself keeps its relative links for GitHub. `tools/check_dist_description.py`
  fails if a built wheel or sdist still has one, and runs, with `twine check --strict`, in the
  new `package` workflow and before `publish.yml` uploads. The PyPI sidebar gains
  `Documentation` (docs/api.md) and `Changelog`.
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
- **Toast: stacking, multi-line messages, actions and a width** (#11). `Toast.show_toast` used to
  show one single-line, 350 px wide toast at a time (a message too long for the line was cut
  with "…") with no buttons, and showing another replaced it. It now follows Fomantic-UI 2.9.4's
  toast module:
  - **Stacking:** every `show_toast` adds a toast to the container, in the order shown and 7 px
    apart (downwards from the top edge; at the bottom the container hangs from the bottom edge,
    where the first toast moves up as more arrive). Each toast has its own close, display timer
    and hover pause (hovering one pauses only that one), and when one is closed the others move
    up as its wrapper collapses (500 ms, easeOutCubic). `show_toast` returns the toast's id;
    `close_toast(toast_id=None)` closes one toast, or every open one; `phase`, `is_open` take an
    optional id. **Behaviour change:** a second `show_toast` no longer replaces the first.
  - **Multi-line:** the message and the title wrap at the toast's width and at every `\n`; the
    box grows by whole 20 px lines.
  - **Actions:** `show_toast(..., actions=[ToastAction(text, click, variant)])` adds Fomantic's
    `.actions` band with `default` / `primary` / `basic` buttons (wrapped into rows); a click
    runs `click()` and then closes the toast, unless it returns `False`. A toast with actions
    is not closed by a click on its text. `actionTriggered(toast_id, index)` is emitted too.
  - **Width:** `show_toast(width=...)` and `Toast(toast_width=...)`; the default stays 350 px.
  - The harness gained hosts for actions, wrapped actions, multi-line text, two stacks and
    mixed widths (tier 2), and scenarios for stacked timers, per-toast hover pause, closing one
    of a stack and actions (tier 4). Painting inside a toast now rounds from the box's own
    origin, as Chromium does for the box's compositing layer.
- **`configure(families=[...])`: a font family list** (#10). `configure(family=...)` took one
  family, so a CJK string in a `Button`, `ButtonGroup` or any other component fell back to
  whatever the system picked (WenQuanYi Zen Hei on Linux). `families` takes a list or tuple in
  priority order; every component font is now built with `QFont.setFamilies()`, so Qt falls back
  per glyph in that order. `family="X"` works as before (it is `families=["X"]`); passing both
  raises `ValueError`. Sizes, weights and metrics are unchanged.
- **Popup: `overflow_wrap="anywhere"` breaks a word wider than the popup (#9).** A long file
  path in a tooltip used to stay whole on its own line and was painted past the content box,
  where the widget edge clipped it. The default is unchanged (a browser without `overflow-wrap`
  overflows too, and Fomantic sets none): `Popup(..., overflow_wrap="anywhere")` opts in to CSS
  `overflow-wrap: anywhere` for the text and the header: a word that does not fit a line moves to
  a new line and is broken so that no line is wider than the popup, after `/`, `\`, `-`, `_` or
  `.` where it can and otherwise between graphemes. Words that fit and CJK text wrap as before.
  `_textflow.wrap` and `_textflow.min_content` take the same `overflow_wrap` argument;
  see docs/api.md.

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
