# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.contrib.file_path.FilePathField``: a folder with a default, a file to open and a file
to save. The folder is checked in a thread, as an application does it for a network drive.

Run it with ``python examples/file_path_field.py [--locale zh-TW]``; with ``--shot PATH`` it saves a
PNG of the field in its states instead of waiting for the user (how
docs/images/contrib-file-path.png is made).
"""
import os
import sys
import threading

from PySide6.QtCore import Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

import fomantic_qt
from fomantic_qt.contrib.file_path import FilePathField

app = QApplication(sys.argv)
fomantic_qt.configure()
locale = sys.argv[sys.argv.index("--locale") + 1] if "--locale" in sys.argv else "en"
zh = locale.lower().startswith("zh")


def say(en: str, zh_tw: str) -> str:
    return zh_tw if zh else en


class Window(QWidget):
    checked = Signal(str, str)      # a path and its problem, from the thread to the GUI thread


window = Window()
window.setWindowTitle("fomantic-qt: FilePathField")
window.setStyleSheet("background: white")
window.resize(460, 100)
layout = QVBoxLayout(window)
layout.setContentsMargins(14, 14, 14, 14)
layout.setSpacing(14)

DEFAULT = "/srv/recordings"


def folder_field(value=None):
    return FilePathField("folder", value, locale=locale, label=say("Recordings", "錄音資料夾"),
                         default_text=lambda: say(f"Default (now: {DEFAULT})", f"預設（目前：{DEFAULT}）"),
                         start_folder=DEFAULT)


if "--shot" in sys.argv:
    missing = folder_field("/mnt/archive/2026")
    missing.set_problem(say("This folder does not exist.", "這個資料夾不存在。"))
    for field in (folder_field(), folder_field("/home/user/recordings"), missing,
                  FilePathField("open", locale=locale, label=say("Model", "模型"))):
        layout.addWidget(field)
    window.show()
    QTest.qWait(300)
    window.grab().save(sys.argv[sys.argv.index("--shot") + 1])
    sys.exit()

folder = folder_field()


def check(path: str) -> None:
    """In a thread: a folder on a network drive can take many seconds to answer."""
    problem = "" if os.path.isdir(path) else say("This folder does not exist.", "這個資料夾不存在。")
    window.checked.emit(path, problem)


def show_problem(path: str, problem: str) -> None:
    if path == folder.value():      # the user can have selected another one since
        folder.set_problem(problem)


def on_chosen(path: str) -> None:
    print("folder:", path or "the default")
    if path:
        threading.Thread(target=check, args=(path,), daemon=True).start()


window.checked.connect(show_problem)
folder.chosen.connect(on_chosen)
layout.addWidget(folder)
layout.addWidget(FilePathField("open", locale=locale, label=say("Model", "模型"),
                               filters="Models (*.bin *.gguf);;All files (*)"))
layout.addWidget(FilePathField("save", locale=locale, label=say("Report", "報告")))
window.show()
sys.exit(app.exec())
