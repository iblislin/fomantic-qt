# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.emoji: `em[data-emoji]` drawn with the bundled Noto Emoji subset."""

import re
import unittest
from unittest import mock

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QRawFont, QRegion
from PySide6.QtWidgets import QWidget

from fomantic_qt import emoji
from fomantic_qt._box import Memo
from harness import paths


def ink(widget, background=Qt.GlobalColor.white) -> QImage:
    img = QImage(widget.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(background)
    widget.render(img, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)   # no window fill
    return img


def inked_pixels(img: QImage, background=(255, 255, 255)) -> list[tuple[int, int, QColor]]:
    out = []
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if (c.red(), c.green(), c.blue()) != background:
                out.append((x, y, c))
    return out


class EmojiCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()


class EmojiNamesTest(EmojiCase):
    def css(self) -> str:
        return (paths.FOMANTIC / "dist" / "components" / "emoji.css").read_text()

    def test_every_name_selects_the_code_point_fomantic_css_names(self):
        css = self.css()
        for name, cp in emoji.CODEPOINTS.items():
            with self.subTest(name=name):
                m = re.search(r'em\[data-emoji="' + re.escape(name)
                              + r'"\]::before\s*\{\s*background-image:\s*url\("[^"]*/([0-9a-f-]+)'
                              r'\.svg"\)', css)
                self.assertIsNotNone(m, f"emoji.css has no rule for {name!r}")
                self.assertEqual(m.group(1), f"{cp:x}")

    def test_the_subset_font_has_a_glyph_for_every_name_and_for_nothing_else_asked(self):
        raw = QRawFont(str(emoji.FONT_FILE), 100.0)
        self.assertTrue(raw.isValid())
        for name, cp in emoji.CODEPOINTS.items():
            with self.subTest(name=name):
                self.assertTrue(raw.supportsCharacter(cp))
        self.assertFalse(raw.supportsCharacter(0x1F600))   # grinning face: not bundled

    def test_unknown_name_and_size_are_errors(self):
        with self.assertRaises(ValueError):
            emoji.Emoji("no-such-emoji")
        with self.assertRaises(ValueError):
            emoji.resolve("huge")      # flags have `huge`; emoji stop at `big`


class EmojiBoxTest(EmojiCase):
    """Boxes measured in the reference browser (Chromium, Lato Italic, 14 px page font)."""

    def test_element_and_before_box_by_size(self):
        # size -> (font px, element width, element height, ::before height)
        want = {None: (14, 21, 17, 14), "small": (21, 35, 25, 21), "medium": (42, 70, 50, 42),
                "large": (84, 140, 101, 84), "big": (105, 175, 126, 105)}
        for size, (fs, w, h, line) in want.items():
            with self.subTest(size=size):
                s = emoji.resolve(size)
                self.assertEqual((s.font_px, s.width, s.height, s.glyph_height),
                                 (fs, w, h, line))
                self.assertEqual(s.glyph_width, s.width)
                self.assertEqual(s.vertical_align, "baseline" if size is None else "middle")

    def test_disabled_fades_to_the_token_and_nothing_else_changes(self):
        plain, disabled = emoji.resolve(), emoji.resolve(disabled=True)
        self.assertEqual((plain.box.opacity, disabled.box.opacity), (1.0, 0.45))
        self.assertEqual((plain.width, plain.height), (disabled.width, disabled.height))

    def test_the_page_font_is_the_context(self):
        s = emoji.resolve("small", context_px=20)
        self.assertEqual(s.font_px, 30.0)    # 1.5em of 20 px

    def test_the_italic_face_is_what_makes_the_box(self):
        """A no-break space is 3 px wide in Lato Italic at 14 px and 4 px in the regular
        face the other components use; the element must follow the italic."""
        from fomantic_qt._box import text_width
        self.assertEqual(text_width("\N{NO-BREAK SPACE}" * 7, 14, 400), 28.0)
        self.assertEqual(emoji.resolve().width, 21.0)


class EmojiPaintTest(EmojiCase):
    def test_the_glyph_is_ink_in_the_text_colour_inside_the_before_box(self):
        w = emoji.Emoji("smile", size="large")
        w.resize(w.sizeHint())
        img = ink(w)
        px = inked_pixels(img)
        self.assertGreater(len(px), 500)
        solid = [c for _, _, c in px if c.red() < 60]
        self.assertTrue(solid)
        for c in solid:   # rgba(0, 0, 0, .87) over white: dark grey, never tinted
            self.assertLessEqual(max(c.red(), c.green(), c.blue()) - min(c.red(), c.green(),
                                                                         c.blue()), 2)
        box = w.glyph_rect()
        xs, ys = [x for x, _, _ in px], [y for _, y, _ in px]
        slack = 2   # the glyph's drawing overshoots its em square by a pixel or so
        self.assertGreaterEqual(min(xs), box.left() - slack)
        self.assertLessEqual(max(xs), box.right() + slack)
        self.assertGreaterEqual(min(ys), box.top() - slack)
        self.assertLessEqual(max(ys), box.bottom() + slack)
        # centred in the ::before box, as a background-position: center image
        self.assertAlmostEqual((min(xs) + max(xs)) / 2, box.center().x(), delta=3)
        self.assertAlmostEqual((min(ys) + max(ys)) / 2, box.center().y(), delta=3)

    def test_every_bundled_emoji_paints_something(self):
        for name in emoji.CODEPOINTS:
            with self.subTest(name=name):
                r = emoji.glyph_path(name, 100.0, QPointF(100, 100)).boundingRect()
                self.assertGreater(r.width(), 30)
                self.assertGreater(r.height(), 30)

    def test_glyphs_that_the_system_emoji_font_would_take_still_have_outlines(self):
        """`QFont` hands an emoji-presentation character (U+1F604, U+2B50) to the system's
        colour font, whose path is empty; the bundled outlines must be used instead."""
        for name in ("smile", "star", "rocket", "zap"):
            with self.subTest(name=name):
                self.assertFalse(emoji.glyph_path(name, 100.0, QPointF(0, 0)).isEmpty())

    def test_a_disabled_emoji_is_painted_faded(self):
        def darkest(widget):
            w = ink(widget)
            return min(c.red() for _, _, c in inked_pixels(w))
        a, b = emoji.Emoji("smile", size="large"), emoji.Emoji("smile", size="large",
                                                               disabled=True)
        for x in (a, b):
            x.resize(x.sizeHint())
        # the covered alpha of the darkest pixel: the disabled one is `disabledOpacity` of it
        full, faded = (255 - darkest(a)) / 255, (255 - darkest(b)) / 255
        self.assertAlmostEqual(faded / full, 0.45, delta=0.06)

    def test_the_picture_is_not_drawn_outside_the_element_when_not_loading(self):
        w = emoji.Emoji("star", size="big")
        self.assertEqual(w.margins, (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(w.sizeHint().width(), 175)


class EmojiLoadingTest(EmojiCase):
    def test_not_loading_has_no_animation_and_no_transform(self):
        w = emoji.Emoji("smile")
        self.assertEqual((w.animations(), w.angle(), w.transform_css()), ([], 0.0, "none"))

    def test_loading_turns_once_per_loading_duration(self):
        w = emoji.Emoji("smile", loading=True)
        spin, = w.animations()
        self.assertEqual((spin.duration(), spin.loopCount()), (2000, -1))
        for ms, matrix in ((0, "matrix(1, 0, 0, 1, 0, 0)"), (500, "matrix(0, 1, -1, 0, 0, 0)"),
                           (1000, "matrix(-1, 0, 0, -1, 0, 0)")):
            spin.setCurrentTime(ms)
            self.assertEqual(w.transform_css(), matrix)
        spin.setCurrentTime(500)
        self.assertEqual(w.angle(), 90.0)

    def test_the_spinning_box_stays_inside_the_widget(self):
        w = emoji.Emoji("smile", loading=True)
        s = w.style_now()
        half_diagonal = ((s.glyph_width ** 2 + s.glyph_height ** 2) ** 0.5) / 2
        centre_x, centre_y = w.glyph_rect().center().x(), w.glyph_rect().center().y()
        self.assertGreaterEqual(centre_x - half_diagonal, 0)
        self.assertGreaterEqual(centre_y - half_diagonal, 0)
        self.assertLessEqual(centre_x + half_diagonal, w.sizeHint().width())
        self.assertLessEqual(centre_y + half_diagonal, w.sizeHint().height())

    def test_its_frames_load_the_font_file_once(self):
        w = emoji.Emoji("smile", size="large", loading=True)
        w.resize(w.sizeHint())
        spin, = w.animations()
        Memo.clear_all()
        with mock.patch.object(emoji, "QRawFont", wraps=QRawFont) as load:
            frames = []
            for ms in (0, 130, 700, 0):
                spin.setCurrentTime(ms)
                frames.append(ink(w))
            self.assertEqual(load.call_count, 1)
            Memo.clear_all()
            self.assertEqual(ink(w), frames[0])         # a kept outline paints the same
            self.assertEqual(load.call_count, 2)        # (the control: the counter counts)
        self.assertEqual(frames[3], frames[0])
        self.assertNotEqual(frames[1], frames[0])

    def test_a_kept_outline_is_the_callers_own_and_one_for_each_name_and_size(self):
        def box(*args):
            return emoji.glyph_path(*args, QPointF(50, 50)).boundingRect().getRect()
        first = box("smile", 40.0)
        emoji.glyph_path("smile", 40.0, QPointF(50, 50)).translate(9, 9)
        self.assertEqual(box("smile", 40.0), first)
        self.assertNotEqual(box("smile", 60.0), first)
        self.assertNotEqual(box("rocket", 40.0), first)

    def test_it_spins_only_while_shown(self):
        w = emoji.Emoji("smile", loading=True)
        spin, = w.animations()
        self.assertNotEqual(spin.state().name, "Running")
        w.show()
        self.assertEqual(spin.state().name, "Running")
        w.hide()
        self.assertNotEqual(spin.state().name, "Running")
        w.deleteLater()


if __name__ == "__main__":
    unittest.main()
