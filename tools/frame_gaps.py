# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""How even the frames of an animation come on this computer (#89), in real time.

    python tools/frame_gaps.py [--bar] [--rates 60,144,165,240] [--frames 200]

One line for each clock: Qt's own animation timer, timers of Qt that are not precise, of 17 and 33 ms
(the comparison), and ``fomantic_qt.frames`` on a screen of each rate. The rates are
given and not asked for: a computer without a screen says nothing of use. ``--bar`` paints a sliding
bar of 700 px in each frame. Not a test: the numbers depend on what else the computer does.
"""

from __future__ import annotations

import argparse
import math
import os
import platform
import statistics
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QEventLoop, Qt, QTimer, QVariantAnimation  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from fomantic_qt import frames  # noqa: E402
from fomantic_qt.progress import Progress  # noqa: E402


class Screen:
    def __init__(self, rate: float):
        self.rate = rate

    def refreshRate(self) -> float:  # noqa: N802
        return self.rate


def collect(connect, start, number: int) -> tuple[list[float], float]:
    """The times of ``number`` frames after the first five, and the processor time of one in ms."""
    at, loop = [], QEventLoop()

    def frame(*_args) -> None:
        at.append(time.perf_counter())
        if len(at) == number + 5:
            loop.quit()
    connect(frame)
    QTimer.singleShot(60000, loop.quit)
    cpu = time.process_time()
    start()
    loop.exec()
    return at[5:], (time.process_time() - cpu) * 1000 / max(1, len(at))


def endless(a: QVariantAnimation) -> QVariantAnimation:
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setDuration(2000)
    a.setLoopCount(-1)
    return a


def stays(at: list[float], refresh: float) -> dict[int, int]:
    """How many refreshes each picture would stay on a screen of this rate: {refreshes: pictures}; 0 is
    a picture that the next one replaced before it was seen."""
    slots = [math.floor((t - at[0]) * refresh + 0.5) for t in at]
    out: dict[int, int] = {}
    for a, b in zip(slots, slots[1:]):
        out[b - a] = out.get(b - a, 0) + 1
    return dict(sorted(out.items()))


def line(name: str, at: list[float], cpu: float, refresh: float) -> str:
    gaps = sorted((b - a) * 1000 for a, b in zip(at, at[1:]))
    if not gaps:
        return f"{name:24} no frames"
    return (f"{name:24} {len(gaps):4} gaps, {1000 * len(gaps) / sum(gaps):5.1f}/s, median "
            f"{statistics.median(gaps):5.1f}, 95 % {gaps[int(.95 * (len(gaps) - 1))]:5.1f}, longest "
            f"{gaps[-1]:5.1f} ms, processor {cpu:5.2f} ms a frame, on {refresh:g} Hz a picture stays "
            f"{stays(at, refresh)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rates", default="60,144,165,240")
    parser.add_argument("--frames", type=int, default=200)
    parser.add_argument("--bar", action="store_true")
    args = parser.parse_args()
    rates = [float(r) for r in args.rates.split(",")]
    app = QApplication(sys.argv[:1])
    window = QWidget()
    window.show()
    print(platform.platform(), platform.python_version(), app.platformName())
    if not args.bar:
        a = endless(QVariantAnimation(window))
        at, cpu = collect(a.valueChanged.connect, a.start, args.frames)
        a.stop()
        for rate in rates:
            print(line("the timer of Qt", at, cpu, rate))
        for ms in (17, 33):
            t = QTimer(window)
            t.setTimerType(Qt.TimerType.CoarseTimer)
            t.setInterval(ms)
            at, cpu = collect(t.timeout.connect, t.start, args.frames)
            t.stop()
            print(line(f"a coarse QTimer, {ms} ms", at, cpu, 60))
    for rate in rates:
        name = f"frames, {frames.frame_rate(rate):g} a second"
        if args.bar:
            bar = Progress(width=700, color="primary")
            bar.screen = lambda rate=rate: Screen(rate)
            bar.show()
            a = bar.loop_animation()
            at, cpu = collect(a.valueChanged.connect, lambda: bar.set_indeterminate("filling"), args.frames)
            bar.close()
        else:
            window.screen = lambda rate=rate: Screen(rate)
            a = endless(frames.FrameAnimation(window))
            at, cpu = collect(a.valueChanged.connect, a.start, args.frames)
        a.stop()
        print(line(name, at, cpu, rate))


if __name__ == "__main__":
    main()
