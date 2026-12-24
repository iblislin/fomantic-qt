# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Run the acceptance tiers per component.

    python -m harness.run --all                  # every registered component
    python -m harness.run --component button     # one component
    python -m harness.run --mutations            # every registered mutation
    python -m harness.run --component button --mutate padding   # one mutation

Per component it prints one line
``<name>  TIER 1: PASS|FAIL|n/a  TIER 2: …  TIER 3: …  TIER 4: …``; a tier
prints n/a only when coverage.yaml records a reason for it. Reports go to
``report/<component>/index.html`` (``report/index.html`` links them).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness import coverage as _coverage
from harness import paths

TIERS = (1, 2, 3, 4)
FRACTIONS = [0.0, 0.25, 0.5, 0.75, 1.0]


# -- pure logic (unit-tested in tests/test_run.py) ---------------------------

def decide_tier(tier: int, row, declared: bool) -> tuple[str, str | None]:
    """('run', None) | ('n/a', reason) | ('fail', why)."""
    reason = row.tier_na(tier)
    if reason is not None:
        if declared:
            return "fail", (f"coverage.yaml marks tier {tier} n/a ({reason}) but the "
                            f"component declares checks for it")
        return "n/a", reason
    if not declared:
        return "fail", (f"the component declares nothing for tier {tier} and coverage.yaml "
                        f"records no 'n/a: <reason>' for it")
    return "run", None


def format_line(name: str, statuses: dict[int, str]) -> str:
    cells = []
    for t in TIERS:
        s = statuses[t]
        cells.append(f"TIER {t}: {'FAIL' if s == 'ERROR' else s}")
    return f"{name}  " + "  ".join(cells)


def component_passes(statuses: dict[int, str]) -> bool:
    return all(statuses[t] in ("PASS", "n/a") for t in TIERS)


def caught(tier: int, statuses: dict[int, str] | None) -> bool:
    """A mutation is caught iff its target tier FAILS (an error is not a catch)."""
    return statuses is not None and statuses.get(tier) == "FAIL"


def own_error(status: str | None, log: str) -> str | None:
    """The error that a mutation stopped with, else None. Its fault is then not in the component, so it
    tests nothing, also when the tier fails: an error in a ``paintEvent`` of Qt is only printed, and
    the picture is wrong. ``log`` is the output of the run (``cmd_components`` prints the error of the
    tier in it). An error that Qt printed counts when it comes from the function of a mutation."""
    blocks = log.split("Traceback (most recent call last)")[1:]
    if status in ("PASS", "FAIL"):
        blocks = [b for b in blocks if "harness/components/" in b or ".<locals>." in b]
        if not blocks:
            return None
    lines = [line.strip() for b in blocks for line in b.splitlines()
             if re.match(r"[\w.]*(Error|Exception)\b", line)]
    return lines[-1] if lines else f"no result ({status or 'the process ended'})"


def mutation_line(component: str, name: str, tier: int, was_caught: bool,
                  status: str | None, error: str | None = None) -> str:
    if error is not None:
        return (f"BROKEN    {component}/{name} (tier {tier}): the mutation stopped with an error of its "
                f"own, so it tests nothing: {error}")
    verdict = "caught  " if was_caught else "SURVIVED"
    return f"{verdict}  {component}/{name} (tier {tier}): TIER {tier}: {status or 'no result'}"


def scaled_plan(comp, plan: list[tuple[str, str]]) -> dict[int, list[tuple[str, str]]]:
    """scale -> the (specimen, state) keys of ``plan`` captured again at that device pixel
    ratio (``comp.probe_scales_for``), in plan order; a scale must be an integer above 1."""
    out: dict[int, list[tuple[str, str]]] = {}
    for key in plan:
        for s in comp.probe_scales_for(key[0]):
            if not isinstance(s, int) or s < 2:
                raise ValueError(f"{comp.name}: probe scale {s!r} of {key[0]} is not an "
                                 f"integer above 1")
            out.setdefault(s, []).append(key)
    return dict(sorted(out.items()))


def sample_fractions(comp) -> dict[tuple[str, str], list[float]]:
    """(specimen, to_state) -> the fractions of the animation tier 3 samples."""
    return {(s.specimen, s.to_state): list(s.fractions or FRACTIONS) for s in comp.transitions}


# -- one component ------------------------------------------------------------

def _tier(status: str, summary: str, **extra) -> dict:
    return {"status": status, "summary": summary, **extra}


def _guard(fn):
    """Run one tier; an exception is ERROR (never PASS, never a mutation catch)."""
    try:
        return fn()
    except Exception:  # noqa: BLE001 - reported per tier, the run continues
        return _tier("ERROR", "error while running the tier", error=traceback.format_exc())


def run_component(comp, row, out: Path, applied: str | None = None) -> dict:
    from harness import compare, deviations, tier1_tokens, tier4_scenarios

    img_dir = out / "img"
    img_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    decisions = {t: decide_tier(t, row, comp.declares(t)) for t in TIERS}
    tiers: dict[int, dict] = {}
    for t, (verdict, why) in decisions.items():
        if verdict == "n/a":
            tiers[t] = _tier("n/a", f"n/a: {why}")
        elif verdict == "fail":
            tiers[t] = _tier("FAIL", why)
    env: dict = {}

    def tier1():
        r = tier1_tokens.run(comp)
        return _tier("PASS" if r["pass"] else "FAIL", r["summary"], rows=r["rows"])

    if 1 not in tiers:
        tiers[1] = _guard(tier1)

    need_render = 2 not in tiers or 3 not in tiers
    if need_render:
        captured = _guard(lambda: _capture(comp, env))
        if isinstance(captured, dict):  # capture itself failed (an ERROR tier)
            for t in (2, 3):
                tiers.setdefault(t, captured)
        else:
            b_states, q_states, b_frames, q_frames, timing = captured
            if 2 not in tiers:
                tiers[2] = _guard(lambda: _tier2(comp, compare, b_states, q_states, img_dir))
            if 3 not in tiers:
                tiers[3] = _guard(lambda: _tier3(comp, compare, b_frames, q_frames, timing,
                                                 img_dir))

    if 4 not in tiers:
        def tier4():
            from harness import browser_driver
            devs = deviations.load()
            runs = [tier4_scenarios.run_file(comp, p, lambda: browser_driver.open_gallery(comp),
                                             devs)
                    for p in sorted((paths.SCENARIOS / comp.name).glob("*.yaml"))]
            counted = [r for r in runs if not r["exploratory"]]
            ok = bool(counted) and all(r["pass"] for r in counted)
            skipped = sum(r["skipped"] for r in runs)
            summary = "; ".join(f"{r['file']}: {'pass' if r['pass'] else 'FAIL'}"
                                f"{' (exploratory)' if r['exploratory'] else ''}" for r in runs)
            if skipped:
                summary += f"; {skipped} checkpoint(s) with deviation-skipped keys"
            return _tier("PASS" if ok else "FAIL", summary, runs=runs)
        tiers[4] = _guard(tier4)

    result = {"component": comp.name, "fomantic": paths.pinned_version(),
              "coverage_status": row.status, "applied": applied, "env": env,
              "tiers": tiers, "seconds": round(time.time() - t0, 1)}
    from harness import report
    (out / "results.json").write_text(json.dumps(result, indent=1, default=str))
    (out / "index.html").write_text(report.render_component(result))
    return result


def _capture(comp, env: dict):
    """Render every planned state and transition frame on both sides."""
    from harness import browser_driver, gallery, qt_driver

    gallery.verify_fonts()
    plan = comp.plan()
    with browser_driver.open_gallery(comp) as drv:
        env["chromium"] = drv.version
        env["fonts_loaded"] = drv.fonts_loaded()
        b_states = {(i, st): drv.capture_state(i, st) for i, st in plan}
        fractions = sample_fractions(comp)
        b_frames = {key: drv.capture_transition(key[0], key[1], fracs)
                    for key, fracs in fractions.items()}
        timing = {}  # specimen -> {part or None: computed style holding transitions}
        for sid in comp.timing_targets():
            m = drv.measure(sid)
            timing[sid] = {None: m["style"],
                           **{p: m["parts"][p]["style"] for p in comp.timing_parts
                              if p in m["parts"]}}
        env["blocked_requests"] = drv.blocked
    # Small-text probes: the same states again at a larger deviceScaleFactor, in a page of
    # their own (the Qt side renders its larger images in capture_states). The application
    # exists first: a component's probe_scales_for may measure text with the library.
    qt_driver.app()
    for s, keys in scaled_plan(comp, plan).items():
        with browser_driver.open_gallery(comp, scale=s) as drv:
            for key in keys:
                b_states[key].setdefault("scaled", {})[s] = drv.capture_state(*key)["image"]
            env["blocked_requests"] += drv.blocked
    qt_driver.app()
    env.update({"qt": qt_driver.environment()["qt"]})
    q_states = qt_driver.capture_states(comp, plan)
    q_frames = {}
    for key, frames in b_frames.items():
        # Qt is seeked to the reference's absolute times (fraction x reference
        # duration), never to fractions of its own duration (spike F6).
        ref_ms = max((a["duration"] for f in frames for a in f["animations"]), default=0.0)
        q_frames[key] = qt_driver.capture_transition(comp, key[0], key[1],
                                                     [f * ref_ms for f in fractions[key]])
    return b_states, q_states, b_frames, q_frames, timing


def _save(img_dir: Path, stem: str, b_img, q_img, compare, b, q, comp) -> None:
    b_img.save(img_dir / f"{stem}-browser.png")
    q_img.save(img_dir / f"{stem}-qt.png")
    mb = compare.mask_rects(b_img, compare.icon_rects(b, comp.parts, comp.capture_outset))
    mq = compare.mask_rects(q_img, compare.icon_rects(q, comp.parts, comp.capture_outset))
    compare.diff_image(mb, mq).save(img_dir / f"{stem}-diff.png")


def _tier2(comp, compare, b_states, q_states, img_dir: Path) -> dict:
    cases, ok = [], True
    unknown = {s for k in comp.known for s in k.specimens} - {sid for sid, _ in comp.plan()}
    if unknown:
        raise ValueError(f"known differences of specimens that do not exist: {sorted(unknown)}")
    for key in comp.plan():
        b, q = b_states[key], q_states[key]
        rows = compare.compare_static(
            b, q, _probes(comp, key[0]), comp.parts, comp.declared_extra,
            ring_fn=lambda img, style, sid=key[0], st=key[1]: comp.ring_probes_for(
                sid, 1, img, style, st))
        scales = comp.probe_scales_for(key[0])
        if scales:
            rows += compare.compare_scaled(
                b, q, scales,
                lambda s, img, style, sid=key[0]: comp.scaled_probe_points_for(sid, s, img,
                                                                                style),
                ring_fn=lambda s, img, style, sid=key[0], st=key[1]: comp.ring_probes_for(
                    sid, s, img, style, st))
        rows = compare.apply_known(rows, key[0], comp.known)
        passed = all(r["pass"] for r in rows)
        ok &= passed
        stem = f"{key[0]}-{key[1]}"
        _save(img_dir, stem, b["image"], q["image"], compare, b, q, comp)
        for s in scales:
            for side, src in (("browser", b), ("qt", q)):
                if s in src.get("scaled", {}):
                    src["scaled"][s].save(img_dir / f"{stem}@{s}x-{side}.png")
        mb = compare.mask_rects(b["image"],
                                compare.icon_rects(b, comp.parts, comp.capture_outset))
        mq = compare.mask_rects(q["image"],
                                compare.icon_rects(q, comp.parts, comp.capture_outset))
        cases.append({"specimen": key[0], "state": key[1], "pass": passed, "rows": rows,
                      "ssim": compare.ssim(mb, mq), "stem": stem})
    return _tier("PASS" if ok else "FAIL",
                 f"{sum(c['pass'] for c in cases)}/{len(cases)} specimen-states pass",
                 cases=cases)


def _probes(comp, specimen_id: str, frames: bool = False):
    """``comp.probe_points_for`` (``frame_probe_points_for`` for a tier 3 frame) bound to one
    specimen, as compare_* call it."""
    pick = comp.frame_probe_points_for if frames else comp.probe_points_for
    return lambda img, style: pick(specimen_id, img, style)


def declared_timing_rows(comp, compare, timing: dict, q_declared: dict) -> list[dict]:
    """Declared timing per timing specimen and per element (root + timing_parts).

    ``q_declared[specimen]`` is the Qt declaration list; an entry's optional
    ``part`` key names the part it animates (absent: the root). A part the
    browser does not render on a specimen (``content: none``) must have no
    Qt declaration either.
    """
    rows = []
    for sid, per_part in timing.items():
        decl = q_declared[sid]
        known = {None, *comp.timing_parts}
        for d in decl:
            if d.get("part") not in known:
                rows.append({"metric": f"{sid}: Qt declares part {d.get('part')!r}",
                             "browser": "-", "qt": str(d), "pass": False,
                             "detail": "not in timing_parts", "na": False})
        for part in (None, *comp.timing_parts):
            mine = [d for d in decl if d.get("part") == part]
            if part not in per_part:
                if mine:
                    rows.append({"metric": f"{sid} {part}: not rendered in the browser",
                                 "browser": "absent", "qt": str(mine), "pass": False,
                                 "detail": "", "na": False})
                continue
            where = f"{sid} {part or 'root'}: "
            for r in compare.compare_declared_timing(per_part[part], mine):
                rows.append({**r, "metric": where + r["metric"]})
    return rows


def _tier3(comp, compare, b_frames, q_frames, timing, img_dir: Path) -> dict:
    from harness import qt_driver
    q_declared = {sid: qt_driver.declared_transitions(comp, sid) for sid in timing}
    declared = declared_timing_rows(comp, compare, timing, q_declared)
    frames, frames_ok = [], True
    for key in b_frames:
        for bf, qf in zip(b_frames[key], q_frames[key], strict=True):
            rows = compare.compare_frame(bf, qf, _probes(comp, key[0], frames=True), comp.frame_values,
                                         comp.parts)
            passed = all(r["pass"] for r in rows)
            frames_ok &= passed
            stem = f"{key[0]}-{key[1]}-{int(bf['fraction'] * 100):03d}"
            _save(img_dir, stem, bf["image"], qf["image"], compare, bf, qf, comp)
            frames.append({"specimen": key[0], "to_state": key[1], "fraction": bf["fraction"],
                           "pass": passed, "rows": rows, "stem": stem})
    decl_ok = all(r["pass"] for r in declared)
    return _tier("PASS" if decl_ok and frames_ok else "FAIL",
                 f"declared timing {'equal' if decl_ok else 'DIFFERS'}; "
                 f"{sum(f['pass'] for f in frames)}/{len(frames)} frames pass",
                 declared=declared, frames=frames)


# -- CLI ------------------------------------------------------------------------

def _statuses(result: dict) -> dict[int, str]:
    return {int(t): v["status"] for t, v in result["tiers"].items()}


def _load_all():
    from harness import registry
    from harness.component import validate
    comps = registry.discover()
    cov = _coverage.load()
    problems = _coverage.registry_problems(cov, set(comps))
    for name, comp in comps.items():
        if name in cov.rows:
            problems += validate(comp, cov.rows[name].tier_na)
    return comps, cov, problems


def _coverage_summary(cov) -> list[str]:
    c = _coverage.counts(cov)
    ms = [r for r in cov.rows.values() if r.milestone == 1]
    ms_c = {s: sum(r.status == s for r in ms) for s in ("done", "in-progress", "pending")}
    na = sorted((n, r.na_reason) for n, r in cov.rows.items() if r.is_na)
    lines = [f"coverage: {len(cov.rows)} rows - done {c['done']}, in-progress "
             f"{c['in-progress']}, pending {c['pending']}, n/a {c['n/a']}",
             f"first milestone: {len(ms)} components - done {ms_c['done']}, in-progress "
             f"{ms_c['in-progress']}, pending {ms_c['pending']}"]
    lines += [f"  n/a {n}: {why}" for n, why in na]
    return lines


def cmd_components(names: list[str] | None, mutate: str | None, json_out: Path | None) -> int:
    from harness import report
    comps, cov, problems = _load_all()
    if problems:
        for p in problems:
            print(f"CONTRACT: {p}")
        return 2
    run_all = names is None
    if run_all:
        names = sorted(comps)
    unknown = [n for n in names if n not in comps]
    if unknown:
        print(f"unknown component(s) {unknown}; registered: {sorted(comps)}")
        return 2
    applied = None
    if mutate:
        comp = comps[names[0]]
        m = next((m for m in comp.mutations if m.name == mutate), None)
        if m is None:
            print(f"unknown mutation {mutate!r} for {comp.name}; "
                  f"registered: {[m.name for m in comp.mutations]}")
            return 2
        applied = m.apply()
        print(f"mutation: {comp.name}/{m.name} (tier {m.tier}): {applied}")
    results = []
    for n in names:
        sub = n if not mutate else f"{n}/mutation-{mutate}"
        r = run_component(comps[n], cov.rows[n], paths.REPORT / sub, applied)
        results.append(r)
        print(format_line(n, _statuses(r)))
        if mutate and (error := r["tiers"][m.tier].get("error")):
            print(error)            # (cmd_mutations reads it)
    passed = sum(component_passes(_statuses(r)) for r in results)
    summary = [f"components: {len(results)} run - {passed} pass, {len(results) - passed} fail",
               *_coverage_summary(cov)]
    if not mutate:
        print("\n".join(summary))
        if run_all:
            (paths.REPORT / "index.html").write_text(report.render_index(results, summary))
            print(f"report: {paths.REPORT / 'index.html'}")
        else:
            print(f"report: {paths.REPORT / names[0] / 'index.html'}")
    if json_out:
        json_out.write_text(json.dumps({r["component"]: _statuses(r) for r in results}))
    return 0 if passed == len(results) else 1


def _run_child(args: list[str]) -> tuple[dict | None, str]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "statuses.json"
        proc = subprocess.run([sys.executable, "-m", "harness.run", *args, "--json-out",
                               str(out)], cwd=paths.ROOT, capture_output=True, text=True,
                              check=False)
        data = json.loads(out.read_text()) if out.exists() else None
    return data, proc.stdout + proc.stderr


def cmd_mutations(jobs: int) -> int:
    """Every registered mutation, each in a fresh process, against a passing baseline."""
    comps, cov, problems = _load_all()
    if problems:
        for p in problems:
            print(f"CONTRACT: {p}")
        return 2
    total, n_caught, void, broken = 0, 0, 0, 0
    for name in sorted(comps):
        comp = comps[name]
        base, log = _run_child(["--component", name])
        base_st = {int(k): v for k, v in (base or {}).get(name, {}).items()}
        print(f"baseline  {format_line(name, base_st) if base_st else name + ': no result'}")
        todo = list(comp.mutations)
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            outs = list(ex.map(lambda m: _run_child(["--component", name, "--mutate", m.name]),
                               todo))
        for m, (data, log) in zip(todo, outs, strict=True):
            total += 1
            st = {int(k): v for k, v in (data or {}).get(name, {}).items()} or None
            if base_st.get(m.tier) != "PASS":
                void += 1
                print(f"VOID      {name}/{m.name} (tier {m.tier}): baseline tier {m.tier} "
                      f"is {base_st.get(m.tier)}, so a failure proves nothing")
                continue
            status = st.get(m.tier) if st else None
            error = own_error(status, log)
            ok = error is None and caught(m.tier, st)
            n_caught += ok
            broken += error is not None
            print(mutation_line(name, m.name, m.tier, ok, status, error))
            if error is not None:
                print("  " + "\n  ".join(log.strip().splitlines()[-5:]))
    print(f"{n_caught}/{total} mutations caught" + (f", {broken} broken" if broken else ""))
    return 0 if n_caught == total and void == 0 else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m harness.run", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true", help="run every registered component")
    g.add_argument("--component", help="run one component")
    g.add_argument("--mutations", action="store_true", help="run every registered mutation")
    ap.add_argument("--mutate", help="apply one of the component's mutations first")
    ap.add_argument("--jobs", type=int, default=4, help="parallel mutation runs (default 4)")
    ap.add_argument("--json-out", type=Path, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.mutate and not args.component:
        ap.error("--mutate needs --component")
    if args.mutations:
        return cmd_mutations(args.jobs)
    return cmd_components(None if args.all else [args.component], args.mutate, args.json_out)


if __name__ == "__main__":
    sys.exit(main())
