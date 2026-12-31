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

Issue 11 adds hosts that show several toasts, each from its own `$.toast(...)` call, in
one container: ``ts-actions`` and ``ts-actions-wrap`` (a toast with `actions`: two buttons,
and three that wrap into two rows), ``ts-multiline`` (a message with `<br>` that wraps, a
title that wraps), ``ts-stack`` (three stacked toasts at the top) and ``ts-stack-bottom``
(two at the bottom, where the container hangs from the bottom edge), and ``ts-wide``
(toasts 450 px and 300 px wide, right aligned). A `\\n` of a message is written `<br>` in the
reference (the module's message is HTML).

The viewport is wider than the module's 420 px mobile breakpoint (so the box is its
350 px `compact` width).

States: ``default`` (nothing shown), ``shown`` (the scale-in finished; `displayTime: 0`
so it stays), ``close-hover`` (the pointer on the close icon) and ``action-hover`` (on the
first action button). ``showing`` (scale in, `displayTime: 0`), ``showing-timed`` (scale in
with the default 3000 ms display time: its invisible `progressWait` animation is sampled
over its first 2.4 s) and ``hiding`` (shown, then `close`: the scale out) exist for tier 3
only.

Parts, for the n-th toast of a host (the first has the bare name, the others ``<name>-2``,
``<name>-3``): ``box``, ``toast``, ``header``, ``message``, ``close``, ``wait`` (the
display-time timer, an empty `span` whose opacity runs 1 -> 0, linear), ``actions`` and
``action0`` ... ``action2``; ``container`` is the host's one.

Tier 4 shows toasts through the ``show`` action (what an app's `$.toast(...)` call does:
every toast of the host) or ``show-1`` ... ``show-3`` (one of them), and measures the
module's lifecycle against the real clock with ``wait`` steps.
"""

from __future__ import annotations

import json
import re
from functools import partial

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)


def _t(cls, title, message, close=False, actions=(), width=None):
    return {"cls": cls, "title": title, "message": message, "close": close,
            "actions": list(actions), "width": width}


def _a(text, variant="default", keep=False):
    """An action; ``keep``: its callback returns false, so the toast stays open."""
    return {"text": text, "variant": variant, "keep": keep}


def _host(position, toasts, size=(428, 130)):
    return {"position": position, "toasts": toasts, "host": size}


INFO = _t("info", "Info", "This is an info toast.", True)
SUCCESS = _t("success", "Saved", "Your changes were saved.")
WARNING = _t("warning", "Careful", "This cannot be undone.")
ERROR = _t("error", "Failed", "The file was not saved.", True)

SPECIMENS = {
    "ts-info": _host("top right", [INFO]),
    "ts-success": _host("bottom right", [SUCCESS]),
    "ts-warning": _host("top right", [WARNING]),
    "ts-error": _host("bottom right", [ERROR]),
    # Hosts for the tier 3 frames only (same configurations as ts-info / ts-success):
    # their probes stay inside the scaling box, away from the anti-aliased edges that
    # move between frames.
    "ts-anim-top": _host("top right", [INFO]),
    "ts-anim-bottom": _host("bottom right", [SUCCESS]),
    "ts-actions": _host("top right", [
        _t("info", "Info", "This is an info toast.",
           actions=[_a("Details"), _a("Dismiss", "primary")])], (428, 190)),
    "ts-actions-wrap": _host("top right", [
        _t("success", "Saved", "Your changes were saved.",
           actions=[_a("Retry later", keep=True), _a("View diagnostics details", "primary"),
                    _a("Dismiss now", "basic")])], (428, 240)),
    "ts-multiline": _host("top right", [
        _t("error", "A rather long title that wraps onto a second line",
           "The file was not saved.\nCheck the disk space, then try again later: this line "
           "is long enough to wrap.", True)], (428, 230)),
    "ts-stack": _host("top right", [
        SUCCESS,
        _t("warning", "Careful", "This cannot be undone.\nThe copy is kept for 30 days.", True),
        _t("neutral", "", "A neutral toast without a title.",
           actions=[_a("OK", "primary")])], (428, 330)),
    "ts-stack-bottom": _host("bottom right", [
        _t("info", "Info", "This is an info toast.", actions=[_a("Details")]),
        _t("error", "Failed", "The file was not saved.", True)], (428, 330)),
    "ts-wide": _host("top right", [
        _t("info", "Info", "A message that wraps differently in a toast 450 px wide, so "
           "that its second line is short.", width=450),
        _t("neutral", "", "Narrower, 300 px wide.", width=300)], (528, 190)),
}
# Hosts the single-toast probes and states were written for.
LEGACY = ("ts-info", "ts-success", "ts-warning", "ts-error", "ts-anim-top", "ts-anim-bottom")
PAD = 24
OUTSET = 18   # the box's 10 px blurred shadow reaches past the host
GAP = 20
CELLS = {i: c["host"][1] + GAP for i, c in SPECIMENS.items()}
CELLS.update({i: 150 for i in LEGACY})
VIEWPORT = (max(c["host"][0] for c in SPECIMENS.values()) + 2 * PAD,
            2 * PAD + sum(CELLS.values()))
MAX_TOASTS, MAX_ACTIONS = 3, 3


def _style(i):
    w, h = SPECIMENS[i]["host"]
    return f"position: relative; width: {w}px; height: {h}px;"


MARKUP = f'<div id="host" style="{_style("ts-info")}"></div>'

STATES = {i: ("default", "shown") for i in SPECIMENS}
STATES.update({"ts-info": ("default", "shown", "close-hover"),
               "ts-error": ("default", "shown", "close-hover"),
               "ts-anim-top": (), "ts-anim-bottom": (),
               "ts-actions": ("default", "shown", "action-hover")})


def _parts() -> tuple[Part, ...]:
    parts = [Part("container", ".toast-container", declared=("marginLeft",))]
    for n in range(1, MAX_TOASTS + 1):
        s = "" if n == 1 else f"-{n}"
        box = f".toast-container > .toast-box:nth-child({n})"
        toast = f"{box} > .ui.toast"
        parts += [
            Part(f"box{s}", box, declared=("transform", "marginBottom", "opacity")),
            Part(f"toast{s}", toast, declared=("paddingTop", "paddingRight", "paddingBottom",
                                                "paddingLeft", "marginLeft", "marginRight")),
            Part(f"header{s}", f"{toast} .header",
                 declared=("fontSize", "fontWeight", "lineHeight")),
            Part(f"message{s}", f"{toast} .message",
                 declared=("fontSize", "fontWeight", "lineHeight")),
            Part(f"close{s}", f"{toast} > .close.icon", kind="icon", declared=("opacity",)),
            Part(f"wait{s}", f"{toast} > .wait", declared=("opacity",)),
            Part(f"actions{s}", f"{toast} > .actions"),
        ]
        parts += [Part(f"action{k}{s}", f"{toast} > .actions > .button:nth-child({k + 1})")
                  for k in range(MAX_ACTIONS)]
    return tuple(parts)


PARTS = _parts()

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
# `__fqtToast(el, displayTime, only)`: one `$.toast(...)` per toast of the host (``only``: the
# n-th alone). A message's `\n` is a `<br>`; a toast's own width is the `.compact` width the
# module gives its box and toast; an action logs "<toast>:<action>" in `el.__fqtActions`.
# `__fqtClock`: the module collapses a closed toast with a jQuery effect, which reads Date.now().
# Tier 3 samples the scale out before it, so the clock stands still there: the collapse that the
# end of the scale out starts must not move with real time (the container's `left` did, #80).
_CLOCK_JS = """(function () {
  const real = Date.now.bind(Date);
  let frozen = null;
  Date.now = () => (frozen === null ? real() : frozen);
  window.__fqtClock = {freeze() { frozen = real(); }, thaw() { frozen = null; }};
})();
"""
INIT_JS = _CLOCK_JS + f"""$.fn.transition.settings.useFailSafe = false;
window.__toasts = {json.dumps(SPECIMENS)};
window.__fqtToast = function (el, displayTime, only) {{
  const c = window.__toasts[el.id];
  el.__fqtActions = el.__fqtActions || [];
  c.toasts.forEach(function (t, n) {{
    if (only !== undefined && only !== n + 1) return;
    const o = {{context: '#' + el.id, position: c.position, class: t.cls, title: t.title,
               message: t.message.replace(/\\n/g, '<br>'), closeIcon: t.close}};
    if (t.actions.length) {{
      o.actions = t.actions.map(function (a, i) {{
        return {{text: a.text, class: a.variant === 'default' ? '' : a.variant,
                click: function () {{ el.__fqtActions.push(n + ':' + i); return a.keep ? false : undefined; }}}};
      }});
    }}
    if (displayTime !== undefined) o.displayTime = displayTime;
    $('body').toast(o);
    if (t.width) {{
      const $box = $(el).find('.toast-box').last();
      $box.add($box.children('.compact')).css('width', t.width + 'px');
    }}
  }});
}};"""

_CLEAR = ("window.__fqtClock.thaw(); "
          "$(el).find('.toast-container').remove(); el.__fqtActions = [];")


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
    original = toast._geometry

    def geometry(*a, **kw):
        g = original(*a, **kw)
        g.toast = g.toast.adjusted(1.0, 0.0, -1.0, 0.0)
        return g
    toast._geometry = geometry
    return "toast._geometry: the toast is 1 px inside the box on each side (declared margin unchanged)"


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


def _stack_gap() -> str:
    """The boxes of a stack are 8 px apart, not 7 (the token and the first box are right)."""
    from fomantic_qt import toast
    toast._Metrics.slot_h = property(lambda self: self.box_h + 8.0)
    return "toast._Metrics.slot_h: the wrapper is 1 px taller than the box and its margin"


def _newline_ignored() -> str:
    """A newline in a message is white space, not a line break."""
    from fomantic_qt import toast
    original = toast.wrap
    toast.wrap = lambda text, width, px, weight, hard_breaks=False: original(
        text, width, px, weight, hard_breaks=False)
    return "toast.wrap: a newline does not end a line"


def _actions_band_clear() -> str:
    """The actions band has no `rgba(255, 255, 255, 0.25)` background."""
    from fomantic_qt import toast
    toast.ACTIONS_BACKGROUND = "rgba(255, 255, 255, 0)"
    return "toast.ACTIONS_BACKGROUND: 0.25 -> 0 alpha"


def _action_rows_not_wrapped() -> str:
    """The action buttons never wrap into a second row."""
    from fomantic_qt import toast
    toast._rows = lambda sizes, available: [list(range(len(sizes)))] if sizes else []
    return "toast._rows: every button on one row"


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
    toast.WAIT_EASING = "ease"
    return "toast.WAIT_EASING: the display timer is eased, not linear"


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


def _hover_pauses_every_toast() -> str:
    """Hovering one toast pauses the timer of every toast of the container."""
    from PySide6.QtCore import QVariantAnimation
    from fomantic_qt import toast

    def sync_pause(self, item):
        hovered = any(i.hover_box for i in self._items)
        for other in self._items:
            a = other.anim_wait
            if hovered and a.state() == QVariantAnimation.State.Running:
                a.pause()
            elif not hovered and a.state() == QVariantAnimation.State.Paused:
                a.resume()
    toast.Toast._sync_pause = sync_pause
    return "toast.Toast._sync_pause: a hovered box pauses every box's timer"


def _icon_closes_only_when_clicked_on_toast() -> str:
    """A click on the toast closes it even with a close icon."""
    from fomantic_qt import toast
    original = toast.Toast.show_toast

    def show_toast(self, *a, **kw):
        tid = original(self, *a, **kw)
        self._item(tid).cfg["close_on_click"] = True
        return tid
    toast.Toast.show_toast = show_toast
    return "Toast.show_toast: a click on the toast closes it even with a close icon"


def _action_keeps_toast() -> str:
    """Clicking an action no longer closes the toast."""
    from fomantic_qt import toast

    def run_action(self, item, index):
        self.actionTriggered.emit(item.id, index)
        action = item.cfg["actions"][index]
        if action.click is not None:
            action.click()
    toast.Toast._run_action = run_action
    return "toast.Toast._run_action: the toast stays open after an action"


def _toasts_share_a_timer() -> str:
    """When one toast's timer ends, every toast closes (they share one display timer)."""
    from fomantic_qt import toast

    def wait_done(self, item):
        if item.phase in ("in", "shown"):
            self.close_toast()
    toast.Toast._wait_done = wait_done
    return "toast.Toast._wait_done: a toast's timer closes all the toasts"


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
    Mutation("stack-gap", 2, _stack_gap, "stacked boxes are 8 px apart instead of 7 px"),
    Mutation("newline", 2, _newline_ignored, "a newline in a message does not break the line"),
    Mutation("actions-band", 2, _actions_band_clear, "the actions band has no tint"),
    Mutation("action-rows", 2, _action_rows_not_wrapped,
             "the action buttons never wrap into a second row"),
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
    Mutation("action-close", 4, _action_keeps_toast,
             "an action does not close its toast"),
    Mutation("hover-pause-all", 4, _hover_pauses_every_toast,
             "hovering one toast pauses every toast's timer"),
    Mutation("shared-timer", 4, _toasts_share_a_timer,
             "when one toast's timer ends, every toast closes"),
)

PART_RE = re.compile(r"(box|toast|close|message|actions|action(\d+))(?:-(\d+))?")


class ToastComponent(Component):
    def specimens(self) -> list[Specimen]:
        return [Specimen(id=i, variant=i[3:], tag="div", classes="", inner_html="", text="",
                         states=STATES[i], attrs={"style": _style(i)}, cell_px=CELLS[i])
                for i in SPECIMENS]

    def browser_state(self, state: str) -> BrowserState:
        show = "window.__fqtToast(el, 0);"
        settled = " return new Promise(r => setTimeout(r, 700));"
        if state == "default":
            return BrowserState()
        if state == "shown":
            return BrowserState(enter_js=show, leave_js=_CLEAR)
        if state == "showing":
            return BrowserState(enter_js=show, leave_js=_CLEAR)
        if state == "showing-timed":
            # The fractions of its TransitionSample stop at 2400 of the timer's 3000 ms.
            return BrowserState(enter_js="window.__fqtToast(el);", leave_js=_CLEAR)
        if state == "close-hover":  # shown and settled in real time, then the pointer arrives
            return BrowserState(force=((".close.icon", ("hover",)),),
                                settle_js=show + settled, leave_js=_CLEAR)
        if state == "action-hover":
            return BrowserState(force=((".actions .button", ("hover",)),),
                                settle_js=show + settled, leave_js=_CLEAR)
        if state == "hiding":  # shown, settled in real time, then closed: the scale out
            # `close` starts the scale out a task later; wait until it exists to be sampled.
            return BrowserState(
                settle_js=show + settled,
                enter_js="return new Promise(async r => { window.__fqtClock.freeze(); "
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
        if specimen_id not in LEGACY:
            return self._stack_probes(specimen_id, img)
        from fomantic_qt.toast import box_height
        o = OUTSET
        c = SPECIMENS[specimen_id]
        host_w, host_h = c["host"]
        bh = box_height(True)
        x0 = host_w - 12 - 350
        y0 = 12 if c["position"].startswith("top") else host_h - 12 - (bh + 7)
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

    def _stack_probes(self, specimen_id, img):
        """Probes round every toast of a host, from the geometry the Qt model lays out (the
        part rectangles, measured in the browser, hold that geometry to the reference): the
        padding rows (above the header, below the last line), the side borders, the
        rows above and below the box, the actions band and the first button's flat part."""
        pts = {"page-corner": (OUTSET + 4, OUTSET + 4)}
        for n, g in enumerate(self._geometries(specimen_id), 1):
            x0, x1 = g.toast.left(), g.toast.right()
            cx = (x0 + x1) / 2
            top, bottom = g.toast.top(), g.toast.bottom()
            for dx in (-100, 0, 100):
                pts[f"t{n}-pad-{dx}"] = (round(cx + dx), round(top + 5))
                pts[f"t{n}-above-{dx}"] = (round(cx + dx), round(g.box.top() - 4))
                pts[f"t{n}-below-{dx}"] = (round(cx + dx), round(g.box.bottom() + 4))
            if g.actions is None:
                pts[f"t{n}-pad-bottom"] = (round(cx), round(bottom - 5))
            else:
                a = g.actions
                pts[f"t{n}-band-border"] = (round(cx), round(a.top()))
                pts[f"t{n}-band-fill"] = (round(a.left() + 16), round(a.top() + 10))
                pts[f"t{n}-band-bottom"] = (round(a.left() + 16), round(bottom - 5))
                for k, b in enumerate(g.buttons):
                    pts[f"t{n}-button{k}"] = (round(b.left() + 6), round(b.center().y()))
            for dy in (20, 28):
                pts[f"t{n}-edge-left-{dy}"] = (round(g.box.left()), round(top + dy))
                pts[f"t{n}-edge-right-{dy}"] = (round(g.box.right()) - 1, round(top + dy))
        return {k: v for k, v in pts.items()
                if 0 <= v[0] < img.size[0] and 0 <= v[1] < img.size[1]}

    def _geometries(self, specimen_id):
        """The Qt model's boxes of a host with its toasts shown (in capture coordinates)."""
        from harness import qt_driver
        qt_driver.app()
        w = self._new(specimen_id, None)
        self._show(w, 0)
        return w.geometries()

    def qt_tokens(self):
        from fomantic_qt.toast import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    @staticmethod
    def _new(specimen_id, parent):
        from fomantic_qt.toast import Toast
        c = SPECIMENS[specimen_id]
        w = Toast(*c["host"], c["position"], parent)
        w.setObjectName(specimen_id)
        w.resize(w.sizeHint())
        return w

    def qt_build(self, specimen, parent):
        return self._new(specimen.id, parent)

    @staticmethod
    def _log(widget, toast, index, keep):
        if not hasattr(widget, "_fqt_actions"):
            widget._fqt_actions = []
        widget._fqt_actions.append(f"{toast}:{index}")
        return False if keep else None

    def _show(self, widget, display_time, only=None):
        from fomantic_qt.toast import ToastAction
        c = SPECIMENS[widget.objectName()]
        if not hasattr(widget, "_fqt_actions"):
            widget._fqt_actions = []
        for n, t in enumerate(c["toasts"]):
            if only is not None and only != n + 1:
                continue
            actions = [ToastAction(a["text"], partial(self._log, widget, n, i, a["keep"]),
                                   a["variant"]) for i, a in enumerate(t["actions"])]
            widget.show_toast(t["message"], t["title"], t["cls"], t["close"], display_time,
                              actions=actions, width=t["width"])

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "default":
            return
        if state in ("shown", "close-hover", "action-hover"):
            self._show(widget, 0)
            qt_driver.settle(self, widget)
            g = widget.geometries()[0]
            if state == "close-hover":
                self._move_to(widget, g.close.center())
            elif state == "action-hover":
                self._move_to(widget, g.buttons[0].center())
                qt_driver.settle(self, widget)    # the button's 0.1 s colour transition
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
        m = PART_RE.fullmatch(part)
        if m is None:
            raise KeyError(part)
        g = widget.geometries()[int(m[3] or 1) - 1]
        if m[2] is not None:
            rect = g.buttons[int(m[2])]
        else:
            rect = {"box": g.box, "toast": g.toast, "close": g.close, "message": g.message,
                    "actions": g.actions}[m[1]]
        c = rect.center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_act(self, widget, name):
        if name == "show":
            self._show(widget, None)
        else:
            self._show(widget, None, int(name.split("-")[1]))

    def qt_open(self, widget):
        return widget.is_open()

    def qt_boxes(self, widget):
        return widget.boxes()

    def qt_visible(self, widget):
        return sum(1 for i in widget._items if i.open)

    def qt_tops(self, widget):
        """The border boxes' tops in host coordinates, rounded (a scaled box as the browser
        reports it)."""
        return [round(widget.scaled(i, g).box.y() - widget.margins[0])
                for i, g in zip(widget._items, widget.geometries())]

    def qt_actions(self, widget):
        return ",".join(getattr(widget, "_fqt_actions", []))


COMPONENT = ToastComponent(
    name="toast",
    fomantic_type="module",
    fomantic_name="toast",
    markup=MARKUP,
    css=("reset", "site", "toast", "transition", "icon", "header", "button"),
    scripts=("transition", "toast"),
    init_js=INIT_JS,
    viewport=VIEWPORT,
    cell_px=150,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    actions={"show": "window.__fqtToast(el);",
             **{f"show-{n}": f"window.__fqtToast(el, undefined, {n});"
                for n in range(1, MAX_TOASTS + 1)}},
    transitions=(TransitionSample("ts-anim-top", "showing"),
                 # Not to the end of the timer: its `animationend` closes the toast, and the
                 # scale out then runs on the wall clock between the seek and the screenshot.
                 # 0, 600 ... 2400 ms of 3000: the timer's opacity runs 1 -> 0.2.
                 TransitionSample("ts-anim-top", "showing-timed", (0.0, 0.2, 0.4, 0.6, 0.8)),
                 TransitionSample("ts-anim-top", "close-hover"),
                 TransitionSample("ts-anim-bottom", "hiding")),
    timing_specimen="ts-info",
    timing_parts=("close",),
    observables=(
        # `.visible` is set when the toast starts to show and removed when it starts to close
        Observable("open", js="!!el.querySelector('.ui.toast.visible')", qt="qt_open"),
        Observable("visible", js="el.querySelectorAll('.ui.toast.visible').length",
                   qt="qt_visible"),
        # the box stays in the DOM through the scale out and the 500 ms collapse
        Observable("boxes", js="el.querySelectorAll('.toast-box').length", qt="qt_boxes"),
        Observable("tops", js="Array.from(el.querySelectorAll('.toast-box')).map(b => "
                              "Math.round(b.getBoundingClientRect().top "
                              "- el.getBoundingClientRect().top))", qt="qt_tops"),
        Observable("actions", js="(el.__fqtActions || []).join(',')", qt="qt_actions"),
    ),
    mutations=MUTATIONS,
)
