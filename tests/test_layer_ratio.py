# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Group opacity at the scale of the screen (#101): what a component paints into an image of its own, to fade it as
one, has the pixels of the screen, so the text does not lose its sharpness while it fades."""

from __future__ import annotations

import math
import sys
import unittest
from unittest import mock

import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import _pushable, message, modal
from fomantic_qt._box import draw_text, font
from fomantic_qt._painting import Layer, device_ratio
from harness import qt_driver, registry

RATIOS = (1.0, 1.25, 1.5, 1.75, 2.0, 3.0)


def array(image) -> np.ndarray:
    return np.asarray(image.convert("RGB"), dtype=float)


def halved(a: np.ndarray) -> np.ndarray:
    a = a[: a.shape[0] // 2 * 2, : a.shape[1] // 2 * 2]
    return a.reshape(a.shape[0] // 2, 2, a.shape[1] // 2, 2, 3).mean(axis=(1, 3))


class LayerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    @staticmethod
    def paint(p: QPainter) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QColor(20, 40, 160))
        p.setFont(font(14, 400))
        draw_text(p, QPointF(3.3, 20.0), "Fading text")
        p.fillRect(QRectF(4.5, 26.0, 60.0, 1.5), QColor(200, 30, 30))

    def picture(self, ratio: float, at: QPointF, layered: bool) -> QImage:
        img = QImage(round(120 * ratio), round(60 * ratio), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(ratio)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.translate(at)
        if layered:
            layer = Layer(p, QSize(100, 40))
            self.paint(layer.painter)
            layer.draw()
        else:
            self.paint(p)
        p.end()
        return img

    def test_a_layer_at_full_opacity_is_what_direct_painting_gives(self):
        """Also where the widget does not begin on a whole pixel of the screen: the end of a fade moves nothing."""
        for ratio in RATIOS:
            for at in (QPointF(0, 0), QPointF(3, 5), QPointF(7, 2)):
                with self.subTest(ratio=ratio, at=at):
                    direct, layered = self.picture(ratio, at, False), self.picture(ratio, at, True)
                    a, b = (np.frombuffer(i.constBits(), np.uint8).astype(int) for i in (direct, layered))
                    self.assertGreater(a.max(), 100)
                    self.assertLessEqual(abs(a - b).max(), 1)       # (8 bits of alpha, once more)


# component, specimen, state, ms into its transition (None: the state at rest)
CASES = (
    ("checkbox", "cb-checkbox-disabled", "disabled", None),
    ("dimmer", "dimmer-default", "active", 150.0),
    ("dropdown", "dd-disabled", "disabled", None),
    ("dropdown", "dd-selection", "open", 100.0),
    ("message", "message-close", "dismiss", 60.0),
    ("nag", "nag-blue", "default", None),
    ("popup", "pop-top", "visible", 60.0),
    ("shape", "sh-cube", "flip-up", 0.0),
    ("shape", "sh-cube", "flip-up", 120.0),
    ("slider", "sl-disabled", "disabled", None),
    ("toast", "ts-info", "shown", None),
)


class ComponentTest(unittest.TestCase):
    """The picture at the ratio 2 is nearer to the exact one (made at 8 and reduced) than the picture that has only
    the pixels of the ratio 1."""

    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def pictures(self, name: str, specimen: str, state: str, ms: float | None) -> dict[int, np.ndarray]:
        comp, out, real = registry.discover()[name], {}, qt_driver.Page.grab_widget
        for ratio in (1, 2, 8):
            with mock.patch.object(qt_driver.Page, "grab_widget",
                                   lambda page, i, rect=None, scale=1, r=ratio: real(page, i, rect, r)), \
                    mock.patch.object(type(comp), "probe_scales_for", lambda self, sid: ()):
                if ms is None:
                    m = qt_driver.capture_states(comp, [(specimen, state)])[specimen, state]
                else:
                    m = qt_driver.capture_transition(comp, specimen, state, [ms])[0]
            out[ratio] = array(m["image"])
        return out

    def test_each_component_is_sharp_while_it_fades(self):
        for case in CASES:
            with self.subTest(case):
                got = self.pictures(*case)
                exact = halved(halved(got[8]))
                h, w = (min(got[2].shape[k], exact.shape[k]) for k in (0, 1))
                enlarged = got[1].repeat(2, 0).repeat(2, 1)[:h, :w]
                error, coarse = (np.abs(x[:h, :w] - exact[:h, :w]).mean() for x in (got[2], enlarged))
                twice = halved(got[8]).repeat(2, 0).repeat(2, 1)
                detail = np.abs(got[8][: twice.shape[0], : twice.shape[1]] - twice).max()
                self.assertGreater(detail, 14.0, "the picture at 8 is itself an enlarged one")
                self.assertLess(error, 0.75 * coarse)


    def test_the_text_is_painted_with_the_pixels_of_the_screen(self):
        """(where something sharp lies beside the text, the picture as a whole does not show it)"""
        grab = qt_driver.Page.grab_widget
        for name, specimen, state, ms in CASES:
            if name in ("checkbox", "slider"):  # (no draw_text here; the test above looks at them)
                continue
            comp, module, ratios = registry.discover()[name], sys.modules[f"fomantic_qt.{name}"], set()
            real = module.draw_text

            def spy(p, *args, real=real, ratios=ratios):
                ratios.add(device_ratio(p))
                return real(p, *args)
            with self.subTest(name=name, state=state), \
                    mock.patch.object(type(comp), "probe_scales_for", lambda self, sid: ()), \
                    mock.patch.object(qt_driver.Page, "grab_widget",
                                      lambda page, i, rect=None, scale=1: self.only(module, spy, grab, page, i, rect)):
                if ms is None:
                    qt_driver.capture_states(comp, [(specimen, state)])
                else:
                    qt_driver.capture_transition(comp, specimen, state, [ms])
                self.assertEqual(ratios, {2.0})

    @staticmethod
    def only(module, spy, grab, page, i, rect):
        """The picture at the ratio 2, with the spy only while it is made (not while the window is shown)."""
        with mock.patch.object(module, "draw_text", spy):
            return grab(page, i, rect, 2)


class OtherWidgetsTest(unittest.TestCase):
    """Where the layer has a picture of other widgets, or only a colour under it."""

    def test_a_page_that_is_scaled_down_has_the_pixels_of_the_screen(self):
        self.check(_pushable, "sidebar", "sb-left-scale-down", "visible", 120.0)

    def test_the_dimmer_of_a_modal_has_the_pixels_of_the_screen(self):
        self.check(modal, "modal", "modal-tiny", "open", 60.0)

    def check(self, module, name: str, specimen: str, state: str, ms: float) -> None:
        qt_driver.app()
        comp, grab, made = registry.discover()[name], qt_driver.Page.grab_widget, []

        class Spy(Layer):
            def __init__(self, *args):
                super().__init__(*args)
                made.append(self._image.devicePixelRatio())

        def at_two(page, i, rect=None, scale=1):
            with mock.patch.object(module, "Layer", Spy):
                return grab(page, i, rect, 2)
        with mock.patch.object(qt_driver.Page, "grab_widget", at_two):
            qt_driver.capture_transition(comp, specimen, state, [ms])
        self.assertEqual(made, [2.0])


class ModalTest(unittest.TestCase):
    def test_the_picture_of_the_box_has_the_pixels_of_its_screen(self):
        qt_driver.app()
        host = QWidget()
        host.resize(600, 400)
        m = modal.Modal(host, "Header", "Text")
        m._begin("in")                                          # (this gives the box its size)
        for ratio in (1.0, 1.5, 2.0):
            with mock.patch.object(type(m._box), "devicePixelRatioF", lambda self, r=ratio: r):
                m._begin("in")
            box, shot = m._box.size(), m._snapshot
            self.assertEqual(shot.devicePixelRatio(), ratio)
            self.assertEqual((shot.width(), shot.height()),
                             (math.ceil(box.width() * ratio), math.ceil(box.height() * ratio)))
        m._stop_anims()
        host.deleteLater()


class EndOfAFadeTest(unittest.TestCase):
    def test_a_message_does_not_move_when_its_fade_ends(self):
        qt_driver.app()
        for ratio in RATIOS:
            m = message.Message("Header", "Text", icon="inbox", width=200)
            m.resize(m.sizeHint())
            shots = []
            for phase in ("visible", "out"):
                m._phase, m._fade_value = phase, 1.0
                img = QImage(QSize(260, 140) * ratio, QImage.Format.Format_ARGB32_Premultiplied)
                img.setDevicePixelRatio(ratio)
                img.fill(Qt.GlobalColor.white)
                m.render(img, QPoint(7, 5))
                shots.append(np.frombuffer(img.constBits(), np.uint8).astype(int))
            m.deleteLater()
            with self.subTest(ratio=ratio):
                self.assertLess(shots[0].min(), 100)
                self.assertLessEqual(abs(shots[0] - shots[1]).max(), 1)


if __name__ == "__main__":
    unittest.main()
