# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A widget that is destroyed in the middle of its animations (see ``fomantic_qt._alive``).

The worst case is a window that only a reference cycle refers to: the garbage collector can run at
the first instruction of the Python slot that Qt's animation timer called. The animation was then
deleted inside its own tick, and the process died with a segmentation fault at its last frame.

Each scene runs in a process of its own: the fault is a crash, and PySide prints an exception that
leaves a slot instead of raising it. ``ScanTest`` reads the source, so that a new component cannot
make an animation or connect a timer in the unsafe way."""

from __future__ import annotations

import ast
import os
import pathlib
import subprocess
import sys
import textwrap
import unittest

import fomantic_qt
from harness import paths

SCENE = """
import faulthandler, gc, resource, sys
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
faulthandler.enable()
from PySide6.QtCore import QAbstractAnimation, QEventLoop, QObject, Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget
import shiboken6
app = QApplication([])
gc.disable()                # the scene says when the collector runs

from fomantic_qt import card, comment, feed, form_ui, item, message, nag, step, transition
from fomantic_qt._alive import LateAnimation
from fomantic_qt.accordion import Accordion
from fomantic_qt.button import Button
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.contrib.download import DownloadRow
from fomantic_qt.contrib.file_path import FilePathField
from fomantic_qt.contrib.striped_progress import StripedProgress
from fomantic_qt.contrib.underline_link import UnderlineLink
from fomantic_qt.dimmer import Dimmer
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.emoji import Emoji
from fomantic_qt.flyout import FlyoutContext
from fomantic_qt.form import FormField
from fomantic_qt.icon import Icon
from fomantic_qt.input import Input
from fomantic_qt.label import Label
from fomantic_qt.list import List
from fomantic_qt.loader import Loader
from fomantic_qt.menu import Menu
from fomantic_qt.modal import Modal
from fomantic_qt.number_input import NumberInput
from fomantic_qt.placeholder import Placeholder, line
from fomantic_qt.popup import Popup
from fomantic_qt.progress import Progress
from fomantic_qt.rating import Rating
from fomantic_qt.reveal import Reveal
from fomantic_qt.search import Search
from fomantic_qt.shape import Shape
from fomantic_qt.sidebar import Pushable
from fomantic_qt.slider import Slider
from fomantic_qt.state import State
from fomantic_qt.table import RowSpec, Span, Table
from fomantic_qt.toast import Toast

def picture():
    img = QImage(60, 40, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0xff2185d0)
    return img

def hosted(make):
    host = QWidget()
    host.setMinimumSize(300, 200)
    host.kept = make(host)
    return host

def toast():
    t = Toast()
    t.show_toast("A message", "A title", display_time=5000)
    return t

def button():
    b = Button("Save")
    b.set_loading(True)
    return b

def state():
    b = Button("Save")
    s = State(b, {"flash": "Saved"})
    s.flash_text(duration=20)
    return b

def comments():
    spec = comment.CommentSpec("A name", text="a text", actions=("Reply",))
    c = comment.Comments([spec], minimal=True)
    c.set_hover(0)          # its timer
    return c

MAKERS = {
    "accordion": lambda: Accordion([("a", "b"), ("c", "d")]),
    "button": button,
    "cards": lambda: card.Cards([card.CardSpec(header="A card")], link=True),
    "checkbox": lambda: Checkbox("x", "toggle"),
    "comments": comments,
    "dimmer": lambda: hosted(lambda h: Dimmer(h, "wait")),
    "download": DownloadRow,
    "dropdown": lambda: Dropdown(["a", "b"]),
    "emoji": lambda: Emoji(loading=True),
    "feed": lambda: feed.Feed([feed.EventSpec(like="4 Likes")]),
    "file path": lambda: FilePathField(value="/a", default_text=lambda: "b"),
    "flyout": lambda: FlyoutContext(None, "left", "A title", "a text"),
    "form": lambda: form_ui.Form([form_ui.Field("a", "A")]),
    "form field": lambda: FormField("Name", error=True, prompt="Wrong"),
    "wrapped field": lambda: FormField("Name", control=Input()),
    "icon": lambda: Icon("home", loading=True),
    "input": Input,
    "input action": lambda: Input(action=Button("Add")),
    "items": lambda: item.Items([item.ItemSpec("A header", header_link=True)]),
    "label": lambda: Label("A label"),
    "list": lambda: List(["a", "b"], "selection"),
    "loader": lambda: hosted(Loader),
    "menu": lambda: Menu(("a", "b"), "vertical", glide=True),
    "message": lambda: message.Message("A header", "a text", closable=True),
    "modal": lambda: hosted(lambda h: Modal(h, "A title", "a text", (("OK", "primary"),))),
    "nag": lambda: nag.Nag(display_time=20),
    "number input": lambda: NumberInput(0, 100, 1),
    "placeholder": lambda: Placeholder([line()], delay_ms=20),
    "popup": lambda: hosted(lambda h: Popup(h, "Tip")),
    "progress": lambda: Progress(40, active=True),
    "rating": Rating,
    "reveal": lambda: Reveal(picture(), picture()),
    "search": lambda: Search(["a"], loading=True),
    "shape": lambda: Shape(["a", "b", "c", "d", "e", "f"]),
    "sidebar": Pushable,
    "slider": Slider,
    "state": state,
    "steps": lambda: step.Steps([step.StepSpec("a"), step.StepSpec("b")]),
    "striped progress": lambda: StripedProgress(40),
    "underline link": lambda: UnderlineLink("A link"),
    "table": lambda: Table(("a", "b"), (
        RowSpec((Span("t", 2),), collapsible=True, expanded=True), RowSpec(("x", "y")))),
    "toast": toast,
    "transition": lambda: transition.TransitionBox(80, 40),
}

class Window(QWidget):
    pass

def mine(kind, before):
    return [o for o in gc.get_objects() if isinstance(o, kind) and shiboken6.isValid(o)
            and id(o) not in before]

def loop(ms):
    # (a real event loop: it is what deletes an object that waits for it)
    run = QEventLoop()
    QTimer.singleShot(ms, run.quit)
    run.exec()

def scene(name):
    kinds = (QAbstractAnimation, QTimer)
    before = {id(o) for o in gc.get_objects() if isinstance(o, kinds)}
    window = Window()
    w = MAKERS[name]()
    if how == "parent":
        host = QWidget(window)
        QVBoxLayout(host).addWidget(w)
        QVBoxLayout(window).addWidget(host)
        window.host = host
    else:
        QVBoxLayout(window).addWidget(w)
    window.show()
    if name == "transition":
        w.transition.animate("fade")
    app.processEvents()
    # every transition of the component is in the middle of its way, whatever would start it
    for t in [o for o in gc.get_objects() if isinstance(o, LateAnimation)]:
        t.anim                          # (it is made at its first use)
    animations = mine(QAbstractAnimation, before)
    for a in animations:
        if a.group() is None and a.loopCount() > 0:
            if hasattr(a, "setDuration"):
                a.setDuration(40)
            a.stop()
            a.start()
    timers = mine(QTimer, before)
    for t in timers:
        t.start(20)
    print("started", name, sum(a.state() == QAbstractAnimation.State.Running for a in animations),
          flush=True)
    return window, w

collections = 0

def collect(frame, event, arg):
    # what CPython does when a collection is due: it runs at the start of the next function
    global collections
    # ("loop": Qt called it. "_move": the clock of fomantic_qt.frames did, the slot of an animation)
    code = frame.f_code
    if (event != "call" or frame.f_back is None
            or frame.f_back.f_code.co_name not in ("loop", "_move") or code.co_name == "tick"
            or "fomantic_qt" not in code.co_filename or code.co_name in EVENTS):
        return
    args = frame.f_locals.get("args", [v for k, v in frame.f_locals.items() if k != "self"])
    if args and isinstance(args[0], float) and args[0] < last:
        return                              # (Qt used the deleted animation at its last frame)
    sys.setprofile(None)
    collections += gc.collect() > 0

# (a collection inside an event is another matter: an application keeps the windows that it shows)
EVENTS = {"guarded", "eventFilter", "sizeHint", "minimumSizeHint", "heightForWidth",
          "hasHeightForWidth", "draw", "boundingRectFor", "event", "resizeEvent", "moveEvent", "paintEvent", "showEvent",
          "hideEvent", "changeEvent", "enterEvent", "leaveEvent", "focusInEvent", "focusOutEvent"}

def destroy(name):
    window, w = scene(name)
    if how in ("collected", "tick"):
        window.me, window.child = window, w
        del window, w
        if how == "collected":
            gc.collect()
        else:
            app.processEvents()
            sys.setprofile(collect)
    elif how == "close":
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        window.close()
        app.kept = window, w                # (the Python halves live on)
    elif how == "parent":
        window.host.deleteLater()
        app.kept = window, w
    elif how == "now":
        shiboken6.delete(window)
        app.kept = w
    elif how == "dropped":
        del window, w
    elif how == "editor":
        for e in w.findChildren(QLineEdit):
            shiboken6.delete(e)
        window.hide()                       # (a field cannot be painted without it)
        app.kept = window, w
    loop(120)
    sys.setprofile(None)

for name in NAMES or MAKERS:
    for last in (0.0, 1.0) if how == "tick" else (0.0,):
        destroy(name)
        app.kept = None
        gc.collect()
        app.processEvents()
print("collections", collections)
print("END")
"""


def run(how: str, names: tuple[str, ...] = ()) -> subprocess.CompletedProcess:
    # (glibc fills freed memory with a pattern: the use of a deleted object is no matter of luck)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(paths.ROOT),
           "MALLOC_PERTURB_": "165"}
    code = f"how, NAMES = {how!r}, {names!r}\n" + textwrap.dedent(SCENE)
    return subprocess.run([sys.executable, "-c", code], env=env, timeout=180,
                          capture_output=True, text=True)


class DestroyedTest(unittest.TestCase):
    def assertQuiet(self, done, scenes: int = 40) -> None:  # noqa: N802
        self.assertEqual((done.returncode, done.stdout.split()[-1:]), (0, ["END"]),
                         done.stdout[-300:] + done.stderr[-3000:])
        self.assertNotIn("Error", done.stderr)
        self.assertNotIn("already deleted", done.stderr)
        started = [ln.split() for ln in done.stdout.splitlines() if ln.startswith("started")]
        self.assertGreaterEqual(len(started), scenes)
        for ln in started:                  # the control: something ran when it was destroyed
            if ln[1] != "placeholder":      # (its timer waits: the shimmer starts later)
                self.assertGreater(int(ln[-1]), 0, ln)

    def test_the_collector_runs_inside_a_tick(self):
        done = run("tick")
        self.assertQuiet(done)
        collections = next(ln for ln in done.stdout.splitlines() if ln.startswith("collections"))
        self.assertGreaterEqual(int(collections.split()[1]), 60)        # the control, of 80

    def test_the_window_goes_in_the_middle_of_a_transition(self):
        for how in ("collected", "close", "parent", "now", "dropped"):
            with self.subTest(how):
                self.assertQuiet(run(how))

    def test_the_editor_of_a_field_goes_and_the_field_stays(self):
        fields = ("input", "number input", "search", "form field", "wrapped field")
        self.assertQuiet(run("editor", fields), len(fields))


ROOT = pathlib.Path(fomantic_qt.__file__).parent
ANIMATIONS = {"QVariantAnimation", "QPropertyAnimation", "QPauseAnimation", "QParallelAnimationGroup",
              "QSequentialAnimationGroup", "FrameAnimation", "FrameSequence"}
SIGNALS = {"timeout", "finished", "stateChanged", "currentLoopChanged"}


def name_of(call: ast.AST) -> str:
    f = call.func if isinstance(call, ast.Call) else call
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def faults(text: str) -> list[str]:
    """What this source does with an animation or a timer without ``_alive``."""
    out = []
    for n in ast.walk(ast.parse(text)):
        if not isinstance(n, ast.Call):
            continue
        name = name_of(n)
        if name in ANIMATIONS and not (n.args and name_of(n.args[-1]) == "stage"):
            out.append(f"{n.lineno}: {name} that is not on the stage of its owner")
        elif name == "connect" and isinstance(n.func, ast.Attribute):
            signal = n.func.value
            if (name_of(signal) in SIGNALS or name_of(signal) == "valueChanged"
                    and name_of(getattr(signal, "value", signal)) != "field"):
                # (`o.update` is a slot of Qt itself: no Python runs)
                slot = n.args[0]
                if name_of(slot) not in ("guard", "update"):
                    out.append(f"{n.lineno}: {name_of(signal)} without a guard")
                elif name_of(slot) == "guard":
                    # (a timer gives no sender: see guard)
                    senders = [ast.unparse(k.value) for k in slot.keywords if k.arg == "sender"]
                    if senders != [ast.unparse(signal.value)] * (name_of(signal) != "timeout"):
                        out.append(f"{n.lineno}: {name_of(signal)} with a wrong sender or none")
        elif name == "singleShot" and name_of(n.args[-1]) != "guard":
            out.append(f"{n.lineno}: singleShot without a guard")
    return out


class ScanTest(unittest.TestCase):
    def test_each_animation_and_timer_goes_through_alive(self):
        files = sorted(ROOT.rglob("*.py"))
        self.assertGreater(len(files), 50)
        found = {str(f.relative_to(ROOT)): faults(f.read_text(encoding="utf-8")) for f in files}
        # The timer of the frame clock belongs to no widget: the clock is a child of the application.
        self.assertEqual([fault.partition(": ")[2] for fault in found.pop("frames.py")],
                         ["timeout without a guard"])
        self.assertEqual({k: v for k, v in found.items() if v}, {})

    def test_the_scan_sees_the_unsafe_ways(self):
        for bad in ("a = QVariantAnimation(self)", "a.valueChanged.connect(self._step)",
                    "a.finished.connect(lambda: self.x())", "t.timeout.connect(self._fire)",
                    "QTimer.singleShot(3, self.hide)", "QTimer.singleShot(3, self, self.hide)",
                    "a.finished.connect(guard(self, f, 1))", "a.finished.connect(guard(self, f, sender=b))",
                    "t.timeout.connect(guard(self, f, sender=t))"):
            self.assertEqual(len(faults(bad)), 1, bad)
        for good in ("a = QVariantAnimation(stage(self))",
                     "self.a.finished.connect(guard(self, f, 1, sender=self.a))",
                     "t.timeout.connect(guard(self, f))",
                     "self.field.valueChanged.connect(self.valueChanged.emit)",
                     "QTimer.singleShot(3, guard(self, f))"):
            self.assertEqual(faults(good), [], good)


class GuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_a_guard_hides_no_other_error_and_keeps_no_owner(self):
        import weakref

        from PySide6.QtWidgets import QWidget

        from fomantic_qt._alive import guard

        class Owner(QWidget):
            def wrong(self, first, second):
                self.got = first, second
                raise RuntimeError("something else")

        owner = Owner()
        slot, ref = guard(owner, owner.wrong, 1), weakref.ref(owner)
        with self.assertRaisesRegex(RuntimeError, "something else"):
            slot(2)
        self.assertEqual(owner.got, (1, 2))
        del owner
        self.assertIsNone(ref())
        slot(2)                             # nothing to do, and nothing raised

    def test_what_an_animation_is_connected_to_is_a_qobject_that_goes_with_it(self):
        """A connection to a plain function makes each later deletion of a sender slower."""
        import gc
        import weakref

        import shiboken6
        from PySide6.QtCore import QObject
        from PySide6.QtWidgets import QWidget

        from fomantic_qt._alive import animation, guard
        w, got = QWidget(), []
        a = animation(w)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        slot = guard(w, lambda *args: got.append(args), "first", sender=a)
        receiver = slot.__self__
        self.assertIsInstance(receiver, QObject)
        self.assertIs(receiver.parent(), a)
        a.valueChanged.connect(slot)
        ref = weakref.ref(receiver)
        del slot, receiver
        gc.collect()
        a.setCurrentTime(a.duration())      # nothing in Python refers to the receiver now
        self.assertEqual(got, [("first", 1.0)])
        shiboken6.delete(a)
        gc.collect()
        self.assertIsNone(ref())
        self.assertEqual([c for c in w._fqt_stage.children()], [])
        shiboken6.delete(w)

    def test_the_stage_goes_with_the_owner_and_not_before(self):
        import shiboken6
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtWidgets import QWidget

        from fomantic_qt._alive import animation, stage
        w = QWidget()
        a, home = animation(w), stage(w)
        self.assertIs(stage(w), home)
        shiboken6.delete(w)
        self.assertTrue(shiboken6.isValid(a))
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertFalse(shiboken6.isValid(a))
        self.assertFalse(shiboken6.isValid(home))


if __name__ == "__main__":
    unittest.main()
