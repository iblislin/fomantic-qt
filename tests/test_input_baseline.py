# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The typed text and the placeholder of every editor are on the baseline of the main font (#96).

The fallback face of these tests (``cjk_faces.TALL``) has a larger ascent than the Latin one, as a real CJK
font has, and draws its characters as Latin capitals. So `新增文件` has the same ink as `HEAR`: on the same
baseline both have the same first and last row of ink.

The ink is measured in device pixels at the scales 1, 1.5 and 2."""

from __future__ import annotations

import itertools
import unittest
from unittest import mock

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QFont, QImage, QInputMethodEvent, QPalette
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QVBoxLayout, QWidget

from fomantic_qt import config
from fomantic_qt._editor import GROUPS, LineEditor, neutralise
from fomantic_qt.button import Button
from fomantic_qt.calendar import CalendarField
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.form import FormField
from fomantic_qt.input import Input
from fomantic_qt.number_input import NumberInput
from fomantic_qt.search import Search
from tests import cjk_faces
from tests.cjk_faces import TALL, in_browser, in_family
from tests.qt_cleanup import QtCleanup

SCALES = (1.0, 1.5, 2.0)
EMS = (14.0, 17.0, 20.0)
LATIN, CJK = "HEAR", "新增文件"
TEXTS = {"latin": LATIN, "cjk": CJK, "cjk last": "HEA件", "cjk first": "新EAR", "cjk in the middle": "H增文R"}
# Qt rounds the ascent of a line to a whole px (QWidgetLineControl::redoTextLayout) and paints the line with
# the ascent that is not rounded. The baseline of a line with a fallback glyph is thus off by the difference
# of two roundings. With these faces it is less than half a px: 1 device pixel at the scale 2.
ROUNDING = 1
GREY = "#445566"

EDITORS = {
    "input": Input,
    "error": lambda: Input(error=True),
    "icon": lambda: Input(icon="search"),
    "left icon": lambda: Input(icon="search", icon_side="left"),
    "label": lambda: Input(label="A"),
    "right label": lambda: Input(label="A", label_side="right"),
    "two labels": lambda: Input(label="A", right_label="B"),
    "action": lambda: Input(action=Button("Go")),
    "left action": lambda: Input(action=Button("Go"), action_side="left"),
    "fluid": lambda: Input(fluid=True),
    "number": lambda: NumberInput(0, 100, 1),
    "calendar": CalendarField,
    "search": lambda: Search([]),
    "form field": lambda: FormField("A"),
    "input in a field": lambda: FormField("A", control=Input()),
    "dropdown": lambda: Dropdown(["a", "b"], search=True),
}
NO_PLACEHOLDER = {"dropdown"}       # (its box paints it)
NO_LETTERS = {"number"}             # (a spin box takes digits; see the test of its suffix)


def setUpModule():
    cjk_faces.load()


def picture(page: QWidget, scale: float) -> QImage:
    img = QImage(page.size() * scale, QImage.Format.Format_RGB32)
    img.setDevicePixelRatio(scale)
    img.fill(0xffffffff)
    page.render(img)
    return img


def ink(img: QImage, edit: QWidget, page: QWidget, columns: bool = False) -> tuple[int, int]:
    """The first and last row (or column) of the ink in ``edit``, in device pixels from its top (left)."""
    scale = img.devicePixelRatio()
    at = edit.mapTo(page, edit.rect().topLeft())
    x0, y0 = round(at.x() * scale), round(at.y() * scale)
    xs, ys = range(round(edit.width() * scale)), range(round(edit.height() * scale))
    grey = [[img.pixelColor(x0 + x, y0 + y).lightness() for x in xs] for y in ys]
    dark = [min(line) for line in (zip(*grey, strict=True) if columns else grey)]
    level = (max(dark) + min(dark)) / 2
    assert max(dark) - min(dark) > 20, "no ink"
    hit = [i for i, value in enumerate(dark) if value < level]
    return hit[0], hit[-1]


class Base(QtCleanup):
    def setUp(self):
        super().setUp()
        family = in_family(TALL)
        family.start()
        self.addCleanup(family.stop)

    def page(self, *widgets) -> QWidget:
        """The widgets on a white page; a button has the focus, so no editor has a cursor."""
        page = self.track(QWidget())
        page.setStyleSheet("background: white")
        column = QVBoxLayout(page)
        page.button = QPushButton("OK")
        for widget in (page.button, *widgets):
            placed = widget.parentWidget() if isinstance(widget, QLineEdit) else widget
            if not placed.sizeHint().isValid():         # (`CalendarField` has its size, and no hint)
                placed.setFixedSize(placed.size())
            column.addWidget(placed)
        page.show()
        page.button.setFocus()
        QApplication.processEvents()
        return page

    def line(self, text: str = "", placeholder: str = "", cls=LineEditor, px: int = 14,
             height: int = 0) -> QLineEdit:
        """A bare editor as the components make it. ``cls`` ``QLineEdit``: one that Qt paints whole."""
        place = self.track(QWidget())   # (no layout for the editor: the components have none either)
        place.setFixedSize(160, height or round(px * 17 / 14) + 2)
        edit = cls(place)
        edit.setGeometry(place.rect())
        edit.setFrame(False)
        f = QFont()
        f.setFamilies([cjk_faces.latin(TALL), TALL])
        f.setPixelSize(px)
        edit.setFont(f)
        neutralise(edit, QColor("black"), QColor("black"))
        if cls is QLineEdit:
            edit.setStyleSheet(edit.styleSheet().replace("text-color: transparent", f"text-color: {GREY}"))
        else:
            pal = edit.palette()
            for group in GROUPS:
                pal.setColor(group, QPalette.ColorRole.PlaceholderText, QColor(GREY))
            edit.setPalette(pal)
        edit.setText(text)
        edit.setPlaceholderText(placeholder)
        return edit


class EditorTest(Base):
    def rows(self, make, text: str, kind: str) -> list[tuple[int, int]]:
        """The ink rows at each scale."""
        widget = make()
        edit = widget if isinstance(widget, QLineEdit) else widget.findChild(QLineEdit)
        (edit.setText if kind == "typed" else edit.setPlaceholderText)(text)
        page = self.page(widget)
        return [ink(picture(page, scale), edit, page) for scale in SCALES]

    def assertNear(self, got, want, tolerance, message) -> None:  # noqa: N802
        off = max(abs(a - b) for a, b in zip(itertools.chain(*got), itertools.chain(*want), strict=True))
        self.assertLessEqual(off, tolerance, f"{message}: {got}, the main font {want}")

    def check(self, em: float, names) -> None:
        with mock.patch.object(config, "_em_px", em):
            for name in names:
                make = EDITORS[name]
                main = self.rows(make, "88" if name in NO_LETTERS else LATIN, "typed")
                for what, text in TEXTS.items():
                    if name not in NO_PLACEHOLDER:
                        with self.subTest(name, em=em, placeholder=what):
                            self.assertNear(self.rows(make, text, "placeholder"), main,
                                            name in NO_LETTERS, "placeholder")
                    if name not in NO_LETTERS:
                        with self.subTest(name, em=em, typed=what):
                            self.assertNear(self.rows(make, text, "typed"), main,
                                            0 if what == "latin" else ROUNDING, "typed")

    def test_every_editor_has_one_baseline(self):
        self.check(14.0, EDITORS)

    def test_with_another_root_em(self):
        for em in EMS[1:]:
            self.check(em, ("input", "action", "search", "form field", "dropdown"))

    def test_a_suffix_of_a_number(self):
        def make(suffix):
            def build():
                made = NumberInput(0, 100, 1, value=88)
                made.field.setSuffix(suffix)
                return made
            return build
        want = self.rows(make("H"), "88H", "typed")
        self.assertNear(self.rows(make("新"), "88新", "typed"), want, ROUNDING, "suffix")


class LineTest(Base):
    """What an editor does with its line is what a ``QLineEdit`` does, when all glyphs are the main font's."""

    def same(self, change=lambda edit: None, **kw) -> None:
        for scale in SCALES:
            shown = []
            for cls in (QLineEdit, LineEditor):
                edit = self.line(cls=cls, **kw)
                page = self.page(edit)
                change(edit)
                QApplication.processEvents()
                shown.append(picture(page, scale))
            with self.subTest(scale=scale, **kw):
                self.assertEqual(*shown)

    def test_latin_text_and_placeholder_did_not_move(self):
        for px, height in ((14, 0), (17, 0), (14, 17), (14, 40), (14, 41), (30, 30)):
            for text in (LATIN, "Search a name"):
                self.same(text=text, px=px, height=height)
                self.same(placeholder=text, px=px, height=height)

    def test_a_long_placeholder_is_cut_at_the_same_place(self):
        self.same(placeholder="a long placeholder that has no room in it")

    def test_the_alignment_of_the_application(self):
        for side in ("AlignRight", "AlignHCenter", "AlignCenter", "AlignLeft"):
            def change(edit, side=side):
                edit.setAlignment(getattr(Qt.AlignmentFlag, side))
            self.same(change, placeholder=LATIN)
            self.same(change, text=LATIN)

    def test_a_centred_placeholder_goes_with_the_focus(self):
        edit = self.line(placeholder=LATIN)
        self.page(edit)
        edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.assertTrue(edit._shows_placeholder())
        edit.setFocus()
        self.assertFalse(edit._shows_placeholder())

    def test_the_margins_of_the_application(self):
        self.same(lambda edit: edit.setTextMargins(20, 3, 30, 0), placeholder="a long placeholder text")
        self.same(lambda edit: edit.setTextMargins(20, 3, 30, 0), text=LATIN)
        self.same(lambda edit: edit.setTextMargins(0, 0, 0, 8), placeholder="a clipped jpg")

    def test_a_right_to_left_placeholder(self):
        self.same(placeholder="\u05d0\u05d1\u05d2")
        self.same(placeholder="1 \u05d0\u05d1")

    def test_a_right_to_left_layout(self):
        self.same(lambda edit: edit.setLayoutDirection(Qt.LayoutDirection.RightToLeft), text=LATIN)

    def test_no_echo_and_a_disabled_editor(self):
        self.same(lambda edit: edit.setEchoMode(QLineEdit.EchoMode.NoEcho), text=CJK, placeholder=LATIN)
        self.same(lambda edit: edit.setEnabled(False), placeholder=LATIN)

    def test_a_selection(self):
        self.same(lambda edit: edit.selectAll(), text=LATIN)

    def test_the_cursor(self):
        def change(edit):
            QApplication.setCursorFlashTime(0)
            edit.setFocus()
        self.addCleanup(QApplication.setCursorFlashTime, QApplication.cursorFlashTime())
        self.same(change, text=LATIN)
        self.same(change, placeholder=LATIN)


class CjkLineTest(Base):
    def rows(self, edit, scale: float = 2.0) -> tuple[int, int]:
        return ink(picture(edit.window(), scale), edit, edit.window())

    def cursor(self, edit):
        return edit.inputMethodQuery(Qt.InputMethodQuery.ImCursorRectangle)

    def test_the_cursor_is_around_the_text(self):
        edits = [self.line(text) for text in TEXTS.values()] \
            + [self.line(placeholder=text) for text in TEXTS.values()]
        self.page(*edits)
        for edit in edits:
            top, bottom = self.rows(edit)
            cursor = self.cursor(edit)
            with self.subTest(edit.text() or edit.placeholderText()):
                self.assertLessEqual(cursor.top(), top / 2)
                self.assertGreaterEqual(cursor.top() + cursor.height(), bottom / 2)
        self.assertEqual({self.cursor(e).top() for e in edits[len(TEXTS):]}, {self.cursor(edits[0]).top()})

    def test_the_text_of_an_input_method(self):
        """It is on the baseline too, and the placeholder is away while it is there."""
        typed, edit = self.line("新增"), self.line(placeholder="HEARHEAR")
        page = self.page(typed, edit)
        want = self.rows(typed), ink(picture(page, 2.0), typed, page, columns=True)
        for where in (0, 1, 2):         # the cursor in the text of the input method
            cursor = QInputMethodEvent.Attribute(QInputMethodEvent.AttributeType.Cursor, where, 0)
            QApplication.sendEvent(edit, QInputMethodEvent("新增", [cursor]))
            self.assertEqual((self.rows(edit), ink(picture(page, 2.0), edit, page, columns=True)), want)
        QApplication.sendEvent(edit, QInputMethodEvent("", []))
        self.assertTrue(edit._shows_placeholder())
        done = QInputMethodEvent("", [])
        done.setCommitString("新增")
        QApplication.sendEvent(edit, done)
        self.assertEqual(self.rows(edit), want[0])

    def test_password_dots(self):
        edits = [self.line(LATIN), self.line(CJK)]
        page = self.page(*edits)
        for edit in edits:
            edit.setEchoMode(QLineEdit.EchoMode.Password)
        QApplication.processEvents()
        img = picture(page, 2.0)
        latin, cjk = (img.copy(at.x() * 2, at.y() * 2, 320, 38)
                      for at in (edit.mapTo(page, edit.rect().topLeft()) for edit in edits))
        self.assertEqual(latin, cjk)

    def test_a_text_that_scrolls(self):
        short, long = self.line(CJK), self.line(CJK * 12)
        self.page(short, long)
        self.assertGreater(long.cursorPosition(), 40)
        self.assertEqual(self.rows(long), self.rows(short))
        long.home(False)
        self.assertEqual(self.rows(long), self.rows(short))

    def test_a_selection_is_behind_all_of_the_ink(self):
        edit = self.line(CJK)
        page = self.page(edit)
        top, bottom = self.rows(edit, 1.0)
        edit.selectAll()
        img = picture(page, 1.0)
        at = edit.mapTo(page, edit.rect().topLeft())
        beside = [img.pixelColor(at.x() + 3 + 14, at.y() + y) for y in (top, bottom)]
        self.assertNotIn(QColor("white"), beside)

    def test_a_new_font_and_a_new_height(self):
        for px, height in ((22, 29), (22, 60), (11, 16)):
            edits = [self.line(LATIN), self.line(CJK), self.line(placeholder=CJK)]
            self.page(*edits)
            for edit in edits:
                f = QFont(edit.font())
                f.setPixelSize(px)
                edit.setFont(f)
                neutralise(edit, QColor("black"), QColor("black"))
                edit.parentWidget().setFixedHeight(height)
                edit.resize(160, height)
            QApplication.processEvents()
            main, typed, hint = map(self.rows, edits)
            with self.subTest(px=px, height=height):
                self.assertEqual(hint, main)
                self.assertLessEqual(max(abs(a - b) for a, b in zip(typed, main, strict=True)), ROUNDING)

    def test_an_alignment_that_a_spin_box_sets(self):
        made = [NumberInput(0, 100, 1, value=88) for _ in range(2)]
        for number, suffix in zip(made, "H新", strict=True):
            number.field.setSuffix(suffix)
            number.field.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.page(*made)
        lines = [number.field.lineEdit() for number in made]
        self.assertTrue(lines[0].alignment() & Qt.AlignmentFlag.AlignRight)
        latin, cjk = map(self.rows, lines)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(latin, cjk, strict=True)), ROUNDING)


class Paints(QObject):
    seen = 0

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        self.seen += event.type() == QEvent.Type.Paint
        return False


class PlaceholderColourTest(Base):
    ROLE = QPalette.ColorRole.PlaceholderText

    def test_qt_has_it_clear_and_the_editor_has_the_real_one(self):
        """Also after a new stylesheet of the application, which polishes the editor again."""
        app = QApplication.instance()
        self.addCleanup(app.setStyleSheet, "")
        inputs = [Input(placeholder=CJK), Search([], placeholder=CJK), FormField("A")]
        edits = [widget.findChild(QLineEdit) for widget in inputs]
        colours = [edit.palette().color(self.ROLE) for edit in edits]
        self.assertTrue(all(colour.alpha() for colour in colours))
        page = self.page(*inputs)
        for sheet in ("", "QLineEdit { color: red; placeholder-text-color: red; }"):
            app.setStyleSheet(sheet)
            QApplication.processEvents()
            for focused in (page.button, edits[0], page.button):
                focused.setFocus()
                QApplication.processEvents()
                for edit in edits:
                    self.assertEqual(QLineEdit.palette(edit).color(self.ROLE).alpha(), 0)
            self.assertEqual([edit.palette().color(self.ROLE) for edit in edits], colours)

    def test_a_new_colour_alone_is_painted(self):
        edit = self.line(placeholder=CJK)
        page = self.page(edit)
        paints = Paints()
        edit.installEventFilter(paints)
        for colour in ("#ff0000", "#00ff00"):
            pal = edit.palette()
            for group in GROUPS:
                pal.setColor(group, self.ROLE, QColor(colour))
            before = paints.seen
            edit.setPalette(pal)
            QApplication.processEvents()
            self.assertEqual(paints.seen, before + 1)
            img = picture(page, 1.0)
            at = edit.mapTo(page, edit.rect().topLeft())
            box = itertools.product(range(at.x(), at.x() + 60), range(at.y(), at.y() + edit.height()))
            strongest = max((img.pixelColor(x, y) for x, y in box), key=lambda c: c.hslSaturation() * (
                255 - c.lightness()))
            self.assertAlmostEqual(strongest.hueF(), QColor(colour).hueF(), places=2)

    def test_a_paint_asks_for_no_other_paint(self):
        for height in (0, 17, 40):      # (the line is not where Qt's own margin puts it)
            edit = self.line(placeholder=CJK, height=height)
            self.page(edit)
            for _ in range(3):
                QApplication.processEvents()
            paints = Paints()
            edit.installEventFilter(paints)
            edit.update()
            for _ in range(3):
                QApplication.processEvents()
            self.assertEqual(paints.seen, 1, height)


class LayoutTest(Base):
    def test_an_input_at_the_sizes_of_fomantic_asks_for_no_layout(self):
        """A margin of the editor would ask for one, from its first paint."""
        for name, make in EDITORS.items():
            widget = make()
            self.page(widget)
            for edit in widget.findChildren(LineEditor):
                with self.subTest(name):
                    self.assertEqual(edit.contentsMargins().top(), 0)


class BrowserTest(Base):
    """The original: `input.css` in the reference browser with the same fonts."""

    def test_the_browser_has_one_baseline_and_qt_has_the_same(self):
        from harness import paths
        links = "".join(f'<link rel="stylesheet" href="{(paths.FOMANTIC / "dist/components" / name).as_uri()}">'
                        for name in ("reset.css", "input.css"))
        cells = [(kind, text) for text in TEXTS.values() for kind in ("value", "placeholder")]
        body = links + "".join(
            f'<div class="ui input" style="position: absolute; left: 10px; top: {10 + 60 * i}px">'
            f'<input id="i{i}" type="text" {kind}="{text}"></div>' for i, (kind, text) in enumerate(cells))
        style = (f"html, body {{ font-size: 14px; }} .ui.input > input {{ "
                 f"font-family: '{cjk_faces.latin(TALL)}', '{TALL}' !important; }}")
        made = [Input(placeholder=text if kind == "placeholder" else None) for kind, text in cells]
        for widget, (kind, text) in zip(made, cells, strict=True):
            widget.field.setText(text if kind == "value" else "")
        page = self.page(*made)
        for scale in SCALES:
            image = in_browser(body, style, scale=scale)["image"]
            there = []
            for i in range(len(cells)):
                x, y, h = round(24 * scale), round((10 + 60 * i) * scale), round(38 * scale)
                crop = image.crop((x, y + round(3 * scale), x + round(80 * scale), y + h - round(3 * scale)))
                w = crop.width
                data = crop.tobytes()
                dark = [min(data[row * w:(row + 1) * w]) for row in range(crop.height)]
                level = (max(dark) + min(dark)) / 2
                hit = [row for row, value in enumerate(dark) if value < level]
                there.append((hit[0] + round(3 * scale), hit[-1] + round(3 * scale)))
            here = []
            for widget in made:
                top = round(widget.field.y() * scale)
                here.append(tuple(top + row for row in ink(picture(page, scale), widget.field, page)))
            with self.subTest("the browser", scale=scale):
                self.assertEqual(len(set(there)), 1, there)
            with self.subTest("qt", scale=scale):
                off = max(abs(a - b) for a, b in zip(itertools.chain(*here), itertools.chain(*there),
                                                     strict=True))
                self.assertLessEqual(off, scale)        # the geometry's 1 px (docs/harness.md, tier 2)


if __name__ == "__main__":
    unittest.main()
