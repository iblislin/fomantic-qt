# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.card's viewport rules (issue #4): `doubling` and `stackable` against the pinned
card.css, media block by media block, and the layouts they give."""

import re
import unittest

from fomantic_qt import card
from fomantic_qt.card import CardSpec
from harness import paths
from tests.test_container import media_blocks
from tests.test_grid_responsive import bounds


def specs(n: int, **kw):
    return [CardSpec(header="Matthew", description=("Songs for friends.",), **kw)
            for _ in range(n)]


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class CardMediaQueriesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        css = (paths.FOMANTIC / "dist" / "components" / "card.css").read_text()
        cls.blocks = media_blocks(css)

    def doubling_rules(self, lo: float) -> dict[str, tuple[str, str, str]]:
        """{count: (group margin, card width, card margin)}, the last rule written winning."""
        found = [(c, b) for c, b in self.blocks if "doubling" in b and bounds(c)[0] == lo]
        self.assertEqual(len(found), 1, lo)
        out: dict[str, list] = {}
        for m in re.finditer(r"(\.ui\.(\w+)\.doubling\.cards)( > \.card)? \{([^}]*)\}",
                             found[0][1]):
            decl = dict(re.findall(r"([\w-]+):\s*([^;]+);", m.group(4)))
            slot = out.setdefault(m.group(2), [None, None, None])
            if m.group(3):
                slot[1], slot[2] = decl["width"], decl["margin-left"]
            else:
                slot[0] = decl["margin-left"]
        return {c: tuple(v) for c, v in out.items()}

    def test_doubling_tables_equal_the_css(self):
        for lo, table in ((0.0, card.DOUBLING_MOBILE), (768.0, card.DOUBLING_TABLET)):
            css = self.doubling_rules(lo)
            self.assertEqual(set(css), set(table), lo)
            for count, (gm, w, m) in css.items():
                self.assertEqual(table[count], (gm, w, m), f"{count} at {lo}")

    def test_the_tablet_has_no_seven_and_the_last_eight_wins(self):
        self.assertNotIn("seven", card.DOUBLING_TABLET)
        self.assertEqual(card.DOUBLING_TABLET["eight"][1], "calc(25% - 1.5em)")
        self.assertEqual(card.DOUBLING_MOBILE["eight"][1], "calc(33.33333333333333% - 2em)")

    def test_media_bounds(self):
        mobile = [c for c, b in self.blocks if ".ui.stackable.cards" in b]
        self.assertEqual([bounds(c) for c in mobile], [(0.0, 767.98)])
        for vw, dev in ((767.98, "mobile"), (768.0, "tablet"), (991.98, "tablet"),
                        (992.0, "computer"), (1920.0, "computer")):
            self.assertEqual(card.device(vw), dev, vw)

    def test_horizontal_rules_equal_the_css(self):
        css = (paths.FOMANTIC / "dist" / "components" / "card.css").read_text()
        rule = re.search(r"\.ui\.horizontal\.cards > \.card,\s*\.ui\.card\.horizontal \{([^}]*)\}",
                         css).group(1)
        self.assertIn("min-width: 270px", rule)
        self.assertIn("width: 400px", rule)
        self.assertIn("max-width: 100%", rule)
        image = re.search(r"\.ui\.horizontal\.cards > \.card > \.image,\s*\.ui\.card\.horizontal"
                          r" > \.image \{([^}]*)\}", css).group(1)
        self.assertIn("width: 150px", image)
        self.assertEqual((card.TOKENS["horizontalMinWidth"], card.TOKENS["horizontalWidth"],
                          card.TOKENS["horizontalImageWidth"]), ("270px", "400px", "150px"))

    def test_stackable_rules(self):
        body = [b for c, b in self.blocks if ".ui.stackable.cards" in b][0]
        self.assertIn("display: block !important", body)
        self.assertIn("width: calc(100% - 2em) !important", body)
        self.assertIn("margin: 1em 1em", body)
        self.assertIn("margin-top: 0 !important", body)


class CardViewportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def arrange(self, n, vw, **kw):
        return card.arrange(specs(n), avail=vw - 48.0, viewport_width=float(vw), **kw)

    def test_doubling_cards_per_line(self):
        def per_line(count, vw, n):
            a = self.arrange(n, vw, count=count, doubling=True)
            return sum(1 for p in a.cards if p.rect.y() == a.cards[0].rect.y())
        self.assertEqual([per_line("four", w, 6) for w in (375, 767, 768, 991, 992)],
                         [2, 2, 2, 2, 4])
        self.assertEqual([per_line("two", w, 3) for w in (375, 768, 992)], [1, 1, 2])
        # five: a third each on a tablet, half on a mobile screen
        self.assertEqual([per_line("five", w, 6) for w in (375, 800, 1000)], [2, 3, 5])

    def test_doubling_changes_the_group_margins_and_card_widths(self):
        a = self.arrange(4, 375, count="four", doubling=True)
        self.assertEqual((a.group.x(), a.group_margin[1]), (-14.0, -14.0))
        self.assertEqual(a.cards[0].margin[1], 14.0)
        self.assertAlmostEqual(a.cards[0].rect.width(), (327 + 28) / 2 - 28, delta=0.02)

    def test_a_tablet_eight_is_four_per_line_with_smaller_margins(self):
        a = self.arrange(9, 800, count="eight", doubling=True)
        self.assertEqual(sum(1 for p in a.cards if p.rect.y() == a.cards[0].rect.y()), 4)
        self.assertEqual(a.cards[0].margin[3], 0.75 * 11.0)    # the card's own 11 px em

    def test_stackable_cards_are_one_above_the_other_on_a_mobile_screen(self):
        a = self.arrange(3, 375, stackable=True)
        ys = [p.rect.y() for p in a.cards]
        hs = [p.rect.height() for p in a.cards]
        self.assertEqual(ys[0], -12.25)                        # above the root box
        self.assertEqual(ys[1], ys[0] + hs[0] + 14.0)          # the margins collapse
        self.assertEqual({p.rect.x() for p in a.cards}, {-7.0 + 14.0})
        self.assertEqual({p.rect.width() for p in a.cards}, {327.0 + 14.0 - 28.0})
        self.assertEqual(a.cards[0].margin, (0.0, 14.0, 14.0, 14.0))
        # the group holds the last card's bottom margin; the root box does not
        self.assertEqual(a.group.height(), ys[2] + hs[2] + 14.0 - ys[0])
        self.assertEqual(a.box.height(), a.group.height() - 12.25 - 12.25)

    def test_stackable_is_a_flex_row_from_a_tablet_up(self):
        a = self.arrange(2, 1200, stackable=True)
        self.assertEqual(len({p.rect.y() for p in a.cards}), 1)

    def test_a_horizontal_card_is_400_px_held_to_its_container_and_270(self):
        for avail, want in ((800.0, 400.0), (327.0, 327.0), (200.0, 270.0)):
            self.assertEqual(card.horizontal_width(avail), want, avail)
            a = card.arrange(specs(1), avail=avail, group=False, horizontal=True)
            self.assertEqual(a.cards[0].rect.width(), want)

    def test_a_horizontal_card_has_its_image_beside_its_content(self):
        from PySide6.QtGui import QImage
        img = QImage(290, 90, QImage.Format.Format_RGB32)
        s = CardSpec(header="Matthew", image=img, meta=("Friend",), extra=("22 Friends",))
        lay = card.arrange([s], avail=800.0, group=False, horizontal=True).cards[0].layout
        self.assertEqual((lay.image.x(), lay.image.width()), (0.0, 150.0))
        self.assertEqual((lay.img.width(), lay.img.height()), (150.0, 46.546875))   # the aspect
        self.assertEqual((lay.content.x(), lay.content.width()), (150.0, 250.0))
        self.assertEqual(lay.content_border, 0.0)                  # no divider beside the image
        self.assertEqual(lay.image.height(), lay.content.height())  # both as tall as their line
        self.assertEqual(lay.extra.y(), lay.content.height())       # the extra has its own line
        self.assertEqual(lay.extra.width(), 400.0)

    def test_a_horizontal_group_wraps_like_any_other(self):
        for vw, per_line in ((375, 1), (767, 1), (1440, 2)):
            a = card.arrange(specs(2), avail=vw - 48.0, horizontal=True)
            self.assertEqual(sum(1 for p in a.cards if p.rect.y() == a.cards[0].rect.y()),
                             per_line, vw)

    def test_a_horizontal_card_stretched_to_a_taller_row_is_refused(self):
        tall = [CardSpec(header="Matthew", description=("Songs for friends. " * 12,)),
                CardSpec(header="Matthew")]
        with self.assertRaises(ValueError):
            card.arrange(tall, avail=1200.0, horizontal=True)

    def test_viewport_rules_are_refused_where_card_css_has_none(self):
        for kw in ({"doubling": True}, {"doubling": True, "stackable": True, "count": "two"},
                   {"doubling": True, "count": "two", "group": False}):
            with self.assertRaises(ValueError, msg=kw):
                card.arrange(specs(1), avail=800.0, **kw)


if __name__ == "__main__":
    unittest.main()
