---
paths:
  - "fomantic_qt/**/*.py"
  - "tests/**/*.py"
---

# Repaint and layout cost (maintainer, 2026-12-22, issue #53)

0.14.0 had two faults with one result, a slow application: a repaint did too much work (part 1), and
a question about a size did too much work (part 2). On a slow computer you must correct both. The
correction of part 1 alone left the page changes at 0.2 s.

**To measure a slow computer**, give the process a part of one core:
`systemd-run --user --scope -p CPUQuota=30% -p CPUQuotaPeriodSec=5ms taskset -c 4 <command>`.
Do not use the default period of 100 ms: it gives steps of 70 ms.

# Part 1: repaint cost

An application showed an active `Progress` in a `Table` cell. The main thread used 48 % of a CPU core
on Linux, and a full core on an older Windows computer. Tab changes became slow. The render was
correct, so no test failed.

The measurement (0.14.0):

- The bar painted 71 times each second. The exposed area was only 430 x 7 px.
- Two animations caused this: the sheen, and the `width` transition. Each new value started the
  transition again, and each of its frames repainted the bar, although the edge did not move by a
  pixel. A frame limit on the sheen alone did not change the number of paint events.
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
   you make fonts, text layouts, paths or pixmaps for the item. `_box.Exposed(event.region())` does
   the test: `meets(rect, grow)` for an item, `within(rect)` for a part inside a flat background.
   `paint_box(..., exposed=...)` uses it for a box. For text, use one em for `grow`: a glyph can
   leave its line box.
2. **Do not change the result.** For the same region, the code must give the same pixels with the
   test and without it, at the scales 1.0, 1.25 and 1.5. Do not compare a part with a full render at
   1.25 or 1.5: Qt itself gives small differences near the edge of a clip. A border or a focus ring
   on the edge of a row touches the area of its neighbour too. Do not make an image layer smaller to
   save work: at 1.25 and 1.5 this changed the pixels of `Dimmer`.
3. **Call `update(rect)` when you know the area that changes.** Call `update()` without an area only
   when all of the widget changes.
4. **A setter that gets the value it already has does nothing.** It does not call `update()`,
   `updateGeometry()` or a style function, and it does not load an icon again. This is also true for
   a new value, or a frame of a transition, that gives the same picture (`Progress._look`).
5. **An endless animation stops when nobody can see it:** the widget is hidden, its tab is not the
   current tab, or the window is minimized. Use `_endless.Endless`, and call `off_screen()` from
   `showEvent` and `hideEvent`. Do not use `isVisible()`: it stays true in a minimized window.
   **The screen sets the frame rate** (maintainer, 2026-12-26, issue #89). The rate is the refresh rate
   of the screen of the widget, divided by a whole number, with a maximum of 90 frames each second. Use
   60 when the screen gives no rate. For example: 60 Hz gives 60, 144 Hz gives 72. The one function
   for it is `fomantic_qt.frames.frame_rate`, and a `frames.FrameAnimation` runs at this rate. Do not
   write a rate or an interval in a component. A new animation is accepted when:
   - it uses that rate, also after the window moves to a different screen;
   - the gaps between its frames are equal (a test with a clock that the test controls).

   **A behaviour that Fomantic-UI does not have is not added to a clone** (maintainer, 2026-12-26, issue
   #90). Look into `reference/` first. A question to the user about how a clone should look is a sign that
   nobody looked. Example: Fomantic-UI 2.9.4 has no `prefers-reduced-motion`, so a component that Fomantic
   has does not read that setting. A thing that Fomantic does not have does not read it too (#93): no file
   of the library reads it. Test: `tests/test_one_to_one.py`.

   A lower rate is only permitted for a soft effect without a moving edge (the sheen). It is that rate
   divided by a whole number (`set_soft_rate`), and it is only for that effect. In 0.21.0 the indeterminate bar used the
   clock of the sheen, and it moved with 27 frames each second.
6. **Do no new measurement of text and no load of a file in a `paintEvent`.** `font`, `text_width` and
   `baseline` in `_box.py` keep their results (part 2, rule 2), so a `paintEvent` can call them.

## Tests

- Count work, not time: the number of rows that `paintEvent` drew for a small exposed area, or the
  number of paint events during 10 frames. A time limit fails on a busy computer and passes on a
  fast one.
- For a new container, put an active `Progress` in it. The painted items for each frame must not
  increase with the number of items in the container.
- The test must fail when you remove the check of the region.
- `tests/test_partial_repaint.py` has these tests. Add each new container to its `scenes()`.

## To find the cause in an application

1. Record the main thread with `py-spy record --format raw` while the application is slow.
2. Count the samples for each `paintEvent`.
3. Count the paint events for each class, with their `event.rect()`. A small area that comes many
   times each second is an animation. The widget with the most samples is usually a parent of the
   animation, not the animation.

# Part 2: layout cost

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
  `updateGeometry()`, so each character started a new layout of the full page. This fault was in the
  application; the cost of each layout was in this library.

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
