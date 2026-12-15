# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""`ui placeholder segment` (GitHub issue 17): ``Segment(variant="placeholder")``.

The style (segment.css's cascade of the type with the other variants), the sizes (18rem
min-height, height for width), the wrapping of the header and of a row of actions, the cap of an
action, the accessible name, the keyboard order of the actions, and the content replaced at run
time. The comparison with Fomantic's markup is the harness's (`segment-placeholder`).
"""

from __future__ import annotations

import time
import unittest

from PySide6.QtCore import QCoreApplication, QEvent, QSize, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from fomantic_qt import header, segment
from fomantic_qt._box import text_width
from fomantic_qt._css import css_colour as rgba
from fomantic_qt._textflow import min_content
from fomantic_qt.button import Button
from fomantic_qt.segment import PAINT_OUTSET, Segment
from tests.qt_cleanup import QtCleanup

TEXT = "No documents are listed for this customer."
LONG = "We don't have any documents matching your query, so there is nothing to show."
CJK = "目前沒有任何文件符合你的搜尋條件，所以這裡沒有東西可以顯示。"
SUB = "Add the first one, or import a whole folder."
O2 = 2 * PAINT_OUTSET           # the paint outset above and below the box


def wait_until(condition, limit_ms: int = 2000) -> bool:
    """Spin the event loop until ``condition()``, for at most ``limit_ms``."""
    end = time.monotonic() + limit_ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        if condition():
            return True
        QTest.qWait(5)
    return condition()


class Preferring(QWidget):
    """A widget that prefers ``width`` px (20 tall) and can shrink to nothing."""

    def __init__(self, width: int):
        super().__init__()
        self._preferred = width

    def sizeHint(self):  # noqa: N802
        return QSize(self._preferred, 20)

    def minimumSizeHint(self):  # noqa: N802
        return QSize(0, 20)


class PlaceholderStyleTest(unittest.TestCase):
    def test_the_type_alone(self):
        s = segment.resolve("placeholder")
        b = s.box
        self.assertEqual(rgba(b.background), "rgba(249, 250, 251, 1)")      # @offWhite
        self.assertEqual([sh.css() for sh in b.shadows],
                         ["inset 0px 2px 25px 0px rgba(34, 36, 38, 0.05)"])
        self.assertEqual(s.min_height, 252.0)                              # 18rem
        self.assertEqual(b.padding, (14.0, 14.0, 14.0, 14.0))
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 1.0))
        self.assertEqual({rgba(c) for c in b.border_colors}, {"rgba(34, 36, 38, 0.15)"})
        self.assertEqual(b.radius, 4.0)

    def test_the_variant_name_is_the_flag_on_the_default_segment(self):
        a, b = segment.resolve("placeholder"), segment.resolve("default", placeholder=True)
        self.assertEqual((a.box, a.min_height), (b.box, b.min_height))
        self.assertEqual(segment.resolve("default").min_height, 0.0)

    def test_basic_keeps_the_min_height_and_drops_the_look(self):
        # `.ui.basic.segment` comes after the placeholder's rule: its background, border and
        # shadow replace the placeholder's
        s = segment.resolve("basic", placeholder=True)
        self.assertEqual(s.min_height, 252.0)
        self.assertEqual(s.box.background.alpha(), 0)
        self.assertEqual(s.box.shadows, [])
        self.assertEqual(s.box.border_width, (0.0, 0.0, 0.0, 0.0))

    def test_raised_replaces_the_shadow_and_keeps_the_background(self):
        s = segment.resolve("raised", placeholder=True)
        self.assertEqual(rgba(s.box.background), "rgba(249, 250, 251, 1)")
        self.assertEqual([sh.css() for sh in s.box.shadows],
                         ["0px 2px 4px 0px rgba(34, 36, 38, 0.12)",
                          "0px 2px 10px 0px rgba(34, 36, 38, 0.15)"])

    def test_stacked_and_padded_replace_the_padding_only(self):
        st = segment.resolve("stacked", placeholder=True)
        self.assertAlmostEqual(st.box.padding[2], 19.6, places=4)
        self.assertIsNotNone(st.page)
        self.assertEqual(rgba(st.box.background), "rgba(249, 250, 251, 1)")
        self.assertEqual(len(st.box.shadows), 1)                      # the inset one stays
        self.assertTrue(st.box.shadows[0].inset)
        self.assertEqual(segment.resolve("padded", placeholder=True).box.padding,
                         (21.0, 21.0, 21.0, 21.0))

    def test_attached_keeps_the_background_and_its_own_shadow_and_border(self):
        top = segment.resolve("placeholder", attached="top")
        self.assertEqual(rgba(top.box.background), "rgba(249, 250, 251, 1)")
        self.assertEqual(top.box.shadows, [])
        self.assertEqual({rgba(c) for c in top.box.border_colors}, {"rgba(212, 212, 213, 1)"})
        self.assertEqual(top.box.radius, (4.0, 4.0, 0.0, 0.0))
        self.assertEqual(top.overhang, 1.0)
        self.assertEqual([sh.css() for sh in segment.resolve(
            "placeholder", attached="bottom").box.shadows],
            ["0px 2px 1px -1px rgba(34, 36, 38, 0.15)"])

    def test_what_is_not_ported_is_refused(self):
        with self.assertRaises(ValueError):
            segment.resolve("vertical", placeholder=True)
        with self.assertRaises(ValueError):
            Segment(variant="vertical", placeholder=True)

    def test_inset_shadows_are_parsed(self):
        sh = segment.shadows("0px 2px 25px 0px rgba(34, 36, 38, 0.05) inset")[0]
        self.assertEqual((sh.x, sh.y, sh.blur, sh.spread, sh.inset), (0.0, 2.0, 25.0, 0.0, True))
        self.assertFalse(segment.shadows("0px 1px 2px 0px rgba(34, 36, 38, 0.15)")[0].inset)


class PlaceholderCase(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        cls.app = qt_driver.app()

    def make(self, width=None, **kwargs) -> Segment:
        return self.track(Segment(variant="placeholder", width=width, **kwargs))

    def host(self, seg: Segment, width: int, margins=0) -> QWidget:
        """``seg`` in a vertical layout ``width`` px wide, shown at the height its layout needs
        (a window may be made shorter than a height-for-width layout asks for)."""
        h = self.track(QWidget())
        lay = QVBoxLayout(h)
        lay.setContentsMargins(margins, margins, margins, margins)
        lay.addWidget(seg)
        h.resize(width, lay.totalHeightForWidth(width))
        h.show()
        lay.activate()
        QApplication.processEvents()
        return h

    def placed(self, seg: Segment, width: int) -> Segment:
        """A free segment ``width`` px wide (outset included) at the height it needs there, its
        content placed."""
        seg.resize(width, seg.content_layout.heightForWidth(width))
        seg.content_layout.setGeometry(seg.rect())
        return seg


class SizeTest(PlaceholderCase):
    def test_an_empty_placeholder_is_18rem_tall(self):
        seg = self.make()
        self.assertEqual(seg.sizeHint().height(), 252 + O2)
        self.assertEqual(seg.minimumSizeHint().height(), 252 + O2)
        self.assertEqual(seg.box_height() >= 0, True)

    def test_the_box_is_never_shorter_than_its_min_height(self):
        seg = self.make()
        seg.set_header("Hi", icon="search")
        for width in (150, 300, 600):
            self.assertEqual(seg.content_layout.heightForWidth(width), 252 + O2, width)
        self.placed(seg, 400)
        self.assertEqual(seg.box_rect().height(), 252.0)

    def test_the_height_follows_the_content_past_the_min_height(self):
        seg = self.make()
        seg.set_header(TEXT, icon="search")
        for i in range(8):
            seg.add_action(Button(f"Action {i}"))
        # 1 + 14 + (the header and its 14 below) + 8 buttons of 36 + 14 + 1, and the outset
        head = header.icon_header_layout(TEXT, "search", None, 330 - 66 + 36).height
        self.assertGreater(seg.sizeHint().height(), 252 + O2)
        self.assertEqual(seg.content_layout.heightForWidth(400),
                         round(2 * 15 + 8 * 36 + round(head) + 14 + O2))

    def test_the_size_hint_is_the_max_content_width_and_the_minimum_the_min_content(self):
        seg = self.make()
        seg.set_header(LONG, icon="search", sub_text=SUB)
        seg.add_action(Button("Add Document", "primary"))
        chrome = 2 * (PAINT_OUTSET + 1 + 14)                 # outset, border and padding
        one_line = text_width(LONG, 18.0, 700)
        self.assertEqual(seg.sizeHint().width(), round(one_line) + chrome)
        # the longest word of the header, or the button, whichever is wider
        word = min_content(LONG, 18.0, 700)
        button = Button("Add Document", "primary").sizeHint().width()
        self.assertEqual(seg.minimumSizeHint().width(), round(max(word, button)) + chrome)
        self.assertLess(seg.minimumSizeHint().width(), seg.sizeHint().width())

    def test_a_fixed_width_is_the_width_of_the_box(self):
        seg = self.make(width=300)
        seg.set_header(LONG, icon="search")
        self.assertEqual(seg.sizeHint().width(), 300 + 2 * PAINT_OUTSET)
        self.assertEqual(seg.minimumSizeHint(), seg.sizeHint())
        # and the height is the one the content needs at that width: the header wraps there
        self.assertEqual(seg.sizeHint().height(), seg.content_layout.heightForWidth(300 + O2))

    def test_the_width_none_segment_takes_the_layouts_width(self):
        seg = self.make()
        seg.set_header(TEXT, icon="search")
        self.host(seg, 360)
        self.assertEqual(seg.width(), 360)
        self.assertEqual(seg.box_rect().width(), 360 - O2)
        # the least width is the min-content one; below it the box would not fit its content
        self.assertGreater(seg.minimumSizeHint().width(), 0)
        self.assertEqual(seg.sizePolicy().horizontalPolicy().name, "Expanding")


class WrapTest(PlaceholderCase):
    def test_the_header_wraps_and_the_box_grows_taller_as_it_narrows(self):
        seg = self.make()
        seg.set_header(LONG, icon="search", sub_text=SUB)
        seg.add_actions(Button("One"), Button("Two"), Button("Three"))
        heights = [seg.content_layout.heightForWidth(w) for w in (700, 450, 350, 300, 250)]
        self.assertEqual(heights, sorted(heights))
        self.assertGreater(heights[-1], heights[0])
        self.assertEqual(heights[0], 252 + O2)

    def test_a_layout_gives_the_height_for_the_width_it_gives(self):
        seg = self.make()
        seg.set_header(LONG, icon="search", sub_text=SUB)
        seg.add_actions(Button("Add Document", "primary"), Button("Import folder"),
                        Button("Scan again"))
        for width in (420, 330, 290):
            host = self.host(seg, width)
            self.assertTrue(host.layout().hasHeightForWidth())
            self.assertEqual(seg.height(), seg.content_layout.heightForWidth(width), width)
            self.assertEqual(seg.height(), host.layout().totalHeightForWidth(width))
            self.assertEqual(seg.box_rect().height(), seg.height() - O2)
            self.assertGreaterEqual(seg.header().height(), 54 + 7 + 23)
            host.close()
            host.layout().removeWidget(seg)
            seg.setParent(None)

    def test_the_header_wraps_inside_the_box_and_the_content_stays_in_it(self):
        seg = self.make()
        seg.set_header(LONG, icon="search")
        button = seg.add_action(Button("Go"))
        self.host(seg, 300)
        inner = seg.box_rect().adjusted(15, 15, -15, -15)
        for w in (seg.header(), button):
            r = w.geometry()
            self.assertGreaterEqual(r.left(), inner.left() - 1)
            self.assertLessEqual(r.right() + 1, inner.right() + 1)
            self.assertGreaterEqual(r.top(), inner.top() - 1)
            self.assertLessEqual(r.bottom() + 1, inner.bottom() + 1)
        lay = seg.header().layout_now()
        self.assertGreater(len(lay.lines), 1)
        self.assertTrue(all(r.right() <= lay.width + 1e-6 for _, r in lay.lines))

    def test_cjk_text_breaks_between_characters(self):
        seg = self.make()
        seg.set_header(CJK, icon="folder")
        head = seg.header()
        self.assertGreater(head.heightForWidth(150), head.heightForWidth(700))
        lines = header.icon_header_layout(CJK, "folder", None, 150.0).lines
        self.assertGreater(len(lines), 3)
        self.assertTrue(all(r.width() <= 150 + 1e-6 for _, r in lines))
        self.assertEqual("".join(t for t, _ in lines), CJK)      # nothing lost, nothing added
        # a CJK header's minimum is one character, not the whole sentence
        self.assertLess(seg.minimumSizeHint().width(), 120)

    def test_a_row_of_actions_wraps_onto_the_next_line(self):
        seg = self.make()
        a, b, c = seg.add_actions(Button("Add Document", "primary"), Button("Import folder"),
                                  Button("Scan"))
        self.placed(seg, 600)
        ga, gb, gc = a.geometry(), b.geometry(), c.geometry()
        self.assertEqual({ga.y(), gb.y(), gc.y()}, {ga.y()})              # one line
        self.assertEqual(gb.left() - ga.right() - 1, 5)                   # `margin-right: 5px`
        self.assertEqual(gc.left() - gb.right() - 1, 5)
        # a box too narrow for the three: 250 wide content (a 316 px widget)
        self.placed(seg, 250 + 66)
        ga, gb, gc = a.geometry(), b.geometry(), c.geometry()
        self.assertEqual(ga.y() + 36, gb.y())                              # the second line
        self.assertEqual(gb.y(), gc.y())
        self.assertEqual(gc.left() - gb.right() - 1, 5)
        self.assertEqual(ga.left(), gb.left())                             # left aligned
        row = [r for kind, r in seg.content_layout.boxes() if kind == "inline"][0]
        self.assertEqual(row.width(), 250)           # a full row: as wide as the box allows
        self.assertEqual(row.height(), 72)

    def test_the_row_is_centred_and_as_wide_as_its_actions(self):
        seg = self.make()
        a, b = seg.add_actions(Button("Add Document", "primary"), Button("Import folder"))
        self.placed(seg, 500)
        row = [r for kind, r in seg.content_layout.boxes() if kind == "inline"][0]
        self.assertAlmostEqual(row.width(), a.width() + 5 + b.width(), places=3)
        centre = (seg.box_rect().left() + seg.box_rect().right()) / 2
        self.assertAlmostEqual(row.center().x(), centre, delta=1)


class ContentTest(PlaceholderCase):
    def test_the_content_is_centred_vertically_in_the_min_height(self):
        seg = self.make()
        seg.set_header("Hi", icon="search")
        button = seg.add_action(Button("Go"))
        self.placed(seg, 400)
        box = seg.box_rect()
        top, bottom = seg.header().geometry().top(), button.geometry().bottom() + 1
        # the header's 14 px below it are between the two flex items, so inside the content
        above, below = top - box.top(), box.bottom() - bottom
        self.assertAlmostEqual(above, below, delta=1.5)
        self.assertGreater(above, 40)

    def test_the_header_is_the_boxs_width_and_an_action_is_as_wide_as_it_is(self):
        seg = self.make()
        seg.set_header(TEXT, icon="search")
        button = seg.add_action(Button("Add Document", "primary"))
        self.placed(seg, 400)
        inner = seg.box_rect().adjusted(15, 0, -15, 0)
        self.assertEqual(seg.header().width(), round(inner.width()))
        self.assertEqual(button.width(), Button("Add Document", "primary").sizeHint().width())
        self.assertAlmostEqual(button.geometry().center().x(), seg.box_rect().center().x(),
                               delta=1)

    def test_the_header_is_14px_above_the_action_and_the_icon_is_3em(self):
        seg = self.make()
        head = seg.set_header(TEXT, icon="search")
        button = seg.add_action(Button("Go"))
        self.placed(seg, 400)
        # (the header is 107.28 px tall in a browser and a widget is whole pixels)
        self.assertAlmostEqual(button.geometry().top() - head.geometry().bottom() - 1, 14,
                               delta=1)
        lay = head.layout_now()
        self.assertAlmostEqual(lay.icon.height(), 54.0, places=3)           # 3em of 18 px
        self.assertAlmostEqual(lay.lines[0][1].top(), 54 + 7, places=3)     # 0.5rem under it

    def test_an_action_is_capped_at_15rem_and_never_below_its_minimum(self):
        seg = self.make()
        wide, rigid, small = Preferring(300), Preferring(300), Preferring(120)
        rigid.setMinimumSize(250, 20)
        for w in (wide, rigid, small):
            seg.add_action(w)
        self.placed(seg, 600)
        self.assertEqual(wide.width(), 210)        # it prefers 300: 15rem at most
        self.assertEqual(rigid.width(), 250)       # its minimum wins over the cap
        self.assertEqual(small.width(), 120)       # as wide as it is
        for w in (wide, rigid, small):             # and centred in the box
            self.assertAlmostEqual(w.geometry().center().x(), seg.box_rect().center().x(),
                                   delta=1)

    def test_a_button_wider_than_15rem_keeps_its_width(self):
        # Fomantic wraps a button's text at 15rem; `Button` is one line and would be cut
        # off, so the layout does not cap what cannot shrink
        seg = self.make()
        long = seg.add_action(Button("A button label that is far too long for fifteen rem"))
        self.placed(seg, 600)
        self.assertGreater(long.sizeHint().width(), 210)
        self.assertEqual(long.width(), long.sizeHint().width())

    def test_an_input_is_an_action_too(self):
        # `.ui.placeholder.segment > .ui.input { max-width: 15rem; margin: auto }`: Fomantic
        # shrinks the `<input>` to 210 px, but an `Input` is never narrower than its 224 px
        # natural width (its minimum size), so it keeps that, as a long `Button` does
        from fomantic_qt.input import Input
        seg = self.make()
        seg.set_header("Find", icon="search")
        field = seg.add_action(Input(icon="search", placeholder="Search..."))
        self.placed(seg, 600)
        self.assertEqual(field.minimumSizeHint().width(), field.sizeHint().width())
        self.assertEqual(field.width(), field.sizeHint().width())
        self.assertAlmostEqual(field.geometry().center().x(), seg.box_rect().center().x(),
                               delta=1)
        self.assertEqual(field.height(), field.sizeHint().height())

    def test_content_is_stretched_to_the_box(self):
        seg = self.make()
        seg.set_header("Hi", icon="search")
        free = QWidget()
        free.setFixedHeight(30)
        seg.add_content(free)
        self.placed(seg, 400)
        self.assertEqual(free.geometry().left(), seg.box_rect().left() + 15)
        self.assertEqual(free.width(), round(seg.box_rect().width() - 30))

    def test_a_hidden_widget_takes_no_room(self):
        seg = self.make()
        seg.set_header("Hi", icon="search")
        gone = seg.add_action(Button("Hidden"))
        shown = seg.add_action(Button("Shown"))
        before = self.placed(seg, 400).content_layout.heightForWidth(400)
        gone.hide()
        seg.content_layout.invalidate()
        self.placed(seg, 400)
        self.assertEqual(shown.geometry().top(), seg.header().geometry().bottom() + 1 + 14)
        self.assertEqual(before, seg.content_layout.heightForWidth(400))   # still the min-height

    def test_only_a_placeholder_has_a_header_and_actions(self):
        plain = self.track(Segment("text"))
        for call in (lambda: plain.set_header("x"), lambda: plain.add_action(Button("x")),
                     lambda: plain.add_actions(Button("x")), lambda: plain.clear()):
            with self.assertRaises(ValueError):
                call()
        self.assertIsNone(plain.header())
        with self.assertRaises(ValueError):
            Segment("text", variant="placeholder")
        seg = self.make()
        with self.assertRaises(TypeError):
            seg.add_action("a button")
        with self.assertRaises(ValueError):
            seg.add_actions()

    def test_a_plain_segment_is_unchanged(self):
        seg = self.track(Segment("Segment"))
        self.assertEqual(seg.box_height(), 50.0)
        self.assertNotIsInstance(seg.content_layout, segment.PlaceholderLayout)
        self.assertFalse(seg.placeholder)


class AccessibleTest(PlaceholderCase):
    def test_the_name_is_the_header_and_its_sub_header(self):
        seg = self.make()
        self.assertEqual(seg.accessibleName(), "")
        head = seg.set_header(TEXT, icon="search", sub_text="Add one.")
        self.assertEqual(seg.accessibleName(), TEXT[:-1] + ". Add one.")
        self.assertEqual(head.accessibleName(), TEXT)
        self.assertEqual(head.accessibleDescription(), "Add one.")

    def test_the_name_follows_the_content(self):
        seg = self.make()
        seg.set_header("First", icon="search", sub_text="one")
        seg.set_header("Second", icon="search")
        self.assertEqual(seg.accessibleName(), "Second")
        self.assertEqual(seg.header().accessibleDescription(), "")
        seg.clear_header()
        self.assertEqual(seg.accessibleName(), "")

    def test_a_name_the_application_chose_is_left_alone(self):
        seg = self.make()
        seg.set_header("First", icon="search")
        seg.setAccessibleName("Transcripts")
        seg.set_header("Second", icon="search")
        self.assertEqual(seg.accessibleName(), "Transcripts")


class KeyboardTest(PlaceholderCase):
    def tab_order(self, seg, first, count):
        first.setFocus(Qt.FocusReason.TabFocusReason)
        QApplication.processEvents()
        seen = [QApplication.focusWidget()]
        for _ in range(count - 1):
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
            QApplication.processEvents()
            seen.append(QApplication.focusWidget())
        return seen

    def test_tab_visits_the_actions_in_the_order_they_were_added(self):
        seg = self.make()
        seg.set_header(TEXT, icon="search")
        # children of the segment already, created in the opposite order to the one they are
        # added in: Qt's own chain would be C, B, A (from A: C, then B), and the order is the
        # add order
        c, b, a = Button("C", parent=seg), Button("B", parent=seg), Button("A", parent=seg)
        seg.add_action(a)
        seg.add_actions(b, c)
        self.host(seg, 400).activateWindow()
        wait_until(lambda: seg.window().isActiveWindow())
        self.assertEqual(self.tab_order(seg, a, 3), [a, b, c])
        self.assertEqual(seg.widgets(), [a, b, c])

    def test_the_header_takes_no_focus(self):
        seg = self.make()
        head = seg.set_header(TEXT, icon="search")
        a = seg.add_action(Button("A"))
        self.assertEqual(head.focusPolicy(), Qt.FocusPolicy.NoFocus)
        self.assertEqual(seg.focusPolicy(), Qt.FocusPolicy.NoFocus)
        self.host(seg, 400)
        self.assertEqual(a.focusPolicy(), Qt.FocusPolicy.StrongFocus)

    def test_a_pressed_action_activates_the_button(self):
        seg = self.make()
        a = seg.add_action(Button("A", "primary"))
        clicks = []
        a.clicked.connect(lambda: clicks.append(1))
        self.host(seg, 400)
        QTest.mouseClick(a, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [1])


class ReplaceTest(PlaceholderCase):
    def test_the_header_is_changed_in_place(self):
        seg = self.make()
        head = seg.set_header("Short", icon="search")
        self.placed(seg, 400)
        small = seg.content_layout.heightForWidth(400)
        many = " ".join([LONG] * 8)
        again = seg.set_header(many, icon="folder", sub_text=SUB)
        self.assertIs(again, head)
        self.assertEqual((head.text(), head.icon_name(), head.sub_text()), (many, "folder", SUB))
        self.assertGreater(seg.content_layout.heightForWidth(400), small)
        self.assertEqual(seg.header(), head)

    def test_a_segment_in_a_layout_follows_a_change_of_its_content(self):
        seg = self.make()
        seg.set_header("Short", icon="search")
        host = self.host(seg, 300)
        before = seg.height()
        seg.set_header(LONG * 3, icon="search")
        QApplication.processEvents()
        host.layout().activate()
        self.assertGreater(host.layout().totalHeightForWidth(300), before)
        host.resize(300, host.layout().totalHeightForWidth(300))
        host.layout().activate()
        self.assertEqual(seg.height(), seg.content_layout.heightForWidth(300))
        self.assertGreater(seg.height(), before)

    def test_an_action_is_taken_out_and_given_back(self):
        seg = self.make()
        a, b = seg.add_action(Button("A")), seg.add_action(Button("B"))
        got = seg.remove_widget(a)
        self.assertIs(got, a)
        self.assertIsNone(a.parentWidget())
        self.assertTrue(a.isHidden())
        self.assertEqual(seg.widgets(), [b])
        self.assertEqual(seg.content_layout.count(), 1)
        with self.assertRaises(ValueError):
            seg.remove_widget(a)
        seg.add_action(a)                          # and it can be added again
        self.assertEqual(seg.widgets(), [b, a])
        self.track(got)

    def test_the_box_shrinks_back_when_content_is_removed(self):
        seg = self.make()
        seg.set_header(TEXT, icon="search")
        buttons = [seg.add_action(Button(f"A{i}")) for i in range(8)]
        tall = seg.content_layout.heightForWidth(400)
        for b in buttons:
            self.track(seg.remove_widget(b))
        self.assertLess(seg.content_layout.heightForWidth(400), tall)
        self.assertEqual(seg.content_layout.heightForWidth(400), 252 + O2)

    def test_clear_deletes_the_header_and_everything_added(self):
        seg = self.make()
        seg.set_header(TEXT, icon="search")
        buttons = seg.add_actions(Button("A"), Button("B"))
        seg.add_action(Button("C"))
        seg.clear()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertIsNone(seg.header())
        self.assertEqual(seg.widgets(), [])
        self.assertEqual(seg.content_layout.count(), 0)
        from shiboken6 import isValid
        self.assertFalse(any(isValid(b) for b in buttons))
        self.assertEqual([c for c in seg.children() if isinstance(c, QWidget)], [])
        # the segment is as new: it takes a header again
        seg.set_header("Again", icon="search")
        self.assertEqual(seg.header().text(), "Again")

    def test_the_layout_survives_the_public_qlayout_calls(self):
        seg = self.make()
        a = seg.add_action(Button("A"))
        seg.content_layout.addWidget(extra := QWidget())      # a `content` slot
        self.assertEqual(seg.content_layout.indexOf(extra), 1)
        seg.content_layout.removeWidget(extra)
        seg.content_layout.removeWidget(a)
        self.assertEqual(seg.content_layout.count(), 0)
        a.deleteLater()
        extra.deleteLater()

    def test_segments_can_be_made_and_dropped_without_crashing(self):
        for _ in range(60):
            seg = Segment(variant="placeholder", width=None)
            seg.set_header(TEXT, icon="search", sub_text=SUB)
            seg.add_action(Button("A"))
            seg.add_actions(Button("B"), Button("C"))
            seg.resize(seg.sizeHint())
            seg.show()
            seg.close()
            seg.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class PaintTest(PlaceholderCase):
    def render(self, seg: Segment) -> QImage:
        img = QImage(seg.size(), QImage.Format.Format_ARGB32)
        img.fill(QColor("white"))
        seg.render(img)
        return img

    def test_the_inset_shadow_darkens_the_top_edge_and_the_box_is_offwhite(self):
        seg = self.make()
        self.placed(seg, 400)
        img = self.render(seg)
        x, top = 200, PAINT_OUTSET
        edge = img.pixelColor(x, top + 2).red()       # just inside the border: the shadow
        middle = img.pixelColor(x, top + 126).getRgb()[:3]
        self.assertLess(edge, 249)
        self.assertEqual(middle, (249, 250, 251))
        self.assertGreater(img.pixelColor(x, top + 1 + 20).red(), edge)

    def test_the_basic_variant_paints_nothing_of_its_own(self):
        seg = self.track(Segment(variant="basic", placeholder=True, width=None))
        self.placed(seg, 400)
        img = self.render(seg)
        # inside the box it looks like outside it: no background, no shadow, no border
        self.assertEqual(img.pixelColor(200, PAINT_OUTSET + 2), img.pixelColor(200, 2))
        self.assertEqual(img.pixelColor(PAINT_OUTSET, 100), img.pixelColor(2, 100))

    def test_the_stacked_page_hangs_below_the_box(self):
        seg = self.track(Segment(variant="stacked", placeholder=True, width=None))
        self.placed(seg, 400)
        self.assertIsNotNone(seg.page_rect())
        self.assertEqual(seg.style_now().min_height, 252.0)
        self.assertEqual(seg.sizeHint().height(), 252 + O2)


class IconHeaderTest(PlaceholderCase):
    def test_the_layout_of_an_icon_header(self):
        lay = header.icon_header_layout(TEXT, "search", SUB, 300.0)
        self.assertEqual(lay.icon.getRect()[:3], (0.0, 0.0, 300.0))
        self.assertAlmostEqual(lay.icon.height(), 54.0, places=3)         # 3em of 18 px
        self.assertAlmostEqual(lay.lines[0][1].top(), 61.0, places=3)     # and 0.5rem
        # 18 px bold at 1.28571429em: a 23.140625 px line; the sub header 14 px at 1.2em
        self.assertEqual(lay.lines[0][1].height(), 23.140625)
        self.assertEqual(lay.sub_lines[0][1].height(), 16.796875)
        self.assertAlmostEqual(lay.height, 61 + 23.140625 * len(lay.lines)
                               + 16.796875 * len(lay.sub_lines), places=3)
        self.assertAlmostEqual(lay.content.top(), 61.0, places=3)
        # centred
        first = lay.lines[0][1]
        self.assertAlmostEqual(first.center().x(), 150.0, delta=1e-6)

    def test_an_icon_header_without_an_icon_or_a_sub_header(self):
        bare = header.icon_header_layout("x", None, None, 100.0)
        self.assertIsNone(bare.icon)
        self.assertIsNone(bare.content)
        self.assertEqual(bare.height, 23.140625)

    def test_the_widths(self):
        lo, hi = header.icon_header_widths(LONG, "search", SUB)
        self.assertEqual(lo, min_content(LONG, 18.0, 700))
        self.assertEqual(hi, text_width(LONG, 18.0, 700))

    def test_an_unknown_icon_is_refused_like_everywhere_else(self):
        with self.assertRaises(ValueError):
            header.IconHeader("x", icon="no-such-icon")

    def test_the_widget_wraps_and_has_height_for_width(self):
        w = self.track(header.IconHeader(LONG, "search"))
        self.assertTrue(w.hasHeightForWidth())
        self.assertGreater(w.heightForWidth(200), w.heightForWidth(800))
        self.assertEqual(w.minimumSizeHint().width(), round(min_content(LONG, 18.0, 700)))
        self.assertEqual(w.sizeHint().width(), round(text_width(LONG, 18.0, 700)))

    def test_it_is_changed_in_place(self):
        w = self.track(header.IconHeader("A", "search"))
        w.set_sub_text("sub")
        self.assertEqual(w.sub_text(), "sub")
        w.set_sub_text("")
        self.assertIsNone(w.sub_text())
        w.set_icon(None)
        self.assertIsNone(w.layout_now().icon)


if __name__ == "__main__":
    unittest.main()
