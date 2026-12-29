# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for the sizes of a button, `ui mini button` to `ui massive button` (#116).

Own markup (the markup policy in harness.component). A button with a text and one with an icon alone
are in all eight sizes; `mini` and the usual size also in the states hover, active and disabled. The
other forms (a labeled icon on each side, an inline icon on each side, circular) are in the smallest
and the largest size. The icon's shape is n/a, as in `button-icon`.

The text is probed too: a size has a padding with a fraction of a pixel, so a text could be a pixel
too high or too low while each box is right.
"""

from __future__ import annotations

from fomantic_qt._box import baseline
from harness.component import Mutation, Part, Specimen, TokenSpec, TransitionSample
from harness.components import button as _button
from harness.components import button_icon as _icon
from harness.components._ink import run_probes

SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")
STATES = ("default", "hover", "active")
ICON, RIGHT_ICON, TEXT = _icon.ICON, _icon.RIGHT_ICON, "Like"
CELL = 80       # a massive button is 62 px tall

# form -> (the words before `button`, inner html, text, Button kwargs)
FORMS: dict[str, tuple[str, str, str, dict]] = {
    "text": ("", TEXT, TEXT, {}),
    "icon": ("icon", ICON, "", {"icon": "heart"}),
    "labeled": ("labeled icon", f"{ICON}{TEXT}", TEXT, {"icon": "heart", "labeled": True}),
    "right-labeled": ("right labeled icon", f"{ICON}{TEXT}", TEXT,
                      {"icon": "heart", "labeled": True, "icon_side": "right"}),
    "inline": ("", f"{ICON}{TEXT}", TEXT, {"icon": "heart"}),
    "inline-right": ("basic", f"{TEXT}{RIGHT_ICON}", TEXT,
                     {"icon": "heart", "icon_side": "right", "variant": "basic"}),
    "circular": ("circular icon", ICON, "", {"icon": "heart", "circular": True}),
}


def _classes(form: str, size: str, disabled: bool = False) -> str:
    # (a page writes no class for the usual size)
    words = ["ui", "" if size == "medium" else size, "disabled" if disabled else "", FORMS[form][0], "button"]
    return " ".join(filter(None, words))


ROWS = [*((form, size) for form in ("text", "icon") for size in SIZES),
        *((form, size) for form in list(FORMS)[2:] for size in ("mini", "massive"))]
WANTED = {f"{form}-{size}": _classes(form, size) for form, size in ROWS}
MARKUP = "\n".join(f'<button class="{WANTED[f"{form}-{size}"]}">{FORMS[form][1]}</button>' for form, size in ROWS)

TOKEN_SPECS: tuple[TokenSpec, ...] = (*_icon.TOKEN_SPECS,
                                      *(TokenSpec(s, "length") for s in SIZES if s != "medium"))


# -- mutations ---------------------------------------------------------------

def _padding_stays() -> str:
    from fomantic_qt import button
    original = button._em

    def em(name, size):
        return original(name, "medium" if name.endswith("Padding") else size)
    button._em = em
    return "button._em: the padding is that of the usual size"


def _icon_stays() -> str:
    from fomantic_qt import button
    original = button.Button._base_layout

    def layout(self):
        lay = original(self)
        if self.icon_name() and not self.text():
            lay.icon.setWidth(lay.icon.width() * 14 / button._em("medium", self.size_name))
        return lay
    button.Button._base_layout = layout
    return "Button._base_layout: the icon alone has the width of the usual size"


def _radius_follows() -> str:
    from fomantic_qt import button
    original = button.Button.corner_radius
    button.Button.corner_radius = lambda self, corner: (
        original(self, corner) * button._em("medium", self.size_name) / 14)
    return "Button.corner_radius: the corners grow with the font"


def _text_lower() -> str:
    from fomantic_qt import button
    original = button.draw_centred
    button.draw_centred = lambda p, rect, text, base=None: original(
        p, rect.translated(0.0, 1.0), text, None if base is None else base + 1)
    return "button.draw_centred: the text is a pixel lower"


def _tiny_is_small() -> str:
    from fomantic_qt import button
    button.EXTRA_TOKENS["tiny"] = "13px"
    return "button.EXTRA_TOKENS['tiny']: 12px -> 13px"


MUTATIONS = (
    Mutation("token-size", 1, _tiny_is_small, "`tiny` has the font size of `small`"),
    Mutation("padding", 2, _padding_stays, "the padding does not follow the font"),
    Mutation("icon-width", 2, _icon_stays, "the icon does not follow the font"),
    Mutation("radius", 2, _radius_follows, "the corners are in rem and must not follow the font"),
    Mutation("text-height", 2, _text_lower, "only the pixels of the text move"),
    Mutation("duration", 3, _button._transition("background-color", "duration", "150ms")),
    Mutation("icon-click", 4, _icon._icon_ignores_clicks),
)


class ButtonSizesComponent(_icon.ButtonIconComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()
        out = []
        for form, size in ROWS:
            _words, inner, text, _kw = FORMS[form]
            states = STATES if form in ("text", "icon") and size in ("mini", "medium") else ("default",)

            def spec(disabled, states):
                return Specimen(id=f"bs-{form}-{size}{'-disabled' if disabled else ''}", variant=f"{form}:{size}",
                                tag="button", classes=_classes(form, size, disabled), inner_html=inner,
                                text=text, states=states, disabled=disabled, cell_px=CELL)
            out.append(spec(False, states))
            if len(states) > 1:
                out.append(spec(True, ("disabled",)))
        return out

    def probe_points(self, img, style):
        from harness.values import parse_px
        em = parse_px(style["fontSize"])
        w, h = img.size
        pts = {"background": (max(int(parse_px(style["paddingLeft"]) // 2), 2), 2),
               "edge-top": (w // 2, 0), "edge-left": (0, h // 2)}
        for side, x in (("paddingLeft", round(1.2857 * em)), ("paddingRight", w - round(1.2857 * em))):
            if parse_px(style[side]) > 3.5 * em:        # the middle of a labeled icon, over its glyph
                pts["tint"] = (x, 3)
        return pts

    def probe_points_for(self, specimen_id, img, style):
        """Also the height of the text of a button without an icon: a stem's foot and the pixel under it
        (``_ink.run_probes``). Not the darkest pixel: a stem of 11 px bold text covers no pixel in Qt. And
        not in a disabled button: Fomantic fades the finished button, Qt each thing in it, so a text over
        its grey is a little darker (176 for 180), in the usual size too."""
        from harness.values import parse_px
        pts = self.probe_points(img, style)
        if not specimen_id.startswith("bs-text-") or specimen_id.endswith("-disabled"):
            return pts
        em, left = parse_px(style["fontSize"]), parse_px(style["paddingLeft"])
        base = round(baseline(parse_px(style["paddingTop"]), em, em, 700))
        return {**pts, **run_probes(img, [(em, img.size[0] - 2 * left, left, base, "fb")],
                                    ref=img.getpixel(pts["background"]), prefix="text-")}

    def frame_probe_points_for(self, specimen_id, img, style):
        return self.probe_points(img, style)        # (a text does not move in a transition of colours)

    def qt_tokens(self):
        from fomantic_qt.button import EXTRA_TOKENS
        from fomantic_qt.tokens import TOKENS
        merged = {**TOKENS, **EXTRA_TOKENS}
        return {t.name: merged[t.name] for t in TOKEN_SPECS}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button import Button
        form, size = specimen.variant.split(":")
        kw = dict(FORMS[form][3])
        b = Button(specimen.text, kw.pop("variant", "default"), parent, size=size, **kw)
        b.setEnabled(not specimen.disabled)
        b.resize(b.sizeHint())
        return b

    def qt_measure(self, widget):
        from fomantic_qt._css import fmt_px
        if widget.icon_name() is None:
            return _button.ButtonComponent.qt_measure(self, widget)
        out = super().qt_measure(widget)
        if widget.is_circular():        # `border-radius: 10em`, which only the paint clamps
            out["style"]["borderTopLeftRadius"] = fmt_px(widget._em("circularRadius"))
        return out


COMPONENT = ButtonSizesComponent(
    name="button-sizes",
    fomantic_type="element",
    fomantic_name="button",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "button", "icon"),
    viewport=(400, 16 * 2 + CELL * (len(ROWS) + 4)),
    token_specs=TOKEN_SPECS,
    parts=(Part("icon", ".icon", kind="icon", declared=("fontSize",)),),
    scenario_parts={"icon": ".icon"},
    transitions=(TransitionSample("bs-text-mini", "hover"),),
    timing_specimen="bs-text-mini",
    frame_values=(),
    mutations=MUTATIONS,
)
