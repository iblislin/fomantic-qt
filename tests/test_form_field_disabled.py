# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form.FormField: the disabled look (issue #50).

Read in headless Chromium on Fomantic-UI 2.9.4, `<div class="disabled field">`: the field has
`opacity: .45` and `pointer-events: none`; its `label` has `opacity: .45` again (so the label, its
`*` mark and a badge inside it are at 0.2025); its input, disabled or not, is at opacity 1 (a
`.field.disabled :disabled` rule), so it is at the field's 0.45 only; the prompt is at the field's
0.45. A label of `rgb(159, 58, 56)` showed as rgb(235, 215, 215) on white (an alpha of 0.2025).
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QApplication, QCheckBox, QWidget

from fomantic_qt import form
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.input import Input
from fomantic_qt.label import Label


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, label="Name", enabled=True, **kw):
        f = form.FormField(label, width=368, **kw)
        f.resize(f.sizeHint())
        self.addCleanup(f.deleteLater)
        f.setEnabled(enabled)
        return f

    def picture(self, w):
        img = QImage(w.size(), QImage.Format.Format_ARGB32)
        img.fill(0xffffffff)
        w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img

    def darkest(self, img, x0, y0, x1, y1):
        return min(img.pixelColor(x, y).red() for x in range(x0, x1) for y in range(y0, y1))


class OwnPaintingTest(Base):
    def test_the_label_is_faded_twice(self):
        on = self.picture(self.make())
        off = self.picture(self.make(enabled=False))
        dark_on, dark_off = self.darkest(on, 0, 0, 40, 20), self.darkest(off, 0, 0, 40, 20)
        # rgba(0,0,0,.87) is 33 on white; at 0.45 x 0.45 of that ink it is 255 - 222 x 0.2025
        self.assertAlmostEqual(dark_on, 255 * (1 - 0.87), delta=6)
        self.assertAlmostEqual(dark_off, 255 - 255 * 0.87 * 0.2025, delta=6)

    def test_the_required_mark_is_faded_with_the_label(self):
        f = self.make(required=True, enabled=False)
        mark = f._label_layout(f._width) if f._label_widgets else None
        img = self.picture(f)
        x = int(32 + 2.6)
        ink = [img.pixelColor(x + dx, y) for dx in range(0, 8) for y in range(0, 12)]
        reddest = max(ink, key=lambda c: c.red() - c.green())
        # #db2828 at 0.2025: 255 - (255 - 0x28) x 0.2025 for green
        self.assertAlmostEqual(reddest.green(), 255 - (255 - 0x28) * 0.2025, delta=8)

    def test_the_prompt_and_the_input_are_at_the_fields_opacity(self):
        enabled = self.make(error=True, prompt="Bad value")
        disabled = self.make(error=True, prompt="Bad value", enabled=False)
        pe, pd = enabled.prompt_rect(), disabled.prompt_rect()
        ie, idis = self.picture(enabled), self.picture(disabled)
        # the prompt's border (#e0b4b4 over white) and the input's, on their top edges
        for name, rect in (("prompt", pe), ("input", enabled.input_rect())):
            x, y = int(rect.center().x()), int(rect.top())
            full = ie.pixelColor(x, y)
            faded = idis.pixelColor(x, y)
            for ch in ("red", "green", "blue"):
                want = 255 - (255 - getattr(full, ch)()) * 0.45
                self.assertAlmostEqual(getattr(faded, ch)(), want, delta=4, msg=f"{name} {ch}")

    def test_the_own_editor_fades_its_text_and_its_placeholder(self):
        f = self.make(enabled=False)
        pal = f.field.palette()
        on = self.make()
        pal_on = on.field.palette()
        from PySide6.QtGui import QPalette
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.PlaceholderText):
            d = pal.color(QPalette.ColorGroup.Disabled, role)
            a = pal_on.color(QPalette.ColorGroup.Active, role)
            self.assertAlmostEqual(d.alphaF(), a.alphaF() * 0.45, places=2)
            self.assertEqual((d.red(), d.green(), d.blue()), (a.red(), a.green(), a.blue()))
        self.assertEqual(pal.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base).alpha(), 0)

    def test_an_enabled_field_is_what_it_was(self):
        f = self.make()
        self.assertTrue(f.isEnabled())
        img = self.picture(f)
        self.assertAlmostEqual(self.darkest(img, 0, 0, 40, 20), 255 * 0.13, delta=6)
        f.setEnabled(False)
        f.setEnabled(True)
        self.assertEqual(self.picture(f), img)

    def test_enabling_it_again_restores_everything(self):
        f = self.make(required=True, error=True, prompt="Bad")
        before = self.picture(f)
        f.setEnabled(False)
        self.assertNotEqual(self.picture(f), before)
        f.setEnabled(True)
        self.assertEqual(self.picture(f), before)

    def test_nothing_takes_the_pointer_or_the_keys(self):
        f = self.make(enabled=False)
        self.assertFalse(f.field.isEnabled())
        self.assertFalse(f.field.hasFocus())


class ControlTest(Base):
    def test_a_control_keeps_its_own_disabled_look_with_no_second_fade(self):
        host = QWidget()            # (a disabled widget with no parent is not painted by render())
        self.addCleanup(host.deleteLater)
        alone = Input(disabled=True, parent=host)
        alone.set_in_form(True)
        alone.set_fluid(True)
        alone.resize(368, alone.sizeHint().height())
        host.resize(alone.size())
        f = self.make(control=Input(), enabled=False)
        for t in alone.tracks() + f.control.tracks():       # the colour transitions have ended
            t.anim.setCurrentTime(t.anim.duration())
        alone_img, field_img = self.picture(host), self.picture(f)
        top = int(f.input_rect().top())
        # the input's top border in the field is what a disabled Input paints alone
        for x in (60, 150, 300):
            a, b = alone_img.pixelColor(x, 0), field_img.pixelColor(x, top)
            self.assertEqual((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))

    def test_an_enabled_control_is_not_faded(self):
        f = self.make(control=Input())
        control = f.control
        self.assertTrue(control.isEnabled())
        self.assertIsNone(control.graphicsEffect())

    def test_a_control_without_a_disabled_look_is_just_disabled(self):
        c = QCheckBox("Enable")
        f = self.make(control=c, enabled=False)
        self.assertFalse(c.isEnabled())
        self.assertIsNone(c.graphicsEffect())


class LabelWidgetTest(Base):
    def test_a_badge_is_at_the_labels_two_fades(self):
        badge = Label("Needs restart", basic=True)
        f = self.make()
        f.add_label_widget(badge, "after")
        self.assertIsNone(badge.graphicsEffect())
        f.setEnabled(False)
        self.assertAlmostEqual(badge.graphicsEffect().opacity(), 0.2025, places=4)
        f.setEnabled(True)
        self.assertIsNone(badge.graphicsEffect())

    def test_a_widget_that_fades_itself_is_given_only_the_rest(self):
        t = Checkbox("No limit", "toggle")
        f = self.make()
        f.add_label_widget(t, "end")
        f.setEnabled(False)
        # the toggle is faded to 0.45 by its own disabled look: 0.45 x 0.45 in all
        self.assertAlmostEqual(t.graphicsEffect().opacity() * 0.45, 0.2025, places=4)

    def test_a_widget_added_to_a_disabled_field_is_faded(self):
        f = self.make(enabled=False)
        badge = Label("x", basic=True)
        f.add_label_widget(badge, "after")
        self.assertIsNotNone(badge.graphicsEffect())
        self.assertFalse(badge.isEnabled())

    def test_a_removed_widget_has_no_effect(self):
        f = self.make(enabled=False)
        badge = Label("x", basic=True)
        f.add_label_widget(badge, "after")
        f.remove_label_widget(badge)
        self.assertIsNone(badge.graphicsEffect())
        badge.deleteLater()

    def test_the_badge_picture_is_faint(self):
        badge = Label("Needs restart", basic=True)
        f = self.make()
        f.add_label_widget(badge, "after")
        on = self.picture(f)
        f.setEnabled(False)
        QApplication.processEvents()
        off = self.picture(f)
        x0, y0 = badge.geometry().x() + 10, badge.geometry().y() + 8
        self.assertLess(self.darkest(on, x0, y0, x0 + 60, y0 + 10), 90)
        self.assertGreater(self.darkest(off, x0, y0, x0 + 60, y0 + 10), 190)


if __name__ == "__main__":
    unittest.main()
