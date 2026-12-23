# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.card` / `.ui.cards`: a card with an image, a header, a meta line, a
description and an extra content line; a card without an image or without a meta and extra; an
`a.header` card; `fluid`, `centered`, `raised`, `basic` and `inverted` cards; `link` cards (the
pointer lifts the card 3 px and darkens its shadow); the 15 colours in a six-column group; groups
(a card stretched to its row, a wrapping row, `centered`) and `ui one cards` to `ui ten cards`.

Own markup (the markup policy in harness.component): every specimen is described once, as a
list of card dicts, and both its HTML and the Qt side's ``CardSpec`` list are made from that, so
the two cannot drift. The image is a generated 290 x 90 PNG (a data URI): the width of a default
card, so it is shown at its natural size and both sides copy its pixels (the 0.28571429rem top
corner rounding aside; probes stay off the corners).

A single card is its own specimen root. A group is wrapped in a `display: flow-root` block of the
page's width, which is the root: the group's negative margins (-0.875em -0.5em) take back the
cards' own, so the container's box is exactly the cards' extent and sits on whole pixels (a group
as the root would sit 12.25 px above its cell, a fractional position the two sides' captures
round differently).

Compared: every card's box, shadows, background and dividers; the image, content, header, meta,
description and extra rects; text declarations and colours; pixel probes on the card's body, its
edge and shadow strips, the image's bands, the divider rules and every text run (ink colour, a flat
stem's foot).
"""

from __future__ import annotations

import base64
import io

from PIL import Image
from PySide6.QtCore import QPoint

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable, Part,
                               Specimen, TokenSpec, TransitionSample)
from harness.components._ink import paint_text_mutation, scaled_run_probes

VIEWPORT_W = 1000
PAGE_PAD = 100
AVAIL = VIEWPORT_W - 2 * PAGE_PAD     # 800
CELL = 300
OUTSET = 18                           # fomantic_qt.card.PAINT_OUTSET

HEADER = "Matthew"
META = ("Friend", "Joined in 2015")
DESC = ("Matthew is a musician living in Nashville, where he writes songs for friends.",)
SHORT = ("Songs for friends.",)
EXTRA = ("22 Friends",)


def _png() -> bytes:
    """A 290 x 90 generated image: three coloured bands."""
    img = Image.new("RGB", (290, 90), (33, 133, 208))
    for y in range(30, 60):
        for x in range(290):
            img.putpixel((x, y), (251, 189, 8))
    for y in range(60, 90):
        for x in range(290):
            img.putpixel((x, y), (33, 186, 69))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


PNG = _png()
DATA_URI = "data:image/png;base64," + base64.b64encode(PNG).decode()
BANDS = ((33, 133, 208), (251, 189, 8), (33, 186, 69))


def card(image=False, header=HEADER, header_link=False, meta=META, description=DESC, extra=EXTRA,
         colour=None, raised=False) -> dict:
    return {"image": image, "header": header, "header_link": header_link, "meta": meta,
            "description": description, "extra": extra, "colour": colour, "raised": raised}


FULL = card(image=True)
PLAIN = card()
CONTENT = card(meta=(), extra=())
COMPACT = card(meta=(), description=SHORT, extra=())


def _cls(v: dict) -> str:
    return " ".join(x for x in (v["colour"], "raised" if v["raised"] else None) if x)


# variant -> dict(cls: the root `ui` element's class list, cards, opts: the Qt options, states,
# probes: which pixel probes the specimen takes, see CardComponent.probe_points_for)
def V(cls, cards, states=("default",), probes="all", **opts):
    return {"cls": cls, "cards": cards, "states": states, "probes": probes, "opts": opts}


VARIANTS: dict[str, dict] = {
    "card": V("ui card", [FULL], group=False),
    "no-image": V("ui card", [PLAIN], group=False),
    "content-only": V("ui card", [CONTENT], group=False),
    "header-link": V("ui card", [card(header_link=True, meta=(), extra=())],
                     ("default", "hover-header"), group=False),
    "header-link-fade": V("ui card", [card(header_link=True, meta=(), extra=())], probes="header",
                          group=False),
    "fluid": V("ui fluid card", [PLAIN], group=False, fluid=True),
    "centered": V("ui centered card", [PLAIN], group=False, centered=True),
    "raised": V("ui raised card", [PLAIN], group=False, raised=True),
    "basic": V("ui basic card", [PLAIN], group=False, basic=True),
    "inverted": V("ui inverted card", [PLAIN], group=False, inverted=True),
    "link": V("ui link card", [FULL], ("default", "hover"), group=False, link=True),
    "link-red": V("ui link red card", [card(colour="red", meta=(), extra=())],
                  ("default", "hover"), group=False, link=True),
    "link-raised": V("ui link raised card", [PLAIN], ("default", "hover"), group=False,
                     link=True, raised=True),
    "cards": V("ui cards", [FULL, PLAIN]),
    "cards-wrap": V("ui cards", [CONTENT, CONTENT, CONTENT]),
    "centered-cards": V("ui centered cards", [CONTENT, CONTENT], centered=True),
    "link-fade": V("ui link cards", [FULL, COMPACT], probes="moving", link=True),
    "colors": V("ui six cards", [card(header=str(i + 1), meta=(), description=(), extra=(),
                                      colour=c) for i, c in enumerate(
        ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal", "blue",
         "violet", "purple", "pink", "brown", "grey", "black"))], count="six"),
}
COUNT_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
for _n in COUNT_WORDS:
    if _n == "six":
        continue
    VARIANTS[f"count-{_n}"] = V(f"ui {_n} cards", [COMPACT] * (2 if _n == "one" else 3),
                                count=_n)
VARIANTS["count-six"] = V("ui six cards", [COMPACT] * 3, count="six")


def _card_html(c: dict) -> str:
    """The inside of a `.card`: its image, content and extra content."""
    img = f'<div class="image"><img src="{DATA_URI}"></div>' if c["image"] else ""
    parts = []
    if c["header"]:
        tag = "a" if c["header_link"] else "div"
        parts.append(f'<{tag} class="header">{c["header"]}</{tag}>')
    if c["meta"]:
        parts.append('<div class="meta">' + "".join(f"<span>{m}</span>" for m in c["meta"])
                     + "</div>")
    if c["description"]:
        parts.append('<div class="description">'
                     + "".join(f"<p>{d}</p>" if len(c["description"]) > 1 else d
                               for d in c["description"]) + "</div>")
    content = f'<div class="content">{"".join(parts)}</div>' if parts else ""
    extra = ('<div class="extra content">' + "".join(f"<a>{e}</a>" for e in c["extra"])
             + "</div>") if c["extra"] else ""
    return img + content + extra


def _is_group(variant: str) -> bool:
    return VARIANTS[variant]["opts"].get("group", True)


def _cards_html(variant: str) -> str:
    """The `.card` children of a `ui cards` group."""
    return "".join(f'<div class="{" ".join(x for x in ("card", _cls(c)) if x)}">'
                   f'{_card_html(c)}</div>' for c in VARIANTS[variant]["cards"])


def inner_html(variant: str) -> str:
    """The specimen root's content: a card's own, or the `ui cards` group around the cards."""
    v = VARIANTS[variant]
    if _is_group(variant):
        return f'<div class="{v["cls"]}">{_cards_html(variant)}</div>'
    return _card_html(v["cards"][0])


MARKUP = "\n".join(
    f'<div class="{v["cls"]}">{_cards_html(n) if _is_group(n) else inner_html(n)}</div>'
    for n, v in VARIANTS.items())


def _token_specs() -> tuple[TokenSpec, ...]:
    """Every token of the library's table, classified by its value."""
    import re

    from fomantic_qt.card import TOKENS
    out = []
    for name, v in TOKENS.items():
        if re.fullmatch(r"#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)", v):
            kind = "colour"
        elif re.match(r"(?:-?[\d.]+(?:px)?\s+){4}(?:#|rgb)", v):
            kind = "shadow"
        elif name.endswith("FontWeight"):
            kind = "weight"
        elif name == "defaultEasing":
            kind = "easing"
        elif name == "defaultDuration":
            kind = "duration"
        elif re.fullmatch(r"-?[\d.]+(px|em|rem)|0", v):
            kind = "length"
        elif re.fullmatch(r"-?[\d.]+", v):
            kind = "number"
        else:
            kind = "text"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()

MAX_DETAIL = 3        # cards whose inner parts are compared
MAX_CARDS = 15
BOX = ("display", "marginTop", "marginRight", "marginBottom", "marginLeft", "width", "maxWidth")
TEXT = ("fontSize", "fontWeight", "lineHeight", "marginTop", "marginBottom", "display")
ROOT_EXTRA = ("display", "width", "maxWidth", "marginTop", "marginRight", "marginBottom",
              "marginLeft", "flexDirection", "transform")


def _parts() -> tuple[Part, ...]:
    out = [Part("self", "", declared=("transform", "display", "width")),
           Part("group", ":scope > .cards",
                declared=("display", "flexWrap", "justifyContent", "marginTop", "marginRight",
                          "marginBottom", "marginLeft", "width"))]
    for k in range(1, MAX_CARDS + 1):
        out.append(Part(f"card{k}", f":scope > .cards > .card:nth-child({k})",
                        declared=(*BOX, "transform", "fontSize")))
    for k in range(1, MAX_DETAIL + 1):
        def both(rest: str, k=k) -> str:
            """``rest`` below the single card (the root: the first card only) or below the
            group's k-th card."""
            in_group = f":scope > .cards > .card:nth-child({k}) > {rest}"
            return f":scope > {rest}, {in_group}" if k == 1 else in_group
        out += [
            Part(f"image{k}", both(".image"), declared=("display",)),
            Part(f"img{k}", both(".image > img"), declared=("display", "width")),
            Part(f"content{k}", both(".content:not(.extra)"),
                 declared=("paddingTop", "paddingLeft", "display", "flexGrow")),
            Part(f"header{k}", both(".content > .header"), declared=TEXT),
            Part(f"meta{k}", both(".content > .meta"), declared=TEXT),
            Part(f"mspan{k}", both(".content > .meta > span:nth-child(1)"),
                 declared=("marginRight", "display")),
            Part(f"desc{k}", both(".content > .description"), declared=TEXT),
            Part(f"extra{k}", both(".extra.content"),
                 declared=("paddingTop", "paddingLeft", "display", "flexGrow")),
            Part(f"elink{k}", both(".extra.content > a"), declared=("display", "fontSize")),
        ]
    return tuple(out)


PARTS = _parts()
SCENARIO_PARTS = {"c1": ".card:nth-child(1)", "c2": ".card:nth-child(2)",
                  "h1": ".header", "b1": ".content:not(.extra)"}


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import card
        old = card.TOKENS[name]
        card.TOKENS[name] = value
        return f"card.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _no_stretch() -> str:
    """A layout bug: a card shorter than its row keeps its own height (`align-items` start)."""
    from fomantic_qt import card
    original = card.layout_card
    card.layout_card = lambda spec, font_px, width, grow=0.0, **kw: original(spec, font_px, width,
                                                                             0.0, **kw)
    return "layout_card: a card never stretches to its row"


def _no_wrap() -> str:
    """A layout bug: the flex row never wraps (every card stays on the first line)."""
    from fomantic_qt import card
    original = card.arrange

    def arrange(specs, **kw):
        kw["avail"] = kw["avail"] * 2
        a = original(specs, **kw)
        a.box.setWidth(kw["avail"] / 2)
        return a
    card.arrange = arrange
    return "arrange: the container is twice as wide, so a row of three does not wrap"


def _percent_float32() -> str:
    """A rounding bug: a calc() percentage is a float32 product, not a double (276, not
    275.99999999999994)."""
    import numpy as np

    from fomantic_qt import card
    original = card.width_of

    def width_of(value, base, em):
        if "calc" not in value:
            return original(value, base, em)
        pct = float(np.float32(float(value[5:value.index("%")]) / 100.0 * base))
        return card._lu(pct - card.length(value.split(" - ")[1].rstrip(")"), em))
    card.width_of = width_of
    return "width_of: a calc() percentage is rounded to float32 first"


def _lift_never() -> str:
    """A cascade bug: `.ui.link.cards .card:hover` never applies (no lift, no new shadow)."""
    from fomantic_qt import card
    card.Cards._lift_target = lambda self, i: 0.0
    return "Cards._lift_target: a hovered link card is never lifted"


def _header_always_blue() -> str:
    """A cascade bug: an `a.header` is always the hover colour."""
    from fomantic_qt import card
    card.Cards.header_target = lambda self, i: self._arr.cards[i].style.header_hover
    return "Cards.header_target: a link header is always the hover colour"


def _paint_header_low() -> str:
    """Paint-only bug: the widget draws the header text 1 px low while its boxes, its declared
    values and the layout function the probes use are unchanged."""
    from fomantic_qt import card
    original = card.Cards.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for pl in self._arr.cards:
            for r in pl.layout.runs:
                if r.role == "header":
                    r.baseline += 1
    card.Cards.__init__ = init
    return "Cards.__init__: the header text is drawn 1 px lower than its box"


def _paint_description_low() -> str:
    """Paint-only bug: the widget draws the description text 1 px low (regular text is probed
    by strips, not by its darkest pixel)."""
    from fomantic_qt import card
    original = card.Cards.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for pl in self._arr.cards:
            for r in pl.layout.runs:
                if r.role == "description":
                    r.baseline += 1
    card.Cards.__init__ = init
    return "Cards.__init__: the description text is drawn 1 px lower than its box"


def _paint_square_image() -> str:
    """Paint-only bug: the image's top corners are square."""
    from fomantic_qt import card
    original = card.rounded
    card.rounded = lambda rect, radius: original(rect, 0.0)
    return "rounded: the image has square corners"


def _paint_no_ring() -> str:
    """Paint-only bug: the 1 px ring of the card's shadow list is missing."""
    from fomantic_qt import card
    original = card.shadows

    def shadows(value):
        return [s for s in original(value) if not (s.blur == 0 and s.spread == 1)]
    card.shadows = shadows
    return "shadows: the 0 0 0 1px ring is dropped"


def _slow_fade() -> str:
    return _token("defaultDuration", "0.2s")()


MUTATIONS = (
    Mutation("token-ring", 1, _token("borderShadow", "0 0 0 1px #d4d4d6")),
    Mutation("token-lift", 1, _token("linkHoverRaiseDistance", "4px")),
    Mutation("token-duration", 1, _token("defaultDuration", "0.2s")),
    Mutation("padding", 2, _token("contentPadding", "1.1em"),
             "every text run is 1.4 px further in and the card 2.8 px taller"),
    Mutation("description-gap", 2, _token("descriptionDistance", "0.6em"),
             "the description starts 1.4 px lower"),
    Mutation("extra-padding", 2, _token("extraPadding", "0.85em 1em"),
             "the extra line is 3 px taller"),
    Mutation("meta-spacing", 2, _token("metaSpacing", "0.5em"),
             "the second meta span is 2.8 px right"),
    Mutation("colour-shadow", 2, _token("red", "#db2829"),
             "the red card's coloured line is one unit off"),
    Mutation("three-width", 2, _token("threeCard", "calc(33.33333333333333% - 2.2em)"),
             "three cards are 2.8 px narrower each"),
    Mutation("card-spacing", 2, _token("fourCardSpacing", "0.8em"),
             "four cards sit 1.4 px further from each other"),
    Mutation("no-stretch", 2, _no_stretch, "a layout bug no token reveals"),
    Mutation("no-wrap", 2, _no_wrap, "a layout bug no token reveals"),
    Mutation("percent-float32", 2, _percent_float32,
             "a rounding bug: three cards come out 0.016 px wider, so a line breaks differently"),
    Mutation("paint-header", 2, _paint_header_low,
             "boxes and declared values are right: only the baseline probes see it"),
    Mutation("paint-description", 2, _paint_description_low,
             "boxes and declared values are right: only the strips above and below the baseline "
             "see it"),
    Mutation("paint-image-corner", 2, _paint_square_image,
             "declared radius and boxes are right: only the pixels at the corner see it"),
    Mutation("paint-ring", 2, _paint_no_ring,
             "the declared box-shadow of the root is untouched: the pixels around it see it"),
    Mutation("paint-regular-colour", 2,
             paint_text_mutation("card", lighter=12, select=lambda px_, w: px_ < 12 or w < 600),
             "regular and 10-11 px runs painted 12 levels lighter: the @4x ink sees it"),
    Mutation("paint-regular-weight", 2,
             paint_text_mutation("card", weight=700, select=lambda px_, w: px_ < 12 or w < 600),
             "regular and 10-11 px runs painted bold: the @4x means see it"),
    Mutation("fade-duration", 3, _slow_fade, "the shadow, the lift and the header fade take 0.2 s"),
    Mutation("lift-ignored", 4, _lift_never, "a hovered link card never lifts"),
    Mutation("header-always-blue", 4, _header_always_blue,
             "an `a.header` is blue without a pointer"),
)


def round_half_up(v: float) -> int:
    import math
    return math.floor(v + 0.5)


def _darkest(img, box, ref):
    left, top, right, bottom = box
    right, bottom = min(right, img.width), min(bottom, img.height)
    best, at = -1, (max(left, 0), max(top, 0))
    for y in range(max(top, 0), bottom):
        for x in range(max(left, 0), right):
            c = img.getpixel((x, y))
            d = sum(abs(a - b) for a, b in zip(c, ref, strict=True))
            if d > best:
                best, at = d, (x, y)
    return at


def _flat_foot(img, box, ref):
    """The column of a flat-bottomed stem in ``box`` (the baseline is its bottom), or None; see
    harness.components.statistic for why only a flat stem is a fair probe under the baseline."""
    left, _, right, base = box
    xs = range(max(left, 0), min(right, img.width))
    if not xs or not 1 <= base < img.height:
        return None

    def dist(p):
        return sum(abs(a - b) for a, b in zip(p, ref, strict=True))

    above = {x: dist(img.getpixel((x, base - 1))) for x in xs}
    below = {x: dist(img.getpixel((x, base))) for x in xs}
    peak = max(above.values())
    flat = [x for x in xs if above[x] >= 0.85 * peak and below[x] <= 6]
    return flat[0] if flat else None


def _qt_image():
    from PySide6.QtGui import QImage
    return QImage.fromData(PNG)


def specs_of(variant: str):
    from fomantic_qt.card import CardSpec
    out = []
    for c in VARIANTS[variant]["cards"]:
        out.append(CardSpec(header=c["header"], image=_qt_image() if c["image"] else None,
                            header_link=c["header_link"], meta=tuple(c["meta"]),
                            description=tuple(c["description"]), extra=tuple(c["extra"]),
                            colour=c["colour"], raised=c["raised"]))
    return out


def qt_options(variant: str) -> dict:
    return {"group": True, **VARIANTS[variant]["opts"], "avail": float(AVAIL)}


def arrangement(variant: str):
    """The Qt arrangement of a variant (no widget): what the probes are placed from."""
    from fomantic_qt.card import arrange
    specs = specs_of(variant)
    return arrange(specs, **qt_options(variant)), specs


class CardComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        out = []
        for v, d in VARIANTS.items():
            if _is_group(v):
                out.append(Specimen(id=f"card-{v}", variant=v, tag="div", classes="",
                                    inner_html=inner_html(v), text="", states=d["states"],
                                    attrs={"style": "display: flow-root"}))
            else:
                out.append(Specimen(id=f"card-{v}", variant=v, tag="div", classes=d["cls"],
                                    inner_html=inner_html(v), text="", states=d["states"]))
        return out

    def browser_state(self, state):
        if state == "hover":
            # a single link card is the root; in a group the first card is hovered
            return BrowserState(force=((None, ("hover",)),))
        if state == "hover-header":
            return BrowserState(force=(("a.header", ("hover",)),))
        return BrowserState()

    def probe_points_for(self, specimen_id, img, style):
        """Per card (the first six in detail): a point of its body, the ring and the shadow
        strips around it, the image's three bands, the divider rules and every text run's ink.
        A specimen whose card moves while it is sampled (``probes``: `moving`) keeps only the
        points a few pixels of movement cannot change; one sampled at the SAME points on both
        sides (tier 3 frames) keeps only the header, whose bold stems are wide enough to find
        at one place on both."""
        from fomantic_qt._box import text_width
        v = specimen_id.removeprefix("card-")
        arr, _ = arrangement(v)
        d = VARIANTS[v]
        mode = d["probes"]
        o = OUTSET
        pts = {}
        single = not _is_group(v)
        inverted = bool(d["opts"].get("inverted"))
        ref = (27, 28, 29) if inverted else (255, 255, 255)
        for k, pl in enumerate(arr.cards):
            ox = o + (0.0 if single else pl.rect.x())
            oy = o + (0.0 if single else pl.rect.y())
            x0, y0 = round_half_up(ox), round_half_up(oy)
            x1, y1 = round_half_up(ox + pl.rect.width()), round_half_up(oy + pl.rect.height())
            mx = (x0 + x1) // 2
            lay = pl.layout
            detail = k < 6
            if mode == "all":
                # below the card: the ring's own row, then the mean of the shadow's near and far
                # strips (a pixel of a stacked, blurred shadow is 2 levels either side of the
                # browser's in 8 bits; the mean of 40 x 2 pixels is not, and a shadow that is
                # offset, blurred or weighted differently moves it by several levels)
                pts[f"c{k}-ring-below"] = (mx, y1)
                pts[f"c{k}-shadow-near"] = (mx - 20, y1 + 1, mx + 20, y1 + 3)
                pts[f"c{k}-shadow-far"] = (mx - 20, y1 + 3, mx + 20, y1 + 6)
            if not detail:
                continue
            pts[f"c{k}-body"] = (x0 + 7, y1 - 6)
            if lay.image is not None:
                for b, dy in enumerate((15, 45, 75)):
                    pts[f"c{k}-band{b}"] = (mx, y0 + dy)
                if mode == "all":    # the image's corners are rounded: not the image's colour
                    pts[f"c{k}-corner-left"] = (x0, y0)
                    pts[f"c{k}-corner-right"] = (x1 - 1, y0)
            if mode == "moving":
                continue
            if mode == "all":
                pts[f"c{k}-left"] = (x0 - 1, (y0 + y1) // 2)
                pts[f"c{k}-right"] = (x1, (y0 + y1) // 2)
                pts[f"c{k}-top"] = (mx, y0 - 1)
                for name, r in (("content", lay.content), ("extra", lay.extra)):
                    if r is not None and (name == "extra" or lay.content_border):
                        ry = round_half_up(oy + r.y())
                        pts[f"c{k}-{name}-rule"] = (mx, ry)
                        pts[f"c{k}-{name}-above"] = (mx, ry - 1)
            for n, run in enumerate(lay.runs):
                if mode == "header" and run.role != "header":
                    continue
                base = round_half_up(oy + run.baseline)
                right = int(ox + run.x + text_width(run.text, run.px, run.weight)) + 2
                box = (int(ox + run.x) - 1, base - round(0.7 * run.px), right, base)
                if run.px < 12 or (run.weight < 600 and not inverted):
                    # regular text, and 10 and 11 px text above all, anti-aliases differently on
                    # the two sides: the darkest pixel of it varies by dE 1-4, the mean of a
                    # strip by 0.2 (measured); a strip above the baseline and one below still
                    # move with the text. The bold header is probed by its darkest pixel, and
                    # so is light text on the dark inverted card: Chromium draws it heavier
                    # (the strip's mean is dE 1.1-1.3 apart), its brightest pixel agrees
                    pts[f"c{k}-foot{n}"] = (box[0], base - 2, right, base)
                    pts[f"c{k}-under{n}"] = (box[0], base, right, base + 2)
                    continue
                pts[f"c{k}-ink{n}"] = _darkest(img, box, ref)
                # a flat stem's foot: only the plain header text has one on both sides
                x = _flat_foot(img, box, ref) if run.text == HEADER else None
                if x is not None:
                    pts[f"c{k}-below-ink{n}"] = (x, base)
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("card probes depend on the specimen: probe_points_for")

    # Small-text pixels (spec, decided 2026-12-07): the regular and the 10-11 px runs are
    # compared at 1x by the mean of a strip above and one below the baseline (which keeps their
    # position), not by a pixel of their ink, which the two rasterisers do not agree on at 1x.
    # Their ink is compared at SMALL_TEXT_SCALE x: each run's solid ink pixel and its padded
    # box's mean. A card that moves while it is sampled (``moving``) or a frame specimen
    # (``header``) keeps no text probes at 1x and none here. 4 is the smallest at which every
    # run's box holds a flat inked pixel on both sides (measured: 24 of 258 boxes hold none at
    # 3x, 0 at 4x; every probe agrees at both, at 4x within dE2000 0.05).
    SMALL_TEXT_SCALE = 4

    def _strip_runs(self, v: str):
        """([(px, width, x, baseline)] of the runs the 1x probes compare by strips, in the
        capture's coordinates, the page colour)."""
        from fomantic_qt._box import text_width
        arr, _ = arrangement(v)
        d = VARIANTS[v]
        inverted = bool(d["opts"].get("inverted"))
        ref = (27, 28, 29) if inverted else (255, 255, 255)
        if d["probes"] in ("moving", "header"):
            return [], ref
        single, o, out = not _is_group(v), OUTSET, []
        for k, pl in enumerate(arr.cards[:6]):      # the cards probed in detail at 1x
            ox = o + (0.0 if single else pl.rect.x())
            oy = o + (0.0 if single else pl.rect.y())
            for run in pl.layout.runs:
                if run.px < 12 or (run.weight < 600 and not inverted):
                    out.append((run.px, text_width(run.text, run.px, run.weight), ox + run.x,
                                round_half_up(oy + run.baseline)))
        return out, ref

    def probe_scales_for(self, specimen_id):
        runs, _ = self._strip_runs(specimen_id.removeprefix("card-"))
        return (self.SMALL_TEXT_SCALE,) if runs else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        runs, ref = self._strip_runs(specimen_id.removeprefix("card-"))
        return scaled_run_probes(img, runs, scale, ref=ref)

    def qt_tokens(self):
        from fomantic_qt.card import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.card import Cards
        return Cards(specs_of(specimen.variant), parent=parent, **qt_options(specimen.variant))

    def qt_set_state(self, widget, state):
        if state == "default":
            widget.set_hover(None)
        elif state == "hover":
            widget.set_hover(0)
        elif state == "hover-header":
            widget.set_hover(0, header=True)
        else:
            raise ValueError(state)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return _measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.card import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {"header-colour": widget.header_colour(0).name(QColor.NameFormat.HexArgb)}

    def qt_frame_parts(self, widget):
        return {"card1": {"transform": _matrix(widget.lift_px(0))}} if widget.group else {
            "self": {"transform": _matrix(widget.lift_px(0))}}

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        k = {"c1": 0, "c2": 1}.get(part)
        lay = widget.arrangement().cards[0].layout
        if k is not None:
            r = widget.card_rect_now(k)
        elif part == "h1":
            r = lay.header.translated(widget.card_rect_now(0).topLeft())
        elif part == "b1":
            r = lay.content.translated(widget.card_rect_now(0).topLeft())
        else:
            raise KeyError(part)
        return widget, QPoint(round(r.center().x()), round(r.center().y()))

    def qt_hover_card(self, widget):
        return widget.hover_card()

    def qt_lifts(self, widget):
        return "|".join(f"{round(widget.lift_px(i), 4):g}"
                        for i in range(len(widget.arrangement().cards)))

    def qt_header_colours(self, widget):
        out = []
        for i in range(len(widget.arrangement().cards)):
            c = widget.header_colour(i)
            out.append(f"{c.red()},{c.green()},{c.blue()},{round(c.alphaF(), 4):g}")
        return "|".join(out)


def _matrix(lift: float) -> str:
    return "none" if lift == 0 else f"matrix(1, 0, 0, 1, 0, {round(lift, 4):g})"


def _rect(r, ox: float = 0.0, oy: float = 0.0) -> dict:
    return {"x": r.x() + ox, "y": r.y() + oy, "width": r.width(), "height": r.height()}


def _px(v: float) -> str:
    from fomantic_qt._css import fmt_px
    return fmt_px(v)


def _computed(value: str, em: float = 14.0) -> str:
    """A token length as a browser reports the computed value: the float32 product, not the
    LayoutUnit the layout uses (0.3em of 14 px is 4.2px, laid out as 4.1875)."""
    import numpy as np
    v = value.strip()
    if v == "0":
        return "0px"
    if v.endswith("em"):
        return _px(float(np.float32(v[:-2]) * np.float32(em)))
    return v


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import card as K
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import colour, css_colour

    T = K.TOKENS
    arr = widget.arrangement()
    o = float(K.PAINT_OUTSET)
    group = widget.group
    text = css_colour(colour(T["textColor"]))
    parts = {}
    for k, pl in enumerate(arr.cards, start=1):
        st, lay = pl.style, pl.layout
        em = st.font_px
        r = widget.card_rect_now(k - 1)
        ox, oy = r.x(), r.y()                              # the card's origin, in the widget
        t = widget.lift_progress(k - 1)
        card_box = Box(background=K.mix(st.background, st.hover_background, t),
                       color=colour(T["textColor"]), radius=st.radius,
                       shadows=widget.shadows_now(k - 1), font_px=em)
        if group and k <= MAX_CARDS:
            parts[f"card{k}"] = {"rect": _rect(r), "style": {
                **card_box.part_css(),
                "display": "flex", "width": _px(r.width()), "maxWidth": "100%",
                "marginTop": _px(pl.margin[0]), "marginRight": _px(pl.margin[1]),
                "marginBottom": _px(pl.margin[2]), "marginLeft": _px(pl.margin[3]),
                "transform": _matrix(widget.lift_px(k - 1)), "fontSize": _px(em)}}
        if k > MAX_DETAIL:
            continue
        sfx = str(k)
        first_radius = st.radius
        first = "image" if lay.image is not None else ("content" if lay.content is not None
                                                       else "extra")
        if lay.image is not None:
            # a horizontal card's `<img>` is a flex container (`display: flex`) as tall as the
            # picture, not the box, with only its left corners rounded; the box, the card's
            # first child, keeps the top two (`:first-child { border-radius: ... !important }`)
            right_r = 0.0 if lay.horizontal else first_radius
            parts[f"image{sfx}"] = {"rect": _rect(lay.image, ox, oy), "style": plain_part({
                "color": text, "display": "block",
                "backgroundColor": css_colour(colour(T["imageBackground"])),
                "borderTopLeftRadius": _px(first_radius),
                "borderTopRightRadius": _px(first_radius)})}
            parts[f"img{sfx}"] = {"rect": _rect(lay.img if lay.img is not None else lay.image,
                                                ox, oy), "style": plain_part({
                "color": text, "display": "flex" if lay.horizontal else "block",
                "width": _px(lay.image.width()),
                "borderTopLeftRadius": _px(first_radius),
                "borderTopRightRadius": _px(right_r)})}
        if lay.content is not None:
            top_r = first_radius if first == "content" else 0.0
            style = {"color": text, "display": "block", "paddingTop": _px(K.length(
                T["contentPadding"], em)), "paddingLeft": _px(K.length(T["contentPadding"], em)),
                "flexGrow": "1", "borderTopWidth": _px(lay.content_border),
                "borderTopColor": css_colour(st.divider),
                "borderTopLeftRadius": _px(top_r), "borderTopRightRadius": _px(top_r)}
            parts[f"content{sfx}"] = {"rect": _rect(lay.content, ox, oy),
                                      "style": plain_part(style)}
        hpx = K.f32(K.f32(1.28571429) * K.f32(em))
        line = _px(float(T["lineHeight"][:-2]) * 14.0)           # 19.999px, as the page inherits
        if lay.header is not None:
            parts[f"header{sfx}"] = {"rect": _rect(lay.header, ox, oy), "style": plain_part({
                "color": css_colour(widget.header_colour(k - 1)), "fontSize": _px(hpx),
                "fontWeight": "700", "lineHeight": _px(K.f32(K.f32(1.28571429) * K.f32(hpx))),
                "marginTop": _px(K.f32(K.f32(-0.21425) * K.f32(hpx))), "marginBottom": "0px",
                "display": "block"})}
        if lay.meta is not None:
            parts[f"meta{sfx}"] = {"rect": _rect(lay.meta, ox, oy), "style": plain_part({
                "color": css_colour(st.meta), "fontSize": _px(em), "fontWeight": "400",
                "lineHeight": line, "marginTop": "0px", "marginBottom": "0px",
                "display": "block"})}
            parts[f"mspan{sfx}"] = {"rect": _rect(lay.meta_spans[0], ox, oy),
                                    "style": plain_part({
                                        "color": css_colour(st.meta),
                                        "marginRight": _computed(T["metaSpacing"], em)
                                        if len(lay.meta_spans) > 1 else "0px",
                                        "display": "inline"})}
        if lay.description is not None:
            prev = lay.header is not None or lay.meta is not None
            parts[f"desc{sfx}"] = {"rect": _rect(lay.description, ox, oy), "style": plain_part({
                "color": css_colour(st.description), "fontSize": _px(em), "fontWeight": "400",
                "lineHeight": line,
                "marginTop": _computed(T["descriptionDistance"], em) if prev else "0px",
                "marginBottom": "0px", "display": "block"})}
        if lay.extra is not None:
            ep = K.box4(T["extraPadding"], em)
            parts[f"extra{sfx}"] = {"rect": _rect(lay.extra, ox, oy), "style": plain_part({
                "color": css_colour(st.extra), "display": "block", "flexGrow": "0",
                "paddingTop": _px(ep[0]), "paddingLeft": _px(ep[3]),
                "borderTopWidth": _px(K.px(T["extraDivider"].split()[0])),
                "borderTopColor": css_colour(st.extra_divider)})}
            parts[f"elink{sfx}"] = {"rect": _rect(lay.extra_links[0], ox, oy),
                                    "style": plain_part({"color": css_colour(st.extra_link),
                                                         "display": "inline",
                                                         "fontSize": _px(em)})}
    if group:
        g, gm = arr.group, arr.group_margin
        parts["group"] = {"rect": _rect(g, o, o), "style": plain_part({
            "color": text, "display": "flex", "flexWrap": "wrap",
            "justifyContent": "center" if widget._opts["centered"] else "normal",
            "marginTop": _px(gm[0]), "marginRight": _px(gm[1]), "marginBottom": _px(gm[2]),
            "marginLeft": _px(gm[3]), "width": _px(g.width())})}
        box = widget.box_dict()
        style = {**Box(background=QColor(0, 0, 0, 0), color=colour(T["textColor"]),
                       font_px=14.0).css(), "color": text, "display": "flow-root",
                 "width": _px(box["width"]), "maxWidth": "none", "marginTop": "0px",
                 "marginRight": "0px", "marginBottom": "0px", "marginLeft": "0px",
                 "flexDirection": "row", "transform": "none"}
        parts["self"] = {"rect": box, "style": plain_part(dict(style))}
        return {"style": style, "parts": parts, "box": box}
    pl = arr.cards[0]
    st = pl.style
    box = _rect(widget.card_rect_now(0))
    t = widget.lift_progress(0)
    side = _px(pl.rect.x()) if widget._opts["centered"] else "0px"
    style = {**Box(background=K.mix(st.background, st.hover_background, t),
                   color=colour(T["textColor"]), radius=st.radius,
                   shadows=widget.shadows_now(0), font_px=14.0).css(), "color": text,
             "display": "flex", "width": _px(pl.rect.width()),
             "maxWidth": "9999px" if widget._opts["fluid"] else "100%",
             "marginTop": "0px", "marginBottom": "0px", "marginLeft": side, "marginRight": side,
             "flexDirection": "row" if pl.layout.horizontal else "column",
             "transform": _matrix(widget.lift_px(0))}
    parts["self"] = {"rect": box, "style": plain_part({
        **style, "borderTopRightRadius": _px(st.radius)})}
    return {"style": style, "parts": parts, "box": box}


# the specimen's cards: the root itself for a single card, else the group's `.card`s
CARDS_JS = "(el.matches('.card') ? [el] : [...el.querySelectorAll('.card')])"


def _frame_values() -> tuple[FrameValue, ...]:
    return (FrameValue("header-colour", "header1", "color", "colour"),)


COMPONENT = CardComponent(
    name="card",
    fomantic_type="view",
    fomantic_name="card",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "card"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    transitions=(TransitionSample("card-link-fade", "hover"),
                 TransitionSample("card-header-link-fade", "hover-header")),
    timing_specimen="card-link-fade",
    timing_parts=("card1", "card2", "header1"),
    frame_values=_frame_values(),
    observables=(
        Observable("hover-card",
                   f"{CARDS_JS}.findIndex(c => c.matches(':hover'))", "qt_hover_card"),
        Observable("lifts",
                   f"{CARDS_JS}.map(c => {{ const m = getComputedStyle(c).transform; "
                   "return m === 'none' ? '0' : String(parseFloat(m.slice(7, -1).split(',')[5])); "
                   "}).join('|')", "qt_lifts"),
        Observable("header-colours",
                   "[...el.querySelectorAll('.header')].map(h => { const m = "
                   "getComputedStyle(h).color.match(/[\\d.]+/g); return m[0] + ',' + m[1] + ',' "
                   "+ m[2] + ',' + (m[3] === undefined ? '1' : m[3]); }).join('|')",
                   "qt_header_colours"),
    ),
    scenario_parts=SCENARIO_PARTS,
    capture_outset=OUTSET,
    mutations=MUTATIONS,
)
