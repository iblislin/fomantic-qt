# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for the toast module: `$.toast(...)` and its `.toast-box`.

A toast has no markup of its own: the module builds `.ui.toast-container` >
`.toast-box` > `.ui.toast` at run time, from its own code. The gallery's only
markup is a *host* per specimen, a classless `div` with `position: relative`,
given to the module as its `context` (the container is then `absolute` in the
host instead of `fixed` in the window, which is what the module does for a
context other than `body`). The Qt widget is the same area.

Four hosts cover the four colour classes, both ported positions and the close icon:
``ts-info`` (top right, close icon), ``ts-success`` (bottom right), ``ts-warning``
(top right) and ``ts-error`` (bottom right, close icon). Each has a title and a message.
``ts-anim-top`` and ``ts-anim-bottom`` repeat two of those configurations for the tier 3
frames, with probe points that stay inside the scaling box.

The viewport is wider than the module's 420 px mobile breakpoint (so the box is its
350 px `compact` width).

States: ``default`` (nothing shown), ``shown`` (the scale-in finished; `displayTime: 0`
so it stays), ``close-hover`` (the pointer on the close icon). ``showing`` (scale in,
`displayTime: 0`), ``showing-timed`` (scale in with the default 3000 ms display time:
its invisible `progressWait` animation is sampled over the whole 3 s) and ``hiding``
(shown, then `close`: the scale out) exist for tier 3 only.

Parts: ``container``, ``box``, ``toast``, ``header``, ``message``, ``close``, ``wait``
(the display-time timer, an empty `span` whose opacity runs 1 -> 0, linear).

Tier 4 shows a toast through the ``show`` action (what an app's `$.toast(...)` call
does) and measures the module's lifecycle against the real clock with ``wait`` steps.
"""

from __future__ import annotations

import json

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

TOASTS = {
    "ts-info": {"position": "top right", "cls": "info", "title": "Info",
                "message": "This is an info toast.", "close": True},
    "ts-success": {"position": "bottom right", "cls": "success", "title": "Saved",
                   "message": "Your changes were saved.", "close": False},
    "ts-warning": {"position": "top right", "cls": "warning", "title": "Careful",
                   "message": "This cannot be undone.", "close": False},
    "ts-error": {"position": "bottom right", "cls": "error", "title": "Failed",
                 "message": "The file was not saved.", "close": True},
    # Hosts for the tier 3 frames only (same configurations as ts-info / ts-success):
    # their probes stay inside the scaling box, away from the anti-aliased edges that
    # move between frames.
    "ts-anim-top": {"position": "top right", "cls": "info", "title": "Info",
                    "message": "This is an info toast.", "close": True},
    "ts-anim-bottom": {"position": "bottom right", "cls": "success", "title": "Saved",
                       "message": "Your changes were saved.", "close": False},
}
HOST_W, HOST_H = 428, 130
PAD = 24
CELL = 150
OUTSET = 18   # the box's 10 px blurred shadow reaches past the host
VIEWPORT = (HOST_W + 2 * PAD, 2 * PAD + CELL * len(TOASTS))
HOST_STYLE = f"position: relative; width: {HOST_W}px; height: {HOST_H}px;"
MARKUP = f'<div id="host" style="{HOST_STYLE}"></div>'

STATES = {"ts-info": ("default", "shown", "close-hover"),
          "ts-success": ("default", "shown"),
          "ts-warning": ("default", "shown"),
          "ts-error": ("default", "shown", "close-hover"),
          "ts-anim-top": (), "ts-anim-bottom": ()}

PARTS = (
    Part("container", ".toast-container", declared=("marginLeft",)),
    Part("box", ".toast-box", declared=("transform", "marginBottom", "opacity")),
    Part("toast", ".ui.toast", declared=("paddingTop", "paddingRight", "paddingBottom",
                                         "paddingLeft", "marginLeft", "marginRight")),
    Part("header", ".ui.toast .header", declared=("fontSize", "fontWeight", "lineHeight")),
    Part("message", ".ui.toast .message", declared=("fontSize", "fontWeight", "lineHeight")),
    Part("close", ".ui.toast > .close.icon", kind="icon", declared=("opacity",)),
    Part("wait", ".ui.toast > .wait", declared=("opacity",)),
)

TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("toastContainerDistance", "length"), ("toastWidth", "length"),
    ("toastBorderRadius", "length"), ("toastMarginBottom", "length"),
    ("toastLeftRightMargin", "length"), ("toastBoxMarginBottom", "length"),
    ("toastTextColor", "colour"), ("toastNeutralTextColor", "colour"),
    ("toastInfoColor", "colour"), ("toastWarningColor", "colour"),
    ("toastErrorColor", "colour"), ("toastSuccessColor", "colour"),
    ("toastNeutralColor", "colour"), ("toastCloseTopDistance", "length"),
    ("toastCloseRightDistance", "length"), ("toastCloseOpacity", "number"),
    ("toastOpacityOnHover", "number"),
))

# `useFailSafe`: the transition module completes a show / hide with a timer in case
# `animationend` never comes; tier 3 pauses the animations to sample them.
INIT_JS = f"""$.fn.transition.settings.useFailSafe = false;
window.__toasts = {json.dumps(TOASTS)};
window.__fqtToast = function (el, displayTime) {{
  const c = window.__toasts[el.id];
  const o = {{context: '#' + el.id, position: c.position, class: c.cls, title: c.title,
             message: c.message, closeIcon: c.close}};
  if (displayTime !== undefined) o.displayTime = displayTime;
  $('body').toast(o);
}};"""

_CLEAR = "$(el).find('.toast-container').remove();"


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import toast
        old = toast.TOKENS[name]
        toast.TOKENS[name] = value
        return f"toast.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _toast_margin_lost() -> str:
    """A cascade bug no token reveals: the toast does not overlap the box's side borders
    (its `margin: 0 -1px` is lost), though the declared margin is still reported."""
    from fomantic_qt import toast
    original = toast.layout

    def layout(*a, **kw):
        g = original(*a, **kw)
        g.toast = g.toast.adjusted(1.0, 0.0, -1.0, 0.0)
        return g
    toast.layout = layout
    return "toast.layout: the toast is 1 px inside the box on each side (declared margin unchanged)"


def _close_not_dimmed() -> str:
    """The close icon is not at `opacity: 0.7` (the token and the behaviour)."""
    from fomantic_qt import toast
    toast.TOKENS["toastCloseOpacity"] = "1"
    return "toast.TOKENS['toastCloseOpacity']: 0.7 -> 1"


def _shadow_unpainted() -> str:
    """Declared values right, painting wrong: the box's outer shadows are never painted."""
    from fomantic_qt import toast
    painted = toast.paint_box

    def paint_box(p, rect, box, background=None, border=None):
        saved, box.shadows = box.shadows, []
        try:
            return painted(p, rect, box, background, border)
        finally:
            box.shadows = saved
    toast.paint_box = paint_box
    return "toast.paint_box: the box's outer shadows are not painted (declared value unchanged)"


def _header_light() -> str:
    """The title is not bold."""
    from fomantic_qt import toast
    toast.HEADER_WEIGHT = 400
    return "toast.HEADER_WEIGHT: 700 -> 400 (the title is regular, not bold)"


def _show_duration() -> str:
    """The scale in takes 400 ms instead of 500 ms."""
    from fomantic_qt import toast
    toast.SETTINGS["showDuration"] = 400
    return "toast.SETTINGS['showDuration']: 500 -> 400"


def _scale_start() -> str:
    """The scale in starts from 0.7 instead of 0.8."""
    from fomantic_qt import toast
    toast.SETTINGS["scale_in"] = 0.7
    return "toast.SETTINGS['scale_in']: 0.8 -> 0.7"


def _timer_not_linear() -> str:
    """The display timer's `progressWait` runs with `ease`, not linear."""
    from fomantic_qt import toast
    original = toast.easing_curve
    toast.easing_curve = lambda keyword: original("ease" if keyword == "linear" else keyword)
    return "toast.easing_curve: the display timer is eased, not linear"


def _close_fade_duration() -> str:
    """The close icon fades in 150 ms instead of 100 ms."""
    from fomantic_qt import toast
    original = toast.ms
    toast.ms = lambda value: 150.0 if value == "100ms" else original(value)
    return "toast.ms: the close icon's opacity fade is built 150 ms long"


def _display_time() -> str:
    """The toast stays 2000 ms instead of the module's 3000 ms."""
    from fomantic_qt import toast
    toast.SETTINGS["displayTime"] = 2000
    return "toast.SETTINGS['displayTime']: 3000 -> 2000"


def _click_does_not_close() -> str:
    """A click on the toast no longer closes it (`closeOnClick: false`)."""
    from fomantic_qt import toast
    toast.SETTINGS["closeOnClick"] = False
    return "toast.SETTINGS['closeOnClick']: true -> false"


def _hover_does_not_pause() -> str:
    """Hovering the box no longer pauses the display timer (`pauseOnHover: false`)."""
    from fomantic_qt import toast
    toast.SETTINGS["pauseOnHover"] = False
    return "toast.SETTINGS['pauseOnHover']: true -> false"


def _icon_closes_only_when_clicked_on_toast() -> str:
    """A click on the toast closes it even with a close icon."""
    from fomantic_qt import toast
    original = toast.Toast.show_toast

    def show_toast(self, message, title="", cls="neutral", close_icon=False, display_time=None):
        original(self, message, title, cls, close_icon, display_time)
        self._cfg["close_on_click"] = True
    toast.Toast.show_toast = show_toast
    return "Toast.show_toast: a click on the toast closes it even with a close icon"


MUTATIONS = (
    Mutation("token-info", 1, _token("toastInfoColor", "#31ccee"),
             "off-by-one info colour in the token table"),
    Mutation("toast-margin", 2, _toast_margin_lost,
             "a cascade bug no token reveals: the toast stops overlapping the box border"),
    Mutation("close-opacity", 2, _close_not_dimmed,
             "the close icon is not dimmed (also seen by tier 1, which reads the token)"),
    Mutation("box-shadow", 2, _shadow_unpainted,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("header-weight", 2, _header_light, "the title is painted regular, not bold"),
    Mutation("show-duration", 3, _show_duration, "the scale in takes 400 ms instead of 500 ms"),
    Mutation("scale-start", 3, _scale_start, "the scale in starts from 0.7, not 0.8"),
    Mutation("timer-easing", 3, _timer_not_linear,
             "the display timer is eased instead of linear"),
    Mutation("close-fade", 3, _close_fade_duration,
             "the close icon fades in 150 ms instead of 100 ms"),
    Mutation("display-time", 4, _display_time, "the toast closes after 2000 ms, not 3000 ms"),
    Mutation("click-close", 4, _click_does_not_close, "a click on the toast does not close it"),
    Mutation("hover-pause", 4, _hover_does_not_pause, "hovering does not pause the display timer"),
    Mutation("icon-click", 4, _icon_closes_only_when_clicked_on_toast,
             "a click on the toast closes it although it has a close icon"),
)


class ToastComponent(Component):
    def specimens(self) -> list[Specimen]:
        return [Specimen(id=i, variant=i[3:], tag="div", classes="", inner_html="", text="",
                         states=STATES[i], attrs={"style": HOST_STYLE})
                for i in TOASTS]

    def browser_state(self, state: str) -> BrowserState:
        show = "window.__fqtToast(el, 0);"
        if state == "default":
            return BrowserState()
        if state == "shown":
            return BrowserState(enter_js=show, leave_js=_CLEAR)
        if state == "showing":
            return BrowserState(enter_js=show, leave_js=_CLEAR)
        if state == "showing-timed":
            # The display timer's `progressWait` is 3000 ms; sampled to its end it would close
            # the toast (its `animationend`), so the last frame would be the start of the
            # close. A 2400 ms animation that does nothing sets the sampling window instead:
            # frames at 0, 600 ... 2400 ms read the timer's opacity 1 -> 0.2 over a 3 s run.
            return BrowserState(
                enter_js="window.__fqtToast(el); el.animate([], {duration: 2400});",
                leave_js=_CLEAR + " el.getAnimations().forEach(a => a.cancel());")
        if state == "close-hover":  # shown and settled in real time, then the pointer arrives
            return BrowserState(
                force=((".close.icon", ("hover",)),),
                enter_js=show + " return new Promise(r => setTimeout(r, 700));", leave_js=_CLEAR)
        if state == "hiding":  # shown, settled in real time, then closed: the scale out
            # `close` starts the scale out a task later; wait until it exists to be sampled.
            return BrowserState(
                enter_js=show + " return new Promise(async r => { "
                         "await new Promise(x => setTimeout(x, 700)); "
                         "$(el).find('.ui.toast').toast('close'); "
                         "while (!el.querySelector('.toast-box.animating')) "
                         "await new Promise(x => setTimeout(x, 5)); r(); });",
                leave_js=_CLEAR)
        raise KeyError(state)

    def probe_points_for(self, specimen_id, img, style):
        """Page pixels around the box (the shadow, the border rows) and flat spots inside
        the toast away from text and the close icon. The frames' hosts get interior points
        only, at the box's centre, so they stay inside it while it scales (an edge pixel
        moves between frames and is anti-aliased differently by the two rasterisers).
        Never text or corner arcs."""
        from fomantic_qt.toast import box_height
        o = OUTSET
        c = TOASTS[specimen_id]
        bh = box_height(True)
        x0 = HOST_W - 12 - 350
        y0 = 12 if c["position"].startswith("top") else HOST_H - 12 - (bh + 7)
        cx = x0 + 175
        pts = {}
        for dx in (60, 100, 120):                   # the right half: no text, no close icon
            for dy in (14, 33, 52):
                pts[f"in-{dx}-{dy}"] = (o + round(cx + dx), o + round(y0 + dy))
        pts["page-corner"] = (o + 4, o + 4)
        if specimen_id.startswith("ts-anim"):
            return pts
        for dx in (-160, -60, 60, 160):
            pts[f"pad-{dx}"] = (o + round(cx + dx), o + round(y0 + 5))     # top padding row
            pts[f"pad-bottom-{dx}"] = (o + round(cx + dx), o + round(y0 + bh - 5))
            pts[f"top-border-{dx}"] = (o + round(cx + dx), o + round(y0))
            pts[f"above-{dx}"] = (o + round(cx + dx), o + round(y0 - 4))
            pts[f"below-{dx}"] = (o + round(cx + dx), o + round(y0 + bh + 4))
        for dy in (20, 33, 45):   # the side borders: covered by the toast's `margin: 0 -1px`
            pts[f"edge-left-{dy}"] = (o + x0, o + round(y0 + dy))
            pts[f"edge-right-{dy}"] = (o + x0 + 349, o + round(y0 + dy))
        for k in (6, 12):
            pts[f"shadow-right-{k}"] = (o + x0 + 350 + k, o + round(y0 + bh / 2))
        return {k: v for k, v in pts.items()
                if 0 <= v[0] < img.size[0] and 0 <= v[1] < img.size[1]}

    def qt_tokens(self):
        from fomantic_qt.toast import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.toast import Toast
        w = Toast(HOST_W, HOST_H, TOASTS[specimen.id]["position"], parent)
        w.resize(w.sizeHint())
        return w

    def _show(self, widget, display_time):
        c = TOASTS[widget.objectName()]
        widget.show_toast(c["message"], c["title"], c["cls"], c["close"], display_time)

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "default":
            return
        if state in ("shown", "close-hover"):
            self._show(widget, 0)
            qt_driver.settle(self, widget)
            if state == "close-hover":
                self._move_to(widget, widget.layout().close.center())
        elif state == "showing":
            self._show(widget, 0)
        elif state == "showing-timed":
            self._show(widget, None)
        elif state == "hiding":
            self._show(widget, 0)
            qt_driver.settle(self, widget)
            widget.close_toast()

    @staticmethod
    def _move_to(widget, pos):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        QApplication.sendEvent(widget, QMouseEvent(
            QEvent.Type.MouseMove, pos, widget.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.toast import measure
        return measure(widget)

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.toast import declared_transitions
        return declared_transitions(widget)

    def qt_frame_parts(self, widget):
        from fomantic_qt.toast import measure
        out = {}
        for name, part in measure(widget)["parts"].items():
            style = part["style"]
            if name == "box":
                out[name] = {"opacity": style["opacity"], "transform": style["transform"]}
            elif name in ("wait", "close"):
                out[name] = {"opacity": style["opacity"]}
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        g = widget.layout()
        rect = {"box": g.box, "toast": g.toast, "close": g.close}[part]
        c = rect.center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_act(self, widget, name):
        assert name == "show"
        self._show(widget, None)

    def qt_open(self, widget):
        return widget.is_open()

    def qt_boxes(self, widget):
        return widget.boxes()


COMPONENT = ToastComponent(
    name="toast",
    fomantic_type="module",
    fomantic_name="toast",
    markup=MARKUP,
    css=("reset", "site", "toast", "transition", "icon", "header"),
    scripts=("transition", "toast"),
    init_js=INIT_JS,
    viewport=VIEWPORT,
    cell_px=CELL,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    scenario_parts={"box": ".toast-box", "toast": ".ui.toast", "close": ".ui.toast > .close.icon"},
    actions={"show": "window.__fqtToast(el);"},
    transitions=(TransitionSample("ts-anim-top", "showing"),
                 TransitionSample("ts-anim-top", "showing-timed"),
                 TransitionSample("ts-anim-top", "close-hover"),
                 TransitionSample("ts-anim-bottom", "hiding")),
    timing_specimen="ts-info",
    timing_parts=("close",),
    observables=(
        # `.visible` is set when the toast starts to show and removed when it starts to close
        Observable("open", js="!!el.querySelector('.ui.toast.visible')", qt="qt_open"),
        # the box stays in the DOM through the scale out and the 500 ms collapse
        Observable("boxes", js="el.querySelectorAll('.toast-box').length", qt="qt_boxes"),
    ),
    mutations=MUTATIONS,
)
