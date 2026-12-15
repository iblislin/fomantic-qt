# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Message(width=None)`` wraps at the width the layout gives (issue #18).

Its minimum width is the min-content width (the widest unbreakable word plus the padding and the
icon), its size hint the max-content (one line) width, and its height follows its width
(``heightForWidth``); a fixed ``width=`` keeps the box it always had.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QEvent, QObject, QPoint
from PySide6.QtGui import QColor, QImage, QRegion
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from fomantic_qt import message
from fomantic_qt._box import text_width
from fomantic_qt._textflow import min_content

LATIN = "A long sentence that should wrap in a narrow window. " * 4
CJK = "這是一段很長的中文訊息，應該要在狹窄的視窗中換行顯示，而不是把整個視窗撐寬。" * 3
HEADER = "A header that is long enough to need a second line as well"
ITEMS = ("The first list item is long enough to wrap in a narrow window",
         "A second item that also wraps when the window is this narrow")
KEY = QColor(255, 0, 255)       # nothing in Fomantic's palette is pure magenta
# (width, height) of `layout(width=None)` for two messages, measured before min-content existed
GOLD = ((163.0, 71.5), (220.2, 96.90625))

# every kind of content a message holds, around one long paragraph
VARIANTS = {
    "text": dict(text=LATIN),
    "header": dict(header=HEADER, text=LATIN),
    "items": dict(header=HEADER, items=ITEMS),
    "text and items": dict(text=LATIN, items=ITEMS),
    "icon": dict(header=HEADER, text=LATIN, icon="inbox"),
    "dismissible": dict(header=HEADER, text=LATIN, closable=True),
    "everything": dict(header=HEADER, text=LATIN, items=ITEMS, icon="inbox", closable=True),
    "compact": dict(text=LATIN, compact=True),
    "typed": dict(header=HEADER, text=LATIN, kind="warning"),
    "large": dict(header=HEADER, text=LATIN, size="large"),
}


class WrapCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        cls.app = qt_driver.app()
        cls._hosts: list[QWidget] = []

    def tearDown(self):
        for h in self._hosts:
            h.close()
            h.deleteLater()
        self._hosts.clear()

    def host(self, m, margins=0):
        h = QWidget()
        lay = QVBoxLayout(h)
        lay.setContentsMargins(margins, margins, margins, margins)
        lay.addWidget(m)
        self._hosts.append(h)
        return h

    def settle(self, host, width, height=0):
        """Show ``host`` ``width`` wide and tall enough for its content (a window may be made
        shorter than a height-for-width layout needs; Qt squeezes the widgets then)."""
        height = max(height, host.layout().totalHeightForWidth(width))
        host.resize(width, height)
        host.show()
        host.layout().activate()
        self.app.processEvents()

    def lines(self, m, name):
        return m.layout().block(name).lines


def block_texts(lay):
    """(name, text) of each text block of a layout, with its lines re-joined."""
    return [(b.name, b.lines) for b in lay.blocks if b.name != "list"]


class TheIssueTest(WrapCase):
    def test_the_program_of_the_issue(self):
        from PySide6.QtWidgets import QApplication
        m = message.Message(text="A long sentence that should wrap in a narrow window. " * 4,
                            kind="warning", width=None)
        w = QWidget()
        QVBoxLayout(w).addWidget(m)
        self._hosts.append(w)
        w.resize(400, 200)
        w.show()
        QApplication.processEvents()
        self.assertEqual(w.width(), 400)
        self.assertLess(m.minimumSizeHint().width(), 150)
        self.assertGreater(len(m.layout().block("text").lines), 1)

    def test_the_window_keeps_its_width_and_all_the_text_is_on_several_lines(self):
        for script, text, sep in (("Latin", LATIN, " "), ("CJK", CJK, "")):
            for name, kw in VARIANTS.items():
                with self.subTest(script=script, variant=name):
                    kw = {**kw}
                    if "text" in kw:
                        kw["text"] = text
                    if "header" in kw and script == "CJK":
                        kw["header"] = CJK[:30]
                    if "items" in kw and script == "CJK":
                        kw["items"] = (CJK[:28], CJK[10:40])
                    m = message.Message(width=None, **kw)
                    host = self.host(m, margins=11)
                    self.settle(host, 400)
                    self.assertEqual(host.width(), 400, "the window was widened")
                    lay = m.layout()
                    self.assertLessEqual(lay.width, m.width())
                    # the box is as tall as its content at this width, the widget holds it
                    self.assertEqual(m.height(), max(m.height(), message.snap(lay.height)))
                    self.assertEqual(message.snap(lay.height), m.heightForWidth(m.width()))
                    want = {"header": kw.get("header", ""), "text": kw.get("text", "")}
                    for block, source in want.items():
                        if not source:
                            continue
                        lines = lay.block(block).lines
                        self.assertGreater(len(lines), 1, block)
                        self.assertEqual(sep.join(lines), source.strip(), block)
                    for i, source in enumerate(kw.get("items", ()), 1):
                        lines = lay.block(f"li{i}").lines
                        self.assertEqual(sep.join(lines), source)
                    # every block, and the box, lie inside the widget; no line is wider
                    # than its block (there is no long word in these texts)
                    for b in lay.blocks:
                        self.assertLessEqual(b.x + b.w, m.width() + 1e-6, b.name)
                        self.assertLessEqual(b.y + b.h, m.height() + 1e-6, b.name)
                        for line in b.lines:
                            self.assertLessEqual(text_width(line, b.font_px, b.weight), b.w + 1e-6,
                                                 (b.name, line))


class MinimumWidthTest(WrapCase):
    PAD = 2 * 21.0
    WORD = "Supercalifragilistic"

    def test_one_long_word_sets_the_minimum(self):
        m = message.Message(text="a few short words and " + self.WORD, width=None)
        want = text_width(self.WORD, 14.0, 400) + self.PAD
        self.assertEqual(m.minimumSizeHint().width(), message.snap(want))
        self.assertEqual(message.content_widths(text=m._args["text"])[0], want)
        # a layout cannot make it narrower: the window is held at the minimum
        host = self.host(m)
        self.settle(host, 40)
        self.assertEqual(host.width(), message.snap(want))
        self.assertIn(self.WORD, m.layout().block("text").lines)
        # and every line other than the word's wraps as far as the word lets it
        self.assertEqual(m.layout().block("text").lines[-1], self.WORD)

    def test_the_header_is_measured_bold_at_its_own_size(self):
        want = text_width(self.WORD, 16.0, 700) + self.PAD
        self.assertEqual(message.content_widths(header=self.WORD, text="short")[0], want)
        m = message.Message(header=self.WORD, text="short", width=None)
        self.assertEqual(m.minimumSizeHint().width(), message.snap(want))

    def test_a_list_item_is_indented_by_one_em(self):
        want = text_width(self.WORD, 14.0, 400) + 14.0 + self.PAD
        self.assertEqual(message.content_widths(items=(self.WORD, "a b"))[0], want)

    def test_the_icon_and_its_gap_come_off_the_text_width(self):
        icon = 47.0 + 8.4 / 14.0 * 42.0      # round(1.125 * 42) and 0.6em of the icon's 3em
        want = text_width(self.WORD, 14.0, 400) + icon + self.PAD
        self.assertAlmostEqual(message.content_widths(text=self.WORD, icon="inbox")[0], want)

    def test_the_close_icon_adds_no_width(self):
        # `.ui.message > .close.icon` is absolutely positioned
        m = message.Message(text=self.WORD, width=None)
        c = message.Message(text=self.WORD, closable=True, width=None)
        self.assertEqual(c.minimumSizeHint().width(), m.minimumSizeHint().width())

    def test_cjk_breaks_between_characters_so_the_minimum_is_one_character(self):
        m = message.Message(text=CJK, width=None)
        widest = max(text_width(c, 14.0, 400) for c in CJK if c not in "，。")
        self.assertLess(m.minimumSizeHint().width(), widest + 2 * 21 + 20)
        self.assertEqual(message.content_widths(text=CJK)[0],
                         min_content(CJK, 14.0, 400) + self.PAD)

    def test_min_is_below_max_and_max_is_the_natural_width(self):
        for name, kw in VARIANTS.items():
            with self.subTest(name):
                lo, hi = message.content_widths(kw.get("header", ""), kw.get("text", ""),
                                                kw.get("items", ()), kw.get("icon"),
                                                kw.get("size", "medium"))
                self.assertLess(lo, hi)
                self.assertEqual(hi, message.layout(width=None, **{
                    k: v for k, v in kw.items() if k != "kind"}).width)
                m = message.Message(width=None, **kw)
                self.assertEqual(m.sizeHint().width(), message.snap(hi))
                if not kw.get("compact"):
                    self.assertEqual(m.minimumSizeHint().width(), message.snap(lo))


class HeightForWidthTest(WrapCase):
    def test_the_height_follows_the_width_the_window_gives(self):
        for name, kw in VARIANTS.items():
            with self.subTest(name):
                m = message.Message(width=None, **kw)
                host = self.host(m)
                heights = []
                floor = m.minimumSizeHint().width()
                for width in (900, 600, 400, 300, 220, 180):
                    if width < floor:
                        continue
                    self.settle(host, width)
                    self.assertEqual(host.width(), width)
                    lay = m.layout()
                    args = {k: v for k, v in m._args.items() if k != "width"}
                    if kw.get("compact"):
                        # an inline-block: as wide as the window lets it, up to its max-content
                        args["compact"] = False
                        args["width"] = min(width, m.sizeHint().width())
                    else:
                        args["width"] = float(width)
                    self.assertEqual(lay.height, message.layout(**args).height, width)
                    self.assertEqual(m.heightForWidth(width), message.snap(lay.height))
                    heights.append(lay.height)
                self.assertEqual(heights, sorted(heights), "wider is never taller")
                self.assertGreater(heights[-1], heights[0])

    def test_a_message_that_fits_is_as_tall_as_one_line_of_each_block(self):
        m = message.Message(header="Done", text="Saved.", width=None)
        self.assertEqual(m.heightForWidth(1000), m.sizeHint().height())
        self.assertEqual(m.heightForWidth(1000), message.snap(
            message.layout("Done", "Saved.", width=1000).height))

    def test_it_asks_to_be_laid_out_by_height_for_width(self):
        m = message.Message(text=LATIN, width=None)
        self.assertTrue(m.hasHeightForWidth())
        self.assertTrue(m.sizePolicy().hasHeightForWidth())
        # a Fixed / Maximum vertical policy would cap it at its one-line height
        self.assertEqual(m.sizePolicy().verticalPolicy(), QSizePolicy.Policy.Preferred)

    def test_the_box_is_painted_at_its_content_height_in_a_taller_widget(self):
        m = message.Message(text=LATIN, width=None)
        host = self.host(m)
        self.settle(host, 300, 600)
        self.assertGreater(m.height(), message.snap(m.layout().height))
        img = QImage(m.size(), QImage.Format.Format_ARGB32)
        img.fill(KEY)
        m.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        box = message.snap(m.layout().height)
        self.assertNotEqual(img.pixelColor(5, box // 2), KEY)
        self.assertEqual(img.pixelColor(5, box + 5), KEY)

    def test_the_layout_is_told_when_the_hints_change(self):
        m = message.Message(text=LATIN, width=None)
        host = self.host(m)
        self.settle(host, 300)
        seen = []

        class Watch(QObject):
            def eventFilter(self, obj, event):          # noqa: N802
                if event.type() == QEvent.Type.LayoutRequest:
                    seen.append(obj)
                return False
        watch = Watch()
        host.installEventFilter(watch)
        self.app.processEvents()
        seen.clear()
        m._invalidate()
        self.app.processEvents()
        self.assertTrue(seen, "no LayoutRequest after the hints were invalidated")
        host.removeEventFilter(watch)

    def test_hiding_the_message_gives_its_room_back(self):
        m = message.Message(text=LATIN, width=None)
        other = QWidget()
        other.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(m)
        lay.addWidget(other)
        self._hosts.append(host)
        self.settle(host, 300, 400)
        self.assertGreaterEqual(other.y(), message.snap(m.layout().height))
        m.hide_now()
        host.layout().activate()
        self.app.processEvents()
        self.assertEqual(other.y(), 0)


class InAPopupTest(WrapCase):
    def test_a_popup_wraps_the_message_at_its_max_width(self):
        from fomantic_qt import popup
        m = message.Message(header="Heads up", text=LATIN, width=None)
        style = popup.resolve()
        lay = popup.widget_layout(style, m)
        self.assertEqual(lay.width, 250.0)                      # capped at the max width
        inner = lay.content.width()
        self.assertEqual(lay.content.height(), m.heightForWidth(int(inner + 0.999)))
        self.assertGreater(lay.content.height(), m.sizeHint().height())
        # and never narrower than its min-content width
        word = message.Message(text="W" * 60, width=None)
        self.assertEqual(popup.widget_layout(style, word).content.width(),
                         word.minimumSizeHint().width())


class CompactTest(WrapCase):
    def test_a_compact_message_takes_its_max_content_when_there_is_room(self):
        m = message.Message(text="A compact message.", compact=True, width=None)
        host = self.host(m)
        self.settle(host, 900)
        self.assertEqual(m.layout().width, message.layout(text="A compact message.",
                                                          compact=True).width)
        self.assertLess(m.layout().width, m.width())    # the widget is wider than its box
        img = QImage(m.size(), QImage.Format.Format_ARGB32)
        img.fill(KEY)
        m.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        self.assertEqual(img.pixelColor(m.width() - 5, 5), KEY, "painted past its box")

    def test_a_compact_message_wraps_when_the_window_is_narrower(self):
        m = message.Message(text=LATIN, compact=True, width=None)
        host = self.host(m)
        self.settle(host, 400)
        self.assertEqual(host.width(), 400)
        self.assertEqual(m.layout().width, 400)
        self.assertGreater(len(m.layout().block("text").lines), 1)

    def test_a_compact_message_with_a_fixed_width_ignores_it_as_before(self):
        m = message.Message(text=LATIN, compact=True, width=200.0)
        self.assertEqual(m.width(), message.snap(message.layout(text=LATIN, compact=True).width))
        self.assertFalse(m.hasHeightForWidth())


class FixedWidthTest(WrapCase):
    def test_a_fixed_width_message_is_the_box_it_always_was(self):
        for name, kw in VARIANTS.items():
            with self.subTest(name):
                kw = {k: v for k, v in kw.items() if k != "compact"}
                m = message.Message(width=300.0, **kw)
                lay = message.layout(width=300.0, **{k: v for k, v in kw.items()
                                                     if k != "kind"})
                self.assertEqual((m.width(), m.height()),
                                 (300, message.snap(lay.height)))
                self.assertEqual(m.sizeHint(), m.minimumSizeHint())
                self.assertEqual(m.sizeHint().width(), 300)
                self.assertFalse(m.hasHeightForWidth())
                self.assertFalse(m.sizePolicy().hasHeightForWidth())
                self.assertNotEqual(m.sizePolicy().horizontalPolicy(),
                                    QSizePolicy.Policy.Expanding)
                self.assertEqual(m.layout().width, 300.0)
                self.assertEqual(m.layout().height, lay.height)

    def test_a_fixed_width_message_does_not_wrap_to_a_narrow_window(self):
        m = message.Message(text=LATIN, width=300.0)
        lines = list(m.layout().block("text").lines)
        host = self.host(m)
        self.settle(host, 100)
        self.assertGreaterEqual(host.width(), 300)     # the window is held at the message
        self.assertEqual(m.width(), 300)
        self.assertEqual(m.layout().block("text").lines, lines)

    def test_layout_without_a_width_is_unchanged(self):
        # the shrink-to-fit numbers `layout(width=None)` gave before min-content existed
        self.assertEqual(message.layout(text="A compact message.", compact=True).width, 168.0)
        for kw, want in (
                (dict(header="Changes saved", text="Saved to the server."), GOLD[0]),
                (dict(header="Changes saved", items=("First item", "Second item"), icon="inbox"),
                 GOLD[1])):
            lay = message.layout(width=None, **kw)
            self.assertEqual((lay.width, lay.height), want, kw)


if __name__ == "__main__":
    unittest.main()
