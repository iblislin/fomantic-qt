# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.search: the local search, the results layout and the module's key and focus rules."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fomantic_qt import search
from harness import qt_driver
from tests.qt_cleanup import QtCleanup

SOURCE = [{"title": "Argentina", "description": "Buenos Aires"},
          {"title": "Armenia", "description": "Yerevan"},
          {"title": "Canada", "description": "Ottawa"},
          {"title": "Australia", "description": "Canberra"},
          {"title": "Spain", "description": "Madrid"}]
CATEGORIES = [{"category": "Countries", "title": "Argentina", "description": "Buenos Aires"},
              {"category": "Cities", "title": "Paris", "description": "France"},
              {"category": "Cities", "title": "Canberra", "description": "Australia"}]


def titles(results):
    return [r["title"] for r in results]


def make(source=SOURCE, **kw):
    qt_driver.app()
    kw.setdefault("search_delay", 0)
    w = search.Search(source, **kw)
    w.show()
    w.activateWindow()    # a prompt only has focus in the active window
    QApplication.processEvents()
    return w


def finish(w):
    for _ in range(6):
        for a in w.tracks():
            if a.state().name == "Running" and a.loopCount() >= 0:
                a.setCurrentTime(a.duration())


def type_text(w, text):
    w.focus_prompt()
    QTest.keyClicks(w.field, text)


def key(w, k):
    QTest.keyClick(w.field, k)


class LocalSearch(unittest.TestCase):
    def test_a_word_beginning_with_the_term_comes_first(self):
        # 'ar': Argentina and Armenia begin with it; Spain's 'Madrid' only contains it
        src = SOURCE + [{"title": "Spain", "description": "Barcelona"}]
        got = titles(search.search_object("ar", src))
        self.assertEqual(got[:2], ["Argentina", "Armenia"])
        self.assertEqual(got[2:], ["Spain"])       # only Barcelona contains it

    def test_the_term_is_matched_anywhere_and_without_case(self):
        self.assertEqual(titles(search.search_object("ANA", SOURCE)), ["Canada"])
        self.assertEqual(titles(search.search_object("can", SOURCE)), ["Canada", "Australia"])

    def test_an_entry_is_listed_once(self):
        both = [{"title": "Canada", "description": "Canada"}]
        self.assertEqual(len(search.search_object("can", both)), 1)

    def test_a_term_with_regexp_characters_is_literal(self):
        src = [{"title": "C++ (language)", "description": "x"}]
        self.assertEqual(len(search.search_object("c++", src)), 1)
        self.assertEqual(len(search.search_object("(lang", src)), 1)
        self.assertEqual(search.search_object(".*", src), [])

    def test_numbers_are_searched_as_text(self):
        src = [{"title": "x", "id": 42}]
        self.assertEqual(len(search.search_object("42", src)), 1)

    def test_nothing_matches(self):
        self.assertEqual(search.search_object("zz", SOURCE), [])


class Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def entries(self, term, src=SOURCE):
        return search.entries_for(search.search_object(term, src))

    def test_the_numbers_chromium_gives(self):
        lay = search.layout_results(self.entries("ar"))
        self.assertEqual(lay.width, 252.0)
        # 1 + (24 + 18.609375 - 2 + 17.28125 + 1) + (24 + ... + 0) + 1
        self.assertAlmostEqual(lay.rows[0].rect.height(), 58.890625)
        self.assertAlmostEqual(lay.rows[1].rect.height(), 57.890625)   # the last has no divider
        self.assertAlmostEqual(lay.height, 118.78125)

    def test_a_fluid_box_is_as_wide_as_the_search(self):
        self.assertEqual(search.layout_results(self.entries("ar"), fluid_width=388.0).width, 388.0)

    def test_the_empty_message(self):
        lay = search.layout_results([])
        self.assertEqual((lay.rows[0].kind, lay.height), ("message", 73.5))   # 14 + 20 + 3.5 + 20 + 14, borders

    def test_category_names_widen_the_name_column_as_the_table_layout_does(self):
        entries = search.entries_for(search.search_object("ar", CATEGORIES))
        lay = search.layout_results(entries, "category")
        self.assertEqual(lay.width, 392.0)
        self.assertAlmostEqual(lay.rows[0].name_rect.width(), 96.05, places=1)   # Chromium: 96.047

    def test_a_long_category_name_keeps_its_own_width(self):
        src = [{"category": "A much longer name", "title": "Argentina", "description": "x"}]
        lay = search.layout_results(search.entries_for(src), "category")
        self.assertAlmostEqual(lay.rows[0].name_rect.width(), 126 + 28, places=0)

    def test_the_last_result_of_a_category_has_no_divider(self):
        entries = search.entries_for(search.search_object("a", CATEGORIES))
        lay = search.layout_results(entries, "category")
        for cat in lay.rows:
            self.assertFalse(cat.children[-1].border_bottom)


class Cascade(unittest.TestCase):
    def test_result_states(self):
        self.assertEqual(search.resolve_result().background.alpha(), 0)
        self.assertEqual(search.resolve_result(hover=True).background.name(), "#f9fafb")
        a = search.resolve_result(hover=True, active=True)
        self.assertEqual((a.background.name(), a.description_color.alphaF() > 0.8), ("#f3f4f5", True))

    def test_the_focused_prompt_takes_the_inputs_colours(self):
        self.assertEqual(search.resolve_prompt(True).border_color.name(), "#85b7d9")
        self.assertEqual(search.resolve_prompt().border_color.alphaF() < 0.2, True)
        self.assertEqual(search.resolve_prompt(True).icon_opacity, 1.0)


class Behaviour(QtCleanup, unittest.TestCase):
    def test_the_results_of_the_old_terms_are_dropped(self):
        w = make()
        for i in range(search._CACHE_TERMS + 5):
            w.set_value(f"ar{i}")
            w.query()
            w.set_value("ar")           # a term that is asked again stays
            w.query()
        self.assertEqual(len(w._cache), search._CACHE_TERMS)
        self.assertIn("ar", w._cache)
        self.assertNotIn("ar0", w._cache)
        self.assertEqual(w.result_count(), 2)
        w.close()

    def test_typing_waits_for_the_search_delay(self):
        qt_driver.app()
        w = make(search_delay=40)
        type_text(w, "ar")
        self.assertFalse(w.is_visible_results())
        QTest.qWait(120)
        QApplication.processEvents()
        self.assertTrue(w.is_visible_results())
        w.close()

    def test_a_query_below_the_minimum_hides_the_box(self):
        w = make()
        type_text(w, "ar")
        finish(w)
        self.assertTrue(w.is_visible_results())
        key(w, Qt.Key.Key_Backspace)
        key(w, Qt.Key.Key_Backspace)
        finish(w)
        self.assertFalse(w.is_visible_results())
        w.close()

    def test_keys(self):
        w = make()
        type_text(w, "ar")
        finish(w)
        self.assertEqual((w.result_count(), w.active_index()), (2, -1))
        key(w, Qt.Key.Key_Up)
        self.assertEqual(w.active_index(), -1)            # Up with none active does nothing
        for expect in (0, 1, 1):
            key(w, Qt.Key.Key_Down)
            self.assertEqual(w.active_index(), expect)     # no wrap at the end
        key(w, Qt.Key.Key_Up)
        key(w, Qt.Key.Key_Up)
        self.assertEqual(w.active_index(), 0)              # nor at the start
        w.close()

    def test_enter_selects_the_active_result(self):
        w = make()
        got = []
        w.selected.connect(lambda r: got.append(r["title"]))
        type_text(w, "ar")
        finish(w)
        key(w, Qt.Key.Key_Down)
        key(w, Qt.Key.Key_Down)
        key(w, Qt.Key.Key_Return)
        self.assertEqual((got, w.value()), (["Armenia"], "Armenia"))
        self.assertTrue(w.is_animating())                  # sliding out
        self.assertTrue(w.is_focused())                    # the prompt keeps focus
        finish(w)
        self.assertFalse(w.is_visible_results())
        w.close()

    def test_enter_with_the_box_closed_queries_at_once(self):
        w = make()
        queries = []
        w.queried.connect(queries.append)
        w.focus_prompt()
        w.set_value("can")            # programmatic: no `input` event, so no query
        self.assertEqual(queries, [])
        key(w, Qt.Key.Key_Return)
        self.assertEqual(queries, ["can"])
        self.assertEqual(w.result_count(), 2)
        w.close()

    def test_escape_hides_and_keeps_it_hidden_until_blur(self):
        w = make()
        type_text(w, "ar")
        finish(w)
        key(w, Qt.Key.Key_Escape)
        finish(w)
        self.assertFalse(w.is_visible_results())
        QTest.keyClicks(w.field, "m")
        self.assertEqual(w.result_count(), 1)             # queried (Armenia)...
        self.assertFalse(w.is_visible_results())          # ...but not shown
        key(w, Qt.Key.Key_Escape)                         # closed: Escape blurs the prompt
        self.assertFalse(w.is_focused())
        # the module blurs first and sets `resultsDismissed` after, so it stays set: focusing
        # queries (searchOnFocus) but shows nothing, until the next blur
        w.focus_prompt()
        self.assertFalse(w.is_visible_results())
        self.assertEqual(w.result_count(), 1)
        w.field.clearFocus()
        w.focus_prompt()
        self.assertTrue(w.is_visible_results())
        w.close()

    def test_focusing_a_prompt_with_text_queries_again_and_loses_the_active_mark(self):
        w = make()
        type_text(w, "ar")
        finish(w)
        key(w, Qt.Key.Key_Down)
        self.assertEqual(w.active_index(), 0)
        w.field.clearFocus()
        QTest.qWait(30)
        finish(w)
        self.assertFalse(w.is_visible_results())
        w.focus_prompt()
        self.assertTrue(w.is_visible_results())
        self.assertEqual(w.active_index(), -1)            # the results were rendered again
        w.close()

    def test_a_click_on_a_result_selects_it(self):
        w = make()
        got = []
        w.selected.connect(lambda r: got.append(r["title"]))
        type_text(w, "ar")
        finish(w)
        panel = w._panel
        c = w._panel.layout_.results[1].rect.translated(panel.box().topLeft()).center()
        pt = QPoint(round(c.x()), round(c.y()))
        QTest.mouseClick(panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt)
        self.assertEqual((got, w.value(), w.is_focused()), (["Armenia"], "Armenia", False))
        w.close()

    def test_nothing_found_shows_the_message(self):
        w = make()
        type_text(w, "zz")
        finish(w)
        self.assertEqual((w.message_shown(), w.result_count(), w.is_visible_results()),
                         (True, 0, True))
        w.close()

    def test_max_results(self):
        src = [{"title": f"item {i}"} for i in range(12)]
        w = make(src, max_results=7)
        type_text(w, "item")
        self.assertEqual(w.result_count(), 7)
        w.close()

    def test_category_results_are_grouped_and_the_active_category_follows(self):
        w = make(CATEGORIES, kind="category")
        type_text(w, "ar")
        finish(w)
        self.assertEqual(w.result_count(), 2)
        key(w, Qt.Key.Key_Down)
        self.assertEqual(w.category_active(), ["Countries"])
        key(w, Qt.Key.Key_Down)
        self.assertEqual(w.category_active(), ["Cities"])
        w.close()

    def test_the_results_box_is_placed_below_the_prompt_with_the_distance(self):
        w = make()
        type_text(w, "ar")
        rb = w.results_box()
        self.assertEqual((rb.x(), rb.y()), (0.0, w.box_rect().bottom() + 7.0))
        w.close()

    def test_the_loading_ring_replaces_the_glyph_and_spins_over_0_6s(self):
        w = make()
        w.set_loading(True)
        self.assertEqual((w.state(), w._spin.duration(), w.ring_width()), ("loading", 600, 2.0))
        w._spin.pause()
        w._spin.setCurrentTime(150)
        a, b, c, d, *_ = (float(v) for v in w.spin_css()[7:-1].split(","))
        self.assertAlmostEqual(a, 0.0, places=2)     # a quarter turn (linear: the spline is
        self.assertAlmostEqual(b, 1.0, places=2)     # a Bezier, so not exact to the digit)
        w.close()

    def test_the_loading_ring_is_covered_by_the_icons_opacity(self):
        # the ring is the icon's ::before / ::after, so `.ui.icon.input > i.icon { opacity: .5 }`
        # fades the whole of it: the track is 0.1 x 0.5 black and the arc 0.87 x 0.5 over it
        w = make()
        w.set_loading(True)
        w._spin.pause()
        w._spin.setCurrentTime(0)
        img = w.grab().toImage()
        ring = w.ring_rect()
        top = img.pixelColor(round(ring.center().x()), round(ring.top()) + 1).red()
        bottom = img.pixelColor(round(ring.center().x()), round(ring.bottom()) - 2).red()
        self.assertAlmostEqual(top, 255 * (1 - 0.1 * 0.5) * (1 - 0.87 * 0.5), delta=3)
        self.assertAlmostEqual(bottom, 255 * (1 - 0.1 * 0.5), delta=2)
        w.close()

    def test_unknown_type_is_refused(self):
        qt_driver.app()
        with self.assertRaises(ValueError):
            search.Search(SOURCE, kind="mini")


if __name__ == "__main__":
    unittest.main()
