# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.progress: the indeterminate state (`.ui.indeterminate.progress`, #56).

The harness compares the frames with the browser (harness/components/progress.py). These tests hold
the numbers to the pinned CSS, and pin what a browser cannot show: the way back to a percentage,
the repaints, reduced motion and what a screen reader gets."""

import re
import unittest
from unittest import mock

from PySide6.QtCore import QAbstractAnimation, QPoint, QRect, Qt
from PySide6.QtGui import QAccessible, QGuiApplication, QImage, QRegion
from PySide6.QtWidgets import QWidget

from fomantic_qt import progress
from fomantic_qt._css import css_colour as rgba, ms
from fomantic_qt.contrib.centered_progress import CenteredProgress
from fomantic_qt.progress import INDETERMINATE, KEYFRAMES, SPEEDS, Progress
from harness import paths, qt_driver
from tests.frame_time import FrameTime, on_screen

Running, Stopped = QAbstractAnimation.State.Running, QAbstractAnimation.State.Stopped


def render(w: QWidget, scale: float = 1.0) -> QImage:
    img = QImage(round(w.width() * scale), round(w.height() * scale),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(scale)
    img.fill(0xffffffff)
    w.render(img, QPoint(), QRegion(w.rect()), QWidget.RenderFlag.DrawChildren)
    return img


def finish(w: Progress) -> None:
    for name in ("width", "background-color"):
        w.track(name).anim.setCurrentTime(100)


class Counting(Progress):
    """Keeps the regions it asks to repaint, and calls ``told`` for each."""

    told = None

    def __init__(self, *args, **kw):
        self.asked: list[QRegion] = []
        super().__init__(*args, **kw)

    def update(self, *args) -> None:
        if self.told is not None:
            self.told()
        self.asked.append(QRegion(args[0]) if args else QRegion(self.rect()))
        super().update(*args)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def track(self, w):
        self.addCleanup(qt_driver.dispose, w)
        w.resize(w.sizeHint())
        return w

    def held(self, cls=Progress, **kw):
        """A bar whose clock only the test moves."""
        w = self.track(cls(40, "Please wait", **kw))
        w.loop_animation().pause()
        return w


class CssTest(unittest.TestCase):
    """The numbers, against the pinned dist CSS."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "progress.css").read_text()

    def rules(self, selector: str) -> str:
        """The declarations of every rule that lists ``selector``."""
        return "".join(body for sels, body in re.findall(r"([^{}]+)\{([^{}]*)\}", self.css)
                       if selector in [s.strip() for s in re.sub(r"/\*.*?\*/", "", sels, flags=re.S)
                                       .split(",")])

    def keyframes(self, name: str) -> dict:
        body = re.search(rf"@keyframes progress-{name} \{{(.*?)\n\}}", self.css, re.S).group(1)
        out: dict = {}
        for offsets, decls in re.findall(r"([\d%,\s]+)\{([^}]*)\}", body):
            for prop, value in re.findall(r"([a-z]+):\s*([^;]+);", decls):
                if prop == "transform":
                    prop, value = "scale", re.match(r"scale\(([\d.]+)", value).group(1)
                number = float(value.rstrip("%")) / (100 if value.endswith("%") else 1)
                for at in offsets.split(","):
                    out.setdefault(prop, {})[float(at.strip().rstrip("%")) / 100] = number
        return out

    def test_the_keyframes(self):
        for name in INDETERMINATE:
            with self.subTest(name):
                css, ours = self.keyframes(name), {p: dict(f) for p, f in KEYFRAMES[name].items()}
                self.assertEqual(set(css), set(ours))
                for prop, frames in ours.items():
                    # an end that the CSS leaves out is the element's own value
                    want = {0.0: 1.0, 1.0: 1.0} | css[prop]
                    self.assertEqual(frames, want, prop)
                    self.assertEqual(list(frames), sorted(frames), prop)

    def test_there_is_no_other_animation(self):
        names = set(re.findall(r"@keyframes progress-(\w+)", self.css))
        self.assertEqual(names, {*INDETERMINATE, "active"})

    def test_the_speeds(self):
        def seconds(selector):
            found = re.search(r"animation(?:-duration)?:[^;]*?([\d.]+)s", self.rules(selector))
            return float(found.group(1)) * 1000
        for speed, token in SPEEDS.items():
            cls = "" if speed == "default" else f".{speed}"
            self.assertEqual(ms(progress.TOKENS[token]),
                             seconds(f".ui{cls}.indeterminate.progress .bar::before"), speed)

    def test_the_css_gives_a_runner_without_a_colour_no_background(self):
        """Why the grey runner is ours: the day Fomantic declares one, use that."""
        for name in ("sliding", "swinging", "filling"):
            rule = self.rules(f".ui.{name}.indeterminate.progress .bar::before")
            self.assertIn("animation-name", rule)               # the control: a rule was read
            self.assertNotIn("background", rule)
        self.assertNotIn("background", self.rules(".ui.indeterminate.progress .bar::before"))
        self.assertIn("background-color",
                      self.rules(".ui.indeterminate.primary.progress .bar::before"))


class StyleTest(Base):
    def test_a_pulsating_bar_keeps_its_colour_and_pulses_white(self):
        for color, want in ((None, "rgba(136, 136, 136, 1)"), ("primary", "rgba(33, 133, 208, 1)")):
            s = progress.resolve(color=color, indeterminate="pulsating")
            self.assertEqual(rgba(s.bar.background), want)
            self.assertEqual(rgba(s.runner.colour), "rgba(255, 255, 255, 1)")
            self.assertEqual(rgba(s.percent_color), "rgba(255, 255, 255, 0.7)")

    def test_the_other_three_have_a_pale_bar_and_a_runner_in_the_bars_colour(self):
        for name, text in (("sliding", "rgba(27, 28, 29, 1)"), ("swinging", "rgba(27, 28, 29, 1)"),
                           ("filling", "rgba(255, 255, 255, 0.7)")):
            for state in progress.STATES:
                s = progress.resolve(state, color="primary", indeterminate=name)
                self.assertEqual(rgba(s.bar.background), "rgba(0, 0, 0, 0.1)")
                self.assertEqual(rgba(s.runner.colour), "rgba(33, 133, 208, 1)")
                self.assertEqual(rgba(s.percent_color), text)
            plain = progress.resolve(indeterminate=name)
            self.assertEqual(rgba(plain.runner.colour), "rgba(136, 136, 136, 1)")

    def test_a_determinate_style_has_no_runner_and_no_speed(self):
        self.assertIsNone(progress.resolve().runner)
        self.assertEqual(progress.resolve(speed="fast"), progress.resolve())

    def test_an_unknown_name_or_speed_is_an_error(self):
        w = self.track(Progress())
        for call in (lambda: Progress(indeterminate="striped"), lambda: Progress(speed="turbo"),
                     lambda: progress.resolve(indeterminate="striped"),
                     lambda: w.set_indeterminate("striped"),
                     lambda: w.set_indeterminate("sliding", "turbo")):
            with self.assertRaises(ValueError):
                call()
        self.assertIsNone(w.indeterminate())


class StateTest(Base):
    def test_it_leaves_for_the_last_percentage(self):
        plain = render(self.track(Progress(40, "Please wait")))
        for name in INDETERMINATE:
            w = self.track(Progress(40, "Please wait"))
            w.set_indeterminate(name)
            self.assertEqual(w.loop_animation().state(), Running)
            finish(w)
            self.assertEqual(w.bar_rect().width(), 300.0)
            self.assertEqual(rgba(w.track("background-color").value),
                             "rgba(136, 136, 136, 1)" if name == "pulsating"
                             else "rgba(0, 0, 0, 0.1)")
            w.loop_animation().setCurrentTime(700)
            self.assertNotEqual(render(w), plain)
            w.set_indeterminate(None)
            self.assertEqual(w.track("width").anim.state(), Running)    # (a transition, no jump)
            finish(w)
            self.assertEqual(w.loop_animation().state(), Stopped)
            self.assertEqual((w.percent(), w.percent_text(), w.bar_rect().width()),
                             (40.0, "40%", 120.0))
            self.assertEqual(render(w), plain, name)

    def test_true_is_fomantics_default_and_false_is_a_percentage(self):
        w = self.track(Progress(40, indeterminate=True))
        self.assertEqual((w.indeterminate(), w.loop_animation().state()), ("pulsating", Running))
        w.set_indeterminate(False)
        self.assertEqual((w.indeterminate(), w.percent_text()), (None, "40%"))
        w.set_indeterminate("sliding")
        w.set_indeterminate(True)
        self.assertEqual(w.indeterminate(), "pulsating")
        self.assertIsNone(self.track(Progress(40, indeterminate=False)).indeterminate())

    def test_a_percentage_given_meanwhile_shows_when_it_ends(self):
        w = self.track(Progress(40, indeterminate="sliding"))
        w.set_percent(70)
        self.assertEqual((w.indeterminate(), w.bar_rect().width()), ("sliding", 300.0))
        w.set_indeterminate(None)
        finish(w)
        self.assertEqual((w.percent_text(), w.bar_rect().width()), ("70%", 210.0))

    def test_the_active_sheen_goes_on_after_it(self):
        w = self.track(Progress(40, active=True, indeterminate="sliding", speed="slow"))
        self.assertEqual(w.loop_animation().duration(), 4000)
        w.set_indeterminate(None)
        self.assertEqual((w.loop_animation().state(), w.loop_animation().duration()),
                         (Running, 2000))
        w.loop_animation().pause()
        w.loop_animation().setCurrentTime(1000)
        self.assertGreater(w.sheen_values()[1], 0.5)            # eased, as before

    def test_another_animation_or_speed_starts_at_its_first_frame(self):
        w = self.held(indeterminate="sliding")
        w.loop_animation().setCurrentTime(1000)
        self.assertGreater(w.runner_pose().rect.left(), 100)
        w.set_indeterminate("swinging", "fast")
        self.assertEqual(w.loop_animation().duration(), 1000)
        self.assertEqual(w.runner_pose().rect.left(), -75.0)
        w.set_indeterminate("filling")                          # the speed stays
        self.assertEqual((w.speed(), w.loop_animation().duration()), ("fast", 1000))

    def test_the_same_animation_again_does_nothing(self):
        w = self.held(Counting, indeterminate="sliding")
        w.loop_animation().setCurrentTime(1000)
        w.asked.clear()
        w.set_indeterminate("sliding")
        self.assertEqual((w.asked, w.loop_animation().currentTime()), ([], 1000))

    def test_the_text_counts_in_the_natural_width(self):
        w = self.track(Progress(0, width=None, text="A long text in the middle of the bar"))
        before = w.sizeHint().width()
        w.set_indeterminate("sliding")
        self.assertGreater(w.sizeHint().width(), before + 100)

    def test_the_text_is_not_drawn_with_a_percentage(self):
        self.assertEqual(render(self.track(Progress(40, text="Installing"))),
                         render(self.track(Progress(40))))
        a, b = self.held(indeterminate="sliding"), self.held(indeterminate="sliding")
        b.set_text("Installing")
        self.assertNotEqual(render(a), render(b))

    def test_it_follows_the_layouts_width(self):
        w = self.held(width=None, indeterminate="filling")
        w.show()
        w.resize(200, w.height())
        self.assertEqual(w.bar_rect().width(), 200.0)


class NoPercentageTest(Base):
    """In this state nothing claims a percentage."""

    def test_the_percentage_text_is_empty(self):
        w = self.held(indeterminate="sliding")
        self.assertEqual(w.percent_text(), "")
        with_text = render(w)
        w.show_percent = False
        self.assertEqual(render(w), with_text)

    def test_a_centred_percentage_is_not_drawn(self):
        w = self.track(CenteredProgress(40))
        w.set_indeterminate("sliding")
        w.loop_animation().pause()
        finish(w)
        shown = render(w)
        w.show_text = False
        self.assertEqual(render(w), shown)
        self.assertEqual(w.glyphs(), [])

    def test_a_screen_reader_gets_no_value(self):
        w = self.held(indeterminate="sliding")
        face = QAccessible.queryAccessibleInterface(w)
        self.assertIsNotNone(face)
        self.assertIsNone(face.valueInterface())
        for kind in (QAccessible.Text.Name, QAccessible.Text.Description, QAccessible.Text.Value):
            self.assertNotRegex(face.text(kind), r"\d|%")


class RepaintTest(Base):
    def asked_in(self, w, time, seconds: float) -> list[float]:
        """When the bar asked for a repaint."""
        at = []
        w.told = lambda: at.append(time.now)
        time.run(seconds)
        w.told = None
        return at

    def test_the_runner_has_the_rate_of_the_screen_and_even_gaps(self):
        """The runner is an edge that moves: 30 frames a second of it are seen as jumps (#89)."""
        for refresh, rate in ((60, 60), (144, 72)):
            for name in INDETERMINATE:
                for active in (False, True):        # (with the sheen too, the runner decides)
                    with self.subTest(name, refresh=refresh, active=active):
                        time = FrameTime(self)
                        w = self.track(Counting(40, width=700, active=active))
                        on_screen(w, refresh)
                        w.set_indeterminate(name)
                        finish(w)
                        at = self.asked_in(w, time, 2.0)
                        gaps = [b - a for a, b in zip(at, at[1:])]
                        # a block outside the bar, or one that did not move by a pixel, asks for nothing
                        even = [g for g in gaps if abs(g - 1 / rate) < 0.001]
                        self.assertGreater(len(even), 0.75 * 2 * rate)
                        self.assertGreater(min(gaps), 1 / rate - 0.001)
                        self.assertEqual(len(w.animations()), 3)
                        w.loop_animation().stop()

    def test_the_sheen_alone_keeps_its_lower_rate_after_a_runner(self):
        time = FrameTime(self)
        w = self.track(Counting(40, active=True))
        on_screen(w, 144)
        for name, rate in ((None, 36), ("filling", 72), (None, 36)):
            w.set_indeterminate(name)
            finish(w)
            time.run(0.1)
            at = self.asked_in(w, time, 2.0)
            self.assertAlmostEqual(len(at), 2 * rate, delta=1)
            self.assertLess(max(abs(b - a - 1 / rate) for a, b in zip(at, at[1:])), 0.001)
        w.loop_animation().stop()

    def test_a_frame_asks_for_all_that_changes_and_only_the_bar(self):
        """Every pixel that differs from the last frame is in the region the widget asked for."""
        for scale in (1.0, 1.25, 1.5):
            for name, active in (*((n, False) for n in INDETERMINATE), ("sliding", True)):
                w = self.held(Counting, indeterminate=name, color="blue", text="Installing",
                              active=active)
                bar = w.bar_rect().toAlignedRect()
                before, changes = render(w, scale), 0
                for t in range(0, 2000, 99):
                    w.asked.clear()
                    w.loop_animation().setCurrentTime(t)
                    now = render(w, scale)
                    region = QRegion()
                    for r in w.asked:
                        region += r
                    self.assertTrue(bar.contains(region.boundingRect()) or region.isEmpty())
                    out = [(x, y) for y in range(0, now.height(), 3) for x in range(now.width())
                           if now.pixel(x, y) != before.pixel(x, y)]
                    changes += len(out)
                    device = QRegion()
                    for r in region:
                        device += QRect(int(r.x() * scale), int(r.y() * scale),
                                        int(r.width() * scale) + 2, int(r.height() * scale) + 2)
                    lost = [p for p in out if not device.contains(QRect(*p, 1, 1))]
                    self.assertEqual(lost[:3], [], (name, active, scale, t))
                    before = now
                self.assertGreater(changes, 1000)       # the control: the frames differ

    def test_the_inside_of_a_sliding_block_is_not_painted_again(self):
        w = self.held(Counting, indeterminate="sliding")
        w.loop_animation().setCurrentTime(800)
        w.asked.clear()
        w.loop_animation().setCurrentTime(840)
        painted = sum(r.width() * r.height() for r in w.asked[0])
        self.assertLess(painted, 0.5 * w.runner_pose().rect.width() * w.box_rect().height())

    def test_a_block_outside_the_bar_asks_for_nothing(self):
        w = self.held(Counting, indeterminate="sliding")
        w.loop_animation().setCurrentTime(1960)
        self.assertGreaterEqual(w.runner_pose().rect.left(), 290)
        w.loop_animation().setCurrentTime(2000)
        w.asked.clear()
        w.loop_animation().setCurrentTime(2040)
        self.assertLess(w.runner_pose().rect.right(), 0)
        self.assertEqual(w.asked, [])

    def test_a_held_clock_shows_exactly_where_it_was_put(self):
        """A small seek counts: a slow computer's first tick comes late."""
        for active in (False, True):
            w = self.track(Progress(40, indeterminate="sliding", active=active))
            w.loop_animation().setCurrentTime(30)
            w.loop_animation().pause()
            w.loop_animation().setCurrentTime(0)
            self.assertEqual(w.runner_values()["left"], -0.25)
            self.assertEqual(w.sheen_values(), (0.3, 0.0) if active else None)


class ReducedMotionTest(Base):
    def reduced(self, on=True):
        patch = mock.patch.object(progress, "reduced_motion", lambda: on)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_bar_is_still_and_not_a_percentage(self):
        self.reduced()
        pictures = []
        for name in INDETERMINATE:
            w = self.track(Progress(40, "Please wait", color="blue", active=True,
                                    indeterminate=name))
            self.assertEqual(w.loop_animation().state(), Stopped)
            self.assertIsNone(w.sheen_values())
            block, bar = w.runner_pose().drawn(), w.bar_rect()
            self.assertGreater(block.left(), bar.left() + 0.2 * bar.width())
            self.assertLess(block.right(), bar.right() - 0.2 * bar.width())
            pictures.append(render(w))
        self.assertTrue(all(p == pictures[0] for p in pictures))
        img, y = pictures[0], 12
        ends = {img.pixel(6, y), img.pixel(293, y)}
        self.assertEqual(len(ends), 1)                          # both ends are empty ...
        self.assertNotIn(img.pixel(150, y), ends)               # ... and the middle is not

    def test_a_determinate_bar_is_as_before(self):
        with_motion = render(self.track(Progress(40, "x")))
        self.reduced()
        w = self.track(Progress(40, "x", active=True))
        self.assertEqual(w.loop_animation().state(), Running)
        self.assertEqual(render(self.track(Progress(40, "x"))), with_motion)

    def test_it_follows_a_change_of_the_preference(self):
        w = self.track(Progress(40, indeterminate="sliding"))
        hints = QGuiApplication.styleHints()
        signal = hints.accessibility().motionPreferenceChanged
        self.reduced()
        signal.emit(Qt.MotionPreference.ReducedMotion)
        self.assertEqual(w.loop_animation().state(), Stopped)
        self.assertEqual(w.runner_values(), progress.STILL_VALUES)
        self.reduced(False)
        signal.emit(Qt.MotionPreference.NoPreference)
        self.assertEqual(w.loop_animation().state(), Running)
        w.set_indeterminate(None)
        self.reduced()
        signal.emit(Qt.MotionPreference.ReducedMotion)
        self.assertEqual(w.percent_text(), "40%")
        self.assertIsNone(w.runner_values())
        self.assertIsNone(w.style_now().runner)         # (the look of a determinate bar)


if __name__ == "__main__":
    unittest.main()
