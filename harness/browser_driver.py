# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Reference driver: headless Chromium (Playwright) over a component's gallery."""

from __future__ import annotations

import io
from contextlib import contextmanager

from PIL import Image
from playwright.sync_api import sync_playwright

from harness import gallery

STYLE_PROPS = ["backgroundColor", "color", "boxShadow", "borderTopLeftRadius",
               "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
               "fontSize", "fontWeight", "fontFamily", "opacity", "lineHeight",
               "transitionProperty", "transitionDuration",
               "transitionTimingFunction", "transitionDelay"]
PART_PROPS = ["color", "backgroundColor"]
TRANSITION_PROPS = ["transitionProperty", "transitionDuration", "transitionTimingFunction",
                    "transitionDelay"]

# A part's selector is relative to the root; "" is the root itself. A pseudo
# part reads getComputedStyle(element, pseudo) and has no rect.
_MEASURE_JS = """([id, props, parts, partProps]) => {
  const el = document.getElementById(id);
  const cs = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  const style = {};
  for (const p of props) style[p] = cs[p];
  const out = {style, rect: {x: r.x, y: r.y, width: r.width, height: r.height}, parts: {}};
  for (const [name, sel, pseudo, extra] of parts) {
    const pe = sel ? el.querySelector(sel) : el;
    if (!pe) continue;
    const pcs = getComputedStyle(pe, pseudo);
    if (pseudo && pcs.content === 'none') continue;  // the pseudo-element does not exist
    const ps = {};
    for (const p of partProps.concat(extra)) ps[p] = pcs[p];
    out.parts[name] = {style: ps};
    if (!pseudo) {
      const pr = pe.getBoundingClientRect();
      out.parts[name].rect = {x: pr.x, y: pr.y, width: pr.width, height: pr.height};
    }
  }
  return out;
}"""

# An infinite animation cannot be finished: hold it paused at time 0 (the Qt
# driver does the same), so static captures are deterministic.
_FINISH_JS = """() => document.getAnimations().forEach(a => {
  if (a.effect && a.effect.getComputedTiming().endTime === Infinity) {
    a.pause(); a.currentTime = 0;
  } else { a.finish(); }
})"""

_SEEK_JS = """([id, fraction]) => {
  const el = document.getElementById(id);
  const anims = document.getAnimations().filter(a => a.effect && a.effect.target
                                                     && el.contains(a.effect.target));
  // One absolute time for every animation: fraction x the longest duration
  // (the Qt driver seeks to the same absolute times).
  const span = Math.max(0, ...anims.map(a => a.effect.getTiming().duration));
  const out = [];
  for (const a of anims) {
    a.pause();
    const t = a.effect.getTiming();
    a.currentTime = fraction * span + (t.delay || 0);
    const kf = a.effect.getKeyframes();
    out.push({property: a.transitionProperty || null, duration: t.duration,
              delay: t.delay, easing: t.easing, time: a.currentTime,
              keyframeEasing: kf.map(k => k.easing)});
  }
  return out;
}"""


class BrowserDriver:
    """One Chromium page on a component's gallery, with a CDP session."""

    def __init__(self, page, cdp, component):
        self.page, self.cdp, self.component = page, cdp, component
        self.blocked: list[str] = []
        self._forced: dict[str, list[str]] = {}

    # -- setup ------------------------------------------------------------
    def _node_id(self, element_id: str, selector: str | None = None) -> int:
        # Fetch the document once: every DOM.getDocument call re-binds node
        # ids, and a pseudo state forced through an old id can then no longer
        # be cleared (measured: the forced :hover survived a clear).
        if not hasattr(self, "_root"):
            self._root = self.cdp.send("DOM.getDocument", {"depth": 0})["root"]["nodeId"]
            self._ids: dict[str, int] = {}
        css = f"#{element_id}" + (f" {selector}" if selector else "")
        if css not in self._ids:
            node = self.cdp.send("DOM.querySelector", {
                "nodeId": self._root, "selector": css})["nodeId"]
            if not node:
                raise RuntimeError(f"no element matches {css!r}")
            self._ids[css] = node
        return self._ids[css]

    def fonts_loaded(self) -> list[str]:
        self.page.evaluate("document.fonts.ready.then(() => true)")
        return self.page.evaluate(
            "[...document.fonts].filter(f => f.status === 'loaded')"
            ".map(f => `${f.family} ${f.weight} ${f.style}`)")

    # -- states -----------------------------------------------------------
    def force(self, element_id: str, pseudo: list[str], selector: str | None = None) -> None:
        """CSS.forcePseudoState on the root or on its descendant ``selector``; [] clears."""
        self.cdp.send("CSS.forcePseudoState", {
            "nodeId": self._node_id(element_id, selector), "forcedPseudoClasses": pseudo})
        self._forced[element_id] = pseudo

    def finish_animations(self) -> None:
        self.page.evaluate(_FINISH_JS)

    def measure(self, element_id: str) -> dict:
        parts = [[p.name, p.selector, p.pseudo, list(p.declared) + list(p.measured)]
                 for p in self.component.parts]
        props = STYLE_PROPS + [p for p in self.component.declared_extra if p not in STYLE_PROPS]
        return self.page.evaluate(_MEASURE_JS, [element_id, props, parts, PART_PROPS])

    def transition_style(self, element_id: str, selector: str | None = None) -> dict:
        """Computed transition-* of the root, or of its descendant ``selector``."""
        return self.page.evaluate("""([id, sel, props]) => {
          const root = document.getElementById(id);
          const el = sel ? root.querySelector(sel) : root;
          const cs = getComputedStyle(el), out = {};
          for (const p of props) out[p] = cs[p];
          return out;
        }""", [element_id, selector, TRANSITION_PROPS])

    def screenshot(self) -> Image.Image:
        return Image.open(io.BytesIO(self.page.screenshot(type="png"))).convert("RGB")

    def crop(self, img: Image.Image, rect: dict) -> Image.Image:
        """The root's rect plus the component's capture_outset on every side."""
        o = self.component.capture_outset
        x, y = int(rect["x"]) - o, int(rect["y"]) - o
        w, h = round(rect["width"]) + 2 * o, round(rect["height"]) + 2 * o
        return img.crop((x, y, x + w, y + h))

    def _state_selector(self, state: str) -> str | None:
        return self.component.state_selector.get(state)

    def capture_state(self, element_id: str, state: str) -> dict:
        """Put one specimen in a static state and return metrics + image."""
        sel = self._state_selector(state)
        self.force(element_id, self.component.pseudo_for(state), sel)
        self.finish_animations()
        m = self.measure(element_id)
        m["image"] = self.crop(self.screenshot(), m["rect"])
        self.force(element_id, [], sel)
        self.finish_animations()
        return m

    def capture_transition(self, element_id: str, to_state: str,
                           fractions: list[float]) -> list[dict]:
        """Seek the default -> to_state transition to each fraction."""
        frames = []
        sel = self._state_selector(to_state)
        for f in fractions:
            self.force(element_id, [], sel)
            self.finish_animations()
            self.force(element_id, self.component.pseudo_for(to_state), sel)
            anims = self.page.evaluate(_SEEK_JS, [element_id, f])
            m = self.measure(element_id)
            m["image"] = self.crop(self.screenshot(), m["rect"])
            m["fraction"], m["animations"] = f, anims
            frames.append(m)
        self.force(element_id, [], sel)
        self.finish_animations()
        return frames

    # -- behaviour (Tier 4) ----------------------------------------------
    def install_click_counters(self, ids: list[str]) -> None:
        self.page.evaluate("""(ids) => {
          window.__fqtClicks = {};
          for (const id of ids) {
            window.__fqtClicks[id] = 0;
            document.getElementById(id).addEventListener('click',
              () => { window.__fqtClicks[id] += 1; });
          }
        }""", ids)

    def press(self, key: str) -> None:
        """A Playwright key name (tier4_scenarios.KEYS values)."""
        self.page.keyboard.press(key)

    def type(self, text: str) -> None:
        self.page.keyboard.type(text)

    def point(self, element_id: str, selector: str | None = None) -> tuple[float, float]:
        """Centre of the element, or of its first descendant matching ``selector``."""
        r = self.page.evaluate(_POINT_JS, [element_id, selector])
        if r is None:
            raise RuntimeError(f"#{element_id} has no part matching {selector!r}")
        return r["x"] + r["width"] / 2, r["y"] + r["height"] / 2

    def click(self, element_id: str, selector: str | None = None) -> None:
        # Raw mouse at the element centre: page.click() would refuse an
        # element with pointer-events:none, which is exactly the state we test.
        self.page.mouse.click(*self.point(element_id, selector))

    def hover(self, element_id: str, selector: str | None = None) -> None:
        self.page.mouse.move(*self.point(element_id, selector))

    def wait_animation(self) -> None:
        """Finish every running animation and let its end events run."""
        rounds = self.page.evaluate(_SETTLE_JS)
        if rounds < 0:
            raise RuntimeError("animations still running after 20 settle rounds "
                               "(an infinite animation cannot be waited for)")

    def focused_root(self, ids: list[str]) -> str | None:
        """The id among ``ids`` whose element contains the focused element."""
        return self.page.evaluate(_CONTAINING_JS, [ids, "focus"])

    def hovered_root(self, ids: list[str]) -> str | None:
        """The id among ``ids`` whose element contains the deepest hovered element."""
        return self.page.evaluate(_CONTAINING_JS, [ids, "hover"])

    def clicks(self) -> dict[str, int]:
        return self.page.evaluate("() => window.__fqtClicks")

    def read(self, element_id: str, js: str):
        """Evaluate an observable's JS expression with ``el`` = the element."""
        return self.page.locator(f"#{element_id}").evaluate(f"(el) => ({js})")


_POINT_JS = """([id, sel]) => {
  const root = document.getElementById(id);
  const el = sel ? root.querySelector(sel) : root;
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {x: r.x, y: r.y, width: r.width, height: r.height};
}"""

_CONTAINING_JS = """([ids, what]) => {
  let el;
  if (what === 'focus') {
    el = document.activeElement;
    if (el === document.body) el = null;
  } else {
    const hs = document.querySelectorAll(':hover');
    el = hs.length ? hs[hs.length - 1] : null;
  }
  if (!el) return null;
  for (const id of ids) {
    const root = document.getElementById(id);
    if (root && root.contains(el)) return id;
  }
  return null;
}"""

_SETTLE_JS = """async () => {
  const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  for (let i = 0; i < 20; i++) {
    if (window.jQuery) window.jQuery(':animated').finish();
    const anims = document.getAnimations().filter(a => a.playState !== 'finished');
    if (!anims.length) return i;
    for (const a of anims) { try { a.finish(); } catch (e) { /* infinite */ } }
    await frame();  // let animationend / transitionend handlers run
  }
  return -1;
}"""


@contextmanager
def open_gallery(component):
    """Yield a BrowserDriver on a freshly generated gallery page."""
    path = gallery.write_gallery(component)
    w, h = component.viewport
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
        page = ctx.new_page()
        drv = BrowserDriver(page, None, component)

        def _route(route):
            if route.request.url.startswith("file://"):
                route.continue_()
            else:  # no network: fonts and CSS must come from the repo
                drv.blocked.append(route.request.url)
                route.abort()

        page.route("**/*", _route)
        page.goto(f"file://{path}")
        cdp = ctx.new_cdp_session(page)
        cdp.send("DOM.enable")
        cdp.send("CSS.enable")
        drv.cdp = cdp
        drv.version = browser.version
        try:
            yield drv
        finally:
            browser.close()
