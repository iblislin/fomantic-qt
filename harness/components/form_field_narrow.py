# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in: a `.ui.form .field` whose label wraps in a narrow form (issue #21).

Fields with long Latin and CJK labels, each in a form at three widths (an inline `width` on the
`ui form`): plain, required, and around a `.ui.input`. The label is a block and wraps at the
field's width, the input moves down by its extra lines, and the `*` of a required field, an
inline-block after the text, goes to a line of its own when it does not fit after the last word:
`mark-alone` is at a width where the text fits on one line and the `*` does not, and at one where
both do. On the Qt side the widget is ``FormField(width=None)`` resized to the width, and
``FormField(width=...)`` at the widths of `mark-alone`, which are less than an input's own.
"""

from __future__ import annotations

from harness.component import Mutation, Specimen
from harness.components import form_field as base

LABEL = "Name of the person responsible for the recordings"
SHORT = "Name of the responsible person"      # 182 px: with its `*`, 190.6
CJK = "負責保管這批會議錄音檔案與逐字稿的人員姓名"
WIDTHS = (210, 240, 280)                     # an input's own width is 201 px

# variant -> (field classes, label, the input's markup, FormField kwargs, widths)
_INPUT = '<input type="text">'
VARIANTS = {
    "plain": ("field", LABEL, _INPUT, {}, WIDTHS),
    "required": ("required field", LABEL, _INPUT, {"required": True}, WIDTHS),
    "mark-alone": ("required field", SHORT, _INPUT, {"required": True}, (187, 192)),
    "cjk": ("field", CJK, _INPUT, {}, WIDTHS),
    "control": ("field", LABEL, f'<div class="ui input">{base.CONTROL}</div>', {}, WIDTHS),
}
MARKUP = "\n".join(f'<div class="ui form"><div class="{cls}"><label>{label}</label>{inner}</div>'
                   f"</div>" for cls, label, inner, _, _ in VARIANTS.values())


def _split(specimen_id: str) -> tuple[str, int]:
    variant, _, width = specimen_id.removeprefix("field-narrow-").rpartition("-w")
    return variant, int(width)


def _one_line_label() -> str:
    from fomantic_qt import form
    form.FormField._label_wraps = False
    return "FormField._label_wraps: the label stays on one line"


def _mark_always_fits() -> str:
    from fomantic_qt import form
    form.FormField._required_extent = lambda self: 0.0
    return "FormField._required_extent: the `*` never goes to a line of its own"


MUTATIONS = (
    Mutation("token-colour", 1, base._token("formErrorBorder", "#e0b4b5")),
    Mutation("one-line-label", 2, _one_line_label, "the label does not wrap (issue #21)"),
    Mutation("mark-always-fits", 2, _mark_always_fits, "only the `mark-alone` field sees it"),
)


class FormFieldNarrowComponent(base.FormFieldComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()      # the unknown-class check over the whole markup
        return [Specimen(id=f"field-narrow-{v}-w{w}", variant=v, tag="div", classes="ui form",
                         inner_html=f'<div class="{cls}"><label>{label}</label>{inner}</div>',
                         text=label, states=("default",), attrs={"style": f"width: {w}px"})
                for v, (cls, label, inner, _, widths) in VARIANTS.items() for w in widths]

    def probe_points(self, img, style):
        """The input's padding and edges, at the bottom of the field: they move down with every
        line of the label."""
        w, h = img.size
        return {"input-bg": (w - 8, h - 34), "input-edge": (w - 1, h - 19),
                "input-top": (w - 30, h - 38), "input-bottom": (w - 30, h - 1)}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.form import FormField
        from fomantic_qt.input import Input
        variant, width = _split(specimen.id)
        kwargs = dict(VARIANTS[variant][3])
        if variant == "control":
            kwargs["control"] = Input()
        # a layout gives a field no less than its input's own width: below it, a fixed width
        w = FormField(VARIANTS[variant][1], parent=parent, **kwargs,
                      width=None if width >= WIDTHS[0] else float(width))
        w.resize(width, w.heightForWidth(width))    # what a layout of that width does
        return w

    def qt_measure(self, widget):
        out = super().qt_measure(widget)
        r = widget.label_rect()
        out["parts"]["label"]["rect"] = {"x": r.x(), "y": r.y(), "width": r.width(),
                                         "height": r.height()}
        return out


COMPONENT = FormFieldNarrowComponent(
    name="form-field-narrow",
    fomantic_type="collection",
    fomantic_name="form",
    markup=MARKUP,
    wanted={"field": "field", "required": "required field"},
    css=base.COMPONENT.css,
    viewport=(base.VIEWPORT_W, 2 * base.PAGE_PAD + 140 * 14),
    cell_px=140,
    page_pad_px=base.PAGE_PAD,
    token_specs=base.TOKEN_SPECS,
    parts=base.COMPONENT.parts,
    mutations=MUTATIONS,
)
