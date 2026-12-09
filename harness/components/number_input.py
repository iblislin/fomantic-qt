# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.input` holding an `<input type="number">`: a plain number input
and one with a unit (`right labeled`).

Fomantic styles a number input exactly as a text input (input.less has no rule for
`type=number`), so this module reuses the `input` component's tokens, parts, measurement and
mutations and changes only the markup and the Qt widget (`fomantic_qt.number_input`). The
value's text is probed (`_ink.run_probes`) so a spin box that places it differently fails.
"""

from __future__ import annotations

from harness.component import FrameValue, Mutation, Observable, Part, Specimen, TransitionSample
from harness.components import input as _input
from harness.components._ink import probe_flags, run_probes

VALUE, MINIMUM, MAXIMUM, STEP = 30, 0, 100, 1
NUMBER = f'<input type="number" value="{VALUE}" min="{MINIMUM}" max="{MAXIMUM}" step="{STEP}">'
VARIANTS = {
    "default": ("ui input", NUMBER),
    "unit": ("ui right labeled input", NUMBER + '<div class="ui label">sec</div>'),
}
MARKUP = "\n".join(f'<div class="{cls}">{inner}</div>' for cls, inner in VARIANTS.values())
STATES = {"default": ("default", "focus"), "unit": ("default", "focus")}
QT_KWARGS = {"default": {}, "unit": {"unit": "sec"}}
# Chromium's box for min 0, max 100, step 1: size 3 (8 x 3 + 19 - 8 = 35) + the 15 px spin button
# + 2 x 14 padding + 2 x 1 border = 80 px wide; the spin button (15 x 16) starts at x 50, y 11
NUMBER_WIDTH, SPIN_X, SPIN_Y = 80, 50, 11


def _up_key_does_nothing() -> str:
    from PySide6.QtCore import Qt

    from fomantic_qt import number_input as fni
    original = fni._IntEditor.keyPressEvent

    def key_press(self, event):
        if event.key() == Qt.Key.Key_Up:
            event.ignore()
            return
        original(self, event)
    fni._IntEditor.keyPressEvent = key_press
    return "_IntEditor.keyPressEvent: Up no longer steps the value"


def _spin_not_reserved() -> str:
    from fomantic_qt import number_input as fni
    fni.NumberInput._decoration_width = lambda self: 0.0
    return "NumberInput._decoration_width: the 15 px spin button takes no room"


def _spin_arrow_shifted() -> str:
    from fomantic_qt import number_input as fni
    fni.SPIN_BUTTON["up_rows"] = (3, 4, 5, 6)
    return "SPIN_BUTTON: the up arrow sits one row low"


MUTATIONS = (
    Mutation("token-colour", 1, _input._token("focusBorderColor", "#85b7da")),
    Mutation("padding", 2, _input._token("horizontalPadding", "15px")),
    Mutation("spin-room", 2, _spin_not_reserved),
    Mutation("spin-arrow", 2, _spin_arrow_shifted),
    Mutation("right-seam", 2, _input._right_seam_on_the_left),
    Mutation("duration", 3, _input._token("defaultDuration", "150ms")),
    Mutation("up-key", 4, _up_key_does_nothing),
)


class NumberInputComponent(_input.InputComponent):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"number-{v}", variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=el.text, states=STATES[v])
                for v, el in found.items()]

    def probe_points_for(self, specimen_id, img, style):
        pts = dict(self.probe_points(img, style))
        _, h = img.size
        if specimen_id == "number-unit":
            pts["seam"] = (NUMBER_WIDTH - 1, h // 2)      # the <input>'s last column
        # the spin button (shown while focused): its background and the up arrow's tip row
        pts["spin-bg"] = (SPIN_X + 1, SPIN_Y + 1)
        pts["spin-arrow"] = (SPIN_X + 6, SPIN_Y + 2)
        pts.update(self.value_probes(img))
        return pts

    def frame_probe_points_for(self, specimen_id, img, style):
        """A tier 3 frame is probed at points picked from the reference frame only, so the
        value's ink probe (a point picked on each side's own image) stays in tier 2."""
        pts = {k: v for k, v in self.probe_points_for(specimen_id, img, style).items()
               if not k.startswith(("ink-", "foot-", "below-"))}
        return pts

    def value_probes(self, img):
        """Ink probes on the value's last glyph: the text starts at the field's padding edge
        (15 px) on the 17 px line box 10.5 px below the top. The first glyph is left out: the
        reference forces `:focus` through CDP and so has no caret, while Qt's real focus draws
        one at the start of the text, on the first glyph."""
        from fomantic_qt._box import baseline, text_width
        text = str(VALUE)
        head, last = text[:-1], text[-1]
        run = (14.0, text_width(last, 14.0, 400), 15.0 + text_width(head, 14.0, 400),
               baseline(10.5, 17.0, 14.0, 400), probe_flags(14.0, 400))
        return run_probes(img, [run], ref=(255, 255, 255))

    def qt_tokens(self):
        from fomantic_qt.input import TOKENS
        return TOKENS

    def qt_build(self, specimen, parent):
        from fomantic_qt.number_input import NumberInput
        w = NumberInput(MINIMUM, MAXIMUM, STEP, VALUE, parent=parent,
                        **QT_KWARGS[specimen.variant])
        w.resize(w.sizeHint())
        return w

    def qt_value(self, widget):
        return widget.text()


COMPONENT = NumberInputComponent(
    name="number-input",
    fomantic_type="element",
    fomantic_name="input",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _) in VARIANTS.items()},
    css=("reset", "site", "input", "icon", "label"),
    viewport=(400, 32 + 60 * len(VARIANTS)),
    token_specs=_input.TOKEN_SPECS,
    parts=(Part("field", "input", declared=_input.FIELD_PROPS),
           Part("label", ".label", declared=_input.LABEL_PROPS)),
    state_selector={"focus": "input"},
    timing_parts=("field",),
    frame_values=(FrameValue("color", None, "color", "alpha"),),
    transitions=(TransitionSample("number-default", "focus"),),
    timing_specimen="number-default",
    observables=(Observable("value", js="el.querySelector('input').value", qt="qt_value"),),
    scenario_parts={"field": "input", "label": ".label"},
    mutations=MUTATIONS,
)
