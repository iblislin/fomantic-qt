# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.menu: a vertical menu as the column of tabs of an application (issue #33)."""

from __future__ import annotations

import unittest
from dataclasses import replace
from unittest import mock

from PySide6.QtCore import (QAbstractAnimation, QCoreApplication, QEvent, QRect, Qt,
                            QVariantAnimation)
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton, QSizePolicy, QVBoxLayout, QWidget

from fomantic_qt import _box, menu
from fomantic_qt._alive import stage
from fomantic_qt._box import text_width
from fomantic_qt.menu import ItemSpec, Menu
from tests.test_partial_repaint import SCALES, Base, regions, render

VERTICAL = ("vertical", "vertical-tabular")


def column(items=("General", "Audio", "Advanced"), variant="vertical-tabular", active=1, **kw):
    m = Menu(items, variant, active, **kw)
    m.resize(m.sizeHint())
    return m


def scenes() -> dict:
    """name -> a function that makes a menu at its size, one for each thing an item can hold."""
    icons = (ItemSpec("General", "home"), ItemSpec("Audio gjpqy", "inbox"), "Advanced")
    return {
        "icons": lambda: column(icons),
        "icons left": lambda: column(icons, "vertical", icon_side="left"),
        "content width": lambda: column(icons, "vertical", width="content"),
        "layout width": lambda: column(icons, width=None),
        "groups": lambda: column(GROUPS, "vertical", 2),
        "marks": lambda: column([replace(s, mark="orange") if isinstance(s, ItemSpec) else s
                                 for s in icons], icon_side="left", width="content"),
    }


class IconTest(Base):
    ITEMS = (ItemSpec("General", "home"), "Audio")

    def test_the_icon_floats_right_as_in_menu_css(self):
        for variant, left, right in (("vertical", 16.0, 16.0), ("vertical-tabular", 21.0, 20.0)):
            m = self.track(column(self.ITEMS, variant))
            it, plain = m.layout().items
            self.assertEqual((it.icon.right(), it.icon.width()),
                             (it.rect.right() - right, 16.515625), variant)
            self.assertEqual((it.icon.top(), it.icon.height()), (it.text_top, 14.0))
            self.assertEqual(it.text_x, it.rect.x() + left)
            self.assertIsNone(plain.icon)
            self.assertEqual(it.rect.height(), plain.rect.height())

    def test_the_icon_can_be_before_the_text(self):
        for variant in VERTICAL:
            m = self.track(column(self.ITEMS, variant, icon_side="left"))
            with_icon, plain = m.layout().items
            self.assertEqual(with_icon.icon.x(), plain.text_x)
            self.assertEqual(with_icon.text_x, plain.text_x + 16.515625 + 7.0)

    def test_an_unknown_side_is_refused(self):
        with self.assertRaises(ValueError):
            Menu(self.ITEMS, "vertical", icon_side="top")


class WidthTest(Base):
    ITEMS = ("A", "All illi illi illi", "Middle")

    def test_the_default_is_menu_css(self):
        for variant in VERTICAL:
            m = self.track(column(self.ITEMS, variant))
            m.resize(500, 300)
            self.assertEqual(m.layout().box.width(), 210.0)
            self.assertEqual(m.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Preferred)

    def test_content_is_the_widest_item_and_does_not_move_with_the_selection(self):
        bold = text_width("All illi illi illi", 14, 700)
        plain = text_width("All illi illi illi", 14, 400)
        self.assertGreater(bold, plain + 1)
        for variant, width in (("vertical", 1 + 16 + plain + 16 + 1),
                               ("vertical-tabular", 1 + 20 + bold + 20 - 1 + 1)):
            m = self.track(column(self.ITEMS, variant, None, width="content"))
            for active in (None, 0, 1, 2):
                m.set_active_index(active)
                self.assertAlmostEqual(m.layout().box.width(), width, 6, (variant, active))
                self.assertEqual(m.sizeHint().width(), round(width + 2 * m.margins[1]))

    def test_an_icon_counts(self):
        a = self.track(column(("Text",), width="content", active=0))
        b = self.track(column((ItemSpec("Text", "home"),), width="content", active=0))
        self.assertAlmostEqual(b.natural_width() - a.natural_width(), 16.515625 + 7.0, 6)

    def test_none_follows_the_layout_and_never_cuts_an_item(self):
        host = self.track(QWidget())
        m = Menu(self.ITEMS, "vertical-tabular", 1, width=None)
        row = QVBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(m)
        for width in (320, 260):
            host.resize(width, 300)
            host.show()
            self.spin()
            self.assertEqual((m.width(), m.layout().box.width()), (width, float(width)))
            self.assertEqual(m.item_rect(1).right(), float(width))
        self.assertEqual(m.minimumSizeHint().width(), round(m.natural_width()))
        self.assertLess(m.natural_width(), 200.0)

    def test_a_number_is_the_width(self):
        m = self.track(column(self.ITEMS, width=180))
        self.assertEqual((m.sizeHint().width(), m.layout().box.width()), (180, 180.0))

    def test_none_has_the_content_width_where_the_layout_aligns_it(self):
        host = self.track(QWidget())
        m = Menu(self.ITEMS, "vertical-tabular", 1, width=None)
        QVBoxLayout(host).addWidget(m, 0, Qt.AlignmentFlag.AlignLeft)
        host.resize(500, 300)
        host.show()
        self.spin()
        self.assertEqual(m.width(), round(m.natural_width()))
        self.assertIsNone(m.item_style(2).divider)

    def test_only_the_last_item_of_a_compact_tabular_menu_has_a_divider(self):
        m = self.track(column(self.ITEMS, active=2, width="content"))
        self.assertEqual([m.item_style(i).divider for i in range(3)], [None, None, "top"])
        self.assertIsNone(self.track(column(("One",), width="content", active=0))
                          .item_style(0).divider)

    def test_the_last_item_of_a_compact_menu_has_the_corners_of_menu_css(self):
        m = self.track(column(self.ITEMS, "vertical", 0, width="content"))
        self.assertEqual(m.item_style(2).radius, (0.0, 4.0, 4.0, 0.0))
        self.assertEqual(m.item_style(0).radius, (4.0, 4.0, 0.0, 0.0))
        t = self.track(column(self.ITEMS, active=2, width="content"))
        self.assertEqual(t.item_style(2).radius, (4.0, 0.0, 0.0, 4.0))

    def test_what_is_no_width_is_refused(self):
        for variant, width in (("vertical", "wide"), ("menu", "content"), ("tabular", None)):
            with self.assertRaises(ValueError):
                Menu(self.ITEMS, variant, width=width)


GROUPS = ("Status", ItemSpec("Settings", header=True), "Audio", "Model",
          ItemSpec("About", header=True), "Licence")


class GroupTest(Base):
    def test_a_header_is_a_bold_item_that_no_click_reaches(self):
        for variant in VERTICAL:
            m = self.track(column(GROUPS, variant, 0))
            self.assertEqual([m.item_style(i).weight for i in (1, 2)], [700, 400])
            self.assertEqual([it.rect.height() for it in m.layout().items],
                             [m.item_rect(0).height()] * 6)
            clicks = []
            m.itemClicked.connect(clicks.append)
            m.clicked.connect(clicks.append)
            for i in (1, 2):
                QTest.mouseClick(m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                                 m.item_rect(i).center().toPoint())
            self.assertEqual(clicks, [2, 2])            # item 2 on both signals, the header never

    def test_only_a_tabular_header_has_a_hover_style(self):
        for variant, changes in (("vertical", False), ("vertical-tabular", True)):
            rest, hover = (menu.resolve_item(variant, 1, 3, state=s, header=True)
                           for s in ("default", "hover"))
            self.assertEqual(rest != hover, changes, variant)

    def test_a_header_is_never_active(self):
        m = self.track(column(GROUPS, active=0))
        with self.assertRaises(ValueError):
            m.set_active_index(1)
        self.assertEqual(m.active_index(), 0)
        with self.assertRaises(ValueError):
            Menu(GROUPS, "vertical", 1)
        with self.assertRaises(ValueError):
            Menu(GROUPS)                                # a horizontal menu

    def test_a_hidden_item_is_as_if_it_was_not_there(self):
        for variant in (*VERTICAL, "menu", "tabular", "secondary-pointing"):
            for gone in range(3):
                names = ["One", "Two", "Three"]
                m = self.track(column(names, variant, None))
                m.set_item_hidden(gone)
                rest = self.track(column([n for i, n in enumerate(names) if i != gone], variant,
                                         None))
                self.assertEqual(m.sizeHint(), rest.sizeHint(), (variant, gone))
                m.resize(m.sizeHint())
                self.assertTrue(render(m, 1.25) == render(rest, 1.25), (variant, gone))
                self.assertTrue(m.item_rect(gone).isEmpty())
                self.assertNotIn(f"m{gone + 1}", menu.measure(m)["parts"])
                m.set_item_hidden(gone, False)
                self.assertFalse(m.is_item_hidden(gone))
                self.assertEqual(m.item_rect(gone),
                                 self.track(column(names, variant, None)).item_rect(gone))

    def test_a_header_goes_with_the_last_item_of_its_group(self):
        m = self.track(column(GROUPS, active=0))
        m.set_item_hidden(2)
        self.assertFalse(m.is_item_hidden(1))
        m.set_item_hidden(3)
        self.assertEqual([m.is_item_hidden(i) for i in range(6)],
                         [False, True, True, True, False, False])
        m.set_item_hidden(3, False)
        self.assertFalse(m.is_item_hidden(1))
        lone = self.track(column(("One", ItemSpec("Nothing under it", header=True)), active=0))
        self.assertFalse(lone.is_item_hidden(1))

    def test_all_items_can_be_hidden(self):
        for variant in ("vertical", "menu"):
            m = self.track(column(("One", "Two"), variant, None))
            m.set_item_hidden(0)
            m.set_item_hidden(1)
            render(m, 1.0)
            self.assertEqual(m.sizeHint().height(), round(40 + m.margins[0] + m.margins[2]))

    def test_the_pointer_leaves_an_item_that_is_hidden(self):
        m = self.track(column(("One", "Two")))
        QTest.mousePress(m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         m.item_rect(0).center().toPoint())
        self.assertEqual(m.state(), "pressed-1")
        m.set_item_hidden(0)
        self.assertEqual((m.state(), m.hover_index()), ("default", -1))


class CountingMenu(Menu):
    """Keeps the rectangles of the repaints it asks for (None: all of it)."""

    def __init__(self, *args, **kw):
        self.asked: list[QRect | None] = []
        super().__init__(*args, **kw)

    def update(self, *args) -> None:
        self.asked.append(QRect(args[0]) if args else None)
        super().update(*args)


class MarkTest(Base):
    ICON = ItemSpec("Audio", "inbox")

    def menu(self, items=("General", "Audio", "Advanced"), **kw):
        m = self.shown(CountingMenu(items, "vertical-tabular", 0, **kw))
        m.resize(m.sizeHint())
        self.spin()
        m.asked.clear()
        return m

    def dot(self, m, i, scale=1.0) -> QColor:
        c = m.layout().items[i].mark.center()
        return render(m, scale).pixelColor(int(c.x() * scale), int(c.y() * scale))

    def test_the_dot_is_an_empty_circular_label_at_the_place_of_menu_css(self):
        for side, items, right in (("right", ("General",), 0.0), ("left", ("General",), 0.0),
                                   ("right", (self.ICON,), 16.515625 + 7.0),
                                   ("left", (self.ICON,), 12 * 0.14285714)):
            m = self.track(column(items, active=None, icon_side=side))
            m.set_item_mark(0, "blue")
            it = m.layout().items[0]
            self.assertEqual((it.mark.width(), it.mark.height()), (12.0, 12.0))
            self.assertAlmostEqual(it.mark.right(), it.rect.right() - 20 - right, 6)
            self.assertAlmostEqual(it.mark.y(), it.text_top - 12 * 0.15, 6)
            self.assertEqual(it.rect.height(), 42.0)
            style = menu.measure(m)["parts"]["l1"]["style"]
            self.assertEqual((style["backgroundColor"], style["borderTopLeftRadius"]),
                             ("rgba(33, 133, 208, 1)", "7000px"))

    def test_the_colour_is_a_name_or_a_css_colour(self):
        m = self.menu()
        for mark, shown in (("orange", "#f2711c"), ("#123456", "#123456")):
            m.set_item_mark(1, mark)
            for scale in SCALES:
                self.assertEqual(self.dot(m, 1, scale).name(), shown)
            self.assertEqual(m.item_mark(1), mark)
        m.set_item_mark(1, None)
        self.assertNotEqual(self.dot(m, 1).name(), "#123456")
        self.assertIsNone(m.item_mark(1))

    def test_what_can_have_no_dot_is_refused(self):
        m = self.track(column(GROUPS, active=0))
        with self.assertRaises(ValueError):
            m.set_item_mark(1, "blue")
        with self.assertRaises(ValueError):
            m.set_item_mark(0, "bluish")
        self.assertIsNone(m.item_mark(0))
        with self.assertRaises(ValueError):
            Menu([ItemSpec("One", mark="blue")])        # a horizontal menu

    def test_a_dot_repaints_its_own_area_and_the_same_dot_nothing(self):
        m = self.menu()
        m.set_item_mark(1, "blue", "New")
        area = m.layout().items[1].mark.toAlignedRect().adjusted(-1, -1, 1, 1)
        self.assertEqual(m.asked, [area])
        m.set_item_mark(1, "blue", "New")
        self.assertEqual(len(m.asked), 1)

    def test_a_removed_dot_fades_out_and_repaints_its_own_area(self):
        with mock.patch.object(menu, "reduced_motion", lambda: False):
            m = self.menu()
            m.set_item_mark(1, "#000000")
            full = self.dot(m, 1).red()
            m.asked.clear()
            m.set_item_mark(1, None, animate=True)
            self.assertIsNone(m.item_mark(1))
            anim = m._fades[1].anim
            anim.pause()
            seen = []
            for t in (0, 60, 120, 200):
                anim.setCurrentTime(t)
                seen.append(self.dot(m, 1).red())
            self.assertEqual(seen[0], full)
            self.assertEqual(seen, sorted(set(seen)))
            self.assertLess(seen[-1], 255)
            anim.setCurrentTime(300)
            self.assertEqual(self.dot(m, 1).red(), 255)
            self.assertEqual({r.getRect() for r in m.asked},
                             {m.layout().items[1].mark.toAlignedRect()
                              .adjusted(-1, -1, 1, 1).getRect()})
            self.assertEqual(m._fading, {})

    def test_a_new_dot_ends_the_fade(self):
        with mock.patch.object(menu, "reduced_motion", lambda: False):
            m = self.menu()
            m.set_item_mark(1, "#000000")
            m.set_item_mark(1, None, animate=True)
            m._fades[1].anim.setCurrentTime(150)
            m.set_item_mark(1, "#ff0000")
            self.assertEqual(self.dot(m, 1).name(), "#ff0000")
            self.assertEqual(m._fades[1].anim.state(), QAbstractAnimation.State.Stopped)

    def test_nothing_fades_when_nobody_sees_it_or_wants_it(self):
        m = self.menu()
        with mock.patch.object(menu, "reduced_motion", lambda: True):
            m.set_item_mark(1, "blue")
            m.set_item_mark(1, None, animate=True)
            self.assertEqual(m._fading, {})
        with mock.patch.object(menu, "reduced_motion", lambda: False):
            m.set_item_mark(1, "blue")
            m.set_item_mark(1, None, animate=True)
            self.assertEqual(m._fading, {1: "blue"})        # the control
            m.hide()
            self.assertEqual(m._fading, {})
            self.assertEqual(m._fades[1].anim.state(), QAbstractAnimation.State.Stopped)
            m.set_item_mark(1, "blue")
            m.set_item_mark(1, None, animate=True)
            self.assertEqual(m._fading, {})
            never = self.track(column())
            never.set_item_mark(1, "blue")
            never.set_item_mark(1, None, animate=True)
            self.assertEqual(never._fading, {})

    def test_the_content_width_has_room_for_the_dot(self):
        plain = self.track(column(width="content")).natural_width()
        m = self.menu(width="content")
        for i in range(3):
            m.set_item_mark(i, "blue")
        self.assertAlmostEqual(m.natural_width() - plain, 24.0, 6)
        with mock.patch.object(menu, "reduced_motion", lambda: False):
            for i in range(3):
                m.set_item_mark(i, None, animate=True)
            self.assertAlmostEqual(m.natural_width() - plain, 24.0, 6)
            for i in range(3):
                m._fades[i].anim.setCurrentTime(300)
        self.assertEqual(m.natural_width(), plain)
        kept = self.track(column(width="content", mark_room=True))
        before = kept.natural_width()
        self.assertAlmostEqual(before - plain, 24.0, 6)
        kept.set_item_mark(0, "blue")
        self.assertEqual(kept.natural_width(), before)


class SelectionTest(Base):
    ITEMS = ("Status", ItemSpec("Settings", header=True), "Audio",
             ItemSpec("Model", hidden=True), "Output")

    def host(self, **kw):
        """A menu between two buttons, in an active window."""
        host = QWidget()
        column_ = QVBoxLayout(host)
        host.before, host.after = QPushButton("before"), QPushButton("after")
        host.menu = CountingMenu(self.ITEMS, "vertical-tabular", 0, **{"selectable": True, **kw})
        for w in (host.before, host.menu, host.after):
            column_.addWidget(w)
        self.shown(host)
        host.activateWindow()
        self.spin()
        host.before.setFocus()
        self.seen = []
        host.menu.activeChanged.connect(self.seen.append)
        return host

    def test_the_default_menu_takes_no_focus_no_key_and_no_name(self):
        host = self.host(selectable=False)
        self.assertEqual(host.menu.focusPolicy(), Qt.FocusPolicy.NoFocus)
        QTest.keyClick(host.before, Qt.Key.Key_Tab)
        self.assertTrue(host.after.hasFocus())
        QTest.keyClick(host.menu, Qt.Key.Key_Down)
        QTest.mouseClick(host.menu, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         host.menu.item_rect(2).center().toPoint())
        self.assertEqual((host.menu.active_index(), self.seen), (0, []))
        self.assertEqual((host.menu.accessibleName(), host.menu.accessibleDescription()), ("", ""))

    def test_the_menu_is_one_tab_stop(self):
        host = self.host()
        QTest.keyClick(host.before, Qt.Key.Key_Tab)
        self.assertTrue(host.menu.hasFocus())
        QTest.keyClick(host.menu, Qt.Key.Key_Tab)
        self.assertTrue(host.after.hasFocus())
        self.assertEqual(self.seen, [])

    def test_up_and_down_pass_headers_and_hidden_items_and_stop_at_the_ends(self):
        host = self.host()
        for key, active in ((Qt.Key.Key_Up, 0), (Qt.Key.Key_Down, 2), (Qt.Key.Key_Down, 4),
                            (Qt.Key.Key_Down, 4), (Qt.Key.Key_Up, 2), (Qt.Key.Key_Up, 0)):
            QTest.keyClick(host.menu, key)
            self.assertEqual(host.menu.active_index(), active)
        self.assertEqual(self.seen, [2, 4, 2, 0])
        for key, modifier in ((Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier),
                              (Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)):
            QTest.keyClick(host.menu, key, modifier)
        self.assertEqual(host.menu.active_index(), 0)

    def test_the_keys_start_from_no_active_item_and_from_a_hidden_one(self):
        m = self.host().menu
        for start, key, active in ((None, Qt.Key.Key_Down, 0), (None, Qt.Key.Key_Up, 4),
                                   (3, Qt.Key.Key_Down, 4), (3, Qt.Key.Key_Up, 2)):
            m.set_active_index(start)
            QTest.keyClick(m, key)
            self.assertEqual(m.active_index(), active, (start, key))

    def test_a_horizontal_menu_goes_left_and_right(self):
        m = self.track(Menu(("One", "Two"), "tabular", 0, selectable=True))
        QTest.keyClick(m, Qt.Key.Key_Down)
        self.assertEqual(m.active_index(), 0)
        QTest.keyClick(m, Qt.Key.Key_Right)
        self.assertEqual(m.active_index(), 1)
        QTest.keyClick(m, Qt.Key.Key_Left)
        self.assertEqual(m.active_index(), 0)

    def test_a_click_selects_and_takes_no_focus(self):
        host = self.host()
        at_click = []
        host.menu.itemClicked.connect(lambda i: at_click.append((i, host.menu.active_index())))
        for i in (2, 1):                    # an item, the header
            QTest.mouseClick(host.menu, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             host.menu.item_rect(i).center().toPoint())
        self.assertEqual((at_click, self.seen), ([(2, 2)], [2]))
        self.assertTrue(host.before.hasFocus())

    def test_a_ring_marks_the_active_item_while_the_menu_has_the_focus(self):
        host = self.host()
        m = host.menu
        ring = QColor(menu.T["focusRingColor"]).rgb()

        def rings(i):
            r = m.item_rect(i)
            img = render(m, 1.0)
            return [img.pixel(int(r.center().x()), y) for y in (int(r.top()) + 1,
                                                                int(r.bottom()) - 2)]
        self.assertNotIn(ring, rings(0))
        m.asked.clear()
        m.setFocus(Qt.FocusReason.TabFocusReason)
        self.assertEqual(rings(0), [ring, ring])
        self.assertEqual(m.asked, [m.item_rect(0).toAlignedRect()])
        QTest.keyClick(m, Qt.Key.Key_Down)
        self.assertEqual((rings(2), ring in rings(0)), ([ring, ring], False))
        host.after.setFocus()
        self.assertNotIn(ring, rings(2))

    def test_a_screen_reader_gets_the_active_item_and_its_place(self):
        m = self.host().menu                # (a header and a hidden item do not count)
        self.assertEqual((m.accessibleName(), m.accessibleDescription()),
                         ("Status, tab 1 of 3", ""))
        m.set_item_mark(2, "blue", "2 changes")
        QTest.keyClick(m, Qt.Key.Key_Down)
        self.assertEqual((m.accessibleName(), m.accessibleDescription()),
                         ("Audio, tab 2 of 3", "2 changes"))
        m.set_item_mark(2, None)
        self.assertEqual(m.accessibleDescription(), "")
        m.set_item_hidden(3, False)
        self.assertEqual(m.accessibleName(), "Audio, tab 2 of 4")
        m.set_item_hidden(0)
        self.assertEqual(m.accessibleName(), "Audio, tab 1 of 3")
        m.set_item_hidden(2)                # the active one is not in the menu: nothing to say
        self.assertEqual(m.accessibleName(), "")

    def test_a_name_of_the_application_stays(self):
        m = self.host().menu
        m.setAccessibleName("Pages")
        m.set_item_mark(4, "blue", "New")
        m.set_active_index(4)
        self.assertEqual((m.accessibleName(), m.accessibleDescription()),
                         ("Pages", "Output, tab 3 of 3. New"))

    def test_the_application_gives_the_words(self):
        m = self.host(place_text="{number}/{count}: {text}").menu
        self.assertEqual(m.accessibleName(), "1/3: Status")
        m.place_text = "{text}"             # no place at all
        self.assertEqual(m.accessibleName(), "Status")      # (heard at once)
        QTest.keyClick(m, Qt.Key.Key_Down)
        self.assertEqual(m.accessibleName(), "Audio")

    def test_new_words_are_heard_at_once_also_with_a_name_of_the_application(self):
        m = self.host().menu
        m.setAccessibleName("Pages")
        m.set_active_index(2)
        m.place_text = "{number} of {count}: {text}"
        self.assertEqual((m.accessibleName(), m.accessibleDescription()),
                         ("Pages", "2 of 3: Audio"))

    # A wrong field, a broken format, a position, not a text, a type the value does not have, and
    # a letter of a text that can be empty.
    WRONG_WORDS = ("{title}", "{text", "{}", None, "{text:d}", "{text[0]}")

    def test_wrong_words_are_refused_when_they_are_set(self):
        m = self.host(place_text="{number}: {text}").menu
        for wrong in self.WRONG_WORDS:
            with self.subTest(wrong):
                with self.assertRaisesRegex(ValueError, r"\{text\}.*\{number\}.*\{count\}"):
                    m.place_text = wrong
                self.assertEqual((m.place_text, m.accessibleName()),
                                 ("{number}: {text}", "1: Status"))
        QTest.keyClick(m, Qt.Key.Key_Down)
        self.assertEqual(m.accessibleName(), "2: Audio")

    def test_wrong_words_are_refused_by_the_constructor(self):
        parent = self.track(QWidget())
        for wrong in self.WRONG_WORDS:
            for selectable, active in ((True, 0), (True, None), (False, 0)):
                with self.subTest(wrong=wrong, selectable=selectable, active=active):
                    with self.assertRaisesRegex(ValueError, "place_text"):
                        Menu(self.ITEMS, "vertical-tabular", active, parent,
                             selectable=selectable, place_text=wrong)
        self.assertEqual(parent.findChildren(QWidget), [])     # no half a menu is left in it

    def test_home_and_end_select_the_first_and_the_last_item_in_a_column(self):
        items = (ItemSpec("Top", header=True), "Status", "Audio", "Output",
                 ItemSpec("Model", hidden=True))
        m = self.track(column(items, "vertical-tabular", 2, selectable=True))
        seen = []
        m.activeChanged.connect(seen.append)
        for key, active in ((Qt.Key.Key_Home, 1), (Qt.Key.Key_Home, 1), (Qt.Key.Key_End, 3),
                            (Qt.Key.Key_End, 3)):
            QTest.keyClick(m, key)
            self.assertEqual(m.active_index(), active)
        self.assertEqual(seen, [1, 3])


class HorizontalKeysTest(Base):
    """The keys of a selectable menu whose items are in a row (issue #71)."""

    HORIZONTAL = ("menu", "tabular", "secondary-pointing")
    ITEMS = (ItemSpec("Model", hidden=True), "Words", "Sounds",
             ItemSpec("Old", hidden=True), "History", ItemSpec("Last", hidden=True))

    def host(self, variant="tabular", **kw):
        host = QWidget()
        row = QVBoxLayout(host)
        host.before, host.after = QPushButton("before"), QPushButton("after")
        host.menu = Menu(self.ITEMS, variant, 2, **{"selectable": True, **kw})
        for w in (host.before, host.menu, host.after):
            row.addWidget(w)
        self.shown(host)
        host.activateWindow()
        self.spin()
        host.before.setFocus()
        self.seen = []
        host.menu.activeChanged.connect(self.seen.append)
        return host

    def press(self, m, *steps):
        for key, active in steps:
            QTest.keyClick(m, key)
            self.assertEqual(m.active_index(), active, key)

    def test_it_is_one_tab_stop(self):
        for variant in self.HORIZONTAL:
            host = self.host(variant)
            QTest.keyClick(host.before, Qt.Key.Key_Tab)
            self.assertTrue(host.menu.hasFocus(), variant)
            QTest.keyClick(host.menu, Qt.Key.Key_Tab)
            self.assertTrue(host.after.hasFocus(), variant)
            self.assertEqual(self.seen, [])

    def test_left_and_right_stop_at_the_ends_with_one_signal_for_each_change(self):
        for variant in self.HORIZONTAL:
            self.press(self.host(variant).menu,
                       (Qt.Key.Key_Left, 1), (Qt.Key.Key_Left, 1), (Qt.Key.Key_Right, 2),
                       (Qt.Key.Key_Right, 4), (Qt.Key.Key_Right, 4), (Qt.Key.Key_Up, 4),
                       (Qt.Key.Key_Down, 4))
            self.assertEqual(self.seen, [1, 2, 4], variant)

    def test_home_and_end_pass_the_hidden_items(self):
        for variant in self.HORIZONTAL:
            self.press(self.host(variant).menu,
                       (Qt.Key.Key_Home, 1), (Qt.Key.Key_Home, 1), (Qt.Key.Key_End, 4),
                       (Qt.Key.Key_End, 4))
            self.assertEqual(self.seen, [1, 4], variant)

    def test_home_with_a_modifier_and_in_a_menu_without_selection_does_nothing(self):
        m = self.host().menu
        for key in (Qt.Key.Key_Home, Qt.Key.Key_End):
            QTest.keyClick(m, key, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClick(m, Qt.Key.Key_End, Qt.KeyboardModifier.KeypadModifier)
        self.assertEqual((m.active_index(), self.seen), (4, [4]))
        m = self.host(selectable=False).menu
        QTest.keyClick(m, Qt.Key.Key_Home)
        self.assertEqual((m.active_index(), self.seen), (2, []))

    def test_a_disabled_menu_takes_no_focus_and_no_key(self):
        host = self.host()
        host.menu.setEnabled(False)
        QTest.keyClick(host.before, Qt.Key.Key_Tab)
        self.assertTrue(host.after.hasFocus())
        self.press(host.menu, (Qt.Key.Key_Left, 2), (Qt.Key.Key_Home, 2), (Qt.Key.Key_End, 2))
        self.assertEqual(self.seen, [])

    def test_right_to_left_changes_neither_the_row_nor_the_keys(self):
        # What happens now: the library has no rule for right-to-left.
        m = self.host().menu
        m.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.spin()
        self.assertLess(m.item_rect(1).right(), m.item_rect(2).center().x())
        self.press(m, (Qt.Key.Key_Left, 1), (Qt.Key.Key_Right, 2), (Qt.Key.Key_Home, 1),
                   (Qt.Key.Key_End, 4))


class GlideTest(Base):
    ITEMS = tuple(f"Item {i}" for i in range(12))

    def setUp(self):
        patch = mock.patch.object(menu, "reduced_motion", lambda: self.reduced)
        self.reduced = False
        patch.start()
        self.addCleanup(patch.stop)

    def menu(self, variant="vertical-tabular", items=ITEMS, active=0, **kw):
        m = self.shown(CountingMenu(items, variant, active, **{"glide": True, **kw}))
        m.resize(m.sizeHint())
        self.spin()
        return m

    def go(self, m, i, at=None):
        """Select item ``i`` and hold the glide at ``at`` ms."""
        m.set_active_index(i)
        m._glide.anim.pause()
        if at is not None:
            m._glide.anim.setCurrentTime(at)

    def test_only_a_vertical_menu_glides_and_only_when_asked(self):
        with self.assertRaises(ValueError):
            Menu(("One", "Two"), "tabular", glide=True)
        m = self.menu(glide=False)
        m.set_active_index(5)
        known = [t.anim for t in m.tracks()]        # (each is made at its first use)
        self.assertCountEqual(stage(m).findChildren(QVariantAnimation), known)
        self.assertEqual(m._active_rect(m.layout()), m.item_rect(5))

    def test_the_box_goes_from_the_old_item_to_the_new_one(self):
        m = self.menu()
        self.go(m, 5, 0)
        self.assertEqual(m._active_rect(m.layout()).y(), m.item_rect(0).y())
        self.assertEqual((m.active_index(), m.item_style(5).weight), (5, 700))      # at once
        tops = []
        for t in range(0, 301, 10):
            m._glide.anim.setCurrentTime(t)
            tops.append(m._active_rect(m.layout()).y())
        self.assertEqual(tops, sorted(tops))
        self.assertGreater(len(set(tops)), 20)
        self.assertEqual(tops[-1], m.item_rect(5).y())

    def test_at_rest_the_pixels_are_those_without_it(self):
        for variant in VERTICAL:
            for kw in ({}, {"selectable": True}):
                m = self.menu(variant, GROUPS, 0, **kw)
                still = self.menu(variant, GROUPS, 0, glide=False, **kw)
                for i in (2, 5, 0):
                    self.go(m, i, 0)
                    still.set_active_index(i)
                    for scale in SCALES:
                        self.assertFalse(render(m, scale) == render(still, scale))
                    m._glide.anim.setCurrentTime(300)
                    for scale in SCALES:
                        self.assertTrue(render(m, scale) == render(still, scale),
                                        (variant, i, scale))

    def test_the_texts_stay_on_top_of_the_box(self):
        m = self.menu(items=GROUPS)
        self.go(m, 5, 0)
        m._glide.anim.setCurrentTime(120)
        box = m._active_rect(m.layout())
        crossed = [i for i in range(6) if m.item_rect(i).intersects(box) and i != 5]
        self.assertTrue(crossed)
        img = render(m, 1.0)
        middle = int(box.center().y())      # the box is there: its left border shows
        self.assertEqual(img.pixelColor(int(box.left()), middle).name(), "#d4d4d5")
        self.assertNotEqual(img.pixelColor(0, int(m.item_rect(5).center().y())).name(), "#d4d4d5")
        for i in crossed:
            it = m.layout().items[i]
            text = QRect(int(it.text_x), int(it.text_top), int(it.width_text), 14)
            self.assertLess(min(img.pixelColor(x, y).lightness()
                                for x in range(text.left(), text.right())
                                for y in range(text.top(), text.bottom())), 100, i)

    def test_a_frame_repaints_only_what_the_box_crosses(self):
        m = self.menu()
        self.go(m, 11, 0)
        before = m._active_rect(m.layout())
        for t in range(20, 301, 20):
            m.asked.clear()
            m._glide.anim.setCurrentTime(t)
            now = m._active_rect(m.layout())
            self.assertEqual(m.asked, [now.united(before).toAlignedRect().adjusted(-1, -1, 1, 1)])
            self.assertLess(m.asked[0].height(), m.height() / 3)
            before = now

    def test_the_frames_leave_no_trace(self):
        """What the frames repaint, laid over the frame before, is a full paint."""
        for variant in VERTICAL:
            m = self.menu(variant, selectable=True)
            m.activateWindow()
            m.setFocus(Qt.FocusReason.TabFocusReason)
            self.go(m, 7, 0)
            shown = render(m, 1.0)
            for t in (40, 90, 150, 200, 260, 300):
                m.asked.clear()
                m._glide.anim.setCurrentTime(t)
                area = m.asked[0].intersected(m.rect())
                part = render(m, 1.0, QRegion(area))
                p = QPainter(shown)
                p.drawImage(area.topLeft(), part, area)
                p.end()
                self.assertTrue(shown == render(m, 1.0), (variant, t))

    def test_a_frame_that_moves_no_pixel_asks_for_no_repaint(self):
        m = self.menu()
        self.go(m, 1, 0)
        m.asked.clear()
        for _ in range(5):
            m._glide_frame()
        self.assertEqual(m.asked, [])

    def test_a_new_choice_on_the_way_starts_where_the_box_is(self):
        m = self.menu()
        self.go(m, 8, 150)
        on_the_way = m._active_rect(m.layout()).y()
        self.assertTrue(m.item_rect(2).y() < on_the_way < m.item_rect(8).y())
        self.go(m, 1, 0)
        self.assertEqual(m._active_rect(m.layout()).y(), on_the_way)

    def test_it_stops_when_nobody_sees_it(self):
        m = self.menu()
        m.set_active_index(5)
        self.assertEqual(m._glide.anim.state(), QAbstractAnimation.State.Running)   # the control
        m.hide()
        self.assertEqual(m._glide.anim.state(), QAbstractAnimation.State.Stopped)
        self.assertEqual(m._active_rect(m.layout()), m.item_rect(5))
        m.set_active_index(2)
        self.assertEqual(m._glide.anim.state(), QAbstractAnimation.State.Stopped)
        self.assertEqual(m._active_rect(m.layout()), m.item_rect(2))
        self.assertEqual(self.track(column(glide=True))._glide.value, 0.0)

    def test_there_is_none_with_reduced_motion(self):
        self.reduced = True
        m = self.menu()
        m.set_active_index(5)
        self.assertEqual(m._glide.anim.state(), QAbstractAnimation.State.Stopped)
        self.assertEqual(m._active_rect(m.layout()), m.item_rect(5))

    def test_a_key_held_down_does_not_wait_for_it(self):
        m = self.menu(selectable=True)
        for repeated in (False, True):
            QCoreApplication.sendEvent(m, QKeyEvent(
                QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier, "",
                repeated))
            self.assertEqual(m._glide.anim.state() == QAbstractAnimation.State.Running,
                             not repeated)
        self.assertEqual(m.active_index(), 2)

    def test_an_active_item_that_comes_goes_or_is_hidden_does_not_glide(self):
        m = self.menu()
        for index in (None, 4):
            m.set_active_index(index)
            self.assertEqual(m._glide.anim.state(), QAbstractAnimation.State.Stopped)
            render(m, 1.0)
        m.set_active_index(6)
        m.set_item_hidden(6)
        self.assertEqual(m._glide.anim.state(), QAbstractAnimation.State.Stopped)
        self.assertIsNone(m._active_rect(m.layout()))
        render(m, 1.0)
        m.set_active_index(7)
        self.assertEqual(m._active_rect(m.layout()), m.item_rect(7))


class PaintCostTest(Base):
    def test_a_part_shows_the_same_pixels(self):
        for name, make in scenes().items():
            m = self.track(make())
            for scale in SCALES:
                for region in regions(m, 24):
                    part = render(m, scale, region)
                    with mock.patch.object(_box.Exposed, "meets", lambda *a: True), \
                            mock.patch.object(_box.Exposed, "within", lambda *a: False):
                        everything = render(m, scale, region)
                    with self.subTest(scene=name, scale=scale, part=[r.getRect() for r in region]):
                        self.assertTrue(part == everything)

    def test_only_the_items_under_the_part_are_drawn(self):
        m = self.track(column([f"Item {i}" for i in range(40)]))
        with mock.patch.object(menu, "draw_text", wraps=menu.draw_text) as drawn:
            render(m, 1.0)
            self.assertEqual(drawn.call_count, 40)          # the control
            drawn.reset_mock()
            c = m.item_rect(20).center().toPoint()
            render(m, 1.0, QRegion(QRect(c.x() - 20, c.y() - 3, 40, 7)))
            self.assertEqual(drawn.call_count, 1)


class LayoutCostTest(Base):
    def test_the_second_question_costs_nothing(self):
        for name, make in scenes().items():
            m = self.track(make())

            def ask():
                return m.sizeHint(), m.minimumSizeHint(), m.item_rect(1)
            first = ask()
            with mock.patch.object(menu, "colour") as colour, \
                    mock.patch.object(_box, "font_text_width") as measured:
                self.assertEqual(ask(), first, name)
                self.assertEqual((colour.call_count, measured.call_count), (0, 0), name)


if __name__ == "__main__":
    unittest.main()
