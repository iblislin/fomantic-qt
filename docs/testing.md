# `fomantic_qt.testing`: count the work of an interaction

A click can cause many paints or many layouts that nobody sees. A test cannot find this with a time
limit, because a time limit depends on the computer. It can count the work. The module
`fomantic_qt.testing` has two tools for that:

- `WorkCounter` counts the paints, the layouts and the calls of your methods.
- `FrameClock` moves each animation one frame at a time.

You can use the module for any PySide6 program. It uses only PySide6 and the standard library.
`import fomantic_qt` does not load it.

## Example

```python
from PySide6.QtCore import QVariantAnimation
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from fomantic_qt.testing import FrameClock, WorkCounter

app = QApplication.instance() or QApplication([])
window = QWidget()
label = QLabel("0 %", window)
label.setObjectName("percent")
QVBoxLayout(window).addWidget(label)
window.resize(200, 80)
window.show()

animation = QVariantAnimation()
animation.setStartValue(0)
animation.setEndValue(100)
animation.setDuration(160)
animation.valueChanged.connect(lambda value: label.setText(f"{value} %"))

with FrameClock(app) as clock:
    clock.settle()                      # the first view of the window is not counted
    with WorkCounter(app, {"texts": [(QLabel, "setText")]}) as work:
        animation.start()
        frames = clock.run()

print(frames, "frames")
print(work.total("texts"), "calls of setText")
print(work.message("paints"))
```

The output, with `QT_QPA_PLATFORM=offscreen`:

```text
10 frames
10 calls of setText
20 paints, most from QLabel#percent (10), QWidget (10)
```

## `WorkCounter(app, methods=None)`

Use it in a `with` statement. It puts an event filter on the application. The counts are in
`counts`, a `Counter` with the keys `(kind, name)`.

The kinds of events:

| Kind | The counter adds one for |
|---|---|
| `paints` | a `Paint` event |
| `painted_px` | not an event: the pixels (logical) that the `Paint` events ask for |
| `layouts` | a `LayoutRequest` event. Qt merges the requests that wait |
| `resizes` | a `Resize` event |
| `polishes` | a `Polish` or a `StyleChange` event |
| `updates` | an `UpdateRequest` event |

The name of a widget is its class and its `objectName`, for example `QLabel#percent`. It is the class
alone when the widget has no name. Give a name to each widget that you must find in the counts.

`methods` also counts calls. It has this form: `{label: [(owner, name), ...]}`.

- The label is the kind. The name is `Owner.method`.
- With `(owner, name, amount)`, one call adds `amount(*args, **kwargs)`. For a method of a class,
  `args` starts with the object.
- The counter counts only the calls from Python. It does not count a call that Qt makes in C++.
- The counter does not count the calls of a worker thread. Such a call does not delay the user.
- Do not give a `staticmethod` or a `classmethod` of a class. The call fails while the counter is on.

| Method | Result |
|---|---|
| `total(kind)` | the sum for one kind |
| `totals()` | `{kind: sum}` |
| `biggest(kind, number=3)` | the names with the most, as `[(name, count), ...]` |
| `message(kind)` | one line for the message of an assertion |

## `FrameClock(app)`

Qt moves an animation by the real time. A slow computer thus gets fewer frames, and the counts
change. While a `FrameClock` is active, an animation that Python starts does not move. It moves only
in `frame()`. Its `state()` stays `Running`.

| Name | What it does |
|---|---|
| `frame(ms=16)` | moves each animation by `ms`, then handles the events |
| `run(limit=120)` | makes frames until no animation with an end is left. It returns the number of frames. It raises `AssertionError` after `limit` frames |
| `settle(rounds=3)` | handles the events, and moves no animation |
| `now_ms` | the time of the clock: the sum of all the frames |

## Rules

1. Call `clock.settle()` before you start the counter. Then the counts do not include old events.
2. Start the `FrameClock` before the program starts the animation.
3. Do not measure time while a `WorkCounter` is on. The counter makes each event slower.
4. A `QTimer` uses the real time. The clock does not move it.
5. An animation that the clock holds stays paused after the `with` block. Call `run()` before the end
   of the block. A `FrameAnimation` of `fomantic_qt.frames` continues after the block.
