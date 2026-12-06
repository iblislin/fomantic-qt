# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.image: `.ui.image` flattened from image.css 2.9.4.

The table-driven tests pin the sizes, margins, radii and borders against the pinned dist
CSS itself; the layout tests pin numbers measured in Chromium on the reference.
"""

import re
import unittest

from fomantic_qt import image
from harness import paths
from harness.components import image as harness_image


def rules(css: str) -> list[tuple[list[str], dict[str, str]]]:
    """[(selectors, {property: value})] of every rule of the sheet."""
    flat = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", flat):
        decl = dict(re.findall(r"([\w-]+):\s*([^;]+);", m.group(2)))
        out.append(([" ".join(s.split()) for s in m.group(1).split(",")], decl))
    return out


def decl(css_rules, selector: str, prop: str) -> str:
    for sels, d in css_rules:
        if selector in sels and prop in d:
            return d[prop].strip()
    raise AssertionError(f"no rule {selector!r} with {prop}")


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class ImageCssTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = rules((paths.FOMANTIC / "dist" / "components" / "image.css").read_text())

    def test_every_size_rule_equals_the_library(self):
        for s in image.SIZES:
            width = decl(self.rules, f".ui.{s}.image", "width")
            font = decl(self.rules, f".ui.{s}.image", "font-size")
            st = image.resolve(f"ui {s} image")
            self.assertEqual(st.width, float(width[:-2]), s)
            self.assertAlmostEqual(st.font_px, float(font[:-3]) * 14, places=4, msg=s)
            # the group's `.image` children follow the same rule
            self.assertEqual(decl(self.rules, f".ui.{s}.images .image", "width"), width)
            self.assertEqual(image.resolve(f"ui {s} images", "child").width, st.width)

    def test_rounded_circular_and_avatar_rules(self):
        self.assertEqual(decl(self.rules, ".ui.rounded.image", "border-radius"), "0.3125em")
        self.assertEqual(image.resolve("ui rounded image").radius, 4.375)
        # em is the image's own font size: a `small` image (13 px) rounds to 4.0625 px
        self.assertAlmostEqual(image.resolve("ui small rounded image").radius,
                               0.3125 * 13.0, places=3)
        self.assertEqual(decl(self.rules, ".ui.circular.image", "border-radius"), "500rem")
        circ = image.resolve("ui circular image")
        self.assertEqual((circ.radius, circ.overflow), (7000.0, "hidden"))
        self.assertEqual(decl(self.rules, ".ui.circular.image", "border-radius"), "500rem")
        for prop, want in (("margin-right", "0.25em"), ("width", "2em"), ("height", "2em"),
                           ("border-radius", "500rem")):
            self.assertEqual(decl(self.rules, ".ui.avatar.image", prop), want)
        av = image.resolve("ui avatar image")
        self.assertEqual((av.width, av.height, av.margin[1], av.radius, av.display),
                         (28.0, 28.0, 3.5, 7000.0, "inline-block"))

    def test_bordered_rule(self):
        self.assertEqual(decl(self.rules, "img.ui.bordered.image", "border"),
                         f"{image.BORDER_WIDTH:g}px solid {image.BORDER_COLOUR}")
        self.assertEqual(image.resolve("ui bordered image").border_width, 1.0)
        # a `<div>` keeps its own border off: the rule is for its `<img>`
        self.assertEqual(image.resolve("ui bordered image", "div").border_width, 0.0)
        self.assertEqual(image.resolve_inner("ui bordered image").border_width, 1.0)
        self.assertEqual(decl(self.rules, ".ui.bordered.image img", "border"),
                         decl(self.rules, "img.ui.bordered.image", "border"))

    def test_spaced_floated_and_centered_rules(self):
        self.assertEqual(decl(self.rules, ".ui.spaced.image", "margin-left"), "0.5em")
        sp = image.resolve("ui spaced image")
        self.assertEqual((sp.margin[3], sp.margin[1], sp.display), (7.0, 7.0, "inline-block"))
        left, right = image.resolve("ui left spaced image"), image.resolve("ui right spaced image")
        self.assertEqual((left.margin[3], left.margin[1]), (7.0, 0.0))
        self.assertEqual((right.margin[3], right.margin[1]), (0.0, 7.0))
        self.assertEqual(decl(self.rules, ".ui.floated.image", "float"), "left")
        self.assertEqual(decl(self.rules, ".ui.right.floated.image", "float"), "right")
        fl = image.resolve("ui left floated image", last_child=False)
        self.assertEqual((fl.float_, fl.margin[1], fl.margin[2], fl.display),
                         ("left", 14.0, 14.0, "block"))
        self.assertEqual(image.resolve("ui left floated image").margin[2], 0.0)   # `:last-child`
        fr = image.resolve("ui right floated image", last_child=False)
        self.assertEqual((fr.float_, fr.margin[1], fr.margin[3]), ("right", 0.0, 14.0))
        self.assertEqual(decl(self.rules, ".ui.centered.image", "margin-left"), "auto")
        self.assertTrue(image.resolve("ui centered image").auto_margins)

    def test_states_and_aligned_rules(self):
        self.assertEqual(decl(self.rules, ".ui.disabled.image", "opacity"), "0.45")
        self.assertEqual(image.resolve("ui disabled image").opacity, 0.45)
        self.assertEqual(decl(self.rules, ".ui.ui.hidden.image", "display"), "none")
        self.assertEqual(image.resolve("ui hidden image").display, "none")
        self.assertEqual(decl(self.rules, ".ui.hidden.transition.image", "visibility"), "hidden")
        ht = image.resolve("ui hidden transition image")
        self.assertEqual((ht.display, ht.visibility), ("block", "hidden"))
        for word in ("top", "middle", "bottom"):
            self.assertEqual(decl(self.rules, f".ui.{word}.aligned.image", "vertical-align"), word)
            self.assertEqual(image.resolve(f"ui {word} aligned image").vertical_align, word)

    def test_group_rules(self):
        self.assertEqual(decl(self.rules, ".ui.images", "font-size"), "0")
        self.assertEqual(decl(self.rules, ".ui.images", "margin"), "0 -0.25rem")
        self.assertEqual(decl(self.rules, ".ui.images .image", "margin"), "0 0.25rem 0.5rem")
        child = image.resolve("ui small images", "child")
        self.assertEqual(child.margin, (0.0, 3.5, 7.0, 3.5))
        self.assertEqual(image.resolve("ui images", "child").font_px, 0.0)
        self.assertEqual(decl(self.rules, ".ui.centered.images", "justify-content"), "center")

    def test_unsupported_classes_are_refused(self):
        for cls in ("ui inverted image", "ui lazy image"):
            with self.assertRaises(ValueError, msg=cls):
                image.resolve(cls)


class ImageLayoutTest(unittest.TestCase):
    """Numbers measured in Chromium on the pinned reference (a 1369 px cell)."""

    WIDE, SQUARE = (200, 50), (120, 120)

    def lay(self, classes, kind="img", natural=SQUARE, count=1, available=1369.0):
        return image.layout(classes, kind, natural, count, available)

    def test_sizes_keep_the_aspect_ratio(self):
        for s, w, h in (("mini", 35, 8.75), ("small", 150, 37.5), ("massive", 960, 240)):
            e = self.lay((f"ui {s} image",), natural=self.WIDE).elements[0]
            self.assertEqual((e.width, e.height), (w, h), s)

    def test_natural_size_and_border(self):
        e = self.lay(("ui image",)).elements[0]
        self.assertEqual((e.width, e.height), (120.0, 120.0))
        b = self.lay(("ui bordered image",)).elements[0]
        self.assertEqual((b.width, b.height), (122.0, 122.0))     # border-box: the picture + 2 px
        # a sized bordered picture keeps its border-box width: 150 -> 148 + 2
        sb = self.lay("ui small bordered image", "div", self.WIDE).elements[0]
        self.assertEqual((sb.width, sb.height), (150.0, 39.0))
        self.assertEqual((sb.inner.width, sb.inner.height), (150.0, 39.0))

    def test_avatar_is_28_px_square(self):
        e = self.lay(("ui avatar image",)).elements[0]
        self.assertEqual((e.width, e.height), (28.0, 28.0))

    def test_boxes_sit_where_margins_and_floats_put_them(self):
        spaced = self.lay(("ui spaced image",)).elements[0]
        self.assertEqual(spaced.x, 7.0)
        centred = self.lay(("ui centered image",)).elements[0]
        self.assertEqual((centred.x, centred.margin_left, centred.margin_right),
                         (624.5, 624.5, 624.5))
        right = self.lay(("ui right floated image",)).elements[0]
        self.assertEqual(right.x, 1369.0 - 120.0)
        left = self.lay(("ui left floated image",)).elements[0]
        self.assertEqual(left.x, 0.0)

    def test_fluid_fills_its_block_and_the_hidden_one_takes_no_room(self):
        fluid = self.lay(("ui fluid image",), natural=self.WIDE, available=300.0)
        self.assertEqual((fluid.elements[0].width, fluid.elements[0].height), (300.0, 75.0))
        hidden = self.lay(("ui hidden image", "ui mini image"), natural=self.WIDE)
        self.assertEqual(hidden.height, 8.75)
        self.assertEqual((hidden.elements[0].width, hidden.elements[0].height), (0.0, 0.0))
        # `hidden transition` keeps its place
        kept = self.lay(("ui hidden transition image", "ui mini image"), natural=self.WIDE)
        self.assertEqual(kept.height, 50.0 + 8.75)          # the 200 x 50 picture, then the mini

    def test_group_lines_are_baseline_aligned_inline_blocks(self):
        g = self.lay("ui medium images", "images", self.WIDE, 5, 1362.0)
        ys = [b.y for b in g.elements]
        xs = [b.x for b in g.elements]
        self.assertEqual(xs, [0.0, 307.0, 614.0, 921.0, 0.0])
        self.assertEqual(ys, [0.0, 0.0, 0.0, 0.0, 92.0])
        self.assertEqual(g.height, 184.0)                  # two lines of 75 + 7 + 10
        self.assertEqual((g.group.x, g.group.width), (-3.5, 1369.0))

    def test_centered_group_is_a_flex_line(self):
        g = self.lay("ui tiny centered images", "images", self.WIDE, 3, 1362.0)
        self.assertEqual([b.x for b in g.elements], [554.0, 641.0, 728.0])
        self.assertEqual(g.height, 27.0)                   # 20 + 7, no strut below
        self.assertEqual(g.elements[0].style.display, "block")

    def test_an_inline_block_shorter_than_the_line_is_refused(self):
        with self.assertRaises(ValueError):
            self.lay(("ui spaced mini image",), natural=self.WIDE)


class ImagePaintTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def render(self, vid):
        from PySide6.QtGui import QColor, QImage, QPalette
        z = harness_image.SPECS[vid]
        src = QImage.fromData(harness_image.SOURCES[z["source"]], "PNG")
        w = image.Image(src, z["classes"], z["kind"], z["count"],
                        available_width=z["width"] or 1369.0, wrapper=z["wrapper"] is not None,
                        wrapper_padding=z["padding"])
        pal = w.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
        w.setPalette(pal)
        w.setAutoFillBackground(True)
        w.resize(w.sizeHint())
        img = w.grab().toImage()
        box = w.root_dict()
        return (lambda x, y: img.pixelColor(round(box["x"]) + x, round(box["y"]) + y).getRgb()[:3],
                box)

    def test_the_generated_pictures_are_what_the_probes_assume(self):
        from PySide6.QtGui import QImage
        wide = QImage.fromData(harness_image.SOURCES["wide"], "PNG")
        sq = QImage.fromData(harness_image.SOURCES["square"], "PNG")
        self.assertEqual((wide.width(), wide.height(), sq.width(), sq.height()),
                         (200, 50, 120, 120))
        self.assertEqual([wide.pixelColor(25 + 50 * k, 10).getRgb()[:3] for k in range(4)],
                         list(harness_image.STRIPES))
        self.assertEqual([sq.pixelColor(x, y).getRgb()[:3]
                          for y in (30, 90) for x in (30, 90)], list(harness_image.STRIPES))

    def test_stripes_land_at_block_centres(self):
        px_, box = self.render("size-small")
        self.assertEqual([px_(int(150 * (k + 0.5) / 4), 18) for k in range(4)],
                         list(harness_image.STRIPES))

    def test_rounded_corner_is_clipped_and_circle_is_round(self):
        px_, _ = self.render("rounded")
        self.assertEqual(px_(0, 0), (255, 255, 255))
        self.assertEqual(px_(10, 10), harness_image.STRIPES[0])
        px_, _ = self.render("circular")
        self.assertEqual(px_(12, 12), (255, 255, 255))
        self.assertEqual(px_(36, 36), harness_image.STRIPES[0])

    def test_border_is_drawn_over_the_edge(self):
        px_, box = self.render("bordered")
        self.assertEqual(box["width"], 122.0)
        self.assertEqual(px_(0, 61), (229, 229, 229))
        self.assertEqual(px_(1, 30), harness_image.STRIPES[0])   # the top-left quadrant

    def test_disabled_blends_with_the_page_and_hidden_transition_is_blank(self):
        px_, _ = self.render("disabled")
        r, g, b = harness_image.STRIPES[0]
        want = tuple(round(c * 0.45 + 255 * 0.55) for c in (r, g, b))
        self.assertTrue(all(abs(a - w) <= 3 for a, w in zip(px_(30, 30), want)))
        px_, _ = self.render("hidden-transition")
        self.assertEqual(px_(60, 60), (255, 255, 255))


if __name__ == "__main__":
    unittest.main()
