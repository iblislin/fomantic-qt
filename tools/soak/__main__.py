# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""
Repeat one thing with a component many times, and say what stays behind (#69, docs/memory.md).

    python tools/soak --list
    python tools/soak --action 'button: delete' [--rounds 12] [--repeats 25]    one action, as JSON
    python tools/soak --action 'button: delete' --where      where Python allocated what stays
    python tools/soak --all [--match ': use'] [--jobs 4] --out DIR    a process per action, and a table

measure.py explains the figures. Exit status of one action: 0 nothing grows, 1 something grows.
"""
import argparse
import concurrent.futures
import faulthandler
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

import measure  # noqa: E402


class Program:
    def __init__(self, app):
        self.app, self.loop = app, measure.Loop()

    def settle(self):
        self.loop(400)


def actions():
    import components
    controls = {name: (lambda _program, make=make: make(), 25)
                for name, (_grows, make) in measure.controls().items()}
    return {**controls, **components.ACTIONS}


def run_one(name, rounds, repeats, where):
    os.environ.setdefault('QT_QPA_PLATFORM', 'windows' if sys.platform == 'win32' else 'offscreen')
    live = None if sys.platform == 'win32' else measure.LiveQObjects()     # before the application
    from PySide6.QtWidgets import QApplication
    program = Program(QApplication(sys.argv[:1]))
    program.app.setQuitOnLastWindowClosed(False)
    make, usual = actions()[name]
    once = make(program)
    if where:
        return measure.trace(once, settle=program.settle, repeats=repeats or usual)
    return measure.soak(name, once, settle=program.settle, reader=measure.Reader(live), rounds=rounds,
                        repeats=repeats or usual).as_dict()


def table(results):
    figures = [f for f in measure.LIMITS if any(f in r.get('per_100', ()) for r in results)]
    lines = ['| action | ' + ' | '.join(figures) + ' |', '|---|' + '---:|' * len(figures)]
    for r in results:
        if 'failed' in r:
            lines.append(f"| {r['name']} | FAILED: {r['failed']} |" + ' |' * (len(figures) - 1))
            continue
        cells = [f"{r['per_100'].get(f, 0):,.0f}" for f in figures]
        lines.append(f"| {r['name']} | " + ' | '.join(
            f'**{c}**' if f in r['growing'] else c for f, c in zip(figures, cells)) + ' |')
    return '\n'.join(lines)


def run_all(names, args):
    os.makedirs(args.out, exist_ok=True)

    def child(name):
        path = os.path.join(args.out, re.sub(r'\W+', '-', name).strip('-') + '.json')
        command = [sys.executable, HERE, '--action', name, '--rounds', str(args.rounds)] + (
            ['--repeats', str(args.repeats)] if args.repeats else [])
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode not in (0, 1):
            said = (done.stderr.strip().splitlines() or ['nothing said'])[-1]
            return {'name': name, 'failed': f'exit {done.returncode}: {said[:150]}'}
        with open(path, 'w', encoding='utf-8') as f:
            f.write(done.stdout)
        return json.loads(done.stdout)

    results = []
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for result in pool.map(child, names):
            results.append(result)
            said = result.get('failed') or result['growing'] or 'nothing grows'
            print(result['name'], said, flush=True)
    with open(os.path.join(args.out, 'table.md'), 'w', encoding='utf-8') as f:
        f.write(table(results) + '\n')
    return 2 if any('failed' in r for r in results) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--action')
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--match', default='')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--where', action='store_true')
    parser.add_argument('--rounds', type=int, default=12)
    parser.add_argument('--repeats', type=int)
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--out', default='soak-results')
    args = parser.parse_args()
    if args.list:
        print(*actions(), sep='\n')
        return 0
    if args.all:
        return run_all([name for name in actions() if args.match in name], args)
    found = run_one(args.action, args.rounds, args.repeats, args.where)
    if args.where:
        print(found)
        return 0
    print(json.dumps(found, ensure_ascii=False))
    return 1 if found['growing'] else 0


if __name__ == '__main__':
    faulthandler.enable()
    status = main()
    sys.stdout.flush()
    os._exit(status)        # the windows that are still there are not taken down one by one
