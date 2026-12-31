# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Reference driver: headless Chromium (Playwright) over a component's gallery."""

from __future__ import annotations

import io
from contextlib import contextmanager

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

from harness import gallery

STYLE_PROPS = ["backgroundColor", "color", "boxShadow", "borderTopLeftRadius",
               "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
               "fontSize", "fontWeight", "fontFamily", "opacity", "lineHeight", "minHeight",
               "transitionProperty", "transitionDuration",
               "transitionTimingFunction", "transitionDelay"]
# Every declared part style tier 2 compares (compare.PART_DECLARED), plus
# what tier 3 reads from parts: their transition lists and `left`.
PART_PROPS = ["color", "backgroundColor", "backgroundImage", "borderTopWidth",
              "borderTopColor", "borderTopLeftRadius", "borderTopRightRadius", "boxShadow",
              "opacity", "left",
              "transitionProperty", "transitionDuration", "transitionTimingFunction",
              "transitionDelay"]

# A part is [name, host selector, pseudo-element or null, with rect, extra props]
# (component.Part.target); "" selects the root itself. A part that has a rect:
# a pseudo-element has no getBoundingClientRect, so its box is computed from its
# own computed style, which is only sound when it is absolutely positioned,
# untransformed and its host is its containing block (positioned); anything else
# is an error rather than a guessed rectangle. A part without a rect (the
# ``pseudo=`` spelling) is compared through its measured properties instead.
_MEASURE_JS = """([id, props, parts, partProps]) => {
  const el = document.getElementById(id);
  const cs = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  const style = {};
  for (const p of props) style[p] = cs[p];
  const out = {style, rect: {x: r.x, y: r.y, width: r.width, height: r.height}, parts: {}};
  for (const [name, hostSel, pseudo, withRect, extra] of parts) {
    const pe = hostSel ? el.querySelector(hostSel) : el;
    if (!pe) continue;
    const pcs = getComputedStyle(pe, pseudo);
    let rect = null;
    if (pseudo) {
      if (pcs.content === 'none' || pcs.display === 'none') continue;  // not rendered
      if (withRect) {
        const hcs = getComputedStyle(pe);
        if (pcs.position !== 'absolute' || hcs.position === 'static'
            || pcs.transform !== 'none') {
          throw new Error(`part ${name} (${hostSel}${pseudo}): only an absolutely positioned, `
            + `untransformed pseudo-element of a positioned host can be measured `
            + `(position=${pcs.position}, host=${hcs.position}, transform=${pcs.transform})`);
        }
        const hr = pe.getBoundingClientRect();
        const w = parseFloat(pcs.width), h = parseFloat(pcs.height);
        const extraW = pcs.boxSizing === 'border-box' ? 0 : parseFloat(pcs.paddingLeft)
          + parseFloat(pcs.paddingRight) + parseFloat(pcs.borderLeftWidth)
          + parseFloat(pcs.borderRightWidth);
        const extraH = pcs.boxSizing === 'border-box' ? 0 : parseFloat(pcs.paddingTop)
          + parseFloat(pcs.paddingBottom) + parseFloat(pcs.borderTopWidth)
          + parseFloat(pcs.borderBottomWidth);
        const x = pcs.left !== 'auto'
          ? hr.x + pe.clientLeft + parseFloat(pcs.left)
          : hr.x + pe.clientLeft + pe.clientWidth - parseFloat(pcs.right) - (w + extraW);
        const y = hr.y + pe.clientTop + parseFloat(pcs.top);
        rect = {x, y, width: w + extraW, height: h + extraH};
      }
    } else {
      const pr = pe.getBoundingClientRect();
      rect = {x: pr.x, y: pr.y, width: pr.width, height: pr.height};
    }
    const ps = {};
    for (const p of partProps.concat(extra)) ps[p] = pcs[p];
    out.parts[name] = rect ? {style: ps, rect} : {style: ps};
  }
  return out;
}"""

# An infinite animation cannot be finished: hold it paused at time 0 (the Qt
# driver does the same), so static captures are deterministic.
# A finished animation fires `animationend` / `transitionend` as a task, so the
# handlers of a jQuery module (Fomantic's transition module completes a dropdown
# menu's `show` / `hide` there, adding `visible` or `hidden`) have not run when
# `finish()` returns: two frames are waited for, then the DOM is settled.
_FINISH_JS = """async () => {
  document.getAnimations().forEach(a => {
    if (a.effect && a.effect.getComputedTiming().endTime === Infinity) {
      a.pause(); a.currentTime = 0;
    } else { a.finish(); }
  });
  const raf = window.__fqtFrame || requestAnimationFrame;
  await new Promise(r => raf(() => raf(r)));
}"""

# window.__fqtFrame: the real requestAnimationFrame, kept by pause_time before the
# tier 4 fake clock replaces it (a fake one fires only when page time moves).
_FRAMES_JS = """() => new Promise(r => {
  const raf = window.__fqtFrame || requestAnimationFrame;
  raf(() => raf(r));
})"""
_ONE_FRAME_JS = """() => new Promise(r => (window.__fqtFrame || requestAnimationFrame)(r))"""

# See BrowserDriver.raster_again.
_RASTER_JS = """async () => {
  const raf = window.__fqtFrame || requestAnimationFrame;
  const frames = () => new Promise(r => raf(() => raf(r)));
  const style = document.body.style, zoom = style.zoom;
  style.zoom = '1.0001';
  await frames();
  style.zoom = zoom;
  await frames();
}"""

# Pause the running animations on `el` or inside it (BrowserDriver.enter, hold=True).
# getAnimations() first brings style up to date, so a transition the last change
# started exists, and is paused in the same task, before any frame advances it.
_HOLD_JS = """document.getAnimations().forEach(a => {
  if (a.effect && a.effect.target && el.contains(a.effect.target)
      && a.playState === 'running') a.pause();
});"""

# Move every running Web Animation on by `dt` ms of page time (tier 4's clock:
# the document timeline is held still, BrowserDriver.pause_time).
_ADVANCE_JS = """(dt) => {
  for (const a of document.getAnimations()) {
    if (a.playState === 'running') a.currentTime += dt * a.playbackRate;
  }
}"""

# Every animation on the specimen or inside it (descendants and their
# ::before / ::after, whose effect target is the host element), all seeked to
# the SAME absolute time: `fraction` of the longest duration. Seeking each to
# a fraction of its own duration would put a 100 ms colour fade and a 300 ms
# slide at different moments, unlike Qt, which runs them on one clock.
# Two frames are waited for afterwards: an animation that started a moment ago
# (a dropdown menu sliding out) is still driven by the compositor until the
# paused time reaches it, and a screenshot taken at once shows it a frame in.
_SEEK_JS = """async ([id, fraction]) => {
  const el = document.getElementById(id);
  const anims = document.getAnimations().filter(
    a => a.effect && a.effect.target && el.contains(a.effect.target));
  const longest = Math.max(0, ...anims.map(a => a.effect.getTiming().duration));
  const out = [];
  for (const a of anims) {
    a.pause();
    const t = a.effect.getTiming();
    a.currentTime = fraction * longest + (t.delay || 0);
    const kf = a.effect.getKeyframes();
    out.push({property: a.transitionProperty || null, duration: t.duration,
              delay: t.delay, easing: t.easing, pseudo: a.effect.pseudoElement || null,
              time: a.currentTime,
              keyframeEasing: kf.map(k => k.easing)});
  }
  // A module that animates with jQuery (accordion's slideDown) has no Web
  // Animation to seek: its init_js may define window.__fqtSeek(ms), called with
  // the same absolute time the Web Animations were seeked to.
  if (typeof window.__fqtSeek === 'function') window.__fqtSeek(fraction * longest);
  const frames = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  await frames();
  // The seek can end an animation, and the module then starts new ones (a flyout
  // that has slid in gives its button the focus, with a 100 ms transition). They
  // are held at 0 now and would run in real time after `release`. Each gets the
  // same absolute time, as Qt's side gives it (qt_driver.capture_transition). Not
  // part of the result: the caller compares the animations of the state (#80).
  const seen = new Set(anims);
  for (let round = 0; round < 5; round++) {
    const late = document.getAnimations().filter(
      a => !seen.has(a) && a.effect && a.effect.target && el.contains(a.effect.target));
    if (!late.length) return out;
    for (const a of late) {
      seen.add(a);
      a.pause();
      a.currentTime = fraction * longest + (a.effect.getTiming().delay || 0);
    }
    await frames();
  }
  throw new Error(`${id}: each animation that ends starts a new one`);
}"""


class BrowserDriver:
    """One Chromium page on a component's gallery, with a CDP session."""

    _widths: dict | None = None   # see __init__; the class default is "no specimen has a width"

    def __init__(self, page, cdp, component, scale: int = 1):
        self.page, self.cdp, self.component = page, cdp, component
        self.scale = scale  # the context's deviceScaleFactor: screenshots are scale x CSS px
        self.blocked: list[str] = []
        self._forced: dict[str, list[str]] = {}
        # Specimens that have a viewport width of their own (a responsive variant) are measured
        # after the viewport is resized to it; ``None`` when no specimen does, so every other
        # component keeps its single viewport and its viewport screenshots untouched.
        specs = component.specimens()
        self._widths = ({s.id: component.viewport_for(s) for s in specs}
                        if any(s.viewport_w is not None for s in specs) else None)
        self._size = tuple(component.viewport)

    def fit_viewport(self, element_id: str) -> None:
        """Resize the viewport to the specimen's own width, and let the page lay out again.

        A media query is evaluated against the viewport, so every responsive specimen is
        measured at its own width, whatever the one before it was captured at."""
        if self._widths is None:
            return
        size = self._widths[element_id]
        if size != self._size:
            self.page.set_viewport_size({"width": size[0], "height": size[1]})
            self._size = size
        self.settle_frames()

    # -- setup ------------------------------------------------------------
    def _node_id(self, element_id: str, selector: str | None = None) -> int:
        # Fetch the document once: every DOM.getDocument call re-binds node
        # ids, and a pseudo state forced through an old id can then no longer
        # be cleared (measured: the forced :hover survived a clear).
        if not hasattr(self, "_root"):
            self._root = self.cdp.send("DOM.getDocument", {"depth": 0})["root"]["nodeId"]
            self._ids: dict[tuple, int] = {}
        key = (element_id, selector)
        if key not in self._ids:
            css = f"#{element_id}" + (f" {selector}" if selector else "")
            node = self.cdp.send("DOM.querySelector", {"nodeId": self._root,
                                                       "selector": css})["nodeId"]
            if not node:
                raise RuntimeError(f"no element matches {css!r}")
            self._ids[key] = node
        return self._ids[key]

    def fonts_loaded(self) -> list[str]:
        self.page.evaluate("document.fonts.ready.then(() => true)")
        return self.page.evaluate(
            "[...document.fonts].filter(f => f.status === 'loaded')"
            ".map(f => `${f.family} ${f.weight} ${f.style}`)")

    # -- states -----------------------------------------------------------
    def force(self, element_id: str, pseudo: list[str], selector: str | None = None) -> None:
        """CSS.forcePseudoState on the specimen (or a descendant); [] clears.

        Clearing an element that is gone (a toast that leave_js removed, or one not
        created yet) is not an error: nothing is forced on it any more."""
        key = (element_id, selector)
        if pseudo:
            self.cdp.send("CSS.forcePseudoState", {
                "nodeId": self._node_id(element_id, selector),
                "forcedPseudoClasses": list(pseudo)})
        else:
            try:
                self.cdp.send("CSS.forcePseudoState", {
                    "nodeId": self._node_id(element_id, selector), "forcedPseudoClasses": []})
            except RuntimeError:  # _node_id: no element matches
                self._ids.pop(key, None)
            except Exception as e:  # noqa: BLE001 - a CDP error for a node that was removed
                if "Could not find node" not in str(e):
                    raise
                self._ids.pop(key, None)
        self._forced[key] = list(pseudo)

    def _forget_nodes(self, element_id: str) -> None:
        """The specimen's DOM may have changed (enter_js / leave_js): its cached node ids
        may be stale, and an element created again is a different node."""
        if hasattr(self, "_ids"):
            self._ids = {k: v for k, v in self._ids.items() if k[0] != element_id}

    def enter(self, element_id: str, state: str, hold: bool = False) -> None:
        """Put a specimen in a tier 2/3 state (component.browser_state).

        ``hold`` (tier 3): no animation may run on the wall clock before the seek sets
        its time; ``release`` undoes it. The document timeline is held still (CDP
        ``Animation.setPlaybackRate`` 0) BEFORE ``enter_js`` runs. A hold after it is
        late: an entry can be more than one change in more than one round trip, a
        jQuery module often starts its animation in a ``requestAnimationFrame`` after
        ``enter_js`` returned, and every round trip is time a starved machine can
        stretch:
        - a transition left running between two changes advanced for as long as the
          round trip took, and the next change's transition started from there (state's
          ``on-hover``: with 100 ms between the two calls the 0 % frame of st-toggle was
          the full resting green, not the default grey);
        - a transition left running until the seek could end before it, and the seek
          found nothing to seek (measured at load ~40: the 0 % frames of button-group,
          checkbox and dropdown hover / focus were their end state; calendar's 200 ms
          popup, issue #1);
        - a module's animation that started after ``enter_js`` returned ran until the
          hold arrived, and could end there (flyout ``sliding``, popup-content
          ``visible``, issue #80).
        With the timeline held first, every animation starts where it would if the
        changes had landed in one frame, and is there when the seek sets its time.
        ``enter_js`` therefore must not wait on the timeline, which does not move. An
        entry that must first settle in real time does that in ``settle_js``, which
        runs before the hold (toast's ``close-hover``).
        """
        bs = self.component.browser_state(state)
        if bs.settle_js:
            self.page.locator(f"#{element_id}").evaluate(f"(el) => {{ {bs.settle_js} }}")
            self._forget_nodes(element_id)
        if hold:
            self._hold_timeline()
        if bs.enter_js:
            js = (f"async (el) => {{ await (async () => {{ {bs.enter_js} }})(); {_HOLD_JS} }}"
                  if hold else f"(el) => {{ {bs.enter_js} }}")
            self.page.locator(f"#{element_id}").evaluate(js)
            self._forget_nodes(element_id)
        for selector, pseudo in bs.force:
            self.force(element_id, list(pseudo), selector)

    def _hold_timeline(self) -> None:
        """Hold the document timeline still (CDP ``Animation.setPlaybackRate`` 0)."""
        self.cdp.send("Animation.enable")
        self.cdp.send("Animation.setPlaybackRate", {"playbackRate": 0})

    def release(self) -> None:
        """Let the document timeline run again after ``enter(..., hold=True)``."""
        self.cdp.send("Animation.setPlaybackRate", {"playbackRate": 1})

    def leave(self, element_id: str, state: str) -> None:
        """Undo ``enter``: clear every forced pseudo-class, then run leave_js."""
        bs = self.component.browser_state(state)
        for selector, _ in bs.force:
            self.force(element_id, [], selector)
        if bs.leave_js:
            self.page.locator(f"#{element_id}").evaluate(f"(el) => {{ {bs.leave_js} }}")
            self._forget_nodes(element_id)

    def finish_animations(self) -> None:
        self.page.evaluate(_FINISH_JS)

    def raster_again(self) -> None:
        """Make Chromium paint every layer anew, as on a fresh page.

        For some seconds after a transition moved a layer, Chromium painted a later one with
        another sub-pixel coverage: the edge of a sidebar's pusher at 25 % was (221, 221, 221)
        then, and (215, 215, 215) on a fresh page or after 10 s. So the frame depended on how
        fast the frames before it were captured (#80). A change of the zoom and back ends that."""
        self.page.evaluate(_RASTER_JS)
        self.finish_animations()  # a length that changed with the zoom can start a transition

    def settle_frames(self) -> None:
        """Let two animation frames render."""
        self.page.evaluate(_FRAMES_JS)

    def measure(self, element_id: str) -> dict:
        parts = [[p.name, *p.target()[:2], p.has_rect, list(p.declared) + list(p.measured)]
                 for p in self.component.parts]
        props = STYLE_PROPS + [p for p in self.component.declared_extra if p not in STYLE_PROPS]
        return self.page.evaluate(_MEASURE_JS, [element_id, props, parts, PART_PROPS])

    def screenshot(self, **clip) -> Image.Image:
        """The viewport, or with ``clip=`` (CSS px) that area only, at the deviceScaleFactor.

        A page of responsive specimens is as tall as all their cells together and the viewport
        is not: a clip is then taken with ``full_page`` (Playwright refuses a clip outside the
        viewport otherwise), which captures that area of the page and no more."""
        if clip and self._widths is not None:
            clip = {**clip, "full_page": True}
        return Image.open(io.BytesIO(self.page.screenshot(type="png", **clip))).convert("RGB")

    def stable_screenshot(self, max_tries: int = 20, **clip) -> Image.Image:
        """A screenshot that two frames later is pixel-identical.

        Right after an element's animation ends, Chromium re-rasterises the
        element for a few frames (measured: a popup that had just finished its
        scale-in was painted 1 px shorter for 1 to 3 frames, then settled);
        a screenshot in that window is not the settled state."""
        prev = self.screenshot(**clip)
        for _ in range(max_tries):
            self.settle_frames()
            cur = self.screenshot(**clip)
            if ImageChops.difference(prev, cur).getbbox() is None:
                return cur
            prev = cur
        raise RuntimeError(f"the page was still changing after {max_tries} frames; "
                           f"a static state must settle")

    def capture_area(self, rect: dict) -> dict:
        """The CSS area a capture covers: the root's rect (its x, y truncated, its size
        rounded) plus the component's capture_outset on every side."""
        o = self.component.capture_outset
        return {"x": int(rect["x"]) - o, "y": int(rect["y"]) - o,
                "width": round(rect["width"]) + 2 * o, "height": round(rect["height"]) + 2 * o}

    def crop(self, img: Image.Image, rect: dict) -> Image.Image:
        """``capture_area`` cut from a 1x viewport screenshot."""
        a = self.capture_area(rect)
        return img.crop((a["x"], a["y"], a["x"] + a["width"], a["y"] + a["height"]))

    def _settled_image(self, rect: dict) -> Image.Image:
        """The settled capture of ``capture_area``: cut from the viewport at 1x; at a
        deviceScaleFactor above 1, screenshotted as a clip of that area (the same CSS area
        at ``scale`` x the pixels, without encoding a viewport ``scale``^2 times larger)."""
        if getattr(self, "scale", 1) == 1 and self._widths is None:
            return self.crop(self.stable_screenshot(), rect)
        return self.stable_screenshot(clip=self.capture_area(rect))

    def capture_state(self, element_id: str, state: str) -> dict:
        """Put one specimen in a static state and return metrics + image."""
        self.fit_viewport(element_id)
        self.enter(element_id, state)
        self.finish_animations()
        # Run the end events (a module's completion: classes, autofocus) before
        # the styles are read, and finish what they started (the autofocused
        # button's 100 ms colour transition); the screenshot below then waits
        # for the pixels alone.
        self.settle_frames()
        self.finish_animations()
        m = self.measure(element_id)
        m["image"] = self._settled_image(m["rect"])
        self.leave(element_id, state)
        self.finish_animations()
        return m

    def capture_transition(self, element_id: str, to_state: str,
                           fractions: list[float]) -> list[dict]:
        """Seek the default -> to_state transition to each fraction."""
        frames = []
        self.fit_viewport(element_id)
        for f in fractions:
            self.leave(element_id, to_state)
            self.finish_animations()
            self.raster_again()
            try:
                self.enter(element_id, to_state, hold=True)  # see enter: no wall clock
                # Frames render before AND after the seek (measured, 20-30 trials per
                # variant): an opacity or transform animation paused at 0 in the task
                # that started it was screenshotted one frame in (opacity ~0.07, not
                # 0) in about 1 capture in 7 unless it had rendered first; but with
                # frames before the seek only, a main-thread animation (a label's
                # background) was screenshotted at its pre-seek frame.
                self.settle_frames()
                anims = self.page.evaluate(_SEEK_JS, [element_id, f])
            finally:
                self.release()  # the seek paused every animation it samples
            self.settle_frames()
            m = self.measure(element_id)
            m["image"] = self.crop(self.screenshot(), m["rect"])
            m["fraction"], m["animations"] = f, anims
            frames.append(m)
        self.leave(element_id, to_state)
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

    def act(self, element_id: str, js: str) -> None:
        """Run a component action's JavaScript over the element (``el``)."""
        self.page.locator(f"#{element_id}").evaluate(f"(el) => {{ {js} }}")

    DRAG_STEPS = 4  # the same number of intermediate pointer moves on both sides

    def drag(self, element_id: str, selector: str | None, dx: float, dy: float) -> None:
        """Press on the element (or part), move (dx, dy) px in DRAG_STEPS moves, release."""
        x, y = self.point(element_id, selector)
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x + dx, y + dy, steps=self.DRAG_STEPS)
        self.page.mouse.up()

    def wait_animation(self) -> None:
        """Finish every running animation and let its end events run."""
        rounds = self.page.evaluate(_SETTLE_JS)
        if rounds < 0:
            raise RuntimeError("animations still running after 20 settle rounds "
                               "(an infinite animation cannot be waited for)")

    # Tier 4 runs the page on a clock only the steps move, so a `wait: N` is
    # exactly N ms of page time however long the round trips around it take. On
    # the real clock they ate the scenario's slack: at load ~20 a 300 ms fade read
    # `hidden` at the checkpoint written 190 ms after it started
    # (transition/fade-toggle.yaml), and three transition scenarios failed.
    # Two clocks are stopped: timers, Date and requestAnimationFrame (Playwright's
    # clock, which the jQuery modules and their failsafe timeouts run on) and the
    # document timeline (CDP Animation.setPlaybackRate 0: CSS animations and
    # transitions). Chromium's virtual time (Emulation.setVirtualTimePolicy) was
    # tried first and rejected: on a paused virtual clock requestAnimationFrame
    # stopped firing (show-hide.yaml hung in its first step), so the end events
    # that complete a transition never ran.
    def pause_time(self) -> None:
        """Stop the page's clocks; from here only ``advance_time`` moves them."""
        if getattr(self, "_paused", False):
            return
        # The harness's own frame waits (_FRAMES_JS, _SETTLE_JS) need the real
        # requestAnimationFrame: keep it before the fake one replaces it.
        self.page.evaluate("() => { window.__fqtFrame = window.requestAnimationFrame.bind(window); }")
        now = self.page.evaluate("() => Date.now()")
        self.page.clock.install(time=now)
        # The installed clock follows real time until paused, and pause_at cannot go
        # back: at load ~40 pause_at(now) failed ("Cannot fast-forward to the
        # past"). Pause a minute ahead instead; nothing has a fake timer yet (no
        # step has run), so the jump fires nothing.
        self.page.clock.pause_at(now + 60_000)
        self.cdp.send("Animation.enable")
        self.cdp.send("Animation.setPlaybackRate", {"playbackRate": 0})
        self._paused = True

    # Page time moves in increments of TICK_MS: timers due in the increment run,
    # every running Web Animation moves on by it, then one real frame renders
    # (animations that ended queue animationend / transitionend there, as tasks
    # that run before the next frame; one more frame after the last increment
    # runs them before anything is observed). A timer that starts an animation
    # mid-increment starts it at the increment's end: a checkpoint is at most
    # TICK_MS off the continuous clock, far inside any scenario's slack.
    TICK_MS = 10

    def advance_time(self, ms: float) -> None:
        """Run the page for ``ms`` of its own time, then stop its clocks again."""
        self.pause_time()
        left = round(ms)
        while left > 0:
            dt = min(self.TICK_MS, left)
            self.page.clock.run_for(dt)
            self.page.evaluate(_ADVANCE_JS, dt)
            self.page.evaluate(_ONE_FRAME_JS)
            left -= dt
        self.page.evaluate(_ONE_FRAME_JS)

    def step_time(self) -> None:
        """After an input step: run what the page deferred with setTimeout(0), as a
        real-clock round trip would have, without moving page time."""
        self.pause_time()
        self.page.clock.run_for(0)
        self.settle_frames()

    def wait(self, ms: float) -> None:
        """Let ``ms`` of page time pass (setTimeout delays, running animations)."""
        self.advance_time(ms)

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
  const raf = window.__fqtFrame || requestAnimationFrame;
  const frame = () => new Promise(r => raf(() => raf(r)));
  for (let i = 0; i < 20; i++) {
    if (window.jQuery) window.jQuery(':animated').finish();
    const anims = document.getAnimations().filter(a => a.playState !== 'finished');
    if (!anims.length) return i;
    for (const a of anims) { try { a.finish(); } catch (e) { /* infinite */ } }
    await frame();  // let animationend / transitionend handlers run
  }
  return -1;
}"""


def _wait_for_init(page, component) -> None:
    """Block until the gallery's init script ran; raise if it threw."""
    ready, err = f"window.{gallery.READY_FLAG}", f"window.{gallery.READY_ERROR}"
    page.wait_for_function(f"() => {ready} === true || {err} !== undefined", timeout=10_000)
    error = page.evaluate(f"() => {err} || null")
    if error is not None:
        raise RuntimeError(f"{component.name}: gallery init_js failed: {error}")


# Tier 3 pauses animations and seeks them. An animation that the compositor
# thread drives keeps a start time of its own: a CSS animation started moments
# before it is paused at 0 (a dropdown menu beginning to slide out) was painted
# at about 0.92 of its scale, and only after earlier seeks (measured: the same
# seek to 0 gave 272 px, then 263 px, on the same page). Running animations on
# the main thread makes a paused time exactly the painted time.
# Partial raster paints only the damaged part of a tile again. A pixel beside the knob of the
# toggle then had the colour that an earlier state gave it, by chance: (248, 251, 254) or
# (255, 255, 255) where a whole raster gives (254, 254, 254), 48 of 48 browsers (#80).
CHROMIUM_ARGS = ["--disable-threaded-animation", "--disable-partial-raster"]


@contextmanager
def open_gallery(component, scale: int = 1):
    """Yield a BrowserDriver on a freshly generated gallery page; ``scale`` is the
    deviceScaleFactor (layout in CSS px is unchanged, the raster is ``scale`` x finer)."""
    path = gallery.write_gallery(component)
    w, h = component.viewport
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        ctx = browser.new_context(viewport={"width": w, "height": h},
                                  device_scale_factor=scale)
        page = ctx.new_page()
        drv = BrowserDriver(page, None, component, scale)

        def _route(route):
            if route.request.url.startswith("file://"):
                route.continue_()
            else:  # no network: fonts and CSS must come from the repo
                drv.blocked.append(route.request.url)
                route.abort()

        page.route("**/*", _route)
        page.goto(f"file://{path}")
        if component.scripts:
            _wait_for_init(page, component)
        cdp = ctx.new_cdp_session(page)
        cdp.send("DOM.enable")
        cdp.send("CSS.enable")
        drv.cdp = cdp
        drv.version = browser.version
        try:
            yield drv
        finally:
            browser.close()
