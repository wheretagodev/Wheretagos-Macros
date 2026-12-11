"""Measure playback timing: how far each key press lands from where the macro says it should.

Run: .venv\\Scripts\\python tools\\timing_bench.py
Input calls are intercepted (nothing is really pressed). `slow_ui` simulates the UI highlight
call being slow (as it is when the window is minimized), which used to delay every step.
"""
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core.actions  # noqa: E402,F401  (registers the step types)
from core import inputs as IN  # noqa: E402
from core.player import Player  # noqa: E402

hits = []
IN.key = lambda name, down: hits.append(time.perf_counter()) if down else None
IN.tap = lambda name, hold=0.0, stop=None: (hits.append(time.perf_counter()), IN.sleep(hold, stop) if stop else None)


def bench(label, on_step=None, n=200, gap=50, hold=30):
    hits.clear()
    steps = [{"type": "key_tap", "key": "f", "hold": hold, "delay": gap} for _ in range(n)]
    p = Player()
    p.play(steps, on_step=on_step)
    p.thread.join()
    # where press k should be: k * (gap + hold) ms after the first
    first = hits[0]
    err = [(t - first) * 1000 - k * (gap + hold) for k, t in enumerate(hits)]
    iv = [(b - a) * 1000 for a, b in zip(hits, hits[1:])]
    print(f"{label:34s} interval {statistics.mean(iv):6.2f} ms ±{statistics.pstdev(iv):5.2f}"
          f"  worst {max(iv):6.1f}  drift after {n} steps {err[-1]:+7.1f} ms")
    return err[-1], statistics.pstdev(iv)


if __name__ == "__main__":
    print(f"{200} key presses, 50 ms gap + 30 ms hold (ideal interval 80.00 ms)")
    bench("plain")
    bench("slow UI highlight (2-25 ms)", on_step=lambda i, n: time.sleep(random.uniform(0.002, 0.025)))
