# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Generate a component's reference gallery page.

Element markup comes from exactly one of two sources (the markup policy in
``harness.component``):

- ``example``: extracted from a documented example page of the pinned npm
  package (``examples/components/*.html``, MIT);
- ``markup``: the component module's OWN minimal markup, written from
  Fomantic's class names and dist CSS. The Fomantic documentation repository
  has no licence, so its HTML is never copied. Own markup is refused if any
  class in it appears in none of the component's ``css`` files.

Either way the same class-set extractor picks the elements, and the page only
adds layout (one cell per specimen) and documented state classes such as
``disabled``.
"""

from __future__ import annotations

import hashlib
import html
import importlib.util
import re
from dataclasses import dataclass
from html.parser import HTMLParser

from harness import paths

# (file the dist CSS loads, file the Qt side loads): the browser's "Lato" (LatoLatin WOFF2) and
# the Qt side's "FQT Latin" (the same font as TrueType, renamed; tools/vendor_lato.py).
FONT_PAIRS = (
    ("dist/themes/default/assets/fonts/LatoLatin-Regular.woff2", "FQTLatin-Regular.ttf"),
    ("dist/themes/default/assets/fonts/LatoLatin-Bold.woff2", "FQTLatin-Bold.ttf"),
    # `<em>` and `<i>` are italic: emoji and flag measure seven no-break spaces of this face.
    ("dist/themes/default/assets/fonts/LatoLatin-Italic.woff2", "FQTLatin-Italic.ttf"),
)
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "source", "track", "wbr"}


class ExtractError(RuntimeError):
    pass


@dataclass(frozen=True)
class Extracted:
    tag: str
    attrs: dict
    inner_html: str
    text: str


class _Extract(HTMLParser):
    """Find the first element whose class SET equals each wanted class list."""

    def __init__(self, wanted: dict[str, str]):
        super().__init__(convert_charrefs=True)
        self.wanted = {k: frozenset(v.split()) for k, v in wanted.items()}
        self.found: dict[str, Extracted] = {}
        self._cur: tuple[str, str, dict] | None = None  # (variant, tag, attrs)
        self._depth = 0
        self._inner: list[str] = []
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if self._cur is not None:
            self._inner.append(self.get_starttag_text())
            if tag == self._cur[1] and tag not in VOID:
                self._depth += 1
            return
        classes = frozenset((dict(attrs).get("class") or "").split())
        for variant, want in self.wanted.items():
            if variant not in self.found and classes == want:
                if tag in VOID:
                    self.found[variant] = Extracted(tag, dict(attrs), "", "")
                    return
                self._cur, self._depth = (variant, tag, dict(attrs)), 0
                self._inner, self._text = [], []
                return

    def handle_startendtag(self, tag, attrs):
        if self._cur is not None:
            self._inner.append(self.get_starttag_text())

    def handle_data(self, data):
        if self._cur is not None:
            self._inner.append(html.escape(data, quote=False))
            self._text.append(data)

    def handle_endtag(self, tag):
        if self._cur is None:
            return
        if tag == self._cur[1]:
            if self._depth == 0:
                variant, t, attrs = self._cur
                self.found[variant] = Extracted(t, attrs, "".join(self._inner).strip(),
                                                " ".join("".join(self._text).split()))
                self._cur = None
                return
            self._depth -= 1
        self._inner.append(f"</{tag}>")


def extract_elements(text: str, wanted: dict[str, str]) -> dict[str, Extracted]:
    """{variant: class list} -> {variant: first element with exactly those classes}."""
    parser = _Extract(wanted)
    parser.feed(text)
    parser.close()
    missing = sorted(set(wanted) - set(parser.found))
    if missing:
        raise ExtractError(f"no element with classes {[wanted[m] for m in missing]}")
    return parser.found


def extract_from_example(example: str, wanted: dict[str, str]) -> dict[str, Extracted]:
    """Extract from a documented example page of the pinned package."""
    try:
        return extract_elements((paths.FOMANTIC / example).read_text(), wanted)
    except ExtractError as e:
        raise ExtractError(f"{example}: {e}") from None


class _Classes(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.classes: set[str] = set()

    def handle_starttag(self, tag, attrs):
        self.classes.update((dict(attrs).get("class") or "").split())

    handle_startendtag = handle_starttag


def unknown_classes(markup: str, css_text: str) -> list[str]:
    """Classes used in ``markup`` that ``css_text`` names in no ``.class`` selector and in
    no ``[class*="... class ..."]`` selector (Fomantic's `very` in `[class*="very basic"]`,
    `top` in `[class*="top attached"]`, have no selector of their own)."""
    parser = _Classes()
    parser.feed(markup)
    parser.close()
    in_attr = {w for v in re.findall(r'\[class\*="([^"]+)"\]', css_text) for w in v.split()}
    return sorted(c for c in parser.classes
                  if c not in in_attr
                  and not re.search(r"\." + re.escape(c) + r"(?![\w-])", css_text))


def dist_css_text(css: tuple[str, ...]) -> str:
    return "\n".join((paths.FOMANTIC / "dist" / "components" / f"{c}.css").read_text()
                     for c in css)


def extract_for(component, css_text: str | None = None) -> dict[str, Extracted]:
    """Extract ``component.wanted`` from its one markup source.

    ``css_text`` defaults to the component's pinned dist CSS; tests pass
    their own.
    """
    if component.markup is not None:
        where = component.markup_source()
        css_text = dist_css_text(component.css) if css_text is None else css_text
        bad = unknown_classes(component.markup, css_text)
        if bad:
            raise ExtractError(f"{where}: classes {bad} appear in none of the component's "
                               f"css files {list(component.css)}; own markup may only use "
                               f"Fomantic's class names")
        try:
            return extract_elements(component.markup, component.wanted)
        except ExtractError as e:
            raise ExtractError(f"{where}: {e}") from None
    if component.example:
        return extract_from_example(component.example, component.wanted)
    raise ExtractError(f"{component.name}: no markup source (set 'example' or 'markup')")


def _vendor_lato():
    """tools/vendor_lato.py loaded by path (it needs fontTools only inside its functions)."""
    spec = importlib.util.spec_from_file_location(
        "vendor_lato", paths.ROOT / "tools" / "vendor_lato.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def verify_fonts() -> list[dict]:
    """The Qt side loads the font the browser loads, converted: Fomantic's WOFF2 must be the
    file the conversion tool pins, and the shipped TrueType the file it produces from it
    (the table-by-table proof is ``python tools/vendor_lato.py --verify``)."""
    pins = _vendor_lato().FACES
    rows = []
    for dist_rel, repo_name in FONT_PAIRS:
        style = repo_name.removeprefix("FQTLatin-").removesuffix(".ttf")
        a = hashlib.sha256((paths.FOMANTIC / dist_rel).read_bytes()).hexdigest()
        b = hashlib.sha256((paths.FONTS / repo_name).read_bytes()).hexdigest()
        rows.append({"browser": dist_rel, "qt": repo_name, "sha256": a, "qt_sha256": b,
                     "equal": (a, b) == pins[style]})
    if not all(r["equal"] for r in rows):
        raise RuntimeError(f"font files differ between sides: {rows}")
    return rows


class ScriptError(RuntimeError):
    pass


# Set by the gallery's init script once ``init_js`` has run; the browser
# driver waits for it (or for READY_ERROR) before touching the page.
READY_FLAG = "__fqtReady"
READY_ERROR = "__fqtInitError"
JQUERY = "jquery/dist/jquery.js"  # relative to reference/node_modules (MIT)

# The transition module completes an animation with a fail-safe timer (duration +
# 100 ms, wall clock). The timer does not stop with the held timeline, so it ended
# animations behind the seek of tier 3 (issues #1, #2, #80). It is turned off in
# the defaults, and in the settings of each call, because modules ask for it
# (dimmer, modal and accordion pass `useFailSafe: true`, and a call's settings
# override the defaults). `animationend` still fires when an animation is finished.
NO_FAIL_SAFE_JS = """(function () {
  const transition = $.fn.transition;
  transition.settings.useFailSafe = false;
  $.fn.transition = Object.assign(function (...args) {
    return transition.apply(this, args.map(a => ($.isPlainObject(a)
      ? Object.assign({}, a, {useFailSafe: false}) : a)));
  }, transition);
})();"""


def script_sources(component) -> list[str]:
    """Page-relative script URLs: jQuery, then each declared Fomantic module.

    Raises ScriptError for a module the pinned package does not ship.
    """
    if not component.scripts:
        return []
    missing = [s for s in component.scripts
               if not (paths.FOMANTIC / "dist" / "components" / f"{s}.js").is_file()]
    if missing:
        raise ScriptError(f"{component.name}: no dist/components/<name>.js in the pinned "
                          f"Fomantic package for scripts {missing}")
    return _srcs(component.scripts)


def _srcs(scripts) -> list[str]:
    return [f"../node_modules/{JQUERY}",
            *(f"../node_modules/fomantic-ui/dist/components/{s}.js" for s in scripts)]


def _script_block(component) -> str:
    if not component.scripts:
        return ""
    tags = "\n".join(f'<script src="{s}"></script>' for s in _srcs(component.scripts))
    if "transition" in component.scripts:
        tags += f"\n<script>\n{NO_FAIL_SAFE_JS}\n</script>"
    # init_js runs synchronously at the end of <body> (the DOM above exists);
    # an exception is recorded rather than lost, so the driver can fail.
    return f"""{tags}
<script>
try {{
{component.init_js}
  window.{READY_FLAG} = true;
}} catch (e) {{
  window.{READY_ERROR} = String(e && e.stack || e);
}}
</script>
"""


def specimen_html(s) -> str:
    """One specimen's root element: id, class, then ``s.attrs``."""
    reserved = sorted(set(s.attrs) & {"id", "class"})
    if reserved:
        raise ValueError(f"{s.id}: attrs may not set {reserved}")
    extra = "".join(f' {k}="{html.escape(v, quote=True)}"' for k, v in s.attrs.items())
    return f'<{s.tag} id="{s.id}" class="{s.classes}"{extra}>{s.inner_html}</{s.tag}>'


def render_page(component, specimens=None) -> str:
    """The gallery HTML for ``component`` (``specimens`` defaults to its own)."""
    dist = "../node_modules/fomantic-ui/dist/components"
    links = "\n".join(f'<link rel="stylesheet" href="{dist}/{c}.css">' for c in component.css)
    cells = []
    for s in (component.specimens() if specimens is None else specimens):
        # a specimen with a cell height of its own (a responsive one, taller at a narrow width)
        own = f' style="height: {s.cell_px}px"' if s.cell_px else ""
        cells.append(f'<div class="cell"{own}>{specimen_html(s)}</div>')
    scripts = (f", scripts: {', '.join(('jquery', *component.scripts))}"
               if component.scripts else "")
    return f"""<!DOCTYPE html>
<!-- Generated by harness/gallery.py from Fomantic-UI {paths.pinned_version()}, markup: {component.markup_source()}{scripts}. Do not edit. -->
<html><head><meta charset="utf-8">
<title>{component.name} gallery</title>
{links}
<style>
  body {{ padding: {component.page_pad_px}px; }}
  .cell {{ height: {component.cell_px}px; }}
</style></head>
<body>
{chr(10).join(cells)}
{_script_block(component)}</body></html>
"""


def write_gallery(component) -> str:
    """Write reference/gallery/<component>.html and return its path."""
    script_sources(component)  # refuse a module the pinned package lacks
    paths.GALLERY_DIR.mkdir(parents=True, exist_ok=True)
    out = paths.GALLERY_DIR / f"{component.name}.html"
    out.write_text(render_page(component))
    return str(out)
