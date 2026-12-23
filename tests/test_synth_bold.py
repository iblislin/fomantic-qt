# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Bold text in a face with no Bold is as dark as in Chromium, at any size (issue #23).

The expected ink is the reference browser's, captured in this run, in the families of
``tests.cjk_faces``: the fonts of the machine play no part. ``NO_BOLD`` has a Regular only;
``WITH_BOLD`` has a real Bold, and nothing may differ there from what Qt draws."""

import unittest
from unittest import mock

from tests import cjk_faces
from tests.cjk_faces import LEFT, MIXED, ROW, SIZES, TEXT, TOP, in_browser, in_family, rows


def setUpModule():
    cjk_faces.load()


def drawn(draw, px: float, weight: int, text: str, scale: int = 1, dx: float = 0.0):
    """``draw(painter, pos, text)`` in black on a white row, as a numpy array of ink."""
    import numpy as np
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    from fomantic_qt import _box
    img = QImage(600 * scale, ROW * scale, QImage.Format.Format_RGB32)
    img.setDevicePixelRatio(scale)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.setPen(QColor("black"))
    p.setFont(_box.font(px, weight))
    draw(p, QPointF(LEFT + dx, TOP + _box.baseline(0, px, px, weight)), text)
    p.end()
    a = np.frombuffer(bytes(img.constBits()), np.uint8).reshape(ROW * scale, -1, 4)
    return 255.0 - a[:, :, 1]


def difference(qt, browser, scale: int) -> float:
    """How much the two inks differ, over the browser's ink; the baseline may be a CSS px off
    (what places it is ``_box.baseline``, which has its own tests)."""
    import numpy as np
    return min(np.abs(np.roll(qt, dy, axis=0) - browser).sum()
               for dy in range(-scale, scale + 1)) / browser.sum()


class InkTest(unittest.TestCase):
    """The painted glyphs against the browser's, at every size."""

    def check(self, text: str, scale: int = 1) -> None:
        import numpy as np

        from fomantic_qt._box import draw_text
        page = in_browser(rows(cjk_faces.NO_BOLD, 700, text), scale=scale,
                          height=len(SIZES) * ROW)
        ink = 255.0 - np.asarray(page["image"]).astype(float)
        for i, px in enumerate(SIZES):
            want = ink[i * ROW * scale:(i + 1) * ROW * scale]
            with in_family(cjk_faces.NO_BOLD):
                got = drawn(draw_text, px, 700, text, scale)
            with self.subTest(px=px, text=text, scale=scale):
                self.assertGreater(want.sum(), 0)
                self.assertAlmostEqual(got.sum() / want.sum(), 1.0, delta=0.08)
                self.assertLess(difference(got, want, scale), 0.2)

    def test_synthesised_bold(self):
        self.check(TEXT)

    def test_next_to_a_real_bold_in_one_text(self):
        self.check(MIXED)

    def test_at_a_device_pixel_ratio_of_two(self):
        self.check(TEXT, scale=2)

    def test_a_glyph_sits_at_a_whole_device_pixel(self):
        # as in the browser, where a text at 10.4 px is the one at 10 px
        import numpy as np

        from fomantic_qt._box import draw_text
        with in_family(cjk_faces.NO_BOLD):
            at = [drawn(draw_text, 14, 700, TEXT, dx=dx) for dx in (0.0, 0.4, 0.6, 1.0)]
        self.assertTrue(np.array_equal(at[0], at[1]))
        self.assertTrue(np.array_equal(at[2], at[3]))
        self.assertFalse(np.array_equal(at[1], at[2]))

    def test_a_button_paints_the_text_so_too(self):
        # the button centres its text in its padding box: the text's ink is draw_text's
        import numpy as np
        from PySide6.QtGui import QColor, QImage

        from fomantic_qt import _synth_bold
        from fomantic_qt.button import Button

        def ink() -> int:
            button = Button(TEXT)
            button.resize(button.sizeHint())
            img = QImage(button.size(), QImage.Format.Format_RGB32)
            img.fill(QColor("white"))
            button.render(img)
            button.deleteLater()
            a = np.frombuffer(bytes(img.constBits()), np.uint8).reshape(button.height(), -1, 4)
            return int((a[:, :, 1] < 130).sum())
        with in_family(cjk_faces.NO_BOLD):
            with mock.patch.object(_synth_bold.Layout, "paint") as paint:
                without = ink()
            paint.assert_called_once()
            self.assertGreater(ink(), without + 50)


class UntouchedTest(unittest.TestCase):
    """What needs no synthesised bold is drawn by Qt exactly as before."""

    def plain(self, p, pos, text):
        """``draw_text`` without the synthesised bold."""
        from fomantic_qt import _box, _synth_bold
        with mock.patch.object(_synth_bold, "layout", lambda f, t: None):
            _box.draw_text(p, pos, text)

    def test_a_real_bold_and_a_regular_text_are_left_to_qt(self):
        import numpy as np

        from fomantic_qt import _box, _synth_bold
        cases = [(cjk_faces.WITH_BOLD, 700, MIXED), (cjk_faces.WITH_BOLD, 400, MIXED),
                 (cjk_faces.NO_BOLD, 400, MIXED), (cjk_faces.NO_BOLD, 700, "Wafer")]
        for family, weight, text in cases:
            with in_family(family):
                for px in SIZES:
                    with self.subTest(family=family, weight=weight, text=text, px=px):
                        f = _box.font(px, weight, hinting=True)
                        self.assertIsNone(_synth_bold.layout(f, text))
                        self.assertEqual(_synth_bold.excess(f, text), 0.0)
                        self.assertTrue(np.array_equal(
                            drawn(_box.draw_text, px, weight, text),
                            drawn(self.plain, px, weight, text)))

    def test_the_comparison_sees_a_synthesised_text(self):
        import numpy as np

        from fomantic_qt import _box
        with in_family(cjk_faces.NO_BOLD):
            self.assertFalse(np.array_equal(drawn(_box.draw_text, 14.5, 700, TEXT),
                                            drawn(self.plain, 14.5, 700, TEXT)))


class LaterFamilyTest(unittest.TestCase):
    def test_qt_takes_the_regular_of_a_later_family_when_the_first_has_no_bold(self):
        """The known difference of docs/api.md (issue #28). When this fails, Qt chooses the face
        for each family, as a browser does: remove the entry there."""
        from fomantic_qt import _box, _synth_bold, config
        cjk, latin = cjk_faces.NO_BOLD, cjk_faces.latin(cjk_faces.WITH_BOLD)    # latin has a Bold
        for families, weight in (((cjk, latin), 400), ((latin, cjk), 700)):
            with self.subTest(families), mock.patch.object(config, "_families", families):
                f = _box.font(14, 700, hinting=True)
                runs, _ = _synth_bold._lay_out(f, "Wafer")
                self.assertEqual([(r.rawFont().familyName(), _synth_bold._own_weight(r.rawFont()))
                                  for r in runs], [(latin, weight)])
                # and the library then makes the bold
                self.assertEqual(_synth_bold.layout(f, "Wafer") is not None, weight == 400)


class CacheTest(unittest.TestCase):
    def test_the_caches_are_bounded(self):
        from fomantic_qt import _box, _synth_bold
        with (in_family(cjk_faces.NO_BOLD), mock.patch.object(_synth_bold, "_LAYOUTS", 3),
              mock.patch.object(_synth_bold, "_OUTLINES", 5)):
            _synth_bold.clear()
            for px in (12, 13, 14, 15, 16):
                drawn(_box.draw_text, px, 700, TEXT)
            self.assertEqual((len(_synth_bold._layouts), len(_synth_bold._outlines)), (3, 5))


if __name__ == "__main__":
    unittest.main()
