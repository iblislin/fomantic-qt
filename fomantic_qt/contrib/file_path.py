# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A field for the path of a file or a folder, which the user selects with a dialog.

``FilePathField`` shows a path and opens the dialog of the platform. The path is never typed: a
typed path is where wrong names, relative paths and quotes come from.

It is built from the core: a ``FormField`` (the label, the prompt under the field and the error
colours) around an ``Input`` that only shows its text and has one or two attached ``Button`` s
(``Input.set_action``, `ui action input` in Fomantic's words).

**The value** is a path, or ``None``: nothing is selected, or the application's default holds.
``chosen(str)`` is emitted for what the *user* does, also when the same path is selected again; the
Clear button emits ``chosen("")``. ``set_value()`` is the application's and emits nothing.

**The field does not look at the disk by itself.** A folder on a network drive that does not answer
can block for many seconds, so neither the constructor nor ``set_value()`` asks whether a path
exists. ``validate`` is a check that the application gives; it runs at once, on the GUI thread, so it
must be quick. A slow check runs in the application's own thread, and its result comes back through
``set_problem()`` on the GUI thread. By then the user may have selected another path, so compare
first: ``if path == field.value(): field.set_problem(text)``. Only the Browse button looks at the
disk, for the folder in which the dialog opens (``start_path()``).

**Text is shown literally.** A path can hold any character. The line shows it as plain text, the
prompt is painted, and the tooltip is escaped (``_box.plain_tooltip``).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping

from PySide6.QtCore import QDir, QSize, Qt, Signal
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget

from fomantic_qt._alive import alive
from fomantic_qt._box import plain_tooltip
from fomantic_qt.button import Button
from fomantic_qt.config import css_px
from fomantic_qt.form import FormField
from fomantic_qt.input import Input

__all__ = ["FilePathField", "MODES", "TEXTS", "TEXT_KEYS", "native_picker"]

MODES = ("folder", "open", "save")

TEXTS: dict[str, dict[str, str]] = {
    "en": {"browse": "Browse", "clear": "Clear",
           "folder": "Select a folder", "open": "Select a file", "save": "Save as",
           "empty_folder": "No folder selected", "empty_file": "No file selected"},
    "zh-TW": {"browse": "瀏覽", "clear": "清除",
              "folder": "選擇資料夾", "open": "選擇檔案", "save": "另存新檔",
              "empty_folder": "尚未選擇資料夾", "empty_file": "尚未選擇檔案"},
}
TEXT_KEYS = tuple(TEXTS["en"])

# The line of the path can get as narrow as this in a layout (px at the 14 px design).
_MIN_LINE = 112.0

Picker = Callable[[QWidget, str, str, str, str], "str | None"]


def native_picker(parent: QWidget, mode: str, caption: str, start: str, filters: str) -> str:
    """The dialog of the platform. Returns the path in the platform's own spelling, or ``""`` when
    the user cancelled. An application's ``picker`` has the same arguments."""
    if mode == "folder":
        path = QFileDialog.getExistingDirectory(parent, caption, start)
    elif mode == "save":
        path = QFileDialog.getSaveFileName(parent, caption, start, filters)[0]
    else:
        path = QFileDialog.getOpenFileName(parent, caption, start, filters)[0]
    return QDir.toNativeSeparators(path)


def _normalise_locale(locale: str) -> str:
    key = str(locale).replace("_", "-").lower()
    for name in TEXTS:
        if name.lower() == key:
            return name
    raise ValueError(f"unknown locale {locale!r}, expected one of {sorted(TEXTS)}")


def _nearest_folder(path: str) -> str | None:
    """``path``, or the nearest parent of it that is a folder. A root (``/``, ``D:\\``) counts only
    when it is ``path`` itself: each absolute path has one, and it tells nothing about the path."""
    if os.path.isdir(path):
        return path
    while True:
        parent = os.path.dirname(path)
        if parent == path or os.path.dirname(parent) == parent:
            return None
        if os.path.isdir(parent):
            return parent
        path = parent


# -- the line -----------------------------------------------------------------------------

class _Line(Input):
    """The core ``Input`` with its attached buttons, which only shows a text."""

    def __init__(self, buttons: list[Button]):
        super().__init__(fluid=True, action=buttons)
        self.field.setReadOnly(True)        # (selectable; no typing, no Paste, no Cut)
        self.field.setAcceptDrops(False)

    def minimumSizeHint(self) -> QSize:
        f = self._geometry_style().field
        sides = 2 * f.border_width[1] + f.padding[1] + f.padding[3]
        return QSize(round(css_px(_MIN_LINE) + sides + self.action_width()),
                     self.sizeHint().height())

    # (A FormField lets a control get narrower than its size hint when the control has a height for
    # its width. This height is the same at each width.)
    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self.sizeHint().height()

    def show_line(self, text: str, placeholder: str = "") -> None:
        if (text, placeholder) != (self.field.text(), self.placeholder()):
            self.set_placeholder(placeholder)
            self.field.setText(text)
        self.field.setCursorPosition(0)     # a long path starts at the left


# -- the field ----------------------------------------------------------------------------

class FilePathField(FormField):
    """The path of a file or a folder, a Browse button and, when there is a default, a Clear button.

    ``mode`` is ``"folder"``, ``"open"`` (a file that exists) or ``"save"`` (a file to write).
    ``value`` is the first path (``None`` or ``""``: none). ``label`` and ``required`` are those of
    ``FormField``; without a label (``None``, the default) the field is the bar and its prompt.

    ``default_text`` is a function that returns the text for the application's default, for example
    ``"Default (now: /srv/recordings)"``. The field shows it while there is no path, and has a Clear
    button that goes back to it. ``refresh()`` asks it again. ``empty`` is the text while there is no
    path and no default; without it the text comes from ``locale``.

    ``start_folder`` is where the dialog opens when the path does not say it (``start_path()``): a
    folder, or a function that returns one, asked at each click on Browse. ``filters`` are the file
    types, as in ``QFileDialog``: ``"Models (*.bin);;All files (*)"``. ``caption`` is the title of the
    dialog. ``picker`` replaces the dialog (see ``native_picker``); a test gives one.

    ``validate(path)`` returns the problem of a path, or ``None``. It must return at once.
    ``set_problem(text)`` shows a problem that was found later. A new value removes the problem.

    ``texts`` replaces any of ``TEXT_KEYS``; ``locale`` picks the built-in set the rest comes from
    (``"en"`` or ``"zh-TW"``). An unknown mode, key or locale raises ``ValueError``.
    """

    chosen = Signal(str)    # the user selected a path, or "" with the Clear button

    def __init__(self, mode: str = "folder", value: str | os.PathLike | None = None, *,
                 label: str | None = None, required: bool = False,
                 empty: str | None = None, default_text: Callable[[], str | None] | None = None,
                 start_folder: str | os.PathLike | Callable[[], str | None] | None = None,
                 filters: str = "", caption: str | None = None,
                 validate: Callable[[str], str | None] | None = None,
                 picker: Picker | None = None, texts: Mapping[str, str] | None = None,
                 locale: str = "en", width: float | None = None, parent: QWidget | None = None):
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}, expected one of {MODES}")
        merged = dict(TEXTS[_normalise_locale(locale)])
        for key, text in (texts or {}).items():
            if key not in merged:
                raise ValueError(f"unknown text {key!r}, expected one of {list(TEXT_KEYS)}")
            if not isinstance(text, str):
                raise TypeError(f"text {key!r} must be a string, got {text!r}")
            merged[key] = text
        browse = Button(merged["browse"])
        clear = Button(merged["clear"]) if default_text is not None else None
        line = _Line([b for b in (browse, clear) if b is not None])
        super().__init__(label, required, width=width, parent=parent, control=line)
        self._mode = mode
        self._empty = empty if empty is not None else \
            merged["empty_folder" if mode == "folder" else "empty_file"]
        self._caption = caption if caption is not None else merged[mode]
        self._default_text, self._start_folder = default_text, start_folder
        self._filters, self._validate = filters, validate
        self._picker: Picker = picker if picker is not None else native_picker
        self._line, self._browse, self._clear = line, browse, clear
        self._value: str | None = _path(value)
        self._found = ""                # what validate() said about the value
        self._reported = ""             # what set_problem() said about it
        self._form_error: tuple[bool, str | None] = (False, None)
        self._browsing = False
        line.field.setAccessibleName(label or self._caption)
        browse.clicked.connect(self.browse)
        if clear is not None:
            clear.clicked.connect(self._back_to_default)
        self.refresh()

    # -- read back ---------------------------------------------------------------------
    @property
    def mode(self) -> str:
        return self._mode

    def value(self) -> str | None:
        """The path, or ``None``."""
        return self._value

    def shown_text(self) -> str:
        """The text on the line now: the path, the text for the default, or ``empty``."""
        return self.line_edit.text() or self._line.placeholder()

    def problem(self) -> str:
        """The problem on screen, or ``""``. One from ``set_problem()`` wins over ``validate``."""
        return self._reported or self._found

    @property
    def line_edit(self) -> QLineEdit:
        """The editor that shows the path (read only)."""
        return self._line.field

    @property
    def browse_button(self) -> Button:
        return self._browse

    @property
    def clear_button(self) -> Button | None:
        """The Clear button; ``None`` for a field without a default."""
        return self._clear

    # -- the application's side ----------------------------------------------------------
    def set_value(self, value: str | os.PathLike | None) -> None:
        """Show another path (``None`` or ``""``: none). A new value removes the problem; the value
        that the field has already changes nothing. No signal."""
        path = _path(value)
        if path != self._value:
            self._take(path)

    def set_problem(self, text: str | None) -> None:
        """Show a problem of the value under the field; ``None`` or ``""`` removes it. Call it on the
        GUI thread, and only when the value is still the one that was checked."""
        self._reported = text or ""
        self._show_problem()

    def refresh(self) -> None:
        """Ask ``default_text`` and ``validate`` again (a setting that they depend on changed)."""
        self._found = (self._validate(self._value) or "") if self._validate and self._value else ""
        if self._value is not None:
            self._line.show_line(self._value)
        elif self._default_text is not None:
            self._line.show_line(self._default_text() or "", self._empty)
        else:
            self._line.show_line("", self._empty)
        # (on the text: the buttons are children of the line and would show a tooltip of the line)
        self.line_edit.setToolTip(plain_tooltip(self.line_edit.text()))
        self._show_problem()

    def set_error(self, error: bool, prompt: str | None = None) -> None:
        """The `error` state from outside (a form around the field). A problem of the path stays."""
        self._form_error = (bool(error), prompt if error else None)
        self._show_problem()

    # -- the user's side -------------------------------------------------------------------
    def start_path(self) -> str:
        """Where the dialog opens, always an absolute path, so never the working directory:

        1. the path, if it exists;
        2. the nearest parent of it that exists (not a root: each path has one). To save a file,
           the dialog keeps the file's name;
        3. ``start_folder``, or the nearest parent of it that exists;
        4. the home folder.

        A relative path does not say where it is, so it goes to 3. This asks the disk and can block
        for a folder on a network drive that does not answer."""
        value = os.path.expanduser(self._value) if self._value else ""
        if os.path.isabs(value):
            value = os.path.normpath(value)
            if os.path.exists(value) and (os.path.isdir(value) or self._mode != "folder"):
                return value
            folder, name = os.path.split(value)
            found = _nearest_folder(folder)
            if found is not None:
                return os.path.join(found, name) if self._mode == "save" else found
        start = self._start_folder() if callable(self._start_folder) else self._start_folder
        for folder in (start, "~"):
            folder = os.path.expanduser(os.fspath(folder)) if folder else ""
            if os.path.isabs(folder):
                found = _nearest_folder(os.path.normpath(folder))
                if found is not None:
                    return found
        return os.path.abspath(os.sep)

    def browse(self) -> None:
        """Open the dialog, as the Browse button does."""
        if self._browsing:              # (the dialog runs an event loop)
            return
        self._browsing = True
        try:
            path = self._picker(self, self._mode, self._caption, self.start_path(), self._filters)
        finally:
            self._browsing = False
        if path and alive(self):        # the window can go while the dialog is open
            self._choose(path)

    def _back_to_default(self) -> None:
        self._choose(None)

    def _choose(self, value: str | None) -> None:
        window = self.window()      # noqa: F841 - (held: a slot of the line's text can drop it)
        self._take(_path(value))
        self.chosen.emit(self._value or "")

    # -- inside ------------------------------------------------------------------------------
    def _take(self, path: str | None) -> None:
        self._value, self._reported = path, ""
        self.refresh()

    def _show_problem(self) -> None:
        problem = self.problem()
        error, prompt = self._form_error
        super().set_error(bool(problem) or error, problem or prompt)
        self.line_edit.setAccessibleDescription(problem or prompt or "")
        self._sync_clear()

    def _sync_clear(self) -> None:
        clear = self._clear
        if clear is None or clear.isEnabledTo(self._line) == (self._value is not None):
            return
        if self._value is None and clear.hasFocus():
            self._browse.setFocus(Qt.FocusReason.OtherFocusReason)  # not out of the field
        clear.setEnabled(self._value is not None)


def _path(value: str | os.PathLike | None) -> str | None:
    """A value as text: ``None`` for no path."""
    text = "" if value is None else os.fspath(value)
    if not isinstance(text, str):
        raise TypeError(f"a path must be a string, got {value!r}")
    return text or None
