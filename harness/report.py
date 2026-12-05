# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""HTML report: one page per component, plus an index for --all."""

from __future__ import annotations

import html

CSS = """
:root { --bg:#fff; --fg:#1b1c1d; --mut:#666; --ok:#1a7f37; --bad:#c62828; --line:#ddd; }
@media (prefers-color-scheme: dark) { :root { --bg:#16181a; --fg:#e8e8e8; --mut:#aaa;
  --ok:#4cc26a; --bad:#ff6b6b; --line:#333; } }
body { background:var(--bg); color:var(--fg); font:14px/1.45 system-ui, sans-serif;
  margin:0 auto; padding:16px; max-width:1100px; }
table { border-collapse:collapse; margin:6px 0 18px; font-size:12px; display:block; overflow-x:auto; }
td, th { border:1px solid var(--line); padding:3px 6px; text-align:left; vertical-align:top; }
.ok { color:var(--ok); font-weight:700; } .bad { color:var(--bad); font-weight:700; }
.na { color:var(--mut); font-weight:700; }
.trip { display:flex; gap:12px; flex-wrap:wrap; }
.trip img { image-rendering:pixelated; width:auto; height:72px; border:1px solid var(--line); }
figure { margin:0; } figcaption { color:var(--mut); font-size:11px; }
small { color:var(--mut); font-weight:400; }
"""


def _e(x) -> str:
    return html.escape(str(x))


def badge(status) -> str:
    if status is True or status == "PASS":
        return '<span class="ok">PASS</span>'
    if status == "n/a":
        return '<span class="na">n/a</span>'
    return '<span class="bad">FAIL</span>'


def _row_badge(r) -> str:
    if r.get("na"):
        return '<span class="na">n/a</span>'
    return badge(r["pass"])


def table(rows, cols) -> str:
    head = "".join(f"<th>{_e(c)}</th>" for c in cols + ["result"])
    body = "".join(
        "<tr>" + "".join(f"<td>{_e(r.get(c, ''))}</td>" for c in cols)
        + f"<td>{_row_badge(r)}</td></tr>" for r in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def triptych(stem: str) -> str:
    return ("<div class='trip'>" + "".join(
        f"<figure><img src='img/{stem}-{k}.png'><figcaption>{k}</figcaption></figure>"
        for k in ("browser", "qt", "diff")) + "</div>")


def page(title: str, parts: list[str]) -> str:
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{_e(title)}</title><style>{CSS}</style></head><body>"
            + "\n".join(parts) + "</body></html>")


def render_component(r: dict) -> str:
    t = r["tiers"]
    env = r.get("env", {})
    parts = [f"<h1>fomantic-qt harness — {_e(r['component'])}</h1>",
             f"<p>Fomantic-UI {_e(r['fomantic'])} · Chromium {_e(env.get('chromium', '-'))}"
             f" · Qt {_e(env.get('qt', '-'))} · coverage: {_e(r['coverage_status'])}"
             f" · mutation: <b>{_e(r.get('applied') or 'none')}</b></p>",
             "<ul class='sum'>" + "".join(
                 f"<li>Tier {n}: {badge(t[n]['status'])} {_e(t[n]['summary'])}</li>"
                 for n in (1, 2, 3, 4)) + "</ul>"]
    if t[1].get("rows"):
        parts += ["<h2>Tier 1 — tokens</h2>",
                  table(t[1]["rows"], ["name", "kind", "less", "reference", "qt"])]
    if t[2].get("cases"):
        parts.append("<h2>Tier 2 — static appearance</h2>")
        for c in t[2]["cases"]:
            parts.append(f"<h3>{_e(c['specimen'])} · {_e(c['state'])} {badge(c['pass'])} "
                         f"<small>SSIM {c['ssim']:.3f} (advisory, icons masked)</small></h3>")
            parts.append(triptych(c["stem"]))
            parts.append(table(c["rows"], ["metric", "browser", "qt", "detail"]))
    if t[3].get("declared") is not None:
        parts.append("<h2>Tier 3 — transitions</h2><h3>Declared timing</h3>")
        parts.append(table(t[3]["declared"], ["metric", "browser", "qt", "detail"]))
        parts.append("<h3>Sampled frames at the reference's absolute times</h3>")
        for f in t[3]["frames"]:
            parts.append(f"<h4>{_e(f['specimen'])} → {_e(f['to_state'])} @ "
                         f"{int(f['fraction'] * 100)}% {badge(f['pass'])}</h4>")
            parts.append(triptych(f["stem"]))
            parts.append(table(f["rows"], ["metric", "browser", "qt", "detail"]))
    if t[4].get("runs"):
        parts.append("<h2>Tier 4 — behaviour</h2>")
        for run in t[4]["runs"]:
            parts.append(f"<h3>{_e(run['file'])} {badge(run['pass'])}"
                         f"{' <small>exploratory, not counted</small>' if run['exploratory'] else ''}"
                         "</h3>")
            parts.append(table(run["rows"], ["step", "expect", "browser", "qt", "skipped",
                                             "deviation"]))
    for n in (1, 2, 3, 4):
        if t[n].get("error"):
            parts.append(f"<h2>Tier {n} error</h2><pre>{_e(t[n]['error'])}</pre>")
    return page(f"{r['component']} harness report", parts)


def render_index(results: list[dict], summary_lines: list[str]) -> str:
    rows = "".join(
        f"<tr><td><a href='{_e(r['component'])}/index.html'>{_e(r['component'])}</a></td>"
        + "".join(f"<td>{badge(r['tiers'][n]['status'])}</td>" for n in (1, 2, 3, 4))
        + "</tr>" for r in results)
    parts = ["<h1>fomantic-qt harness</h1>",
             "<table><tr><th>component</th><th>tier 1</th><th>tier 2</th><th>tier 3</th>"
             f"<th>tier 4</th></tr>{rows}</table>",
             "<pre>" + _e("\n".join(summary_lines)) + "</pre>"]
    return page("fomantic-qt harness", parts)
