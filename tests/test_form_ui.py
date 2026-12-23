# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form_ui: form.css's block layout, the form states and form.js's validation flow."""

import unittest
from unittest import mock

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QVariantAnimation
from PySide6.QtGui import QImage, QPainter, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt import form_ui as F
from fomantic_qt._alive import stage
from fomantic_qt.form_rules import Settings
from fomantic_qt.form_ui import Field, Fields, Form, MessageItem, Submit
from tests.qt_cleanup import QtCleanup

RULES = {"name": ["notEmpty"], "email": ["email"]}
TWO = (Field("name", "Name"), Field("email", "Email"))


class QtCase(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def shown(self, form: Form) -> Form:
        super().shown(form)           # closed, and the pointer parked, after the test
        form.activateWindow()
        QApplication.processEvents()
        return form

    def type_into(self, form: Form, name: str, text: str) -> None:
        f = form.field(name).field
        f.setFocus()
        QTest.keyClicks(f, text)


class LayoutBlocksTest(unittest.TestCase):
    def test_a_field_is_one_em_above_the_next_and_the_last_has_no_margin(self):
        items = (Field("a", "A"), Field("b", "B"))
        blocks, total = F.layout_blocks(items, [62.0, 62.0], 368.0)
        self.assertEqual([b.rect.y() for b in blocks], [0.0, 76.0])
        self.assertEqual(total, 138.0, "the last field's margin-bottom is 0")

    def test_adjacent_margins_collapse_to_the_larger(self):
        items = (Field("a", "A"), MessageItem("error", "H", "T"), Submit())
        blocks, total = F.layout_blocks(items, [62.0, 71.5, 36.0], 368.0)
        # field (margin-bottom 14) + message (margin-top 14, bottom 14) + button
        self.assertEqual([b.rect.y() for b in blocks], [0.0, 76.0, 161.5])
        self.assertEqual(total, 197.5)

    def test_first_message_has_no_top_margin_and_last_has_no_bottom_margin(self):
        items = (MessageItem("error", "H", "T"), Field("a", "A"), MessageItem("error", "H", "T"))
        blocks, _ = F.layout_blocks(items, [50.0, 62.0, 50.0], 368.0)
        self.assertEqual((blocks[0].top, blocks[0].bottom), (0.0, 14.0))
        self.assertEqual((blocks[2].top, blocks[2].bottom), (14.0, 0.0))

    def test_hidden_items_take_no_space_but_still_count_as_the_last_child(self):
        items = (Field("a", "A"), MessageItem("error", "H", "T"))
        blocks, total = F.layout_blocks(items, [62.0, None], 368.0)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].bottom, 14.0, "the field is not the last child")
        self.assertEqual(total, 62.0, "a trailing margin is outside the form")

    def test_a_row_is_one_em_above_the_next_block(self):
        items = (Fields((Field("a", "A"), Field("b", "B")), count=2), Field("c", "C"))
        blocks, _ = F.layout_blocks(items, [62.0, 62.0], 368.0)
        self.assertEqual(blocks[1].rect.y(), 76.0)


class FormLayoutTest(QtCase):
    def test_stacked_fields(self):
        f = Form((Field("a", "First"), Field("b", "Last", required=True)))
        self.assertEqual((f.width(), f.height()), (368, 138))
        info = f.layout_info()
        self.assertEqual(info["fields"]["b"].y(), 76.0)
        self.assertEqual(f.field_css("a")["marginBottom"], 14.0)
        self.assertEqual(f.field_css("b")["marginBottom"], 0.0)

    def test_two_fields_share_the_row_less_the_negative_gutters(self):
        f = Form((Fields((Field("a", "A"), Field("b", "B")), count=2),))
        info = f.layout_info()
        self.assertEqual(info["rows"][0].getRect(), (-7.0, 0.0, 382.0, 62.0))
        self.assertEqual(info["fields"]["a"].getRect(), (-7.0, 0.0, 191.0, 62.0))
        self.assertEqual(info["fields"]["b"].getRect(), (184.0, 0.0, 191.0, 62.0))
        self.assertEqual([w.geometry().getRect() for w in f.field_widgets()],
                         [(0, 0, 177, 62), (191, 0, 177, 62)])
        self.assertEqual(f.field_css("a")["paddingLeft"], 7.0)

    def test_inline_fields_put_label_and_input_on_one_centred_row(self):
        f = Form((Fields((Field("a", "First", wide=8), Field("b", "Last", wide=8)),
                         inline=True),))
        self.assertEqual(f.height(), 38)
        a, b = f.field_widgets()
        self.assertEqual(a.label_rect().getRect(), (0.0, 9.0, 26.0, 20.0))
        self.assertEqual(a.input_rect().getRect(), (37.0, 0.0, 133.0, 38.0))
        self.assertEqual(b.geometry().x(), 184)
        self.assertEqual(f.field_css("a"), {"marginBottom": 0.0, "paddingLeft": 0.0,
                                            "paddingRight": 14.0})
        self.assertEqual(f.label_margin("a"), 0.0)

    def test_messages_show_only_with_their_state_and_some_content(self):
        items = (Field("a", "A"), MessageItem("success", "Done", "Thanks."),
                 MessageItem("error", "Bad", "Nope."), MessageItem("error"))
        plain = Form(items)
        self.assertEqual(plain.height(), 62)
        self.assertEqual(plain.layout_info()["messages"], {})
        ok = Form(items, state="success")
        self.assertEqual(list(ok.layout_info()["messages"]), ["success"])
        self.assertEqual(ok.message_texts(), "success:Done")
        bad = Form(items, state="error")
        self.assertEqual(bad.message_texts(), "error:Bad", "the empty error message is :empty")
        self.assertEqual(bad.height(), 148, "62 + 14 + 71.5, rounded")

    def test_submit_button_sits_in_the_line_box_after_the_last_block(self):
        f = Form((*TWO, Submit()))
        self.assertEqual(f.layout_info()["button"].getRect(), (0.0, 152.0, 87.0, 36.0))
        self.assertEqual(f.height(), 188)

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            Form((Field("a", "A"),), state="bogus")
        with self.assertRaises(ValueError):
            Form((MessageItem("info", "H"),))
        with self.assertRaises(TypeError):
            Form(("not an item",))


class StatesTest(QtCase):
    def test_loading_shows_the_overlay_and_turns_the_ring_until_it_ends(self):
        f = Form((Field("a", "A"),), state="loading")
        self.assertTrue(f._overlay.isVisibleTo(f))
        self.assertEqual(f.spinner_animation().loopCount(), -1)
        self.assertEqual(f.spinner_animation().duration(), 600)
        self.assertEqual(f.spinner_animation().state().name, "Running")
        f.set_state("loading", False)
        self.assertFalse(f._overlay.isVisibleTo(f))
        self.assertEqual(f.spinner_animation().state().name, "Stopped")

    def test_ring_is_a_quarter_arc_on_a_faint_track_two_pixels_wide(self):
        arc, track = F.spinner_colours()
        self.assertEqual((arc.alpha(), track.alpha()), (round(0.87 * 255), round(0.1 * 255)))
        self.assertEqual(F.spinner_border(), 2.0)

    def test_rotation_is_linear_over_one_turn(self):
        self.assertEqual(F.rotation(0.25), 90.0)
        f = Form((Field("a", "A"),), state="loading")
        f.spinner_animation().pause()
        f.spinner_animation().setCurrentTime(300)
        self.assertAlmostEqual(f.rotation(), 180.0)

    def test_a_frame_of_the_ring_paints_the_ring_and_not_the_fields(self):
        items = tuple(Field(n, n) for n in "abcdefg")       # (the ring is over the fourth)
        f = self.shown(Form(items, state="loading"))
        # The first field got the focus: no blinking caret and no running transition from here on.
        if QApplication.focusWidget() is not None:
            QApplication.focusWidget().clearFocus()
        for w in f.field_widgets():
            for a in stage(w).findChildren(QVariantAnimation):
                a.setCurrentTime(a.duration())
        spin = f.spinner_animation()
        spin.pause()
        spin.setCurrentTime(100)
        QApplication.processEvents()
        ring = f._overlay.ring_rect().adjusted(-3, -3, 3, 3).toAlignedRect()
        painted = []

        class Seen(QObject):
            def eventFilter(self, w, event):  # noqa: N802
                if event.type() == QEvent.Type.Paint:
                    painted.append((w, event.rect()))
                return False
        seen = Seen(f)
        for w in (f._overlay, *f.field_widgets()):
            w.installEventFilter(seen)
        spin.setCurrentTime(250)
        QApplication.processEvents()
        self.assertEqual([w for w, _ in painted if w is not f._overlay], [f.field_widgets()[3]])
        rect, = (r for w, r in painted if w is f._overlay)
        self.assertTrue(ring.contains(rect))

    def test_nothing_changes_outside_the_ring_from_frame_to_frame(self):
        f = Form((Field("a", "A"), Field("b", "B")), state="loading")
        spin = f.spinner_animation()
        spin.pause()
        with mock.patch.object(f._overlay, "update") as update:
            spin.setCurrentTime(500)
            (area,), _ = update.call_args
            for ratio in (1.0, 1.25, 1.5):
                images = []
                for ms in (0, 70, 230, 410):
                    spin.setCurrentTime(ms)
                    img = QImage(round(f.width() * ratio), round(f.height() * ratio),
                                 QImage.Format.Format_ARGB32_Premultiplied)
                    img.setDevicePixelRatio(ratio)
                    img.fill(Qt.GlobalColor.white)
                    f.render(img, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
                    whole = img.copy()
                    p = QPainter(img)
                    p.fillRect(area,Qt.GlobalColor.white)
                    p.end()
                    images.append((whole, img))
                self.assertNotEqual(images[0][0], images[1][0])         # the control: it turns
                for _, outside in images[1:]:
                    self.assertEqual(outside, images[0][1])

    def test_overlay_swallows_the_pointer(self):
        f = self.shown(Form((Field("a", "A"),), state="loading"))
        self.assertIs(f.childAt(QPoint(100, 40)), f._overlay)

    def test_classes_are_listed_in_dom_order_of_the_probe(self):
        f = Form((Field("a", "A"),), state="success error", rules={})
        self.assertEqual(f.classes(), "initial success error")


class ValidationTest(QtCase):
    def form(self, items=(*TWO, MessageItem("error"), MessageItem("success", "Done", "Ok."),
                         Submit()), **settings):
        f = self.shown(Form(items, rules=RULES, settings=Settings(**settings)))
        return f

    def test_a_form_with_rules_starts_initial_and_nothing_is_checked_on_blur(self):
        f = self.form()
        self.assertEqual(f.classes(), "initial")
        f.field("name").field.setFocus()
        f.field("email").field.setFocus()
        self.assertEqual((f.classes(), f.error_fields()), ("initial", []))

    def test_failed_submit_flags_fields_lists_prompts_and_focuses_the_first(self):
        f = self.form()
        failed = []
        f.failed.connect(failed.append)
        f.field("email").field.setFocus()
        f.submit()
        self.assertEqual(f.classes(), "error")
        self.assertEqual(f.error_fields(), ["name", "email"])
        self.assertEqual(f.message_texts(),
                         "error:Name must have a value;Email must be a valid e-mail")
        self.assertEqual(f.focus_name(), "name")
        self.assertEqual((f.submits, f.failures), (0, 1))
        self.assertEqual(failed, [["Name must have a value", "Email must be a valid e-mail"]])
        self.assertEqual(f.prompt_texts(), "", "no inline prompts in message-list mode")

    def test_the_error_message_replaces_its_static_content_and_grows_the_form(self):
        f = self.form()
        before = f.height()
        f.submit()
        self.assertEqual(f.layout_info()["messages"]["error"][0].height(), 72.1875)
        self.assertGreater(f.height(), before)

    def test_successful_submit_empties_the_error_message_and_shows_success(self):
        f = self.form()
        sent = []
        f.submitted.connect(sent.append)
        f.submit()
        self.type_into(f, "name", "Ada")
        self.type_into(f, "email", "a@b.co")
        f.submit()
        self.assertEqual(f.classes(), "success")
        self.assertEqual(f.message_texts(), "success:Done")
        self.assertEqual(f.error_fields(), [])
        self.assertEqual((f.submits, f.failures), (1, 1))
        self.assertEqual(sent, [{"name": "Ada", "email": "a@b.co"}])

    def test_after_the_first_submit_a_blur_rechecks_the_field_and_the_form(self):
        f = self.form()
        f.submit()
        f.field("name").field.setText("Ada")      # input event; the debounce has not run
        f.field("email").field.setFocus()         # focus leaves name: blur
        self.assertEqual(f.error_fields(), ["email"])
        self.assertEqual(f.message_texts(), "error:Email must be a valid e-mail")

    def test_a_blur_does_not_call_the_callbacks(self):
        f = self.form()
        f.submit()
        f.field("name").field.setText("Ada")
        f.field("email").field.setText("a@b.co")
        f.field("email").field.setFocus()
        f.field("name").field.setFocus()
        self.assertEqual(f.classes(), "success", "every field valid: the form turns success")
        self.assertEqual((f.submits, f.failures), (0, 1), "yet onSuccess is not called")

    def test_change_revalidates_200_ms_after_the_last_keystroke(self):
        f = self.form()
        f.submit()
        f.field("name").field.setFocus()
        QTest.keyClicks(f.field("name").field, "Ada")
        self.assertEqual(f.error_fields(), ["name", "email"], "not yet")
        QTest.qWait(120)
        QTest.keyClicks(f.field("name").field, "!")
        QTest.qWait(120)
        self.assertEqual(f.error_fields(), ["name", "email"], "the second key restarted the wait")
        QTest.qWait(150)
        self.assertEqual(f.error_fields(), ["email"])

    def test_on_change_checks_before_any_submit_and_drops_initial(self):
        f = self.form(on="change")
        f.field("name").field.setFocus()
        QTest.keyClicks(f.field("name").field, "A")
        QTest.qWait(260)
        self.assertEqual(f.classes(), "error")
        self.assertEqual(f.error_fields(), ["email"])

    def test_on_blur_checks_a_field_when_it_loses_focus(self):
        f = self.form(on="blur")
        f.field("name").field.setFocus()
        f.field("email").field.setFocus()
        self.assertEqual(f.classes(), "error", "the blur check validates the whole form too")
        self.assertEqual(f.error_fields(), ["name", "email"])

    def test_revalidate_off_leaves_fields_unchecked_after_the_first_submit(self):
        f = self.form(revalidate=False)
        f.submit()
        f.field("name").field.setText("Ada")
        f.field("email").field.setFocus()
        QTest.qWait(260)
        self.assertEqual(f.error_fields(), ["name", "email"])

    def test_error_focus_off_leaves_focus_alone(self):
        f = self.form(error_focus=False)
        f.field("email").field.setFocus()
        f.submit()
        self.assertEqual(f.focus_name(), "email")

    def test_enter_submits_and_escape_blurs(self):
        f = self.form()
        f.field("email").field.setFocus()
        QTest.keyClick(f.field("email").field, Qt.Key.Key_Return)
        self.assertEqual(f.failures, 1)
        self.assertEqual(f.focus_name(), "name")
        QTest.keyClick(f.field("name").field, Qt.Key.Key_Escape)
        self.assertIsNone(f.focus_name())

    def test_ctrl_enter_does_not_submit(self):
        f = self.form()
        f.field("name").field.setFocus()
        QTest.keyClick(f.field("name").field, Qt.Key.Key_Return,
                       Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(f.failures, 0)

    def test_clicking_the_button_submits(self):
        f = self.form()
        QTest.mouseClick(f.button(), Qt.MouseButton.LeftButton)
        self.assertEqual(f.failures, 1)


class InlineValidationTest(QtCase):
    def form(self):
        rules = {"name": {"rules": [{"type": "notEmpty", "prompt": "Please enter your name"}]},
                 "email": ["email"]}
        return self.shown(Form((*TWO, Submit()), rules=rules, settings=Settings(inline=True)))

    def test_failed_fields_show_their_own_prompts_and_no_list(self):
        f = self.form()
        f.submit()
        self.assertEqual(f.prompt_texts(),
                         "name:Please enter your name|email:Email must be a valid e-mail")
        self.assertEqual(f.field("name").prompt_text, "Please enter your name")
        self.assertEqual(f.message_texts(), "")
        self.assertEqual(f.classes(), "error")

    def test_prompts_make_their_field_taller_and_move_the_next_block(self):
        f = self.form()
        before = [f.layout_info()["fields"][n].y() for n in ("name", "email")]
        f.submit()
        after = [f.layout_info()["fields"][n].y() for n in ("name", "email")]
        self.assertEqual(after[0], before[0])
        self.assertEqual(after[1] - before[1], 38.0, "100 px field instead of 62, plus margin")

    def test_a_valid_field_loses_its_prompt_and_the_form_keeps_its_class(self):
        f = self.form()
        f.submit()
        f.field("name").field.setText("Ada")
        QTest.qWait(260)                    # revalidated; the name prompt is scaling out
        self.assertEqual(f.error_fields(), ["email"])
        self.assertEqual(f.prompt_texts().split("|")[0], "name:Please enter your name")
        QTest.qWait(250)
        self.assertEqual(f.prompt_texts(), "email:Email must be a valid e-mail")
        self.assertEqual(f.classes(), "error", "inline mode never re-evaluates the form")
        self.assertFalse(f.field("name").error)

    def test_several_failures_of_one_field_are_kept_but_the_first_is_painted(self):
        rules = {"name": ["notEmpty", "minLength[3]"]}
        f = self.shown(Form((Field("name", "Name"),), rules=rules,
                            settings=Settings(inline=True)))
        f.submit()
        self.assertEqual(f.prompts("name"), ["Name must have a value",
                                             "Name must be at least 3 characters"])
        self.assertEqual(f.field("name").prompt_text, "Name must have a value")


class FormFieldSetErrorTest(QtCase):
    def test_set_error_adds_the_class_and_a_prompt_only_with_it(self):
        from fomantic_qt.form import FormField
        w = FormField("Name", width=368)
        w.set_error(True, "Oops")
        self.assertTrue(w.error)
        self.assertEqual((w.prompt_text, w.sizeHint().height()), ("Oops", 100))
        w.set_error(False, "ignored")
        self.assertEqual((w.prompt_text, w.sizeHint().height()), (None, 62))

    def test_show_prompt_scales_in_over_200_ms_from_0_8(self):
        from fomantic_qt.form import FormField
        w = FormField("Name", width=368)
        w.show_prompt("Oops")
        a = w.prompt_animation()
        self.assertTrue(w.error)
        self.assertEqual((w.prompt_phase(), w.prompt_scale(), w.prompt_opacity()), ("in", 0.8, 0.0))
        self.assertEqual(w.sizeHint().height(), 100, "the prompt takes its room at once")
        a.pause()
        a.setCurrentTime(100)               # `ease` at 0.5 is 0.8024
        self.assertAlmostEqual(w.prompt_opacity(), 0.8024, places=3)
        self.assertAlmostEqual(w.prompt_scale(), 0.8 + 0.2 * 0.8024, places=3)
        a.resume()
        QTest.qWait(150)
        self.assertEqual((w.prompt_phase(), w.prompt_scale(), w.prompt_opacity()),
                         ("shown", 1.0, 1.0))

    def test_hide_prompt_drops_error_at_once_and_the_prompt_when_it_has_scaled_out(self):
        from fomantic_qt.form import FormField
        w = FormField("Name", width=368, error=True, prompt="Oops")
        gone = []
        w.prompt_gone.connect(lambda: gone.append(True))
        w.hide_prompt()
        a = w.prompt_animation()
        self.assertFalse(w.error)
        self.assertEqual((w.prompt_text, w.prompt_phase()), ("Oops", "out"))
        self.assertEqual(w.sizeHint().height(), 100, "still in the layout while it scales out")
        a.pause()
        a.setCurrentTime(199)               # scaleOut ends at 0.9 and opacity 0
        self.assertAlmostEqual(w.prompt_scale(), 0.9, places=3)
        self.assertAlmostEqual(w.prompt_opacity(), 0.0, places=3)
        a.resume()
        QTest.qWait(50)
        self.assertEqual((w.prompt_text, gone), (None, [True]))
        self.assertEqual(w.sizeHint().height(), 62)

    def test_hide_without_a_prompt_only_clears_error_and_show_during_out_keeps_it(self):
        from fomantic_qt.form import FormField
        w = FormField("Name", width=368)
        w.set_error(True)
        w.hide_prompt()
        self.assertEqual((w.error, w.prompt_text, w.prompt_phase()), (False, None, "shown"))
        w = FormField("Name", width=368, error=True, prompt="Oops")
        w.hide_prompt()
        w.show_prompt("Again")
        self.assertEqual((w.error, w.prompt_text, w.prompt_phase(), w.prompt_scale()),
                         (True, "Again", "shown", 1.0))

    def test_label_rect_is_the_label_line_box(self):
        from fomantic_qt.form import FormField
        w = FormField("Name", width=368)
        w.resize(368, 62)
        self.assertEqual(w.label_rect().getRect(), (0.0, 0.0, 368.0, 20.0))


if __name__ == "__main__":
    unittest.main()
