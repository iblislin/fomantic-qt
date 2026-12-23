# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.feed`: events with an image or an icon label, a summary (a `.user`,
text, links and an inline `.date`), a block `.date`, `.extra` text and images and a `.meta` with
a `.like` link and its heart; the sizes mini to massive; and the like link under the pointer.

Own markup (the markup policy in harness.component): every specimen is described once, as a list
of event dicts, and both its HTML and the Qt side's ``EventSpec`` list are made from that, so the
two cannot drift. The label image is a generated 35 x 35 PNG (2.5em at 14 px) and the extra images
84 x 84 (6em), so each is shown at its natural size at the default size and both sides copy its
pixels; at the other sizes they are scaled and only the interiors of the bands are probed.

The page is 1000 px wide with a 100 px margin: a feed is as wide as its container (800 px).

Compared: every event's box and padding, its label, image or icon box, content margins, date,
summary, user, inline date, extra text and images, meta, like link and heart rects; text
declarations and colours; pixel probes on the label image's and extra images' bands, the bold
summary's ink (darkest pixel and a flat stem's foot) and strips above and below the baseline of
every regular run.
"""

from __future__ import annotations

import base64
import io

from PIL import Image
from PySide6.QtCore import QPoint

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable, Part,
                               Specimen, TokenSpec, TransitionSample)
from harness.components._ink import paint_text_mutation, scaled_run_probes


def _strip_run(px_: float, weight: int) -> bool:
    """A run the 1x probes compare by strips (everything but the bold summary of 12 px+)."""
    return not (weight >= 600 and px_ >= 12)

VIEWPORT_W = 1000
PAGE_PAD = 100
AVAIL = VIEWPORT_W - 2 * PAGE_PAD     # 800
CELL = 340
SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")


def _png(n: int) -> bytes:
    """A generated n x n picture: three coloured bands."""
    img = Image.new("RGB", (n, n), (33, 133, 208))
    for y in range(n // 3, 2 * n // 3):
        for x in range(n):
            img.putpixel((x, y), (251, 189, 8))
    for y in range(2 * n // 3, n):
        for x in range(n):
            img.putpixel((x, y), (33, 186, 69))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


PNGS = {35: _png(35), 84: _png(84)}
URIS = {n: "data:image/png;base64," + base64.b64encode(b).decode() for n, b in PNGS.items()}

EXTRA_TEXT = ("Ours is a life of constant reruns. We are always circling back to where we were "
              "before and it is difficult to know.")


def E(label="img", date=None, summary=(), extra_text=None, extra_images=0, like=None) -> dict:
    return {"label": label, "date": date, "summary": tuple(summary), "extra_text": extra_text,
            "extra_images": extra_images, "like": like}


def P(kind: str, text: str) -> tuple[str, str]:
    return kind, text


FRIEND = (P("user", "Elliot Fu"), P("text", " added you as a friend"), P("date", "1 Hour Ago"))
GROUP = (P("text", "You added "), P("link", "Jenny Hess"), P("text", " to your "),
         P("link", "coworker"), P("text", " group."), P("date", "3 days ago"))
SHORT = (P("text", "Helen Troy added a photo"),)


def V(events, states=("default",), lax=False, **opts):
    return {"events": events, "states": states, "lax": lax, "opts": opts}


VARIANTS: dict[str, dict] = {
    "events": V([E("img", None, FRIEND, like="4 Likes"),
                 E("file", None, GROUP, extra_text=EXTRA_TEXT),
                 E("img", "2 Days Ago", (P("text", "Helen Troy added 2 new illustrations"),),
                   extra_images=2)]),
    "label-only": V([E("img", None, SHORT)]),
    "icon-only": V([E("file", None, SHORT)]),
    "no-label": V([E(None, "2 Days Ago", SHORT, extra_text=EXTRA_TEXT)]),
    "like": V([E("img", None, FRIEND, like="4 Likes")], ("default", "hover-like"), lax=True),
}
for _s in SIZES:
    VARIANTS[f"size-{_s}"] = V([E("img", None, FRIEND, like="4 Likes")], size=_s)


def _event_html(e: dict) -> str:
    label = ""
    if e["label"] == "img":
        label = f'<div class="label"><img src="{URIS[35]}"></div>'
    elif e["label"] is not None:
        label = f'<div class="label"><i class="{e["label"]} icon"></i></div>'
    content = []
    if e["date"]:
        content.append(f'<div class="date">{e["date"]}</div>')
    if e["summary"]:
        inner = "".join({"text": lambda t: t, "link": lambda t: f"<a>{t}</a>",
                         "user": lambda t: f'<a class="user">{t}</a>',
                         "date": lambda t: f'<div class="date">{t}</div>'}[k](t)
                        for k, t in e["summary"])
        content.append(f'<div class="summary">{inner}</div>')
    if e["extra_text"]:
        content.append(f'<div class="extra text">{e["extra_text"]}</div>')
    if e["extra_images"]:
        content.append('<div class="extra images">'
                       + f'<img src="{URIS[84]}">' * e["extra_images"] + "</div>")
    if e["like"]:
        content.append(f'<div class="meta"><a class="like"><i class="like icon"></i> '
                       f'{e["like"]}</a></div>')
    return f'<div class="event">{label}<div class="content">{"".join(content)}</div></div>'


def inner_html(variant: str) -> str:
    return "".join(_event_html(e) for e in VARIANTS[variant]["events"])


def root_class(v: str) -> str:
    size = VARIANTS[v]["opts"].get("size")
    return f"ui {size} feed" if size else "ui feed"


MARKUP = "\n".join(f'<div class="{root_class(v)}">{inner_html(v)}</div>' for v in VARIANTS)


def _token_specs() -> tuple[TokenSpec, ...]:
    """Every token of the library's table, classified by its value."""
    import re

    from fomantic_qt.feed import TOKENS
    out = []
    for name, v in TOKENS.items():
        if re.fullmatch(r"#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)", v):
            kind = "colour"
        elif name.endswith("FontWeight"):
            kind = "weight"
        elif name == "defaultEasing":
            kind = "easing"
        elif name == "defaultDuration":
            kind = "duration"
        elif re.fullmatch(r"-?[\d.]+(px|em|rem)|0", v):
            kind = "length"
        elif re.fullmatch(r"-?[\d.]+", v):
            kind = "number"
        else:
            kind = "text"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()
MAX_EVENTS = 3
TEXTP = ("fontSize", "fontWeight", "marginTop", "marginBottom", "display")


def _parts() -> tuple[Part, ...]:
    out = []
    for k in range(1, MAX_EVENTS + 1):
        s = f":scope > .event:nth-child({k})"
        out += [
            Part(f"e{k}", s, declared=("display", "paddingTop", "paddingBottom")),
            Part(f"label{k}", f"{s} > .label", declared=("display", "width")),
            Part(f"limg{k}", f"{s} > .label > img", declared=("display", "width")),
            Part(f"licon{k}", f"{s} > .label > i.icon", kind="icon",
                 declared=("fontSize", "width", "paddingTop", "marginRight", "opacity")),
            Part(f"content{k}", f"{s} > .content",
                 declared=("display", "marginTop", "marginBottom", "marginLeft")),
            Part(f"date{k}", f"{s} > .content > .date", declared=(*TEXTP, "paddingTop")),
            Part(f"summary{k}", f"{s} > .content > .summary", declared=TEXTP),
            Part(f"user{k}", f"{s} > .content > .summary > .user", declared=("display",)),
            Part(f"sdate{k}", f"{s} > .content > .summary > .date",
                 declared=(*TEXTP, "marginLeft")),
            Part(f"etext{k}", f"{s} > .content > .extra.text",
                 declared=("fontSize", "marginTop", "maxWidth", "lineHeight", "display")),
            Part(f"eimgs{k}", f"{s} > .content > .extra.images",
                 declared=("marginTop", "display")),
            Part(f"eimg{k}", f"{s} > .content > .extra.images > img:nth-child(1)",
                 declared=("width", "marginRight", "display")),
            Part(f"meta{k}", f"{s} > .content > .meta",
                 declared=("fontSize", "marginTop", "display")),
            Part(f"like{k}", f"{s} > .content > .meta > .like", declared=("display",)),
            Part(f"ico{k}", f"{s} > .content > .meta > .like > i.icon", kind="icon",
                 declared=("fontSize", "width", "marginRight", "opacity")),
        ]
    return tuple(out)


PARTS = _parts()
ROOT_EXTRA = ("display", "width", "marginTop", "marginBottom", "lineHeight")
SCENARIO_PARTS = {"l1": ".meta .like", "e1": ".event"}


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import feed
        old = feed.TOKENS[name]
        feed.TOKENS[name] = value
        return f"feed.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _like_instant() -> str:
    """A timing bug: the like link's colour changes at once (no 0.2 s fade)."""
    from fomantic_qt import feed
    original = feed.Feed.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for t in self.tracks():
            t.anim.setDuration(1)
    feed.Feed.__init__ = init
    return "Feed.__init__: the like colour fades in 1 ms"


def _icon_not_red() -> str:
    """A cascade bug: `.like:hover i.icon` never applies; the heart keeps the link's colour."""
    from fomantic_qt import feed
    feed.Feed.icon_colour = lambda self, i: self.like_colour(i)
    return "Feed.icon_colour: the heart never turns red"


def _no_hover() -> str:
    """A cascade bug: the like link never reacts to the pointer."""
    from fomantic_qt import feed
    feed.Feed._hit = lambda self, pos: None
    return "Feed._hit: no like link is ever hovered"


def _no_negative_margin() -> str:
    """A layout bug: the standalone date's negative top margin is dropped."""
    from fomantic_qt import feed
    original = feed.length
    feed.length = lambda value, em=14.0, root=14.0: (
        0.0 if value == "-0.5rem" else original(value, em, root))
    return "length: -0.5rem is 0"


def _no_inline_block_baseline() -> str:
    """A layout bug: the summary's line ignores its inline-blocks' baselines."""
    from fomantic_qt import feed
    original = feed.text_baseline
    feed.text_baseline = lambda px, lh, weight: original(14.0, lh, weight) if px < 13 else original(
        px, lh, weight)
    return "text_baseline: a small inline-block is aligned as the 14 px text"


def _paint_summary_low() -> str:
    """Paint-only bug: the widget draws the summary text 1 px low while its boxes, declared
    values and the layout function the probes use are unchanged."""
    from fomantic_qt import feed
    original = feed.Feed.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for ev in self._events:
            for r in ev.runs:
                if r.role in ("text", "link"):
                    r.baseline += 1
    feed.Feed.__init__ = init
    return "Feed.__init__: the summary text is drawn 1 px lower than its box"


def _paint_extra_low() -> str:
    """Paint-only bug: the widget draws the extra text 1 px low."""
    from fomantic_qt import feed
    original = feed.Feed.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for ev in self._events:
            for r in ev.runs:
                if r.role == "extra":
                    r.baseline += 1
    feed.Feed.__init__ = init
    return "Feed.__init__: the extra text is drawn 1 px lower than its box"


def _paint_square_label() -> str:
    """Paint-only bug: the label image is drawn square."""
    from fomantic_qt import feed
    original = feed.rounded
    feed.rounded = lambda rect, radius: original(rect, 0.0)
    return "rounded: the label image is not round"


MUTATIONS = (
    Mutation("token-like-hover", 1, _token("likeHoverColor", "#ff2734")),
    Mutation("token-padding", 1, _token("eventPadding", "0.25rem 0")),
    Mutation("token-duration", 1, _token("likeTransition", "0.3s color ease")),
    Mutation("label-width", 2, _token("labelWidth", "2.6em"),
             "the label and the image are 1.4 px wider"),
    Mutation("content-margin", 2, _token("labeledContentMargin", "0.5em 0 0.35714286em 1.3em"),
             "the content starts 2.2 px right"),
    Mutation("event-padding", 2, _token("eventPadding", "0.3rem 0"),
             "every event but the first is 2.4 px taller"),
    Mutation("date-margin", 2, _token("dateMargin", "-0.4rem 0 0"),
             "the date is 1.4 px lower"),
    Mutation("extra-margin", 2, _token("extraMargin", "0.6em 0 0"),
             "the extra blocks are 1.4 px lower"),
    Mutation("image-width", 2, _token("extraImageWidth", "6.5em"),
             "the extra images are 7 px wider"),
    Mutation("meta-margin", 2, _token("metadataMargin", "0.7em 0 0"),
             "the meta is 1.7 px lower"),
    Mutation("summary-date", 2, _token("summaryDateMargin", "0 0 0 0.7em"),
             "the inline date is 1.7 px right"),
    Mutation("no-negative-margin", 2, _no_negative_margin, "a layout bug no token reveals"),
    Mutation("inline-block-baseline", 2, _no_inline_block_baseline,
             "a layout bug no token reveals"),
    Mutation("paint-summary", 2, _paint_summary_low,
             "boxes and declared values are right: only the baseline probes see it"),
    Mutation("paint-extra", 2, _paint_extra_low,
             "boxes and declared values are right: only the strips around the baseline see it"),
    Mutation("paint-label", 2, _paint_square_label,
             "declared radius and boxes are right: only the pixels at the image's corner see it"),
    Mutation("paint-regular-colour", 2,
             paint_text_mutation("feed", lighter=12, select=_strip_run),
             "regular runs painted 12 levels lighter: the @4x ink sees it"),
    Mutation("paint-regular-weight", 2,
             paint_text_mutation("feed", weight=700, select=_strip_run),
             "regular runs painted bold: the @4x means see it"),
    Mutation("fade-instant", 3, _like_instant, "the like link changes colour in 1 ms, not 0.2 s"),
    Mutation("heart-not-red", 4, _icon_not_red, "the heart stays grey under the pointer"),
    Mutation("hover-ignored", 4, _no_hover, "the like link never reacts to the pointer"),
)


def round_half_up(v: float) -> int:
    import math
    return math.floor(v + 0.5)


def _darkest(img, box, ref):
    left, top, right, bottom = box
    right, bottom = min(right, img.width), min(bottom, img.height)
    best, at = -1, (max(left, 0), max(top, 0))
    for y in range(max(top, 0), bottom):
        for x in range(max(left, 0), right):
            c = img.getpixel((x, y))
            d = sum(abs(a - b) for a, b in zip(c, ref, strict=True))
            if d > best:
                best, at = d, (x, y)
    return at


def _flat_foot(img, box, ref):
    """The column of a flat-bottomed stem in ``box`` (the baseline is its bottom), or None; see
    harness.components.statistic for why only a flat stem is a fair probe under the baseline."""
    left, _, right, base = box
    xs = range(max(left, 0), min(right, img.width))
    if not xs or not 1 <= base < img.height:
        return None

    def dist(p):
        return sum(abs(a - b) for a, b in zip(p, ref, strict=True))

    above = {x: dist(img.getpixel((x, base - 1))) for x in xs}
    below = {x: dist(img.getpixel((x, base))) for x in xs}
    peak = max(above.values())
    flat = [x for x in xs if above[x] >= 0.85 * peak and below[x] <= 6]
    return flat[0] if flat else None


def _qt_image(n: int):
    from PySide6.QtGui import QImage
    return QImage.fromData(PNGS[n])


def specs_of(variant: str):
    from fomantic_qt.feed import EventSpec, Piece
    out = []
    for e in VARIANTS[variant]["events"]:
        label = _qt_image(35) if e["label"] == "img" else e["label"]
        out.append(EventSpec(label=label, date=e["date"],
                             summary=tuple(Piece(k, t) for k, t in e["summary"]),
                             extra_text=e["extra_text"],
                             extra_images=tuple(_qt_image(84) for _ in range(e["extra_images"])),
                             like=e["like"]))
    return out


def qt_options(variant: str) -> dict:
    return {"width": float(AVAIL), **VARIANTS[variant]["opts"]}


def layouts(variant: str):
    from fomantic_qt.feed import layout_feed
    o = qt_options(variant)
    return layout_feed(specs_of(variant), o["width"], size=o.get("size"))


class FeedComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [Specimen(id=f"feed-{v}", variant=v, tag="div",
                         classes=root_class(v),
                         inner_html=inner_html(v), text="", states=d["states"])
                for v, d in VARIANTS.items()]

    def browser_state(self, state):
        if state == "hover-like":
            return BrowserState(force=((".like", ("hover",)),))
        return BrowserState()

    def probe_points_for(self, specimen_id, img, style):
        """The label image's and the extra images' band interiors, the bold summary's darkest
        pixel and (where it has one) a flat stem's foot, and a strip above and below the baseline
        of every regular run. A specimen sampled at the SAME points on both sides while it fades
        (``lax``) keeps no foot probes: Qt's glyph may leave a faint pixel where the
        browser's is blank."""
        from fomantic_qt._box import text_width
        v = specimen_id.removeprefix("feed-")
        events, _ = layouts(v)
        lax = VARIANTS[v]["lax"]
        pts = {}
        for k, ev in enumerate(events):
            for name, r in (("limg", ev.label_img), *((f"eimg{j}", r) for j, r in
                                                       enumerate(ev.images))):
                if r is None:
                    continue
                x0, y0 = round_half_up(r.left()), round_half_up(r.top())
                x1, y1 = round_half_up(r.right()), round_half_up(r.bottom())
                mx, h = (x0 + x1) // 2, y1 - y0
                for b, f in enumerate((1 / 6, 1 / 2, 5 / 6)):
                    pts[f"e{k}-{name}-band{b}"] = (mx, y0 + int(h * f))
                if name == "limg":     # a round image: the corner shows the page, not the image
                    pts[f"e{k}-limg-corner"] = (x0, y0)
            for n, run in enumerate(ev.runs):
                base = round_half_up(run.baseline)
                left = max(int(run.x) - 1, 0)
                right = min(int(run.x + text_width(run.text, run.px, run.weight)) + 2, img.width)
                if run.weight >= 600 and run.px >= 12:
                    box = (left, base - round(0.7 * run.px), right, base)
                    pts[f"e{k}-ink{n}"] = _darkest(img, box, (255, 255, 255))
                    x = None if lax else _flat_foot(img, box, (255, 255, 255))
                    if x is not None:
                        pts[f"e{k}-below-ink{n}"] = (x, base)
                    continue
                pts[f"e{k}-foot{n}"] = (left, base - 2, right, base)
                pts[f"e{k}-under{n}"] = (left, base, right, base + 2)
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("feed probes depend on the specimen: probe_points_for")

    # Small-text pixels (spec, decided 2026-12-07): the regular runs are compared at 1x by the
    # mean of a strip above and one below the baseline (which keeps their position), not by a
    # pixel of their ink, which the two rasterisers do not agree on at 1x. Their ink is
    # compared at SMALL_TEXT_SCALE x: each run's solid ink pixel and its padded box's mean.
    # 4 is the smallest at which every run's box holds a flat inked pixel on both sides
    # (measured: 11 of 58 boxes hold none at 3x, 0 at 4x; every probe agrees at both, at 4x
    # within dE2000 0.32).
    SMALL_TEXT_SCALE = 4

    def _strip_runs(self, v: str):
        """[(px, width, x, baseline)] of the runs the 1x probes compare by strips."""
        from fomantic_qt._box import text_width
        events, _ = layouts(v)
        return [(run.px, text_width(run.text, run.px, run.weight), run.x,
                 round_half_up(run.baseline))
                for ev in events for run in ev.runs
                if _strip_run(run.px, run.weight)]

    def probe_scales_for(self, specimen_id):
        v = specimen_id.removeprefix("feed-")
        return (self.SMALL_TEXT_SCALE,) if self._strip_runs(v) else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        return scaled_run_probes(img, self._strip_runs(specimen_id.removeprefix("feed-")),
                                 scale, ref=(255, 255, 255))

    def qt_tokens(self):
        from fomantic_qt.feed import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.feed import Feed
        o = qt_options(specimen.variant)
        return Feed(specs_of(specimen.variant), width=o.pop("width"), parent=parent, **o)

    def qt_set_state(self, widget, state):
        if state == "default":
            widget.set_hover(None)
        elif state == "hover-like":
            widget.set_hover(0)
        else:
            raise ValueError(state)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return _measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.feed import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {"like-colour": widget.like_colour(0).name(QColor.NameFormat.HexArgb)}

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        ev = widget.events()[0]
        r = {"l1": ev.like, "e1": ev.rect}[part]
        return widget, QPoint(round(r.center().x()), round(r.center().y()))

    def qt_hover_like(self, widget):
        return widget.hover_like()

    def qt_like_colours(self, widget):
        return "|".join(_rgba(widget.like_colour(i)) for i, e in enumerate(widget.events())
                        if e.like is not None)

    def qt_icon_colours(self, widget):
        return "|".join(_rgba(widget.icon_colour(i)) for i, e in enumerate(widget.events())
                        if e.like is not None)


def _rgba(c) -> str:
    return f"{c.red()},{c.green()},{c.blue()},{round(c.alphaF(), 4):g}"


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _px(v: float) -> str:
    from fomantic_qt._css import fmt_px
    return fmt_px(v)


def _computed(value: str, em: float = 14.0) -> str:
    """A token length as a browser reports the computed value: the float32 product, not the
    LayoutUnit the layout uses (0.3em of 14 px is 4.2px, laid out as 4.1875)."""
    import numpy as np
    v = value.strip()
    if v == "0":
        return "0px"
    if v.endswith("rem"):
        return _px(float(np.float32(v[:-3]) * np.float32(14.0)))
    if v.endswith("em"):
        return _px(float(np.float32(v[:-2]) * np.float32(em)))
    return v


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import feed as K
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import colour, css_colour

    T = K.TOKENS
    em = K.font_size(widget.size_name)
    text = css_colour(colour(T["textColor"]))
    line = _px(float(T["lineHeight"][:-2]) * 14.0)           # 19.999px, as the page inherits
    parts = {}
    for i, ev in enumerate(widget.events()):
        k = i + 1
        if k > MAX_EVENTS:
            break
        spec = ev.spec
        parts[f"e{k}"] = {"rect": _rect(ev.rect), "style": plain_part({
            "color": text, "display": "flex", "paddingTop": _px(ev.pad_top),
            "paddingBottom": _px(ev.pad_bottom)})}
        if ev.label is not None:
            parts[f"label{k}"] = {"rect": _rect(ev.label), "style": plain_part({
                "color": text, "display": "block", "width": _px(ev.label.width())})}
        if ev.label_img is not None:
            parts[f"limg{k}"] = {"rect": _rect(ev.label_img), "style": plain_part({
                "color": text, "display": "inline", "width": _px(ev.label_img.width()),
                "borderTopLeftRadius": _px(7000.0), "borderTopRightRadius": _px(7000.0)})}
        if ev.label_icon is not None:
            f = ev.icon_px
            parts[f"licon{k}"] = {"rect": _rect(ev.label_icon), "style": plain_part({
                "color": css_colour(colour(T["iconLabelColor"])), "fontSize": _px(f),
                "width": _px(ev.label_icon.width()), "paddingTop": _computed("0.25em", f),
                "marginRight": _computed("0.25rem")})}
        has_label = spec.label is not None
        parts[f"content{k}"] = {"rect": _rect(ev.content), "style": plain_part({
            "color": text, "display": "block",
            "marginTop": _computed("0.5em", em) if has_label else "0px",
            "marginBottom": _computed("0.35714286em", em) if has_label else "0px",
            "marginLeft": _computed("1.14285714em", em) if has_label else "0px"})}
        if ev.date is not None:
            parts[f"date{k}"] = {"rect": _rect(ev.date), "style": plain_part({
                "color": css_colour(colour(T["dateColor"])), "fontSize": _px(em),
                "fontWeight": "400", "marginTop": _px(K.length("-0.5rem")), "marginBottom": "0px",
                "display": "block", "paddingTop": "0px"})}
        if ev.summary is not None:
            parts[f"summary{k}"] = {"rect": _rect(ev.summary), "style": plain_part({
                "color": css_colour(colour(T["summaryColor"])), "fontSize": _px(em),
                "fontWeight": "700", "marginTop": "0px", "marginBottom": "0px",
                "display": "block"})}
        if ev.user is not None:
            parts[f"user{k}"] = {"rect": _rect(ev.user), "style": plain_part({
                "color": css_colour(colour(K.LINK_COLOUR)), "display": "inline-block"})}
        if ev.summary_date is not None:
            dpx = float(K.f32(K.f32(float(T["summaryDateFontSize"][:-2])) * K.f32(em)))
            parts[f"sdate{k}"] = {"rect": _rect(ev.summary_date), "style": plain_part({
                "color": css_colour(colour(T["summaryDateColor"])), "fontSize": _px(dpx),
                "fontWeight": "400", "marginTop": "0px", "marginBottom": "0px",
                "display": "inline-block", "marginLeft": _computed("0.5em", dpx)})}
        if ev.extra_text is not None:
            parts[f"etext{k}"] = {"rect": _rect(ev.extra_text), "style": plain_part({
                "color": css_colour(colour(T["extraColor"])), "fontSize": _px(em),
                "marginTop": _computed("0.5em", em), "maxWidth": T["extraTextMaxWidth"],
                "lineHeight": line, "display": "block"})}
        if ev.extra_images is not None:
            parts[f"eimgs{k}"] = {"rect": _rect(ev.extra_images), "style": plain_part({
                "color": css_colour(colour(T["extraColor"])),
                "marginTop": _computed("0.5em", em), "display": "block"})}
            parts[f"eimg{k}"] = {"rect": _rect(ev.images[0]), "style": plain_part({
                "color": css_colour(colour(T["extraColor"])),
                "width": _px(ev.images[0].width()), "marginRight": _computed("0.25em", em),
                "display": "inline-block"})}
        if ev.meta is not None:
            mpx = float(K.f32(K.f32(float(T["metadataFontSize"][:-2])) * K.f32(em)))
            parts[f"meta{k}"] = {"rect": _rect(ev.meta), "style": plain_part({
                "color": css_colour(colour(T["metadataColor"])), "fontSize": _px(mpx),
                "marginTop": _computed("0.5em", mpx), "display": "inline-block"})}
            parts[f"like{k}"] = {"rect": _rect(ev.like), "style": plain_part({
                "color": css_colour(widget.like_colour(i)), "display": "inline"})}
            parts[f"ico{k}"] = {"rect": _rect(ev.like_icon), "style": plain_part({
                "color": css_colour(widget.icon_colour(i)), "fontSize": _px(mpx),
                "width": _px(ev.like_icon.width()), "marginRight": _computed("0.25rem")})}
    style = {**Box(background=QColor(0, 0, 0, 0), color=colour(T["textColor"]),
                   font_px=em).css(), "color": text, "display": "block",
             "width": _px(widget.width_now()), "marginTop": "0px", "marginBottom": "0px",
             "lineHeight": _px(19.999)}
    return {"style": style, "parts": parts}


def _frame_values() -> tuple[FrameValue, ...]:
    return (FrameValue("like-colour", "like1", "color", "colour"),)


COMPONENT = FeedComponent(
    name="feed",
    fomantic_type="view",
    fomantic_name="feed",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "feed", "icon"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    transitions=(TransitionSample("feed-like", "hover-like"),),
    timing_specimen="feed-like",
    timing_parts=("like1",),
    frame_values=_frame_values(),
    observables=(
        Observable("hover-like",
                   "[...el.querySelectorAll('.event')].findIndex(e => e.querySelector('.like') "
                   "&& e.querySelector('.like').matches(':hover'))", "qt_hover_like"),
        Observable("like-colours",
                   "[...el.querySelectorAll('.meta > .like')].map(a => { const m = "
                   "getComputedStyle(a).color.match(/[\\d.]+/g); return m[0] + ',' + m[1] + ',' "
                   "+ m[2] + ',' + (m[3] === undefined ? '1' : m[3]); }).join('|')",
                   "qt_like_colours"),
        Observable("icon-colours",
                   "[...el.querySelectorAll('.like > i.icon')].map(a => { const m = "
                   "getComputedStyle(a).color.match(/[\\d.]+/g); return m[0] + ',' + m[1] + ',' "
                   "+ m[2] + ',' + (m[3] === undefined ? '1' : m[3]); }).join('|')",
                   "qt_icon_colours"),
    ),
    scenario_parts=SCENARIO_PARTS,
    mutations=MUTATIONS,
)
