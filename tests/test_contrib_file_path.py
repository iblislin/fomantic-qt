# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.contrib.file_path``: the value and its signal, the text on the line, where the dialog
opens, the check of a path, the texts, the pixels at the scales 1.0 and 1.5, and the lifetime.

No test opens a dialog: a picker of the test's own is given, or QFileDialog's functions are replaced.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QAccessible, QColor, QDropEvent, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QVBoxLayout, QWidget

from fomantic_qt.contrib import file_path
from fomantic_qt.contrib.file_path import MODES, TEXTS, FilePathField, native_picker
from fomantic_qt.form import FormField
from tests.qt_cleanup import QtCleanup
from tests.test_contrib_download import tooltip_images, tooltip_text

SCALES = (1.0, 1.5)
LONG = "/srv/" + "a long folder name/" * 12 + "end"


class Picker:
    """In place of the dialog: it returns ``answer`` and keeps what it was asked."""

    def __init__(self, answer=""):
        self.answer, self.calls = answer, []

    def __call__(self, parent, mode, caption, start, filters):
        self.calls.append((mode, caption, start, filters))
        return self.answer

    @property
    def start(self):
        return self.calls[-1][2]


class FieldCase(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def field(self, *args, **kwargs) -> FilePathField:
        kwargs.setdefault("picker", Picker())
        return self.track(FilePathField(*args, **kwargs))

    def placed(self, *args, width=420, **kwargs) -> FilePathField:
        """A shown field in a layout ``width`` px wide, without the focus."""
        window = QWidget()
        window.resize(width, 60)
        box = QVBoxLayout(window)
        box.setContentsMargins(0, 0, 0, 0)
        kwargs.setdefault("picker", Picker())
        field = FilePathField(*args, **kwargs)
        box.addWidget(field)
        box.addStretch()
        self.shown(window)
        QApplication.processEvents()
        if QApplication.focusWidget() is not None:
            QApplication.focusWidget().clearFocus()
        for track in field.tracks():
            track.anim.setCurrentTime(track.anim.duration())
        QApplication.processEvents()
        return field

    def heard(self, field) -> list[str]:
        out = []
        field.chosen.connect(out.append)
        return out


class ValueTest(FieldCase):
    def test_a_new_field_has_no_path(self):
        for value in (None, ""):
            field = self.field(value=value)
            self.assertIsNone(field.value())
            self.assertEqual(field.mode, "folder")

    def test_the_first_value_and_a_path_object(self):
        self.assertEqual(self.field("open", Path("/a/b.txt")).value(), str(Path("/a/b.txt")))
        with self.assertRaises(TypeError):
            self.field().set_value(b"/bytes")

    def test_code_sends_no_signal(self):
        field = self.field(default_text=lambda: "D")
        heard = self.heard(field)
        for value in ("/a", "/b", None, "/a", "/a", ""):
            field.set_value(value)
        field.set_problem("wrong")
        field.refresh()
        self.assertEqual(heard, [])

    def test_a_selection_sends_the_path(self):
        field = self.field(picker=Picker("/picked"))
        heard = self.heard(field)
        field.browse_button.click()
        self.assertEqual((field.value(), heard), ("/picked", ["/picked"]))

    def test_the_same_path_again_is_a_selection_too(self):
        field = self.field(value="/picked", picker=Picker("/picked"))
        heard = self.heard(field)
        field.browse_button.click()
        self.assertEqual(heard, ["/picked"])

    def test_a_cancelled_dialog_changes_nothing(self):
        for answer in ("", None):
            field = self.field(value="/keep", picker=Picker(answer))
            field.set_problem("late")
            heard = self.heard(field)
            field.browse_button.click()
            self.assertEqual((field.value(), heard, field.problem()), ("/keep", [], "late"))

    def test_clear_goes_back_to_the_default(self):
        field = self.field(value="/a", default_text=lambda: "Default (now: /d)")
        heard = self.heard(field)
        field.clear_button.click()
        self.assertIsNone(field.value())
        self.assertEqual((heard, field.shown_text()), ([""], "Default (now: /d)"))

    def test_the_value_is_set_when_the_signal_comes(self):
        field = self.field(picker=Picker("/picked"))
        seen = []
        field.chosen.connect(lambda path: seen.append((path, field.value())))
        field.browse()
        self.assertEqual(seen, [("/picked", "/picked")])

    def test_an_unknown_mode_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "unknown mode"):
            self.field("directory")


class LineTest(FieldCase):
    def test_the_user_cannot_type_paste_or_drop(self):
        field = self.placed(value="/keep")
        line = field.line_edit
        line.setFocus()
        QApplication.clipboard().setText("/pasted")
        QTest.keyClicks(line, "typed")
        for key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            QTest.keyClick(line, key)
        QTest.keyClick(line, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
        self.assertFalse(line.acceptDrops())
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile("/dropped")])
        data.setText("/dropped")
        QApplication.sendEvent(line, QDropEvent(
            QPointF(5, 5), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier))
        self.assertEqual((line.text(), field.value()), ("/keep", "/keep"))

    def test_the_user_can_select_and_copy_the_path(self):
        field = self.placed(value="/srv/x")
        field.line_edit.setFocus()
        for key in (Qt.Key.Key_A, Qt.Key.Key_C):
            QTest.keyClick(field.line_edit, key, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(QApplication.clipboard().text(), "/srv/x")

    def test_a_long_path_starts_at_the_left(self):
        field = self.placed(value=LONG)
        line = field.line_edit

        def first():
            line.grab()                 # (the line scrolls when it paints)
            return line.cursorPositionAt(QPoint(1, line.height() // 2))
        self.assertEqual((line.cursorPosition(), first()), (0, 0))
        line.end(False)                 # (the control: it can show the end)
        self.assertGreater(first(), 50)
        field.set_value(LONG + "2")
        self.assertEqual(first(), 0)

    def test_the_tooltip_is_the_whole_text_and_literal(self):
        path = "/srv/<img src='x.png'><b>a</b> & b"
        field = self.field(value=path)
        tip = field.line_edit.toolTip()
        above = field.browse_button         # (Qt asks each parent: none may speak for the button)
        while above is not None:
            self.assertEqual(above.toolTip(), "")
            above = above.parentWidget()
        self.assertEqual((tooltip_text(tip), tooltip_images(tip)), (path, []))
        self.assertEqual(field.shown_text(), path)

    def test_the_text_without_a_path(self):
        self.assertEqual(self.field().shown_text(), "No folder selected")
        self.assertEqual(self.field("open").shown_text(), "No file selected")
        self.assertEqual(self.field(empty="Nothing yet").shown_text(), "Nothing yet")
        self.assertEqual(self.field(empty="Nothing", default_text=lambda: "D").shown_text(), "D")
        self.assertEqual(self.field(empty="Nothing", default_text=lambda: None).shown_text(),
                         "Nothing")
        self.assertEqual(self.field().line_edit.text(), "")     # not a text to select or copy

    def test_refresh_asks_for_the_default_again(self):
        now = ["one"]
        field = self.field(default_text=lambda: now[0])
        now[0] = "two"
        self.assertEqual(field.shown_text(), "one")
        field.refresh()
        self.assertEqual(field.shown_text(), "two")


class ClearButtonTest(FieldCase):
    def test_it_is_there_only_with_a_default(self):
        self.assertIsNone(self.placed(value="/a").clear_button)
        field = self.placed(value="/a", default_text=lambda: "D")
        self.assertTrue(field.clear_button.isVisible())

    def test_it_is_enabled_only_with_a_path(self):
        field = self.field(default_text=lambda: "D")
        self.assertFalse(field.clear_button.isEnabled())
        field.set_value("/a")
        self.assertTrue(field.clear_button.isEnabled())

    def test_a_disabled_field_does_not_lose_the_state(self):
        field = self.field(value="/a", default_text=lambda: "D")
        field.setEnabled(False)
        self.assertFalse(field.clear_button.isEnabled())
        field.set_value(None)
        field.setEnabled(True)
        self.assertFalse(field.clear_button.isEnabled())
        self.assertTrue(field.browse_button.isEnabled())

    def test_the_focus_stays_in_the_field_after_clear(self):
        field = self.placed(value="/a", default_text=lambda: "D")
        field.window().activateWindow()
        field.clear_button.setFocus()
        self.assertTrue(field.clear_button.hasFocus())      # control
        QTest.keyClick(field.clear_button, Qt.Key.Key_Space)
        self.assertIsNone(field.value())
        self.assertTrue(field.browse_button.hasFocus())


class StartTest(FieldCase):
    """Where the dialog opens. Every case runs with a working directory that must not show up."""

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = os.path.realpath(folder.name)
        for name in ("start", "there", "cwd"):
            os.mkdir(os.path.join(self.tmp, name))
        self.start, self.there = self.at("start"), self.at("there")
        self.file = self.at("there", "model.bin")
        Path(self.file).touch()
        Path(self.at("cwd", "here.bin")).touch()
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        os.chdir(self.at("cwd"))

    def at(self, *parts):
        return os.path.join(self.tmp, *parts)

    def opened(self, mode, value, start="given", **kwargs):
        field = self.field(mode, value, start_folder=self.start if start == "given" else start,
                           **kwargs)
        field.browse_button.click()
        got = field._picker.start
        self.assertTrue(os.path.isabs(got), got)
        self.assertNotIn(self.at("cwd"), got)
        return got

    def test_the_current_path(self):
        self.assertEqual(self.opened("folder", self.there), self.there)
        for mode in ("open", "save"):
            self.assertEqual(self.opened(mode, self.file), self.file)
        self.assertEqual(self.opened("open", self.there), self.there)

    def test_a_file_in_a_field_for_a_folder(self):
        self.assertEqual(self.opened("folder", self.file), self.there)

    def test_the_nearest_parent_that_exists(self):
        gone = self.at("there", "no", "such", "x.bin")
        self.assertEqual(self.opened("folder", gone), self.there)
        self.assertEqual(self.opened("open", gone), self.there)
        self.assertEqual(self.opened("save", gone), self.at("there", "x.bin"))
        self.assertEqual(self.opened("open", self.at("there", "gone.bin")), self.there)

    def test_a_root_is_not_a_useful_parent(self):
        self.assertEqual(self.opened("folder", "/no-such-folder-73/a/b"), self.start)

    def test_the_start_folder(self):
        for value in (None, "here.bin", os.path.join("..", "cwd", "here.bin")):
            with self.subTest(value=value):
                self.assertEqual(self.opened("open", value), self.start)
        self.assertEqual(self.opened("folder", None, self.at("start", "not", "yet")), self.start)
        self.assertEqual(self.opened("folder", None, Path(self.start)), self.start)

    def test_a_function_for_the_start_folder_is_asked_at_each_click(self):
        asked = []

        def start():
            asked.append(1)
            os.makedirs(self.at("made"), exist_ok=True)     # it may make the folder
            return self.at("made")
        field = self.field(start_folder=start)
        self.assertEqual(asked, [])
        field.browse()
        field.browse()
        self.assertEqual((len(asked), field._picker.start), (2, self.at("made")))

    def test_the_home_folder_is_the_last(self):
        with mock.patch.dict(os.environ, {"HOME": self.there, "USERPROFILE": self.there}):
            for start in (None, "", "relative", lambda: None, "/no-such-folder-73/a"):
                with self.subTest(start=start):
                    self.assertEqual(self.opened("folder", None, start), self.there)
            self.assertEqual(self.opened("folder", "~/x", None), self.there)
        with mock.patch.dict(os.environ, {"HOME": "/no-such-folder-73/h",
                                          "USERPROFILE": "/no-such-folder-73/h"}):
            self.assertEqual(self.opened("folder", None, None), os.path.abspath(os.sep))


class DialogTest(FieldCase):
    def test_what_the_picker_gets(self):
        for mode, caption in (("folder", "Select a folder"), ("open", "Select a file"),
                              ("save", "Save as")):
            field = self.field(mode, filters="Models (*.bin)")
            field.browse()
            got_mode, got_caption, _start, filters = field._picker.calls[0]
            self.assertEqual((got_mode, got_caption, filters), (mode, caption, "Models (*.bin)"))
        field = self.field(caption="Where?")
        field.browse()
        self.assertEqual(field._picker.calls[0][1], "Where?")

    def test_the_default_is_the_dialog_of_the_platform(self):
        parent = self.track(QWidget())
        with mock.patch.object(QFileDialog, "getExistingDirectory", return_value="/n") as get:
            self.assertEqual(native_picker(parent, "folder", "C", "/s", "F"), "/n")
            get.assert_called_once_with(parent, "C", "/s")      # (no option: the native one)
        for mode, name in (("open", "getOpenFileName"), ("save", "getSaveFileName")):
            with mock.patch.object(QFileDialog, name, return_value=("/f", "")) as get:
                self.assertEqual(native_picker(parent, mode, "C", "/s", "F"), "/f")
                get.assert_called_once_with(parent, "C", "/s", "F")
        self.assertIs(self.field(picker=None)._picker, native_picker)

    def test_one_dialog_at_a_time(self):
        calls = []

        def picker(*_args):
            calls.append(1)
            field.browse()                  # a click while the dialog is open
            return "/x"
        field = self.field(picker=picker)
        field.browse()
        self.assertEqual((len(calls), field.value()), (1, "/x"))
        field.browse()
        self.assertEqual(len(calls), 2)     # the first one is over

    def test_a_dialog_that_raises_does_not_block_the_next_one(self):
        def broken(*_args):
            raise OSError("no portal")
        field = self.field(picker=broken)
        with self.assertRaises(OSError):
            field.browse()
        field._picker = Picker("/x")
        field.browse()
        self.assertEqual(field.value(), "/x")

    def test_the_window_can_go_while_the_dialog_is_open(self):
        window = QWidget()
        heard = []

        def picker(*_args):
            window.deleteLater()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            return "/x"
        field = FilePathField(picker=picker, parent=window)
        field.chosen.connect(heard.append)
        field.browse()
        self.assertEqual(heard, [])


class ProblemTest(FieldCase):
    @staticmethod
    def check(path):
        return "Not there" if "gone" in path else None

    def test_validate_shows_its_problem_and_keeps_the_value(self):
        field = self.field(value="/gone", validate=self.check)
        self.assertEqual((field.problem(), field.value()), ("Not there", "/gone"))
        self.assertTrue(field.error)
        self.assertEqual(field.prompt_lines(), ["Not there"])
        field.set_value("/fine")
        self.assertEqual((field.problem(), field.error, field.prompt_lines()), ("", False, []))

    def test_validate_is_not_asked_without_a_path(self):
        asked = []
        field = self.field(default_text=lambda: "D", validate=asked.append)
        field.refresh()
        self.assertEqual(asked, [])
        field.set_value("/a")
        self.assertEqual(asked, ["/a"])

    def test_a_late_problem(self):
        field = self.field(value="/a")
        field.set_problem("No answer")
        self.assertEqual((field.problem(), field.error), ("No answer", True))
        field.set_problem(None)
        self.assertEqual((field.problem(), field.error), ("", False))

    def test_a_late_problem_wins_and_goes_back_to_the_check(self):
        field = self.field(value="/gone", validate=self.check)
        field.set_problem("No answer")
        self.assertEqual(field.prompt_lines(), ["No answer"])
        field.set_problem("")
        self.assertEqual(field.prompt_lines(), ["Not there"])

    def test_a_new_value_removes_the_problem(self):
        for change in (lambda f: f.set_value("/b"), lambda f: f.set_value(None),
                       lambda f: f.browse(), lambda f: f.clear_button.click()):
            field = self.field(value="/a", default_text=lambda: "D", picker=Picker("/c"))
            field.set_problem("No answer")
            change(field)
            self.assertEqual((field.problem(), field.error), ("", False))

    def test_the_same_value_from_code_keeps_it_and_the_user_removes_it(self):
        field = self.field(value="/a", picker=Picker("/a"))
        field.set_problem("No answer")
        field.set_value("/a")
        field.refresh()
        self.assertEqual(field.problem(), "No answer")
        field.browse()                          # the user tries the same folder again
        self.assertEqual(field.problem(), "")

    def test_refresh_checks_again(self):
        state = ["wrong"]
        field = self.field(value="/a", validate=lambda _p: state[0])
        state[0] = None
        field.refresh()
        self.assertEqual(field.problem(), "")

    def test_the_field_does_not_look_at_the_disk(self):
        """A folder on a network drive that does not answer blocks each of these calls."""
        def blocked(*_args, **_kwargs):
            raise AssertionError("asked the disk")
        with mock.patch.multiple(os.path, exists=blocked, isdir=blocked, isfile=blocked), \
                mock.patch.object(os, "stat", blocked):
            field = self.field(value="//server/share/a", default_text=lambda: "D",
                               start_folder="//server/share")
            field.set_value("//server/share/b")
            field.set_problem("No answer")
            field.refresh()
            field.set_value(None)
            with self.assertRaisesRegex(AssertionError, "asked the disk"):      # control
                field.start_path()

    def test_the_error_of_a_form_around_it_does_not_remove_the_problem(self):
        field = FilePathField(value="/gone", validate=self.check, picker=Picker())
        outer = self.track(FormField("Outer", width=None, control=field))
        self.assertEqual(field.problem(), "Not there")
        self.assertTrue(field.error)
        self.assertEqual(outer.value(), "/gone")
        outer.set_error(True)
        outer.set_error(False)
        self.assertEqual((field.error, field.prompt_lines()), (True, ["Not there"]))
        field.set_value("/fine")
        outer.set_error(True)
        self.assertTrue(field.error)
        outer.set_error(False)
        self.assertFalse(field.error)


class TextsTest(FieldCase):
    def test_zh_tw(self):
        field = self.field(locale="zh_TW", default_text=lambda: "")
        self.assertEqual((field.browse_button.text(), field.clear_button.text(),
                          field.shown_text()), ("瀏覽", "清除", "尚未選擇資料夾"))
        field.browse()
        self.assertEqual(field._picker.calls[0][1], "選擇資料夾")

    def test_every_locale_has_every_key(self):
        for locale, texts in TEXTS.items():
            self.assertEqual(tuple(texts), file_path.TEXT_KEYS, locale)
            self.assertTrue(set(MODES) <= set(texts))

    def test_a_given_text_wins(self):
        field = self.field("open", texts={"browse": "Pick", "open": "Pick one"}, locale="zh-TW")
        field.browse()
        self.assertEqual((field.browse_button.text(), field._picker.calls[0][1],
                          field.shown_text()), ("Pick", "Pick one", "尚未選擇檔案"))

    def test_an_unknown_key_or_locale_is_an_error(self):
        for kwargs, error in (({"texts": {"brwse": "x"}}, ValueError),
                              ({"texts": {"browse": 1}}, TypeError),
                              ({"locale": "fr"}, ValueError)):
            with self.assertRaises(error):
                self.field(**kwargs)


class AccessibleTest(FieldCase):
    def test_the_line_has_a_name_and_its_problem(self):
        self.assertEqual(self.field().line_edit.accessibleName(), "Select a folder")
        field = self.field(label="Recordings", value="/a")
        field.set_problem("No answer")
        face = QAccessible.queryAccessibleInterface(field.line_edit)
        self.assertEqual([face.text(t) for t in (QAccessible.Text.Name, QAccessible.Text.Value,
                                                 QAccessible.Text.Description)],
                         ["Recordings", "/a", "No answer"])
        self.assertTrue(face.state().readOnly)
        field.set_problem("")
        self.assertEqual(field.line_edit.accessibleDescription(), "")

    def test_the_tab_key_goes_from_left_to_right(self):
        field = self.placed(value="/a", default_text=lambda: "D")
        field.window().activateWindow()
        field.setFocus(Qt.FocusReason.TabFocusReason)
        seen = []
        for _ in range(3):
            seen.append(QApplication.focusWidget())
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
        self.assertEqual(seen, [field.line_edit, field.browse_button, field.clear_button])


# -- pixels -------------------------------------------------------------------------------

def picture(widget: QWidget, scale: float) -> QImage:
    img = QImage(round(widget.width() * scale), round(widget.height() * scale),
                 QImage.Format.Format_RGB32)
    img.setDevicePixelRatio(scale)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    widget.render(p, QPoint(), renderFlags=QWidget.RenderFlag.DrawChildren)
    p.end()
    return img


def dark_rows(img: QImage, left: int, right: int) -> tuple[int, int]:
    """The first and the last row between two columns that hold ink much darker than a button."""
    rows = [y for y in range(img.height())
            if any(img.pixelColor(x, y).lightness() < 150 for x in range(left, right))]
    return rows[0], rows[-1]


class PixelTest(FieldCase):
    """The field at 1.0 and 1.5, in English and in Traditional Chinese."""

    FIELDS = tuple((locale, value, scale) for locale in TEXTS for value in (None, "/srv/a")
                   for scale in SCALES)
    ERROR = QColor("#e0b4b4")
    GREY = QColor("#e0e1e2")

    def each(self, check):
        for locale, value, scale in self.FIELDS:
            with self.subTest(locale=locale, value=value, scale=scale):
                field = self.placed(value=value, locale=locale, default_text=lambda: "D")
                check(field, picture(field, scale), scale)

    def test_the_line_and_the_buttons_have_one_height_and_touch(self):
        def check(field, _img, _scale):
            line = field.line_edit.parentWidget()
            boxes = [line.field_rect().toRect(), field.browse_button.geometry(),
                     field.clear_button.geometry()]
            self.assertEqual({(b.top(), b.height()) for b in boxes}, {(0, field.height())})
            self.assertEqual([boxes[1].left(), boxes[2].left()],
                             [boxes[0].right() + 1, boxes[1].right() + 1])
            self.assertEqual(boxes[2].right() + 1, field.width())
            self.assertGreater(line.sizeHint().height(),            # control: they differ alone
                               field.browse_button.sizeHint().height())
        self.each(check)

    def test_only_the_outer_corners_are_round(self):
        white = QColor("#ffffff").rgb()
        def check(field, img, _scale):
            right, bottom = img.width() - 1, img.height() - 1
            for x, y in ((0, 0), (0, bottom), (right, 0), (right, bottom)):
                self.assertEqual(img.pixel(x, y), white, (x, y))
            for button in (field.browse_button, field.clear_button):
                wanted = button is field.clear_button
                self.assertEqual(button.corners, (False, wanted, wanted, False))
            x = round((field.browse_button.x() + 2) * img.devicePixelRatio())
            for y in (0, bottom):                   # the grey goes up to the edge at the joint
                self.assertEqual(img.pixelColor(x, y), self.GREY)
        self.each(check)

    def test_the_text_of_a_button_is_in_the_middle(self):
        def check(field, img, scale):
            b = field.browse_button.geometry()
            top, bottom = dark_rows(img, round((b.left() + 6) * scale), round((b.right() - 6) * scale))
            above, below = top, img.height() - 1 - bottom
            # (capitals stand on the baseline, so there is a little more room below)
            self.assertLessEqual(abs(above - below), 4 * scale, (above, below))
        self.each(check)

    def test_the_text_is_as_much_lower_as_the_bar_is_higher(self):
        from fomantic_qt.button import Button
        for text in ("Browse", "瀏覽"):
            field = self.placed(texts={"browse": text})
            alone = self.shown(Button(text))
            tops = [dark_rows(picture(w, 1.0), 6, w.width() - 6)[0]
                    for w in (alone, field.browse_button)]
            more = (field.browse_button.height() - alone.sizeHint().height()) / 2
            self.assertGreaterEqual(more, 1)
            self.assertEqual(tops[1] - tops[0], more)

    def test_the_line_has_no_edge_and_no_round_corner_at_the_button(self):
        def check(field, img, scale):
            x = round(field.browse_button.x() * scale) - 2      # (the last one is a mitre)
            line = round(field.browse_button.height() * scale)
            if scale == 1.0:            # (at 1.5 the joint can be in the middle of a pixel)
                self.assertEqual(img.pixelColor(x, 0), img.pixelColor(x // 2, 0))   # the border
                self.assertNotEqual(img.pixelColor(x, 0), QColor("#ffffff"))
                self.assertEqual(img.pixelColor(x + 1, line // 2), QColor("#ffffff"))
                self.assertNotEqual(img.pixelColor(0, line // 2), QColor("#ffffff"))    # control
        self.each(check)

    def test_a_line_divides_the_two_buttons(self):
        def check(field, img, scale):
            x, y = field.clear_button.x() * scale, round(4 * scale)
            shades = [img.pixelColor(c, y).lightness() for c in range(int(x) - 1, int(x) + 3)]
            left = img.pixelColor(round(x - 4 * scale), y).lightness()
            self.assertLess(min(shades), left - 8)
        self.each(check)

    def test_the_error_goes_around_the_whole_bar(self):
        def check(field, _img, scale):
            field.set_problem("No answer")
            QApplication.processEvents()
            for track in field.tracks():
                track.anim.setCurrentTime(track.anim.duration())
            img = picture(field, scale)
            bar = round(field.browse_button.height() * scale)
            for w in (field.line_edit.parentWidget(), field.browse_button, field.clear_button):
                x = round((w.x() + w.width() / 2) * scale)
                for y in (0, bar - 1):
                    with self.subTest(x=x, y=y):
                        self.assertEqual(img.pixelColor(x, y), self.ERROR)
            self.assertEqual(img.pixelColor(img.width() - 1, bar // 2), self.ERROR)
            self.assertGreater(field.height(), field.browse_button.height() + 20)   # the prompt
        self.each(check)

    def test_the_layout_of_other_buttons_is_not_changed(self):
        """The core remembers a button's layout by its text: a bar must not leave its own there."""
        from fomantic_qt.button import Button
        before = self.track(Button("Shared 73")).sizeHint()
        self.placed(texts={"browse": "Shared 73"}).grab()
        self.assertEqual(self.track(Button("Shared 73")).sizeHint(), before)
        self.placed(texts={"browse": "Shared 73 b"}).grab()         # painted before any other
        self.assertEqual(self.track(Button("Shared 73 b")).sizeHint().height(), before.height())


class SizeTest(FieldCase):
    def test_it_takes_the_width_of_its_layout(self):
        self.assertEqual(self.placed(value=LONG, width=700).width(), 700)

    def test_a_long_path_does_not_make_it_wider(self):
        self.assertEqual(self.field(value=LONG).sizeHint(), self.field(value="/a").sizeHint())
        self.assertLess(self.field(value=LONG, default_text=lambda: "D").minimumSizeHint().width(), 320)

    def test_the_prompt_wraps_and_the_layout_gives_it_the_height(self):
        field = self.placed(value="/a", width=320)
        before = field.height()
        field.set_problem("This folder is on a network drive that does not answer now. " * 2)
        QApplication.processEvents()
        self.assertGreater(len(field.prompt_lines()), 1)
        self.assertGreaterEqual(field.window().minimumSizeHint().height(), before + 40)
        self.assertGreaterEqual(field.height(), round(field.prompt_rect().bottom()))

    def test_setting_the_same_value_does_no_work(self):
        field = self.placed(value="/a", validate=lambda _p: "wrong")
        with mock.patch.object(type(field), "updateGeometry") as asked, \
                mock.patch.object(type(field), "update") as painted:
            field.set_value("/a")
            field.refresh()
        self.assertEqual((asked.call_count, painted.call_count), (0, 0))


if __name__ == "__main__":
    unittest.main()
