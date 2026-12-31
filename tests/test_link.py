# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.link`` (#97): the behaviour. The look against the browser is in the harness."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAccessible, QAccessibleActionInterface, QImage, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from fomantic_qt.link import OUTSET, Link, LinkText, TextLink
from harness import qt_driver

LEFT, NONE = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
TAB = Qt.Key.Key_Tab
BLUE, HOVER = (65, 131, 196), (30, 112, 191)


def render(w: QWidget) -> QImage:
    img = QImage(w.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0xffffffff)
    w.render(img, QPoint(), QRegion(w.rect()), QWidget.RenderFlag.DrawChildren)
    return img


class Counting(LinkText):
    """Keeps the areas it asks to repaint."""

    def __init__(self, *args, **kw):
        self.asked: list = []
        super().__init__(*args, **kw)

    def update(self, *args) -> None:
        self.asked.append(args[0] if args else self.rect())
        super().update(*args)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = qt_driver.app()

    def window(self, *widgets, width: int = 400) -> QWidget:
        host = QWidget()
        box = QVBoxLayout(host)
        for w in widgets:
            box.addWidget(w)
        box.addStretch()
        host.resize(width, 400)
        host.show()
        host.activateWindow()
        self.app.processEvents()
        self.addCleanup(qt_driver.dispose, host)
        return host

    def heard(self, w) -> list:
        out: list = []
        w.linkActivated.connect(out.append)
        return out

    def tab(self, key=TAB, mods=NONE) -> None:
        QTest.keyClick(self.app.focusWidget(), key, mods)
        self.app.processEvents()

    def point(self, w, index: int, line: int = 0) -> tuple[QWidget, QPoint]:
        anchor = w.link_widget(index)
        rect = w.layout_now().rects(index)[line].translated(OUTSET, OUTSET)
        return anchor, rect.center().toPoint() - anchor.pos()


def two() -> tuple:
    return ("Read the ", TextLink("manual", "m"), " first, then ask ", TextLink("the forum", "f"), ".")


LONG = ("Some text with ", TextLink("a link that goes over the end of a line", "long"), " and more.")


class KeyboardTest(Base):
    def test_tab_goes_to_each_link_and_enter_opens_it(self):
        before, text, alone, after = QPushButton("b"), LinkText(two()), Link("A link", "a"), QPushButton("a")
        self.window(before, text, alone, after)
        heard, one = self.heard(text), self.heard(alone)
        before.setFocus(Qt.FocusReason.TabFocusReason)
        order = []
        for _ in range(4):
            self.tab()
            f = self.app.focusWidget()
            order.append((text.focused_link(), alone.focused_link(), f is after))
            if f is not after:
                self.tab(Qt.Key.Key_Return)
        self.assertEqual(order, [(0, -1, False), (1, -1, False), (-1, 0, False), (-1, -1, True)])
        self.assertEqual((heard, one), (["m", "f"], ["a"]))
        self.tab(Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(alone.focused_link(), 0)

    def test_the_keypad_enter_opens_and_space_does_not(self):
        link = Link("A link", "a")
        self.window(link)
        heard = self.heard(link)
        link.setFocus()
        self.assertEqual(link.focused_link(), 0)        # (setFocus of the Link is that of its link)
        self.tab(Qt.Key.Key_Space)
        self.assertEqual(heard, [])
        self.tab(Qt.Key.Key_Enter)
        self.assertEqual(heard, ["a"])

    def test_the_ring_is_for_the_keyboard_and_not_for_a_click(self):
        link = Link("A link", "a")
        before = QPushButton("b")
        self.window(before, link)
        QTest.mouseClick(*self.point(link, 0)[:1], LEFT, NONE, self.point(link, 0)[1])
        self.assertEqual((link.focused_link(), link.link_widget(0).ring), (0, False))
        clicked = render(link)
        before.setFocus(Qt.FocusReason.TabFocusReason)
        self.tab()
        self.assertEqual((link.focused_link(), link.link_widget(0).ring), (0, True))
        ringed = render(link)
        self.assertNotEqual(clicked, ringed)
        self.assertEqual(ringed.pixelColor(OUTSET - 2, ringed.height() // 2).name(), "#101010")
        self.assertEqual(clicked.pixelColor(OUTSET - 2, clicked.height() // 2).name(), "#ffffff")


class PointerTest(Base):
    def test_a_click_on_a_link_opens_it_and_beside_it_nothing(self):
        text = LinkText(two(), width=360)
        host = self.window(text)
        heard = self.heard(text)
        for i, target in ((0, "m"), (1, "f")):
            anchor, at = self.point(text, i)
            self.assertIs(host.childAt(anchor.mapTo(host, at)), anchor)
            self.assertEqual(anchor.cursor().shape(), Qt.CursorShape.PointingHandCursor)
            QTest.mouseClick(anchor, LEFT, NONE, at)
        self.assertEqual(heard, ["m", "f"])
        self.assertIs(host.childAt(text.mapTo(host, QPoint(OUTSET + 5, OUTSET + 9))), text)    # plain text
        QTest.mouseClick(text, LEFT, NONE, QPoint(OUTSET + 5, OUTSET + 9))
        anchor, at = self.point(text, 0)
        QTest.mouseClick(anchor, Qt.MouseButton.RightButton, NONE, at)
        QTest.mousePress(anchor, LEFT, NONE, at)
        QTest.mouseRelease(anchor, LEFT, NONE, QPoint(-30, at.y()))         # (dragged away)
        self.assertEqual(heard, ["m", "f"])

    def test_a_link_over_two_lines_has_the_shape_of_its_lines(self):
        text = LinkText(LONG, width=200)
        host = self.window(text)
        first, second = text.layout_now().rects(0)
        anchor = text.link_widget(0)
        for rect in (first, second):
            at = rect.translated(OUTSET, OUTSET).center().toPoint()
            self.assertIs(host.childAt(text.mapTo(host, at)), anchor)
        # in the box of the child, but before the first line of the link: the plain text
        corner = QPoint(OUTSET + 5, int(OUTSET + first.center().y()))
        self.assertTrue(anchor.geometry().contains(corner))
        self.assertIs(host.childAt(text.mapTo(host, corner)), text)

    def test_the_hovered_link_alone_takes_the_hover_colour_and_repaints_its_area(self):
        text = Counting(two(), width=360)
        self.window(text)
        rect = text.layout_now().rects(1)[0].translated(OUTSET, OUTSET)
        text.asked.clear()
        QTest.mouseMove(*self.point(text, 1))
        self.app.processEvents()
        self.assertEqual(text.hover_index(), 1)
        self.assertEqual([text.link_colour(i).getRgb()[:3] for i in (0, 1)], [BLUE, HOVER])
        self.assertEqual(text.asked, [rect.adjusted(-OUTSET, -OUTSET, OUTSET, OUTSET).toAlignedRect()])
        text.asked.clear()
        QTest.mouseMove(text, QPoint(2, 2))
        self.app.processEvents()
        self.assertEqual((text.hover_index(), len(text.asked)), (-1, 1))
        text.set_hover(None)
        self.assertEqual(len(text.asked), 1)


class LayoutTest(Base):
    def test_a_text_follows_the_width_of_its_layout(self):
        text = LinkText(LONG)
        host = self.window(text, width=600)
        self.assertEqual(len(text.layout_now().rects(0)), 1)
        self.assertEqual(text.height(), 20 + 2 * OUTSET)
        host.resize(220, 400)
        self.app.processEvents()
        self.assertEqual(len(text.layout_now().rects(0)), 2)
        self.assertEqual(text.height(), text.heightForWidth(text.width()))
        self.assertGreaterEqual(text.height(), 40 + 2 * OUTSET)
        anchor = text.link_widget(0)
        self.assertEqual(anchor.geometry().height(), 20 + 17)      # both lines, after the resize

    def test_the_parts_of_a_line_touch_and_white_space_is_one_space(self):
        text = LinkText(["  Read \n the  ", TextLink(" manual ", "m"), "\n now  "], width=360)
        fragments = text.layout_now().fragments
        self.assertEqual([(f.text, f.link) for f in fragments], [("Read the ", None), ("manual ", 0), ("now", None)])
        for a, b in zip(fragments, fragments[1:]):
            self.assertEqual(a.rect.right(), b.rect.left())

    def test_the_box_of_a_link_is_that_of_an_inline_element(self):
        link = Link("A link")
        self.window(link)
        self.assertEqual((link.box_rect().height(), link.height()), (17.0, 17 + 2 * OUTSET))
        self.assertLess(link.width(), 100)                  # (not as wide as the window)
        self.assertEqual(LinkText(()).sizeHint().height(), 2 * OUTSET)

    def test_the_setters_keep_the_order_of_tab(self):
        before, text, after = QPushButton("b"), LinkText((TextLink("one", "1"),)), QPushButton("a")
        self.window(before, text, after)
        first = text.link_widget(0)
        text.set_parts((TextLink("one", "1"), " ", TextLink("two", "2"), " ", TextLink("three", "3")))
        self.app.processEvents()
        self.assertIs(text.link_widget(0), first)
        before.setFocus(Qt.FocusReason.TabFocusReason)
        for i in range(3):
            self.tab()
            self.assertEqual(text.focused_link(), i)
        self.tab()
        self.assertIs(self.app.focusWidget(), after)
        text.set_parts(("no link",))
        self.assertEqual((text.links(), text.focused_link()), ((), -1))

    def test_a_link_has_one_link(self):
        link = Link("A link", "a")
        link.set_text("Another")
        link.set_target("b")
        self.assertEqual((link.text(), link.target()), ("Another", "b"))
        self.assertRaises(ValueError, link.set_parts, ("plain",))
        self.assertRaises(TypeError, LinkText, [1])
        self.addCleanup(qt_driver.dispose, link)


class ScreenReaderTest(Base):
    def test_a_link_is_a_link_with_its_text_and_can_be_pressed(self):
        text, alone = LinkText(two()), Link("A link", "a")
        self.window(text, alone)
        heard = self.heard(text)
        face = QAccessible.queryAccessibleInterface(text.link_widget(1))
        self.assertEqual((face.role(), face.text(QAccessible.Text.Name)), (QAccessible.Role.Link, "the forum"))
        press = QAccessibleActionInterface.pressAction()
        self.assertIn(press, face.actionInterface().actionNames())
        face.actionInterface().doAction(press)
        self.assertEqual(heard, ["f"])
        whole = QAccessible.queryAccessibleInterface(text)
        self.assertEqual(whole.text(QAccessible.Text.Name), "Read the manual first, then ask the forum.")
        self.assertEqual(whole.childCount(), 2)
        alone.setAccessibleName("The manual")
        self.assertEqual(QAccessible.queryAccessibleInterface(alone.link_widget(0))
                         .text(QAccessible.Text.Name), "The manual")


if __name__ == "__main__":
    unittest.main()
