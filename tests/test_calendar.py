# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.calendar: calendar.js's date arithmetic, formats and cell rules (no Qt), the table
layout of table.css / calendar.css, and the inline and popup widgets."""

import unittest
from datetime import datetime

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt import calendar as cal
from fomantic_qt.calendar import CalendarModel, Options

TODAY = datetime(2026, 12, 6, 10, 30)


def model(**kw) -> CalendarModel:
    kw.setdefault("type", "date")
    date = kw.pop("date", datetime(2026, 12, 15))
    return CalendarModel(Options(today=lambda: TODAY, **kw), date)


class FormatTest(unittest.TestCase):
    def test_the_token_language(self):
        d = datetime(2026, 12, 6, 14, 5)
        self.assertEqual(cal.format_date("MMMM D, YYYY h:mm A", d), "December 6, 2026 2:05 PM")
        self.assertEqual(cal.format_date("YYYY-MM-DD HH:mm", d), "2026-12-06 14:05")
        self.assertEqual(cal.format_date("ddd, MMM D", d), "Sun, Dec 6")
        self.assertEqual(cal.format_date("h:mm A", datetime(2026, 1, 1, 0, 0)), "12:00 AM")
        self.assertEqual(cal.format_date("D", datetime(2026, 1, 22)), "22")
        self.assertEqual(cal.format_date("MMMM", None), "")

    def test_parse(self):
        self.assertEqual(cal.parse_date("December 15, 2026"), datetime(2026, 12, 15))
        self.assertEqual(cal.parse_date("Dec 15, 2026 2:30 PM"), datetime(2026, 12, 15, 14, 30))
        self.assertEqual(cal.parse_date("12/25/2026"), datetime(2026, 12, 25))
        self.assertEqual(cal.parse_date("2026-12-25"), datetime(2026, 12, 25))
        self.assertIsNone(cal.parse_date("not a date"))
        self.assertIsNone(cal.parse_date("2/30/2026"))
        self.assertIsNone(cal.parse_date(""))


class GridTest(unittest.TestCase):
    def test_the_day_view_has_six_rows_with_the_neighbouring_months_disabled(self):
        g = model().build()
        self.assertEqual((g.header, g.columns, len(g.rows), g.day_names),
                         ("December 2026", 7, 6, list("SMTWTFS")))
        self.assertEqual([c.text for c in g.rows[0]], ["29", "30", "1", "2", "3", "4", "5"])
        self.assertEqual([c.adjacent for c in g.rows[0]], [True, True] + [False] * 5)
        self.assertTrue(all(c.disabled for c in g.rows[0][:2]))
        self.assertEqual([c.text for c in g.rows[5]], ["3", "4", "5", "6", "7", "8", "9"])

    def test_today_and_the_selected_and_focused_days(self):
        g = model().build()
        cells = [c for r in g.rows for c in r]
        self.assertEqual([c.text for c in cells if c.today], ["6"])
        self.assertEqual([c.text for c in cells if c.active], ["15"])
        self.assertEqual([c.text for c in cells if c.focus], ["15"])

    def test_first_day_of_week_and_variable_height(self):
        g = model(first_day_of_week=1, constant_height=False).build()
        self.assertEqual(g.day_names, list("MTWTFSS"))
        self.assertEqual(len(g.rows), 5)
        self.assertEqual([c.text for c in g.rows[0]], ["30", "1", "2", "3", "4", "5", "6"])

    def test_month_year_hour_and_minute_views(self):
        m = model(type="datetime", date=datetime(2026, 12, 15, 14, 30))
        m.set_mode("month")
        g = m.build()
        self.assertEqual((g.header, len(g.rows), g.columns), ("2026", 4, 3))
        self.assertEqual([c.text for c in g.rows[3]], ["Oct", "Nov", "Dec"])
        self.assertTrue(g.rows[3][2].active and g.rows[3][2].today)
        m.set_mode("year")
        g = m.build()
        self.assertEqual((g.header, g.rows[0][0].text, g.rows[3][2].text), ("2021 - 2032", "2021",
                                                                              "2032"))
        m.set_mode("hour")
        g = m.build()
        # the year view normalised the focus date to its cell (1 December), as the module does
        self.assertEqual((g.header, len(g.rows), g.columns), ("December 1, 2026", 6, 4))
        self.assertEqual([c.text for c in g.rows[3]], ["12:00 PM", "1:00 PM", "2:00 PM", "3:00 PM"])
        self.assertFalse(any(c.today for r in g.rows for c in r))     # no today in time views
        m2 = model(type="datetime", date=datetime(2026, 12, 15, 14, 30), start_mode="hour")
        g = m2.build()
        self.assertEqual((g.header, g.rows[3][2].text, g.rows[3][2].active),
                         ("December 15, 2026", "2:00 PM", True))
        m2.set_mode("minute")
        g = m2.build()
        self.assertEqual((len(g.rows), g.columns, g.rows[2][0].text), (4, 3, "2:30 PM"))

    def test_24_hour_cells(self):
        m = model(type="datetime", start_mode="hour", cell_time="HH:mm")
        self.assertEqual([c.text for c in m.build().rows[3]], ["12:00", "13:00", "14:00", "15:00"])

    def test_min_and_max_disable_cells_and_chevrons(self):
        m = model(min_date=datetime(2026, 12, 3), max_date=datetime(2026, 12, 26))
        g = m.build()
        dis = [c.text for r in g.rows for c in r if c.disabled and not c.adjacent]
        self.assertEqual(dis, ["1", "2", "27", "28", "29", "30", "31"])
        self.assertTrue(g.prev_disabled and g.next_disabled)
        m2 = model(min_date=datetime(2026, 11, 20))
        self.assertFalse(m2.build().prev_disabled)

    def test_disabled_days_of_week(self):
        m = model(disabled_days_of_week=(0, 6))
        self.assertTrue(all(c.disabled for r in m.build().rows for c in r if c.col in (0, 6)))


class BehaviourTest(unittest.TestCase):
    def test_a_date_calendar_is_complete_on_a_day(self):
        m = model()
        g = m.build()
        self.assertTrue(m.click_cell(g.rows[3][3]))
        self.assertEqual(m.date, datetime(2026, 12, 23))

    def test_disabled_cells_do_nothing(self):
        m = model()
        self.assertFalse(m.click_cell(m.build().rows[0][0]))
        self.assertEqual(m.date, datetime(2026, 12, 15))

    def test_a_datetime_calendar_goes_day_hour_minute(self):
        m = model(type="datetime", date=None)
        m.set_mode("day")
        self.assertIsNone(m.date)
        self.assertFalse(m.click_cell(m.build().rows[3][3]))
        # the cells carry the time of day of the date the table is built around (now, 10:30)
        self.assertEqual((m.mode, m.date, m.focus_date),
                         ("hour", None, datetime(2026, 12, 23, 10, 30)))
        self.assertFalse(m.click_cell(m.build().rows[0][1]))
        self.assertEqual((m.mode, m.date), ("minute", datetime(2026, 12, 23, 1, 0)))
        self.assertTrue(m.click_cell(m.build().rows[0][2]))
        self.assertEqual(m.date, datetime(2026, 12, 23, 1, 10))

    def test_header_clicks_go_up_the_modes(self):
        m = model()
        modes = []
        for _ in range(3):
            m.click_title()
            modes.append(m.mode)
        self.assertEqual(modes, ["month", "year", "day"])

    def test_chevrons_move_the_focus_date_a_page(self):
        m = model()
        m.click_next()
        self.assertEqual(m.build().header, "January 2027")
        m.click_prev()
        m.click_prev()
        self.assertEqual(m.build().header, "November 2026")
        m.set_mode("year")
        m.click_next()
        self.assertEqual(m.build().header, "2031 - 2042")

    def test_hovering_a_cell_moves_the_focus_date_but_not_the_table(self):
        m = model()
        m.build()
        m.set_focus_date(datetime(2027, 1, 1), refresh=False)
        self.assertEqual(m.build().header, "December 2026")
        m.set_focus_date(datetime(2027, 1, 2))
        self.assertEqual(m.build().header, "January 2027")

    def test_arrows_enter_and_the_range(self):
        m = model(min_date=datetime(2026, 12, 3), max_date=datetime(2026, 12, 26),
                  date=datetime(2026, 12, 4))
        m.key("Up")
        self.assertEqual(m.focus_date, datetime(2026, 12, 4))     # Nov 27 is out of range
        m.key("Down")
        m.key("Right")
        self.assertEqual(m.focus_date, datetime(2026, 12, 12))
        self.assertEqual(m.key("Enter"), "selected")
        self.assertEqual(m.date, datetime(2026, 12, 12))
        m.set_mode("month")
        m.key("Down")
        self.assertEqual(m.focus_date.month, 12)                  # March 2027 is out of range

    def test_clearing_and_clamping(self):
        m = model(min_date=datetime(2026, 12, 3))
        m.set_date(datetime(2026, 11, 1))
        self.assertEqual(m.date, datetime(2026, 12, 3))
        m.clear()
        self.assertIsNone(m.date)

    def test_time_gap_tables(self):
        m = model(type="datetime", min_time_gap=15, start_mode="minute")
        g = m.build()
        self.assertEqual((len(g.rows), g.columns), (2, 2))
        self.assertEqual([c.text for r in g.rows for c in r], ["12:00 AM", "12:15 AM", "12:30 AM",
                                                                "12:45 AM"])


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_the_table_is_as_high_as_chromium_lays_it_out(self):
        m = model(type="datetime")
        heights = {}
        for mode in ("day", "month", "year", "hour", "minute"):
            m.set_mode(mode)
            lay = cal.layout(m.build(), 0.0)
            heights[mode] = (lay.width, lay.height)
        self.assertEqual(heights, {"day": (252.0, 272.984375), "month": (210.0, 176.0),
                                   "year": (210.0, 176.0), "hour": (280.0, 246.0),
                                   "minute": (210.0, 176.0)})

    def test_columns_share_the_width_and_the_chevron_boxes_are_a_seventh(self):
        lay = cal.layout(model().build(), 468.0)
        self.assertAlmostEqual(lay.col_w, 466 / 7)
        self.assertAlmostEqual(lay.prev_box.width(), 466 / 7, places=3)
        self.assertEqual(lay.next_box.right(), 467.0)

    def test_hit_testing(self):
        view = cal.CalendarView(model())
        lay = cal.layout(view.grid(), 252.0)
        self.assertEqual(view.hit(lay.cells[2][2].center(), 252.0)[1].text, "15")
        self.assertEqual(view.hit(lay.prev_box.center(), 252.0), ("prev",))
        self.assertEqual(view.hit(QPointF(126, 18), 252.0), ("title",))
        self.assertIsNone(view.hit(QPointF(60, 18), 252.0))


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        self.win = QWidget()
        self.win.resize(500, 500)
        self.win.show()
        self.win.activateWindow()
        QApplication.processEvents()

    def tearDown(self):
        self.win.close()

    def finish(self, field):
        for a in field.animations():
            a.setCurrentTime(a.duration())
            a.stop()
        QApplication.processEvents()

    def test_an_inline_calendar_selects_with_a_click_and_moves_with_keys(self):
        c = cal.Calendar(Options(type="date", today=lambda: TODAY), datetime(2026, 12, 15),
                         self.win)
        c.resize(c.sizeHint())
        c.show()
        got = []
        c.changed.connect(lambda: got.append(c.model.date))
        lay = cal.layout(c.model.build(), float(c.width()))
        p = lay.cells[3][3].center()
        QTest.mouseClick(c, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(p.x()), round(p.y())))
        self.assertEqual(got, [datetime(2026, 12, 23)])
        QTest.keyClick(c, Qt.Key.Key_Right)
        QTest.keyClick(c, Qt.Key.Key_Return)
        self.assertEqual(c.model.date, datetime(2026, 12, 24))
        self.assertEqual(got[-1], datetime(2026, 12, 24))

    def test_the_popup_opens_on_a_click_and_closes_with_escape_and_a_selection(self):
        f = cal.CalendarField(Options(type="date", today=lambda: TODAY), datetime(2026, 12, 15),
                              parent=self.win)
        f.move(20, 20)
        f.show()
        QApplication.processEvents()
        self.assertEqual(f.input.field.text(), "December 15, 2026")
        QTest.mouseClick(f.input.field, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.assertEqual(f.popup.phase(), "in")
        self.assertEqual(f.popup.position(), "bottom left")
        self.finish(f)
        self.assertTrue(f.active())
        QTest.keyClick(f.input.field, Qt.Key.Key_Escape)
        self.finish(f)
        self.assertEqual(f.popup.phase(), "hidden")
        self.assertFalse(f.input.field.hasFocus())            # `onHidden` blurs the input
        QTest.mouseClick(f.input.field, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.finish(f)
        lay = cal.layout(f.model.build(), 0.0)
        p = lay.cells[3][3].center() + f.popup.table_origin()
        QTest.mouseClick(f.popup, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(p.x()), round(p.y())))
        self.finish(f)
        self.assertEqual((f.popup.phase(), f.input.field.text()), ("hidden", "December 23, 2026"))

    def test_the_popup_sits_ten_pixels_below_the_input_and_scales_in_over_200_ms(self):
        f = cal.CalendarField(Options(type="date", today=lambda: TODAY), datetime(2026, 12, 15),
                              parent=self.win)
        f.move(20, 20)
        f.show()
        f.show_popup()
        box = f.popup.geometry().adjusted(18, 18, -18, -18)
        self.assertEqual((box.x(), box.y() - f.input.geometry().bottom() - 20 - 1),
                         (20, 10))
        self.assertEqual([a.duration() for a in f.popup.animations()], [200])
        self.assertEqual(f.popup.frame_values()["transform"], "matrix(0.8, 0, 0, 0.8, 0, 0)")

    def test_typed_text_moves_the_selection(self):
        f = cal.CalendarField(Options(type="date", today=lambda: TODAY), None, parent=self.win)
        f.show()
        f.input.field.setFocus()
        QTest.keyClicks(f.input.field, "12/25/2026")
        self.assertEqual(f.model.date, datetime(2026, 12, 25))

    def test_a_click_outside_closes_the_popup(self):
        f = cal.CalendarField(Options(type="date", today=lambda: TODAY), datetime(2026, 12, 15),
                              parent=self.win)
        f.move(20, 20)
        f.resize(300, 340)
        f.show()
        f.show_popup()
        self.finish(f)
        QTest.mouseClick(f, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(290, 330))
        self.assertEqual(f.popup.phase(), "out")


if __name__ == "__main__":
    unittest.main()
