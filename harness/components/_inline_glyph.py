# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""What the emoji and flag harness modules share (not a component: the registry skips modules
whose name starts with an underscore).

Both are an inline `em[data-emoji]` / `i.flag` whose picture is the `background-image` of its
`::before`. The reference loads nothing (the harness blocks every non-file request), so the
Twemoji picture is never painted; the whole element box is one `icon` part, masked out of the
diff image, and the glyph shape is reported `n/a: different emoji set`. What IS compared is
everything around the picture: the element's box (seven no-break spaces wide, the font's
content area tall), `vertical-align`, opacity, colour, the `::before` box (its used width and
height and its `transform`), and which picture is selected: the Qt side reports the
`background-image` Fomantic's CSS names for the emoji or flag it was built with (the Twemoji
file of the same code point), so a mapping that picks another one fails tier 2.
"""

from __future__ import annotations

from harness.component import Component, Part, Specimen

# `@emojiPath` / `@flagPath` of the pinned Fomantic variables (the file stems are appended).
TWEMOJI_PATH = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest/assets/svg/"

SHAPE_NA = ("Twemoji", "Noto", "different emoji set")


def glyph_parts() -> tuple[Part, ...]:
    return (Part("glyph", "", kind="icon", shape_na=SHAPE_NA),
            Part("image", "", pseudo="::before", declared=("transform",),
                 measured=("width", "height")))


class InlineGlyphComponent(Component):
    """A component whose widget is a ``fomantic_qt._inline_glyph.GlyphBox``.

    A subclass sets ``SPECIMENS`` (id -> (variant, attrs, build kwargs, states)) and gives
    ``build(specimen, parent)`` and ``image_url(widget)``.
    """

    SPECIMENS: dict[str, tuple[str, dict, dict, tuple[str, ...]]] = {}

    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = []
        for sid, (variant, attrs, kwargs, states) in self.SPECIMENS.items():
            el = found[variant]
            out.append(Specimen(id=sid, variant=variant, tag=el.tag, classes=self.wanted[variant],
                                inner_html=el.inner_html, text=el.text, states=states,
                                disabled=bool(kwargs.get("disabled")), attrs=dict(attrs)))
        return out

    def probe_points(self, img, style):
        """The two corners of the capture's outset ring: the page behind the element. The
        element's own box is masked (the picture differs by decision)."""
        w, h = img.size
        return {"top-left": (0, 0), "bottom-right": (w - 1, h - 1)}

    # -- Qt adapter -------------------------------------------------------
    def build(self, specimen, parent):
        raise NotImplementedError

    def image_url(self, widget) -> str:
        raise NotImplementedError

    def qt_build(self, specimen, parent):
        w = self.build(specimen, parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass   # the only states are default and disabled, fixed at construction

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        s = widget.style_now()
        box = widget.box_dict()
        image = plain_part({"color": css_colour(s.box.color),
                            "backgroundImage": self.image_url(widget),
                            "width": fmt_px(s.glyph_width), "height": fmt_px(s.glyph_height),
                            "transform": widget.transform_css()})
        return {"style": {**s.box.css(), "verticalAlign": s.vertical_align},
                "parts": {"glyph": {"rect": box, "style": s.box.part_css()},
                          "image": {"style": image}},
                "box": box}

    def qt_animations(self, widget):
        return widget.animations()

    def qt_frame_parts(self, widget):
        return {"image": {"transform": widget.transform_css()}} if widget.loading else {}
