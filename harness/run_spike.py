# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Run tiers 1-4 on the button and write report/index.html.

    python -m harness.run_spike                 # correct implementation
    python -m harness.run_spike --mutate padding

Prints one line per tier and exits non-zero if any tier fails.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import time

from harness import mutations, paths

STATES = ("default", "hover", "focus", "active")
FRACTIONS = [0.0, 0.25, 0.5, 0.75, 1.0]
TRANSITION_SPECIMENS = ("btn-default", "btn-primary", "btn-basic")


def plan_states(specs) -> list[tuple[str, str]]:
    plan = []
    for s in specs:
        if s["disabled"]:
            plan.append((s["id"], "disabled"))
        else:
            plan += [(s["id"], st) for st in STATES]
    return plan


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mutate", choices=sorted(mutations.MUTATIONS))
    args = ap.parse_args(argv)
    applied = mutations.apply(args.mutate)

    from fomantic_qt.button import declared_transitions  # noqa: F401  (after mutation)
    from fomantic_qt.tokens import TOKENS
    from harness import browser_driver, compare, gallery, qt_driver, tier1_tokens, tier4_scenarios

    out = paths.ROOT / "report" / (f"mutation-{args.mutate}" if args.mutate else "")
    img_dir = out / "img"
    img_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    results: dict = {"mutation": args.mutate, "applied": applied,
                     "fomantic": paths.pinned_version()}

    # Tier 1 ------------------------------------------------------------
    t1 = tier1_tokens.run(TOKENS)

    # Reference capture ---------------------------------------------------
    specs = gallery.specimens()
    plan = plan_states(specs)
    results["fonts"] = gallery.verify_fonts()
    with browser_driver.open_gallery() as drv:
        results["browser"] = {"version": drv.version, "fonts_loaded": drv.fonts_loaded()}
        b_states = {(i, st): drv.capture_state(i, st) for i, st in plan}
        b_frames = {i: drv.capture_transition(i, "hover", FRACTIONS) for i in TRANSITION_SPECIMENS}
        results["browser"]["blocked_requests"] = drv.blocked
    qt_driver.app()
    results["qt"] = qt_driver.environment()
    q_states = qt_driver.capture_states(plan)
    # Qt is seeked to the reference's absolute times (fraction x reference
    # duration), never to fractions of its own duration.
    q_frames = {}
    for i in TRANSITION_SPECIMENS:
        ref_ms = max(a["duration"] for f in b_frames[i] for a in f["animations"])
        q_frames[i] = qt_driver.capture_transition(i, "hover", [f * ref_ms for f in FRACTIONS])

    # Tier 2 ------------------------------------------------------------
    t2_cases, t2_ok = [], True
    for key in plan:
        b, q = b_states[key], q_states[key]
        rows = compare.compare_static(b, q)
        ok = all(r["pass"] for r in rows)
        t2_ok &= ok
        stem = f"{key[0]}-{key[1]}"
        b["image"].save(img_dir / f"{stem}-browser.png")
        q["image"].save(img_dir / f"{stem}-qt.png")
        compare.diff_image(b["image"], q["image"]).save(img_dir / f"{stem}-diff.png")
        t2_cases.append({"specimen": key[0], "state": key[1], "pass": ok, "rows": rows,
                         "ssim": compare.ssim(b["image"], q["image"]), "stem": stem})
    t2 = {"tier": 2, "pass": t2_ok, "cases": t2_cases,
          "summary": f"{sum(c['pass'] for c in t2_cases)}/{len(t2_cases)} specimen-states pass"}

    # Tier 3 ------------------------------------------------------------
    t3_decl = compare.compare_declared_timing(b_states[("btn-default", "default")]["style"],
                                              q_frames["btn-default"][0]["declared"])
    t3_frames, frames_ok = [], True
    for sid in TRANSITION_SPECIMENS:
        for bf, qf in zip(b_frames[sid], q_frames[sid]):
            rows = compare.compare_frame(bf, qf)
            ok = all(r["pass"] for r in rows)
            frames_ok &= ok
            stem = f"{sid}-hover-{int(bf['fraction'] * 100):03d}"
            bf["image"].save(img_dir / f"{stem}-browser.png")
            qf["image"].save(img_dir / f"{stem}-qt.png")
            compare.diff_image(bf["image"], qf["image"]).save(img_dir / f"{stem}-diff.png")
            t3_frames.append({"specimen": sid, "fraction": bf["fraction"], "pass": ok,
                              "rows": rows, "stem": stem,
                              "browser_anims": bf["animations"]})
    decl_ok = all(r["pass"] for r in t3_decl)
    t3 = {"tier": 3, "pass": decl_ok and frames_ok, "declared": t3_decl, "frames": t3_frames,
          "declared_pass": decl_ok, "frames_pass": frames_ok,
          "summary": (f"declared timing {'equal' if decl_ok else 'DIFFERS'}; "
                      f"{sum(f['pass'] for f in t3_frames)}/{len(t3_frames)} frames pass")}

    # Tier 4 ------------------------------------------------------------
    t4_runs = [tier4_scenarios.run_file(p, browser_driver.open_gallery)
               for p in sorted((paths.SCENARIOS / "button").glob("*.yaml"))]
    counted = [r for r in t4_runs if not r["exploratory"]]
    t4 = {"tier": 4, "pass": all(r["pass"] for r in counted), "runs": t4_runs,
          "summary": "; ".join(f"{r['file']}: {'pass' if r['pass'] else 'FAIL'}"
                               f"{' (exploratory)' if r['exploratory'] else ''}" for r in t4_runs)}

    tiers = [t1, t2, t3, t4]
    results["tiers"] = tiers
    results["seconds"] = round(time.time() - t0, 1)
    (out / "results.json").write_text(json.dumps(results, indent=1, default=str))
    (out / "index.html").write_text(render(results))
    print(f"mutation: {applied or 'none'}")
    for t in tiers:
        print(f"TIER {t['tier']}: {'PASS' if t['pass'] else 'FAIL'} - {t['summary']}")
    print(f"report: {out / 'index.html'} ({results['seconds']}s)")
    return 0 if all(t["pass"] for t in tiers) else 1


# -- report -----------------------------------------------------------------

def _badge(ok: bool) -> str:
    return f'<span class="{"ok" if ok else "bad"}">{"PASS" if ok else "FAIL"}</span>'


def _table(rows, cols) -> str:
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols + ["result"])
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(r.get(c, '')))}</td>" for c in cols)
        + f"<td>{_badge(r['pass'])}</td></tr>" for r in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def _triptych(stem: str) -> str:
    return ("<div class='trip'>" + "".join(
        f"<figure><img src='img/{stem}-{k}.png'><figcaption>{k}</figcaption></figure>"
        for k in ("browser", "qt", "diff")) + "</div>")


def render(r: dict) -> str:
    t1, t2, t3, t4 = r["tiers"]
    parts = [f"<h1>fomantic-qt harness spike — button</h1>",
             f"<p>Fomantic-UI {html.escape(r['fomantic'])} · Chromium "
             f"{html.escape(r['browser']['version'])} · Qt {html.escape(r['qt']['qt'])} "
             f"({html.escape(r['qt']['platform'])}, {r['qt']['logicalDpi']} dpi) · "
             f"mutation: <b>{html.escape(str(r['applied'] or 'none'))}</b></p>",
             "<ul class='sum'>" + "".join(
                 f"<li>Tier {t['tier']}: {_badge(t['pass'])} {html.escape(t['summary'])}</li>"
                 for t in r["tiers"]) + "</ul>",
             "<h2>Tier 1 — tokens</h2>",
             _table(t1["rows"], ["name", "kind", "less", "reference", "qt"]),
             "<h2>Tier 2 — static appearance</h2>"]
    for c in t2["cases"]:
        parts.append(f"<h3>{html.escape(c['specimen'])} · {html.escape(c['state'])} "
                     f"{_badge(c['pass'])} <small>SSIM {c['ssim']:.3f} (advisory)</small></h3>")
        parts.append(_triptych(c["stem"]))
        parts.append(_table(c["rows"], ["metric", "browser", "qt", "detail"]))
    parts.append("<h2>Tier 3 — transitions</h2><h3>Declared timing</h3>")
    parts.append(_table(t3["declared"], ["metric", "browser", "qt", "detail"]))
    parts.append("<h3>Sampled frames (default → hover)</h3>")
    for f in t3["frames"]:
        parts.append(f"<h4>{html.escape(f['specimen'])} @ {int(f['fraction'] * 100)}% "
                     f"{_badge(f['pass'])}</h4>")
        parts.append(_triptych(f["stem"]))
        parts.append(_table(f["rows"], ["metric", "browser", "qt", "detail"]))
    parts.append("<h2>Tier 4 — behaviour</h2>")
    for run in t4["runs"]:
        parts.append(f"<h3>{html.escape(run['file'])} {_badge(run['pass'])}"
                     f"{' <small>exploratory, not counted</small>' if run['exploratory'] else ''}</h3>")
        parts.append(_table(run["rows"], ["step", "expect", "browser", "qt"]))
    css = """
:root { --bg:#fff; --fg:#1b1c1d; --mut:#666; --ok:#1a7f37; --bad:#c62828; --line:#ddd; }
@media (prefers-color-scheme: dark) { :root { --bg:#16181a; --fg:#e8e8e8; --mut:#aaa;
  --ok:#4cc26a; --bad:#ff6b6b; --line:#333; } }
body { background:var(--bg); color:var(--fg); font:14px/1.45 system-ui, sans-serif;
  margin:0 auto; padding:16px; max-width:1100px; }
table { border-collapse:collapse; margin:6px 0 18px; font-size:12px; display:block; overflow-x:auto; }
td, th { border:1px solid var(--line); padding:3px 6px; text-align:left; vertical-align:top; }
.ok { color:var(--ok); font-weight:700; } .bad { color:var(--bad); font-weight:700; }
.trip { display:flex; gap:12px; flex-wrap:wrap; }
.trip img { image-rendering:pixelated; width:auto; height:72px; border:1px solid var(--line); }
figure { margin:0; } figcaption { color:var(--mut); font-size:11px; }
small { color:var(--mut); font-weight:400; }
"""
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>Button harness report</title><style>{css}</style></head><body>"
            + "\n".join(parts) + "</body></html>")


if __name__ == "__main__":
    sys.exit(main())
