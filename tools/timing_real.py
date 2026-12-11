"""Measure REAL input timing: what Windows actually receives, seen from a low-level hook.

Run: .venv\\Scripts\\python tools\\timing_real.py [quick]
Harmless input only: the F24 key (no app uses it), cursor moves, and clicks on this script's
own small window. Each test prints the interval mean ± jitter, the worst gap and the drift
(how late the last event is against the macro's own schedule).
"""
import ctypes
import statistics
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pynput import keyboard, mouse  # noqa: E402

import core.actions  # noqa: E402,F401  (registers core step types)
from core import inputs as IN  # noqa: E402
from core.player import Player  # noqa: E402
from core.registry import registry  # noqa: E402

QUICK = "quick" in sys.argv
KEY = "f24"
VK = 0x87
ev = []   # (perf_counter, kind)
lock = threading.Lock()


def _kb(msg, d):
    if d.vkCode == VK and msg in (0x100, 0x104):
        with lock:
            ev.append((time.perf_counter(), "k"))
    return False   # seen; pynput's callbacks aren't needed


def _ms(msg, d):
    kind = {0x200: "m", 0x201: "c", 0x204: "c"}.get(msg)
    if kind:
        with lock:
            ev.append((time.perf_counter(), kind))
    return False


def take(kind):
    with lock:
        out = [t for t, k in ev if k == kind]
        ev.clear()
    return out


def report(label, ts, ideal_ms=None, start=None):
    if len(ts) < 2:
        print(f"  {label:44s} only {len(ts)} events")
        return {}
    iv = [(b - a) * 1000 for a, b in zip(ts, ts[1:])]
    mean, sd = statistics.mean(iv), statistics.pstdev(iv)
    line = f"  {label:44s} n={len(ts):4d}  {mean:7.2f} ms ±{sd:5.2f}  worst {max(iv):6.1f}"
    out = {"mean": mean, "sd": sd, "worst": max(iv), "n": len(ts)}
    if ideal_ms:
        drift = (ts[-1] - ts[0]) * 1000 - (len(ts) - 1) * ideal_ms
        line += f"  drift {drift:+7.1f} ms"
        out["drift"] = drift
    if start is not None:
        line += f"  span {(ts[-1] - start) * 1000:7.1f} ms"
        out["span"] = (ts[-1] - start) * 1000
    print(line)
    return out


def play(steps, speed=1.0):
    p = Player()
    p.play(steps, speed)
    p.thread.join()


def sleep_accuracy():
    print("sleep accuracy (requested -> actual, 200 samples)")
    stop = threading.Event()
    for label, period in (("no timeBeginPeriod", False), ("timeBeginPeriod(1)", True)):
        if period:
            ctypes.windll.winmm.timeBeginPeriod(1)
        for want in (0.001, 0.005, 0.0167):
            raw, ours = [], []
            for _ in range(60 if QUICK else 200):
                t = time.perf_counter(); time.sleep(want); raw.append((time.perf_counter() - t - want) * 1000)
                t = time.perf_counter(); IN.sleep_until(t + want, stop); ours.append((time.perf_counter() - t - want) * 1000)
            print(f"  {label:20s} {want * 1000:5.1f} ms  time.sleep late {statistics.mean(raw):5.2f} (worst {max(raw):5.2f})"
                  f"   sleep_until late {statistics.mean(ours):5.3f} (worst {max(ours):5.3f})")
        if period:
            ctypes.windll.winmm.timeEndPeriod(1)


def key_steps(backend):
    IN.set_backend(backend)
    n = 60 if QUICK else 200
    take("k")
    play([{"type": "key_tap", "key": KEY, "hold": 10, "delay": 20} for _ in range(n)])
    time.sleep(0.05)
    return report(f"key press list, 30 ms apart [{backend}]", take("k"), 30)


def run_type(type_id, step, label, ideal):
    take("k"); take("c")
    p = Player()
    p.play([step])
    p.thread.join()
    time.sleep(0.05)
    return report(label, take("c" if "click" in type_id else "k"), ideal)


def glide_test(target):
    x0, y0 = target
    out = {}
    for dur in (100, 300, 1000):
        IN.move_to(x0, y0)
        time.sleep(0.05)
        take("m")
        t0 = time.perf_counter()
        play([{"type": "move", "x": x0 + 300, "y": y0 + 120, "duration": dur}])
        took = (time.perf_counter() - t0) * 1000
        ms = take("m")
        r = report(f"move to in {dur} ms (took {took:5.1f})", ms)
        out[dur] = took
        IN.move_to(x0, y0)
    return out


def turn_test():
    take("m")
    t0 = time.perf_counter()
    play([{"type": "turn", "dx": 200, "dy": 0, "button": "none", "duration": 300},
          {"type": "turn", "dx": -200, "dy": 0, "button": "none", "duration": 300}])
    took = (time.perf_counter() - t0) * 1000
    report(f"2 turns of 300 ms (took {took:5.1f})", take("m"))
    return took


def main(root, target, done):
    try:
        sleep_accuracy()
        print("\nlist playback")
        res = {b: key_steps(b) for b in ("sendinput", "legacy", "pynput")}
        IN.set_backend("sendinput")
        print("\nGaming pack")
        from core import dlc
        dlc.load("gaming")
        for rate in (20, 50, 100):
            run_type("g_spam", {"type": "g_spam", "key": KEY, "rate": rate, "seconds": 1 if QUICK else 2, "jitter": 0},
                     f"key spam {rate}/s", 1000 / rate)
        for cps in (20, 50, 100):
            run_type("g_autoclick", {"type": "g_autoclick", "cps": cps, "seconds": 1 if QUICK else 2, "jitter": 0,
                                     "where": "point", "x": target[0], "y": target[1]},
                     f"auto clicker {cps} cps", 1000 / cps)
        print("\nmouse motion")
        glide_test(target)
        turn_test()
        print("\nclicks list (20 clicks, 50 ms apart)")
        take("c")
        play([{"type": "click", "x": target[0], "y": target[1], "delay": 50} for _ in range(20)])
        time.sleep(0.05)
        report("click steps", take("c"), 50)
    finally:
        done.set()
        root.after(0, root.destroy)


if __name__ == "__main__":
    kl = keyboard.Listener(win32_event_filter=_kb)
    ml = mouse.Listener(win32_event_filter=_ms)
    kl.start(); ml.start()
    kl.wait(); ml.wait()
    root = tk.Tk()
    root.title("timing target")
    root.geometry("360x240+200+200")
    root.attributes("-topmost", True)
    tk.Label(root, text="timing test: clicks land here", font=("Segoe UI", 14)).pack(expand=True)
    root.update()
    target = (root.winfo_rootx() + 180, root.winfo_rooty() + 120)
    done = threading.Event()
    threading.Thread(target=main, args=(root, target, done), daemon=True).start()
    root.mainloop()
    done.wait(5)
    kl.stop(); ml.stop()
