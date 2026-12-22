# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.checkbox: a toggle's knob and shadow are inside the widget's rectangle (issue #45).

Fomantic's `label::after` starts 0.05rem left of the lane and has a `0 1px 2px` shadow, and a
browser paints all of it (`overflow: visible`). A widget cannot paint outside its rectangle, so
the widget holds an ink margin (``Checkbox.margins()``) round the label box. The label box, the
lane, the knob and the text are where Fomantic has them, relative to each other.

The em is a process-wide setting, so each em runs in its own interpreter.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CODE = """
    import json
    import fomantic_qt
    fomantic_qt.configure(em_px=EM)
    from PySide6.QtCore import QPoint, QRectF
    from PySide6.QtGui import QImage, QPainter, QRegion
    from PySide6.QtWidgets import QApplication, QWidget
    from fomantic_qt.checkbox import Checkbox, paint_toggle

    app = QApplication([])
    PAD = 10          # whole px of free canvas round a reference painting

    def ink(img):
        pts = [(x, y) for y in range(img.height()) for x in range(img.width())
               if img.pixelColor(x, y).alpha() >= 1]
        return (min(x for x, _ in pts), min(y for _, y in pts),
                max(x for x, _ in pts) + 1, max(y for _, y in pts) + 1)

    def widget_image(text, checked, margins=True):
        w = Checkbox(text, "toggle")
        if not margins:
            w.margins = lambda: (0, 0, 0, 0)
        w.setChecked(checked)
        for t in w.tracks():
            t.jump(t.end)
        w.resize(w.sizeHint())
        img = QImage(w.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return w, img

    def reference(checked, size):
        # a toggle with free canvas on every side: nothing of it can be cut
        img = QImage(size[0] + 2 * PAD, size[1] + 2 * PAD, QImage.Format.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        paint_toggle(p, QRectF(PAD, PAD, 49 * EM / 14, 21 * EM / 14), checked, "default")
        p.end()
        return img

    out = []
    for checked in (False, True):
        w, img = widget_image("", checked)
        t, r, b, left = w.margins()
        ref = reference(checked, (w.width(), w.height()))
        lane_w, lane_h = w.part_rect("box").width(), w.part_rect("box").height()
        out.append({
            "checked": checked, "margins": [t, r, b, left], "size": [w.width(), w.height()],
            "widget_ink": ink(img), "ref_ink": ink(ref),
            "box": [w.box_rect().x(), w.box_rect().y(), w.box_rect().width(), w.box_rect().height()],
            "lane": [w.part_rect("box").x(), w.part_rect("box").y(), lane_w, lane_h],
            "mark": [w.part_rect("mark").x(), w.part_rect("mark").y()],
            "same_pixels": all(
                img.pixel(x, y) == ref.pixel(x + PAD - left, y + PAD - t)
                for y in range(img.height()) for x in range(img.width())
                if 0 <= x + PAD - left < ref.width() and 0 <= y + PAD - t < ref.height()),
        })
    # the label: the new widget, cropped to the old widget's rectangle, is the old widget
    labels = []
    for checked in (False, True):
        new_w, new = widget_image("Use api", checked)
        old_w, old = widget_image("Use api", checked, margins=False)
        t, r, b, left = new_w.margins()
        crop = new.copy(left, t, old.width(), old.height())
        diff = sum(1 for y in range(old.height()) for x in range(old.width())
                   if crop.pixel(x, y) != old.pixel(x, y) and old.pixel(x, y) >> 24 != 0)
        labels.append({"checked": checked, "label_x": new_w.part_rect("label").x(),
                       "text_x": new_w._label_x(), "old_size": [old.width(), old.height()],
                       "new_size": [new.width(), new.height()], "margins": [t, r, b, left],
                       "differing_old_pixels": diff,
                       "label_rect": [new_w.part_rect("label").x(), new_w.part_rect("label").width()]})
    print(json.dumps({"toggle": out, "label": labels}))
"""


def run(em: float) -> dict:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": ROOT}
    code = textwrap.dedent(CODE).replace("EM", repr(float(em)))
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(f"subprocess failed:\n{out.stderr}")
    return json.loads(out.stdout.strip().splitlines()[-1])


class ToggleInkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {em: run(em) for em in (14.0, 17.0)}

    def each(self):
        for em, d in self.data.items():
            for t in d["toggle"]:
                yield em, t

    def test_the_widget_shows_every_pixel_of_the_knob_and_its_shadow(self):
        # the reference has free canvas round the toggle; the widget's ink (alpha 1/255 or more)
        # is the same rectangle, so nothing is cut at em 14 and 17, checked or not
        for em, t in self.each():
            with self.subTest(em=em, checked=t["checked"]):
                wx0, wy0, wx1, wy1 = t["widget_ink"]
                rx0, ry0, rx1, ry1 = t["ref_ink"]
                # position of the reference's ink in widget coordinates
                m = t["margins"]
                off_x, off_y = 10 - m[3], 10 - m[0]
                self.assertEqual((wx0, wy0, wx1, wy1),
                                 (rx0 - off_x, ry0 - off_y, rx1 - off_x, ry1 - off_y))
                self.assertGreaterEqual(wx0, 0)
                self.assertGreaterEqual(wy0, 0)
                self.assertLessEqual(wx1, t["size"][0])
                self.assertLessEqual(wy1, t["size"][1])

    def test_it_is_exactly_the_reference_painting(self):
        for em, t in self.each():
            with self.subTest(em=em, checked=t["checked"]):
                self.assertTrue(t["same_pixels"])

    def test_the_margin_is_what_the_shadow_needs_and_no_more(self):
        for em, t in self.each():
            with self.subTest(em=em, checked=t["checked"]):
                top, right, bottom, left = t["margins"]
                wx0, wy0, wx1, wy1 = t["widget_ink"]
                self.assertEqual(right, 0)               # the label's start is past the knob
                self.assertLessEqual(top, 2)
                self.assertLessEqual(bottom, 4)
                self.assertLessEqual(left, 4)
                self.assertGreater(left, 0)
                self.assertEqual(wy0, 0)                 # the unchecked knob's shadow touches the top edge

    def test_the_label_box_is_the_widget_less_the_margin(self):
        for em, t in self.each():
            with self.subTest(em=em, checked=t["checked"]):
                top, right, bottom, left = t["margins"]
                self.assertEqual(t["box"], [left, top, t["size"][0] - left - right,
                                            t["size"][1] - top - bottom])
                self.assertEqual(t["lane"][:2], [left, top])
                self.assertAlmostEqual(t["lane"][3], 21 * em / 14, places=6)

    def test_the_knob_is_0_05rem_left_of_the_lane_at_rest(self):
        for em, t in self.each():
            if not t["checked"]:
                with self.subTest(em=em):
                    self.assertAlmostEqual(t["mark"][0] - t["lane"][0], -0.05 * em, places=6)

    def test_the_label_and_the_lane_are_where_they_were(self):
        for em, d in self.data.items():
            for lab in d["label"]:
                with self.subTest(em=em, checked=lab["checked"]):
                    top, right, bottom, left = lab["margins"]
                    # the label starts as far from the lane as before: the whole old widget is the
                    # new one, moved by the margin
                    self.assertEqual(lab["differing_old_pixels"], 0)
                    self.assertEqual(lab["label_rect"][0], left)
                    self.assertEqual(lab["new_size"],
                                     [lab["old_size"][0] + left + right, lab["old_size"][1] + top + bottom])


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_a_checkbox_has_no_margin(self):
        from fomantic_qt.checkbox import Checkbox
        w = Checkbox("Check me", "checkbox")
        self.assertEqual(w.margins(), (0, 0, 0, 0))
        w.resize(w.sizeHint())
        self.assertEqual(w.box_rect().size().toSize(), w.size())

    def test_a_press_in_the_margin_does_not_toggle(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        from fomantic_qt.checkbox import Checkbox
        w = Checkbox("Use api", "toggle")
        w.resize(w.sizeHint())
        w.show()
        from harness import qt_driver
        self.addCleanup(qt_driver.dispose, w)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(1, 1))
        self.assertFalse(w.isChecked())
        c = w.box_rect().center().toPoint()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, c)
        self.assertTrue(w.isChecked())

    def test_measure_reports_the_label_box(self):
        from fomantic_qt.checkbox import Checkbox
        w = Checkbox("Use api", "toggle")
        w.resize(w.sizeHint())
        b, m = w.measure()["box"], w.margins()
        self.assertEqual((b["x"], b["y"]), (m[3], m[0]))

    def test_the_margin_function_agrees_with_the_widget(self):
        from fomantic_qt.checkbox import Checkbox, toggle_ink_margins
        self.assertEqual(Checkbox("", "toggle").margins(), toggle_ink_margins(63.0))


if __name__ == "__main__":
    unittest.main()
