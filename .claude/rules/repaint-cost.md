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
