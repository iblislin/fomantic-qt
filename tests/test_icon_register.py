# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.icon.register()``: an application's own SVG icons (#19).

A registered name is accepted by every component that takes an icon name, with the weight rule
of the built-in icons and tinted with the component's colour. The tests register Phosphor's own
files under a new name, so a registered icon must paint exactly the pixels of the built-in one,
and a few small hand-made SVGs for what Phosphor's cannot show (a different thin weight, no thin
weight at all). Every test undoes its registrations.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QRegion
from PySide6.QtWidgets import QLineEdit, QWidget

from fomantic_qt import icon, message
from fomantic_qt.breadcrumb import Breadcrumb, Divider, Section
from fomantic_qt.button import Button
from fomantic_qt.feed import EventSpec, Feed
from fomantic_qt.header import Header
from fomantic_qt.input import Input
from fomantic_qt.list import ItemSpec as ListItem
from fomantic_qt.list import List
from fomantic_qt.menu import ItemSpec as MenuItem
from fomantic_qt.menu import Menu
from fomantic_qt.message import Message
from fomantic_qt.statistic import Statistic, Value
from fomantic_qt.step import StepSpec, Steps
from tests.qt_cleanup import QtCleanup

REPO = Path(__file__).resolve().parent.parent

FILLED = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
          '<rect x="32" y="32" width="192" height="192" fill="currentColor"/></svg>')
HOLLOW = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
          '<rect x="32" y="32" width="192" height="192" fill="none" stroke="currentColor" '
          'stroke-width="16"/></svg>')
RED = QColor(255, 0, 0)


class RegisterCase(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        cls.app = qt_driver.app()

    def setUp(self):
        self.assertEqual(icon.registered(), (), "an earlier test left an icon registered")
        self.builtin = dict(icon.PHOSPHOR)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        for name in icon.registered():
            icon._forget(name)
        self.assertEqual(icon.PHOSPHOR, self.builtin, "the built-in table was changed")
        super().tearDown()

    def svg(self, name: str, body: str = FILLED) -> Path:
        path = self.dir / name
        path.write_text(body)
        return path

    def register(self, name: str, regular, thin=None) -> None:
        icon.register(name, regular=regular, thin=thin)

    def alias(self, name: str, of: str) -> None:
        """Register ``name`` with the SVG files of the built-in ``of``."""
        icon.register(name, regular=icon.svg_path(of, "regular"), thin=icon.svg_path(of, "thin"))

    def shown(self, widget):
        # an Input's line edit would take focus and draw a caret that blinks: two inputs
        # painted one after the other differ by it, whatever icon they hold
        for edit in widget.findChildren(QLineEdit):
            edit.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return super().shown(widget)

    def picture(self, w: QWidget, ground=0) -> QImage:
        # (a Feed has a `size` attribute of its own: use width() and height())
        img = QImage(w.width(), w.height(), QImage.Format.Format_ARGB32)
        img.fill(ground)
        w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img

    def inked(self, img: QImage, threshold: int = 200):
        return [img.pixelColor(x, y) for x in range(img.width()) for y in range(img.height())
                if img.pixelColor(x, y).alpha() >= threshold]


class TheIssueTest(RegisterCase):
    """Done when: a registered SVG is painted by Button in its three icon forms and tinted with
    the button's colour, and an unknown name still raises."""

    FORMS = {"icon only": ("", dict()),
             "inline": ("Take a photo", dict()),
             "labeled": ("Take a photo", dict(labeled=True)),
             "labeled, right": ("Take a photo", dict(labeled=True, icon_side="right"))}

    @staticmethod
    def lightness(c: QColor) -> int:
        return (c.red() + c.green() + c.blue()) // 3

    def test_button_paints_a_registered_icon_in_its_three_forms_tinted_with_its_colour(self):
        self.register("camera", self.svg("camera.svg"), self.svg("camera-thin.svg", HOLLOW))
        for variant, darker in (("default", True), ("primary", False), ("basic", True)):
            for form, (text, kw) in self.FORMS.items():
                with self.subTest(variant=variant, form=form):
                    b = Button(text, variant, icon="camera", **kw)
                    self.shown(b)
                    self.app.processEvents()
                    rect = b.icon_rect()
                    self.assertIsNotNone(rect)
                    img = self.picture(b, ground=0xFFFFFFFF)  # a `basic` button is clear
                    cx, cy = round(rect.center().x()), round(rect.center().y())
                    glyph = img.pixelColor(cx, cy)            # inside the filled square
                    ground = img.pixelColor(cx - 7, cy)       # the glyph's clear margin
                    self.assertEqual(glyph.alpha(), 255)
                    # tinted with the button's colour: dark on a light button, light on a
                    # dark one, and not the green or red the SVG file might be drawn in
                    if darker:
                        self.assertLess(self.lightness(glyph), self.lightness(ground) - 40)
                    else:
                        self.assertGreater(self.lightness(glyph), self.lightness(ground) + 40)

    def test_each_form_paints_the_pixels_of_the_built_in_glyph_the_files_came_from(self):
        self.alias("magnifier", "search")
        for variant in ("default", "primary", "basic"):
            for form, (text, kw) in self.FORMS.items():
                with self.subTest(variant=variant, form=form):
                    mine = Button(text, variant, icon="magnifier", **kw)
                    ref = Button(text, variant, icon="search", **kw)
                    self.shown(mine)
                    self.shown(ref)
                    self.app.processEvents()
                    self.assertEqual((mine.width(), mine.height()), (ref.width(), ref.height()))
                    self.assertTrue(self.picture(mine) == self.picture(ref))

    def test_the_registered_glyph_is_the_one_in_the_file(self):
        # a filled square, 75 % of the glyph: its centre is inked, its corner of the box is not
        self.register("camera", self.svg("camera.svg"))
        b = Button("", icon="camera")
        self.shown(b)
        self.app.processEvents()
        c = b.icon_rect().center()
        img = self.picture(b)
        cx, cy = round(c.x()), round(c.y())
        self.assertNotEqual(img.pixelColor(cx, cy).rgb(), img.pixelColor(cx - 7, cy - 6).rgb())
        self.assertEqual(img.pixelColor(cx - 7, cy - 6).rgb(), img.pixelColor(cx - 7, cy).rgb())

    def test_an_unknown_name_still_raises(self):
        with self.assertRaises(ValueError):
            Button("x", icon="camera")
        self.register("camera", self.svg("camera.svg"))
        Button("x", icon="camera")
        with self.assertRaises(ValueError):
            Button("x", icon="copy")


class WeightRuleTest(RegisterCase):
    def render_pair(self, name, size, dpr):
        """(the registered glyph, the filled one, the hollow one) at that size."""
        got = icon.render(name, size, RED, dpr)
        return got, self.expect(FILLED, size, dpr), self.expect(HOLLOW, size, dpr)

    def expect(self, body, size, dpr):
        self.register("expect-" + str(abs(hash(body))), self.svg("e.svg", body))
        name = "expect-" + str(abs(hash(body)))
        try:
            return icon.render(name, size, RED, dpr)
        finally:
            icon._forget(name)

    def test_thin_from_24_css_px_else_regular(self):
        self.register("camera", self.svg("r.svg", FILLED), self.svg("t.svg", HOLLOW))
        cases = [(14, 1.0, "regular"), (23, 1.0, "regular"), (24, 1.0, "thin"),
                 (40, 1.0, "thin"), (12, 2.0, "regular"), (14, 2.0, "regular"),
                 (23, 2.0, "regular"), (24, 2.0, "thin"), (8, 3.0, "regular"), (24, 1.25, "thin")]
        for size, dpr, weight in cases:
            with self.subTest(size=size, dpr=dpr):
                got, filled, hollow = self.render_pair("camera", size, dpr)
                self.assertEqual(icon.weight_for(size, dpr), weight)
                want = hollow if weight == "thin" else filled
                self.assertTrue(got == want, f"{size}px @{dpr}x should be the {weight} file")
                self.assertFalse(got == (filled if weight == "thin" else hollow))
                self.assertEqual((got.width(), got.devicePixelRatio()),
                                 (round(size * dpr), dpr))

    def test_regular_when_no_thin_was_given(self):
        self.register("camera", self.svg("r.svg", FILLED))
        for size, dpr in ((14, 1.0), (24, 1.0), (60, 1.0), (12, 2.0), (30, 2.0)):
            with self.subTest(size=size, dpr=dpr):
                got, filled, _ = self.render_pair("camera", size, dpr)
                self.assertTrue(got == filled)

    def test_svg_path_follows_the_same_rule(self):
        r, t = self.svg("r.svg"), self.svg("t.svg", HOLLOW)
        self.register("camera", r, t)
        self.register("copy", r)
        self.assertEqual(icon.svg_path("camera", "regular"), r.resolve())
        self.assertEqual(icon.svg_path("camera", "thin"), t.resolve())
        self.assertEqual(icon.svg_path("copy", "thin"), r.resolve())

    def test_the_glyph_is_tinted_with_the_colour_asked_for(self):
        self.register("camera", self.svg("r.svg", FILLED))
        for colour in (QColor(255, 0, 0), QColor(10, 120, 200), QColor(0, 0, 0, 128)):
            img = icon.render("camera", 28, colour)
            self.assertTrue(self.inked(img, 1))
            c = img.pixelColor(14, 14)                    # inside the filled square
            self.assertEqual(c.alpha(), colour.alpha())
            for got, want in zip((c.red(), c.green(), c.blue()),
                                 (colour.red(), colour.green(), colour.blue())):
                self.assertLessEqual(abs(got - want), 2, colour.name())
        # only the shape of the SVG is used: `currentColor` or a colour of its own, the same mask
        coloured = self.svg("c.svg", FILLED.replace("currentColor", "#00ff00"))
        self.register("coloured", coloured)
        self.assertTrue(icon.render("coloured", 14, RED) == icon.render("camera", 14, RED))


class EveryComponentTest(RegisterCase):
    """Each component that takes an icon name paints a registered icon exactly as the built-in
    icon the registered files were copied from (``search``: advance 1em, as the registered
    default)."""

    def build(self, name):
        """{component: widget} for the icon ``name``; a constructor per use of an icon name."""
        lst = lambda: List([ListItem(icon=name, header="Header", description="Text")],  # noqa: E731
                           width=300)
        return {
            "Icon": lambda: icon.Icon(name),
            "Button, icon only": lambda: Button("", icon=name),
            "Button, inline": lambda: Button("Save", icon=name),
            "Button, labeled": lambda: Button("Save", icon=name, labeled=True),
            "Header": lambda: Header("Title", icon=name, width=300),
            "Header, sub": lambda: Header("Title", icon=name, sub_text="Sub", width=300),
            "Input icon": lambda: Input(icon=name),
            "Input label icon": lambda: Input(label_icon=name),
            "List": lst,
            "Menu": lambda: Menu([MenuItem("Home", icon=name), "Other"], "menu"),
            "Statistic": lambda: Statistic(Value(("22",), icon=name), "Saves"),
            "Steps": lambda: Steps([StepSpec(title="Shipping", icon=name),
                                    StepSpec(title="Billing", icon=name, active=True)]),
            "Feed": lambda: Feed([EventSpec(label=name, date="1 Hour Ago")], width=400),
            "Breadcrumb": lambda: Breadcrumb([Section("Home", link=True), Divider(icon=name),
                                              Section("Store", active=True)]),
        }

    def test_each_paints_a_registered_icon_as_the_built_in_one(self):
        self.alias("camera", "search")
        builtin, mine = self.build("search"), self.build("camera")
        self.assertEqual(sorted(builtin), sorted(mine))
        for component in builtin:
            if component == "Breadcrumb":
                continue           # a divider is a different glyph (right angle); see below
            with self.subTest(component=component):
                a, b = builtin[component](), mine[component]()
                self.shown(a)
                self.shown(b)
                self.app.processEvents()
                self.assertEqual((a.width(), a.height()), (b.width(), b.height()))
                img = self.picture(a)
                self.assertTrue(len(self.inked(img, 1)) > 0, "nothing painted")
                self.assertTrue(img == self.picture(b), "painted differently")

    def test_a_divider_may_be_a_registered_icon_too(self):
        self.alias("camera", "right angle")
        a = Breadcrumb([Section("Home", link=True), Divider(icon="right angle"),
                        Section("Store", active=True)])
        b = Breadcrumb([Section("Home", link=True), Divider(icon="camera"),
                        Section("Store", active=True)])
        self.shown(a)
        self.shown(b)
        self.app.processEvents()
        self.assertEqual(a.size(), b.size())
        self.assertTrue(self.picture(a) == self.picture(b))

    def test_at_2x_a_small_icon_keeps_the_regular_file(self):
        # Button's glyph is 14 px: at 2x it is 28 physical px, and the same file (#101)
        self.register("camera", self.svg("r.svg", FILLED), self.svg("t.svg", HOLLOW))
        at_2x = icon.render("camera", 14, RED, 2.0)
        self.assertEqual(at_2x.width(), 28)
        self.register("only-regular", self.svg("r2.svg", FILLED))
        self.assertTrue(at_2x == icon.render("only-regular", 14, RED, 2.0))

    def test_message_takes_a_registered_icon(self):
        self.alias("camera", "inbox")
        for kind in ("default", "error"):
            with self.subTest(kind=kind):
                mine = Message("Header", "Text", icon="camera", kind=kind, width=300)
                ref = Message("Header", "Text", icon="inbox", kind=kind, width=300)
                self.shown(mine)
                self.shown(ref)
                self.app.processEvents()
                lay = mine.layout()
                # `.ui.icon.message > i.icon` is as wide as the glyph's advance: the registered
                # default (1em of the 3em icon), where the built-in `inbox` is 1.125em
                self.assertEqual(lay.icon.width(), float(int(
                    icon.REGISTERED_ADVANCE_EM * lay.icon_font + 0.5)))
                self.assertEqual(ref.layout().icon.width(), float(int(1.125 * lay.icon_font + 0.5)))
                # the glyph itself: the same pixels as the built-in one, tinted with the type's
                side = round(lay.icon_font)

                def crop(m):
                    c = m.layout().icon.center()
                    # where Message._paint_message draws the glyph
                    return self.picture(m).copy(round(c.x() - side / 2), round(c.y() - side / 2),
                                                side, side)
                glyph = crop(mine)
                self.assertTrue(glyph == crop(ref))
                dark = min(self.inked(glyph, 150), key=lambda c: c.lightness())
                if kind == "error":
                    self.assertGreater(dark.red(), dark.green() + 20)       # #9f3a38, not grey
                self.assertLess(dark.lightness(), 200)

    def test_a_layout_message_is_as_wide_as_its_advance_says(self):
        self.register("camera", self.svg("r.svg"))
        plain = message.content_widths("Header", "Text")
        with_icon = message.content_widths("Header", "Text", icon="camera")
        side = 42.0 + 8.4 / 14 * 42                      # icon box (1em of 3em) + its gap
        for got, want in zip(with_icon, plain):
            self.assertAlmostEqual(got - want, side, places=6)
        self.assertEqual(message.icon_advance_em("camera"), icon.REGISTERED_ADVANCE_EM)
        self.assertEqual(message.icon_advance_em("inbox"), 1.125)
        self.track(Message("Header", "Text", icon="camera", width=None)).sizeHint()


class MetricsTest(RegisterCase):
    """The tables that hold a number per built-in glyph."""

    def test_the_advance_of_a_registered_icon_is_documented_default(self):
        self.register("camera", self.svg("r.svg"))
        self.assertEqual(icon.REGISTERED_ADVANCE_EM, 1.0)
        self.assertEqual(icon.advance_em("camera"), 1.0)
        self.assertEqual(icon.advance_em("search"), icon.ADVANCE_EM["search"])
        with self.assertRaises(KeyError):               # a built-in glyph nobody measured
            icon.advance_em("close")
        self.assertEqual(icon.advance_em("close", 7.0), 7.0)
        with self.assertRaises(KeyError):
            icon.advance_em("nothing-registered")
        self.assertEqual(icon.cell_width("camera", 21.0), icon.cell_width("search", 21.0))
        self.assertNotIn("camera", icon.ADVANCE_EM)     # the built-in tables stay as they were

    def test_layouts_that_need_an_advance_do_not_raise_a_key_error(self):
        self.register("camera", self.svg("r.svg"))
        for build in (lambda: List([ListItem(icon="camera", header="H")], width=300),
                      lambda: Statistic(Value(("1",), icon="camera"), "x"),
                      lambda: Steps([StepSpec(title="a", icon="camera")]),
                      lambda: Header("T", icon="camera", width=300),
                      lambda: Input(label_icon="camera"),
                      lambda: Message(text="x", icon="camera", width=None)):
            w = build()
            self.track(w)
            w.sizeHint()

    def test_the_default_advance_is_that_of_a_one_em_glyph(self):
        # searching is 1.0 em in Font Awesome: the same layout as a registered icon
        self.register("camera", self.svg("r.svg"))
        for ctor in (lambda n: List([ListItem(icon=n, header="H")], width=300),
                     lambda n: Statistic(Value(("1",), icon=n), "x"),
                     lambda n: Steps([StepSpec(title="a", icon=n)]),
                     lambda n: Header("T", icon=n, width=300),
                     lambda n: Input(label_icon=n)):
            a, b = ctor("search"), ctor("camera")
            self.track(a)
            self.track(b)
            self.assertEqual(a.sizeHint(), b.sizeHint())


class RefusalTest(RegisterCase):
    def assertRefused(self, regex, *args, **kw):
        with self.assertRaisesRegex(ValueError, regex):
            icon.register(*args, **kw)
        self.assertEqual(icon.registered(), (), "a refused registration left something behind")

    def test_a_built_in_name(self):
        for name in ("search", "close", "mail", "accordion-arrow", "right angle"):
            with self.subTest(name=name):
                self.assertRefused("built-in", name, regular=self.svg("r.svg"))
        self.assertEqual(icon.PHOSPHOR, self.builtin)
        icon.svg_path("search", "regular")

    def test_an_empty_or_non_string_name(self):
        for name in ("", "   ", None, 3, b"camera", ("camera",), Path("camera")):
            with self.subTest(name=name):
                self.assertRefused("name", name, regular=self.svg("r.svg"))

    def test_a_file_that_does_not_exist(self):
        self.assertRefused("does not exist", "camera", regular=self.dir / "no-such.svg")
        self.assertRefused("does not exist", "camera", regular=str(self.dir / "no-such.svg"))
        self.assertRefused("thin.*does not exist", "camera", regular=self.svg("r.svg"),
                           thin=self.dir / "no-such.svg")
        self.assertRefused("not a file", "camera", regular=self.dir)

    def test_a_file_the_svg_renderer_cannot_load(self):
        junk = self.svg("junk.svg", "this is not an svg")
        self.assertRefused("SVG", "camera", regular=junk)
        self.assertRefused("thin.*SVG", "camera", regular=self.svg("r.svg"), thin=junk)
        empty = self.svg("empty.svg", "")
        self.assertRefused("SVG", "camera", regular=empty)
        png = self.dir / "x.svg"
        png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 32)
        self.assertRefused("SVG", "camera", regular=png)

    def test_a_path_that_is_not_a_path(self):
        for bad in (None, 3, b"x.svg", ["x.svg"]):
            with self.subTest(path=bad):
                self.assertRefused("str or a Path", "camera", regular=bad)
        self.assertRefused("thin", "camera", regular=self.svg("r.svg"), thin=3)

    def test_the_message_says_what_is_wrong(self):
        try:
            icon.register("search", regular=self.svg("r.svg"))
        except ValueError as e:
            self.assertIn("'search'", str(e))
            self.assertIn("built-in", str(e))
        else:
            self.fail("no error")

    def test_the_regular_file_is_required(self):
        with self.assertRaises(TypeError):
            icon.register("camera")                       # type: ignore[call-arg]

    def test_an_unknown_name_says_how_to_register_one(self):
        for build in (lambda: Button("x", icon="camera"), lambda: icon.Icon("camera"),
                      lambda: Header("T", icon="camera"), lambda: Input(icon="camera"),
                      lambda: Input(label_icon="camera"),
                      lambda: List([ListItem(icon="camera", header="H")]),
                      lambda: Menu([MenuItem("a", icon="camera")]),
                      lambda: Message(text="x", icon="camera"),
                      lambda: Statistic(Value(("1",), icon="camera")),
                      lambda: Steps([StepSpec(icon="camera", title="a")]),
                      lambda: EventSpec(label="camera"),
                      lambda: Divider(icon="camera")):
            with self.assertRaisesRegex(ValueError, r"'camera'.*icon\.register"):
                build()

    def test_a_builtin_name_without_a_message_advance_still_raises_there(self):
        with self.assertRaisesRegex(ValueError, "advance"):
            Message(text="x", icon="search")


class RegisteringTwiceTest(RegisterCase):
    def test_the_same_files_again_is_a_no_op(self):
        r, t = self.svg("r.svg"), self.svg("t.svg", HOLLOW)
        self.register("camera", r, t)
        before = icon.render("camera", 14, RED)
        self.register("camera", r, t)
        self.register("camera", str(r), str(t))                       # str or Path
        self.assertEqual(icon.registered(), ("camera",))
        self.assertTrue(icon.render("camera", 14, RED) == before)

    def test_the_same_files_under_another_spelling_are_the_same_files(self):
        r = self.svg("r.svg")
        self.register("camera", r)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.dir)
        self.register("camera", "r.svg")                              # relative
        (self.dir / "sub").mkdir()
        self.register("camera", self.dir / "sub" / ".." / "r.svg")     # a detour
        link = self.dir / "link.svg"
        link.symlink_to(r)
        self.register("camera", link)                                  # a symlink to it
        self.assertEqual(icon.registered(), ("camera",))

    def test_other_files_are_an_error_and_change_nothing(self):
        r, t = self.svg("r.svg"), self.svg("t.svg", HOLLOW)
        self.register("camera", r, t)
        before = icon.render("camera", 14, RED), icon.render("camera", 30, RED)
        for kw in (dict(regular=self.svg("r2.svg", HOLLOW), thin=t),
                   dict(regular=r, thin=self.svg("t2.svg")),
                   dict(regular=r, thin=None),
                   dict(regular=t, thin=r)):
            with self.subTest(kw=kw):
                with self.assertRaisesRegex(ValueError, "already registered"):
                    icon.register("camera", **kw)
        self.assertTrue((icon.render("camera", 14, RED), icon.render("camera", 30, RED)) ==
                        before)
        self.register("copy", r)                                      # no thin, then a thin
        with self.assertRaisesRegex(ValueError, "already registered"):
            icon.register("copy", regular=r, thin=t)

    def test_two_names_may_share_files(self):
        r = self.svg("r.svg")
        self.register("camera", r)
        self.register("copy", r)
        self.assertEqual(icon.registered(), ("camera", "copy"))

    def test_the_names_are_kept_in_registration_order(self):
        r = self.svg("r.svg")
        for n in ("zebra", "alpha", "mid"):
            self.register(n, r)
        self.assertEqual(icon.registered(), ("zebra", "alpha", "mid"))


class RememberingTest(RegisterCase):
    def test_a_relative_path_survives_a_change_of_the_working_directory(self):
        self.svg("r.svg")
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.dir)
        self.register("camera", "r.svg")
        want = icon.render("camera", 14, RED)
        os.chdir(cwd)                                    # somewhere else, without r.svg
        self.assertFalse((Path.cwd() / "r.svg").exists())
        self.assertTrue(icon.render("camera", 14, RED) == want)
        self.assertEqual(icon.svg_path("camera", "regular"), (self.dir / "r.svg").resolve())
        b = Button("x", icon="camera")
        self.shown(b)
        self.assertTrue(len(self.inked(self.picture(b), 1)) > 0)

    def test_the_content_is_remembered_not_the_file(self):
        r = self.svg("r.svg", FILLED)
        self.register("camera", r)
        want = icon.render("camera", 14, RED)
        r.write_text(HOLLOW)                             # changed on disk after registering
        self.assertTrue(icon.render("camera", 14, RED) == want)
        r.unlink()                                       # and gone
        self.assertTrue(icon.render("camera", 14, RED) == want)

    def test_a_name_that_was_forgotten_is_free_again_and_nothing_is_cached_under_it(self):
        self.register("camera", self.svg("r.svg", FILLED))
        first = icon.render("camera", 14, RED)
        icon._forget("camera")
        with self.assertRaises(KeyError):
            icon.render("camera", 14, RED)
        self.register("camera", self.svg("r2.svg", HOLLOW))
        self.assertFalse(icon.render("camera", 14, RED) == first)
        b = Button("x", icon="camera")
        self.shown(b)
        self.assertTrue(len(self.inked(self.picture(b), 1)) > 0)


class NothingIsRegisteredByDefaultTest(RegisterCase):
    def test_importing_every_module_registers_nothing(self):
        code = (
            "import importlib, pkgutil, fomantic_qt\n"
            "for m in pkgutil.iter_modules(fomantic_qt.__path__):\n"
            "    importlib.import_module('fomantic_qt.' + m.name)\n"
            "from fomantic_qt import icon\n"
            "print('registered:', icon.registered(), len(icon.PHOSPHOR))\n")
        out = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True,
                             text=True, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
                             timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(f"registered: () {len(icon.PHOSPHOR)}", out.stdout)

    def test_the_package_ships_no_application_icon(self):
        self.assertEqual(icon.registered(), ())
        self.assertEqual(sorted(icon.PHOSPHOR), sorted(self.builtin))


if __name__ == "__main__":
    unittest.main()
