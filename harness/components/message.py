# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.message`: the default message and the six types
(`info`, `positive`, `warning`, `negative`, `error`, `success`) with a header and a
paragraph; a message with a list; an icon message (a Phosphor `tray` for Fomantic's
`inbox`); one with a close icon; a compact one; and the seven other sizes.

Markup is this module's own (the markup policy in harness.component). Three
messages share the class set `ui message` (the plain one, the list one and the close
one), which the extractor cannot tell apart, so ``specimens()`` builds every inner
HTML from this module's own constants; ``extract()`` still validates the whole of
``MARKUP`` against message.css.

The message module has no JS of its own: dismissal is the documented
``$('.message .close').on('click', ... .transition('fade'))``, so the page loads the
transition module and runs that. Tier 3 samples the close icon's hover (a 0.1 s opacity
transition) and the 300 ms `fadeOut`; tier 4 compares hover, dismissal, a second click
while fading (the transition module queues it, which fades the message back in) and a
click on the body.
"""

from __future__ import annotations

from dataclasses import dataclass

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

PAGE_PAD = 16
VIEWPORT_W = 400
CELL = 130
HEADER = "Changes saved"
TEXT = "Saved to the server."
ITEMS = ("First item", "Second item")
COMPACT_TEXT = "A compact message."
TYPES = ("info", "positive", "warning", "negative", "error", "success")
SIZE_NAMES = ("mini", "tiny", "small", "large", "big", "huge", "massive")


@dataclass(frozen=True)
class Variant:
    id: str
    classes: str
    inner: str
    qt: dict
    states: tuple[str, ...] = ("default",)


def _hp(header=HEADER, text=TEXT) -> str:
    return f'<div class="header">{header}</div><p>{text}</p>'


_LIST = ('<div class="header">%s</div><ul class="list"><li>%s</li><li>%s</li></ul>'
         % (HEADER, *ITEMS))
VARIANTS: tuple[Variant, ...] = (
    Variant("default", "ui message", _hp(), {"header": HEADER, "text": TEXT}),
    *(Variant(t, f"ui {t} message", _hp(), {"header": HEADER, "text": TEXT, "kind": t})
      for t in TYPES),
    Variant("list", "ui message", _LIST, {"header": HEADER, "items": ITEMS}),
    Variant("icon", "ui icon message",
            f'<i class="inbox icon"></i><div class="content">{_hp()}</div>',
            {"header": HEADER, "text": TEXT, "icon": "inbox"}),
    Variant("close", "ui message", f'<i class="close icon"></i>{_hp()}',
            {"header": HEADER, "text": TEXT, "closable": True}, ("default", "hover-close")),
    Variant("compact", "ui compact message", f"<p>{COMPACT_TEXT}</p>",
            {"text": COMPACT_TEXT, "compact": True}),
    *(Variant(s, f"ui {s} message", _hp(), {"header": HEADER, "text": TEXT, "size": s})
      for s in SIZE_NAMES),
)
BY_ID = {v.id: v for v in VARIANTS}
MARKUP = "\n".join(f'<div class="{v.classes}">{v.inner}</div>' for v in VARIANTS)
# the class sets the extractor can tell apart (see the module docstring)
WANTED = {v.id: v.classes for v in VARIANTS if v.id not in ("list", "close")}

TOKEN_NAMES = (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("lineHeight", "length"), ("textColor", "colour"), ("verticalPadding", "length"),
    ("horizontalPadding", "length"), ("background", "colour"), ("borderRadius", "length"),
    ("borderWidth", "length"), ("boxShadow", "shadow"), ("headerFontSize", "length"),
    ("headerFontWeight", "weight"), ("headerLineHeightOffset", "length"),
    ("headerParagraphDistance", "length"), ("messageTextOpacity", "number"),
    ("messageParagraphMargin", "length"), ("listOpacity", "number"), ("listMargin", "length"),
    ("listItemIndent", "length"), ("listItemMargin", "length"), ("iconDistance", "length"),
    ("closeTopDistance", "length"), ("closeRightDistance", "length"), ("closeOpacity", "number"),
    ("iconSize", "length"), ("iconOpacity", "number"),
    *((f"{t}{n}", "colour") for t in TYPES
      for n in ("BackgroundColor", "BorderColor", "HeaderColor", "TextColor")),
    *((s, "length") for s in ("mini", "tiny", "small", "medium", "large", "big", "huge",
                              "massive")),
)
TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in TOKEN_NAMES)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import message
        old = message.TOKENS[name]
        message.TOKENS[name] = value
        return f"message.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _header_uses_text_colour() -> str:
    """A cascade bug no token reveals: a typed message's header takes the text colour."""
    from fomantic_qt import message
    original = message.resolve

    def resolve(kind="default"):
        s = original(kind)
        s.header_color = s.color
        return s
    message.resolve = resolve
    return "resolve: `.ui.<type>.message .header { color }` is lost"


def _ring_not_painted() -> str:
    """Declared values right, painting wrong: the inset border ring of a typed message is not painted."""
    from fomantic_qt import message
    original = message.Message._paint_message

    def paint(self, *args):
        tr = self._tracks["box-shadow"]
        tr.value = tr.end = tr.start = message.QColor(0, 0, 0, 0) if self.kind != "default" \
            else tr.value
        original(self, *args)
    message.Message._paint_message = paint
    return "Message._paint_message: a typed message's ring is transparent"


def _header_margin_always_zero() -> str:
    """A layout bug: the header never takes its negative top margin (only the close icon and the
    icon message show it)."""
    from fomantic_qt import message
    original = message.layout

    def layout(*a, **kw):
        lay = original(*a, **kw)
        h = lay.block("header")
        if h is not None and h.margin_top:
            shift = h.margin_top
            for b in lay.blocks:
                b.y -= shift
            lay.height -= shift
            h.margin_top = 0.0
        return lay
    message.layout = layout
    return "message.layout: the header's negative margin-top is dropped"


def _fade_linear() -> str:
    from fomantic_qt import message
    message.FADE["easing"] = "linear"
    return "message.FADE['easing']: ease -> linear"


def _no_queued_toggle() -> str:
    """The transition module queues a second `fade` asked while one runs; dropping it leaves the
    message hidden."""
    from fomantic_qt import message

    def dismiss(self):
        if self._phase in ("out", "in"):
            return
        self._begin("out" if self._phase == "visible" else "in")
    message.Message.dismiss = dismiss
    return "Message.dismiss: a click while fading is ignored instead of queued"


def _close_never_dismisses() -> str:
    from fomantic_qt import message
    message.Message.dismiss = lambda self: None
    return "Message.dismiss: does nothing"


MUTATIONS = (
    Mutation("token-border", 1, _token("positiveBorderColor", "#a3c294"),
             "off-by-one border colour in the token table"),
    Mutation("padding", 2, _token("horizontalPadding", "22px"),
             "the declared padding, the box's width of text and its height"),
    Mutation("header-colour", 2, _header_uses_text_colour, "a cascade bug no token reveals"),
    Mutation("ring", 2, _ring_not_painted, "declared values right, painting wrong"),
    Mutation("header-margin", 2, _header_margin_always_zero,
             "a layout bug: the header's negative top margin is lost"),
    Mutation("duration", 3, _token("defaultDuration", "150ms"),
             "every message transition runs 150 ms instead of 100 ms"),
    Mutation("fade-easing", 3, _fade_linear, "the 300 ms fade is linear between its keyframes"),
    Mutation("queue", 4, _no_queued_toggle,
             "a second click while fading is lost instead of queued behind the fade"),
    Mutation("dismiss", 4, _close_never_dismisses, "the close icon does nothing"),
)


class MessageComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()   # validates every class of MARKUP against message.css
        return [Specimen(id=f"message-{v.id}", variant=v.id, tag="div", classes=v.classes,
                         inner_html=v.inner, text=" ".join((HEADER, TEXT)), states=v.states)
                for v in VARIANTS]

    def browser_state(self, state):
        if state == "hover-close":
            return BrowserState(force=((".close.icon", ("hover",)),))
        if state in ("dismiss", "show"):
            # `dismiss`: the visible message fades out; `show`: a hidden one (the same call
            # on a hidden message, a queued second click) fades in.
            hide = "$(el).transition('hide'); " if state == "show" else ""
            return BrowserState(
                enter_js=f"el.__fqtClass = el.className; {hide}$(el).transition('fade');",
                leave_js="$(el).transition('stop all'); el.className = el.__fqtClass || "
                         "el.className; el.removeAttribute('style');")
        return BrowserState()

    def probe_points(self, img, style):
        """The corner (outside the radius), the padding clear of text on three sides, and one
        pixel of the inset border ring on each side; never text."""
        w, h = img.size
        return {"corner": (0, 0), "pad-left": (6, h // 2), "pad-top": (w // 2, 5),
                "pad-bottom": (w // 3, h - 6), "ring-left": (0, h // 2),
                "ring-top": (w // 2, 0), "ring-right": (w - 1, h // 2),
                "ring-bottom": (w // 2, h - 1)}

    def qt_tokens(self):
        from fomantic_qt.message import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.message import Message
        v = BY_ID[specimen.variant]
        w = Message(width=VIEWPORT_W - 2 * PAGE_PAD, parent=parent, **v.qt)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        if state == "hover-close":
            c = widget.layout().close.center()
            QApplication.sendEvent(widget, QMouseEvent(
                QEvent.Type.MouseMove, QPointF(c), widget.mapToGlobal(QPointF(c)),
                Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        elif state == "dismiss":
            widget.dismiss()
        elif state == "show":
            widget.hide_now()
            widget.dismiss()

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt import message as M
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px

        lay = widget.layout()
        s = widget.style_now()
        box = M.box_for(s, widget.size_name)
        fg = widget.track("color").value
        T = M.TOKENS
        line = fmt_px(M.LINE_HEIGHT_EM * lay.f)

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        rects = widget.part_rects()
        parts = {"box": {"rect": {"x": 0.0, "y": 0.0, "width": lay.width, "height": lay.height},
                         "style": {**box.part_css(), "color": css_colour(box.color)}}}
        for b in lay.blocks:
            if b.name == "header":
                style = plain_part({"color": css_colour(widget.header_colour()),
                                    "fontSize": fmt_px(b.font_px), "fontWeight": "700",
                                    "marginTop": fmt_px(b.margin_top),
                                    "marginBottom": fmt_px(b.margin_bottom)})
            elif b.name == "text":
                style = plain_part({"color": css_colour(fg), "fontSize": fmt_px(b.font_px),
                                    "marginTop": fmt_px(b.margin_top),
                                    "marginBottom": fmt_px(b.margin_bottom),
                                    "opacity": f"{float(T['messageTextOpacity']):g}"})
            elif b.name == "list":
                style = plain_part({"color": css_colour(fg), "marginTop": fmt_px(b.margin_top),
                                    "marginBottom": fmt_px(b.margin_bottom), "paddingLeft": "0px",
                                    "opacity": f"{float(T['listOpacity']):g}"})
            else:   # li<n>
                style = plain_part({"color": css_colour(fg),
                                    "marginLeft": fmt_px(b.margin_left),
                                    "marginBottom": fmt_px(b.margin_bottom)})
            parts[b.name] = {"rect": rect(rects[b.name]), "style": style}
        if "icon" in rects:
            parts["icon"] = {"rect": rect(rects["icon"]), "style": plain_part({
                "color": css_colour(fg), "fontSize": fmt_px(lay.icon_font),
                "opacity": f"{float(T['iconOpacity']):g}"})}
            parts["content"] = {"rect": rect(rects["content"]),
                                "style": plain_part({"color": css_colour(fg)})}
        if "close" in rects:
            parts["close"] = {"rect": rect(rects["close"]), "style": plain_part({
                "color": css_colour(fg), "fontSize": fmt_px(lay.f),
                "opacity": f"{widget.track('close-opacity').value:g}"})}
        root = {**box.css(), "lineHeight": line}
        return {"style": root, "parts": parts, "box": widget.box_dict()}

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.message import declared_transitions
        has_close = widget.layout().close is not None
        return [d for d in declared_transitions(widget)
                if d.get("part") != "close" or has_close]

    def qt_frame_parts(self, widget):
        out = {"box": {"opacity": f"{widget.fade_opacity():.4f}"}}
        if widget.layout().close is not None:
            out["close"] = {"opacity": f"{widget.track('close-opacity').value:.4f}"}
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "close":
            c = widget.layout().close.center()
            return widget, QPoint(round(c.x()), round(c.y()))
        return super().qt_part_at(widget, part)

    def qt_phase(self, widget):
        return widget.phase()

    def qt_close_hover(self, widget):
        return widget.close_hovered()


COMPONENT = MessageComponent(
    name="message",
    fomantic_type="collection",
    fomantic_name="message",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "message", "icon", "transition"),
    scripts=("transition",),
    init_js="$.fn.transition.settings.useFailSafe = false;\n"
            "$('.message .close').on('click', function () {\n"
            "  $(this).closest('.message').transition('fade');\n"
            "});",
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(
        Part("box", "", declared=("opacity",)),
        Part("header", ".header", declared=("fontSize", "fontWeight", "marginTop", "marginBottom")),
        Part("text", "p", declared=("fontSize", "marginTop", "marginBottom")),
        Part("list", ".list", declared=("marginTop", "marginBottom", "paddingLeft")),
        Part("li1", ".list li:nth-child(1)", declared=("marginLeft", "marginBottom")),
        Part("li2", ".list li:nth-child(2)", declared=("marginLeft", "marginBottom")),
        Part("icon", "i.icon:not(.close)", kind="icon", declared=("fontSize",)),
        Part("content", ".content"),
        Part("close", "i.close.icon", kind="icon", declared=("fontSize", "opacity")),
    ),
    declared_extra=("lineHeight",),
    scenario_parts={"close": "i.close.icon"},
    # a fade out ends in `display: none`, so its last frame has nothing to capture
    transitions=(TransitionSample("message-close", "hover-close"),
                 TransitionSample("message-close", "dismiss", (0.0, 0.25, 0.5, 0.75)),
                 TransitionSample("message-close", "show")),
    timing_specimen="message-default",
    timing_parts=("close",),
    observables=(
        Observable("phase", qt="qt_phase", js="""(() => {
          if (getComputedStyle(el).display === 'none') return 'hidden';
          if (el.classList.contains('out')) return 'out';
          if (el.classList.contains('in')) return 'in';
          return 'visible'; })()"""),
        Observable("close-hover", qt="qt_close_hover",
                   js="el.querySelector('i.close.icon').matches(':hover')"),
    ),
    mutations=MUTATIONS,
)
