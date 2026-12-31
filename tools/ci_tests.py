# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""All unit tests in shards, with branch coverage of fomantic_qt/ (.github/workflows/tests.yml, #115).

    python tools/ci_tests.py run --shard 1/8 --jobs 2 --out results     # one shard
    python tools/ci_tests.py report results --shards 8 --out report      # join the shards

`run` starts each test module of tests/ in a process of its own, under coverage (tools/coveragerc, which also
records the Python programs that a test starts). `report` expects one directory with a `shard.json` for each
shard below its first argument. It fails when a shard is missing, when a test module was run by no shard, or
when a module failed. Its control: without the data of one module (CONTROL) the total must be lower.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RCFILE = ROOT / "tools" / "coveragerc"
LIMIT = 900  # seconds for one module: a module that hangs is named, not the whole job
CONTROL = "tests.test_contrib_file_path"  # the only tests of a module of the library


def modules() -> list[str]:
    return sorted(f"tests.{path.stem}" for path in (ROOT / "tests").glob("test*.py"))


def shard_of(names: list[str], index: int, count: int) -> list[str]:
    """Shard `index` (from 1) of `count`: the largest files first, each to the shard with the least."""
    loads = [0] * count
    chosen: list[list[str]] = [[] for _ in range(count)]
    size = {name: (ROOT / "tests" / f"{name.split('.')[1]}.py").read_text(encoding="utf-8").count("def test")
            for name in names}
    for name in sorted(names, key=lambda n: (-size[n], n)):
        least = loads.index(min(loads))
        loads[least] += size[name] + 1
        chosen[least].append(name)
    return sorted(chosen[index - 1])


def one(name: str, result_file: str) -> int:
    """Run one test module in this process and write what happened."""
    sys.path.insert(0, str(ROOT))
    suite = unittest.defaultTestLoader.loadTestsFromName(name)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    Path(result_file).write_text(json.dumps({
        "run": result.testsRun,
        "failed": [test.id() for test, _ in result.failures + result.errors]
                  + [test.id() for test in result.unexpectedSuccesses],
        "skipped": [[test.id(), reason] for test, reason in result.skipped],
    }), encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


def run_module(name: str, out: Path) -> dict:
    folder = out / "modules" / name
    folder.mkdir(parents=True)
    result_file = folder / "result.json"
    env = {**os.environ, "COVERAGE_RCFILE": str(RCFILE), "COVERAGE_FILE": str(folder / "cov"),
           "PYTHONFAULTHANDLER": "1"}
    command = [sys.executable, "-m", "coverage", "run", f"--rcfile={RCFILE}", str(Path(__file__).resolve()),
               "one", name, str(result_file)]
    start = time.monotonic()
    with open(folder / "log.txt", "wb") as log:
        try:
            status = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=LIMIT).returncode
        except subprocess.TimeoutExpired:
            status = f"no end after {LIMIT} s"
    record = {"module": name, "status": status, "seconds": round(time.monotonic() - start, 1),
              "run": 0, "failed": [], "skipped": []}
    if result_file.is_file():
        record |= json.loads(result_file.read_text(encoding="utf-8"))
    elif status == 0:
        record["status"] = "ended without a result"
    print(f"{name}: {record['run']} tests, {len(record['skipped'])} skipped, {record['seconds']} s, "
          f"status {record['status']}", flush=True)
    return record


def run(shard: str, jobs: int, out: Path) -> int:
    index, count = map(int, shard.split("/"))
    out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(jobs) as pool:
        records = list(pool.map(lambda name: run_module(name, out), shard_of(modules(), index, count)))
    (out / "shard.json").write_text(json.dumps({"shard": index, "modules": records}), encoding="utf-8")
    bad = [record for record in records if record["status"] != 0]
    for record in bad:
        log = (out / "modules" / record["module"] / "log.txt").read_text(encoding="utf-8", errors="replace")
        print(f"\n===== {record['module']}: status {record['status']} =====\n{log[-20000:]}")
    return 1 if bad or not records else 0


def combined(data_files: list[Path], out: Path, name: str):
    """(Coverage, totals) of these data files."""
    import coverage

    cov = coverage.Coverage(data_file=str(out / name), config_file=str(RCFILE))
    cov.combine([str(path) for path in data_files], strict=True, keep=True)
    cov.save()
    cov.json_report(outfile=str(out / f"{name}.json"))
    return cov, json.loads((out / f"{name}.json").read_text(encoding="utf-8"))["totals"]


def percent(totals: dict) -> float:
    covered = totals["covered_lines"] + totals["covered_branches"]
    return 100 * covered / (totals["num_statements"] + totals["num_branches"])


def report(root: Path, shards: int, out: Path) -> int:
    root, out = root.resolve(), out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.chdir(ROOT)  # relative_files of tools/coveragerc
    wrong, records, seen, data = [], [], [], {}
    for path in sorted(root.rglob("shard.json")):
        content = json.loads(path.read_text(encoding="utf-8"))
        seen.append(content["shard"])
        for record in content["modules"]:
            records.append(record)
            folder = path.parent / "modules" / record["module"]
            data[record["module"]] = sorted(folder.glob("cov.*"))
    wrong += [f"shard {n} of {shards} left no result" for n in range(1, shards + 1) if n not in seen]
    wrong += [f"{name} was run by no shard" for name in modules() if name not in data]
    wrong += [f"{r['module']}: status {r['status']}" for r in records if r["status"] != 0]
    wrong += [f"{name} recorded nothing" for name, files in data.items() if not files]
    files = [path for paths in data.values() for path in paths]
    if not files:
        wrong.append("there is no coverage data")
        print("\n".join(wrong))
        return 1

    cov, totals = combined(files, out, "all")
    _, without = combined([p for name, paths in data.items() if name != CONTROL for p in paths], out, "control")
    total, lower = percent(totals), percent(without)
    if not lower < total:
        wrong.append(f"control: {lower:.2f} % without {CONTROL} is not lower than {total:.2f} %")
    cov.html_report(directory=str(out / "html"), title="fomantic-qt: coverage of the unit tests")

    run_count = sum(r["run"] for r in records)
    skipped = [item for r in records for item in r["skipped"]]
    reasons = Counter(reason for _, reason in skipped)
    text = [
        "### Coverage of the unit tests",
        "",
        f"- **{total:.2f} %** of the lines and branches of `fomantic_qt/`",
        f"- lines: {totals['covered_lines']} of {totals['num_statements']}; "
        f"branches: {totals['covered_branches']} of {totals['num_branches']}",
        f"- {len(data)} test modules in {len(seen)} shards: {run_count} tests run, {len(skipped)} of them skipped",
        f"- control: without `{CONTROL}` the total is {lower:.2f} %",
        *[f"- skipped {count} x: {reason}" for reason, count in sorted(reasons.items())],
        *[f"- **{line}**" for line in wrong],
        *[f"- failed: `{test}`" for r in records for test in r["failed"]],
        "",
        "<details><summary>Files</summary>",
        "",
    ]
    with open(out / "summary.md", "w", encoding="utf-8") as handle:
        handle.write("\n".join(text) + "\n")
        cov.report(file=handle, output_format="markdown", show_missing=True, sort="cover")
        handle.write("\n</details>\n")
    (out / "skipped.json").write_text(json.dumps(skipped, indent=1), encoding="utf-8")
    colour = "brightgreen" if total >= 90 else "green" if total >= 80 else "yellow" if total >= 60 else "red"
    (out / "badge.json").write_text(json.dumps(
        {"schemaVersion": 1, "label": "coverage", "message": f"{total:.1f}%", "color": colour}) + "\n",
        encoding="utf-8")
    print("\n".join(text[:-3]))
    return 1 if wrong else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("run")
    command.add_argument("--shard", required=True, help="INDEX/COUNT, from 1")
    command.add_argument("--jobs", type=int, default=2)
    command.add_argument("--out", type=Path, required=True)
    command = commands.add_parser("one")
    command.add_argument("module")
    command.add_argument("result_file")
    command = commands.add_parser("report")
    command.add_argument("root", type=Path)
    command.add_argument("--shards", type=int, required=True)
    command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        return run(args.shard, args.jobs, args.out.resolve())
    if args.command == "one":
        return one(args.module, args.result_file)
    return report(args.root, args.shards, args.out)


if __name__ == "__main__":
    sys.exit(main())
