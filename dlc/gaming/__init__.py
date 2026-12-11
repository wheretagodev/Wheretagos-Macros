"""Gaming Pack DLC.

Many games read keyboard input as hardware scan codes (DirectInput / raw input) and
ignore virtual-key events. Every key step here sends scan codes through SendInput.
"""
import logging
import random
import time

from core import inputs as IN
from core.inputs import sleep, sleep_until
from core.registry import ActionType

_SI = IN.SendInputBackend()   # scan codes whatever input backend Settings picked


def scan(name, up=False):
    _SI.key(name, not up)


def tap(name, hold, ctx):
    scan(name)
    try:
        sleep(hold, ctx.stop)
    finally:
        scan(name, True)


def _interval(rate_per_s, jitter_pct, ctx):
    base = 1 / max(rate_per_s, 0.1) / ctx.speed
    j = jitter_pct / 100
    return base * (1 + random.uniform(-j, j)) if j else base


def _until(step, pace):
    """Run for `count` repetitions, or for `seconds`, or until stopped (both 0). Time is read off the
    pacer's schedule, not the clock, so 2 s at 20/s is exactly 40 (the clock gave 40 or 41)."""
    count, secs = int(step.get("count", 0) or 0), float(step.get("seconds", 0) or 0)
    end = pace.due + secs - 1e-6 if secs else None
    i = 0
    while True:
        if count and i >= count:
            return
        if end and pace.due >= end:
            return
        yield i
        i += 1


def _report(what, pace, want):
    """Achieved rate in the console: real clicks/s against the setting, and ticks that ran late."""
    n, secs, rate, late = pace.rate()
    if n:
        logging.getLogger("wma.console").info(
            f"{what}: {n} in {secs:.2f} s = {rate:.1f}/s (set {want:g}/s), {late} late")


# ---------- steps ----------
def run_autoclick(step, ctx):
    from core.actions import _pt
    b = step.get("button", "left")
    fixed = step.get("where", "cursor") == "point"
    pace = IN.Pacer(ctx.stop)   # fixed schedule: moving to the point each click no longer slows the rate
    try:
        for _ in _until(step, pace):
            if ctx.stop.is_set():
                return
            if fixed:
                IN.move_to(*_pt(step))
            IN.click(b)
            if not pace.wait(_interval(step.get("cps", 10), step.get("jitter", 0), ctx)):
                return
    finally:
        _report("Auto clicker", pace, step.get("cps", 10) * ctx.speed)


def run_spam(step, ctx):
    pace = IN.Pacer(ctx.stop)
    try:
        for _ in _until(step, pace):
            if ctx.stop.is_set():
                return
            period = _interval(step.get("rate", 10), step.get("jitter", 0), ctx)
            scan(step["key"])
            try:   # the hold is part of the period: the pacer counts it, not sleep()
                sleep_until(time.perf_counter() + min(0.012, period / 2), ctx.stop)
            finally:
                scan(step["key"], True)
            if not pace.wait(period):
                return
    finally:
        _report(f"Key spam {step['key']}", pace, step.get("rate", 10) * ctx.speed)


def run_hold(step, ctx):
    tap(step["key"], step.get("duration", 1000) / 1000 / ctx.speed, ctx)


def run_combo(step, ctx):
    keys = [k for k in step.get("keys", "").replace(",", " ").split() if k]
    gap = step.get("gap", 60) / 1000 / ctx.speed
    for i, k in enumerate(keys):
        if ctx.stop.is_set():
            return
        tap(k, step.get("hold", 25) / 1000 / ctx.speed, ctx)
        if i < len(keys) - 1 and not sleep(gap, ctx.stop):
            return


def run_scan_key(step, ctx):
    k = step["key"]
    if step.get("action") == "release":
        scan(k, True)
        ctx.cleanup.pop("scan:" + k, None)
    else:
        scan(k)
        ctx.cleanup["scan:" + k] = lambda: scan(k, True)


UNTIL = [{"key": "count", "label": "Times (0 = ∞)", "type": "number", "default": 0, "min": 0},
         {"key": "seconds", "label": "Or for seconds", "type": "number", "default": 0, "min": 0}]
JIT = {"key": "jitter", "label": "Rate jitter %", "type": "number", "default": 10, "min": 0}


def register(registry):
    G = "Gaming"
    registry.add(ActionType("g_autoclick", "Auto clicker", "⚡", G, run_autoclick, [
        {"key": "button", "label": "Button", "type": "select", "default": "left", "options": ["left", "right", "middle"]},
        {"key": "cps", "label": "Clicks / sec", "type": "number", "default": 12, "min": 1},
        {"key": "where", "label": "Where", "type": "select", "default": "cursor", "options": ["cursor", "point"]},
        {"type": "point", "keys": ["x", "y"], "label": "Point (if 'point')"},
        *UNTIL, JIT], "{cps} cps · {button} button · at {where}"))
    registry.add(ActionType("g_spam", "Key spam", "≋", G, run_spam, [
        {"key": "key", "label": "Key", "type": "key", "default": "e"},
        {"key": "rate", "label": "Presses / sec", "type": "number", "default": 10, "min": 1},
        *UNTIL, JIT], "{key} · {rate} per second"))
    registry.add(ActionType("g_hold", "Hold key for", "▬", G, run_hold, [
        {"key": "key", "label": "Key", "type": "key", "default": "w"},
        {"key": "duration", "label": "Hold ms", "type": "number", "default": 1000, "min": 0}],
        "{key} for {duration}ms"))
    registry.add(ActionType("g_combo", "Key combo", "⛓", G, run_combo, [
        {"key": "keys", "label": "Keys (space separated, e.g. q w e space)", "type": "text", "default": "q w e r"},
        {"key": "gap", "label": "Gap ms", "type": "number", "default": 60, "min": 0},
        {"key": "hold", "label": "Hold ms", "type": "number", "default": 25, "min": 0}],
        "{keys} · {gap}ms apart"))
    registry.add(ActionType("g_scan", "Game key (scan code)", "⌗", G, run_scan_key, [
        {"key": "key", "label": "Key", "type": "key", "default": "space"},
        {"key": "action", "label": "Action", "type": "select", "default": "press", "options": ["press", "release"]}],
        "{action} {key}"))
