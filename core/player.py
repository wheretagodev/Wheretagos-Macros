"""Plays a macro on a background thread. Always releases anything it held."""
import ctypes
import gc
import logging
import random
import re
import threading
import time

POS_KEYS = (("x", "y"), ("x1", "y1"))


def humanize(step, hz):
    """Return a varied copy of a step: timing ± %, positions ± px (gaussian, clamped)."""
    s = dict(step)
    t = hz.get("timing", 0) / 100
    if t:
        s["delay"] = max(0, s.get("delay", 0) * (1 + random.uniform(-t, t)))
        if "duration" in s:
            s["duration"] = max(0, s["duration"] * (1 + random.uniform(-t, t)))
        if "hold" in s:
            s["hold"] = max(0, s["hold"] * (1 + random.uniform(-t, t)))
    r = hz.get("position", 0)
    if r:
        for kx, ky in POS_KEYS:
            if isinstance(s.get(kx), (int, float)) and isinstance(s.get(ky), (int, float)):   # empty = the mouse's spot: left alone
                s[kx] = round(s[kx] + max(-r, min(r, random.gauss(0, r / 2))))
                s[ky] = round(s[ky] + max(-r, min(r, random.gauss(0, r / 2))))
    return s

from . import inputs as IN
from .inputs import sleep, sleep_until

CATCH_UP = 0.025   # a step up to this late is absorbed by shortening the next wait (no drift);
                   # later than that (a "wait for image" step, say) restarts the timeline from now
from .registry import registry
from .windows import locate


_u32 = ctypes.WinDLL("user32")   # private handle: argtypes here must not leak into pywebview
_u32.GetForegroundWindow.restype = ctypes.c_void_p
_u32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
_u32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
_ME = __import__("os").getpid()


def _fg_pid():
    h = _u32.GetForegroundWindow()
    if not h:
        return None
    pid = ctypes.c_ulong()
    _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return pid.value or None


def _fg_title():
    b = ctypes.create_unicode_buffer(200)
    _u32.GetWindowTextW(_u32.GetForegroundWindow(), b, 200)
    return b.value


class StopMacro(Exception):
    """Raised by a step to end playback cleanly."""


class PlayContext:
    def __init__(self, speed=1.0):
        self.stop = threading.Event()
        self.stop.slept = {}    # thread id -> seconds steps spent in IN.sleep on purpose (see run_steps)
        self.speed = max(speed, 0.05)
        self.held_keys = set()
        self.held_buttons = set()
        self.curve = False
        self.cleanup = {}     # DLCs register release callbacks here: {key: fn}
        self.counters = {}    # per-step loop counters for flow control
        self.vars = {}        # shared scratch space for DLC steps
        self.gate = threading.Event()   # cleared = paused (Pause button, or a block's pause point)
        self.gate.set()
        self.single = False             # "Step": let one block through, then pause again
        self.on_pause = None            # (where or None) -> UI
        self.hz = None
        self.on_step = None
        self.load_macro = None  # set by the app: id -> macro dict (used by "Run macro")
        self.depth = 0
        self.top_i = None
        self.loop = 0
        self.anchor = True      # shift clicks to follow the window they were recorded in
        self.due = None         # timeline: perf_counter() time the next step's delay counts from
        self._loc_cache = {}
        self._size_warned = set()
        self.guard = False      # focus guard: pause while another app has focus
        self.guard_pid = None   # the app the macro types into (None = adopt whichever is in front next)

    def rearm(self, pid=None):
        """A step changed the window in front on purpose (Focus window, Open app): follow it."""
        self.guard_pid = pid

    def _guard_wait(self, where):
        """Wait while another app is in front. True if it waited."""
        if not self.guard:
            return False
        pid = _fg_pid()
        if not pid or pid == _ME:
            return False
        if self.guard_pid is None:
            self.guard_pid = pid
            return False
        if pid == self.guard_pid:
            return False
        logging.getLogger("wma.console").warning(f"Paused: {_fg_title() or 'another window'} took focus. "
                                                 "Continuing when the macro's window is back in front.")
        if self.on_pause:
            self.on_pause(where)
        while not self.stop.wait(0.1):
            pid = _fg_pid()
            if pid in (self.guard_pid, _ME):
                break
        if self.on_pause:
            self.on_pause(None)
        return True

    def checkpoint(self, where, bp=False):
        """Before each step/block: wait here while paused. True if it waited (the timeline restarts)."""
        if bp and not self.single:
            self.gate.clear()
        waited = self._guard_wait(where)
        if not self.gate.is_set():
            waited = True
            if self.on_pause:
                self.on_pause(where)
            while not self.gate.wait(0.05):
                if self.stop.is_set():
                    return waited
            if self.on_pause:
                self.on_pause(None)
        if self.single:
            self.single = False
            self.gate.clear()   # this one runs, the next one waits
        return waited

    _TPL = re.compile(r"\{(\w+)(?::([^}]*))?\}")

    def expand(self, text):
        """Fill {var}, {loop}, {date}, {time}, {random:1-100} in text. Unknown names stay as typed."""
        def sub(m):
            name, arg = m.group(1), m.group(2)
            if name == "loop":
                return str(self.loop + 1)
            if name == "date":
                return time.strftime(arg or "%Y-%m-%d")
            if name == "time":
                return time.strftime(arg or "%H:%M:%S")
            if name == "random":
                lo, _, hi = (arg or "1-100").partition("-")
                try:
                    return str(random.randint(int(lo), int(hi or lo)))
                except ValueError:
                    return m.group(0)
            if name in self.vars:
                v = self.vars[name]
                return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
            return m.group(0)
        return self._TPL.sub(sub, str(text))

    def follow(self, step):
        """Shift a step's coordinates by how far its window moved since recording."""
        w = step["win"]
        key = (w.get("exe"), w.get("title"))
        hit = self._loc_cache.get(key)
        if not hit or time.perf_counter() - hit[1] > 0.5:
            hit = (locate(w), time.perf_counter())
            self._loc_cache[key] = hit
        loc = hit[0]
        if not loc:
            return step
        if w.get("ww") and len(loc) > 2 and (abs(loc[2] - w["ww"]) > 2 or abs(loc[3] - w["wh"]) > 2) \
                and key not in self._size_warned:   # window size check: positions inside it may miss now
            self._size_warned.add(key)
            logging.getLogger("wma.console").warning(
                f'"{w.get("title", "")[:40]}" is {loc[2]}×{loc[3]} now, it was {w["ww"]}×{w["wh"]} when this was set up: '
                "clicks may miss. Add a Set window position & size step at the start.")
        dx, dy = loc[0] - w["wx"], loc[1] - w["wy"]
        if not dx and not dy:
            return step
        s = dict(step)
        for kx, ky in POS_KEYS:
            if isinstance(s.get(kx), (int, float)) and isinstance(s.get(ky), (int, float)):
                s[kx] += dx
                s[ky] += dy
        if s.get("path"):
            s["path"] = [[p[0] + dx, p[1] + dy, *p[2:]] for p in s["path"]]
        if int(s.get("ax2", 0) or 0) - int(s.get("ax1", 0) or 0) >= 4:   # search areas follow the window too
            for k, d in (("ax1", dx), ("ay1", dy), ("ax2", dx), ("ay2", dy)):
                s[k] = int(s[k]) + d
        return s

    def run_steps(self, steps, loop=0, top=False, start=0, skip_first_delay=False, end=None, skip=None):
        """Run steps[start:end]. A step's run() may return {"goto": label}, {"skip": n} (skip the
        next n steps) or {"index": i} (continue at step i). `skip` is an index to pass over
        (a Repeat step never re-runs itself)."""
        labels = {s.get("label"): i for i, s in enumerate(steps) if s.get("type") == "w_label"}
        stop_at = len(steps) if end is None else min(end, len(steps))
        i = start
        while i < stop_at and not self.stop.is_set():
            step = steps[i]
            if i == skip or not step.get("enabled", True):
                i += 1
                continue
            if self.anchor and step.get("win"):
                step = self.follow(step)
            if self.hz:
                step = humanize(step, self.hz)
            delay = 0 if skip_first_delay else step.get("delay", 0)
            skip_first_delay = False
            # Delays run on a fixed timeline instead of "sleep after the last step finished", so the
            # few ms each step costs never pile up: 200 steps used to drift by ~0.3 s (3 s with UI lag).
            if top and self.checkpoint(i, step.get("bp")):
                self.due = None
            if self.due is None:
                self.due = time.perf_counter()
            self.due += delay / 1000 / self.speed
            if not sleep_until(self.due, self.stop):
                return
            t = registry.get(step["type"])
            if t is None:
                raise RuntimeError(f"Step type '{step['type']}' needs a DLC that isn't enabled")
            if top:
                self.top_i = i
                if self.on_step:
                    self.on_step(i, loop)
            self.cur = (id(steps), i)
            self.cur_steps, self.cur_index, self.cur_top = steps, i, top
            me = threading.get_ident()
            slept = self.stop.slept.get(me, 0.0)
            res = t.run(step, self)
            ideal = self.due + (self.stop.slept.get(me, 0.0) - slept)  # where the step should have ended
            now = time.perf_counter()
            self.due = ideal if now - ideal < CATCH_UP else now
            if isinstance(res, dict):
                if res.get("goto") is not None:
                    if res["goto"] not in labels:
                        raise RuntimeError(f"No label named '{res['goto']}'")
                    i = labels[res["goto"]]
                    continue
                if res.get("skip"):
                    i += 1 + int(res["skip"])
                    continue
                if res.get("index") is not None:
                    i = int(res["index"])
                    continue
            i += 1


def save_failure(error, name=""):
    """A screenshot + what went wrong, in data/failures (newest 20 kept): see what the screen looked like."""
    from .paths import DATA
    from . import screen
    out = DATA / "failures"
    out.mkdir(parents=True, exist_ok=True)
    stem = time.strftime("%Y%m%d-%H%M%S") + "-" + ("".join(c for c in name if c.isalnum() or c in " -_").strip()[:40] or "macro")
    screen.thaw()   # the live screen, not a frozen snapshot
    img, _, _ = screen.grab_pil()
    img.save(out / f"{stem}.png")
    (out / f"{stem}.txt").write_text(f"Macro: {name}\nStep: {error.get('step')}\nError: {error.get('msg')}\n", encoding="utf-8")
    for old in sorted(out.glob("*.png"))[:-20]:
        old.unlink(missing_ok=True)
        old.with_suffix(".txt").unlink(missing_ok=True)
    return str(out / f"{stem}.png")


class Player:
    def __init__(self):
        self.ctx = None
        self.thread = None
        self.load_macro = None
        self.on_pause = None

    @property
    def playing(self):
        return bool(self.thread and self.thread.is_alive())

    def play(self, steps, speed=1.0, loops=1, on_step=None, on_done=None, hz=None, anchor=True, start=0, pre=None,
             graph=None, name="", guard=False):
        """graph: a node-graph macro (core.graph) instead of `steps`; `start` is then a node id or None.
        guard: pause while another window takes focus from the one the macro started in."""
        if self.playing:
            return False
        ctx = self.ctx = PlayContext(speed)
        ctx.hz = hz if hz and hz.get("on") else None
        ctx.curve = bool(ctx.hz and ctx.hz.get("curve"))
        # The UI highlight is sent from its own thread: waiting on the UI (slow when the window is
        # minimized) used to hold up every step.
        ui = {"last": None, "ev": threading.Event(), "end": False}

        def notify():
            while True:
                ui["ev"].wait()
                ui["ev"].clear()
                if ui["last"] is not None and on_step:
                    try:
                        on_step(*ui["last"])
                    except Exception:
                        pass
                if ui["end"]:
                    return

        def post(i, n):
            ui["last"] = (i, n)
            ui["ev"].set()
        ctx.on_step = post if on_step else None
        ctx.load_macro = self.load_macro
        ctx.on_pause = self.on_pause
        ctx.anchor = anchor
        ctx.guard = bool(guard)

        def run():
            error = None
            ctypes.windll.winmm.timeBeginPeriod(1)  # 1 ms sleep resolution: accurate high-rate clicks
            k32 = ctypes.windll.kernel32
            k32.SetThreadPriority(k32.GetCurrentThread(), 2)  # THREAD_PRIORITY_HIGHEST: fewer late wakeups
            if on_step:
                threading.Thread(target=notify, daemon=True, name="step-ui").start()
            gc.collect()
            gc.freeze()   # objects alive now are never scanned again: shorter garbage-collection pauses mid-macro
            try:
                n = 0
                if pre and not pre(ctx):  # e.g. a start-delay countdown; False = stopped during it
                    return
                if graph:
                    from .graph import prepare_vars
                    prepare_vars(graph, ctx)
                while not ctx.stop.is_set() and (loops == 0 or n < loops):
                    ctx.counters.clear()
                    ctx.loop = n
                    if graph:
                        from .graph import GraphRunner
                        GraphRunner(graph, ctx).run(start=start if n == 0 and start else None)
                    else:
                        first = n == 0 and start > 0
                        ctx.run_steps(steps, n, top=True, start=start if n == 0 else 0, skip_first_delay=first)
                    n += 1
            except StopMacro:
                pass
            except Exception as e:  # report, never crash the app
                error = {"msg": str(e) or repr(e), "step": getattr(e, "node", ctx.top_i)}
                logging.getLogger("wma").exception("playback failed")
                try:
                    error["shot"] = save_failure(error, name)
                    logging.getLogger("wma").warning(f"Failure screenshot saved: {error['shot']}")
                except Exception:
                    logging.getLogger("wma").exception("couldn't save the failure screenshot")
            finally:
                for k in list(ctx.held_keys):
                    try:
                        IN.key(k, False)
                    except Exception:
                        pass
                for b in list(ctx.held_buttons):
                    try:
                        IN.button(b, False)
                    except Exception:
                        pass
                for fn in list(ctx.cleanup.values()):
                    try:
                        fn()
                    except Exception:
                        pass
                if graph:
                    try:
                        from .graph import keep_vars
                        keep_vars(graph, ctx)
                    except Exception:
                        logging.getLogger("wma").exception("couldn't save remembered variables")
                gc.unfreeze()
                ctypes.windll.winmm.timeEndPeriod(1)
                ui["end"] = True
                ui["ev"].set()
                if on_done:
                    on_done(error)

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return True

    def pause(self, on=True):
        if self.ctx:
            self.ctx.single = False
            self.ctx.gate.clear() if on else self.ctx.gate.set()

    def step_once(self):
        if self.ctx:
            self.ctx.single = True
            self.ctx.gate.set()

    def stop(self):
        if self.ctx:
            self.ctx.gate.set()
            self.ctx.stop.set()
