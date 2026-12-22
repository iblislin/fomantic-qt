---
paths:
  - "fomantic_qt/**/*.py"
  - "tests/**/*.py"
---

# Repaint cost (maintainer, 2026-12-22, issue #53)

An application showed an active `Progress` in a `Table` cell. The main thread used 48 % of a CPU core
on Linux, and a full core on an older Windows computer. Tab changes became slow. The render was
correct, so no test failed.

The measurement (0.14.0):

- The sheen of the bar painted 71 times each second. The exposed area was only 430 x 7 px.
- Qt also painted all the parents of the bar: 1258 paint events each second in total.
- `Table.paintEvent` drew the header and all the rows each time.

## The facts

- A widget without an opaque background is transparent. When it repaints, Qt first paints each parent
  below it. Almost all widgets of this library are transparent.
- Qt gives each paint event the exposed area. Qt clips the pixels, but it does not stop the Python
  code. A loop over 100 rows costs the time of 100 rows, although only 7 px are visible.
- In a scan of 0.14.0, no `paintEvent` of the 56 read `event.rect()` or `event.region()`.

## Rules

1. **A `paintEvent` with a loop draws only the items that touch `event.region()`.** Do the test before
   you make fonts, text layouts, paths or pixmaps for the item.
2. **Do not paint outside your own geometry to save work, and do not change the result.** A partial
   repaint must give the same pixels as the same area of a full render, at the scales 1.0, 1.25 and
   1.5. A row that has a border or a focus ring on its edge touches the area of its neighbour too.
3. **Call `update(rect)` when you know the area that changes.** Call `update()` without an area only
   when all of the widget changes.
4. **A setter that gets the value it already has does nothing.** It does not call `update()`,
   `updateGeometry()` or a style function, and it does not load an icon again.
5. **An endless animation has a limit for its frame rate, and it stops when nobody can see it:** the
   widget is hidden, its tab is not the current tab, or the window is minimized.
6. **Do no measurement of text and no load of a file in a `paintEvent`.** Keep the result and make it
   again only when the text, the font, the width or the scale changes.

## Tests

- Count work, not time: the number of rows that `paintEvent` drew for a small exposed area, or the
  number of paint events during 10 frames. A time limit fails on a busy computer and passes on a
  fast one.
- For a new container, put an active `Progress` in it. The painted items for each frame must not
  increase with the number of items in the container.
- The test must fail when you remove the check of the region.

## To find the cause in an application

1. Record the main thread with `py-spy record --format raw` while the application is slow.
2. Count the samples for each `paintEvent`.
3. Count the paint events for each class, with their `event.rect()`. A small area that comes many
   times each second is an animation. The widget with the most samples is usually a parent of the
   animation, not the animation.

# Layout cost (maintainer, 2026-12-22)

The settings pages of an application use `FormField`. On an older computer, a page change took 0.5 s
and the first view of a page took 2 s. The pages were correct, so no test failed.

The measurement (0.14.0), for one page with 16 fields:

- When the page was shown again, the layout called `FormField.heightForWidth` 188 times. The first
  view called it 569 times.
- Each call resolved the full style about 35 times, with all the colours and shadows, and measured
  the label about 12 times. One page change made 7110 styles, 38,617 colours and 2351 text
  measurements.
- With a field in a field, each level multiplied the questions to the inner control by about 15.
- A child of the page changed its text every 20 ms. `QLabel.setText` always calls
  `updateGeometry()`, so each character started a new layout of the full page.

## The facts

- One layout pass asks the same widget for `sizeHint()`, `minimumSizeHint()` and
  `heightForWidth()` many times, with some different widths.
- `updateGeometry()` in one widget starts a new layout of all its parents. Qt does nothing only when
  the minimum size of the widget is equal to its maximum size.
- `self._width` of a widget with `width=None` is a calculation, not a stored value.

## Rules

1. **A question about the geometry never resolves colours or shadows.** It reads lengths and fonts:
   `metrics()` in `form.py`, or `_box.shared_style()` for the other components. Only painting and
   transitions call `resolve()`.
2. **A question about the geometry never measures a text that did not change.** Use `text_width`,
   `fit_lines`, `min_content` and `baseline`. They keep their results.
3. **The key of a kept result holds all the values that the result depends on:** the text, the
   width, the font (`_box.font_key`), the tokens and `config.state_key()`. Then no widget must
   clear it. Use `_box.Memo`: it has a size limit, and it becomes empty when the fonts of the
   application change.
4. **Do not keep the answer of a child widget.** A child that is not visible does not tell its
   parent about a change. Ask the child again, but only one time for each question.
5. **Do not change an object that a kept result returns.** Return a copy if the caller can change
   it.
6. **Read `self._width` one time in a method** and give the value to the other methods.
7. **A widget that changes its text many times each second has a fixed size** (`setFixedSize`).

## Tests

- Ask the same question two times. The second time makes 0 styles, 0 colours and 0 text
  measurements (`tests/test_layout_cost.py`).
- Put the widget in itself 1, 2, 3 and 4 times, and count the questions to the inner control.
- For each value in a key, change that value and make sure that the answer changes. The test must
  fail when you remove the value from the key.
- Count the `LayoutRequest` events of the parents while the application does nothing. The number
  must be 0.
