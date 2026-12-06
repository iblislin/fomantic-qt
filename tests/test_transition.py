# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.transition: the preset table against transition.css, the keyframe maths, the
module's class bookkeeping and queue, and what the graphics effect paints."""

import re
import unittest

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QWidget

from fomantic_qt import transition as T
from fomantic_qt.transition import IDENTITY, Keyframe, Xform
from harness import paths, qt_driver
from tests.qt_cleanup import QtCleanup


# -- reading transition.css ---------------------------------------------------------------

def _blocks(text: str, start: int) -> tuple[str, int]:
    """The text between the brace that follows ``start`` and its match; and the end index."""
    i = text.index("{", start)
    depth = 0
    for j in range(i, len(text)):
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        if depth == 0:
            return text[i + 1:j], j + 1
    raise ValueError("unbalanced braces")


def css_keyframes(css: str, name: str) -> list[Keyframe]:
    """``@keyframes name`` as Keyframes (one per percentage of a ``50%, 55%`` selector)."""
    body, _ = _blocks(css, css.index(f"@keyframes {name} "))
    out = []
    pos = 0
    while True:
        m = re.compile(r"\s*([\d.%,\s]+)\{").match(body, pos)
        if not m:
            break
        inner, pos = _blocks(body, m.start(1))
        props = dict(d.split(":", 1) for d in (x.strip() for x in inner.split(";")) if d)
        opacity = float(props["opacity"]) if "opacity" in props else None
        xform = parse_transform(props["transform"].strip()) if "transform" in props else None
        for sel in m.group(1).split(","):
            out.append(Keyframe(float(sel.strip().rstrip("%")) / 100.0, opacity, xform))
    return sorted(out, key=lambda k: k.offset)


def _len(v: str) -> tuple[float, float]:
    """'10%' -> (0, 10); '-25px' -> (-25, 0); '0' -> (0, 0)."""
    v = v.strip()
    if v.endswith("%"):
        return 0.0, float(v[:-1])
    return float(v[:-2] if v.endswith("px") else v), 0.0


def parse_transform(text: str) -> Xform:
    if text == "none":
        return IDENTITY
    m = re.fullmatch(r"(\w+)\(([^)]*)\)", text)
    fn, args = m.group(1), [a.strip() for a in m.group(2).split(",")]
    if fn == "scale":
        return Xform(sx=float(args[0]), sy=float(args[-1]))
    if fn == "scale3d":
        assert args[0] == args[1] == args[2], text
        return Xform(sx=float(args[0]), sy=float(args[0]))
    if fn == "scaleX":
        return Xform(sx=float(args[0]))
    if fn == "scaleY":
        return Xform(sy=float(args[0]))
    if fn == "translateX":
        px, pct = _len(args[0])
        return Xform(tx=px, tx_pct=pct)
    if fn == "translateY":
        px, pct = _len(args[0])
        return Xform(ty=px, ty_pct=pct)
    if fn == "translate3d":
        (tx, txp), (ty, typ) = _len(args[0]), _len(args[1])
        assert _len(args[2]) == (0.0, 0.0), text
        return Xform(tx=tx, ty=ty, tx_pct=txp, ty_pct=typ)
    raise ValueError(text)


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class PresetsMatchTheCss(unittest.TestCase):
    """Every keyframe of every ported preset equals the pinned transition.css."""

    @classmethod
    def setUpClass(cls):
        cls.css = (paths.FOMANTIC / "dist" / "components" / "transition.css").read_text()

    def test_the_reader_finds_what_it_should(self):
        # control: the parser on a keyframe set whose content is known, and on a name absent
        self.assertEqual(css_keyframes(self.css, "fadeIn"),
                         [Keyframe(0.0, 0.0, None), Keyframe(1.0, 1.0, None)])
        self.assertEqual([k.offset for k in css_keyframes(self.css, "flyOut")],
                         [0.2, 0.5, 0.55, 1.0])
        with self.assertRaises(ValueError):
            css_keyframes(self.css, "noSuchAnimation")

    def test_every_variant_equals_its_keyframes(self):
        checked = 0
        for name, preset in T.PRESETS.items():
            for variant in (preset.inward, preset.outward):
                with self.subTest(preset=name, variant=variant.name):
                    want = css_keyframes(self.css, variant.name)
                    self.assertEqual(sorted(variant.keyframes, key=lambda k: k.offset), want)
                    checked += 1
        self.assertEqual(checked, 2 * len(T.PRESETS))

    def test_unported_presets_are_not_in_the_table(self):
        for n in ("browse", "flip", "swing", "flash", "shake", "bounce", "tada", "pulse"):
            self.assertNotIn(n, T.PRESETS)


class CubicBezier(unittest.TestCase):
    @staticmethod
    def reference(x1, y1, x2, y2, x):
        """x(t) = x by 80 bisections, then y(t)."""
        def bez(t, p1, p2):
            return 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if bez(mid, x1, x2) < x else (lo, mid)
        return bez((lo + hi) / 2, y1, y2)

    def test_matches_a_bisection_solver_to_1e_9(self):
        for spec in (T.EASINGS["ease"], (0.34, 1.61, 0.7, 1.0), T.EASINGS["ease-in-out"]):
            curve = T.CubicBezier(*spec)
            worst = max(abs(curve(i / 997) - self.reference(*spec, i / 997))
                        for i in range(1, 997))
            self.assertLess(worst, 1e-9, spec)

    def test_ends_and_overshoot(self):
        drop = T.CubicBezier(0.34, 1.61, 0.7, 1.0)
        self.assertEqual((drop(0.0), drop(1.0)), (0.0, 1.0))
        self.assertGreater(max(drop(i / 100) for i in range(101)), 1.1)   # it overshoots
        self.assertEqual(T.CubicBezier(*T.EASINGS["linear"])(0.3), 0.3)


class Keyframes(unittest.TestCase):
    def test_a_property_is_interpolated_between_the_keyframes_that_name_it(self):
        # flyInLeft names opacity at 0 % and 60 % only: opacity is 1 from 60 % on
        v = T.PRESETS["fly left"].inward
        for p in (0.6, 0.75, 1.0):
            self.assertEqual(T.sample(v, p, "ease")[0], 1.0)
        self.assertEqual(T.sample(v, 0.0, "ease")[0], 0.0)
        # ... and its easing spans 0 -> 60 %, not 0 -> 100 %
        mid = T.sample(v, 0.3, "ease")[0]
        self.assertAlmostEqual(mid, T.CubicBezier(*T.EASINGS["ease"])(0.5))

    def test_the_element_stands_in_at_the_ends_a_keyframe_does_not_name(self):
        # flyOutLeft has no 0 % keyframe: it starts at rest and reaches -20 px at 20 %
        v = T.PRESETS["fly left"].outward
        self.assertEqual(T.sample(v, 0.0, "ease"), (1.0, IDENTITY))
        self.assertEqual(T.sample(v, 0.2, "ease")[1].tx, -20.0)
        self.assertEqual(T.sample(v, 1.0, "ease")[1].tx, 2000.0)

    def test_opacity_is_clamped_where_the_easing_overshoots(self):
        v = T.PRESETS["drop"].inward
        easing = T.PRESETS["drop"].easing_spec()
        opacities = [T.sample(v, i / 100, easing)[0] for i in range(101)]
        self.assertEqual(max(opacities), 1.0)
        scales = [T.sample(v, i / 100, easing)[1].sx for i in range(101)]
        self.assertGreater(max(scales), 1.0)   # the scale overshoots; only opacity is clamped

    def test_durations_and_easings_come_from_the_tokens_unless_a_preset_sets_them(self):
        self.assertEqual(T.PRESETS["fade"].duration_ms(), 300.0)
        self.assertEqual(T.PRESETS["drop"].duration_ms(), 400.0)
        self.assertEqual(T.PRESETS["fly left"].duration_ms(), 600.0)
        self.assertEqual(T.PRESETS["fade"].easing_spec(), "ease")
        self.assertEqual(T.PRESETS["fly left"].easing_spec(), "ease")   # not fly's transition easing

    def test_css_matrix(self):
        self.assertEqual(T.css_matrix(IDENTITY, 120, 60), "none")
        self.assertEqual(T.css_matrix(Xform(sx=0.5, sy=0.5), 120, 60),
                         "matrix(0.5, 0, 0, 0.5, 0, 0)")
        self.assertEqual(T.css_matrix(Xform(ty_pct=10.0), 120, 60),
                         "matrix(1, 0, 0, 1, 0, 6)")
        self.assertEqual(T.css_matrix(Xform(tx=-25.0), 120, 60),
                         "matrix(1, 0, 0, 1, -25, 0)")

    def test_parse_animation(self):
        self.assertEqual(T.parse_animation("fade up in"), ("fade up", "in"))
        self.assertEqual(T.parse_animation("slide"), ("slide", None))
        with self.assertRaises(ValueError):
            T.parse_animation("wobble in")


def page_with(box_classes="transition visible"):
    qt_driver.app()
    page = QWidget()
    page.setFixedSize(300, 200)
    page.setAutoFillBackground(True)
    pal = page.palette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
    page.setPalette(pal)
    box = T.TransitionBox(120, 60, "#2185d0", box_classes, page)
    box.move(40, 20)
    return page, box


def seek(transition, ms):
    for a in transition.animations():
        if a.state() == a.State.Running:
            a.pause()
        a.setCurrentTime(round(ms))


def finish(transition):
    for _ in range(8):
        anims = transition.animations()
        if not anims:
            return
        for a in anims:
            a.setCurrentTime(a.duration())


class Bookkeeping(QtCleanup):
    def make(self, classes="transition visible"):
        page, box = page_with(classes)
        self.shown(page)
        return box, box.transition

    def test_a_visible_box_fades_out_and_ends_hidden(self):
        box, t = self.make()
        self.assertEqual((t.classes(), t.phase()), (["transition", "visible"], "visible"))
        self.assertTrue(t.animate("fade"))
        self.assertEqual(t.classes(), ["animating", "fade", "out", "transition", "visible"])
        self.assertEqual((t.phase(), t.animation_name()), ("animating-out", "fadeOut"))
        finish(t)
        self.assertEqual((t.classes(), t.phase(), box.isHidden()),
                         (["hidden", "transition"], "hidden", True))
        self.assertEqual(t.animation_name(), "none")

    def test_a_hidden_box_fades_in_and_ends_visible(self):
        box, t = self.make("hidden transition")
        self.assertTrue(box.isHidden())
        t.animate("fade")
        self.assertEqual(t.classes(), ["animating", "fade", "in", "transition"])
        self.assertFalse(box.isHidden())
        finish(t)
        self.assertEqual(t.classes(), ["transition", "visible"])

    def test_an_explicit_direction_wins_over_the_state(self):
        _, t = self.make()
        t.animate("scale in")           # visible, but asked to come in
        self.assertEqual((t.phase(), t.animation_name()), ("animating-in", "scaleIn"))
        finish(t)
        self.assertEqual(t.classes(), ["transition", "visible"])

    def test_the_direction_class_of_an_unspecified_direction_is_added(self):
        _, t = self.make()
        t.animate("fly left")
        self.assertEqual(t.classes(), ["animating", "fly", "left", "out", "transition", "visible"])

    def test_a_call_while_animating_is_queued_and_replayed(self):
        _, t = self.make()
        t.animate("fade")
        self.assertFalse(t.animate("fade"))
        self.assertEqual(t.queued(), 1)
        t.animations()[0].setCurrentTime(300)   # the fade out ends, the queued fade runs
        self.assertEqual((t.phase(), t.queued()), ("animating-in", 0))
        finish(t)
        self.assertEqual(t.classes(), ["transition", "visible"])

    def test_the_same_animation_with_its_direction_is_ignored(self):
        _, t = self.make()
        t.animate("fade out")
        self.assertFalse(t.animate("fade out"))
        self.assertEqual(t.queued(), 0)
        t.animate("fade")                         # no direction: queued
        self.assertEqual(t.queued(), 1)

    def test_an_animation_of_three_words_is_never_taken_for_the_same(self):
        # the module filters with '.fade.up out': only the first space becomes a separator
        _, t = self.make()
        t.animate("fade up out")
        t.animate("fade up out")
        self.assertEqual(t.queued(), 1)

    def test_hide_cancels_the_animation_and_the_queue(self):
        box, t = self.make()
        t.animate("fade")
        t.animate("fade")
        t.hide()
        self.assertEqual((t.classes(), t.queued(), t.animations(), box.isHidden()),
                         (["hidden", "transition"], 0, [], True))

    def test_stop_ends_at_once_and_the_queue_goes_on_stop_all_drops_it(self):
        _, t = self.make()
        t.animate("fade")
        t.animate("fade")
        t.stop()
        self.assertEqual(t.phase(), "animating-in")
        finish(t)
        t.animate("fade")
        t.animate("fade")
        t.stop_all()
        self.assertEqual((t.phase(), t.queued(), t.animations()), ("hidden", 0, []))

    def test_show_hide_toggle(self):
        box, t = self.make("")
        t.hide()
        self.assertEqual((t.classes(), box.isHidden()), (["hidden", "transition"], True))
        t.show()
        self.assertEqual((t.classes(), box.isHidden()), (["transition", "visible"], False))
        t.toggle()
        self.assertTrue(box.isHidden())
        t.toggle()
        self.assertFalse(box.isHidden())

    def test_on_complete_and_signals(self):
        _, t = self.make()
        seen = []
        t.completed.connect(lambda: seen.append("signal"))
        t.animate("fade", on_complete=lambda: seen.append("callback"))
        finish(t)
        self.assertEqual(seen, ["callback", "signal"])

    def test_a_duration_overrides_the_preset(self):
        _, t = self.make()
        t.animate("fade", duration=1000)
        self.assertEqual(t.animations()[0].duration(), 1000)

    def test_an_unknown_animation_raises_and_changes_nothing(self):
        _, t = self.make()
        with self.assertRaises(ValueError):
            t.animate("wobble")
        self.assertEqual((t.classes(), t.animations()), (["transition", "visible"], []))

    def test_the_effect_goes_when_the_animation_does(self):
        box, t = self.make()
        t.animate("fade")
        self.assertIsNotNone(box.graphicsEffect())
        finish(t)
        self.assertIsNone(box.graphicsEffect())
        self.assertEqual(t.values(), (1.0, IDENTITY))


def pixel(page, x, y):
    return QColor(page.grab().toImage().pixel(x, y)).name()


class Painting(QtCleanup):
    def make(self, classes="transition visible"):
        page, box = page_with(classes)
        self.shown(page)
        return page, box, box.transition

    def test_an_opacity_is_painted_over_the_page(self):
        page, box, t = self.make()
        self.assertEqual(pixel(page, 100, 50), "#2185d0")
        t.animate("fade")
        seek(t, 150)
        op, _ = t.values()
        want = round(255 - (255 - 0x21) * op), round(255 - (255 - 0x85) * op)
        c = QColor(pixel(page, 100, 50))
        self.assertLessEqual(abs(c.red() - want[0]), 1)     # an 8-bit blend rounds either way
        self.assertLessEqual(abs(c.green() - want[1]), 1)
        self.assertGreater(c.red(), 0x21 + 100)             # and it is far from opaque

    def test_a_scale_is_painted_about_the_origin(self):
        page, box, t = self.make()
        t.animate("scale in")
        seek(t, 0)                      # scale(0.8), opacity 0: nothing yet
        self.assertEqual(pixel(page, 100, 50), "#ffffff")
        seek(t, 300)                    # the end: at rest again
        self.assertEqual(pixel(page, 41, 21), "#2185d0")
        t2 = box.transition
        t2.animate("slide down out")    # scaleY about the top edge (and it fades)
        seek(t2, 90)
        r = t2.mapped_rect()
        self.assertEqual((r.x(), r.y(), r.width()), (40.0, 20.0, 120.0))
        self.assertLess(r.height(), 60.0)
        self.assertNotEqual(pixel(page, 100, 20 + 5), "#ffffff")  # near the fixed top edge
        self.assertEqual(pixel(page, 100, 20 + 58), "#ffffff")     # past the shrunk bottom

    def test_a_translation_moves_the_pixels(self):
        page, box, t = self.make()
        t.animate("fly right out")
        seek(t, 120)                    # 20 % of 600 ms: 20 px to the right, still opaque
        self.assertEqual(t.css_transform(), "matrix(1, 0, 0, 1, 20, 0)")
        self.assertEqual(pixel(page, 40 + 10, 50), "#ffffff")      # the left 20 px are free now
        self.assertEqual(pixel(page, 40 + 30, 50), "#2185d0")
        self.assertEqual(pixel(page, 160 + 10, 50), "#2185d0")     # beyond the old right edge

    def test_mapped_rect_follows_the_transform_origin(self):
        page, box, t = self.make()
        t.animate("drop out")           # origin top centre
        seek(t, 100)
        r = t.mapped_rect()
        s = t.values()[1].sx
        self.assertGreater(s, 0.0)
        self.assertAlmostEqual(r.width(), 120 * s)
        self.assertAlmostEqual(r.x() + r.width() / 2, 100.0)       # centred on the box
        self.assertAlmostEqual(r.y(), 20.0)                        # top edge fixed
        self.assertEqual(t.origin(), (60.0, 0.0))
        seek(t, 200)       # drop's easing overshoots: the scale goes below 0 and flips the box
        r = t.mapped_rect()
        self.assertLess(t.values()[1].sx, 0.0)
        self.assertAlmostEqual(r.bottom(), 20.0)                   # about the same top edge


class HarnessComponent(QtCleanup):
    """The pieces of harness/components/transition.py a mutation cannot reach."""

    def test_flat_grid_points_keep_clear_of_edges(self):
        from PIL import Image, ImageDraw

        from harness.components import transition as H
        o = H.OUTSET
        img = Image.new("RGB", (H.WRAP_W + 2 * o, H.WRAP_H + 2 * o), "white")
        ImageDraw.Draw(img).rectangle((o + 40, o + 20, o + 159, o + 79), fill="#2185d0")
        pts = H._grid_points(img)
        self.assertGreater(len(pts), 20)
        for name, (x, y) in pts.items():       # every point has a flat 5 x 5 window
            window = img.crop((x - 2, y - 2, x + 3, y + 3))
            self.assertTrue(all(hi == lo for lo, hi in window.getextrema()), name)
        inside = [p for p in pts.values() if o + 40 <= p[0] < o + 160 and o + 20 <= p[1] < o + 80]
        outside = [p for p in pts.values() if p not in inside]
        self.assertTrue(inside and outside)    # the grid sees both the box and the page
        # control: a grid over a noisy image keeps nothing
        noisy = Image.effect_noise(img.size, 80).convert("RGB")
        self.assertEqual(H._grid_points(noisy), {})

    def test_every_action_has_a_qt_implementation(self):
        from harness.components import transition as H
        self.assertEqual(set(H.ACTIONS), set(H.ANIMATIONS) | set(H.METHODS))
        self.assertEqual(H.ACTIONS["fade-up-out"], "$(el.firstElementChild).transition('fade up out');")
        self.assertEqual(H.ACTIONS["stop-all"], "$(el.firstElementChild).transition('stop all');")
        for method in H.METHODS.values():
            self.assertTrue(callable(getattr(T.Transition, method.replace(" ", "_"))), method)
        for animation in H.ANIMATIONS.values():
            T.parse_animation(animation)

    def test_the_stack_stage_takes_no_room_for_its_hidden_box(self):
        from harness.components import transition as H
        qt_driver.app()
        host = QWidget()
        stage = H._stage("tr-stack", host)
        self.shown(host)
        self.assertEqual(stage.height(), 2 * H.BOX_H)
        self.assertTrue(stage.boxes[1].isHidden())
        self.assertEqual(stage.boxes[2].y(), H.BOX_H)
        single = H._stage("tr-fade", host)
        self.assertEqual((single.width(), single.height()), (H.WRAP_W, H.WRAP_H))
        self.assertEqual((single.boxes[0].x(), single.boxes[0].y()), (H.BOX_X, H.BOX_Y))

    def test_specimens_use_only_classes_transition_css_names(self):
        from harness.components import transition as H
        specs = H.COMPONENT.specimens()           # extract() refuses an unknown class
        self.assertEqual([s.id for s in specs][:2], ["tr-visible", "tr-stack"])
        self.assertIn('class="hidden transition"', next(s for s in specs
                                                        if s.id == "tr-stack").inner_html)


class OriginOverride(QtCleanup):
    """A component whose CSS sets its own `transform-origin` names it on the helper."""

    def test_the_override_replaces_the_presets_origin(self):
        qt_driver.app()
        box = T.TransitionBox(100, 50)
        self.shown(box)
        self.assertEqual(box.transition.origin(), (50.0, 25.0))      # `scale`: the centre
        box.transition._origin_override = lambda: (50.0, 0.0)         # `transform-origin: center top`
        self.assertEqual(box.transition.origin(), (50.0, 0.0))
        box.transition.animate("scale in", 200)
        box.transition.animations()[0].pause()
        box.transition.animations()[0].setCurrentTime(0)               # scale 0.8, about the top
        r = box.transition.mapped_rect()
        self.assertAlmostEqual(r.top(), box.geometry().y())     # the top edge stays put
        self.assertAlmostEqual(r.height(), 40.0)


if __name__ == "__main__":
    unittest.main()
