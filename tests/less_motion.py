# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A system that asks for less motion, for the tests of effects that must not care (#93)."""

from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessibilityHints, QGuiApplication


def asked_for():
    """A context in which the setting says "less motion" to everybody who reads it."""
    reduced = Qt.MotionPreference.ReducedMotion
    patch = mock.patch.object(QAccessibilityHints, "motionPreference", return_value=reduced)

    class Asked:
        def __enter__(self):
            patch.start()
            hints = QGuiApplication.styleHints()
            assert hints.accessibility().motionPreference() == reduced, "control: the patch is in force"
            hints.accessibility().motionPreferenceChanged.emit(reduced)

        def __exit__(self, *exc):
            patch.stop()

    return Asked()
