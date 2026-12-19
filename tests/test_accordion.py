# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.accordion: the module's open / close rules and the geometry."""

import unittest

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QLabel, QLineEdit, QPushButton, QVBoxLayout,
                               QWidget)

from fomantic_qt import accordion
from fomantic_qt._css import css_colour
from harness import qt_driver
from tests.qt_cleanup import QtCleanup

ITEMS = (("One", "first"), ("Two", "second"), ("Three", "third"))


class Windows(QtCleanup):
    """Closes every top-level widget the test made (the tests show pages and click them, so
    a window or a pointer left behind would start a later module's page hovered)."""

    def setUp(self):
        qt_driver.app()
        self._before = set(QApplication.topLevelWidgets())
        super().setUp()

    def tearDown(self):
        for w in set(QApplication.topLevelWidgets()) - self._before:
            QWidget.close(w)        # (not ``w.close()``: Accordion.close is "close item i")
            w.deleteLater()
        super().tearDown()


def build(variant="accordion", **kw):
    qt_driver.app()
    w = accordion.Accordion(ITEMS, variant, width=400, **kw)
    w.resize(w.sizeHint())
    return w


def settle(w):
    for a in w.animations():
        a.setCurrentTime(a.duration())
        a.stop()


class OpenClose(unittest.TestCase):
    def test_title_is_active_at_once_content_only_when_the_slide_ends(self):
        w = build()
        w.open(0)
        self.assertTrue(w.title_active(0))
        self.assertFalse(w.content_active(0))
        self.assertTrue(w.content_shown(0))
        settle(w)
        self.assertTrue(w.content_active(0))

    def test_close_removes_title_active_at_once_content_active_at_the_end(self):
        w = build()
        w.open(0)
        settle(w)
        w.close(0)
        self.assertFalse(w.title_active(0))
        self.assertTrue(w.content_active(0))
        self.assertTrue(w.content_shown(0))
        settle(w)
        self.assertFalse(w.content_active(0))
        self.assertFalse(w.content_shown(0))

    def test_exclusive_closes_the_other_open_item(self):
        w = build()
        w.open(0)
        settle(w)
        w.open(1)
        self.assertEqual(w.open_titles(), [1])
        self.assertEqual(w.shown_contents(), [0, 1])  # 0 is sliding up
        settle(w)
        self.assertEqual(w.shown_contents(), [1])

    def test_not_exclusive_keeps_both_open(self):
        w = build(exclusive=False)
        w.open(0)
        w.open(1)
        settle(w)
        self.assertEqual(w.open_titles(), [0, 1])

    def test_toggle_in_the_middle_of_a_slide_down_closes_it(self):
        w = build()
        w.open(0)
        w.toggle(0)   # isOpening: the module closes it
        self.assertFalse(w.title_active(0))
        self.assertEqual(w.phase(0), "closing")

    def test_toggle_in_the_middle_of_a_slide_up_does_nothing(self):
        w = build()
        w.open(0)
        settle(w)
        w.close(0)
        w.toggle(0)   # "already open, skipping" (the module's isOpen)
        self.assertEqual(w.phase(0), "closing")

    def test_a_title_is_not_focusable(self):
        from PySide6.QtCore import Qt
        self.assertEqual(build().focusPolicy(), Qt.FocusPolicy.NoFocus)


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()  # layout() measures text

    def heights(self, variant, slide):
        g = accordion.layout(variant, ["a", "b"], [slide, None], 400)
        return g.items[0].content, g.box.height()

    def test_content_height_scales_with_the_slide_factor(self):
        full, total = self.heights("accordion", 1.0)
        half, total_half = self.heights("accordion", 0.5)
        self.assertAlmostEqual(full.height(), 7 + 20 + 14)      # padding .5em, line, 1em
        self.assertAlmostEqual(half.height(), full.height() / 2)
        self.assertAlmostEqual(total - total_half, full.height() / 2)

    def test_last_plain_content_has_no_bottom_padding_styled_keeps_it(self):
        self.assertEqual(accordion.content_padding("accordion", True)[2], 0.0)
        self.assertEqual(accordion.content_padding("accordion", False)[2], 14.0)
        self.assertEqual(accordion.content_padding("styled", True)[2], 21.0)

    def test_closed_content_has_no_rect(self):
        g = accordion.layout("styled", ["a", "b"], [None, None], 400)
        self.assertIsNone(g.items[0].content)
        self.assertEqual(g.box.height(), 36 + 37)  # 1px border on the second title

    def test_styled_width_is_the_token_not_the_container(self):
        self.assertEqual(accordion.box_width("styled", 400), 600.0)
        self.assertEqual(accordion.box_width("accordion", 400), 400)

    def test_icon_bounds_turn_with_the_title(self):
        from PySide6.QtCore import QRectF
        r = accordion.rotated_bounds(QRectF(16, 23, 17.5, 14), 1.0)
        self.assertAlmostEqual(r.width(), 14.0)
        self.assertAlmostEqual(r.height(), 17.5)
        self.assertEqual(accordion.transform_css(0.0), "none")
        self.assertEqual(accordion.transform_css(1.0), "matrix(0, 1, -1, 0, 0, 0)")


class Cascade(unittest.TestCase):
    def test_active_wins_over_hover_on_a_styled_title(self):
        def css(active, hover):
            return css_colour(accordion.resolve_title("styled", 0, active, hover).color)
        self.assertEqual(css(True, True), "rgba(0, 0, 0, 0.95)")
        self.assertEqual(css(False, True), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(css(False, False), "rgba(0, 0, 0, 0.4)")

    def test_plain_titles_do_not_react_to_hover_or_active(self):
        base = accordion.resolve_title("accordion", 0, False, False).color.rgba()
        self.assertEqual(accordion.resolve_title("accordion", 0, True, True).color.rgba(), base)

    def test_first_styled_title_has_no_separator(self):
        self.assertEqual(accordion.resolve_title("styled", 0, False, False).border_top, 0.0)
        self.assertEqual(accordion.resolve_title("styled", 1, False, False).border_top, 1.0)


# -- a widget as the content (#29) ---------------------------------------------------------

def rows(n, text="row"):
    """A widget of ``n`` one-line labels in a QVBoxLayout, as a settings page would hold."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    for k in range(n):
        lay.addWidget(QLabel(f"{text} {k}"))
    return box


def widget_accordion(n_rows=3, **kw):
    """A single `Older` title over ``n_rows`` rows, as the settings page holds it, shown."""
    qt_driver.app()
    content = rows(n_rows)
    kw.setdefault("exclusive", False)
    w = accordion.Accordion([("Older", content)], width=400, **kw)
    w.resize(w.sizeHint())
    w.show()
    QApplication.processEvents()
    return w, content


class WidgetContent(Windows):
    def test_a_closed_content_is_hidden_and_an_open_one_shown(self):
        w, content = widget_accordion()
        self.assertEqual(w.phase(0), "closed")
        self.assertFalse(content.isVisible())
        w.open(0)
        self.assertTrue(content.isVisible())
        settle(w)
        self.assertTrue(content.isVisible())
        w.close(0)
        self.assertTrue(content.isVisible())        # sliding up: still there
        settle(w)
        self.assertEqual(w.phase(0), "closed")
        self.assertFalse(content.isVisible())

    def test_the_content_is_taken_over(self):
        w, content = widget_accordion()
        self.assertIs(w.content_widget(0), content)
        self.assertIsNone(accordion.Accordion([("a", "b")], width=400).content_widget(0))
        self.assertIsNot(content.parentWidget(), None)
        self.assertIs(content.parentWidget().parentWidget(), w)

    def test_a_content_of_another_type_is_refused(self):
        qt_driver.app()
        with self.assertRaises(TypeError):
            accordion.Accordion([("a", 3)], width=400)

    def test_the_slide_runs_to_the_widgets_own_height(self):
        w, content = widget_accordion(3)
        natural = content.sizeHint().height()
        self.assertGreater(natural, 0)
        closed_h = w.height()
        w.open(0)
        settle(w)
        # a single plain content is the last one: padding .5em on top, none underneath
        self.assertEqual(w.height() - closed_h, 7 + natural)
        self.assertEqual(content.height(), natural)
        self.assertEqual(content.y(), 7)
        self.assertEqual(content.parentWidget().height(), 7 + natural)
        self.assertEqual(w.sizeHint().height(), w.height())

    def test_in_the_slide_the_widget_is_clipped_and_faded_with_the_text_track(self):
        w, content = widget_accordion(3)
        natural = content.sizeHint().height()
        clip = content.parentWidget()
        w.open(0)
        a = w._slide[0]
        a.setCurrentTime(a.duration() // 4)
        f = w._fade[0]
        f.anim.setCurrentTime(f.anim.duration() // 4)
        e = w._slide_value(0)
        self.assertTrue(0.0 < e < 1.0)
        # the box is e of the height, the widget keeps its own and sits e of the padding down
        self.assertEqual(clip.height(), round(e * (7 + natural)))
        self.assertLess(clip.height(), 7 + natural)
        self.assertEqual(content.height(), natural)
        self.assertEqual(content.y(), round(e * 7))
        self.assertTrue(clip.effect.isEnabled())
        self.assertAlmostEqual(clip.effect.opacity(), f.value)
        self.assertTrue(0.0 < clip.effect.opacity() < 1.0)
        settle(w)
        self.assertFalse(clip.effect.isEnabled())   # no offscreen pass once the fade ended

    def test_the_text_and_the_widget_fade_on_one_track(self):
        # the very same Track object drives both (opacity of the paragraph / of the clip)
        w, content = widget_accordion()
        w.open(0)
        f = w._fade[0]
        f.anim.setCurrentTime(100)
        self.assertEqual(w._clips[0].effect.opacity(), f.value)
        self.assertEqual(accordion.measure(w)["parts"]["p1"]["style"]["opacity"],
                         f"{round(f.value, 4):g}")

    def test_a_close_slides_the_widget_up_and_fades_it_out(self):
        w, content = widget_accordion(3)
        w.open(0, animate=False)
        w.close(0)
        a = w._slide[0]
        a.setCurrentTime(a.duration() // 2)
        w._fade[0].anim.setCurrentTime(w._fade[0].anim.duration() // 2)
        clip = content.parentWidget()
        self.assertTrue(clip.isVisible())
        self.assertLess(clip.height(), 7 + content.sizeHint().height())
        self.assertLess(clip.effect.opacity(), 1.0)

    def test_the_parent_layout_reflows_during_the_slide(self):
        qt_driver.app()
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        content = rows(4)
        w = accordion.Accordion([("Older", content)], width=None, exclusive=False)
        tail = QLabel("below")
        lay.addWidget(w)
        lay.addWidget(tail)
        lay.addStretch(1)
        page.resize(420, 400)
        page.show()
        QApplication.processEvents()
        closed_y = tail.y()
        self.assertEqual(w.height(), w.sizeHint().height())
        w.open(0)
        a = w._slide[0]
        a.setCurrentTime(a.duration() // 2)
        a.pause()           # the event loop below must not move it on in real time
        QApplication.processEvents()
        mid_y = tail.y()
        self.assertEqual(w.height(), w.sizeHint().height())
        settle(w)
        QApplication.processEvents()
        open_y = tail.y()
        self.assertTrue(closed_y < mid_y < open_y, (closed_y, mid_y, open_y))
        self.assertEqual(open_y - closed_y, 7 + content.sizeHint().height())
        w.close(0)
        settle(w)
        QApplication.processEvents()
        self.assertEqual(tail.y(), closed_y)

    def test_a_row_added_to_an_open_content_grows_the_accordion(self):
        w, content = widget_accordion(2)
        w.open(0, animate=False)
        QApplication.processEvents()
        before, hint = w.height(), content.height()
        content.layout().addWidget(QLabel("one more"))
        QApplication.processEvents()
        self.assertGreater(content.height(), hint)
        self.assertEqual(w.height() - before, content.height() - hint)
        self.assertEqual(w.height(), w.sizeHint().height())

    def test_a_widget_with_no_layout_that_changes_its_hint_grows_the_accordion(self):
        qt_driver.app()
        label = QLabel("one line")
        w = accordion.Accordion([("Older", label)], width=300, exclusive=False)
        w.show()
        w.open(0, animate=False)
        QApplication.processEvents()
        before = w.height()
        label.setText("three\nlines\nnow")
        QApplication.processEvents()
        self.assertGreater(w.height(), before)
        self.assertEqual(w.height(), w.sizeHint().height())

    def test_a_row_added_while_closed_counts_when_it_opens(self):
        w, content = widget_accordion(2)
        closed_h = w.height()
        content.layout().addWidget(QLabel("one more"))
        QApplication.processEvents()
        self.assertEqual(w.height(), closed_h)
        w.open(0, animate=False)
        self.assertEqual(w.height(), closed_h + 7 + content.sizeHint().height())

    def test_a_row_removed_from_an_open_content_shrinks_the_accordion(self):
        w, content = widget_accordion(3)
        w.open(0, animate=False)
        QApplication.processEvents()
        before = w.height()
        gone = content.layout().takeAt(2).widget()
        gone.hide()
        gone.setParent(None)
        QApplication.processEvents()
        self.assertLess(w.height(), before)
        self.assertEqual(w.height(), w.sizeHint().height())

    def test_a_label_that_wraps_grows_taller_as_the_accordion_narrows(self):
        qt_driver.app()
        label = QLabel("a fairly long sentence that has to wrap when the box is narrow " * 2)
        label.setWordWrap(True)
        w = accordion.Accordion([("Older", label)], width=None, exclusive=False)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(w)
        lay.addStretch(1)
        page.resize(600, 300)
        page.show()
        w.open(0, animate=False)
        QApplication.processEvents()
        wide_h, wide_w = w.height(), label.width()
        page.resize(220, 300)
        QApplication.processEvents()
        self.assertLess(label.width(), wide_w)
        self.assertGreater(w.height(), wide_h)
        self.assertEqual(label.height(), label.heightForWidth(label.width()))
        self.assertEqual(w.height(), w.heightForWidth(w.width()))

    def test_the_widget_follows_the_accordions_width(self):
        w, content = widget_accordion(2, variant="accordion")
        w.open(0, animate=False)
        self.assertEqual(content.width(), 400)           # 0 side padding
        w2, content2 = widget_accordion(2, variant="styled")
        w2.open(0, animate=False)
        self.assertEqual(content2.width(), 600 - 2 * 14)  # 1em each side
        self.assertEqual(content2.parentWidget().x(), accordion.PAINT_OUTSET)

    def test_a_width_none_accordion_gives_the_widget_the_layouts_width(self):
        qt_driver.app()
        content = rows(2)
        w = accordion.Accordion([("Older", content)], width=None, exclusive=False)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 0, 10, 0)
        lay.addWidget(w)
        lay.addStretch(1)
        page.resize(500, 200)
        page.show()
        w.open(0, animate=False)
        QApplication.processEvents()
        self.assertEqual(w.width(), 480)
        self.assertEqual(content.width(), 480 - 8)       # the paint margin, both sides
        page.resize(300, 200)
        QApplication.processEvents()
        self.assertEqual(content.width(), 280 - 8)

    def test_a_closed_content_takes_no_tab_stop(self):
        qt_driver.app()
        page = QWidget()
        lay = QVBoxLayout(page)
        before, after = QLineEdit(), QLineEdit()
        inner = QWidget()
        QVBoxLayout(inner).addWidget(QLineEdit())
        field = inner.layout().itemAt(0).widget()
        w = accordion.Accordion([("Older", inner)], width=300, exclusive=False)
        for x in (before, w, after):
            lay.addWidget(x)
        page.show()
        page.activateWindow()
        QApplication.processEvents()
        before.setFocus()
        self.assertTrue(before.hasFocus())
        page.focusNextChild()
        self.assertTrue(after.hasFocus())      # the closed field was skipped
        self.assertEqual(w.focusPolicy(), Qt.FocusPolicy.NoFocus)
        w.open(0, animate=False)
        before.setFocus()
        page.focusNextChild()
        self.assertTrue(field.hasFocus())      # open: Tab visits it
        w.close(0)
        settle(w)
        self.assertFalse(field.isVisible())
        before.setFocus()
        page.focusNextChild()
        self.assertTrue(after.hasFocus())

    def test_a_widget_that_has_the_focus_loses_it_when_the_content_closes(self):
        qt_driver.app()
        field = QLineEdit()
        w = accordion.Accordion([("Older", field)], width=300, exclusive=False)
        w.show()
        w.open(0, animate=False)
        field.setFocus()
        w.close(0)
        settle(w)
        self.assertFalse(field.hasFocus())

    def test_the_pointer_going_onto_the_content_ends_the_title_hover(self):
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QEnterEvent, QMouseEvent
        w, content = widget_accordion(2, variant="styled")
        w.open(0, animate=False)
        c = w.title_rect(0).center()
        QApplication.sendEvent(w, QMouseEvent(
            QEvent.Type.MouseMove, c, w.mapToGlobal(c), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        self.assertEqual(w.hover_index(), 0)
        clip = content.parentWidget()
        QApplication.sendEvent(clip, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
        self.assertEqual(w.hover_index(), -1)

    def test_a_click_on_a_widget_in_the_content_is_the_widgets_not_a_title_toggle(self):
        w, content = widget_accordion(1)
        qt_driver.app()
        button = QPushButton("x", content)
        clicks = []
        button.clicked.connect(lambda: clicks.append(1))
        button.setGeometry(0, 0, 40, 20)
        w.open(0, animate=False)
        QApplication.processEvents()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [1])
        self.assertEqual(w.phase(0), "open")


class OpenWithoutAnimation(unittest.TestCase):
    def test_open_false_is_open_at_once(self):
        w = build()
        w.open(1, animate=False)
        self.assertEqual(w.phase(1), "open")
        self.assertTrue(w.title_active(1))
        self.assertTrue(w.content_active(1))
        self.assertEqual([a.state() for a in w.animations()
                          if a.state() != a.State.Stopped], [])
        self.assertEqual(w._fade[1].value, 1.0)
        self.assertEqual(w._rot[1].value, 1.0)

    def test_open_false_with_exclusive_closes_the_others_at_once(self):
        w = build()
        w.open(0, animate=False)
        w.open(1, animate=False)
        self.assertEqual([w.phase(i) for i in range(3)], ["closed", "open", "closed"])
        self.assertEqual(w.shown_contents(), [1])

    def test_open_false_keeps_the_others_when_not_exclusive(self):
        w = build(exclusive=False)
        w.open(0, animate=False)
        w.open(2, animate=False)
        self.assertEqual(w.open_titles(), [0, 2])

    def test_open_false_in_the_middle_of_a_slide_finishes_it(self):
        w = build()
        w.open(0)
        w.open(0, animate=False)
        self.assertEqual(w.phase(0), "open")
        self.assertEqual(w._slide_value(0), 1.0)

    def test_open_false_gives_the_text_accordion_its_open_height(self):
        a, b = build(), build()
        a.open(0)
        settle(a)
        b.open(0, animate=False)
        self.assertEqual(a.sizeHint(), b.sizeHint())
        self.assertEqual(a.layout().items[0].content, b.layout().items[0].content)


class TextUnchanged(unittest.TestCase):
    def test_no_heights_is_the_one_paragraph_line(self):
        plain = accordion.layout("accordion", ["a", "b"], [0.5, 1.0], 400)
        same = accordion.layout("accordion", ["a", "b"], [0.5, 1.0], 400, heights=[None, None])
        self.assertEqual(plain, same)

    def test_a_height_replaces_the_line_in_the_padding_sum(self):
        g = accordion.layout("accordion", ["", "b"], [1.0, None], 400, heights=[50.0, None])
        self.assertEqual(g.items[0].content.height(), 7 + 50 + 14)
        self.assertEqual(g.items[0].paragraph, QRectF(4, 4 + 29 + 7, 400, 50))


# -- the extensions: title icon, summary, focusable titles (#29) -----------------------------

def grab(w) -> QImage:
    img = QImage(w.size(), QImage.Format.Format_ARGB32)
    img.fill(QColor("white"))
    w.render(img)
    return img


def ink(img: QImage, x0: int, x1: int) -> int:
    """How many pixels in the columns [x0, x1) are not the page (the colour of the corner)."""
    white = img.pixel(0, 0)
    return sum(img.pixel(x, y) != white for x in range(x0, min(x1, img.width()))
               for y in range(img.height()))


class TitleIcon(Windows):
    def test_another_icon_is_drawn_in_the_same_place(self):
        a, b = build(), build(icon="home")
        self.assertEqual(a.size(), b.size())
        self.assertNotEqual(grab(a), grab(b))

    def test_the_default_is_the_dropdown_caret(self):
        self.assertEqual(grab(build()), grab(build(icon="accordion-arrow")))

    def test_an_unknown_icon_is_refused(self):
        qt_driver.app()
        with self.assertRaises(ValueError):
            accordion.Accordion(ITEMS, icon="no such icon")

    def test_it_is_still_one_icon_turned_by_the_same_track(self):
        w = build(icon="home")
        base = build()
        w.open(0)
        base.open(0)
        for a in (w, base):
            a._rot[0].anim.setCurrentTime(50)
        self.assertEqual(w._rot[0].anim.duration(), base._rot[0].anim.duration())
        self.assertEqual(w._rot[0].value, base._rot[0].value)
        self.assertTrue(0.0 < w._rot[0].value < 1.0)
        settle(w)
        self.assertEqual(w._rot[0].value, 1.0)


class Summary(Windows):
    def test_an_item_may_carry_a_summary(self):
        qt_driver.app()
        w = accordion.Accordion([("One", "first", "3 models"), ("Two", "second")], width=300)
        self.assertEqual((w.summary(0), w.summary(1)), ("3 models", ""))
        with self.assertRaises(ValueError):
            accordion.Accordion([("a", "b", "c", "d")])

    def test_it_is_drawn_after_the_title_and_set_summary_changes_it(self):
        w = build()
        bare = grab(w)
        w.set_summary(0, "3 models")
        withs = grab(w)
        self.assertNotEqual(bare, withs)
        # only the first title's row changed
        title = w.title_rect(0)
        changed = [y for y in range(withs.height())
                   if any(bare.pixel(x, y) != withs.pixel(x, y) for x in range(bare.width()))]
        self.assertTrue(changed)
        self.assertTrue(all(title.top() <= y < title.bottom() for y in changed), changed)
        w.set_summary(0, "")
        self.assertEqual(grab(w), bare)

    def test_it_sits_after_the_title_with_the_comment_metadata_gap(self):
        w = build()
        it = w.layout().items[0]
        s = w._title_style(0)
        expected = it.text_x + accordion.text_width("One", 14.0, s.weight) + 0.5 * 12.25
        self.assertAlmostEqual(w.summary_x(0, it, s), expected)

    def test_it_is_muted_and_smaller_than_the_title(self):
        self.assertEqual(accordion.T["summaryColor"], "rgba(0, 0, 0, 0.4)")
        self.assertEqual(accordion.T["summaryFontSize"], "0.875em")
        self.assertEqual(build()._summary_px(), 12.25)

    def test_it_is_elided_to_what_the_row_leaves(self):
        qt_driver.app()
        long = "a summary that is far too long for this narrow accordion row"
        w = accordion.Accordion([("Older", "x", long)], width=160)
        it = w.layout().items[0]
        s = w._title_style(0)
        shown = w.shown_summary(0, it, s)
        self.assertTrue(shown.endswith("\u2026"))
        self.assertLess(len(shown), len(long))
        room = it.title.right() - s.padding[1] - w.summary_x(0, it, s)
        self.assertLessEqual(accordion.text_width(shown, w._summary_px(), 400), room)
        # one more character would not have fit
        longer = long[:len(shown)] + "\u2026"
        self.assertGreater(accordion.text_width(longer, w._summary_px(), 400), room)
        # and nothing is painted past the box
        img = grab(w)
        self.assertEqual(ink(img, round(it.title.right()) + 1, img.width()), 0)

    def test_a_short_summary_is_whole_and_no_room_means_none(self):
        qt_driver.app()
        w = accordion.Accordion([("Older", "x", "ok")], width=300)
        it, s = w.layout().items[0], w._title_style(0)
        self.assertEqual(w.shown_summary(0, it, s), "ok")
        tight = accordion.Accordion([("A rather long title indeed", "x", "ok")], width=130)
        it, s = tight.layout().items[0], tight._title_style(0)
        self.assertEqual(tight.shown_summary(0, it, s), "")

    def test_a_width_none_accordion_is_as_wide_as_title_and_summary(self):
        qt_driver.app()
        w = accordion.Accordion([("Older", "x")], width=None)
        bare = w.sizeHint().width()
        w.set_summary(0, "5 models, 1 downloaded")
        self.assertGreater(w.sizeHint().width(), bare)

    def test_it_is_lighter_than_the_title(self):
        w = build()
        w.set_summary(0, "3 models")
        img = grab(w)
        it, s = w.layout().items[0], w._title_style(0)
        sx = round(w.summary_x(0, it, s))
        y0, y1 = round(it.title.top()), round(it.title.bottom())

        def darkest(x0, x1):
            return min(QColor(img.pixel(x, y)).lightness()
                       for x in range(x0, x1) for y in range(y0, y1))
        self.assertLess(darkest(round(it.text_x), sx - 3), 90)        # the title: 0.87 black
        self.assertGreater(darkest(sx, img.width()), 140)             # the summary: 0.4 black

    def test_set_summary_asks_for_a_repaint_only_when_it_changes(self):
        w = build()
        calls = []
        w.update = lambda *a: calls.append(1)
        w.set_summary(0, "3 models")
        self.assertEqual(len(calls), 1)
        w.set_summary(0, "3 models")
        self.assertEqual(len(calls), 1)

    def test_the_summary_does_not_change_what_a_click_does(self):
        w = build()
        w.set_summary(0, "3 models")
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=w.title_rect(0).center().toPoint())
        self.assertEqual(w.phase(0), "opening")


def tab(back=False):
    """A real Tab (or Shift+Tab) key to the widget that has the focus."""
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Backtab if back else Qt.Key.Key_Tab,
                   Qt.KeyboardModifier.ShiftModifier if back else Qt.KeyboardModifier.NoModifier)


class FocusableTitles(Windows):
    @staticmethod
    def page(**kw):
        qt_driver.app()
        page = QWidget()
        lay = QVBoxLayout(page)
        before, after = QLineEdit(), QLineEdit()
        w = accordion.Accordion(ITEMS, width=300, **kw)
        for x in (before, w, after):
            lay.addWidget(x)
        page.show()
        page.activateWindow()
        QApplication.processEvents()
        return page, before, w, after

    def test_off_by_default(self):
        self.assertEqual(build().focusPolicy(), Qt.FocusPolicy.NoFocus)
        page, before, w, after = self.page()
        before.setFocus()
        page.focusNextChild()
        self.assertTrue(after.hasFocus())

    def test_tab_visits_every_title_then_leaves(self):
        page, before, w, after = self.page(focusable_titles=True)
        self.assertEqual(w.focusPolicy(), Qt.FocusPolicy.TabFocus)   # a click does not focus
        before.setFocus()
        seen = []
        for _ in range(3):
            tab()
            seen.append((w.hasFocus(), w.focused_title()))
        self.assertEqual(seen, [(True, 0), (True, 1), (True, 2)])
        tab()
        self.assertTrue(after.hasFocus())
        self.assertEqual(w.focused_title(), -1)

    def test_shift_tab_comes_in_at_the_last_title_and_walks_back(self):
        page, before, w, after = self.page(focusable_titles=True)
        after.setFocus()
        tab(back=True)
        self.assertEqual(w.focused_title(), 2)
        tab(back=True)
        self.assertEqual(w.focused_title(), 1)
        tab(back=True)
        tab(back=True)
        self.assertTrue(before.hasFocus())

    def test_enter_and_space_toggle_the_focused_title_and_nothing_else_does(self):
        page, before, w, after = self.page(focusable_titles=True)
        clicks = []
        w.titleClicked.connect(clicks.append)
        before.setFocus()
        tab()
        tab()          # title 1
        QTest.keyClick(w, Qt.Key.Key_Return)
        self.assertEqual((w.phase(1), clicks), ("opening", [1]))
        settle(w)
        QTest.keyClick(w, Qt.Key.Key_Space)
        self.assertEqual((w.phase(1), clicks), ("closing", [1, 1]))
        settle(w)
        QTest.keyClick(w, Qt.Key.Key_Down)
        QTest.keyClick(w, Qt.Key.Key_A)
        self.assertEqual((w.phase(1), clicks), ("closed", [1, 1]))

    def test_enter_opens_a_widget_content_too(self):
        qt_driver.app()
        content = rows(2)
        w = accordion.Accordion([("Older", content)], width=300, exclusive=False,
                                focusable_titles=True)
        w.show()
        w.activateWindow()
        QApplication.processEvents()
        w.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(w, Qt.Key.Key_Return)
        settle(w)
        self.assertTrue(content.isVisible())

    def test_a_ring_marks_the_focused_title_only(self):
        page, before, w, after = self.page(focusable_titles=True)
        ring = accordion.colour(accordion.T["focusRingColor"]).rgba()
        row = lambda i: round(w.title_rect(i).center().y())      # noqa: E731
        x = round(w.title_rect(0).left()) - 3                    # the ring's left edge
        self.assertNotEqual(grab(w).pixel(x, row(0)), ring)
        before.setFocus()
        tab()
        img = grab(w)
        self.assertEqual(img.pixel(x, row(0)), ring)
        self.assertNotEqual(img.pixel(x, row(1)), ring)
        tab()
        img = grab(w)
        self.assertNotEqual(img.pixel(x, row(0)), ring)
        self.assertEqual(img.pixel(x, row(1)), ring)
        after.setFocus()
        self.assertNotEqual(grab(w).pixel(x, row(1)), ring)

    def test_the_ring_stays_inside_a_styled_box(self):
        qt_driver.app()
        w = accordion.Accordion(ITEMS, "styled", focusable_titles=True)
        w.resize(w.sizeHint())
        w.show()
        w.activateWindow()
        QApplication.processEvents()
        w.setFocus(Qt.FocusReason.TabFocusReason)
        ring = accordion.colour(accordion.T["focusRingColor"]).rgba()
        img = grab(w)
        box = w.box_rect()
        hits = [(x, y) for x in range(img.width()) for y in range(img.height())
                if img.pixel(x, y) == ring]
        self.assertTrue(hits)
        self.assertTrue(all(box.left() <= x < box.right() and box.top() <= y < box.bottom()
                            for x, y in hits))

    def test_a_click_moves_the_ring_when_the_accordion_has_the_focus(self):
        page, before, w, after = self.page(focusable_titles=True)
        before.setFocus()
        tab()
        self.assertEqual(w.focused_title(), 0)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=w.title_rect(2).center().toPoint())
        self.assertEqual(w.focused_title(), 2)


if __name__ == "__main__":
    unittest.main()
