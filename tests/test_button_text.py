# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.button: the label is not clipped to its line box (issue #35).

The line box is one em tall (``line-height: 1em``) and Lato is 1.2 em tall, so the tails of
``g``, ``p``, ``q`` and ``y`` pass the box. A browser draws them. The button did not, at the
default em and at a larger one, at device pixel ratio 1 and at 1.5.

Each measurement runs in its own interpreter, because ``configure`` is frozen by the first widget.
"""

import json
import os
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CODE = """
    import fomantic_qt
    fomantic_qt.configure(em_px=EM)
    from PySide6.QtGui import QColor, QImage
    from fomantic_qt import button
    from fomantic_qt.button import Button
    res = {}
    for dpr in (1.0, 1.5):
        for variant in ("default", "primary"):
            b = Button("gypsy pqj", variant)
            b.resize(b.sizeHint())
            img = QImage(round(b.width() * dpr), round(b.height() * dpr),
                         QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(QColor(255, 255, 255))
            b.render(img)
            ground = img.pixelColor(img.width() // 2, 1)
            def ink(x, y):
                c = img.pixelColor(x, y)
                return abs(c.red() - ground.red()) + abs(c.green() - ground.green()) > 120
            margin = round(8 * dpr)
            rows = [y for y in range(int(b.height() * dpr))
                    if any(ink(x, y) for x in range(margin, img.width() - margin))]
            top = b.padding()[0]
            res[f"{dpr}/{variant}"] = {
                "last_ink_row": max(rows) / dpr, "height": b.height(), "em": EM,
                "text_bottom": top + button._px("lineHeight")}
    print(json.dumps(res))
"""


def measure(em):
    prelude = textwrap.dedent(f"""\
        import json, sys
        sys.path.insert(0, {str(ROOT)!r})
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
        """)
    code = textwrap.dedent(CODE).replace("EM", repr(em))
    out = subprocess.run([sys.executable, "-c", prelude + code], capture_output=True, text=True,
                         env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, timeout=120, cwd=ROOT)
    if out.returncode != 0:
        raise AssertionError(f"subprocess failed:\n{out.stderr}")
    return json.loads(out.stdout.strip().splitlines()[-1])


class ButtonTextTest(unittest.TestCase):
    # 14 px: the default. 17.33 px: the em of WhisperNib's text (13 pt), where issue #35 was seen.
    EMS = (14.0, 17.33, 24.0)

    def test_the_tails_of_descenders_are_drawn_below_the_line_box(self):
        for em in self.EMS:
            for key, v in measure(em).items():
                with self.subTest(em=em, case=key):
                    # a clipped label has no ink below the line box
                    self.assertGreaterEqual(v["last_ink_row"], v["text_bottom"] - 0.5)

    def test_the_tails_do_not_run_far_below_the_line_box(self):
        """Lato's descent is about 0.1 em more than the line box has: no more than 0.2 em."""
        for em in self.EMS:
            for key, v in measure(em).items():
                with self.subTest(em=em, case=key):
                    self.assertLessEqual(v["last_ink_row"], v["text_bottom"] + 0.2 * em)
                    self.assertLess(v["last_ink_row"], v["height"])


if __name__ == "__main__":
    unittest.main()
