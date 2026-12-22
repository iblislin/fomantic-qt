# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A `FormField` whose control, or a widget in its label row, paints outside its CSS box (issue #55):
a toggle's knob, a shadow. The field places it by its box, so it lines up with the other fields, and
cuts none of the ink; its size hint is that of the box, so nothing gets taller.

`ScanTest` finds the components that hold such a margin, so that a new one is not forgotten."""

from __future__ import annotations

import ast
import pathlib
import unittest

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt import _box, form
from fomantic_qt.accordion import Accordion
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.input import Input
from fomantic_qt.label import Label
from fomantic_qt.menu import Menu
from fomantic_qt.progress import Progress
from fomantic_qt.segment import Segment
from fomantic_qt.slider import Slider
from fomantic_qt.step import Steps, StepSpec
from fomantic_qt.tab import Tab
from tests.qt_cleanup import QtCleanup

SCALES = (1.0, 1.25, 1.5)
PAD = 20                    # the space around the fields, where the ink may hang


def toggle(text: str = "Use the API") -> Checkbox:
    return Checkbox(text, "toggle")


# the components whose margins are ink that hangs over the box: placed by the box
INK = {
    "toggle": toggle,
    "Dropdown": lambda: Dropdown(["Alpha", "Beta"]),
    "Slider": lambda: Slider(0, 100, 30, width=None),
    "Accordion": lambda: Accordion([("One", "a text"), ("Two", "a text")], variant="styled"),
    "Menu": lambda: Menu(["Home", "Messages"]),
    "Tab": lambda: Tab([("First", "a pane"), ("Second", "a pane")]),
}
# components with margins that are more than ink (a label under the box, a CSS margin, a room of 16
# px and more for a shadow, which would hang over the next field): placed whole
WHOLE = {
    "Progress": lambda: Progress(40, "a label"),
    "Segment": lambda: Segment("a text", variant="raised", width=200),
    "Steps": lambda: Steps([StepSpec("One"), StepSpec("Two")]),
    "Label": lambda: Label("a label", pointing="above"),
}


class Requests(QObject):
    seen = 0

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        self.seen += event.type() == QEvent.Type.LayoutRequest
        return False


class Container(QWidget):
    """A control of an application's own: a toggle in a row, with the room for its ink, which it
    declares."""

    def __init__(self):
        super().__init__()
        self.toggle = toggle()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.toggle)

    def ink_margins(self):
        return self.toggle.margins()


class Inked(QWidget):
    """A widget with a box and an ink margin that a test chooses; its height may follow the width
    of its box (``area``)."""

    def __init__(self, ink, w: int = 60, h: int = 20, area: int = 0):
        super().__init__()
        self.ink, self.w, self.h, self.area = ink, w, h, area

    def ink_margins(self):
        return self.ink

    def sizeHint(self) -> QSize:  # noqa: N802
        t, r, b, left = self.ink
        return QSize(self.w + left + r, self.h + t + b)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return bool(self.area)

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        t, r, b, left = self.ink
        return self.area // (width - left - r) + t + b if self.area else -1

    def box_rect(self) -> QRectF:
        t, r, b, left = self.ink
        return QRectF(left, t, self.width() - left - r, self.height() - t - b)


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def spin(self, n: int = 8) -> None:
        for _ in range(n):
            QApplication.processEvents()

    def page(self, *fields, show: bool = True) -> QWidget:
        """The fields in a column, ``PAD`` px of space around it."""
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(PAD, PAD, PAD, PAD)
        column.setSpacing(PAD)
        for f in fields:
            column.addWidget(f)
        column.addStretch(1)
        page.resize(440, page.sizeHint().height() + 2 * PAD)
        if show:
            self.shown(page)
            self.spin()
        else:
            self.track(page)
        return page

    def box_at(self, widget, page) -> tuple[float, float]:
        """The top left corner of a widget's CSS box in the page."""
        at = widget.mapTo(page, QPoint(0, 0))
        box = widget.box_rect()
        return at.x() + box.x(), at.y() + box.y()

    def picture(self, page: QWidget, scale: float) -> QImage:
        img = QImage(page.size() * scale, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(scale)
        img.fill(0xffffffff)
        page.render(img)
        return img

    def assertWhole(self, widget, page: QWidget) -> None:  # noqa: N802
        """No ancestor cuts ``widget``."""
        self.assertEqual(widget.visibleRegion().boundingRect(), widget.rect())


class ControlTest(Base):
    def test_the_box_lines_up_with_the_other_fields(self):
        for name, make in INK.items():
            with self.subTest(name):
                control, plain = make(), Input()
                field = form.FormField(None, width=None, control=control)
                above = form.FormField(None, width=None, control=plain)
                page = self.page(above, field)
                x, y = self.box_at(control, page)
                self.assertEqual(x, plain.mapTo(page, QPoint(0, 0)).x())
                self.assertEqual(x, PAD)
                self.assertEqual(y, PAD + 38 + PAD)         # the input, the space: no ink margin
                self.assertWhole(control, page)

    def test_the_picture_is_that_of_the_control_with_nothing_around_it(self):
        for name, make in INK.items():
            control, free = make(), make()
            for w in (control, free):
                w.setFocusPolicy(Qt.FocusPolicy.NoFocus)    # (one of two windows has the focus)
            page = self.page(form.FormField(None, width=None, control=control))
            alone = self.page(show=False)
            free.setParent(alone)
            free.setGeometry(control.rect().translated(control.mapTo(page, QPoint(0, 0))))
            alone.resize(page.size())
            self.shown(alone)
            self.spin()
            for scale in SCALES:
                with self.subTest(name, scale=scale):
                    self.assertEqual(self.picture(page, scale), self.picture(alone, scale))

    def test_the_size_hint_is_that_of_the_box(self):
        for name, make in INK.items():
            with self.subTest(name):
                control = make()
                field = form.FormField(None, width=None, control=control)
                self.page(field)
                t, r, b, left = _box.ink_margins(control)
                self.assertGreater(t + r + b + left, 0)
                hint = control.sizeHint()
                self.assertEqual(field.sizeHint(),
                                 QSize(hint.width() - left - r, hint.height() - t - b))
                self.assertEqual(field.heightForWidth(400), round(field.box_rect().height()))
                self.assertLessEqual(field.minimumSizeHint().width(), field.sizeHint().width())

    def test_a_label_above_has_the_room_already(self):
        control = toggle()
        field = form.FormField("Name", width=None, control=control)
        page = self.page(field)
        self.assertEqual(field.margins[0], 0.0)
        self.assertEqual(self.box_at(control, page), (PAD, PAD + 24.0))
        self.assertWhole(control, page)

    def test_the_prompt_follows_the_box(self):
        control = toggle()
        field = form.FormField(None, width=None, control=control, error=True, prompt="Wrong")
        self.page(field)
        self.assertEqual(field.prompt_rect().top() - field.input_rect().bottom(), 12.0)
        self.assertEqual(field.prompt_rect().bottom(), field.box_rect().bottom())
        self.assertEqual(field.prompt_rect().left(), field.box_rect().left() + 2)

    def test_the_toggle_still_takes_its_clicks_and_the_margin_none(self):
        control = toggle()
        field = form.FormField(None, width=None, control=control)
        self.page(field)
        clicks = []
        field.clicked.connect(lambda: clicks.append(1))
        QTest.mouseClick(control, Qt.MouseButton.LeftButton, pos=QPoint(20, 10))
        self.assertTrue(control.isChecked())
        QTest.mouseClick(field, Qt.MouseButton.LeftButton, pos=QPoint(200, 0))
        self.assertEqual(clicks, [])
        QTest.mouseClick(field, Qt.MouseButton.LeftButton, pos=QPoint(200, 8))
        self.assertEqual(clicks, [1])

    def test_a_container_that_declares_the_ink(self):
        control = Container()
        page = self.page(form.FormField(None, width=None, control=control))
        self.assertEqual(self.box_at(control.toggle, page), (PAD, PAD))
        self.assertWhole(control.toggle, page)

    def test_the_control_has_its_own_size(self):
        control = Inked((1, 2, 3, 4), 60, 20)
        field = form.FormField(None, width=None, control=control)
        page = self.page(field)
        self.assertEqual(control.size(), control.sizeHint())
        self.assertEqual((field.input_rect().width(), field.input_rect().height()), (60.0, 20.0))
        self.assertEqual(self.box_at(control, page), (PAD, PAD))
        self.assertWhole(control, page)

    def test_a_control_whose_height_follows_its_width(self):
        control = Inked((1, 2, 3, 4), 100, 40, area=4000)
        field = form.FormField(None, width=None, control=control)
        page = self.page(field)
        self.assertEqual(control.box_rect().size().toTuple(), (100.0, 40.0))
        narrow = form.FormField(None, width=50, control=Inked((1, 2, 3, 4), 100, 40, area=4000))
        self.track(narrow)
        self.assertEqual(narrow.input_rect().height(), 80.0)
        self.assertEqual(self.box_at(control, page), (PAD, PAD))

    def test_a_layout_that_only_moves_the_field_or_only_resizes_it(self):
        """The field learns its place from the move or from the resize, whichever comes."""
        page = self.page(form.FormField(None, width=None))
        for ink, start in (((1, 0, 3, 3), QRect(0, 0, 400, 20)),
                           ((0, 0, 4, 0), QRect(PAD, PAD, 30, 20))):
            with self.subTest(ink=ink):
                control = Inked(ink)
                field = form.FormField(None, width=None, control=control, parent=page)
                field.setGeometry(start)
                field.show()
                self.spin()
                page.layout().insertWidget(0, field)
                self.spin()
                self.assertEqual(self.box_at(control, page), (PAD, PAD))
                self.assertWhole(control, page)
                page.resize(page.width() + 10, page.height())       # (the second does not move)
                self.spin()
                self.assertEqual(field.box_rect().width(), page.width() - 2 * PAD)
                self.assertWhole(control, page)
                page.layout().removeWidget(field)
                field.hide()

    def test_a_layout_in_the_layout(self):
        control = toggle()
        page = self.page()
        row = QHBoxLayout()
        page.layout().insertLayout(0, row)
        row.addWidget(form.FormField(None, width=None, control=control))
        page.resize(440, 200)
        self.spin()
        self.assertEqual(self.box_at(control, page), (PAD, PAD))
        self.assertWhole(control, page)

    def test_a_field_in_a_field(self):
        control = toggle()
        inner = form.FormField(None, width=None, control=control)
        outer = form.FormField("Name", width=None, control=inner)
        page = self.page(outer)
        self.assertEqual(self.box_at(control, page), (PAD, PAD + 24.0))
        self.assertWhole(control, page)

    def test_a_field_with_no_layout_holds_the_margin(self):
        """The caller gives the geometry: the size hint has the room, as a toggle's own has."""
        control = toggle()
        field = self.track(form.FormField(None, width=300, control=control))
        t, r, b, left = control.margins()
        box = round(control.sizeHint().height()) - t - b
        self.assertEqual(field.sizeHint(), QSize(300 + left + r, box + t + b))
        field.resize(field.sizeHint())
        field.show()
        self.spin()
        self.assertEqual(field.pos() + control.pos(), field.pos())
        self.assertWhole(control, field)


class LabelRowTest(Base):
    def test_a_toggle_at_the_end_is_whole_at_the_top_of_the_row(self):
        for width in (None, 400):
            with self.subTest(width=width):
                end = toggle("No limit")
                field = form.FormField("Name", width=width)
                field.add_label_widget(end, "end")
                page = self.page(field)
                x, y = self.box_at(end, page)
                self.assertEqual(y, PAD)
                self.assertEqual(x + end.box_rect().width(), PAD + 400)
                self.assertWhole(end, page)
                self.assertEqual(field.sizeHint().height(), 62)      # as without the toggle
                self.assertEqual(field.margins, (1.0, 0.0, 0.0, 0.0))   # the text has the left

    def test_a_toggle_after_the_text(self):
        after = toggle("")
        field = form.FormField(None, width=None)
        field.add_label_widget(after, "after")          # the first in its row, and no text beside
        page = self.page(field)
        self.assertEqual(self.box_at(after, page), (PAD, PAD))
        self.assertWhole(after, page)

    def test_ink_right_of_the_field(self):
        end = Inked((1, 5, 3, 3))
        field = form.FormField("Name", width=None)
        field.add_label_widget(end, "end")
        page = self.page(field)
        self.assertEqual(field.margins, (1.0, 5.0, 0.0, 0.0))
        x, y = self.box_at(end, page)
        self.assertEqual((x + end.box_rect().width(), y), (PAD + 400, PAD))
        self.assertWhole(end, page)

    def test_the_label_is_painted_where_a_plain_field_has_it(self):
        def field(control, **kw):
            f = form.FormField("Name", required=True, width=None, control=control)
            if kw:
                f.add_label_widget(kw["end"], "end")
            return f
        inked = field(Inked((0, 0, 0, 3)), end=toggle("No limit"))
        area = QRect(PAD - 4, PAD - 4, 80, 24)
        pictures = [self.picture(self.page(f), 1.0).copy(area) for f in (inked, field(Inked((0,) * 4)))]
        self.assertEqual(inked.margins[0], 1.0)
        self.assertEqual(inked.margins[3], 3.0)
        self.assertEqual(*pictures)
        self.assertGreater(len({pictures[0].pixel(x, y) for x in range(80) for y in range(24)}), 10)

    def test_the_text_and_the_input_do_not_move(self):
        plain, field = form.FormField("Name", width=None), form.FormField("Name", width=None)
        field.add_label_widget(toggle("No limit"), "end")
        page = self.page(plain, field)

        def places(f):
            top = f.mapTo(page, QPoint(0, 0)).y()
            return [top + r.top() for r in (f.label_rect(), f.input_rect())]
        self.assertEqual(places(plain), [PAD, PAD + 24])
        self.assertEqual(places(field), [2 * PAD + 62, 2 * PAD + 62 + 24])


class ChangeTest(Base):
    def test_a_toggle_that_comes_and_goes(self):
        field = form.FormField("Name", width=None)
        page = self.page(field)
        before = field.geometry()
        end = toggle("No limit")
        field.add_label_widget(end, "end")
        self.spin()
        self.assertEqual(field.geometry(), before.adjusted(0, -1, 0, 0))
        self.assertWhole(end, page)
        field.remove_label_widget(end)
        self.track(end)
        self.assertEqual(field.geometry(), before)      # at once, before the layout runs
        self.spin()
        self.assertEqual(field.geometry(), before)

    def test_a_control_that_gets_and_loses_its_ink(self):
        control = toggle()
        field = form.FormField(None, width=None, control=control)
        page = self.page(field)
        control.variant = "checkbox"
        control.updateGeometry()
        self.spin()
        self.assertEqual(field.geometry().topLeft(), QPoint(PAD, PAD))
        self.assertEqual(self.box_at(control, page), (PAD, PAD))
        control.variant = "toggle"
        control.updateGeometry()
        self.spin()
        self.assertEqual(self.box_at(control, page), (PAD, PAD))
        self.assertWhole(control, page)

    def test_the_page_changes_its_size(self):
        control, end = toggle(), toggle("No limit")
        a = form.FormField(None, width=None, control=control)
        b = form.FormField("Name", width=None)
        b.add_label_widget(end, "end")
        page = self.page(a, b)
        for width in (300, 500, 499, 440):
            page.resize(width, page.height())
            self.spin()
            self.assertEqual(self.box_at(control, page), (PAD, PAD))
            x, _ = self.box_at(end, page)
            self.assertEqual(x + end.box_rect().width(), width - PAD)
            self.assertEqual(b.box_rect().width(), width - 2 * PAD)

    def test_a_page_that_is_filled_before_it_is_shown(self):
        control = toggle()
        page = self.page(form.FormField(None, width=None, control=control), show=False)
        page.layout().activate()
        self.shown(page)
        self.spin()
        self.assertEqual(self.box_at(control, page), (PAD, PAD))

    def test_nothing_goes_on_while_nothing_happens(self):
        control = toggle()
        field = form.FormField(None, width=None, control=control)
        page = self.page(field)
        requests = Requests(page)
        for w in (page, field):
            w.installEventFilter(requests)
        self.spin(50)
        self.assertEqual(requests.seen, 0)
        control.setText("Use another API")          # control: a change is counted
        self.spin(50)
        self.assertGreater(requests.seen, 0)
        self.assertLess(requests.seen, 10)
        self.assertEqual(self.box_at(control, page), (PAD, PAD))


class ScanTest(Base):
    # classes that set margins and are no control of a field: windows, panels, and the parts of
    # another component
    ELSEWHERE = {"Toast", "ToastGroup", "Popup", "Nag", "_Box", "_Panel", "_Results", "Card",
                 "Cards", "Shape", "Reveal", "Statistic", "List", "Icon", "GlyphBox", "Steps",
                 "Segment", "Progress", "Label"}

    def classes_with_margins(self) -> set[str]:
        """The classes of the package that give ``margins`` a value."""
        found = set()
        for path in pathlib.Path(fomantic_qt.__file__).parent.rglob("*.py"):
            for c in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(c, ast.ClassDef):
                    for n in ast.walk(c):
                        targets = n.targets if isinstance(n, ast.Assign) else ()
                        if any(isinstance(t, ast.Attribute) and t.attr == "margins"
                               for tt in targets
                               for t in (tt.elts if isinstance(tt, ast.Tuple) else (tt,))):
                            found.add(c.name)
        return found

    def test_each_component_with_margins_is_known(self):
        """A new component with a margin: decide whether it is ink that may hang over the box
        (``_margins_are_ink``, and ``INK`` here), or more than that."""
        found = self.classes_with_margins()
        self.assertIn("Dropdown", found)
        self.assertEqual(found - set(INK) - {"FormField"} - self.ELSEWHERE, set())

    def test_what_is_ink_says_so_and_the_rest_does_not(self):
        for name, make in {**INK, **WHOLE}.items():
            with self.subTest(name):
                w = make()
                w.setParent(self.track(QWidget()))
                margins = w.margins() if callable(w.margins) else w.margins
                self.assertGreater(sum(margins), 0)
                self.assertEqual(_box.ink_margins(w),
                                 tuple(margins) if name in INK else (0, 0, 0, 0))
        self.assertEqual(_box.ink_margins(self.track(QWidget())), (0, 0, 0, 0))

    def test_a_field_cuts_no_component(self):
        for name, make in {**INK, **WHOLE}.items():
            with self.subTest(name):
                control = make()
                page = self.page(form.FormField("Name", width=None, control=control))
                self.assertWhole(control, page)


if __name__ == "__main__":
    unittest.main()
