# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.slider`: horizontal, with labels and ticks, and
`disabled`.

Markup is this module's own (the pinned package ships no slider example page):
an empty `.ui.slider` (the module builds `.inner`, `.track`, `.track-fill` and
`.thumb` in it), a `.ui.labeled.ticked.slider` with its own `.labels`
(positioned by the module from each label's `data-value`), and a
`.ui.disabled.slider`. All three are initialised to the range 0..10 with the
thumb at 3.

Reference behaviour comes from Fomantic's own slider module
(``scripts=("slider",)``).

States: ``default``, ``hover`` (pointer over the thumb, forced through CDP),
``focus`` (the slider's `:focus`), ``value-0`` / ``value-10`` (the thumb at
either end) and, for the disabled specimen, ``disabled``.

Parts: ``track``, ``fill``, ``thumb``, ``l<i>`` (labels) and ``k<i>`` (their
ticks, `::after`); the label parts exist only on the labeled specimen.
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable,
                               Part, Specimen, TokenSpec, TransitionSample)

MINIMUM, MAXIMUM, START = 0, 10, 3
LABELS = ((0, "0"), (2, "2"), (4, "4"), (6, "6"), (8, "8"), (10, "10"))
LABEL_MARKUP = "".join(f'<div class="label" data-value="{v}">{t}</div>' for v, t in LABELS)
MARKUP = (f'<div class="ui slider"></div>\n'
          f'<div class="ui labeled ticked slider"><div class="labels">{LABEL_MARKUP}</div></div>\n'
          f'<div class="ui disabled slider"></div>')
WANTED = {"slider": "ui slider", "labeled": "ui labeled ticked slider",
          "disabled": "ui disabled slider"}
IDS = {"slider": "sl-slider", "labeled": "sl-labeled", "disabled": "sl-disabled"}
STATES = {"slider": ("default", "hover", "focus", "value-0", "value-10"),
          "labeled": ("default",), "disabled": ("disabled",)}
VIEWPORT = (400, 360)
PAD = 16
CELL = 100
OUTSET = 8

INNER = ".inner"
LABEL = ".labels .label:nth-child({i})"
PARTS = (
    Part("track", f"{INNER} .track"),
    Part("fill", f"{INNER} .track-fill"),
    Part("thumb", f"{INNER} .thumb"),
    *(Part(f"l{i}", LABEL.format(i=i), declared=("fontSize", "paddingTop", "paddingBottom"))
      for i in range(1, len(LABELS) + 1)),
    *(Part(f"k{i}", LABEL.format(i=i) + "::after") for i in range(1, len(LABELS) + 1)),
)

TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in (
    ("emSize", "length"), ("defaultEasing", "easing"), ("height", "length"),
    ("trackHeight", "length"), ("trackPositionTop", "length"), ("background", "colour"),
    ("trackBorderRadius", "length"), ("trackColor", "colour"), ("trackFillHeight", "length"),
    ("trackFillColor", "colour"), ("trackFillBorderRadius", "length"),
    ("thumbHeight", "length"), ("thumbShadow", "shadow"),
    ("thumbTransitionDuration", "duration"), ("disabledOpactiy", "number"),
    ("disabledTrackFillColor", "colour"), ("labelWidth", "length"), ("labelColor", "colour"),
    ("white", "colour"), ("whiteHover", "colour"),
))

INIT_JS = "\n".join(
    f"$('#{i}').slider({{min: {MINIMUM}, max: {MAXIMUM}, start: {START}}});"
    for i in IDS.values())


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import slider
        old = slider.TOKENS[name]
        slider.TOKENS[name] = value
        return f"slider.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _disabled_fill_unchanged() -> str:
    """A cascade bug no token reveals: a disabled slider keeps its dark fill."""
    from fomantic_qt import slider
    slider.Slider._fill_colour = lambda self: slider._c("trackFillColor")
    return "Slider._fill_colour: the disabled track fill is not #ccc"


def _thumb_ring_unpainted() -> str:
    """Declared values right, painting wrong: the thumb's inset ring is never painted."""
    from fomantic_qt import slider

    def paint_thumb(self, p, rect):
        box = self.thumb_box()
        slider.paint_box(p, rect, slider.Box(background=box.background, color=box.color,
                                             radius=box.radius, shadows=[box.shadows[0]],
                                             font_px=box.font_px))
    slider.Slider._paint_thumb = paint_thumb
    return "Slider._paint_thumb: the thumb has no ring and no gradient (declared values unchanged)"


def _thumb_not_lit_on_focus() -> str:
    """A cascade bug: the focused slider's thumb keeps its resting background."""
    from fomantic_qt import slider
    slider.Slider.thumb_lit = lambda self: self.isEnabled() and self._hover_thumb
    return "Slider.thumb_lit: focus no longer lightens the thumb"


def _tick_offset() -> str:
    """The ticks hang one pixel off their labels."""
    from fomantic_qt import slider
    original = slider.layout

    def layout(*a, **kw):
        g = original(*a, **kw)
        for lab in g.labels:
            lab.tick.translate(1.0, 0.0)
        return g
    slider.layout = layout
    return "slider.layout: every tick is 1 px right of its label's centre"


def _thumb_duration() -> str:
    """The thumb fades in 200 ms instead of 300 ms."""
    from fomantic_qt import slider
    original = slider.ms
    slider.ms = lambda value: 200.0 if value == "300ms" else original(value)
    return "slider.ms: the thumb's background fade is built 200 ms long"


def _thumb_easing() -> str:
    """The thumb fade is linear instead of `ease` (the table still says `ease`)."""
    from fomantic_qt import slider
    original = slider.Track
    slider.Track = lambda owner, prop, value, duration, easing, on_change: original(
        owner, prop, value, duration, "linear", on_change)
    return "slider.Track: the thumb's background fade is built linear"


def _page_step() -> str:
    """PageUp / PageDown take three steps instead of two."""
    from fomantic_qt import slider
    slider.SETTINGS["pageMultiplier"] = 3
    return "slider.SETTINGS['pageMultiplier']: 2 -> 3"


def _home_end() -> str:
    """Home and End jump to the ends (Fomantic's slider has no such keys)."""
    from PySide6.QtCore import Qt

    from fomantic_qt import slider
    original = slider.Slider.keyPressEvent

    def key_press(self, event):
        if event.key() == Qt.Key.Key_Home:
            self.set_value(self.minimum)
            event.accept()
        elif event.key() == Qt.Key.Key_End:
            self.set_value(self.maximum)
            event.accept()
        else:
            original(self, event)
    slider.Slider.keyPressEvent = key_press
    return "Slider.keyPressEvent: Home / End jump to the minimum / maximum"


def _release_ignored() -> str:
    """The value follows the pointer while the button is held but is not set on the
    release, so a click (no move) on the track does nothing."""
    from fomantic_qt import slider
    original = slider.Slider.mouseReleaseEvent

    def release(self, event):
        self._dragging = False
        original(self, event)
    slider.Slider.mouseReleaseEvent = release
    return "Slider.mouseReleaseEvent: the release no longer sets the value"


def _press_focuses() -> str:
    """A click gives the slider focus (the module's mousedown preventDefault stops that)."""
    from PySide6.QtCore import Qt

    from fomantic_qt import slider
    original = slider.Slider.mousePressEvent

    def press(self, event):
        original(self, event)
        self.setFocus(Qt.FocusReason.MouseFocusReason)
    slider.Slider.mousePressEvent = press
    return "Slider.mousePressEvent: a press focuses the slider"


MUTATIONS = (
    Mutation("token-fill", 1, _token("trackFillColor", "#1b1c1e"),
             "off-by-one track fill colour in the token table"),
    Mutation("disabled-fill", 2, _disabled_fill_unchanged,
             "a cascade bug no token reveals: the disabled fill stays dark"),
    Mutation("focus-thumb", 2, _thumb_not_lit_on_focus,
             "a cascade bug no token reveals: focus does not lighten the thumb"),
    Mutation("thumb-ring", 2, _thumb_ring_unpainted,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("tick-offset", 2, _tick_offset, "the ticks are a pixel off their labels"),
    Mutation("thumb-duration", 3, _thumb_duration,
             "the thumb fade runs 200 ms instead of 300 ms"),
    Mutation("thumb-easing", 3, _thumb_easing, "the thumb fade is linear instead of `ease`"),
    Mutation("page-step", 4, _page_step, "PageUp / PageDown take three steps, not two"),
    Mutation("home-end", 4, _home_end, "Home and End jump to the ends"),
    Mutation("release-ignored", 4, _release_ignored,
             "a click on the track does not jump (the release does not set the value)"),
    Mutation("press-focuses", 4, _press_focuses, "a click focuses the slider"),
)


class SliderComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=IDS[v], variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=el.text, states=STATES[v],
                         disabled=v == "disabled")
                for v, el in found.items()]

    def browser_state(self, state: str) -> BrowserState:
        if state in ("default", "disabled"):
            return BrowserState()
        if state == "hover":
            return BrowserState(force=((f"{INNER} .thumb", ("hover",)),))
        if state == "focus":
            return BrowserState(force=((None, ("focus",)),))
        n = state.partition("-")[2]
        return BrowserState(enter_js=f"$(el).slider('set value', {n});",
                            leave_js=f"$(el).slider('set value', {START});")

    def probe_points_for(self, specimen_id, img, style):
        """The track (top, middle and bottom rows) and the white above and below it, at
        x positions clear of the thumb's possible places (at 0, 3 and 10); the centre of
        the thumb at each of those places (never its anti-aliased outline); and, on the
        labeled slider, each tick above and below the track."""
        o = OUTSET
        yc = o + 24   # track rows 22..26 of the root
        pts = {}
        xs = [24, 36, 48, 60, 72, 84, 96] + list(range(132, 341, 18))
        for x in xs:
            pts[f"track-{x}"] = (o + x, yc)
            pts[f"track-top-{x}"] = (o + x, yc - 2)
            pts[f"track-bottom-{x}"] = (o + x, yc + 2)
            pts[f"above-{x}"] = (o + x, yc - 8)
            pts[f"below-{x}"] = (o + x, yc + 8)
        # The thumb candidates' centres, kept off the track's rounded caps at x = 7 and 361
        # (a thumb at 0 or 10 is centred there; elsewhere those columns are anti-aliased).
        for cx, offsets in ((13, ((0, 0), (0, -4), (0, 4), (1, 0))),
                            (113, ((0, 0), (0, -6), (0, 6), (-6, 0), (6, 0))),
                            (355, ((0, 0), (0, -4), (0, 4), (-1, 0)))):
            for dx, dy in offsets:
                pts[f"thumb-{cx}-{dx}-{dy}"] = (o + cx + dx, yc + dy)
        if specimen_id == IDS["labeled"]:
            for i, v in enumerate(range(0, 11, 2)):
                x = round(7 + 354 * v / 10)
                if 20 <= x <= 99 or 127 <= x <= 346:
                    pts[f"tick-above-{i}"] = (o + x, yc - 6)
                    pts[f"tick-below-{i}"] = (o + x, yc + 6)
        return pts

    def qt_tokens(self):
        from fomantic_qt.slider import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.slider import Slider
        labeled = specimen.variant == "labeled"
        w = Slider(MINIMUM, MAXIMUM, START, 1, labels=LABELS if labeled else (), ticked=labeled,
                   width=VIEWPORT[0] - 2 * PAD, parent=parent)
        w.setEnabled(not specimen.disabled)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication

        from harness import qt_driver
        if state in ("default", "disabled"):
            return
        if state == "focus":
            qt_driver.focus(widget)
        elif state == "hover":
            c = widget.thumb_rect().center()
            QApplication.sendEvent(widget, QMouseEvent(
                QEvent.Type.MouseMove, c, widget.mapToGlobal(c), Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        else:
            widget.set_value(int(state.partition("-")[2]))

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.slider import measure
        return measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.slider import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {"thumb-bg": widget._thumb.value.name(QColor.NameFormat.HexArgb)}

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        g = widget.layout()
        rect = {"thumb": g.thumb, "track": g.track}[part]
        c = rect.center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_value(self, widget):
        return widget.value()

    def qt_lit(self, widget):
        from fomantic_qt.slider import TOKENS
        from fomantic_qt._css import colour
        return widget._thumb.value.rgba() == colour(TOKENS["whiteHover"]).rgba()


COMPONENT = SliderComponent(
    name="slider",
    fomantic_type="module",
    fomantic_name="slider",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "slider"),
    scripts=("slider",),
    init_js=INIT_JS,
    viewport=(VIEWPORT[0], 2 * PAD + CELL * len(WANTED)),
    cell_px=CELL,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    scenario_parts={"thumb": f"{INNER} .thumb", "track": f"{INNER} .track"},
    transitions=(TransitionSample("sl-slider", "hover"), TransitionSample("sl-slider", "focus")),
    timing_specimen="sl-slider",
    timing_parts=("thumb",),
    frame_values=(FrameValue("thumb-bg", "thumb", "backgroundColor", "colour"),),
    observables=(
        Observable("value", js="$(el).slider('get value')", qt="qt_value"),
        # the thumb is `#f2f2f2` while hovered or focused (read after the 0.3 s fade)
        Observable("lit", qt="qt_lit",
                   js="getComputedStyle(el.querySelector('.thumb')).backgroundColor"
                      " === 'rgb(242, 242, 242)'"),
    ),
    mutations=MUTATIONS,
)
