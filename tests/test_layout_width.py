# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``width=None``: a widget takes the width its layout gives (U3).

Each widget is put alone in a QVBoxLayout (no margins) of a host 300 px wide, then 500 px.
Its geometry must follow the host, its box must be the geometry less its paint margins, what it
paints must reach the box's right edge on a row where Fomantic paints the full width (a
background, a track, a rule) and stay inside the widget, and its height must not change.
``width=<n>`` keeps the old fixed width.
"""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QColor, QImage, QRegion  # noqa: E402
from PySide6.QtWidgets import QApplication, QSizePolicy, QVBoxLayout, QWidget  # noqa: E402

KEY = QColor(255, 0, 255)       # nothing in Fomantic's palette is pure magenta


def _progress(**kw):
    from fomantic_qt.progress import Progress
    return Progress(40, **kw)


def _message(**kw):
    from fomantic_qt.message import Message
    return Message("Header", "Some text", **kw)


def _table(**kw):
    from fomantic_qt.table import Table
    return Table(("Name", "Age"), ((("Ann", "30"),), (("Bob", "41"),)), celled=True, **kw)


def _header(**kw):
    from fomantic_qt.header import Header
    return Header("Title", dividing=True, **kw)


def _slider(**kw):
    from fomantic_qt.slider import Slider
    return Slider(0, 10, 4, **kw)


def _field(**kw):
    from fomantic_qt.form import FormField
    return FormField("Name", **kw)


def _segment(**kw):
    from fomantic_qt.segment import Segment
    return Segment("Some text", **kw)


def _mid(w):
    b = w.box_rect()
    return int(b.center().y())


# name -> (factory, the y (widget coordinates) of a row painted across the whole box)
WIDGETS = {
    "Progress": (_progress, _mid),
    "Message": (_message, _mid),
    "Table": (_table, lambda w: int(w.box_rect().top()) + 5),     # the header row's fill
    "Header": (_header, lambda w: int(w.box_rect().bottom()) - 1),  # the dividing rule
    "Slider": (_slider, lambda w: int(w.layout().track.center().y())),     # the track
    "FormField": (_field, lambda w: int(w.input_rect().center().y())),
    "Segment": (_segment, _mid),
}


def painted_span(w, y: int) -> tuple[int, int]:
    """(first, last) x of the widget's own paint on row ``y``, over a magenta key."""
    img = QImage(w.size(), QImage.Format.Format_ARGB32)
    img.fill(KEY)
    w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
    xs = [x for x in range(img.width()) if img.pixelColor(x, y) != KEY]
    return (xs[0], xs[-1]) if xs else (-1, -1)


class LayoutWidthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def host(self, widget):
        h = QWidget()
        lay = QVBoxLayout(h)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(widget)
        h.show()
        return h

    def at(self, host, width):
        host.resize(width, host.sizeHint().height())
        host.layout().activate()
        self.app.processEvents()

    def check_bar(self, w, fraction):
        """The bar ends at ``fraction`` of the track: bar colour just before, track after."""
        img = QImage(w.size(), QImage.Format.Format_ARGB32)
        img.fill(KEY)
        w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        box, y = w.box_rect(), _mid(w)
        end = int(box.left() + fraction * box.width())
        inside, outside = img.pixelColor(end - 6, y), img.pixelColor(end + 6, y)
        far = img.pixelColor(int(box.right()) - 6, y)
        self.assertNotEqual(inside, outside, (end, inside.name(), outside.name()))
        self.assertEqual(outside, far, "the track past the bar is one colour")

    def test_none_follows_the_layout(self):
        for name, (make, row) in WIDGETS.items():
            with self.subTest(name):
                w = make(width=None)
                self.assertEqual(w.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Expanding)
                host = self.host(w)
                seen = []
                for width in (300, 500):
                    self.at(host, width)
                    m = w.margins
                    box = w.box_rect()
                    self.assertEqual(w.width(), width)
                    self.assertAlmostEqual(box.width(), width - m[1] - m[3], places=3)
                    first, last = painted_span(w, row(w))
                    self.assertGreaterEqual(first, 0, "nothing painted on the probe row")
                    # the full-width part ends at the box (the slider's track at its padding)
                    right = w.layout().track.right() if name == "Slider" else box.right()
                    self.assertGreaterEqual(last, int(right) - 2, (width, first, last))
                    self.assertLess(last, w.width(), (width, first, last))
                    # what the widget laid out is the box it now has, not a stale width
                    self.assertAlmostEqual(w.box_dict()["width"], box.width(), places=3)
                    if name == "Progress":
                        self.check_bar(w, 0.40)
                    seen.append(w.height())
                self.assertEqual(seen[0], seen[1], "the height changed with the width")
                host.close()

    def test_the_hint_is_the_natural_width(self):
        for name, (make, _) in WIDGETS.items():
            with self.subTest(name):
                w = make(width=None)
                hint = w.sizeHint().width()
                self.assertGreater(hint, 0)
                self.assertLess(hint, 300)          # the samples' content is narrow
                if name == "Message":
                    # text wraps: the floor is the min-content width (tests/test_message_wrap.py)
                    self.assertLess(w.minimumSizeHint().width(), hint)
                else:
                    self.assertEqual(w.minimumSizeHint().width(), hint)

    def test_a_fixed_width_is_kept(self):
        for name, (make, _) in WIDGETS.items():
            with self.subTest(name):
                w = make(width=260.0)
                m = w.margins
                self.assertEqual(w.sizeHint().width(), round(260.0 + m[1] + m[3]))
                self.assertNotEqual(w.sizePolicy().horizontalPolicy(),
                                    QSizePolicy.Policy.Expanding)


if __name__ == "__main__":
    unittest.main()
