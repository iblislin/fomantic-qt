# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.modal` (Fomantic's modal, dimmer and transition modules).

Every specimen is a *scene*: a `.dimmable` wrapper (the modal's ``context``,
so its dimmer fills the wrapper, as a page dimmer fills the page) holding an
"Open" button, an empty marker for the backdrop, and the `.ui.modal` with a
header, a content line and actions (a basic and a primary button). The modal
module is initialised on it and ``Open`` is attached to it
(``modal('attach events', ..., 'show')``). The scene is the specimen root; the
dimmer, the modal, its header, content and actions and the two buttons are
parts. The state ``open`` is the modal shown: the browser enters it with
``modal('show')`` and finishes the animations, Qt with ``Modal.show_modal()``.

Markup is this module's own (the markup policy in harness.component).

The reference page is 1000 px wide, so the modal.css media queries land on the
`computer` widths: mini 340, tiny 510, small 680 px.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRectF, Signal
from PySide6.QtWidgets import QWidget

from fomantic_qt import modal as _modal
from fomantic_qt.button import Button
from fomantic_qt.modal import Modal
from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

SCENE_W, SCENE_H = 900, 340
CELL = 360
PAD = 16
VIEWPORT = (1000, 2 * PAD + CELL * 3)
OPEN_AT = (16, 16)
BACKDROP = (10, 300, 20, 20)     # x, y, w, h of an empty corner: where a click lands on the dimmer
TITLE = "Delete file"
TEXT = "Are you sure you want to delete this file?"
BUTTONS = (("Cancel", "basic", "cancel"), ("OK", "primary", "ok"))


@dataclass(frozen=True)
class Scene:
    id: str
    size: str


SCENES = (Scene("modal-mini", "mini"), Scene("modal-tiny", "tiny"), Scene("modal-small", "small"))

_ACTIONS = "".join(
    f'<button class="ui {v} button" data-part="{n}">{t}</button>' for t, v, n in BUTTONS)
MARKUP = "\n".join(
    f'<div class="ui {s.size} modal"><div class="header">{TITLE}</div>'
    f'<div class="content">{TEXT}</div><div class="actions">{_ACTIONS}</div></div>'
    for s in SCENES)

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("background", "colour"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("boxShadow", "shadow"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("headerVerticalPadding", "length"),
    TokenSpec("headerHorizontalPadding", "length"),
    TokenSpec("headerBackground", "colour"),
    TokenSpec("headerColor", "colour"),
    TokenSpec("headerFontWeight", "weight"),
    TokenSpec("miniHeaderSize", "length"),
    TokenSpec("tinyHeaderSize", "length"),
    TokenSpec("smallHeaderSize", "length"),
    TokenSpec("headerFontSize", "length"),
    TokenSpec("contentFontSize", "length"),
    TokenSpec("contentPadding", "length"),
    TokenSpec("contentLineHeight", "number"),
    TokenSpec("contentBackground", "colour"),
    TokenSpec("actionBackground", "colour"),
    TokenSpec("actionPadding", "length"),
    TokenSpec("buttonDistance", "length"),
    TokenSpec("computerWidth", "length"),
    TokenSpec("largeMonitorWidth", "length"),
    TokenSpec("widescreenMonitorWidth", "length"),
    *(TokenSpec(f"{s}{t}Width", "length") for s in ("mini", "tiny", "small")
      for t in ("Computer", "LargeMonitor", "WidescreenMonitor")),
)

PADDING = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft")


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        old = _modal.TOKENS[name]
        _modal.TOKENS[name] = value
        return f"modal.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _setting(key: str, value):
    def apply() -> str:
        old, _modal.SETTINGS[key] = _modal.SETTINGS[key], value
        return f"modal.SETTINGS[{key!r}]: {old} -> {value}"
    return apply


def _width_wrong() -> str:
    """A layout bug no token reveals: every modal is 10 px wider than modal.css says."""
    original = _modal.modal_width
    _modal.modal_width = lambda *a, **kw: original(*a, **kw) + 10
    return "modal.modal_width: +10 px"


def _no_actions_border() -> str:
    """A cascade bug: the actions row loses its top border (declared and painted)."""
    original = _modal.resolve

    def resolve(size="tiny"):
        s = original(size)
        s.border = _modal.QColor(0, 0, 0, 0)
        return s
    _modal.resolve = resolve
    return "resolve: the borders of the header and actions are transparent"


def _escape_ignored() -> str:
    from PySide6.QtCore import Qt
    original = _modal.Modal.keyPressEvent

    def key_press(self, event):
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()
            return
        original(self, event)
    _modal.Modal.keyPressEvent = key_press
    return "Modal: Escape no longer closes"


def _no_focus_trap() -> str:
    _modal.Modal.focusNextPrevChild = lambda self, next_: QWidget.focusNextPrevChild(self, next_)
    return "Modal: Tab and Shift+Tab use the window's focus chain"


def _dimmer_click_ignored() -> str:
    _modal.Modal.mouseReleaseEvent = lambda self, event: event.accept()
    return "Modal: a click on the dimmer no longer closes"


MUTATIONS = (
    Mutation("token-header-colour", 1, _token("headerColor", "rgba(0, 0, 0, 0.86)"),
             "off-by-one header colour in the token table"),
    Mutation("padding", 2, _token("contentPadding", "22px"),
             "the content's declared padding and the modal's height both change"),
    Mutation("width", 2, _width_wrong,
             "a layout bug no token reveals: the modals are 10 px too wide"),
    Mutation("border", 2, _no_actions_border,
             "a cascade bug no token reveals: the header and actions lose their borders"),
    Mutation("duration", 3, _setting("duration", 400),
             "the dimmer and the modal animate for 400 ms instead of 500 ms"),
    Mutation("origin", 3, _setting("origin", (0.5, 0.5)),
             "the scale-in grows from the middle, not from `50% 25%`"),
    Mutation("escape", 4, _escape_ignored),
    Mutation("trap", 4, _no_focus_trap),
    Mutation("dimmer-click", 4, _dimmer_click_ignored),
)


class ModalComponent(Component):
    def _scene_html(self, s: Scene, modal_el) -> str:
        ox, oy = OPEN_AT
        bx, by, bw, bh = BACKDROP
        return (
            f'<button class="ui button" id="{s.id}-open" data-role="open" data-part="open" '
            f'style="position:absolute;left:{ox}px;top:{oy}px">Open</button>'
            f'<div data-role="backdrop" style="position:absolute;left:{bx}px;top:{by}px;'
            f'width:{bw}px;height:{bh}px"></div>'
            f'<div id="{s.id}-modal" class="ui {s.size} modal">{modal_el.inner_html}</div>')

    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(
            id=s.id, variant=s.size, tag="div", classes="",
            inner_html=self._scene_html(s, found[s.size]), text="", states=("open",),
            # `min-height`, not `height`: the modal module clears an inline height
            attrs={"style": f"position:relative;width:{SCENE_W}px;min-height:{SCENE_H}px"})
            for s in SCENES]

    def browser_state(self, state):
        if state != "open":
            return BrowserState()
        modal = "$(el).find('.ui.modal')"
        return BrowserState(
            enter_js=f"{modal}.modal('show');",
            # Hide, then run both transitions' completion at once, so the next
            # `modal('show')` finds the modal hidden, not mid-way out.
            leave_js=f"{modal}.modal('hide'); $(el).find('.ui.modal, .ui.dimmer')"
                     f".transition('complete');")

    # -- probes -----------------------------------------------------------------
    def probe_points_for(self, specimen_id, img, style):
        """Flat colours only: the dimmer, the modal's white and the actions' grey;
        never text, never an edge. The same pixels are probed while the box scales
        (to 0.8 about `50% 25%`), so they sit where the box covers them at every
        scale: within 0.35 of its width from the centre, and at a height between
        9 px and 85% of it, measured from the top. The 9 px one ("top-band") is
        where the transform origin shows: the box's top edge lands at 0.25 x its
        height x (1 - scale) below its resting top, 5.6 px at the 125 ms frame
        (scale 0.88) for `50% 25%`, so that pixel is inside the box, and 11.2 px
        for `50% 50%`, so it is not."""
        s = next(s for s in SCENES if s.id == specimen_id)
        lay = _layout(s)
        g = _box(s, lay)
        cx = g.center().x()
        return {"dimmer": (20, SCENE_H // 2),
                "top-band": (round(cx + 0.35 * g.width()), round(g.y()) + 9),
                "modal-bg": (round(cx + 0.35 * g.width()), round(g.y() + 0.4 * g.height())),
                "actions-bg": (round(cx - 0.35 * g.width()), round(g.y() + 0.75 * g.height()))}

    def probe_points(self, img, style):
        raise NotImplementedError("modal probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        return _modal.TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _Scene(next(s for s in SCENES if s.id == specimen.id), parent)

    def qt_set_state(self, widget, state):
        if state == "open":
            widget.modal.show_modal()

    def qt_state(self, widget):
        return widget.modal.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px
        from PySide6.QtGui import QColor
        m = widget.modal
        s = _modal.resolve(m._size)
        body = css_colour(s.box.color)
        root = Box(background=QColor(0, 0, 0, 0), color=s.box.color, font_px=14.0).css()
        ox, oy = OPEN_AT
        parts = {"open": {"rect": _rect(widget.open.geometry()),
                          "style": _button_style(widget.open)}}
        if m.phase() == "hidden":
            return {"style": root, "parts": parts}
        lay, g = m._layout, m.box_geometry()
        frame = m.frame_parts()
        parts["dimmer"] = {"rect": {"x": 0, "y": 0, "width": SCENE_W, "height": SCENE_H},
                           "style": plain_part({
                               "color": body, "opacity": frame["dimmer"]["opacity"],
                               "backgroundColor": css_colour(_modal.css(_modal.DIMMER["backgroundColor"])),
                               **{k: fmt_px(14.0) for k in PADDING}})}
        transform = "none" if m.at_rest() else frame["modal"]["transform"]
        parts["modal"] = {"rect": _rect(g), "style": {
            **s.box.part_css(), "fontSize": "14px", "color": body, **frame["modal"],
            "transform": transform}}
        vp, hp = s.header_pad
        header = Box(background=_modal.css(_modal.TOKENS["headerBackground"]),
                     color=s.header_colour, padding=(vp, hp, vp, hp),
                     border_width=(0, 0, 1, 0), border_color=s.border,
                     radius=(s.box.radius, s.box.radius, 0, 0), font_px=s.header_px,
                     font_weight=700)
        parts["header"] = {"rect": {"x": g.x(), "y": g.y(), "width": g.width(),
                                    "height": lay.header_h},
                           "style": {**header.part_css(), **header.border_css(),
                                     "lineHeight": fmt_px(s.header_line_height)}}
        content = Box(background=_modal.css(_modal.TOKENS["contentBackground"]), color=s.box.color,
                      padding=(s.content_pad,) * 4, font_px=s.content_px)
        parts["content"] = {"rect": {"x": g.x(), "y": g.y() + lay.header_h, "width": g.width(),
                                     "height": lay.content_h},
                            "style": {**content.part_css(),
                                      "lineHeight": fmt_px(s.content_line_height)}}
        actions = Box(background=s.action_background, color=s.box.color,
                      padding=(s.action_pad,) * 4, border_width=(1, 0, 0, 0),
                      border_color=s.border, radius=(0, 0, s.box.radius, s.box.radius),
                      font_px=14.0)
        parts["actions"] = {"rect": {"x": g.x(), "y": g.y() + lay.header_h + lay.content_h,
                                     "width": g.width(), "height": lay.actions_h},
                            "style": {**actions.part_css(), "textAlign": "right"}}
        for b, r in zip(m.buttons, lay.buttons, strict=True):
            parts[b.objectName()] = {
                "rect": {"x": g.x() + r.x(), "y": g.y() + r.y(), "width": r.width(),
                         "height": r.height()},
                "style": _button_style(b)}
        return {"style": root, "parts": parts}

    def qt_animations(self, widget):
        return widget.modal.animations()

    def qt_declared_transitions(self, widget):
        return _modal.declared_transitions(widget.modal)

    def qt_frame_parts(self, widget):
        return widget.modal.frame_parts()

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        m = widget.modal
        if part == "open":
            return widget.open, QPoint(widget.open.width() // 2, widget.open.height() // 2)
        if part == "backdrop":
            x, y, w, h = BACKDROP
            return m, QPoint(x + w // 2, y + h // 2)
        if part == "header":   # QTest delivers to the widget it is given: name the box itself
            lay = m._layout
            box = m._box
            return box, QPoint(box.width() // 2, _modal.OUTSET + round(lay.header_h / 2))
        if part in ("cancel", "ok"):
            b = next(b for b in m.buttons if b.objectName() == part)
            return b, QPoint(b.width() // 2, b.height() // 2)
        return super().qt_part_at(widget, part)

    def qt_phase(self, widget):
        return widget.modal.phase()

    def qt_focus_part(self, widget):
        from PySide6.QtWidgets import QApplication
        w = QApplication.focusWidget()
        if w is widget.open:
            return "open"
        return widget.modal.focus_part()


def _layout(s: Scene):
    """The modal's layout in the scene, from the library (the Qt buttons' sizes)."""
    sizes = [Button(t, v).sizeHint() for t, v, _ in BUTTONS]
    return _modal.layout(s.size, VIEWPORT[0], SCENE_W, TITLE, TEXT, sizes)


def _box(s: Scene, lay) -> QRectF:
    """The border box in scene coordinates, edges snapped as Chromium paints them."""
    from fomantic_qt.popup import snap
    x, y = (SCENE_W - lay.width) / 2, (SCENE_H - lay.height) / 2
    left, top = snap(x), snap(y)
    return QRectF(left, top, snap(x + lay.width) - left, snap(y + lay.height) - top)


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _button_style(b: Button) -> dict:
    from fomantic_qt._box import plain_part
    from fomantic_qt._css import css_colour
    s = b.style_now()
    return plain_part({"color": css_colour(s.color), "backgroundColor": css_colour(s.background),
                       "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
                       "borderTopLeftRadius": "4px", "borderTopRightRadius": "4px",
                       "opacity": f"{s.opacity:g}"})


class _Scene(QWidget):
    """The Qt scene: an Open button, an empty corner and the modal over them."""

    activated = Signal()  # nothing in a modal scene counts as an activation here

    def __init__(self, scene: Scene, parent):
        super().__init__(parent)
        self.setFixedSize(SCENE_W, SCENE_H)
        self.open = Button("Open", "default", self)
        self.open.setObjectName("open")
        self.open.resize(self.open.sizeHint())
        self.open.move(*OPEN_AT)
        self.modal = Modal(self, TITLE, TEXT, BUTTONS, scene.size)
        self.open.clicked.connect(self.modal.show_modal)   # modal('attach events', ..., 'show')


COMPONENT = ModalComponent(
    name="modal",
    fomantic_type="module",
    fomantic_name="modal",
    markup=MARKUP,
    wanted={s.size: f"ui {s.size} modal" for s in SCENES},
    css=("reset", "site", "button", "dimmer", "modal", "transition"),
    scripts=("transition", "dimmer", "modal"),
    init_js="$.fn.transition.settings.useFailSafe = false;\n" + "\n".join(
        f"$('#{s.id}-modal').modal({{context: '#{s.id}'}})"
        f".modal('attach events', '#{s.id}-open', 'show');" for s in SCENES),
    viewport=VIEWPORT,
    cell_px=CELL,
    page_pad_px=PAD,
    font_px=14.0,
    token_specs=TOKEN_SPECS,
    parts=(
        Part("dimmer", ".ui.dimmer", declared=(*PADDING, "opacity")),
        Part("modal", ".ui.modal", declared=("fontSize", "opacity", "transform")),
        Part("header", ".ui.modal > .header",
             declared=(*PADDING, "fontSize", "fontWeight", "lineHeight", "borderBottomWidth",
                       "borderBottomColor")),
        Part("content", ".ui.modal > .content", declared=(*PADDING, "fontSize", "lineHeight")),
        Part("actions", ".ui.modal > .actions", declared=(*PADDING, "textAlign")),
        Part("cancel", "[data-part='cancel']"),
        Part("ok", "[data-part='ok']"),
        Part("open", "[data-part='open']"),
    ),
    scenario_parts={"open": "[data-part='open']", "backdrop": "[data-role='backdrop']",
                    "header": ".ui.modal > .header", "cancel": "[data-part='cancel']",
                    "ok": "[data-part='ok']"},
    transitions=(TransitionSample("modal-tiny", "open"),),
    timing_specimen="modal-tiny",
    observables=(
        Observable("phase", qt="qt_phase", js="""(() => {
          const m = el.querySelector('.ui.modal');
          if (getComputedStyle(m).display === 'none') return 'hidden';
          if (m.classList.contains('in')) return 'in';
          if (m.classList.contains('out')) return 'out';
          return 'shown'; })()"""),
        Observable("focus", qt="qt_focus_part", js="""(() => {
          const a = document.activeElement;
          if (!a || !el.contains(a)) return null;
          if (a.dataset.part) return a.dataset.part;
          return a.classList.contains('modal') ? 'modal' : null; })()"""),
    ),
    mutations=MUTATIONS,
)
