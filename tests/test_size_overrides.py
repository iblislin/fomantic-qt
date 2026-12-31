# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""No size override raises with odd but legal input.

Qt calls ``sizeHint``, ``minimumSizeHint``, ``heightForWidth`` and ``hasHeightForWidth`` in the middle
of a layout pass, and an exception there can crash PySide (#60). So each class of the library that
has one is asked here with odd texts, widths, fonts and sizes. ``test_each_override_is_asked`` fails
for a new class until it is in ``MAKERS``."""

import importlib
import inspect
import pkgutil
import unittest

from PySide6.QtGui import QFont, QImage
from PySide6.QtWidgets import QLabel, QWidget

import fomantic_qt
from fomantic_qt import (_inline_glyph, accordion, breadcrumb, button, button_group, calendar, card,
                         checkbox, comment, container, dimmer, divider, dropdown, emoji, feed, flag,
                         form, form_ui, grid, header, icon, image, input as input_, item, label, link,
                         list as list_, loader, menu, message, nag, number_input, placeholder,
                         progress, rail, rating, reveal, search, segment, shape, slider, statistic,
                         step, tab, table, text, toast)
from fomantic_qt.contrib import centered_progress, download, file_path, striped_progress
from harness import qt_driver

SIZE_NAMES = ("sizeHint", "minimumSizeHint", "hasHeightForWidth", "heightForWidth")
TEXTS = {"empty": "", "space": " ", "newlines": "\n\n", "one word": "word", "long word": "W" * 400,
         "cjk": "\u4e2d\u6587\uff0c\u3002" * 20, "emoji": "\U0001f469\u200d\U0001f467",
         "right to left": "\u202e\u05d0\u05d1", "zero width": "\u200b", "nul": "a\x00b",
         "lone surrogate": "\ud800", "combining": "e" + "\u0301" * 30}
WIDTHS = (None, 0, 1, 300)
ASKED = (-1, 0, 1, 300, 2 ** 24 - 1, 2 ** 31 - 1)

# component -> (text, width) -> a widget. A maker that takes no width is asked once for each text.
MAKERS = {
    "accordion": lambda t, w: accordion.Accordion([(t, t, t)], "styled", width=w),
    "breadcrumb": lambda t, w: breadcrumb.Breadcrumb([breadcrumb.Section(t), breadcrumb.Divider()]),
    "breadcrumb, empty": lambda t, w: breadcrumb.Breadcrumb([]),
    "button": lambda t, w: button.Button(t),
    "button, icon": lambda t, w: button.Button(t, icon="heart", labeled=bool(t), circular=not t),
    "labeled button": lambda t, w: button.LabeledButton(t, t),
    "button group": lambda t, w: button_group.ButtonGroup([t, t]),
    "calendar": lambda t, w: calendar.Calendar(),
    "cards": lambda t, w: card.Cards([card.CardSpec(header=t)]),
    "cards, empty": lambda t, w: card.Cards([]),
    "centred progress": lambda t, w: centered_progress.CenteredProgress(100, t, width=w),
    "checkbox": lambda t, w: checkbox.Checkbox(t),
    "comments": lambda t, w: comment.Comments([comment.CommentSpec(t, (t,), t, (t,))]),
    "comments, empty": lambda t, w: comment.Comments([]),
    "container": lambda t, w: container.Container(t),
    "container, justified": lambda t, w: container.Container(t, align="justified"),
    "dimmable segment": lambda t, w: dimmer.DimmableSegment(t, t),
    "divider": lambda t, w: divider.Divider(t),
    "divider, horizontal": lambda t, w: divider.Divider(t, "horizontal"),
    "download row": lambda t, w: download.DownloadRow({"waiting": t}),
    "download line": lambda t, w: held(download.DownloadRow({"waiting": t}))._line,
    "dropdown": lambda t, w: dropdown.Dropdown([t, "b"], t, label=t or None, search=True),
    "emoji": lambda t, w: emoji.Emoji(),
    "feed": lambda t, w: feed.Feed([feed.EventSpec(date=t, extra_text=t, like=t)]),
    "feed, empty": lambda t, w: feed.Feed([]),
    "file path": lambda t, w: file_path.FilePathField(value=t, label=t, width=w, empty=t,
                                                      validate=lambda path: path),
    "file path, line": lambda t, w: held(file_path.FilePathField(default_text=lambda: t))._line,
    "flag": lambda t, w: flag.Flag(),
    "form": lambda t, w: form_ui.Form([form_ui.Field("a", t)]),
    "form field": lambda t, w: form.FormField(t, True, True, t, width=w),
    "form field, no label": lambda t, w: form.FormField(None, width=w),
    "form field, control": lambda t, w: form.FormField(t, width=w, control=QLabel(t)),
    "form field, empty control": lambda t, w: form.FormField(t, width=w, control=QWidget()),
    "grid": lambda t, w: grid.Grid((grid.Column((t, t)), grid.Row((grid.Column(()),)))),
    "grid, empty": lambda t, w: grid.Grid(()),
    "header": lambda t, w: header.Header(t, icon="search", sub_text=t, width=w),
    "icon header": lambda t, w: header.IconHeader(t, "search", t, width=w),
    "icon": lambda t, w: icon.Icon(),
    "image": lambda t, w: image.Image(picture(), "ui image"),
    "inline form field": lambda t, w: form_ui.InlineFormField(t, width=w),
    "input": lambda t, w: input_.Input(label=t or None, right_label=t, placeholder=t),
    "input action": lambda t, w: input_.Input(action=(button.Button(t), button.Button(t)), error=True),
    "items": lambda t, w: item.Items([item.ItemSpec(t, None, False, (t,), (t,), (t,))]),
    "label": lambda t, w: label.Label(t, pointing="left", delete=True),
    "link": lambda t, w: link.Link(t, width=w),
    "link text": lambda t, w: link.LinkText([t, link.TextLink(t), t], width=w),
    "list": lambda t, w: list_.List([t, t], width=w),
    "loader": lambda t, w: loader.Loader(held(QWidget()), t),
    "menu": lambda t, w: menu.Menu([t, t]),
    "message": lambda t, w: message.Message(t, t, (t,), icon="inbox", closable=True, width=w),
    "message, empty": lambda t, w: message.Message(width=w),
    "message, content": lambda t, w: message.Message(t, content=QLabel(t), width=w),
    "nag": lambda t, w: nag.Nag(t),
    "number input": lambda t, w: number_input.NumberInput(-1e15, 1e15, 1e-6, decimals=6),
    "placeholder": lambda t, w: placeholder.Placeholder([placeholder.line()]),
    "placeholder, empty": lambda t, w: placeholder.Placeholder([]),
    "progress": lambda t, w: progress.Progress(40, t, width=w),
    "progress, waiting": lambda t, w: progress.Progress(0, t, width=w, indeterminate=True, text=t),
    "rail": lambda t, w: rail.RailScene([], t),
    "rating": lambda t, w: rating.Rating(5, 2.5),
    "rating, none": lambda t, w: rating.Rating(0),
    "reveal": lambda t, w: reveal.Reveal(picture(), picture()),
    "search": lambda t, w: search.Search([], placeholder=t),
    "segment": lambda t, w: segment.Segment(t, width=w),
    "segment, placeholder": lambda t, w: placeholder_segment(t, w),
    "shape": lambda t, w: shape.Shape([t, t]),
    "slider": lambda t, w: slider.Slider(0, 2, 5, 1, labels=(t, t, t), ticked=True, width=w),
    "statistic": lambda t, w: statistic.Statistic(t, t),
    "steps": lambda t, w: step.Steps([step.StepSpec(t)]),
    "striped progress": lambda t, w: striped_progress.StripedProgress(
        -5, t, width=w, size="tiny", indeterminate=True, text=t),
    "tab": lambda t, w: tab.Tab([(t, t)]),
    "table": lambda t, w: table.Table((t, t), ((t,), ()), width=w),
    "table, no rows": lambda t, w: table.Table((t,), (), width=w),
    "text": lambda t, w: text.Text(t),
    "toast": lambda t, w: toast.Toast(0, 0),
}
# Classes with an override that no application makes by itself.
INNER = {_inline_glyph.GlyphBox: "emoji"}


HELD: list[QWidget] = []        # the parents of the widgets above: Python must refer to them


def held(w):
    HELD.append(w)
    return w


def picture():
    return QImage(9, 9, QImage.Format.Format_ARGB32)


def placeholder_segment(t, w):
    s = segment.Segment(width=w, placeholder=True)
    s.set_header(t, icon="search", sub_text=t)
    s.add_content(QLabel(t))
    return s


def with_font(**kw):
    def change(w):
        f = QFont(w.font())
        if "px" in kw:
            f.setPixelSize(kw["px"])
        else:
            f.setPointSizeF(kw["pt"])
        w.setFont(f)
    return change


CHANGES = {"new": lambda w: None, "0 x 0": lambda w: w.resize(0, 0), "wide": lambda w: w.resize(9999, 5),
           "font of 1 px": with_font(px=1), "font of 7.3 pt": with_font(pt=7.3),
           "font of 300 px": with_font(px=300), "disabled": lambda w: w.setEnabled(False)}
# (component, setter, arguments for an odd text): a widget that changes after it was made.
SETTERS = (("message", "set_text"), ("message", "set_header"), ("icon header", "set_text"),
           ("icon header", "set_sub_text"), ("label", "set_text"), ("labeled button", "set_text"),
           ("labeled button", "set_label"), ("loader", "set_text"), ("dropdown", "set_label"),
           ("input", "set_label"), ("input", "set_right_label"), ("input", "set_placeholder"),
           ("progress, waiting", "set_text"), ("link", "set_text"))
MORE_SETTERS = (("message", lambda w, t: w.set_items(())), ("message", lambda w, t: w.set_items((t,))),
                ("link text", lambda w, t: w.set_parts((t, link.TextLink(t)))),
                ("table", lambda w, t: w.set_rows(())), ("table", lambda w, t: w.set_rows(((t, t), ()))),
                ("table", lambda w, t: w.set_column_width(0, 0.0)),
                ("form field", lambda w, t: w.set_error(True, t)),
                ("dropdown", lambda w, t: w.set_items([t])),
                ("segment, placeholder", lambda w, t: w.clear()))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def setUp(self):
        self.addCleanup(HELD.clear)

    def ask(self, w, *about) -> None:
        for name in SIZE_NAMES:
            for args in ([(x,) for x in ASKED] if name == "heightForWidth" else [()]):
                try:
                    getattr(w, name)(*args)
                except Exception as error:
                    raise AssertionError(f"{name}{args} of {about} raises {error!r}") from error


class OddInputTest(Base):
    def test_no_override_raises(self):
        for name, make in MAKERS.items():
            with self.subTest(name):
                for text_name, t in TEXTS.items():
                    for width in WIDTHS:
                        w = make(t, width)
                        for what, change in CHANGES.items():
                            change(w)
                            self.ask(w, name, text_name, width, what)
                        w.deleteLater()

    def test_nor_after_a_setter(self):
        setters = [(name, lambda w, t, s=s: getattr(w, s)(t)) for name, s in SETTERS]
        for name, change in (*setters, *MORE_SETTERS):
            with self.subTest(name):
                for text_name, t in TEXTS.items():
                    for width in (None, 300):
                        w = MAKERS[name]("Some text", width)
                        self.ask(w, name, "before")
                        change(w, t)
                        self.ask(w, name, text_name, width, "after a setter")
                        w.deleteLater()

    def test_each_override_is_asked(self):
        """The list is complete: each class that has an override of its own is made above."""
        made = {type(make("Some text", 300)) for make in MAKERS.values()}
        bases = {base for cls in made for base in cls.__mro__}
        found = []
        for info in pkgutil.walk_packages(fomantic_qt.__path__, "fomantic_qt."):
            module = importlib.import_module(info.name)
            for cls in vars(module).values():
                if (inspect.isclass(cls) and cls.__module__ == module.__name__
                        and issubclass(cls, QWidget) and set(SIZE_NAMES) & set(cls.__dict__)):
                    found.append(cls)
        self.assertGreater(len(found), 40)          # (the control: it looked at the library)
        self.assertEqual([c.__name__ for c in found if c not in bases and c not in INNER], [])

    def test_what_cannot_be_empty_says_so(self):
        for make in (lambda: table.Table(()), lambda: step.Steps([]), lambda: menu.Menu([]),
                     lambda: tab.Tab([]), lambda: item.Items([]), lambda: list_.List([]), lambda: accordion.Accordion([]),
                     lambda: button_group.ButtonGroup([]), lambda: dropdown.Dropdown([])):
            with self.assertRaisesRegex(ValueError, "at least one"):
                make()


if __name__ == "__main__":
    unittest.main()
