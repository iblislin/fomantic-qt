# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.progress`: a 40 % bar (plain and active, with the
sheen animation) and the success / error states at 100 %, each with its
percentage text and label; the 15 colours (`ui <colour> progress`) and the cascade of a colour
with the sheen, success, error and the tiny size (#25); the indeterminate bar with its four
animations, the speeds, and the cascade of its colours (#56).

Own markup (harness.component's markup policy) from progress.css class
names. Without the progress JS module in the gallery, the markup carries what
the module would have written: `data-percent` on the root (progress.css
selects on it) and the bar's inline `width`. An indeterminate bar has neither.
"""

from __future__ import annotations

from harness.component import (Component, FrameValue, Mutation, Part, Specimen, TokenSpec,
                               TransitionSample)

# The 15 colours of progress.css's `Colors` block (`@variationProgressColors`), in its order:
# read from reference/node_modules/fomantic-ui/dist/components/progress.css, and independent of
# the library's own list so that a colour the library lacks is a missing variant here.
COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal", "blue",
           "violet", "purple", "pink", "brown", "grey", "black")
# the tokens those colours come from (`@colors[<colour>][color]`)
COLOUR_TOKENS = ("primaryColor", "secondaryColor", "red", "orange", "yellow", "olive", "green",
                 "teal", "blue", "violet", "purple", "pink", "brown", "grey", "black")

OUTSET = 26          # the label sits 2.8 + 20 px below the track
PAGE_PAD = 28        # > OUTSET
VIEWPORT_W = 400

VARIANTS = {  # variant -> (class list, percent, label, Progress kwargs)
    "default": ("ui progress", 40, "Uploading files", {}),
    "active": ("ui active progress", 40, "Uploading files", {"active": True}),
    "success": ("ui success progress", 100, "Done", {"state": "success"}),
    "error": ("ui error progress", 100, "Upload failed", {"state": "error"}),
    # a share column's bar: an empty `.bar` (no percentage text, so no min-width), no label
    "tiny": ("ui tiny progress", 40, "", {"size": "tiny", "show_percent": False}),
    # a 2 % bar with an empty `.bar`: no min-width, so 2 % of the track; an error bar
    "tiny-error": ("ui tiny error progress", 2, "",
                   {"size": "tiny", "show_percent": False, "state": "error"}),
    # the colours (`.ui.<colour>.progress .bar`), then the cascade: a colour with the active
    # sheen, with success and error (`.ui.ui.progress.success .bar` wins) and on a tiny bar
    **{f"color-{c}": (f"ui {c} progress", 40, "Uploading files", {"color": c}) for c in COLOURS},
    "color-primary-active": ("ui primary active progress", 40, "Uploading files",
                             {"color": "primary", "active": True}),
    "color-primary-success": ("ui primary success progress", 100, "Done",
                              {"color": "primary", "state": "success"}),
    "color-blue-error": ("ui blue error progress", 100, "Upload failed",
                         {"color": "blue", "state": "error"}),
    "color-primary-tiny": ("ui primary tiny progress", 40, "",
                           {"color": "primary", "size": "tiny", "show_percent": False}),
}


def _indeterminate(cls: str, name: str, **kwargs) -> tuple:
    return (f"ui {cls} indeterminate progress", None, "Please wait",
            {"indeterminate": name, "text": "Installing", **kwargs})


# A sliding, swinging or filling bar with no colour class has no variant: progress.css gives its
# `::before` no background, so the browser paints an empty track. The widget paints the runner in
# the plain bar's grey there (tests/test_progress_indeterminate.py).
VARIANTS |= {
    "pulsating": ("ui indeterminate progress", None, "Please wait",
                  {"indeterminate": "pulsating", "text": "Installing"}),
    "pulsating-slow-primary": _indeterminate("slow primary", "pulsating", speed="slow",
                                             color="primary"),
    "pulsating-success": _indeterminate("success", "pulsating", state="success"),
    "sliding": _indeterminate("primary sliding", "sliding", color="primary"),
    "sliding-fast": _indeterminate("fast teal sliding", "sliding", speed="fast", color="teal"),
    # the pale bar and the runner's colour win over the state, which colours the label alone
    "sliding-error": _indeterminate("error primary sliding", "sliding", color="primary",
                                    state="error"),
    "sliding-active": _indeterminate("active blue sliding", "sliding", color="blue", active=True),
    "sliding-tiny": ("ui tiny green sliding indeterminate progress", None, "",
                     {"indeterminate": "sliding", "color": "green", "size": "tiny"}),
    "swinging": _indeterminate("red swinging", "swinging", color="red"),
    "swinging-slow": _indeterminate("slow orange swinging", "swinging", speed="slow",
                                    color="orange"),
    "filling": _indeterminate("green filling", "filling", color="green"),
    "filling-fast": _indeterminate("fast violet filling", "filling", speed="fast",
                                   color="violet"),
}


def _markup(cls: str, pct: int | None, label: str) -> str:
    text = f'<div class="progress">{pct}%</div>' if label else ""
    tail = f'<div class="label">{label}</div>' if label else ""
    if pct is None:
        text = '<div class="progress">Installing</div>' if label else ""
        return f'<div class="{cls}"><div class="bar">{text}</div>{tail}</div>'
    return (f'<div class="{cls}" data-percent="{pct}"><div class="bar" style="width: {pct}%">'
            f'{text}</div>{tail}</div>')


MARKUP = "\n".join(_markup(cls, pct, label) for cls, pct, label, _ in VARIANTS.values())

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("background", "colour"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("barHeight", "length"),
    TokenSpec("barBackground", "colour"),
    TokenSpec("barTransitionDuration", "duration"),
    TokenSpec("barTransitionEasing", "easing"),
    TokenSpec("barMinWidth", "length"),
    TokenSpec("progressSize", "length"),
    TokenSpec("progressRight", "length"),
    TokenSpec("progressColor", "colour"),
    TokenSpec("progressFontWeight", "weight"),
    TokenSpec("labelColor", "colour"),
    TokenSpec("labelFontWeight", "weight"),
    TokenSpec("labelOffset", "length"),
    TokenSpec("activePulseColor", "colour"),
    TokenSpec("activePulseMaxOpacity", "number"),
    TokenSpec("activePulseDuration", "duration"),
    TokenSpec("successColor", "colour"),
    TokenSpec("errorColor", "colour"),
    TokenSpec("successHeaderColor", "colour"),
    TokenSpec("errorHeaderColor", "colour"),
    TokenSpec("tiny", "length"),
    TokenSpec("tinyBarHeight", "length"),
    TokenSpec("indeterminatePulseColor", "colour"),
    TokenSpec("indeterminatePulseDuration", "duration"),
    TokenSpec("indeterminatePulseDurationSlow", "duration"),
    TokenSpec("indeterminatePulseDurationFast", "duration"),
    TokenSpec("invertedProgressColor", "colour"),
    *(TokenSpec(name, "colour") for name in COLOUR_TOKENS),
)


# -- mutations ---------------------------------------------------------------

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import progress
        old = progress.TOKENS[name]
        progress.TOKENS[name] = value
        return f"progress.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _error_label_uses_bar_colour() -> str:
    from fomantic_qt import progress
    original = progress.resolve

    def resolve(state="default", *args, **kwargs):
        s = original(state, *args, **kwargs)
        if state == "error":
            s.label.color = progress.colour(progress.TOKENS["errorColor"])
        return s
    progress.resolve = resolve
    return "resolve: the error label takes @errorColor instead of @errorHeaderColor"


def _colour_beats_success() -> str:
    from fomantic_qt import progress
    original = progress.resolve

    def resolve(state="default", active=False, size="default", color=None, *args):
        s = original(state, active, size, color, *args)
        if color is not None and state == "success":
            s.bar.background = progress.colour(progress.TOKENS[progress.colour_token(color)])
        return s
    progress.resolve = resolve
    return "resolve: a colour beats the success state (the .ui.ui specificity ignored)"


def _sheen_keyframes() -> str:
    from fomantic_qt import progress

    def at(self, eased):
        return self.max_opacity * (1.0 - eased) ** 2, eased
    progress.Sheen.at = at
    return "Sheen.at: opacity falls quadratically (wrong keyframe interpolation)"


def _empty_bar_min_width() -> str:
    from fomantic_qt import progress

    def target(self):
        s = self.style_now()
        return progress.bar_width(self._width, self._percent, s.min_bar_width)
    progress.Progress._target_width = target
    return "Progress._target_width: an empty bar gets the percentage text's min-width"


def _keyframe(name: str, prop: str, frames: tuple):
    def apply() -> str:
        from fomantic_qt import progress
        old = progress.KEYFRAMES[name][prop]
        progress.KEYFRAMES[name][prop] = frames
        return f"progress.KEYFRAMES[{name!r}][{prop!r}]: {old} -> {frames}"
    return apply


def _runner_eases_over_the_round() -> str:
    from fomantic_qt import progress
    original = progress.runner_values
    linear = progress.QEasingCurve(progress.QEasingCurve.Type.Linear)

    def runner_values(name, at):
        between = progress._between
        ease, progress._between = between(), lambda: linear
        try:
            return original(name, ease.valueForProgress(at))
        finally:
            progress._between = between
    progress.runner_values = runner_values
    return "runner_values: one easing over the whole round, not one between each two keyframes"


def _state_colours_the_pale_bar() -> str:
    from fomantic_qt import progress
    original = progress.resolve

    def resolve(state="default", active=False, size="default", color=None, indeterminate=None,
                speed="default"):
        s = original(state, active, size, color, indeterminate, speed)
        if indeterminate not in (None, "pulsating") and state == "error":
            s.bar.background = progress.colour(progress.TOKENS["errorColor"])
        return s
    progress.resolve = resolve
    return "resolve: the error state colours the bar of a sliding progress"


MUTATIONS = (
    Mutation("token-colour", 1, _token("successColor", "#21ba46")),
    Mutation("bar-height", 2, _token("barHeight", "26px")),
    Mutation("tiny-bar-height", 2, _token("tinyBarHeight", "10px")),
    Mutation("empty-bar-min-width", 2, _empty_bar_min_width),
    Mutation("cascade", 2, _error_label_uses_bar_colour),
    Mutation("token-colour-primary", 1, _token("primaryColor", "#2185d1")),
    Mutation("colour-cascade", 2, _colour_beats_success),
    Mutation("sheen-keyframes", 3, _sheen_keyframes, "only the sampled frames can see it"),
    Mutation("sheen-duration", 3, _token("activePulseDuration", "1500ms")),
    Mutation("bar-duration", 3, _token("barTransitionDuration", "150ms")),
    Mutation("indeterminate-cascade", 2, _state_colours_the_pale_bar),
    Mutation("indeterminate-text", 2, _token("invertedProgressColor", "#ffffff")),
    Mutation("sliding-keyframes", 3,
             _keyframe("sliding", "width", ((0.0, 0.1), (0.5, 0.5), (1.0, 0.1)))),
    Mutation("swinging-keyframes", 3, _keyframe("swinging", "width", (
        (0.0, 0.1), (0.25, 0.7), (0.5, 0.1), (0.75, 0.7), (1.0, 0.1)))),
    Mutation("filling-keyframes", 3,
             _keyframe("filling", "scale", ((0.0, 0.0), (1.0, 1.0)))),
    Mutation("pulsating-keyframes", 3,
             _keyframe("pulsating", "opacity", ((0.0, 0.3), (1.0, 0.0)))),
    Mutation("runner-easing", 3, _runner_eases_over_the_round),
    Mutation("runner-duration", 3, _token("indeterminatePulseDurationFast", "1500ms")),
)


def _keyframes(widget) -> dict:
    from fomantic_qt.progress import KEYFRAMES
    return KEYFRAMES[widget.indeterminate()]


class ProgressComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"progress-{v}", variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=el.text, states=("default",),
                         attrs={k: val for k, val in el.attrs.items() if k.startswith("data-")})
                for v, el in found.items()]

    def probe_points(self, img, style):
        """The track's right end, the bar's start and a point 30 % along (the
        sheen sweeps over both bar points), all above the percentage text."""
        o = OUTSET
        w = img.size[0] - 2 * o
        return {"track": (o + w - 6, o + 12), "bar-start": (o + 10, o + 4),
                "bar-mid": (o + int(w * 0.3), o + 4)}

    def probe_points_for(self, specimen_id, img, style):
        """A tiny bar is 6 px tall and (at 2 %) 7 px wide: the same three points, moved
        into it (the middle of its height, its first pixels)."""
        if not VARIANTS[specimen_id.removeprefix("progress-")][3].get("size") == "tiny":
            return self.probe_points(img, style)
        o = OUTSET
        w = img.size[0] - 2 * o
        return {"track": (o + w - 6, o + 3), "bar-start": (o + 3, o + 3),
                "bar-mid": (o + int(w * 0.3), o + 3)}

    def frame_probe_points_for(self, specimen_id, img, style):
        """A runner crosses the whole bar: points all along it, above the text. The scaled runner
        of a pulsating or filling bar has anti-aliased edges, which the two sides draw a few
        percent apart: no point is on one at a sampled time."""
        points = self.probe_points_for(specimen_id, img, style)
        if "indeterminate" in VARIANTS[specimen_id.removeprefix("progress-")][3]:
            w = img.size[0] - 2 * OUTSET
            points |= {f"run-{pc}": (OUTSET + round(w * pc / 100), points["bar-start"][1])
                       for pc in range(6, 100, 9)}
        return points

    def qt_tokens(self):
        from fomantic_qt.progress import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.progress import Progress
        _, pct, label, kwargs = VARIANTS[specimen.variant]
        w = Progress(pct or 0, label, width=VIEWPORT_W - 2 * PAGE_PAD, parent=parent, **kwargs)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass  # no pseudo-class states; success / error are variants

    def qt_state(self, widget):
        return "default"

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        s = widget.style_now()
        root = s.track.css()
        parts = {
            "bar": {"rect": rect(widget.bar_rect()),
                    "style": plain_part({"color": css_colour(s.bar.color),
                                         "backgroundColor": css_colour(s.bar.background),
                                         "borderTopLeftRadius": fmt_px(s.bar.radius),
                                         "borderTopRightRadius": fmt_px(s.bar.radius)})},
        }
        running = widget.indeterminate() is not None
        if widget.text() if running else widget.show_percent:
            parts["percent"] = {"rect": rect(widget.text_rect() if running
                                             else widget.percent_rect()),
                                "style": plain_part({"color": css_colour(s.percent_color),
                                                     "fontSize": fmt_px(s.percent_font_px),
                                                     "fontWeight": str(s.percent_weight)})}
        lr = widget.label_rect()
        if lr is not None:
            parts["label"] = {"rect": rect(lr), "style": plain_part({
                "color": css_colour(s.label.color),
                "fontSize": fmt_px(s.label.font_px), "fontWeight": str(s.label.font_weight),
                "marginTop": fmt_px(s.label_offset)})}
        sv = widget.sheen_values()
        if sv is not None:
            parts["sheen"] = {"style": plain_part({
                "color": css_colour(s.bar.color), "backgroundColor": css_colour(s.sheen.colour),
                "opacity": f"{sv[0]:g}", "transform": f"matrix({sv[1]:g}, 0, 0, 1, 0, 0)",
                "borderTopLeftRadius": fmt_px(s.bar.radius),
                "borderTopRightRadius": fmt_px(s.bar.radius)})}
        rv = widget.runner_values()
        if rv is not None:
            parts["runner"] = {"style": plain_part({
                "color": css_colour(s.bar.color), "backgroundColor": css_colour(s.runner.colour),
                "borderTopLeftRadius": fmt_px(s.bar.radius),
                "borderTopRightRadius": fmt_px(s.bar.radius), **self._runner(widget, rv)})}
        return {"style": root, "parts": parts, "box": widget.box_dict()}

    @staticmethod
    def _runner(widget, rv) -> dict:
        w = widget.bar_rect().width()
        return {"opacity": f"{rv['opacity']:.4f}", "left": f"{rv['left'] * w:.3f}px",
                "width": f"{rv['width'] * w:.3f}px",
                "transform": f"matrix({rv['scale']:g}, 0, 0, 1, 0, 0)"
                             if "scale" in _keyframes(widget) else "none"}

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.progress import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {"color": widget.style_now().track.color.name(QColor.NameFormat.HexArgb)}

    def qt_frame_parts(self, widget):
        out = {}
        sv = widget.sheen_values()
        if sv is not None:
            out["sheen"] = {"opacity": f"{sv[0]:.4f}",
                            "transform": f"matrix({sv[1]:.4f}, 0, 0, 1, 0, 0)"}
        rv = widget.runner_values()
        if rv is not None:
            out["runner"] = self._runner(widget, rv)
        return out


# between the keyframes (0, 25, 50, 65, 80, 100 %) and on them
RUNNER_FRACTIONS = (0.0, 0.1, 0.25, 0.4, 0.5, 0.57, 0.65, 0.8, 0.9, 1.0)

COMPONENT = ProgressComponent(
    name="progress",
    fomantic_type="module",
    fomantic_name="progress",
    markup=MARKUP,
    wanted={v: cls for v, (cls, *_) in VARIANTS.items()},
    css=("reset", "site", "progress"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + 90 * len(VARIANTS)),
    cell_px=90,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(Part("bar", ".bar", declared=("borderTopLeftRadius",)),
           Part("percent", ".bar > .progress", declared=("fontSize", "fontWeight")),
           Part("label", ".label", declared=("fontSize", "fontWeight", "marginTop")),
           Part("sheen", ".bar", pseudo="::after",
                declared=("opacity", "transform", "borderTopLeftRadius")),
           Part("runner", ".bar", pseudo="::before",
                declared=("opacity", "transform", "borderTopLeftRadius"),
                measured=("left", "width"))),
    capture_outset=OUTSET,
    transitions=(TransitionSample("progress-active", "default"),
                 TransitionSample("progress-color-primary-active", "default"),
                 *(TransitionSample(f"progress-{v}", "default", RUNNER_FRACTIONS)
                   for v, (*_, kwargs) in VARIANTS.items() if "indeterminate" in kwargs)),
    timing_specimen="progress-default",
    timing_parts=("bar",),
    frame_values=(FrameValue("color", None, "color", "alpha"),),
    mutations=MUTATIONS,
)
