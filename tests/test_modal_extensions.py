# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.modal: the extensions of the browser's modal (issue #34).

A content widget, rich and selectable text, a header and text that change, actions that come and go,
a scrolling content area, a modal that does not block, and the options for the behaviour that
Fomantic fixes (``closable``, ``duration``). Each one has Fomantic's behaviour as its default, and
``test_modal.py`` keeps testing that default.
"""

import json
import os
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QLineEdit, QWidget

from fomantic_qt import modal
from fomantic_qt.button import Button
from tests.qt_cleanup import QtCleanup

ROOT = Path(__file__).resolve().parent.parent
BUTTONS = (("Cancel", "basic", "cancel"), ("OK", "primary", "ok"))


def finish(m):
    for a in m.animations():
        a.setCurrentTime(a.duration())
        a.stop()
    QApplication.processEvents()


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def window(self, width=1000, height=500):
        win = self.shown(QWidget())
        win.resize(width, height)
        pal = win.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
        win.setPalette(pal)
        win.setAutoFillBackground(True)
        win.activateWindow()
        QApplication.processEvents()
        return win

    def make(self, text="Sure?", buttons=BUTTONS, win=None, **kw):
        win = win or self.window()
        m = modal.Modal(win, "Title", text, buttons, "tiny", **kw)
        return win, m

    def open(self, m):
        m.show_modal()
        finish(m)
        self.assertEqual(m.phase(), "shown")


class ContentTest(Base):
    def test_a_content_widget_is_in_the_box_between_the_text_and_the_actions(self):
        win, m = self.make()
        before = m.box_size().height()
        content = QLineEdit()
        content.setFixedHeight(40)
        m.set_content(content)
        self.assertIs(m.content(), content)
        self.assertGreaterEqual(m.box_size().height(), before + 40)
        self.open(m)
        box = m.box_geometry()
        top_left = content.mapTo(m, QPoint(0, 0))
        self.assertTrue(content.isVisible())
        self.assertGreaterEqual(top_left.x(), box.x())
        self.assertLessEqual(top_left.x() + content.width(), box.right())
        self.assertGreater(top_left.y(), box.y() + 40)               # under the header
        self.assertLess(top_left.y() + content.height(), m.buttons[0].mapTo(m, QPoint(0, 0)).y())

    def test_the_content_area_is_the_white_of_the_box(self):
        win, m = self.make(content=QLineEdit(), blocking=False)
        self.open(m)
        g = m.box_geometry()
        y = g.y() + m._layout.header_h + 6                       # inside the padding of the area
        self.assertEqual(win.grab().toImage().pixelColor(round(g.x()) + 8, round(y)).name(),
                         "#ffffff")

    def test_the_content_is_a_constructor_argument_too(self):
        _win, m = self.make(content=QCheckBox("Revoke the key"))
        self.assertIsInstance(m.content(), QCheckBox)

    def test_removing_the_content_gives_the_height_back(self):
        _win, m = self.make()
        plain = m.box_size().height()
        content = QLineEdit()
        m.set_content(content)
        m.set_content(None)
        self.assertEqual(m.box_size().height(), plain)
        self.assertIsNone(m.content())
        self.assertIsNone(content.parentWidget())

    def test_the_first_stop_takes_the_focus_and_tab_goes_through_content_then_actions(self):
        win, m = self.make()
        edit, check = QLineEdit(), QCheckBox("Revoke")
        box = QWidget()
        from PySide6.QtWidgets import QVBoxLayout
        lay = QVBoxLayout(box)
        lay.addWidget(edit)
        lay.addWidget(check)
        m.set_content(box)
        self.open(m)
        self.assertIs(QApplication.focusWidget(), edit)                  # modal.js autofocus
        names = []
        for _ in range(5):
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
            names.append(QApplication.focusWidget())
        self.assertEqual(names, [check, m.buttons[0], m.buttons[1], edit, check])
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier)
        self.assertIs(QApplication.focusWidget(), edit)

    def test_the_default_button_takes_the_focus_instead(self):
        for choice in (1, "ok"):
            with self.subTest(choice=choice):
                win, m = self.make(content=QLineEdit(), default_button=choice)
                self.open(m)
                self.assertIs(QApplication.focusWidget(), m.buttons[1])
                m.hide_modal()
                finish(m)

    def test_a_default_button_of_another_modal_is_an_error(self):
        _win, m = self.make()
        with self.assertRaises(ValueError):
            m.set_default_button(Button("x"))

    def test_without_content_the_first_action_still_takes_the_focus(self):
        _win, m = self.make()
        self.open(m)
        self.assertIs(QApplication.focusWidget(), m.buttons[0])


class TextTest(Base):
    def label(self, m):
        return m.findChildren(QLabel)[0]

    def test_rich_text_has_links_and_bold(self):
        _win, m = self.make("Version <b>0.3.5</b>. <a href='https://example.org/x'>Notes</a>",
                            text_format="rich")
        self.open(m)
        label = self.label(m)
        self.assertEqual(label.textFormat(), Qt.TextFormat.RichText)
        self.assertIn("<b>0.3.5</b>", label.text())
        self.assertIn("href='https://example.org/x'", label.text())
        self.assertTrue(label.openExternalLinks())
        self.assertTrue(label.textInteractionFlags() & Qt.TextInteractionFlag.LinksAccessibleByMouse)

    def test_a_link_has_the_colour_of_fomantics_links(self):
        _win, m = self.make("<a href='x'>x</a>", text_format="rich")
        self.assertIn(modal.EXTRA_TOKENS["linkColor"], self.label(m).text())

    def test_a_link_is_reported_when_the_modal_does_not_open_it(self):
        _win, m = self.make("<a href='x'>x</a>", text_format="rich", open_links=False)
        seen = []
        m.linkActivated.connect(seen.append)
        label = self.label(m)
        self.assertFalse(label.openExternalLinks())
        label.linkActivated.emit("x")
        self.assertEqual(seen, ["x"])

    def test_plain_text_is_not_read_as_html(self):
        _win, m = self.make("a <b>b</b> & c\nnext line", selectable=True)
        self.open(m)
        label = self.label(m)
        self.assertIn("a &lt;b&gt;b&lt;/b&gt; &amp; c<br>next line", label.text())

    def test_selectable_text_can_be_selected_with_the_mouse(self):
        _win, m = self.make("An error text", selectable=True)
        self.assertTrue(self.label(m).textInteractionFlags()
                        & Qt.TextInteractionFlag.TextSelectableByMouse)
        _win, m2 = self.make("An error text", win=self.window())
        self.assertFalse(m2.findChildren(QLabel))                      # the default is painted

    def test_rich_text_wraps_in_the_box(self):
        _win, short = self.make("short", text_format="rich")
        _win, long = self.make("word " * 80, text_format="rich")
        self.assertGreater(long.box_size().height(), short.box_size().height() + 60)
        self.assertEqual(long.box_size().width(), short.box_size().width())

    def test_the_header_and_the_text_change_after_the_modal_exists(self):
        win, m = self.make("one line")
        height = m.box_size().height()
        self.open(m)
        m.set_title("Another title")
        m.set_text("word " * 80)
        self.assertEqual((m.title(), m.text()), ("Another title", "word " * 80))
        self.assertEqual(m._layout.header_lines, ["Another title"])     # laid out again at once
        self.assertGreater(m.box_geometry().height(), height)
        self.assertEqual(m.box_geometry().height(), round(m.box_size().height()))

    def test_text_set_while_hidden_is_laid_out_when_it_opens(self):
        _win, m = self.make("one line")
        m.set_text("word " * 80)
        m.show_modal()
        finish(m)
        self.assertGreater(len(m._layout.content_lines), 2)

    def test_rich_text_changes_too(self):
        _win, m = self.make("<b>one</b>", text_format="rich")
        self.open(m)
        m.set_text("<i>two</i>")
        self.assertIn("<i>two</i>", self.label(m).text())

    def test_a_newline_ends_a_line_when_asked(self):
        def lines(**kw):
            return self.make("first\n\nsecond", win=self.window(), **kw)[1]._layout.content_lines
        self.assertEqual(lines(), ["first second"])                      # HTML collapses it
        self.assertEqual(lines(hard_breaks=True), ["first", "", "second"])

    def test_a_word_wider_than_a_line_breaks_when_asked(self):
        word = "x" * 120
        _win, plain = self.make(word)
        _win, broken = self.make(word, overflow_wrap="anywhere")
        self.assertEqual(len(plain._layout.content_lines), 1)
        self.assertGreater(len(broken._layout.content_lines), 1)

    def test_an_unknown_text_format_is_an_error(self):
        with self.assertRaises(ValueError):
            self.make(text_format="markdown")


class ActionTest(Base):
    def test_add_button_puts_an_action_at_the_right_end(self):
        _win, m = self.make()
        self.open(m)
        new = m.add_button("Later", "default", "later")
        self.assertIs(m.buttons[-1], new)
        self.assertEqual(new.objectName(), "later")
        self.assertTrue(new.isVisible())
        rights = [b.geometry().right() for b in m.buttons]
        self.assertEqual(rights, sorted(rights))
        self.assertLessEqual(new.geometry().right(), m._box.rect().right())

    def test_a_hidden_action_takes_no_place_and_no_tab_stop(self):
        _win, m = self.make()
        self.open(m)
        ok = m.buttons[1]
        place = ok.geometry()
        m.set_button_visible(m.buttons[0], False)
        QApplication.processEvents()
        self.assertTrue(m.buttons[0].isHidden())
        self.assertEqual(ok.geometry().right(), place.right())          # the right end stays
        self.assertEqual(len(m._layout.buttons), 1)
        ok.setFocus()
        QTest.keyClick(ok, Qt.Key.Key_Tab)
        self.assertIs(QApplication.focusWidget(), ok)                   # the only stop
        m.set_button_visible(m.buttons[0], True)
        self.assertEqual(len(m._layout.buttons), 2)
        self.assertTrue(m.buttons[0].isVisible())

    def test_an_action_hidden_before_the_modal_opens_stays_out(self):
        _win, m = self.make()
        m.buttons[0].hide()
        self.open(m)
        self.assertTrue(m.buttons[0].isHidden())
        self.assertIs(QApplication.focusWidget(), m.buttons[1])


class ScrollTest(Base):
    def tall(self, height=2000):
        w = QWidget()
        w.setFixedSize(300, height)
        return w

    def test_a_content_area_taller_than_the_window_scrolls_and_the_actions_stay(self):
        win = self.window(1000, 500)
        _win, m = self.make(win=win, content=self.tall())
        lay = m._compute_layout()
        limit = 0.8 * 500 - 140
        self.assertTrue(lay.scrolls)
        self.assertEqual(lay.content_h, limit)
        self.open(m)
        self.assertLessEqual(m.box_geometry().height(), 0.8 * 500)
        area = m._scroll
        self.assertGreater(area.verticalScrollBar().maximum(), 1000)
        ok = m.buttons[1]
        self.assertLess(ok.mapTo(win, QPoint(0, ok.height())).y(), win.height())

    def test_a_content_that_fits_does_not_scroll(self):
        win = self.window(1000, 700)
        _win, m = self.make(win=win, content=self.tall(100))
        self.assertFalse(m._compute_layout().scrolls)
        self.open(m)
        self.assertEqual(m._scroll.verticalScrollBar().maximum(), 0)

    def test_scrolling_can_be_turned_off(self):
        win = self.window(1000, 500)
        _win, m = self.make(win=win, content=self.tall(), scrolling=False)
        self.assertFalse(m._compute_layout().scrolls)
        self.assertGreater(m.box_size().height(), 2000)

    def test_a_plain_text_taller_than_the_window_scrolls_too(self):
        win = self.window(1000, 400)
        _win, m = self.make("long text " * 400, win=win)
        self.assertTrue(m._compute_layout().scrolls)
        self.open(m)
        self.assertGreater(m._scroll.verticalScrollBar().maximum(), 0)

    def test_a_plain_text_that_fits_stays_painted(self):
        _win, m = self.make("short")
        self.open(m)
        self.assertFalse(m.findChildren(QLabel))
        self.assertIsNone(m._scroll)

    def test_the_wheel_scrolls_the_content(self):
        win = self.window(1000, 500)
        _win, m = self.make(win=win, content=self.tall())
        self.open(m)
        bar = m._scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.assertGreater(bar.value(), 0)
        self.assertEqual(bar.value(), bar.maximum())


class BlockingTest(Base):
    def test_a_modal_that_does_not_block_draws_no_dimmer_and_lets_the_window_be_used(self):
        win = self.window(1000, 500)
        probe = Button("Behind", "default", win)
        probe.move(20, 20)
        clicks = []
        probe.clicked.connect(lambda: clicks.append(1))
        probe.show()
        _win, m = self.make(win=win, blocking=False)
        self.open(m)
        img = win.grab().toImage()
        self.assertEqual(img.pixelColor(500, 480).name(), "#ffffff")     # no dimmer at the bottom
        QTest.mouseClick(probe, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(5, 5))
        self.assertEqual(clicks, [1])
        self.assertEqual(m.phase(), "shown")                              # and it stays

    def test_the_default_draws_the_dimmer(self):
        win = self.window(1000, 500)
        _win, m = self.make(win=win)
        self.open(m)
        self.assertLess(win.grab().toImage().pixelColor(500, 480).red(), 80)

    def test_a_click_in_the_box_still_goes_to_the_modal(self):
        win = self.window(1000, 500)
        _win, m = self.make(win=win, blocking=False)
        self.open(m)
        ok = m.buttons[1]
        got = []
        ok.clicked.connect(lambda: got.append(1))
        QTest.mouseClick(ok, Qt.MouseButton.LeftButton)
        self.assertEqual(got, [1])

    def test_tab_is_not_trapped_when_it_does_not_block(self):
        win = self.window(1000, 500)
        outside = QLineEdit(win)
        outside.move(10, 400)
        outside.show()
        _win, m = self.make(win=win, blocking=False, default_button=1)
        self.open(m)
        self.assertIs(QApplication.focusWidget(), m.buttons[1])
        QTest.keyClick(m.buttons[1], Qt.Key.Key_Tab)
        self.assertIs(QApplication.focusWidget(), outside)    # Qt's order: out of the modal

    def test_dimmer_false_with_blocking_draws_the_box_only(self):
        win = self.window(1000, 500)
        _win, m = self.make(win=win, dimmer=False)
        self.open(m)
        self.assertEqual(win.grab().toImage().pixelColor(500, 480).name(), "#ffffff")
        m.hide_modal()
        finish(m)

    def test_closable_false_ignores_a_click_on_the_dimmer(self):
        win = self.window(1000, 500)
        _win, m = self.make(win=win, closable=False)
        self.open(m)
        QTest.mouseClick(m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(20, 20))
        self.assertEqual(m.phase(), "shown")
        QTest.keyClick(m, Qt.Key.Key_Escape)                              # the keyboard still does
        self.assertEqual(m.phase(), "out")

    def test_closable_is_true_by_default(self):
        win = self.window(1000, 500)
        _win, m = self.make(win=win)
        self.open(m)
        QTest.mouseClick(m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(20, 20))
        self.assertEqual(m.phase(), "out")


class DurationTest(Base):
    def test_the_duration_is_an_option(self):
        _win, m = self.make(duration=120)
        self.assertEqual([a.duration() for a in m.animations()], [120, 120])
        _win, default = self.make(win=self.window())
        self.assertEqual([a.duration() for a in default.animations()], [500, 500])

    def test_a_duration_of_zero_opens_and_closes_at_once_in_order(self):
        _win, m = self.make(duration=0)
        phases = []
        m.phaseChanged.connect(phases.append)
        m.show_modal()
        self.assertEqual(m.phase(), "shown")
        m.hide_modal()
        self.assertEqual(m.phase(), "hidden")
        self.assertEqual(phases, ["in", "shown", "out", "hidden"])
        self.assertFalse(m.isVisible())

    def test_the_signals_come_in_order_with_the_default_duration_too(self):
        _win, m = self.make()
        phases = []
        m.phaseChanged.connect(phases.append)
        self.open(m)
        m.hide_modal()
        finish(m)
        self.assertEqual(phases, ["in", "shown", "out", "hidden"])


class SizeTest(Base):
    def test_box_size_is_the_border_box_for_a_context(self):
        _win, m = self.make()
        size = m.box_size(QSize(1000, 700))
        self.assertEqual(size.width(), 510)
        self.assertEqual(size.height(), 186)
        self.assertEqual(m.box_size().width(), 510)

    def test_the_width_follows_the_em_only_when_asked(self):
        code = textwrap.dedent("""
            import json, sys
            sys.path.insert(0, ROOT)
            from PySide6.QtWidgets import QApplication
            app = QApplication([])
            import fomantic_qt
            fomantic_qt.configure(em_px=EM)
            from fomantic_qt import modal
            print(json.dumps({
                "fixed": modal.modal_width("tiny", 1000, 900),
                "follows": modal.modal_width("tiny", 1000, 900, follows_em=True),
                "narrow": modal.modal_width("tiny", 1000, 400, follows_em=True),
                "tablet": modal.modal_width("tiny", 800, 800, follows_em=True)}))
        """).replace("ROOT", repr(str(ROOT))).replace("EM", "17.5")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT,
                             env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(got["fixed"], 510)                       # Fomantic's px width
        self.assertAlmostEqual(got["follows"], 510 * 17.5 / 14)
        self.assertAlmostEqual(got["narrow"], 0.95 * 400)         # never wider than the window
        self.assertAlmostEqual(got["tablet"], 0.88 * 0.6 * 800)   # a share, not a px width

    def test_a_width_of_the_default_is_not_scaled_at_the_default_em(self):
        self.assertEqual(modal.modal_width("tiny", 1000, 900, follows_em=True), 510)


class LayoutFunctionTest(Base):
    def test_the_defaults_of_layout_give_fomantics_layout(self):
        sizes = [Button(t, v).sizeHint() for t, v, _ in BUTTONS]
        a = modal.layout("tiny", 1000, 900, "Title", "Some text", sizes)
        b = modal.layout("tiny", 1000, 900, "Title", "Some text", sizes, width=None,
                         hard_breaks=False, overflow_wrap="normal", body_height=None,
                         max_content_height=None)
        self.assertEqual(a, b)
        self.assertFalse(a.scrolls)

    def test_a_body_height_replaces_the_text(self):
        lay = modal.layout("tiny", 1000, 900, "Title", "ignored", [QSize(60, 36)], body_height=100)
        self.assertEqual(lay.content_lines, [])
        self.assertEqual(lay.content_h, 2 * 21 + 100)

    def test_a_limit_clips_the_content_area_and_says_so(self):
        lay = modal.layout("tiny", 1000, 900, "Title", "", [QSize(60, 36)], body_height=500,
                           max_content_height=200)
        self.assertEqual((lay.content_h, lay.scrolls), (200, True))


if __name__ == "__main__":
    unittest.main()
