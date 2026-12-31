# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Subpixel text (#117). Qt paints it only for a painter on a widget, so a text on a layer of its own was
grey, and a message changed the edges of its letters at the end of its fade.

The font settings are read when a process starts, so each case runs in a process of its own."""

import json
import os
import subprocess
import sys
import unittest

from harness import paths

FADE = """
import json
import numpy as np
from harness import qt_driver

qt_driver.app()
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QImage
from fomantic_qt import message

def shot(m, ratio, phase, value):
    m._phase, m._fade_value = phase, value
    img = QImage(QSize(260, 140) * ratio, QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(ratio)
    img.fill(Qt.GlobalColor.white)
    m.render(img, QPoint(7, 5))
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4).astype(int)

def coloured(a):        # (the message is black on an almost grey ground: colour is the edge of a letter)
    return int((a[..., :3].max(-1) - a[..., :3].min(-1) > 30).sum())

out = []
for ratio in (1.0, 1.25, 1.5, 2.0):
    m = message.Message("Header", "Text", icon="inbox", width=200)
    m.resize(m.sizeHint())
    rest, last, half = shot(m, ratio, "visible", 1.0), shot(m, ratio, "out", 1.0), shot(m, ratio, "out", 0.5)
    out.append({"ratio": ratio, "rest": coloured(rest), "half": coloured(half),
                "change": int(np.abs(rest - last).max())})
print(json.dumps(out))
"""


@unittest.skipUnless(sys.platform.startswith("linux"), "the font setting of fontconfig")
class MessageTest(unittest.TestCase):
    def test_the_text_of_a_message_is_subpixel_also_while_it_fades(self):
        env = dict(os.environ, FONTCONFIG_FILE=str(paths.ROOT / "tests" / "fonts_subpixel.conf"))
        run = subprocess.run([sys.executable, "-c", FADE], cwd=paths.ROOT, env=env, capture_output=True,
                             text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stderr)
        for case in json.loads(run.stdout.splitlines()[-1]):
            with self.subTest(ratio=case["ratio"]):
                self.assertGreater(case["rest"], 100, "the font setting is not in force")
                self.assertGreater(case["half"], 100)
                self.assertLessEqual(case["change"], 1)


if __name__ == "__main__":
    unittest.main()
