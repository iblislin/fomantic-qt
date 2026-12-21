# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.checkbox: the signals of a state change, and the height of a widget with a tall
label (issue #27).

The signal tests run in this process at the default configuration. The height tests configure a
larger root em, which the process-wide configuration allows once, so they run in a fresh
interpreter (see test_configure.py).
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import textwrap
import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tests.qt_cleanup import QtCleanup

ROOT = pathlib.Path(__file__).resolve().parents[1]

CheckState = Qt.CheckState


def _run(code: str, scale: float | None = None) -> dict:
    prelude = textwrap.dedent(f"""\
        import json, sys
        sys.path.insert(0, {str(ROOT)!r})
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
        """)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    if scale is not None:
        env["QT_SCALE_FACTOR"] = repr(scale)      # the device pixel ratio of every widget
    out = subprocess.run([sys.executable, "-c", prelude + textwrap.dedent(code)], env=env,
                         capture_output=True, text=True, timeout=120, cwd=ROOT)
    if out.returncode != 0:
        raise AssertionError(f"subprocess failed:\n{out.stderr}")
    return json.loads(out.stdout.strip().splitlines()[-1])


class SignalsTest(QtCleanup):
    """``toggled(bool)`` and ``stateChanged(int)`` each fire once for each change of state."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, variant="toggle", checked=False):
        from fomantic_qt.checkbox import Checkbox
        w = self.shown(Checkbox("Label", variant))
        if checked:
            w.setChecked(True)
        w.show()
        self.toggled, self.states = [], []
        w.toggled.connect(self.toggled.append)
        w.stateChanged.connect(self.states.append)
        return w

    def test_a_click_emits_each_signal_once(self):
        for variant in ("toggle", "checkbox"):
            with self.subTest(variant=variant):
                w = self.make(variant)
                QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                                 QPoint(5, 5))
                self.assertTrue(w.isChecked())
                self.assertEqual(self.toggled, [True])
                self.assertEqual(self.states, [int(CheckState.Checked.value)])
                QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                                 QPoint(5, 5))
                self.assertEqual(self.toggled, [True, False])
                self.assertEqual(self.states, [2, 0])

    def test_space_and_enter_emit_each_signal_once(self):
        for key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            with self.subTest(key=key):
                w = self.make()
                w.setFocus()
                QTest.keyClick(w, key)
                self.assertEqual(self.toggled, [True])
                self.assertEqual(self.states, [2])
                QTest.keyClick(w, key)
                self.assertEqual(self.toggled, [True, False])
                self.assertEqual(self.states, [2, 0])

    def test_left_and_right_on_a_toggle_emit_each_signal_once(self):
        w = self.make()
        w.setFocus()
        QTest.keyClick(w, Qt.Key.Key_Right)
        QTest.keyClick(w, Qt.Key.Key_Left)
        self.assertEqual(self.toggled, [True, False])
        self.assertEqual(self.states, [2, 0])

    def test_set_checked_emits_each_signal_once(self):
        w = self.make()
        w.setChecked(True)
        self.assertEqual((self.toggled, self.states), ([True], [2]))
        w.setChecked(True)      # no change: no signal
        self.assertEqual((self.toggled, self.states), ([True], [2]))
        w.setChecked(False)
        self.assertEqual((self.toggled, self.states), ([True, False], [2, 0]))

    def test_set_check_state_emits_each_signal_once(self):
        w = self.make()
        w.setCheckState(CheckState.Checked)
        self.assertEqual((self.toggled, self.states), ([True], [2]))
        w.setCheckState(CheckState.Checked)     # no change: no signal
        self.assertEqual((self.toggled, self.states), ([True], [2]))
        w.setCheckState(CheckState.Unchecked)
        self.assertEqual((self.toggled, self.states), ([True, False], [2, 0]))

    def test_the_indeterminate_state_emits_state_changed_once(self):
        w = self.make("checkbox")
        w.setCheckState(CheckState.PartiallyChecked)       # unchecked -> indeterminate
        self.assertEqual((self.toggled, self.states), ([], [1]))
        w.setCheckState(CheckState.Checked)                # indeterminate -> checked
        self.assertEqual((self.toggled, self.states), ([True], [1, 2]))
        w.setCheckState(CheckState.PartiallyChecked)       # checked -> indeterminate
        self.assertEqual((self.toggled, self.states), ([True, False], [1, 2, 1]))
        w.nextCheckState()                                 # indeterminate -> checked
        self.assertEqual((self.toggled, self.states), ([True, False, True], [1, 2, 1, 2]))

    def test_the_state_is_final_when_toggled_fires(self):
        w = self.make("checkbox")
        seen = []
        w.toggled.connect(lambda on: seen.append((on, w.checkState(), w.is_indeterminate())))
        w.setCheckState(CheckState.Checked)
        w.setCheckState(CheckState.PartiallyChecked)
        self.assertEqual(seen, [(True, CheckState.Checked, False),
                                (False, CheckState.PartiallyChecked, True)])

    def test_a_disabled_widget_emits_nothing_on_a_click(self):
        w = self.make()
        w.setEnabled(False)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(5, 5))
        self.assertEqual((self.toggled, self.states), ([], []))


class TallLabelTest(unittest.TestCase):
    """The widget is as tall as its label (the label of Fomantic's checkbox is as tall as its
    text), so a larger root em or a tall font never clips the text."""

    CODE = """
        import fomantic_qt
        fomantic_qt.configure(em_px=EM, families=["Noto Sans CJK TC", "Noto Sans", "FQT Latin"])
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QColor, QFontMetricsF, QImage
        from fomantic_qt.checkbox import Checkbox
        res = {}
        for variant in ("checkbox", "toggle"):
            w = Checkbox("Beta gy \\u6e2c\\u8a66", variant)
            w.resize(w.sizeHint())
            fm = QFontMetricsF(w._layout_font())
            img = QImage(w.size(), QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(QColor(255, 255, 255))
            w.render(img)
            # The widget paints its own background: take it from a corner. Dark ink of the label
            # (right of the box) in the top or the bottom row means that the glyphs run past the
            # widget and are cut. The tail of a descender may colour the last row faintly, as
            # anti-aliasing: only strong ink counts.
            background = img.pixelColor(img.width() - 1, 0).red()
            def row_has_ink(y):
                return any(background - img.pixelColor(x, y).red() > 80
                           for x in range(int(w._label_x()) + 1, img.width()))
            res[variant] = {"height": w.sizeHint().height(), "text": fm.height(),
                            "box": w._height(),
                            "min": w.minimumSizeHint().height(),
                            "top_ink": row_has_ink(0), "bottom_ink": row_has_ink(img.height() - 1)}
        print(json.dumps(res))
    """

    # 17 px: the app size that issue #27 reports (a toggle lane of 25.5 px); 24 px: a larger one
    EMS = (17.0, 24.0)

    def measure(self, em):
        return _run(self.CODE.replace("EM", repr(em)))

    def test_the_height_is_not_less_than_the_text(self):
        for em in self.EMS:
            for variant, v in self.measure(em).items():
                with self.subTest(em=em, variant=variant):
                    self.assertGreaterEqual(v["height"], v["text"])
                    self.assertGreaterEqual(v["height"], v["box"])     # a lane of 25.5 px is whole
                    self.assertEqual(v["min"], v["height"])

    def test_the_text_does_not_touch_the_edge_of_the_widget(self):
        for em in self.EMS:
            for variant, v in self.measure(em).items():
                with self.subTest(em=em, variant=variant):
                    self.assertFalse(v["top_ink"])
                    self.assertFalse(v["bottom_ink"])

    def test_a_label_of_the_default_size_keeps_the_css_height(self):
        from fomantic_qt.checkbox import Checkbox
        QApplication.instance() or QApplication([])
        self.assertEqual(Checkbox("Beta gy", "checkbox").sizeHint().height(), 17)
        for text in ("Beta gy", ""):        # the ink margin of a toggle (#45) is not the CSS height
            w = Checkbox(text, "toggle")
            t, _, b, _ = w.margins()
            self.assertEqual(w.sizeHint().height() - t - b, 21)
            w.resize(w.sizeHint())
            self.assertEqual(w.box_rect().height(), 21)


class LabelWidthTest(unittest.TestCase):
    """The widget is as wide as the label it paints (issue #36): the layout measures the text with
    full-hinting advances, the paint uses none, and the last glyph was cut where the second is
    wider (the app's root em of 17.33 px; WhisperNib's toggles "punctuatio", "comm", "spacin")."""

    CODE = """
        import fomantic_qt
        EM
        from PySide6.QtGui import QColor, QFontMetricsF
        from fomantic_qt.checkbox import Checkbox
        res = []
        for variant in ("checkbox", "toggle"):
            for text in ("Collapse punctuation", "Full-width comma", "CJK-Latin spacing",
                         "Make my profile visible", "Check me", "Radio"):
                w = Checkbox(text, variant)
                hint = w.sizeHint()
                w.resize(hint)
                w.show()
                hinted = QFontMetricsF(w._layout_font()).horizontalAdvance(text)
                unhinted = QFontMetricsF(w.font()).horizontalAdvance(text)
                img = w.grab().toImage()
                bg = img.pixelColor(img.width() - 1, 0).red()
                # strong ink in the last device column = a glyph cut by the widget's edge
                ink = any(bg - img.pixelColor(img.width() - 1, y).red() > 80
                          for y in range(img.height()))
                m = w.margins()
                res.append({"variant": variant, "text": text, "width": hint.width() - m[1] - m[3],
                            "label_x": w._label_x(), "hinted": hinted, "unhinted": unhinted,
                            "ink_on_edge": ink, "dpr": img.devicePixelRatio()})
        print(json.dumps(res))
    """
    DEFAULT = "pass"
    APP_EM = 'fomantic_qt.configure(em_px=17.33, families=["FQT Latin"])'

    def measure(self, em_code, scale):
        return _run(self.CODE.replace("EM", em_code), scale)

    def cases(self):
        for name, em_code in (("default em", self.DEFAULT), ("em 17.33", self.APP_EM)):
            for scale in (1.0, 1.5):
                yield name, em_code, scale

    def test_the_widget_holds_the_wider_of_the_two_advances(self):
        for name, em_code, scale in self.cases():
            for v in self.measure(em_code, scale):
                with self.subTest(em=name, scale=scale, variant=v["variant"], text=v["text"]):
                    self.assertGreaterEqual(v["width"] - v["label_x"], v["hinted"])
                    self.assertGreaterEqual(v["width"] - v["label_x"], v["unhinted"])

    def test_the_last_glyph_is_not_cut_by_the_edge(self):
        for name, em_code, scale in self.cases():
            for v in self.measure(em_code, scale):
                with self.subTest(em=name, scale=scale, variant=v["variant"], text=v["text"]):
                    self.assertEqual(v["dpr"], scale, "control: the picture has the scale's ratio")
                    self.assertFalse(v["ink_on_edge"])

    def test_at_the_default_root_em_the_width_is_still_chromiums(self):
        # the hinted (integer) advance is the one Chromium lays out; the default em keeps it
        # whenever it is the wider (it is, for these labels)
        for v in self.measure(self.DEFAULT, 1.0):
            with self.subTest(variant=v["variant"], text=v["text"]):
                self.assertGreaterEqual(v["hinted"], v["unhinted"], "control: hinted is wider here")
                self.assertEqual(v["width"] - v["label_x"], v["hinted"])


if __name__ == "__main__":
    unittest.main()
