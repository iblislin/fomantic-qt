# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `span.ui.text`: the sizes mini to massive, the text
colours and their `inverted` forms, the `error` / `info` / `success` /
`warning` emphasis colours and `disabled`.

Own markup (the markup policy in harness.component): one `<span>` per variant,
written from text.css's class names. The specimen is the inline `<span>`, so
its box is the inline box of the text (`getBoundingClientRect` of an inline
element: the text's advance wide, the font's rounded ascent plus descent tall,
not the `line-height: 1` line around it).

The colour variants carry `big` (28 px) as well, so that their stems are wide
enough to hold a fully covered pixel: the pixel probes then compare the
painted ink colour of every colour (exact, since a covered pixel is the colour
itself), not only the declared one. A plain 14 px `ui text` and a plain
`ui red text` cover the colour rule on its own. Specimens under 28 px are
probed at 3x to 8x (``probe_scales_for``, spec: small-text pixels): their
solid ink and the mean colour of their box. Those probes found that Qt's font
engine rounds a fractional pixel size (5.6 px was drawn as 6 px, 10.5 px as
11 px: `mini`'s box mean dE2000 1.07 to 1.64 at every scale from 3x to 8x);
the widget now draws through ``_box.draw_text`` (0.01 at 8x), and the
``fractional-rounded`` mutation brings Qt's rounding back.

A 112 px `massive` line box (and the 134 px content area its rect covers) is
taller than a 60 px gallery cell, so the cells are ``CELL_PX`` tall.
"""

from __future__ import annotations

from harness.component import Component, Mutation, Specimen, TokenSpec
from harness.components._ink import scaled_run_probes

from fomantic_qt import text as _text

TEXT = "Text"
CELL_PX = 140
VIEWPORT_W = 400
PAGE_PAD = 16
INK_MIN_PX = 28.0   # the smallest size whose stems always contain a fully covered pixel

# variant -> (class list, Text kwargs, state)
VARIANTS: dict[str, tuple[str, dict, str]] = {
    "plain": ("ui text", {}, "default"),
    "red": ("ui red text", {"colour_name": "red"}, "default"),
    **{s: (f"ui {s} text", {"size": s}, "default") for s in _text.SIZES},
    **{f"big-{c}": (f"ui big {c} text", {"colour_name": c, "size": "big"}, "default")
       for c in _text.COLOURS},
    **{f"inverted-{c}": (f"ui big inverted {c} text",
                         {"colour_name": c, "inverted": True, "size": "big"}, "default")
       for c in _text.COLOURS},
    **{s: (f"ui big {s} text", {"state": s, "size": "big"}, "default") for s in _text.STATES},
    "disabled": ("ui disabled text", {"disabled": True}, "disabled"),
    "big-disabled": ("ui big disabled text", {"disabled": True, "size": "big"}, "disabled"),
}
MARKUP = "\n".join(f'<span class="{cls}">{TEXT}</span>' for cls, _, _ in VARIANTS.values())
# One class set per variant, for the extractor (several share element text, none a class set).
WANTED = {v: cls for v, (cls, _, _) in VARIANTS.items()}

COLOUR_TOKENS = (
    "primaryColor", "secondaryColor", "red", "orange", "yellow", "olive", "green", "teal",
    "blue", "violet", "purple", "pink", "brown", "grey", "black",
    "lightPrimaryColor", "lightSecondaryColor", "lightRed", "lightOrange", "lightYellow",
    "lightOlive", "lightGreen", "lightTeal", "lightBlue", "lightViolet", "lightPurple",
    "lightPink", "lightBrown", "lightGrey", "lightBlack",
    "negativeColor", "infoColor", "positiveColor", "warningColor",
)
TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("textColor", "colour"),
    TokenSpec("lineHeight", "number"),
    TokenSpec("disabledOpacity", "number"),
    *(TokenSpec(s, "length") for s in _text.SIZES),
    *(TokenSpec(c, "colour") for c in COLOUR_TOKENS),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import text
        old = text.TOKENS[name]
        text.TOKENS[name] = value
        return f"text.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _inverted_ignored() -> str:
    """A cascade bug: `inverted` never reaches the colour (no token is wrong)."""
    from fomantic_qt import text
    original = text.resolve

    def resolve(colour_name=None, inverted=False, *a, **kw):
        return original(colour_name, False, *a, **kw)
    text.resolve = resolve
    return "resolve: `inverted` is ignored"


def _state_loses_to_colour() -> str:
    """A cascade bug: an emphasis state paints the plain colour (state rules are
    declared after the colours in text.css, so they win)."""
    from fomantic_qt import text
    original = text.resolve

    def resolve(colour_name=None, inverted=False, state=None, *a, **kw):
        s = original(colour_name, inverted, None, *a, **kw)
        if state:
            s.color = text.colour(text.TOKENS["textColor"])
        return s
    text.resolve = resolve
    return "resolve: an emphasis state keeps the page colour"


def _paint_black() -> str:
    """Paint-only bug: the text is painted in the page colour while the declared
    colour is right, which only the pixel probes on a stem can see."""
    from PySide6.QtGui import QColor, QPainter

    from fomantic_qt import text
    from fomantic_qt._box import font

    def paint(self, event) -> None:
        s = self.style_now()
        lay = self.layout_now()
        p = QPainter(self)
        p.setOpacity(s.opacity)
        p.setFont(font(s.font_px, s.font_weight))
        p.setPen(QColor(0, 0, 0, 222))
        p.drawText(text.QPointF(0.0, lay.ascent), self._text)
        p.end()
    text.Text.paintEvent = paint
    return "Text.paintEvent: the ink is rgba(0, 0, 0, 0.87), not the declared colour"


def _baseline_one_low() -> str:
    """Paint-only bug: the baseline is 1 px low; the declared values and the box are
    unchanged, so only the probes just above and below the baseline see it."""
    from PySide6.QtGui import QPainter

    from fomantic_qt import text
    from fomantic_qt._box import font

    def paint(self, event) -> None:
        s = self.style_now()
        lay = self.layout_now()
        p = QPainter(self)
        p.setOpacity(s.opacity)
        p.setFont(font(s.font_px, s.font_weight))
        p.setPen(s.color)
        p.drawText(text.QPointF(0.0, lay.ascent + 1), self._text)
        p.end()
    text.Text.paintEvent = paint
    return "Text.paintEvent: the baseline is 1 px lower"


def _small_paint(lighter=0, weight=None, grow=0.0):
    """Paint-only bug on the specimens under INK_MIN_PX (the ones only the scaled probes see): the
    pen colour, the weight or the size is off; declared values and the box stay right."""
    def apply() -> str:
        from PySide6.QtGui import QColor, QPainter

        from fomantic_qt import text
        from fomantic_qt._box import font
        original = text.Text.paintEvent

        def paint(self, event) -> None:
            s = self.style_now()
            if s.font_px >= INK_MIN_PX:
                return original(self, event)
            lay = self.layout_now()
            c = QColor(s.color)
            c.setRgb(*(min(255, v + lighter) for v in (c.red(), c.green(), c.blue())),
                     c.alpha())
            p = QPainter(self)
            p.setOpacity(s.opacity)
            p.setFont(font(s.font_px + grow, weight or s.font_weight))
            p.setPen(c)
            p.drawText(text.QPointF(0.0, lay.ascent), self._text)
            p.end()
        text.Text.paintEvent = paint
        what = (f"pen +{lighter} levels" if lighter else f"weight {weight}" if weight
                else f"size +{grow} px")
        return f"Text.paintEvent: text under {INK_MIN_PX:g} px is painted with {what}"
    return apply


def _fractional_rounded() -> str:
    """Paint-only bug: the text is drawn with QPainter.drawText, which rounds a fractional
    size to whole pixels (what the widget did before ``_box.draw_text``)."""
    from fomantic_qt import text
    text.draw_text = lambda p, pos, s: p.drawText(pos, s)
    return "Text.paintEvent: a fractional size is drawn at Qt's rounded whole size"


MUTATIONS = (
    Mutation("token-colour", 1, _token("lightTeal", "#6dfffe")),
    Mutation("fractional-rounded", 2, _fractional_rounded,
             "5.6 px drawn as 6 px: only the scaled probes on mini see it"),
    Mutation("paint-small-colour", 2, _small_paint(lighter=12),
             "small text painted 12 levels lighter: only the scaled probes see it"),
    Mutation("paint-small-weight", 2, _small_paint(weight=700),
             "small text painted bold: only the scaled probes see it"),
    Mutation("paint-small-size", 2, _small_paint(grow=1.0),
             "small text painted 1 px larger: only the scaled probes see it"),
    Mutation("token-size", 1, _token("small", "0.8em")),
    Mutation("size", 2, _token("huge", "3.5em"), "the huge text is 7 px smaller"),
    Mutation("disabled-opacity", 2, _token("disabledOpacity", "0.5")),
    Mutation("line-height", 2, _token("lineHeight", "1.1"),
             "line-height: 1 is the only declaration of the line box"),
    Mutation("inverted", 2, _inverted_ignored, "a cascade bug no token reveals"),
    Mutation("state-order", 2, _state_loses_to_colour, "a cascade bug no token reveals"),
    Mutation("paint-colour", 2, _paint_black,
             "only the ink pixel probes on the 28 px specimens see it"),
    Mutation("baseline", 2, _baseline_one_low,
             "only the probes at the stem's foot and just below the baseline see it"),
)


def _darkest(img, box=None):
    """(x, y) of the pixel farthest from white (the covered ink pixel) in ``box``
    (left, top, right, bottom; default the whole image)."""
    left, top, right, bottom = box or (0, 0, img.width, img.height)
    best, at = -1, (left, top)
    for y in range(top, bottom):
        for x in range(left, right):
            d = sum(255 - c for c in img.getpixel((x, y)))
            if d > best:
                best, at = d, (x, y)
    return at


class TextComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        out = []
        for variant, (cls, _, state) in VARIANTS.items():
            out.append(Specimen(id=f"text-{variant}", variant=variant, tag="span", classes=cls,
                                inner_html=TEXT, text=TEXT, states=(state,),
                                disabled=state == "disabled"))
        return out

    def probe_points(self, img, style):
        """Two blank corners of the box and, for a 28 px or larger specimen, the
        painted ink: the covered pixel of its stem, the stem's foot (the last row
        above the baseline) and the pixel just below the baseline."""
        w, h = img.size
        pts = {"corner-top-left": (0, 0), "corner-bottom-right": (w - 1, h - 1)}
        fs = float(style["fontSize"][:-2])
        if fs >= INK_MIN_PX:
            asc, _ = _text.inline_box(fs)
            pts["ink"] = _darkest(img)
            foot = _darkest(img, (0, asc - 1, w, asc))
            pts["stem-foot"] = foot
            pts["below-baseline"] = (foot[0], asc)
        return pts

    # Small-text pixels (spec, decided 2026-12-07): a specimen under INK_MIN_PX has no fully
    # covered pixel both rasterisers agree on at 1x, so its ink is probed at a larger scale:
    # the run's solid ink pixel and the mean colour of its box (``_ink.scaled_run_probes``).
    # (smallest font px, scale): the smallest scale at which both sides' stems hold a flat
    # inked pixel, measured on these specimens at 3x, 4x, 6x and 8x: 14 to 16 px at 3x, 10.5 px
    # from 4x (Qt's has none at 3x), 7 px from 6x and 5.6 px only at 8x (Chromium's none at 6x).
    SCALES = ((14.0, 3), (10.0, 4), (7.0, 6), (0.0, 8))

    @staticmethod
    def _font_px(variant: str) -> float:
        from fomantic_qt.text import resolve
        kw = VARIANTS[variant][1]
        return resolve(kw.get("colour_name"), kw.get("inverted", False), kw.get("state"),
                       size=kw.get("size")).font_px

    def probe_scales_for(self, specimen_id):
        fs = self._font_px(specimen_id.removeprefix("text-"))
        if fs >= INK_MIN_PX:
            return ()
        return (next(s for least, s in self.SCALES if fs >= least),)

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        fs = float(style["fontSize"][:-2])
        asc, _ = _text.inline_box(fs)
        return scaled_run_probes(img, [(fs, img.width / scale, 0.0, asc)], scale,
                                 ref=(255, 255, 255))

    def qt_tokens(self):
        from fomantic_qt.text import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.text import Text
        w = Text(specimen.text, parent=parent, **VARIANTS[specimen.variant][1])
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import Box
        from fomantic_qt._css import fmt_px
        from PySide6.QtGui import QColor

        s = widget.style_now()
        style = {**Box(background=QColor(0, 0, 0, 0), color=s.color, font_px=s.font_px,
                       font_weight=s.font_weight, opacity=s.opacity).css(),
                 "lineHeight": fmt_px(s.line_height)}
        return {"style": style, "parts": {}, "box": widget.box_dict()}


COMPONENT = TextComponent(
    name="text",
    fomantic_type="element",
    fomantic_name="text",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "text"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL_PX * len(VARIANTS)),
    cell_px=CELL_PX,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    declared_extra=("lineHeight",),
    mutations=MUTATIONS,
)
