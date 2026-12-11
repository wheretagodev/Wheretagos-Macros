"""Records real mouse/keyboard input and compiles it into clean, editable steps.

Raw events -> smart steps:
  press+release in place      -> click (double clicks merge into count=2)
  press, move, release         -> click & drag to (with the real path, simplified)
  key press / release          -> key down / key up (auto-repeat ignored)
  wheel ticks close together   -> one scroll step
  free mouse motion (optional) -> move to (with path)
  motion while a game locks the cursor (Roblox right-drag, shift lock, first person)
                               -> turn camera (relative, from Raw Input)
Injected input (our own playback) is never recorded.
"""
import math
import threading
import time

from pynput import mouse

from .inputs import key_to_str
from .rawmouse import RawMouse
from .windows import window_at

CLICK_RADIUS = 6       # px a click may wobble and still be a click
CLICK_TIME = 0.45      # s a click may be held
DOUBLE_TIME = 0.35     # s between clicks to merge into a double click
TURN_MIN = 30          # raw px of motion before a locked-cursor drag counts as a camera turn
TURN_CHUNK = 0.02      # s per recorded turn chunk (50 Hz is smooth and keeps macros small)


def _inj_mouse(msg, data):
    return not (data.flags & 0x01)


def _simplify(pts, eps=2.0):
    """Ramer–Douglas–Peucker: keep the shape, drop redundant points. Points are (x, y, ...): extra
    items (the time) ride along with the points that are kept."""
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0][:2], pts[-1][:2]
    dx, dy = x2 - x1, y2 - y1
    norm = math.hypot(dx, dy) or 1
    far, idx = 0, 0
    for i, p in enumerate(pts[1:-1], 1):
        x, y = p[0], p[1]
        d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / norm
        if d > far:
            far, idx = d, i
    if far <= eps:
        return [pts[0], pts[-1]]
    return _simplify(pts[: idx + 1], eps)[:-1] + _simplify(pts[idx:], eps)


class Recorder:
    def __init__(self, ignore_keys=()):
        self.ignore_keys = set(ignore_keys)
        self.recording = False
        self.raw = []
        self._mouse = None
        self._down_keys = set()
        self._lock = threading.Lock()
        self.record_moves = False
        self.on_event = None   # optional live callback(count)
        self.ignore_rect = None  # (x1, y1, x2, y2): clicks here aren't recorded (our overlay)
        self.anchor = True       # remember which window each click landed in
        self.listen = {"keys": True, "clicks": True, "moves": False}  # what this recording captures

    # ---- lifecycle ----
    def start(self, record_moves=False, keys=True, clicks=True):
        self.raw, self._down_keys = [], set()
        self.record_moves = record_moves
        self.listen = {"keys": keys, "clicks": clicks, "moves": record_moves}
        self.t0 = time.perf_counter()
        self.recording = True
        self._mouse = mouse.Listener(
            on_move=self._on_move, on_click=self._on_click, on_scroll=self._on_scroll,
            win32_event_filter=_inj_mouse)
        self._mouse.start()
        try:
            self._raw = RawMouse(self._on_rel)
            self._raw.start()
        except Exception:
            self._raw = None

    def stop(self, merge_taps=False):
        self.recording = False
        if self._mouse:
            self._mouse.stop()
            self._mouse = None
        if getattr(self, "_raw", None):
            self._raw.stop()
            self._raw = None
        steps = compile_steps(self.raw, self.record_moves)
        return merge_key_taps(steps) if merge_taps else steps

    # ---- raw capture ----
    def _add(self, *ev):
        with self._lock:
            self.raw.append((time.perf_counter() - self.t0, *ev))
        if self.on_event and ev[0] != "move":
            self.on_event(len(self.raw))

    def _on_move(self, x, y):
        # moves are also needed for drag paths, so they're captured whenever clicks are
        if self.recording and (self.listen["moves"] or self.listen["clicks"]):
            self._add("move", int(x), int(y))

    def _on_rel(self, dx, dy):
        if not (self.recording and (self.listen["moves"] or self.listen["clicks"])):
            return
        t = time.perf_counter() - self.t0
        with self._lock:  # merge bursts (1000 Hz mice) into one event per ~8 ms
            last = self.raw[-1] if self.raw else None
            if last and last[1] == "rel" and t - last[0] < 0.008:
                self.raw[-1] = (last[0], "rel", last[2] + dx, last[3] + dy)
            else:
                self.raw.append((t, "rel", dx, dy))

    def _on_click(self, x, y, button, pressed):
        r = self.ignore_rect
        if r and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            return
        if self.recording and self.listen["clicks"]:
            win = window_at(x, y) if pressed and self.anchor else None
            self._add("down" if pressed else "up", int(x), int(y), button.name, win)

    def _on_scroll(self, x, y, dx, dy):
        if self.recording and self.listen["clicks"]:
            self._add("scroll", int(x), int(y), dx, dy)

    # called by the shared keyboard hook
    def key(self, key, pressed):
        if not self.recording or not self.listen["keys"]:
            return
        k = key_to_str(key)
        if k in self.ignore_keys:
            return
        if pressed:
            if k in self._down_keys:
                return  # auto-repeat
            self._down_keys.add(k)
            self._add("kdown", k)
        else:
            self._down_keys.discard(k)
            self._add("kup", k)


def _timed(pts, t0, t1):
    """[(x, y, t)] -> [[x, y, share of the step's time]]: playback keeps the hand's speed-up and slow-down."""
    span = max(t1 - t0, 1e-6)
    return [[x, y, round(min(max((t - t0) / span, 0), 1), 3)] for x, y, t in pts]


def compile_steps(raw, record_moves=False):
    steps = []          # each: dict with internal "_t" (start) and "_end"
    press = None        # pending mouse press
    trail = []          # free motion since last step

    def emit(step, t, end=None):
        step["_t"], step["_end"] = t, end if end is not None else t
        steps.append(step)

    rel = []            # raw (t, dx, dy) since the last step / during the press

    def locked(points, origin, min_reach=TURN_MIN):
        """The pointer barely moved but the mouse did: a game held the cursor (camera turn)."""
        if not rel:
            return False
        cx = cy = reach = 0
        for _, dx, dy in rel:
            cx, cy = cx + dx, cy + dy
            reach = max(reach, math.hypot(cx, cy))
        ox, oy = origin
        spread = max((math.hypot(p[0] - ox, p[1] - oy) for p in points), default=0)
        return reach >= min_reach and spread < reach * 0.15

    def turn_step(t0, t1, button):
        chunks = {}
        for t, dx, dy in rel:
            c = chunks.setdefault(int((t - t0) / TURN_CHUNK), [0, 0])
            c[0] += dx
            c[1] += dy
        n = max(chunks) + 1 if chunks else 1
        path = [chunks.get(i, [0, 0]) for i in range(n)]
        return {"type": "turn", "dx": sum(p[0] for p in path), "dy": sum(p[1] for p in path),
                "button": button, "duration": round(max(t1 - t0, n * TURN_CHUNK) * 1000), "path": path}

    def flush_trail():
        nonlocal trail, rel
        pts = [(x, y) for _, x, y in trail]
        if record_moves and locked(pts, pts[0] if pts else (0, 0)):
            t0 = min(rel[0][0], trail[0][0]) if trail else rel[0][0]
            t1 = max(rel[-1][0], trail[-1][0]) if trail else rel[-1][0]
            emit(turn_step(t0, t1, "none"), t0, t1)
            trail, rel = [], []
            return
        if record_moves and locked(pts, pts[0] if pts else (0, 0), 1):
            # held pointer, too little motion for a turn: a "move to" here would make the
            # camera jump on playback, so drop it
            trail, rel = [], []
            return
        rel = []
        if record_moves and len(trail) > 1:
            t0, t1 = trail[0][0], trail[-1][0]
            pts = _simplify([(x, y, t) for t, x, y in trail])
            emit({"type": "move", "x": pts[-1][0], "y": pts[-1][1],
                  "duration": round((t1 - t0) * 1000), "path": _timed(pts[1:-1], t0, t1)}, t0, t1)
        trail = []

    for ev in raw:
        t, kind = ev[0], ev[1]
        if kind == "rel":
            rel.append((t, ev[2], ev[3]))
        elif kind == "move":
            if press:
                press["path"].append((ev[2], ev[3], t))
            else:
                trail.append((t, ev[2], ev[3]))
        elif kind == "down":
            flush_trail()
            rel = []
            press = {"t": t, "x": ev[2], "y": ev[3], "button": ev[4], "path": [], "win": ev[5] if len(ev) > 5 else None}
        elif kind == "up" and press:
            x, y = ev[2], ev[3]
            moved = math.hypot(x - press["x"], y - press["y"])
            held = t - press["t"]
            if press["button"] in ("right", "left", "middle") and locked(
                    press["path"] + [(x, y)], (press["x"], press["y"])):
                emit(turn_step(press["t"], t, press["button"]), press["t"], t)
            elif moved <= CLICK_RADIUS and held <= CLICK_TIME:
                last = steps[-1] if steps else None
                if (last and last["type"] == "click" and last["button"] == press["button"]
                        and press["t"] - last["_end"] <= DOUBLE_TIME
                        and math.hypot(last["x"] - press["x"], last["y"] - press["y"]) <= CLICK_RADIUS):
                    last["count"] += 1
                    last["_end"] = t
                else:
                    emit({"type": "click", "x": press["x"], "y": press["y"],
                          "button": press["button"], "count": 1, "win": press["win"]}, press["t"], t)
            else:
                pts = _simplify([(press["x"], press["y"], press["t"])] + press["path"] + [(x, y, t)])
                emit({"type": "drag", "x1": press["x"], "y1": press["y"], "x": x, "y": y,
                      "button": press["button"], "duration": round(held * 1000),
                      "path": _timed(pts[1:-1], press["t"], t), "win": press["win"]}, press["t"], t)
            press = None
            rel = []
        elif kind == "scroll":
            flush_trail()
            last = steps[-1] if steps else None
            if (last and last["type"] == "scroll" and t - last["_end"] < 0.3
                    and abs(last["x"] - ev[2]) < 20 and abs(last["y"] - ev[3]) < 20):
                last["dy"] += ev[5]
                last["_end"] = t
            else:
                emit({"type": "scroll", "x": ev[2], "y": ev[3], "dy": ev[5]}, t)
        elif kind in ("kdown", "kup"):
            if not press:
                flush_trail()
            emit({"type": "key_down" if kind == "kdown" else "key_up", "key": ev[2]}, t)
    flush_trail()

    # delays: time between the end of one step and the start of the next
    prev_end = 0.0
    for s in steps:
        s["delay"] = max(0, round((s["_t"] - prev_end) * 1000))
        prev_end = s.pop("_end")
        s.pop("_t")
        if s.get("win", 0) is None:
            s.pop("win")
        if "path" in s:
            if not s["path"]:
                s.pop("path")
            else:
                s["path"] = [list(p) for p in s["path"]]
    if steps:
        steps[0]["delay"] = min(steps[0]["delay"], 300)  # don't keep the reaction time
    return steps


def merge_key_taps(steps):
    """key down X immediately followed by key up X  ->  one 'Key press' step."""
    out = []
    for s in steps:
        prev = out[-1] if out else None
        if (s["type"] == "key_up" and prev and prev["type"] == "key_down" and prev["key"] == s["key"]):
            out[-1] = {"type": "key_tap", "key": s["key"], "hold": s["delay"], "delay": prev["delay"]}
        else:
            out.append(s)
    return out


def cap_waits(steps, max_ms):
    """Shorten any pause longer than max_ms (people pause to think; macros needn't)."""
    if max_ms:
        for st in steps:
            if st.get("delay", 0) > max_ms:
                st["delay"] = max_ms
    return steps


def only(steps, what):
    """Keep only mouse or only keyboard steps ('both' keeps all). Waits of dropped steps carry over."""
    if what not in ("mouse", "keyboard"):
        return steps
    keep_kb = what == "keyboard"
    out, carry = [], 0
    for st in steps:
        is_kb = st["type"].startswith("key_")
        if is_kb == keep_kb:
            st["delay"] = st.get("delay", 0) + carry
            carry = 0
            out.append(st)
        else:
            carry += st.get("delay", 0) + st.get("duration", 0)
    return out
