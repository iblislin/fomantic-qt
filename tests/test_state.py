# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.state: state.js's rules on a button, and the toggle button's look."""

import unittest

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fomantic_qt import state, tokens
from fomantic_qt.button import Button, resolve_style
from harness import qt_driver
from harness.components import state as harness_state
from tests.qt_cleanup import QtCleanup


def make(label="Follow", toggle=False, **kw):
    qt_driver.app()
    b = state.StateButton(label, toggle=toggle)
    s = state.State(b, **kw)
    b.resize(b.sizeHint())
    return b, s


def enter(b):
    QApplication.sendEvent(b, QEvent(QEvent.Type.Enter))


def leave(b):
    QApplication.sendEvent(b, QEvent(QEvent.Type.Leave))


class Toggling(QtCleanup):
    def test_a_click_toggles_active_and_the_text(self):
        b, s = make(text={"inactive": "Follow", "active": "Following"})
        b.click()
        self.assertTrue(b.active)
        self.assertEqual(b.text(), "Following")
        b.click()
        self.assertFalse(b.active)
        self.assertEqual(b.text(), "Follow")

    def test_signals_follow_the_module_callbacks(self):
        b, s = make()
        got = []
        s.activated.connect(lambda: got.append("on"))
        s.deactivated.connect(lambda: got.append("off"))
        s.changed.connect(lambda: got.append("changed"))
        b.click()
        b.click()
        self.assertEqual(got, ["on", "changed", "off", "changed"])

    def test_a_disabled_button_does_not_toggle_even_called_directly(self):
        b, s = make()
        b.setEnabled(False)
        s.toggle_state()
        self.assertFalse(b.active)

    def test_disallowing_active_stops_the_toggle(self):
        b, s = make()
        s.disallow("active")
        b.click()
        self.assertFalse(b.active)
        s.allow("active")
        b.click()
        self.assertTrue(b.active)

    def test_activate_and_deactivate_skip_the_enabled_check_and_the_signal(self):
        b, s = make()
        got = []
        s.changed.connect(lambda: got.append("changed"))
        b.setEnabled(False)
        s.activate()
        self.assertTrue(b.active)
        s.deactivate()
        self.assertFalse(b.active)
        self.assertEqual(got, [])

    def test_a_veto_blocks_the_change_but_not_on_change(self):
        b, s = make(activate_test=lambda: False)
        changes = []
        s.changed.connect(lambda: changes.append(1))
        b.click()
        self.assertFalse(b.active)
        self.assertEqual(changes, [1])

    def test_a_deactivate_veto_keeps_it_active(self):
        b, s = make(deactivate_test=lambda: False)
        b.click()
        b.click()
        self.assertTrue(b.active)

    def test_set_and_remove_state(self):
        b, s = make()
        s.set_state("active")
        self.assertTrue(b.active)
        s.remove_state("active")
        self.assertFalse(b.active)
        s.set_state("disabled")
        self.assertFalse(b.isEnabled())
        s.remove_state("disabled")
        self.assertTrue(b.isEnabled())
        s.disallow("active")
        s.set_state("active")
        self.assertFalse(b.active)

    def test_a_state_without_a_look_is_refused_not_silently_ignored(self):
        b, s = make()
        with self.assertRaises(NotImplementedError):
            s.set_state("loading")
        with self.assertRaises(ValueError):
            s.set_state("sparkly")

    def test_unknown_text_setting_is_an_error(self):
        qt_driver.app()
        with self.assertRaises(ValueError):
            state.State(Button("x"), {"hovr": "typo"})


class Texts(QtCleanup):
    def test_enter_shows_the_hover_text_and_leave_restores(self):
        b, s = make(text={"hover": "Hover", "inactive": "Follow", "active": "Following"})
        enter(b)
        self.assertEqual(b.text(), "Hover")
        leave(b)
        self.assertEqual(b.text(), "Follow")

    def test_activate_and_deactivate_texts_name_the_change_a_click_makes(self):
        b, s = make(text={"activate": "Follow?", "deactivate": "Unfollow?",
                          "inactive": "Follow", "active": "Following"})
        enter(b)
        self.assertEqual(b.text(), "Follow?")
        b.click()
        self.assertEqual(b.text(), "Following")     # no second mouseenter
        leave(b)
        enter(b)
        self.assertEqual(b.text(), "Unfollow?")

    def test_hover_beats_activate(self):
        b, s = make(text={"hover": "H", "activate": "A"})
        enter(b)
        self.assertEqual(b.text(), "H")

    def test_no_text_changes_on_a_disabled_button(self):
        b, s = make(text={"hover": "Hover", "inactive": "Follow", "disabled": "Nope"})
        b.setEnabled(False)
        enter(b)
        self.assertEqual(b.text(), "Follow")
        leave(b)
        self.assertEqual(b.text(), "Follow")

    def test_a_hover_only_button_keeps_the_hover_text_after_leaving(self):
        # state.js restores the LAST text it set when active / inactive are unset.
        b, s = make(text={"hover": "Hover"})
        enter(b)
        leave(b)
        self.assertEqual(b.text(), "Hover")

    def test_an_active_button_with_no_active_text_gets_the_inactive_one(self):
        b, s = make(text={"inactive": "Off"})
        b.click()
        self.assertTrue(b.active)
        self.assertEqual(b.text(), "Follow")        # nothing was set on activate
        leave(b)
        self.assertEqual(b.text(), "Off")           # reset falls through to inactive

    def test_stored_text_seeds_the_restore_until_the_module_sets_one(self):
        b, s = make(stored_text="Remembered")
        leave(b)
        self.assertEqual(b.text(), "Remembered")

    def test_update_text_ignores_empty_and_unchanged_text(self):
        b, s = make()
        got = []
        s.textChanged.connect(got.append)
        s.update_text(False)
        s.update_text("")
        s.update_text("Follow")
        self.assertEqual(got, [])
        s.update_text("Other")
        self.assertEqual(got, ["Other"])

    def test_text_change_updates_the_size_hint(self):
        b, s = make(text={"active": "A much longer label"})
        before = b.sizeHint().width()
        b.click()
        self.assertGreater(b.sizeHint().width(), before)

    def test_flash_text_restores_after_the_duration(self):
        b, s = make()
        done = []
        s.flash_text("Saved!", 40, lambda: done.append(1))
        self.assertEqual(b.text(), "Saved!")
        QTest.qWait(150)
        self.assertEqual(b.text(), "Follow")
        self.assertEqual(done, [1])

    def test_flash_text_defaults(self):
        b, s = make(text={"flash": "Flash"})
        s.flash_duration = 30
        s.flash_text()
        self.assertEqual(b.text(), "Flash")
        QTest.qWait(120)
        self.assertEqual(b.text(), "Follow")
        self.assertEqual(state.FLASH_DURATION_MS, 1000)


class Sync(QtCleanup):
    def test_a_toggle_syncs_the_group_without_their_on_change(self):
        qt_driver.app()
        (a, sa), (b, sb) = make("A"), make("B")
        state.sync(sa, sb)
        changes = []
        sb.changed.connect(lambda: changes.append(1))
        a.click()
        self.assertTrue(a.active and b.active)
        a.click()
        self.assertFalse(a.active or b.active)
        self.assertEqual(changes, [])

    def test_without_a_group_nothing_is_synced(self):
        (a, sa), (b, sb) = make("A"), make("B")
        a.click()
        self.assertTrue(a.active)
        self.assertFalse(b.active)


class ToggleLook(QtCleanup):
    GREEN, GREEN_HOVER = "#21ba45", "#16ab39"

    def bg(self, b):
        return b.style_now().background.name()

    def test_an_inactive_toggle_looks_like_a_default_button(self):
        b, _ = make(toggle=True)
        self.assertEqual(b.style_now().background, resolve_style("default", "default").background)

    def test_an_active_toggle_is_green_and_darker_green_hovered(self):
        b, _ = make(toggle=True)
        b.set_active(True)
        self.assertEqual(self.bg(b), self.GREEN)
        enter(b)
        self.assertEqual(self.bg(b), self.GREEN_HOVER)
        self.assertEqual(b.style_now().color.name(), "#ffffff")

    def test_focus_and_pressing_without_a_hover_do_not_change_the_toggle(self):
        b, _ = make(toggle=True)
        b.set_active(True)
        self.shown(b)
        b.activateWindow()
        QApplication.processEvents()
        qt_driver.focus(b)
        QApplication.processEvents()
        self.assertEqual(b.state(), "focus")
        self.assertEqual(self.bg(b), self.GREEN)
        qt_driver.press(b)
        self.assertEqual(b.state(), "active")
        self.assertEqual(self.bg(b), self.GREEN)
        QTest.mouseRelease(b, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           QPoint(b.width() + 50, b.height() + 50))

    def test_an_active_plain_button_keeps_the_buttons_selected_look(self):
        b, _ = make(toggle=False)
        b.set_active(True)
        self.assertEqual(b.style_now().background, resolve_style("default", "default", True).background)

    def test_a_disabled_active_toggle_is_dimmed(self):
        b, _ = make(toggle=True)
        b.set_active(True)
        b.setEnabled(False)
        self.assertEqual(self.bg(b), self.GREEN)
        self.assertEqual(b.style_now().opacity, 0.45)

    def test_token_table_agrees_with_the_button_scope(self):
        # the toggle's four variables, resolved by lessc in tier 1; here only that the
        # library reads them from its own table
        self.assertEqual(set(state.TOKENS), {"toggleColor", "toggleBackgroundColor",
                                             "toggleHoverColor", "toggleHoverBackgroundColor"})
        self.assertEqual(state.all_tokens()["activeColor"], tokens.TOKENS["activeColor"])


class HarnessModule(unittest.TestCase):
    def test_split_state(self):
        split = harness_state.split_state
        self.assertEqual(split("on"), (True, "default"))
        self.assertEqual(split("on-hover"), (True, "hover"))
        self.assertEqual(split("active"), (False, "active"))
        self.assertEqual(split("disabled"), (False, "disabled"))

    def test_entering_on_is_an_idempotent_real_click(self):
        c = harness_state.COMPONENT
        bs = c.browser_state("on-focus")
        self.assertIn("el.click()", bs.enter_js)
        self.assertIn("!el.classList.contains('active')", bs.enter_js)
        self.assertIn("el.classList.contains('active')", bs.leave_js)
        self.assertEqual(bs.force, ((None, ("focus",)),))
        self.assertEqual(c.browser_state("on").force, ())
        self.assertEqual(c.browser_state("hover").enter_js, "")

    def test_the_sync_pair_is_one_jquery_set(self):
        js = harness_state.COMPONENT.init_js
        self.assertIn("$('#st-a, #st-b').state({ sync: true", js)
        self.assertEqual(js.count("sync: true"), 1)

    def test_qt_state_names_the_composite_state(self):
        qt_driver.app()
        c = harness_state.COMPONENT
        b, _ = make()
        self.assertEqual(c.qt_state(b), "default")
        b.set_active(True)
        self.assertEqual(c.qt_state(b), "on")
        enter(b)
        self.assertEqual(c.qt_state(b), "on-hover")
        b.setEnabled(False)
        self.assertEqual(c.qt_state(b), "disabled")


if __name__ == "__main__":
    unittest.main()
