---
paths:
  - "fomantic_qt/**/*.py"
  - "tests/**/*.py"
---

# Lifetime of Qt objects

A Qt object has two halves: a C++ object and its Python wrapper. A fault in the lifetime of one half
does not give a traceback. It gives a segmentation fault, often much later, and often in the application
and not in this library. Each rule below comes from such a fault or prevents one. Read the incident before
you change a rule.

## The facts

- **The garbage collector of Python can run at the first instruction of each Python function.** Qt calls
  Python functions: overrides, event filters and slots. If only a reference cycle refers to a window, the
  collector can delete the window there. Qt then continues with a deleted object (#60).
- **An exception must not go back into Qt.** After one override raises in a layout pass, PySide 6.12.1
  releases the overrides of other widgets one time too often. Four widgets in one layout are sufficient
  for a crash. When no override raised, no reference count changed in 24,000 calls (#60).
- **PySide owns a widget that has no parent.** When Qt deletes such a widget and PySide does not know it,
  PySide deletes it a second time (whisper-nib #131).

## Rules

1. **An override that Qt calls must not raise.** These are the size hints, `heightForWidth`, the event
   handlers, `eventFilter` and `paintEvent`. Write `while_alive` on a handler that Qt can call while the
   widget is destroyed.
   **A value must not have the name of a method of Qt.** A name that one class uses for a method must not
   be a value in another class.
   - Incident #63: `margins` was a tuple in `BoxWidget` and a method in `Checkbox`. The method of an
     application hid the tuple, and a size hint raised a `TypeError`.
   - Measured: in a script without an application, an override that raised in a layout pass crashed 10 of
     10 times (#60).
   - Tests: `tests/test_size_overrides.py` (each size override, with unusual input),
     `tests/test_alive.py` (events of a destroyed widget), `tests/test_margins.py`.
   - Scan: `tests/test_lifetime_scan.py`, `NamesTest`. It finds no such name, and also no value that takes
     the name of a signal of Qt. It does not find a class that a function makes, or a name from `setattr`.
     0.19.0 renamed the last three: `Feed.size`, `Comments.size` and `StateButton.toggle` (#74).
   - No scan finds an event handler or a `paintEvent` that can raise.

2. **An animation is not a child of its widget.** Make it with `animation(owner)`. Connect it only to
   `guard(owner, function, sender=animation)`. Both are in `_alive.py`. A `QTimer` can stay a child of its
   widget, because Qt does not use it after its signal. Its slot is `guard(owner, function)`.
   **`sender` makes the slot a method of a `QObject`, not a plain function.** PySide 6.12 keeps the
   connections to plain functions in one table. It reads the whole table for each sender that is deleted.
   Measured: 20,000 animations with a plain function take 7.5 s to delete, and 0.2 s with a method.
   **A track (`LateAnimation`) makes its animation at its first use.** Call `track.halt()` to stop a
   track, because `track.anim.stop()` makes the animation first. A test that starts the animations of a
   widget must read `track.anim` before that. If it does not, it starts almost nothing.
   - Incident #60: the collector deleted a window during a frame of a transition in it. The animation was
     a child of the widget, so Qt continued with a deleted animation.
   - Measured, with the collector forced at that point: 20 of 20 processes crashed with 0.16.0 when
     `MALLOC_PERTURB_` was set, and 16 of 20 without it. After the repair: 0 of 20. Before the repair, 24
     of 40 components crashed.
   - Measured, with the collector forced between each two instructions of a first transition: the owner
     died before its stage was connected to `destroyed`, and 33 of 223 points left one object. After the
     repair: 0 of 227.
   - Test and scan: `tests/test_animation_teardown.py`. Test of the first use: `tests/test_lazy_animation.py`.

3. **A `QEventLoop` that the library runs has no parent.** Write `loop = QEventLoop()` and keep it in a local
   variable. Connect `destroyed` of the window to a function that ends the loop. The library has no such
   loop today. This rule is for prevention.
   - Incident whisper-nib #268: a modal was the parent of its loop. The application deleted the window
     while the loop ran, and `exec()` returned into freed memory.
   - Measured in that application, with freed memory overwritten: 10 of 10 runs crashed before the repair,
     and 0 of 10 after it.
   - Scan: `tests/test_lifetime_scan.py` (`loop`).

4. **Call `hide()` before `setParent(None)`.** A widget without a parent is a window. When a layout gets a
   widget, Qt shows the widget later, with a queued call. If the widget lost its parent before that
   call, a window opens for one frame. `hide()` prevents this.
   - Incident whisper-nib #114: three places in an application opened such windows.
   - Measured in this library: seven calls in six components, and none opens a window. The control
     without `hide()` opens one. Without its `hide()`, `Segment` would also open one. A part that was
     visible before does not open a window, also without `hide()`.
   - Test and scan: `tests/test_detached_parts.py`. Add a scene for each new call.

5. **Control the lifetime of each object. Do not leave it to the collector.**
   - Give a widget its parent before you call `show()`. Test: `tests/test_detached_parts.py` (a part that
     goes in). A new component needs a scene there.
   - Call `deleteLater()` from Python for a widget that you do not use again. Do not connect a signal
     straight to `deleteLater` of a widget without a parent, because PySide does not learn about the
     deletion (incident whisper-nib #131). Scan: `tests/test_lifetime_scan.py` (`deleteLater`). The only
     exception is the stage in `_alive.py`: it is not a widget, and the application is its parent.
   - If the order of destruction is important, write a comment at that place and a test. Example:
     `GuardTest.test_the_stage_goes_with_the_owner_and_not_before` in `tests/test_animation_teardown.py`.
     No scan finds an order that has no comment.
   - A test destroys each window that it makes (`tests/qt_cleanup.py`). A window that a test leaves can
     crash a later test (#60). No scan finds such a test.

6. **The library does not list the widgets of the application, and does not set the style, the stylesheet,
   the palette or the font of the application.** Qt walks through a copy of its widget list there and calls
   Python code. If the collector deletes a widget at that time, Qt uses it again. The application
   decides when it makes such a call. The stylesheet of one editor in a component is permitted.
   - Incidents whisper-nib #115 (`allWidgets`) and #119 (`QApplication.setStyle`): segmentation faults in
     an application. This library makes no such call today.
   - Scan: `tests/test_lifetime_scan.py` (`application`).

7. **Before you rename or remove a private name, look for it in the known applications.** Applications use
   private names when no public name exists. If an application uses the name, keep the name and its
   meaning, and add a public name. Write the change in the CHANGELOG.
   - Incident of 2026-12-23: a commit for #56 renamed `Progress._sync_sheen`. An application called that name
     in its `showEvent` and crashed in 6 of 6 runs. The application check found this before the release
     of 0.15.0, and the name came back. Each release has the name.
   - Public names since then: `Progress.set_active()` (0.16.0). Four names for `Popup` are the subject of #72.
   - Test: `tests/test_application_subclasses.py`. Add each private name that an application uses.
   - No scan can know each application. Do the application check in `docs/releasing.md` before each release.

8. **A handler that can send a signal holds its window.** An application can drop its last reference to the
   window in a slot. If no reference cycle refers to the window, it dies there, and Qt and the handler
   continue with deleted widgets (#79). The helpers are in `_alive.py`:
   - A mouse, key, focus or close handler: write `@holds_window` on it. Do not write it on a handler that
     only calls a base class handler that has it.
   - An event filter: call `let_go_after_event(widget)` before the signal. Qt gives the event to the filtered
     widget after the filter, so a local variable is not sufficient. **A timer is not sufficient too**: a slot
     can run an event loop, for example of a dialog, and the timer ends in that loop. Measured with 0.22.0:
     5 of 227 signals crashed, and 4 of 30 parts that a slot took out. After the repair: 0 and 0. A click on
     the label of a `LabeledButton` takes 12 us (11 %) more (#86).
   - An editor of Qt: use `LineEditor`, or `HoldsWindow` with a spin box (`_editor.py`). They hold the window
     from an event filter, with `let_go_after_event`. The hold continues when a slot runs an event loop.
   - **Do not write a Python handler round the handler of Qt in a text widget** (`event`, `keyPressEvent`,
     `contextMenuEvent`). PySide keeps the GIL during `super()`. Qt can wait for the owner of the clipboard
     there. If a Python thread of the same process serves that owner, both wait for each other. Measured for
     0.4 s in a copy: another thread got 1 turn, and about 75 with the filter. Test and scan:
     `tests/test_editor_gil.py`.
   - A slot that sends more than one signal, or reads `self` after one: connect `guard(self, function)`.
   - Measured with 0.20.0, 227 signals, each in a process of its own: 95 crashed and 27 raised. After the
     repair: 0 and 0. An `Input` takes 19 us more for a click and 60 us (3 %) more for a key.
   - Test and scan: `tests/test_drop_in_event.py`. A new component with a signal needs a line in
     `tests/dropping.py`. The scan follows calls by name in one file. It does not see a signal that a
     function of another file sends.

9. **A part does not keep its owner.** A strong reference from a part to its owner makes a cycle, and the
   collector then decides when the component dies (#77). If the application keeps the part, for example
   an animation or a connection, the component never dies. The helpers are in `_alive.py`:
   - An attribute that refers to the owner: `owner = Weak()` in the class. It gives `None` when the owner
     is gone, so a handler of the part must accept that.
   - A method that the part calls: a `Track`, a `LateRun` and an `Endless` take a method, or a `partial` of
     one, and do not keep its object. For another place, write `weakly(method)`.
   - **No lambda that refers to `self`**, not in `connect`, in `guard` or as `on_change`. PySide and `guard`
     keep a lambda. They do not keep the object of a bound method.
   - A widget that a component gives back with `setParent(None)`: call `let_go_after_event(widget)` after it.
     In its own signal it dies at once otherwise. After `deleteLater()` this is not necessary (measured).
   - Measured: 38 of 48 components stayed after their last reference, and 5 of them for ever as a window.
     Now `State` and `Transition` keep their widget, because an application can hold only one of these, and a
     `Popup` keeps a target that refers to it. To make 200 takes up to 1.6 % longer. `Search` (2.7 %, 25 us for each) and `Dropdown` (4.4 %, 4 us) take more.
   - Test: `tests/test_last_reference.py`. No scan finds a new cycle: the test needs a scene for each new
     component, in `tests/dropping.py`.

10. **Do not call `QLayout.itemAt()` or `itemAtPosition()`, in the library or in a test that takes the widget
    out later.** PySide keeps the wrapper of the item for the life of the layout. Qt deletes the item when its
    widget goes with `setParent(None)` or `deleteLater()`, and PySide does not learn it. A later object at the
    same address then dies while PySide still uses it.
    - To find a widget: `layout.indexOf(widget)`. For the layouts in a layout: `layout.findChildren(QLayout)`. To
      take something out: `takeAt()` or `removeWidget()`, which are safe (0 of 48 processes each).
    - Incident of 2026-12-26: a test of #87 crashed in 4 of 50 runs on a busy computer.
    - Measured, PySide 6.12.1 without this library: 48 of 48 processes crashed with `itemAt()`, 0 of 48
      without. A program with an `Accordion`, or a `FormField` with margins, in a layout in a layout: 48 of 48
      before the repair, 0 of 48 after (#91). A first scene for `FormField` showed 0 of 48 before the repair,
      because the field never asked. Count the calls before you believe such a zero.
    - Test: `tests/test_layout_items.py`. Scan: `tests/test_lifetime_scan.py` (`itemAt`), for the library only.

## When a test process ends with a segmentation fault

Do not run the test again and call it unstable. Find the cause:

1. Set `MALLOC_PERTURB_=165` and `PYTHONFAULTHANDLER=1`. Then a use of freed memory crashes each time.
2. Run the module alone, then with the modules before it. The object can come from an earlier test.
3. Write a probe that forces the collector at the point that you suspect. Run it in a process of its own,
   without a core file.
4. Measure the number of crashes before and after the repair. Keep the probe as a test.
