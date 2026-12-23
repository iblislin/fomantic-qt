# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt._textflow: where a browser may break a paragraph (spaces, between CJK
characters, kinsoku) and how a newline is laid out (GitHub issue 6)."""

import unittest

from fomantic_qt import _textflow
from fomantic_qt._box import text_width


def texts(units):
    return [t for _, t in units]


class BreakUnitsTest(unittest.TestCase):
    """The pieces of a paragraph that may be separated by a line break."""

    def test_latin_breaks_at_spaces_only(self):
        self.assertEqual(_textflow.break_units("Save  the\tchanges"),
                         [(False, "Save"), (True, "the"), (True, "changes")])

    def test_every_cjk_character_is_a_unit(self):
        self.assertEqual(texts(_textflow.break_units("按下錄音鍵")), list("按下錄音鍵"))

    def test_a_break_is_allowed_between_latin_and_cjk(self):
        self.assertEqual(texts(_textflow.break_units("GPU加速a")), ["GPU", "加", "速", "a"])

    def test_closing_punctuation_never_starts_a_line(self):
        self.assertEqual(texts(_textflow.break_units("好，嗎。」")), ["好，", "嗎。」"])
        # ASCII closers too, and the marks that follow a Latin word
        self.assertEqual(texts(_textflow.break_units("好?嗎!")), ["好?", "嗎!"])

    def test_opening_punctuation_never_ends_a_line(self):
        self.assertEqual(texts(_textflow.break_units("他說「好」")), ["他", "說", "「好」"])
        self.assertEqual(texts(_textflow.break_units("（「好")), ["（「好"])

    def test_marks_chromium_lets_start_or_end_a_line_stay_breakable(self):
        # measured in Chromium: the prolonged sound mark, the tilde and the dashes may
        # start a line and end one
        self.assertEqual(texts(_textflow.break_units("好ー好～好—好")),
                         ["好", "ー", "好", "～", "好", "—", "好"])

    def test_space_before_a_unit_is_kept_as_a_flag(self):
        self.assertEqual(_textflow.break_units("好 好"), [(False, "好"), (True, "好")])

    def test_empty_and_blank_paragraphs_have_no_units(self):
        self.assertEqual(_textflow.break_units(""), [])
        self.assertEqual(_textflow.break_units("  \t "), [])


class WrapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()
        cls.cjk = text_width("一", 14, 400)

    def width_of(self, chars: float) -> float:
        """A line width that holds ``chars`` CJK characters and not one more."""
        return chars * self.cjk + 0.5

    def test_latin_wraps_at_spaces_as_before(self):
        w = text_width("one two", 14, 400)
        self.assertEqual(_textflow.wrap("one two three", w + 0.5, 14, 400), ["one two", "three"])

    def test_cjk_wraps_between_characters(self):
        self.assertEqual(_textflow.wrap("一二三四五六七", self.width_of(5), 14, 400),
                         ["一二三四五", "六七"])

    def test_a_closing_mark_pulls_its_character_to_the_next_line(self):
        self.assertEqual(_textflow.wrap("一二三。四", self.width_of(3), 14, 400),
                         ["一二", "三。四"])

    def test_an_opening_mark_goes_down_with_its_character(self):
        self.assertEqual(_textflow.wrap("一二「三", self.width_of(3), 14, 400),
                         ["一二", "「三"])

    def test_a_long_unbreakable_run_stays_whole(self):
        self.assertEqual(_textflow.wrap("Supercalifragilistic", 20, 14, 400),
                         ["Supercalifragilistic"])

    PATH = "/home/user1/projects/fomantic-qt/some_very_long_directory-name/recording.final.wav"

    def fits(self, lines, width, px=14, weight=400):
        return all(text_width(line, px, weight) <= width + 1e-6 for line in lines)

    def test_overflow_wrap_anywhere_keeps_a_long_path_within_the_width(self):
        lines = _textflow.wrap(self.PATH, 120, 14, 400, overflow_wrap="anywhere")
        self.assertGreater(len(lines), 1)
        self.assertTrue(self.fits(lines, 120), lines)
        self.assertEqual("".join(lines), self.PATH)

    def test_overflow_wrap_anywhere_prefers_breaking_after_a_path_separator(self):
        lines = _textflow.wrap(self.PATH, 120, 14, 400, overflow_wrap="anywhere")
        self.assertGreater(len(lines), 2)
        for line in lines[:-1]:
            self.assertIn(line[-1], "/\\-_.", lines)

    def test_overflow_wrap_anywhere_breaks_between_graphemes_when_there_is_no_separator(self):
        word = "x" * 60
        lines = _textflow.wrap(word, 100, 14, 400, overflow_wrap="anywhere")
        self.assertTrue(self.fits(lines, 100), lines)
        self.assertEqual("".join(lines), word)
        # a full line: one more character would not fit
        self.assertGreater(text_width(lines[0] + "x", 14, 400), 100)

    def test_overflow_wrap_anywhere_never_splits_a_grapheme_cluster(self):
        family = "\U0001F468\u200D\U0001F469\u200D\U0001F467"
        accented = "e\u0301"
        word = (family + accented) * 12
        lines = _textflow.wrap(word, 60, 14, 400, overflow_wrap="anywhere")
        self.assertGreater(len(lines), 1)
        for line in lines:
            self.assertRegex(line, f"^({family}|{accented})+$")
        self.assertEqual("".join(lines), word)

    def test_overflow_wrap_anywhere_moves_the_word_to_a_new_line_before_breaking_it(self):
        lines = _textflow.wrap("go " + "y" * 50, 100, 14, 400, overflow_wrap="anywhere")
        self.assertEqual(lines[0], "go")
        self.assertTrue(self.fits(lines, 100), lines)

    def test_overflow_wrap_anywhere_leaves_the_words_that_fit_alone(self):
        text = "one two three four five six seven"
        self.assertEqual(_textflow.wrap(text, 80, 14, 400, overflow_wrap="anywhere"),
                         _textflow.wrap(text, 80, 14, 400))

    def test_overflow_wrap_anywhere_leaves_cjk_alone(self):
        text = "一二三四五六七。八九「十」"
        self.assertEqual(_textflow.wrap(text, self.width_of(5), 14, 400, overflow_wrap="anywhere"),
                         _textflow.wrap(text, self.width_of(5), 14, 400))

    def test_overflow_wrap_anywhere_breaks_a_long_run_inside_cjk_text_too(self):
        lines = _textflow.wrap("一二" + "a" * 60, self.width_of(8), 14, 400,
                               overflow_wrap="anywhere")
        self.assertTrue(self.fits(lines, self.width_of(8)), lines)

    def test_the_default_still_keeps_a_long_path_whole(self):
        self.assertEqual(_textflow.wrap(self.PATH, 120, 14, 400), [self.PATH])
        self.assertEqual(_textflow.wrap(self.PATH, 120, 14, 400, overflow_wrap="normal"),
                         [self.PATH])

    def test_an_unknown_overflow_wrap_is_refused(self):
        with self.assertRaises(ValueError):
            _textflow.wrap("a", 100, 14, 400, overflow_wrap="break-word")

    def test_half_a_surrogate_pair_is_a_character_like_another(self):
        for word in ("\ud800", "x" * 30 + "\udc00" + "x" * 30, "\U0001F468" * 9 + "\ud83d"):
            with self.subTest(ascii(word)[:12]):
                self.assertEqual("".join(_textflow.graphemes(word)), word)
                lines = _textflow.wrap(word, 60, 14, 400, overflow_wrap="anywhere")
                self.assertEqual("".join(lines), word)

    def test_min_content_is_the_widest_grapheme_under_anywhere(self):
        self.assertEqual(_textflow.min_content(self.PATH, 14, 400), text_width(self.PATH, 14, 400))
        self.assertEqual(_textflow.min_content("a iii W", 14, 400, overflow_wrap="anywhere"),
                         text_width("W", 14, 400))

    def test_a_newline_folds_into_a_space_unless_asked_to_break(self):
        self.assertEqual(_textflow.wrap("a\nb", 500, 14, 400), ["a b"])

    def test_a_newline_is_a_line_break_with_hard_breaks(self):
        self.assertEqual(_textflow.wrap("a\nb", 500, 14, 400, hard_breaks=True), ["a", "b"])
        self.assertEqual(_textflow.wrap("a\r\nb", 500, 14, 400, hard_breaks=True), ["a", "b"])

    def test_blank_lines_count_and_a_final_newline_does_not(self):
        # the line counts of Chromium with `white-space: pre-line` (measured)
        wrap = lambda s: _textflow.wrap(s, 500, 14, 400, hard_breaks=True)  # noqa: E731
        self.assertEqual(wrap("a\n\nb"), ["a", "", "b"])
        self.assertEqual(wrap("\na"), ["", "a"])
        self.assertEqual(wrap("a\n"), ["a"])
        self.assertEqual(wrap("a\n\n"), ["a", ""])
        self.assertEqual(wrap("\n"), [""])
        self.assertEqual(wrap(""), [])
        self.assertEqual(wrap("   "), [])

    def test_each_paragraph_wraps_on_its_own(self):
        self.assertEqual(
            _textflow.wrap("一二三四\n五六七八", self.width_of(3), 14, 400, hard_breaks=True),
            ["一二三", "四", "五六七", "八"])

    def test_max_content_is_the_widest_paragraph(self):
        wide = _textflow.max_content("一二三四", 14, 400)
        self.assertEqual(_textflow.max_content("一\n一二三四\n一二", 14, 400, hard_breaks=True),
                         wide)
        self.assertEqual(_textflow.max_content("一二三四", 14, 400), wide)


if __name__ == "__main__":
    unittest.main()
