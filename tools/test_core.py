"""Headless regression tests. Run: .venv\\Scripts\\python tools\\test_core.py
Uses only harmless input (Wait steps, cursor moves), never clicks or types."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pynput.keyboard import Key, KeyCode  # noqa: E402

import app  # noqa: E402
from core.recorder import compile_steps  # noqa: E402

fails = 0


def check(name, cond):
    global fails
    print(("  ok  " if cond else "  FAIL") + "  " + name)
    fails += 0 if cond else 1


def wait_idle(api, t=3):
    end = time.time() + t
    while api._player.playing and time.time() < end:
        time.sleep(0.01)


print("recorder")
s = compile_steps([(0.5, "down", 100, 100, "left"), (0.55, "up", 101, 100, "left"),
                   (0.7, "down", 101, 100, "left"), (0.75, "up", 101, 100, "left")])
check("double click merges", len(s) == 1 and s[0]["count"] == 2)
s = compile_steps([(0, "down", 0, 0, "left"), (0.1, "move", 50, 50), (0.3, "up", 300, 0, "left")])
check("drag detected", s[0]["type"] == "drag" and s[0]["x"] == 300)
s = compile_steps([(0, "move", 1, 1), (0.1, "move", 9, 9), (0.2, "kdown", "a"), (0.3, "move", 50, 50), (0.4, "move", 80, 80)], True)
check("move/key ordering", [x["type"] for x in s] == ["move", "key_down", "move"])

from core.recorder import merge_key_taps  # noqa: E402
m2 = merge_key_taps([{"type": "key_down", "key": "a", "delay": 5}, {"type": "key_up", "key": "a", "delay": 40},
                     {"type": "key_down", "key": "ctrl_l", "delay": 9}, {"type": "key_down", "key": "c", "delay": 9},
                     {"type": "key_up", "key": "c", "delay": 30}, {"type": "key_up", "key": "ctrl_l", "delay": 9}])
check("merge taps: a → tap, ctrl held around c", [x["type"] for x in m2] == ["key_tap", "key_down", "key_tap", "key_up"] and m2[0]["hold"] == 40)
from core.recorder import Recorder  # noqa: E402
_r = Recorder(); _r.ignore_rect = (0, 0, 100, 50); _r.recording = True; _r.t0 = 0
_r._on_click(50, 20, __import__("pynput").mouse.Button.left, True); _r._on_click(500, 500, __import__("pynput").mouse.Button.left, True)
check("clicks on overlay ignored", len(_r.raw) == 1)

from core.recorder import cap_waits, only  # noqa: E402
_rs = [{"type": "click", "delay": 100, "x": 0, "y": 0}, {"type": "key_down", "key": "a", "delay": 5000},
       {"type": "drag", "delay": 50, "duration": 300}, {"type": "key_up", "key": "a", "delay": 20}]
check("cap waits", [x["delay"] for x in cap_waits([dict(x) for x in _rs], 1000)] == [100, 1000, 50, 20])
_ok = only([dict(x) for x in _rs], "keyboard")
check("keyboard-only keeps timing of dropped steps", [x["type"] for x in _ok] == ["key_down", "key_up"] and _ok[0]["delay"] == 5100 and _ok[1]["delay"] == 370)
check("mouse-only", [x["type"] for x in only([dict(x) for x in _rs], "mouse")] == ["click", "drag"])

# camera turns: the game holds the pointer at (500, 400) while the mouse moves 200 px right
_rl = [(0, "down", 500, 400, "right", None)] + [(0.01 * i, "rel", 10, -1) for i in range(1, 21)] +       [(0.01 * i + 0.001, "move", 502, 400) for i in range(1, 21)] + [(0.25, "up", 500, 400, "right")]
_rl.sort(key=lambda e: e[0])
s = compile_steps(_rl)
check("locked right-drag becomes a camera turn", len(s) == 1 and s[0]["type"] == "turn" and s[0]["dx"] == 200
      and s[0]["dy"] == -20 and s[0]["button"] == "right" and sum(p[0] for p in s[0]["path"]) == 200)
_rd = [(0, "down", 500, 400, "right", None)] + [(0.01 * i, "rel", 10, 0) for i in range(1, 21)] +       [(0.01 * i + 0.001, "move", 500 + 10 * i, 400) for i in range(1, 21)] + [(0.25, "up", 700, 400, "right")]
_rd.sort(key=lambda e: e[0])
check("normal right-drag stays a drag", compile_steps(_rd)[0]["type"] == "drag")
_fp = [(0.01 * i, "rel", 0, 8) for i in range(1, 11)] + [(0.01 * i + 0.001, "move", 960, 540) for i in range(1, 11)] + [(0.3, "kdown", "w")]
_fp.sort(key=lambda e: e[0])
s = compile_steps(_fp, True)
check("first-person motion becomes a turn (no button)", [x["type"] for x in s] == ["turn", "key_down"] and s[0]["button"] == "none" and s[0]["dy"] == 80)
check("…but not when movement isn't recorded", [x["type"] for x in compile_steps(_fp)] == ["key_down"])
# small motion while the game holds the pointer at the centre: no "move to" (it flicks the camera on playback)
_hl = [(0.01, "rel", 4, 2), (0.011, "move", 961, 540), (0.02, "rel", 3, 1), (0.021, "move", 960, 540), (0.3, "kdown", "w")]
check("held-pointer wobble is not recorded as a move", [x["type"] for x in compile_steps(_hl, True)] == ["key_down"])
_fm = [(0.01, "rel", 5, 0), (0.011, "move", 505, 400), (0.02, "rel", 5, 0), (0.021, "move", 510, 400), (0.3, "kdown", "w")]
check("small free move is still a move", [x["type"] for x in compile_steps(_fm, True)] == ["move", "key_down"])
import core.inputs as _IN0  # noqa: E402
check("cursor_locked is False on a normal desktop", _IN0.cursor_locked() is False)
import core.inputs as _IN  # noqa: E402
_mv = []
_orig = _IN.move_by
_IN.move_by = lambda dx, dy: _mv.append((dx, dy))
import threading as _th  # noqa: E402
_IN.turn(300, -50, 0.05, _th.Event())
check("turn spreads motion and lands exactly", sum(a for a, _ in _mv) == 300 and sum(b for _, b in _mv) == -50 and len(_mv) > 3)
_mv.clear(); _IN.turn(15, 5, 0.0, _th.Event(), [[5, 0], [0, 0], [10, 5]])
check("turn replays a recorded path", _mv == [(5, 0), (10, 5)])
_mv.clear(); _IN.turn(30, 0, 0.0, _th.Event(), [[5, 0], [10, 5]])
check("edited turn ignores the stale path", sum(a for a, _ in _mv) == 30 and sum(b for _, b in _mv) == 0)
_IN.move_by = _orig
from core.rawmouse import RawMouse  # noqa: E402
_rm = RawMouse(lambda dx, dy: None); _rm.start(); _ok_tid = bool(_rm._tid); _rm.stop()
check("raw mouse listener starts and stops", _ok_tid and _rm._thread is None)

from core.picker import Picker as _Pk, u32 as _pu  # noqa: E402
_pk = _Pk()
threading_ = __import__("threading")
threading_.Timer(0.3, lambda: (_pu.PostMessageW(_pk.hwnd, 0x201, 1, 0), _pu.PostMessageW(_pk.hwnd, 0x202, 0, 0))).start()
_pp = _pk.pick(5)
check("pick catches a click and returns where it was", isinstance(_pp, list) and len(_pp) == 2)
_pk = _Pk(); threading_.Timer(0.3, lambda: _pu.PostMessageW(_pk.hwnd, 0x100, 0x1B, 0)).start()
check("Esc cancels a pick", _pk.pick(5) is None)

print("timing")
import core.player as _pl  # noqa: E402
_tt = []
_orig_tap = _IN.tap
_IN.tap = lambda name, hold=0.0, stop=None: (_tt.append(time.perf_counter()), _IN.sleep(hold, stop))
_p = _pl.Player(); _p.play([{"type": "key_tap", "key": "f", "hold": 10, "delay": 20} for _ in range(60)],
                           on_step=lambda i, n: time.sleep(0.01)); _p.thread.join()
_drift = (_tt[-1] - _tt[0]) * 1000 - 59 * 30
check(f"60 steps don't drift even with a slow UI (< 3 ms, got {_drift:+.2f})", abs(_drift) < 3)
_pc, _t0 = _IN.Pacer(_th.Event()), time.perf_counter()
for _ in range(50):
    time.sleep(0.002)   # work done each tick (moving the cursor, clicking) must not slow the rate
    _pc.wait(0.005)
_el = (time.perf_counter() - _t0) * 1000
check(f"pacer keeps a fixed schedule despite per-tick work (250 ms, got {_el:.1f})", abs(_el - 250) < 5)

print("node graph")
from core import graph as _G, flow as _FL  # noqa: E402
from core.registry import ActionType as _AT, registry as _reg  # noqa: E402
_log = []
_reg.add(_AT("t_rec", "rec", "dot", "Test", lambda st, c: _log.append((st.get("tag"), st.get("n"), time.perf_counter())),
             [{"key": "tag", "type": "text", "default": ""}, {"key": "n", "type": "number", "default": 0}]))
def _nf(st, c):
    raise _FL.NotFound("nope")
_reg.add(_AT("t_nf", "nf", "dot", "Test", _nf, [{"key": "on_fail", "type": "select", "default": "stop", "options": ["stop"]}]))
def _n(i, t, **kw):
    return {"id": i, "type": t, "pos": [0, 0], "delay": 0, **kw}
def _w(a, ap, b, bp="in"):
    return {"from": [a, ap], "to": [b, bp]}
def _play(g):
    _log.clear(); err = {}
    _p = _pl.Player(); _p.play([], graph=g, on_done=lambda e: err.update(e=e)); _p.thread.join()
    return err.get("e")
# chain + value wire (Math 2+3 into n)
_g = {"nodes": [_n("s", "start"), _n("a", "t_rec", tag="a"), _n("m", "val_math", a=2, op="+", b=3), _n("b", "t_rec", tag="b")],
      "wires": [_w("s", "out", "a"), _w("a", "out", "b"), _w("m", "value", "b", "n")]}
check("graph runs a chain in order", _play(_g) is None and [x[0] for x in _log] == ["a", "b"])
check("value wire fills a field (2 + 3 = 5)", _log[1][1] == 5)
# decision yes/no
_g = {"nodes": [_n("s", "start"), _n("d", "decision", a="7", op=">", b="5"), _n("y", "t_rec", tag="yes"), _n("no", "t_rec", tag="no")],
      "wires": [_w("s", "out", "d"), _w("d", "yes", "y"), _w("d", "no", "no")]}
_play(_g); _r1 = [x[0] for x in _log]
_g["nodes"][1]["a"] = "3"; _play(_g)
check("decision takes the Yes / No wire", _r1 == ["yes"] and [x[0] for x in _log] == ["no"])
# fan-out runs in parallel
_g = {"nodes": [_n("s", "start"), _n("a", "t_rec", tag="a", delay=0), _n("b", "t_rec", tag="b", delay=0),
                _n("a2", "t_rec", tag="a2", delay=200), _n("b2", "t_rec", tag="b2", delay=200)],
      "wires": [_w("s", "out", "a"), _w("s", "out", "b"), _w("a", "out", "a2"), _w("b", "out", "b2")]}
_t0 = time.perf_counter(); _play(_g); _el = time.perf_counter() - _t0
check("a split signal runs both branches at once", sorted(x[0] for x in _log) == ["a", "a2", "b", "b2"] and _el < 0.35)
# repeat
_g = {"nodes": [_n("s", "start"), _n("r", "repeat", times=3), _n("x", "t_rec", tag="x"), _n("e", "t_rec", tag="end")],
      "wires": [_w("s", "out", "r"), _w("r", "loop", "x"), _w("r", "out", "e")]}
_play(_g)
check("Repeat runs its Loop branch N times, then Done", [x[0] for x in _log] == ["x", "x", "x", "end"])
# not found
_g = {"nodes": [_n("s", "start"), _n("f", "t_nf"), _n("k", "t_rec", tag="missing")],
      "wires": [_w("s", "out", "f"), _w("f", "no", "k")]}
check("Not found takes its wire", _play(_g) is None and [x[0] for x in _log] == ["missing"])
_g["wires"].pop()
_e = _play(_g)
check("unwired Not found stops with the error on that block", _e and _e["step"] == "f" and "nope" in _e["msg"])
# two starts side by side
_g = {"nodes": [_n("s1", "start"), _n("s2", "start"), _n("a", "t_rec", tag="a", delay=150), _n("b", "t_rec", tag="b", delay=150)],
      "wires": [_w("s1", "out", "a"), _w("s2", "out", "b")]}
_t0 = time.perf_counter(); _play(_g); _el = time.perf_counter() - _t0
check("two Start blocks run side by side", sorted(x[0] for x in _log) == ["a", "b"] and _el < 0.28)
_g = {"nodes": [_n("a", "t_rec")], "wires": []}
check("no Start block: clear error", "Start" in (_play(_g) or {}).get("msg", ""))
# v2.8 blocks
_tags = lambda: [x[0] for x in _log]
_g = {"nodes": [_n("s", "start"), _n("g", "group", steps=[{"type": "t_rec", "tag": "g1", "delay": 0}, {"type": "repeat", "start": 1, "end": 1, "times": 1, "delay": 0},
                                                        {"type": "t_rec", "tag": "g2", "delay": 0}]), _n("e", "t_rec", tag="end")],
      "wires": [_w("s", "out", "g"), _w("g", "out", "e")]}
check("Step list block plays its own list (Repeat inside works), then Next", _play(_g) is None and _tags() == ["g1", "g1", "g2", "end"])
_g = {"nodes": [_n("s", "start"), _n("c", "val_compare", a="4", op=">", b="3"), _n("t", "val_not", a="no"), _n("&", "val_and"),
                _n("i", "if"), _n("y", "t_rec", tag="yes"), _n("no", "t_rec", tag="no")],
      "wires": [_w("s", "out", "i"), _w("c", "value", "&", "a"), _w("t", "value", "&", "b"), _w("&", "value", "i", "cond"),
                _w("i", "yes", "y"), _w("i", "no", "no")]}
_play(_g); _r1 = _tags(); _g["nodes"][1]["a"] = "2"; _play(_g)
check("If with Compare + Not + And wired in takes Yes / No", _r1 == ["yes"] and _tags() == ["no"])
_g = {"nodes": [_n("s", "start"), _n("f", "for", name="k", **{"from": 3, "to": 1, "by": 1}), _n("x", "t_rec", tag="x"), _n("e", "t_rec", tag="end")],
      "wires": [_w("s", "out", "f"), _w("f", "loop", "x"), _w("f", "i", "x", "n"), _w("f", "out", "e")]}
_play(_g)
check("For counts 3, 2, 1 into a wired field, then Done", _tags() == ["x", "x", "x", "end"] and [x[1] for x in _log[:3]] == [3, 2, 1])
_g = {"nodes": [_n("s", "start"), _n("f", "for", name="k", **{"from": 1, "to": 10}), _n("x", "t_rec", tag="x"),
                _n("c", "val_compare", a="{k}", op=">=", b="3"), _n("i", "if"), _n("b", "break"), _n("e", "t_rec", tag="end")],
      "wires": [_w("s", "out", "f"), _w("f", "loop", "x"), _w("x", "out", "i"), _w("c", "value", "i", "cond"), _w("i", "yes", "b"), _w("f", "out", "e")]}
check("Break exits the loop and carries on from Done", _play(_g) is None and _tags() == ["x", "x", "x", "end"])
_g["nodes"][5]["do"] = "stop the macro"; _play(_g)
check("Break can stop the macro instead", _tags() == ["x", "x", "x"])
_reg.add(_AT("t_inc", "inc", "dot", "Test", lambda st, c: c.vars.__setitem__("n", c.vars.get("n", 0) + 1), []))
_g = {"nodes": [_n("s", "start"), _n("set", "t_inc"), _n("w", "while"), _n("c", "val_compare", a="{n}", op="<", b="4"),
                _n("inc", "t_inc"), _n("x", "t_rec", tag="x"), _n("e", "t_rec", tag="end")],
      "wires": [_w("s", "out", "set"), _w("set", "out", "w"), _w("c", "value", "w", "cond"), _w("w", "loop", "x"), _w("x", "out", "inc"), _w("w", "out", "e")]}
_e = _play(_g)
check(f"While re-checks its wired condition each round {_tags()} {_e}", _e is None and _tags() == ["x"] * 3 + ["end"])
_g = {"nodes": [_n("s", "start"), _n("w", "while", mode="until yes", cond="no", max=5), _n("x", "t_rec", tag="x")],
      "wires": [_w("s", "out", "w"), _w("w", "loop", "x")]}
_play(_g)
check("While stops at its round limit", _tags() == ["x"] * 5)
# v3.0 Variable blocks: reset vs remember between plays, Change variable feeds a field
import tempfile as _tf3
_G.VARS_FILE = Path(_tf3.mkdtemp()) / "vars.json"
_g = {"nodes": [_n("s", "start"), _n("v", "val_var", name="money", start="10", keep="remember"), _n("c", "var_change", name="money", op="add", value="5"),
                _n("x", "t_rec", tag="x")],
      "wires": [_w("s", "out", "c"), _w("c", "out", "x"), _w("v", "value", "x", "n")]}
_play(_g); _a = _log[0][1]; _play(_g)
check(f"remembered variable keeps counting between plays ({_a}, {_log[0][1]})", _a == 15 and _log[0][1] == 20)
_g["nodes"][1]["keep"] = "reset"; _play(_g)
check("reset variable starts over each play", _log[0][1] == 15)
_g["nodes"][2].update(op="set to", value="{money} coins"); _g["wires"].append(_w("v", "value", "x", "tag")); _play(_g)
check(f"Change variable can set text ({_log[0][0]!r})", _log[0][0] == "10 coins")
_g["wires"].pop()
_g["nodes"][2].update(op="divide by", value="abc")
check("Change variable: bad number is a clear error", "isn't a number" in (_play(_g) or {}).get("msg", ""))
# v3.0 empty coordinates = where the mouse is
from core import actions as _ACT, inputs as _IN3
_mv = []; _old_mt, _old_cl, _old_cur = _IN3.move_to, _IN3.click, _IN3.cursor
_IN3.move_to = lambda x, y: _mv.append((x, y)); _IN3.click = lambda b: None; _IN3.cursor = lambda: (321, 654)
_ACT.run_click({"type": "click", "x": None, "y": 40, "count": 1}, _pl.PlayContext())
_ACT.run_click({"type": "click", "x": "", "y": None, "count": 1}, _pl.PlayContext())
_IN3.move_to, _IN3.click, _IN3.cursor = _old_mt, _old_cl, _old_cur
check(f"empty X/Y click where the mouse is {_mv}", _mv == [(321, 40), (321, 654)])
check("humanize leaves empty points alone", _pl.humanize({"x": None, "y": None, "delay": 0}, {"position": 5})["x"] is None)
# v2.10 Wait until: another branch counts up, the wait lets go once {n} >= 3
_g = {"nodes": [_n("s", "start"), _n("s2", "start"), _n("i1", "t_inc", delay=80), _n("i2", "t_inc", delay=80), _n("i3", "t_inc", delay=80),
                _n("u", "wait_until", every=20), _n("c", "val_compare", a="{n}", op=">=", b="3"), _n("x", "t_rec", tag="ready")],
      "wires": [_w("s", "out", "u"), _w("c", "value", "u", "cond"), _w("u", "out", "x"), _w("s2", "out", "i1"), _w("i1", "out", "i2"), _w("i2", "out", "i3")]}
_t0 = time.perf_counter(); _e = _play(_g); _el = time.perf_counter() - _t0
check(f"Wait until waits for its wired Yes ({_el:.2f}s)", _e is None and _tags() == ["ready"] and 0.2 < _el < 0.6)
_g = {"nodes": [_n("s", "start"), _n("u", "wait_until", cond="no", timeout=0.2, every=20), _n("x", "t_rec", tag="late")],
      "wires": [_w("s", "out", "u"), _w("u", "no", "x")]}
check("Wait until takes Timed out after its limit", _play(_g) is None and _tags() == ["late"])
_g["wires"].pop()
check("unwired Timed out stops with a clear error", "never became yes" in (_play(_g) or {}).get("msg", ""))
# list <-> graph
def _rows(tags, **extra):
    return [{"type": "t_rec", "tag": t, "delay": 0} if isinstance(t, str) else t for t in tags]
def _same(steps):
    """the list player and the converted graph do the same things in the same order"""
    _log.clear(); _p = _pl.Player(); _p.play(steps); _p.thread.join(); a = [x[0] for x in _log]
    _play(_G.from_steps(steps)); b = [x[0] for x in _log]
    return a == b and a, (a, b)
_ok1, _d1 = _same(_rows(["a", {"type": "repeat", "start": 3, "end": 4, "times": 2, "delay": 0}, "b", "c", "d"]))
check(f"Repeat (block after it) converts to a Loop wire {_d1[0]}", _ok1)
_ok2, _d2 = _same(_rows(["a", "b", {"type": "repeat", "start": 1, "end": 2, "times": 2, "delay": 0}, "c"]))
check(f"Repeat (block before it) converts via a looped copy {_d2[0]}", _ok2)
_ok3, _d3 = _same(_rows(["a", {"type": "w_ifvar", "name": "nope", "op": "is empty", "value": "", "yes_do": "skip next step", "no_do": "continue", "delay": 0}, "skipped", "c"]))
check("If skip converts and runs the same", _ok3)
_br = _G.from_steps([{"type": "w_ifvar", "name": "x", "op": "is", "value": "1", "yes_do": "continue", "no_do": "skip next step", "delay": 0},
                     {"type": "wait", "delay": 1}, {"type": "wait", "delay": 2}])
_ws = {(w["from"][0], w["from"][1]): w["to"][0] for w in _br["wires"]}
check("If step converts to Yes/No wires", _ws[("n1", "yes")] == "n2" and _ws[("n1", "no")] == "n3")
_IN.tap = _orig_tap

print("humanize")
from core.player import humanize  # noqa: E402
base = {"type": "drag", "x1": 100, "y1": 100, "x": 500, "y": 500, "delay": 1000, "duration": 200}
runs = [humanize(base, {"timing": 20, "position": 5}) for _ in range(2000)]
check("delay within ±20%", all(800 <= r["delay"] <= 1200 for r in runs))
check("positions within ±5px", all(abs(r["x"] - 500) <= 5 and abs(r["y1"] - 100) <= 5 for r in runs))
check("actually varies", len({r["x"] for r in runs}) > 3 and len({round(r["delay"]) for r in runs}) > 50)
check("original untouched", base["x"] == 500 and base["delay"] == 1000)

print("gaming dlc")
from pynput import keyboard  # noqa: E402
from core import dlc as _dlc  # noqa: E402
from core.player import Player  # noqa: E402
_dlc.load("gaming")
hits = []
_l = keyboard.Listener(on_press=lambda k: hits.append(1) if k == keyboard.Key.f24 or getattr(k, "vk", None) == 135 else None)
_l.start(); time.sleep(0.2)
_p = Player()
_p.play([{"type": "g_spam", "key": "f24", "rate": 40, "count": 0, "seconds": 0.5, "jitter": 0, "delay": 0}]); _p.thread.join(); time.sleep(0.05)
check(f"spam for 0.5 s at 40/s is exactly 20 (got {len(hits)})", len(hits) == 20)
hits.clear()
_p.play([{"type": "g_combo", "keys": "f24 f24 f24", "gap": 20, "hold": 5, "delay": 0}]); _p.thread.join(); time.sleep(0.05)
check("combo sends each key", len(hits) == 3)
_l.stop()

print("workflow dlc")
_dlc.load("workflow")
from core import registry as _reg  # noqa: E402
_count = {"n": 0}
_reg.registry.add(_reg.ActionType("t_count", "count", "", "Test", lambda s, c: _count.__setitem__("n", _count["n"] + 1)))
_p = Player()
_p.play([{"type": "w_label", "label": "top"}, {"type": "t_count"},
         {"type": "w_goto", "label": "top", "times": 4}]); _p.thread.join()
check("go-to label repeats N extra times (5 total)", _count["n"] == 5)
_count["n"] = 0
_p.play([{"type": "t_count"}, {"type": "w_stop"}, {"type": "t_count"}], loops=3); _p.thread.join()
check("stop step ends playback", _count["n"] == 1)
_count["n"] = 0
_p.load_macro = lambda mid: {"steps": [{"type": "t_count"}, {"type": "t_count"}]}
_p.play([{"type": "w_macro", "macro": "x", "times": 3}]); _p.thread.join()
check("run macro nests (2 steps × 3)", _count["n"] == 6)
_err = {}
_p.load_macro = lambda mid: {"steps": [{"type": "w_macro", "macro": "x"}]}
_p.play([{"type": "w_macro", "macro": "x"}], on_done=lambda e: _err.__setitem__("e", e)); _p.thread.join()
check("infinite recursion is caught", "too deep" in str(_err.get("e") or ""))
_count["n"] = 0
_p.play([{"type": "w_label", "label": "a"}, {"type": "t_count"}, {"type": "w_goto", "label": "a", "times": 1}], loops=2); _p.thread.join()
check("loop counters reset each run (2×2)", _count["n"] == 4)

print("play from / errors")
_seen = []
_reg.registry.add(_reg.ActionType("t_mark", "mark", "", "Test", lambda s, c: _seen.append(s["n"])))
_p = Player()
_p.play([{"type": "t_mark", "n": i, "delay": 0} for i in range(5)], loops=2, start=3); _p.thread.join()
check("start index used on first loop only", _seen == [3, 4, 0, 1, 2, 3, 4])
_err = {}
_p.play([{"type": "t_mark", "n": 0}, {"type": "w_goto", "label": "missing", "times": 1}],
        on_done=lambda e: _err.__setitem__("e", e)); _p.thread.join()
check("error reports failing step index", isinstance(_err["e"], dict) and _err["e"]["step"] == 1 and "missing" in _err["e"]["msg"])

print("variables & templates")
from core.player import PlayContext  # noqa: E402
_c = PlayContext(); _c.vars.update(name="Ana", n=3.0); _c.loop = 1
_out = _c.expand("Hi {name} #{n} loop {loop} {unknown} {date:%Y}")
check("template expands vars/loop/date, keeps unknown", _out == f"Hi Ana #3 loop 2 {{unknown}} {time.strftime('%Y')}")
check("random range", all(1 <= int(_c.expand("{random:1-6}")) <= 6 for _ in range(200)))
_count["n"] = 0
_p = Player()
_p.play([{"type": "w_setvar", "name": "i", "op": "set", "value": "0"},
         {"type": "w_label", "label": "top"}, {"type": "t_count"},
         {"type": "w_setvar", "name": "i", "op": "add", "value": "1"},
         {"type": "w_ifvar", "name": "i", "op": "<", "value": "4", "then": "top", "otherwise": ""}]); _p.thread.join()
check("variable-driven loop runs 4 times", _count["n"] == 4)
_wfm = sys.modules["dlc_workflow"]
check("compare: numeric vs text", _wfm.compare("10", ">", "9") and _wfm.compare("Hello", "contains", "ell") and not _wfm.compare("abc", ">", "1"))

print("triggers dlc")
_dlc.load("triggers")
_tr = sys.modules["dlc_triggers"]
_st = {}
_base = time.mktime((2026, 11, 20, 9, 0, 5, 0, 0, -1))  # a Friday, 09:00:05
check("time trigger fires at HH:MM", _tr.check_time({"at": "09:00", "days": "weekdays"}, _st, _base))
check("…only once that day", not _tr.check_time({"at": "09:00", "days": "weekdays"}, _st, _base + 20))
check("weekend-only skips Friday", not _tr.check_time({"at": "09:00", "days": "weekends"}, {}, _base))
_st = {}
_tr.check_interval({"minutes": 1}, _st, 1000)
check("interval waits first period", not _tr.check_interval({"minutes": 1}, _st, 1030))
check("interval fires after N min", _tr.check_interval({"minutes": 1}, _st, 1061))
check("interval re-arms", not _tr.check_interval({"minutes": 1}, _st, 1070) and _tr.check_interval({"minutes": 1}, _st, 1122))
_seq = iter([True, True, False, True])
_st = {}
_fires = [_tr.check_window({"title": "x"}, _st, 0, present=lambda t: next(_seq)) for _ in range(4)]
check("window trigger: ignores already-open, fires on reopen", _fires == [False, False, False, True])
_idle = iter([10, 400, 500, 3, 400])
_st = {}
_fires = [_tr.check_idle({"minutes": 5}, _st, 0, idle=lambda: next(_idle)) for _ in range(5)]
check("idle trigger fires once, re-arms after activity", _fires == [False, True, False, False, True])
from core.triggers import TriggerService  # noqa: E402
_fired = []
_svc = TriggerService(lambda: [{"id": "m", "name": "M", "triggers": [{"type": "tr_interval", "minutes": 1}, {"type": "tr_interval", "minutes": 1, "enabled": False}]}],
                      lambda m, t: _fired.append(m["id"]), interval=3600)
_svc.tick(5000); _svc.tick(5061)
check("service fires enabled triggers only", _fired == ["m"])

_rss = '<rss><channel><item><title>Essay</title><link>https://x/1</link><guid>1</guid></item><item><title>Quiz</title><guid>2</guid></item></channel></rss>'
_ics = 'BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:a1\r\nSUMMARY:Math hw\\, part 2\r\nDTSTART;VALUE=DATE:20261205\r\nURL:https://classroom/x\r\nEND:VEVENT\r\nEND:VCALENDAR'
_atom = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>e1</id><title>Post</title><link href="https://y"/></entry></feed>'
check("feed parser: RSS", [i["title"] for i in _tr.parse_feed(_rss)] == ["Essay", "Quiz"])
check("feed parser: iCal (Classroom calendar)", _tr.parse_feed(_ics)[0] | {} == {"id": "a1Math hw, part 2", "title": "Math hw, part 2", "link": "https://classroom/x", "date": "2026-12-05", "text": ""})
check("feed parser: Atom + JSON", _tr.parse_feed(_atom)[0]["link"] == "https://y" and _tr.parse_feed('[{"id":3,"title":"T"}]')[0]["title"] == "T")
import tempfile as _tf  # noqa: E402
_tr.SEEN_FILE = Path(_tf.mkdtemp()) / "seen.json"
_feed = {"t": _rss}; _st = {}; _trig = {"url": "https://feed", "minutes": 1}
_go = lambda now: _tr.check_feed(_trig, _st, now, fetch=lambda u: _feed["t"], run=lambda f: f())
check("feed: items already there are skipped", [_go(0), _go(1)] == [False, False])
_feed["t"] = _rss.replace("</channel>", "<item><title>Lab</title><guid>3</guid></item></channel>")
check("feed: a new item fires once with its title", _go(61) is False and _go(62) and _st.pop("vars")["item_title"] == "Lab" and not _go(63) and not _go(200))
_fired = []
_svc = TriggerService(lambda: [{"id": "w", "name": "W", "triggers": [{"type": "tr_webhook", "port": 18787, "path": "todo"}]}],
                      lambda m, t: _fired.append(t.get("_vars")), interval=3600)
_svc.tick(1)
import urllib.request as _ur  # noqa: E402
_r1 = _ur.urlopen("http://127.0.0.1:18787/todo?title=Essay", timeout=5).read()
_r2 = _ur.urlopen(_ur.Request("http://127.0.0.1:18787/todo", data=b'{"title":"Lab","n":2}'), timeout=5).read()
try:
    _ur.urlopen("http://127.0.0.1:18787/nope", timeout=5); _r3 = 200
except Exception as e:
    _r3 = getattr(e, "code", 0)
_svc.tick(2); _svc.tick(3); _svc.tick(4)
check("web signal fires with its values", _r1 == b"ok\n" and _r3 == 404 and [f and f.get("title") for f in _fired] == ["Essay", "Lab"])
try:
    _tr.check_webhook({"listen": "my network", "port": 18788}, {}, 0); _bad = False
except ValueError:
    _bad = True
check("web signal on the network needs a secret", _bad)
_fired.clear()
_ur.urlopen(_ur.Request("http://127.0.0.1:18787/todo?title=Evil", headers={"Sec-Fetch-Site": "cross-site"}), timeout=5).read()
_ur.urlopen(_ur.Request("http://127.0.0.1:18787/todo?title=Typed", headers={"Sec-Fetch-Site": "none"}), timeout=5).read()
_svc.tick(5); _svc.tick(6)
check(f"web signal without a secret ignores web pages, not a typed URL {_fired}", [f and f.get("title") for f in _fired] == ["Typed"])
_st2 = {}
check("web signal secret: wrong key ignored, right key fires",
      _tr.check_webhook({"port": 18787, "path": "sec", "secret": "s3"}, _st2, 0) is False
      and _ur.urlopen("http://127.0.0.1:18787/sec?key=nope", timeout=5).read() == b"ok\n"
      and _tr.check_webhook({"port": 18787, "path": "sec", "secret": "s3"}, _st2, 0) is False
      and _ur.urlopen(_ur.Request("http://127.0.0.1:18787/sec?key=s3&x=1", headers={"Origin": "https://mine.example"}), timeout=5).read() == b"ok\n"
      and _tr.check_webhook({"port": 18787, "path": "sec", "secret": "s3"}, _st2, 0) is True and _st2["vars"] == {"x": "1"})

print("text files")
import tempfile as _tf2  # noqa: E402
from core.player import PlayContext as _PC  # noqa: E402
_wf = sys.modules["dlc_workflow"]
_c = _PC(1.0); _c.vars["item_title"] = "Essay"
_path = str(Path(_tf2.mkdtemp()) / "todo.txt")
_wf.run_write_file({"path": _path, "text": "- {item_title}", "mode": "add a line"}, _c)
_wf.run_write_file({"path": _path, "text": "- Lab", "mode": "add a line"}, _c)
_wf.run_read_file({"path": _path, "which": "last line", "name": "last"}, _c)
_wf.run_read_file({"path": _path, "which": "number of lines", "name": "n"}, _c)
check("write/read text file", Path(_path).read_text(encoding="utf-8") == "- Essay\n- Lab\n" and _c.vars["last"] == "- Lab" and _c.vars["n"] == 2)

print("vision dlc")
_dlc.load("vision")
_vis = sys.modules["dlc_vision"]
import numpy as _np  # noqa: E402
import cv2 as _cv2  # noqa: E402
_rng = _np.random.default_rng(7)
_screen = _rng.integers(0, 255, (600, 900, 3), dtype=_np.uint8)
_vis.IMAGES.mkdir(parents=True, exist_ok=True)
_cv2.imwrite(str(_vis.IMAGES / "__test__.png"), _screen[200:240, 500:560])
_vis._tpl_cache.clear()
_hit = _vis.find_image("__test__.png", 0.9, screen=_screen)
check("image found at the right center", _hit and abs(_hit[0] - 530) <= 1 and abs(_hit[1] - 220) <= 1)
check("absent image not found", _vis.find_image("__test__.png", 0.9, screen=_rng.integers(0, 255, (600, 900, 3), dtype=_np.uint8)) is None)
(_vis.IMAGES / "__test__.png").unlink()
check("color tolerance", _vis.color_match((100, 100, 100), _vis.hex_rgb("#6a6a6a"), 10) and not _vis.color_match((100, 100, 100), _vis.hex_rgb("#808080"), 10))
_orig = _dlc._manifest
_dlc._manifest = lambda i: {"requires": {"json": "json", "surely_not_a_module_xyz": "fake-pkg"}}
check("missing requirements detected", _dlc.missing_requirements("x") == ["fake-pkg"])
_dlc._manifest = _orig
check("vision deps satisfied", _dlc.missing_requirements("vision") == [])

print("window anchoring")
import tkinter as _tk  # noqa: E402
from core.windows import window_at, locate  # noqa: E402
from core.player import PlayContext  # noqa: E402
_root = _tk.Tk(); _root.title("WMA anchor test"); _root.geometry("300x200+200+200"); _root.attributes("-topmost", True)
for _ in range(20):
    _root.update(); time.sleep(0.02)
_w = window_at(_root.winfo_rootx() + 150, _root.winfo_rooty() + 100)
check("window under point identified", _w and _w["title"] == "WMA anchor test" and _w["exe"].startswith("python"))
_root.geometry("+520+330")
for _ in range(20):
    _root.update(); time.sleep(0.02)
_loc = locate(_w)
check("moved window located", _loc and (_loc[0] - _w["wx"], _loc[1] - _w["wy"]) == (320, 130))
_c = PlayContext()
_s = _c.follow({"type": "drag", "x1": 300, "y1": 300, "x": 350, "y": 320, "path": [[320, 310]], "win": _w})
check("click shifted with window", (_s["x1"], _s["y1"], _s["x"], _s["path"][0][0]) == (620, 430, 670, 640))
_root.destroy()
_c2 = PlayContext()
check("gone window → unchanged", _c2.follow({"type": "click", "x": 5, "y": 5, "win": {**_w, "title": "nope-xyz", "exe": "nope.exe"}})["x"] == 5)

print("api")
api = app.Api()
api._phys_mods = None  # synthetic key events below: use tracked modifier state
m = api.new_macro("__test__")
m["steps"] = [{"type": "wait", "delay": 400}]
m["hotkey"] = "ctrl+vk:200"
api.save_macro(m)
check("trigger registered", "ctrl+vk:200" in api._triggers)
check("hotkey conflict detected", api.check_hotkey("ctrl+vk:200", "other") is not None)
check("global hotkey conflict", api.check_hotkey("f9", "x") is not None)

api._press(Key.ctrl_l); api._press(KeyCode.from_vk(200))
time.sleep(0.05)
check("combo starts macro", api._player.playing and api._playing_id == m["id"])
api._release(KeyCode.from_vk(200)); api._release(Key.ctrl_l)
wait_idle(api)
check("toggle-mode macro finishes", not api._player.playing)

m["mode"] = "hold"; m["steps"] = [{"type": "wait", "delay": 20}]
api.save_macro(m)
api._press(Key.ctrl_l); api._press(KeyCode.from_vk(200))
time.sleep(0.2)
check("hold mode loops while held", api._player.playing)
api._release(KeyCode.from_vk(200)); api._release(Key.ctrl_l)
wait_idle(api, 1)
check("hold mode stops on release", not api._player.playing)

_events = []
api._emit = lambda k, d=None: _events.append(k)
api.play({"id": "fs", "name": "fs", "steps": [{"type": "move", "x": 0, "y": 0, "duration": 0, "delay": 0},
                                               {"type": "wait", "delay": 300}]})
wait_idle(api)
check("macro's own move to the corner doesn't trip the fail-safe", "failsafe" not in _events and "done" in _events)
_events.clear()
api.play({"id": "fs2", "name": "fs2", "steps": [{"type": "move", "x": 400, "y": 400, "duration": 0, "delay": 0},
                                                {"type": "wait", "delay": 4000}]})
time.sleep(0.6)
check("a real move into the corner stops playback", api._corner_check(0, 0))
wait_idle(api, 2)
check("…and playback actually ended", "failsafe" in _events and not api._player.playing)
_m3 = api.new_macro("__stats__"); _m3["steps"] = [{"type": "wait", "delay": 10}]; api.save_macro(_m3)
api.play(_m3); wait_idle(api); time.sleep(0.1)
api.test_step(_m3, 0); wait_idle(api); time.sleep(0.1)
_st3 = app._read(app.MACROS / f"{_m3['id']}.json", {}).get("stats", {})
check("run stats counted (test-step excluded)", _st3.get("runs") == 1 and _st3.get("last"))
api.save_macro({**_m3, "stats": {"runs": 0}})
check("UI save can't wipe stats", app._read(app.MACROS / f"{_m3['id']}.json", {})["stats"]["runs"] == 1)
api.delete_macro(_m3["id"])
api._mods = {"win"}  # pretend Win's release was lost (e.g. after Win+L)
api._phys_mods = lambda: set()
api._down["vk:200"] = time.monotonic() - 5  # and a release lost long ago
_t0 = len(_events) if "_events" in dir() else 0
api._press(KeyCode.from_vk(201)); api._press(Key.ctrl_l)
api._phys_mods = lambda: {"ctrl"}
api._press(KeyCode.from_vk(200)); time.sleep(0.05)
check("stale Win/lost release don't block ctrl+hotkey", api._player.playing)
api._player.stop(); wait_idle(api); api._release(KeyCode.from_vk(200)); api._release(Key.ctrl_l); api._phys_mods = None
d = api.duplicate_macro(m["id"])
check("duplicate drops hotkey", d["hotkey"] is None and d["name"].endswith("copy"))
api.delete_macro(d["id"]); api.delete_macro(m["id"])
check("deleted", "ctrl+vk:200" not in api._triggers)

# v2.10: the app's own hotkeys are swallowed so the app in front never sees them (F10 opened Notepad's menu)
from types import SimpleNamespace as _NS
_calls = []
_own, app._own_window_in_front = app._own_window_in_front, lambda: False
_tp, api._toggle_play = api._toggle_play, lambda: _calls.append("play")
_pk = api._settings["hotkeys"]["play"]; api._settings["hotkeys"]["play"] = "f10"
def _filt(msg, vk, flags=0):
    try:
        return api._key_filter(msg, _NS(vkCode=vk, flags=flags))
    except Exception as e:
        return "swallowed" if "Suppress" in type(e).__name__ else e
check("F10 play hotkey swallowed", _filt(0x104, 0x79) == "swallowed")
time.sleep(0.05)
check("…and still runs play", _calls == ["play"])
check("F10 key-up swallowed too (that's what opens the menu)", _filt(0x105, 0x79) == "swallowed")
check("other F-keys pass through", _filt(0x100, 0x76) is True and _filt(0x101, 0x76) is True)
check("injected keys ignored", _filt(0x100, 0x79, 0x10) is False)
app._own_window_in_front = lambda: True
check("in our own window F10 passes (to set hotkeys)", _filt(0x100, 0x79) is True and _filt(0x101, 0x79) is True)
# v3.0: mouse side buttons as hotkeys (the hook only runs while one is used)
api._settings["hotkeys"]["play"] = "mouse5"; api._sync_ignored()
check("side-button hotkey starts the mouse hook", api._ms is not None)
app._own_window_in_front = lambda: False; _calls.clear()
def _mfilt(msg, xb, flags=0):
    try:
        return api._mouse_filter(msg, _NS(mouseData=xb << 16, flags=flags))
    except Exception as e:
        return "swallowed" if "Suppress" in type(e).__name__ else e
check("Mouse 5 down plays and is swallowed", _mfilt(0x20B, 2) == "swallowed")
time.sleep(0.05)
check("…play ran", _calls == ["play"])
check("Mouse 5 up swallowed too", _mfilt(0x20C, 2) == "swallowed")
check("Mouse 4 passes through", _mfilt(0x20B, 1) is True)
check("plain clicks pass through", _mfilt(0x201, 0) is True)
api._settings["hotkeys"]["play"] = "f10"; api._sync_ignored()
check("hook stops when no hotkey needs it", api._ms is None)
app._own_window_in_front, api._toggle_play = _own, _tp
api._settings["hotkeys"]["play"] = _pk

print("v2.1: focus, start delay, backends")
class _FakeWin:
    def __init__(self): self.calls = []
    def minimize(self): self.calls.append("min")
    def restore(self): self.calls.append("restore")
api._window = _FakeWin(); api._emit = lambda k, d=None: _events.append(k); _events.clear()
_t = time.perf_counter()
api.play_ui({"id": "fd", "name": "fd", "start_delay": 600, "steps": [{"type": "wait", "delay": 0}]}); wait_idle(api, 3)
check("Play button hides the window first, restores after", api._window.calls == ["min", "restore"])
check("start delay waits before the first step", time.perf_counter() - _t >= 0.75 and "countdown_play" in _events)
api._window.calls.clear()
api.play({"id": "hk", "name": "hk", "steps": [{"type": "wait", "delay": 0}]}); wait_idle(api, 2)
check("hotkey/trigger playback leaves the window alone", api._window.calls == [])
_ran = {"n": 0}
_reg.registry.add(_reg.ActionType("t_mark2", "m", "", "Test", lambda s, c: _ran.__setitem__("n", _ran["n"] + 1), [], ""))
api.play_ui({"id": "sd", "name": "sd", "start_delay": 3000, "steps": [{"type": "t_mark2", "delay": 0}]})
time.sleep(0.4); api.stop(); wait_idle(api, 2)
check("Stop during the start delay cancels the run", _ran["n"] == 0 and not api._player.playing)
api._window = None
from core import inputs as IN, screen as SC
check("key names map to scan codes", IN.scan_of(IN.vk_of("l"))[0] == 0x26 and IN.scan_of(IN.vk_of("right")) == (0x4D, True))
for _b in ("legacy", "pynput", "sendinput"):
    IN.set_backend(_b); IN.tap("f24")   # F24: a real key nobody has bound
check("input backends swap and send", IN.backend().id == "sendinput")
check("screen grab is a BGR array of the whole desktop", SC.grab_bgr()[0].shape[2] == 3)
check("settings expose the backend lists", {"sendinput", "pyautogui"} <= {b[0] for b in api.backends()["input"]})
from core.overlay import Overlay
_ov = Overlay(); _ov.show("count", "Recording in 3", "test"); time.sleep(0.2); _ov.show("rec", "REC 0:01", "1 events", "F9"); time.sleep(0.2); _ov.hide()
check("native overlay draws without errors", _ov.hwnd)

print("v2.2: record listen toggles")
_r = Recorder(); _r.start(False, keys=False, clicks=True); _r._mouse.stop()
_r.key(KeyCode.from_vk(0x41), True); _r.key(KeyCode.from_vk(0x41), False)
_r._on_click(10, 10, __import__("pynput").mouse.Button.left, True); _r._on_click(10, 10, __import__("pynput").mouse.Button.left, False)
_kinds = [e[1] for e in _r.raw]
check("keys off: key presses aren't recorded, clicks are", "kdown" not in _kinds and "down" in _kinds)
_r = Recorder(); _r.start(True, keys=True, clicks=False); _r._mouse.stop()
_r._on_click(10, 10, __import__("pynput").mouse.Button.left, True); _r._on_move(20, 20); _r._on_move(40, 40)
_r.key(KeyCode.from_vk(0x41), True)
_kinds = [e[1] for e in _r.raw]
check("clicks off + movement on: moves and keys only", "down" not in _kinds and "move" in _kinds and "kdown" in _kinds)
_r = Recorder(); _r.start(False, keys=True, clicks=False); _r._mouse.stop(); _r._on_move(5, 5)
check("clicks and movement off: no mouse at all", _r.raw == [])

print("v2.3: repeat, branches, effort, OCR")
from core.player import Player as _P2  # noqa: E402
_seen.clear()
_pp = _P2()
_pp.play([{"type": "t_mark", "n": 0}, {"type": "t_mark", "n": 1}, {"type": "t_mark", "n": 2},
          {"type": "repeat", "start": 2, "end": 3, "times": 2}, {"type": "t_mark", "n": 4}]); _pp.thread.join()
check("repeat after a block runs it N more times, then continues", _seen == [0, 1, 2, 1, 2, 1, 2, 4])
_seen.clear()
_pp.play([{"type": "repeat", "start": 2, "end": 3, "times": 3}, {"type": "t_mark", "n": 1}, {"type": "t_mark", "n": 2},
          {"type": "t_mark", "n": 3}]); _pp.thread.join()
check("repeat before a block runs it exactly N times, then skips past it", _seen == [1, 2, 1, 2, 1, 2, 3])
_seen.clear()
_pp.play([{"type": "t_mark", "n": 0}, {"type": "repeat", "start": 1, "end": 2, "times": 2}]); _pp.thread.join()
check("repeat never re-runs itself", _seen == [0, 0, 0])
from core.flow import branch as _branch  # noqa: E402
check("branch: yes continue / no skips next", _branch({}, True) is None and _branch({}, False) == {"skip": 1})
check("branch: go to label", _branch({"yes_do": "go to label", "yes_label": "a"}, True) == {"goto": "a"})
check("branch: old then/otherwise steps still work", _branch({"then": "x", "otherwise": ""}, True) == {"goto": "x"}
      and _branch({"then": "x", "otherwise": ""}, False) is None)
_seen.clear()
_pp.play([{"type": "w_setvar", "name": "hp", "op": "set", "value": "40"},
          {"type": "w_ifvar", "name": "hp", "op": "is less than", "value": "50", "yes_do": "continue", "no_do": "skip next step"},
          {"type": "t_mark", "n": 1},
          {"type": "w_ifvar", "name": "hp", "op": "is more than", "value": "50", "yes_do": "continue", "no_do": "skip next step"},
          {"type": "t_mark", "n": 2},
          {"type": "w_ifvar", "name": "hp", "op": "is a number", "yes_do": "stop macro"},
          {"type": "t_mark", "n": 3}]); _pp.thread.join()
check("If variable: yes continues, no skips the next step, stop ends", _seen == [1])
_chk = sys.modules["dlc_workflow"].check
check("If variable checks", all([_chk("10", "is", "10.0"), _chk("abc", "is", "ABC"), _chk("5", "is at most", "5"),
      _chk("Hello world", "contains", "WORLD"), _chk("abc", "doesn't contain", "z"), _chk("abc", "starts with", "a"),
      _chk("abc", "ends with", "bc"), _chk("", "is empty", ""), _chk("x", "is not empty", ""), not _chk("x1", "is a number", ""),
      _chk(3, "<", 4)]))
_img = _np.zeros((600, 900, 3), _np.uint8); _cv2.rectangle(_img, (500, 200), (560, 240), (40, 200, 255), -1)
_cv2.circle(_img, (530, 220), 12, (255, 255, 255), -1); _cv2.putText(_img, "GO", (508, 236), 0, 0.6, (0, 0, 0), 2)
_cv2.imwrite(str(_vis.IMAGES / "__test2__.png"), _img[195:245, 495:565]); _vis._tpl_cache.clear()
_h1 = _vis.find_image("__test2__.png", 0.8, screen=_img, scale=0.5)
check("eco image search (half resolution) still finds it", _h1 and abs(_h1[0] - 530) <= 3 and abs(_h1[1] - 220) <= 3)
(_vis.IMAGES / "__test2__.png").unlink(missing_ok=True)
_dlc.load("ocr")
_ocr = sys.modules["dlc_ocr"]
from PIL import Image as _Im, ImageDraw as _Dr, ImageFont as _Fn  # noqa: E402
_pic = _Im.new("RGB", (500, 160), "#0A0908"); _d = _Dr.Draw(_pic); _f = _Fn.truetype("segoeui.ttf", 14)
_d.text((40, 30), "Inventory   Quests", font=_f, fill="#F3EEE3"); _d.text((260, 110), "Claim reward", font=_f, fill="#E6C068")
_w = _ocr.ocr_words(_pic, 1.5)
_m = _ocr.match_text(_w, "claim reward")
check("OCR finds a two-word phrase where it is", _m and 255 <= _m[0] <= 265 and 108 <= _m[1] <= 120)
check("OCR exact vs contains", _ocr.match_text(_w, "Clai", "contains") and not _ocr.match_text(_w, "Clai", "exact")
      and _ocr.match_text(_w, "Claim", "exact"))
check("OCR: missing text isn't found", _ocr.match_text(_w, "settings") is None)
_grab = _ocr.SCREEN.grab_pil; _ocr.SCREEN.grab_pil = lambda region=None: (_pic, 0, 0)
from core.registry import registry as _R2  # noqa: E402
_ton = _R2.get("o_text_on").pure
_v1, _v2 = _ton({"text": "Claim reward"}, _pl.PlayContext()), _ton({"text": "DIED"}, _pl.PlayContext())
_ocr.SCREEN.grab_pil = _grab
check(f"Text on screen? gives Yes + where, or No {_v1} {_v2}", _v1["value"] is True and 300 <= _v1["x"] <= 360 and _v2["value"] is False)

print("v2.9: web & AI, python block")
import tempfile as _tf, threading as _th, http.server as _hs, json as _js  # noqa: E402
from core import keys as _K, trust as _T  # noqa: E402
_tmp = Path(_tf.mkdtemp()); _K.FILE = _tmp / "keys.json"; _T.FILE = _tmp / "trusted.json"
_dlc.load("web"); _dlc.load("python")
_web = sys.modules["dlc_web"]
class _H(_hs.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"data": {"items": [{"price": 42}]}}')
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); body = self.rfile.read(n)
        self.send_response(201); self.end_headers(); self.wfile.write(_js.dumps({"echo": _js.loads(body)}).encode())
_srv = _hs.HTTPServer(("127.0.0.1", 0), _H); _th.Thread(target=_srv.serve_forever, daemon=True).start()
_url = f"http://127.0.0.1:{_srv.server_port}"
_c = _pl.PlayContext(); _c.vars["n"] = 3
_web.run_request({"method": "GET", "url": _url + "/x", "path": "data.items.0.price", "name": "price"}, _c)
_web.run_request({"method": "POST", "url": _url + "/x", "body": '{"n": {n}}', "path": "echo.n"}, _c)
check(f"Web request reads a JSON field (GET) and sends JSON (POST) {_c.vars.get('price')} {_c.vars.get('response')}",
      _c.vars.get("price") == 42 and _c.vars.get("response") == 3)
_seen = []
_orig_http = _web.http
_web.http = lambda m, u, d=None, h=None, form=False: (_seen.append((u, d, h)), (200, '{"content": [{"type": "text", "text": "hi from claude"}], "stop_reason": "end_turn"}' if "anthropic" in u else '{"choices": [{"message": {"content": "hi from gpt"}}]}'))[1]
_K.put("openai", "sk-test"); _K.put("anthropic", "ak-test")
_web.run_ai({"provider": "ChatGPT", "prompt": "Say {n}", "input": "extra"}, _c); _g1 = _c.vars.get("answer")
_web.run_ai({"provider": "Claude", "prompt": "Say hi", "name": "a2"}, _c)
check("Ask AI: ChatGPT and Claude answers land in their variables", _g1 == "hi from gpt" and _c.vars.get("a2") == "hi from claude")
check("Ask AI: prompt gets {vars} + wired text, key goes in the header, default models",
      _seen[0][1]["messages"][0]["content"] == "Say 3\n\nextra" and _seen[0][2]["Authorization"] == "Bearer sk-test"
      and _seen[0][1]["model"] == "gpt-5-mini" and _seen[1][2]["x-api-key"] == "ak-test" and _seen[1][1]["model"] == "claude-opus-5-5")
_web.BANKS = _tmp / "infobank"
(_web.bank_dir("Me")).mkdir(parents=True); (_web.bank_dir("Me") / "about.md").write_text("Name: Bo", encoding="utf-8")
_seen.clear(); _web.run_ai({"provider": "Claude", "prompt": "Who am I?", "infobank": "Me"}, _c)
_web.ask_ai("Claude", "", "look", [b"PNG"], "sys")
_body = _seen[-1][1]
check("Ask AI: an info bank's files go into the prompt; images and a system prompt go to Claude",
      "Name: Bo" in _seen[0][1]["messages"][0]["content"] and _body["system"] == "sys"
      and _body["messages"][0]["content"][0]["type"] == "image" and _body["messages"][0]["content"][-1]["text"] == "look")
check("Info bank: a new bank gets its folder and a README that isn't sent", _web.infobank("Fresh") == "" and (_web.bank_dir("Fresh") / "README.md").exists())
_web.BRIDGE = _tmp / "bridge"
def _answer():
    for _ in range(200):
        js = list(_web.BRIDGE.glob("*.json")) if _web.BRIDGE.exists() else []
        if js:
            q = _js.loads(js[0].read_text(encoding="utf-8"))
            Path(q["answer_to"]).write_text("bridge says " + q["prompt"] + str(len(q["images"])), encoding="utf-8"); return
        time.sleep(0.02)
_th.Thread(target=_answer, daemon=True).start()
_ans = _web.ask_ai("Agent on this PC", "", "hi", [b"PNG"], "", _c.stop)
check(f"Agent on this PC: question + screenshot go to a file, the answer file comes back, nothing is left behind {_ans!r}",
      _ans == "bridge says hi1" and not list(_web.BRIDGE.iterdir()))
from PIL import Image as _Img  # noqa: E402
_plans = iter(['{"actions": [{"do": "type", "x": 100, "y": 50, "text": "Bo"}, {"do": "click", "x": 640, "y": 320}, {"do": "scroll", "amount": -4}], "status": "more", "note": "a"}',
               'ok: {"actions": [{"do": "choose", "x": 10, "y": 10, "option": "Tokyo"}], "status": "done", "submit": {"x": 1280, "y": 640}, "note": "b"}'] * 2)
_asked = []
_orig_ask, _orig_grab2 = _web.ask_ai, _web.SCREEN.grab_pil
_web.ask_ai = lambda p, m, prompt, images=(), system="", stop=None: (_asked.append((prompt, images, system)), next(_plans))[1]
_web.SCREEN.grab_pil = lambda region=None: (_Img.new("RGB", (2560, 1280), "white"), 100, 200)
_ev = []
_o = {k: getattr(_web.IN, k) for k in ("glide", "click", "scroll", "move_to", "key", "tap", "type_char", "sleep")}
_web.IN.glide = lambda x, y, d, stop, path=None, curve=False: _ev.append(("at", x, y))
_web.IN.click = lambda b="left": _ev.append(("click",))
_web.IN.scroll = lambda dx, dy: _ev.append(("scroll", dy))
_web.IN.move_to = lambda x, y: None
_web.IN.key = lambda n, d: _ev.append(("key", n, d))
_web.IN.tap = lambda n, hold=0.0, stop=None: _ev.append(("tap", n))
_web.IN.type_char = lambda ch: _ev.append(("ch", ch))
_web.IN.sleep = lambda s, stop: True
_form = {"provider": "Claude", "prompt": "Fill it", "infobank": "Me", "ax1": 100, "ay1": 200, "ax2": 2660, "ay2": 1480}
_c2 = _pl.PlayContext(); _web.run_ai_form(dict(_form), _c2)
_typed = "".join(e[1] for e in _ev if e[0] == "ch")
check("AI fill form: AI coordinates (on a shrunk screenshot) land on the right screen pixels",
      ("at", 300, 300) in _ev and ("at", 1380, 840) in _ev and ("scroll", -4) in _ev)
check("AI fill form: typing replaces the field, dropdowns get the option + Enter, stops before submitting",
      _typed == "BoTokyo" and ("tap", "a") in _ev and ("tap", "enter") in _ev and ("at", 2660, 1480) not in _ev
      and _c2.vars["form_done"] is True and _c2.vars["form_log"] == "1. a\n2. b")
check("AI fill form: sends a 1280 px screenshot, the info bank and what was done before",
      _Img.open(__import__("io").BytesIO(_asked[0][1][0])).width == 1280 and "Name: Bo" in _asked[0][0]
      and "1. a" in _asked[1][0] and "never" in _asked[0][2].lower())
_ev.clear(); _web.run_ai_form({**_form, "submit": "submit"}, _pl.PlayContext())
check("AI fill form: 'submit' clicks the submit button the AI pointed at", _ev[-2:] == [("at", 2660, 1480), ("click",)])
_web.ask_ai = lambda *a, **k: '{"actions": [], "status": "more"}'
try:
    _web.run_ai_form({**_form, "rounds": 5}, _pl.PlayContext()); _e = None
except RuntimeError as e:
    _e = str(e)
check("AI fill form: gives up with a clear error when the AI stops doing anything", _e and "wasn't finished" in _e)
for _k, _v in _o.items():
    setattr(_web.IN, _k, _v)
_web.ask_ai, _web.SCREEN.grab_pil = _orig_ask, _orig_grab2
from core import caret as _car  # noqa: E402
_cf, _cev = _car.find, []
_car.find = lambda: (500, 400, "caret")
_og, _oc, _ol = _ACT.glide, _ACT.IN.click, _ACT.IN.cursor_locked
_ACT.glide = lambda x, y, *a, **k: _cev.append((x, y)); _ACT.IN.click = lambda b="left": _cev.append("click"); _ACT.IN.cursor_locked = lambda: False
_c3 = _pl.PlayContext(); _ACT.run_caret({"then": "click", "offset_x": 5}, _c3)
_car.find = lambda: None
_ACT.run_caret({"on_fail": "continue"}, _c3)
try:
    _ACT.run_caret({}, _c3); _e = None
except _FL.NotFound as e:
    _e = str(e)
_car.find, _ACT.glide, _ACT.IN.click, _ACT.IN.cursor_locked = _cf, _og, _oc, _ol
check("Move to text cursor: goes to the caret (+offset) and clicks; no caret -> continue or Not found",
      _cev == [(505, 400), "click"] and _c3.vars["caret_x"] is None and _e and "text cursor" in _e)
_K.put("pushover_user", "")
try:
    _web.run_pushover({"message": "x"}, _c); _e = None
except RuntimeError as e:
    _e = str(e)
check("a missing key gives a clear error", _e and "Pushover" in _e)
_web.http = _orig_http
check("keys are stored outside macros and can be cleared", _K.status(["openai", "pushover_user"]) == {"openai": True, "pushover_user": False})
_py = sys.modules["dlc_python"]
_code = "out = a * 2 + len(vars)\nok = a > 1"
try:
    _py.run_python({"code": _code, "a": 5}, _c); _e = None
except RuntimeError as e:
    _e = str(e)
check("untrusted Python code doesn't run", _e and "trusted" in _e)
_T.trust(_code)
_FL.take(); _py.run_python({"code": _code, "a": 5}, _c)
check(f"trusted Python code runs: out to a variable, ok to Yes/No {_c.vars.get('result')}", _c.vars.get("result") == 10 + len(_c.vars) - 1 and _FL.take() is True)
_bad = "x = 1\ny = 1 / 0"; _T.trust(_bad)
try:
    _py.run_python({"code": _bad}, _c); _e = None
except RuntimeError as e:
    _e = str(e)
check(f"Python errors name the line ({_e})", _e and "ZeroDivisionError" in _e and "line 2" in _e)
_W = lambda a, ap, b, bp="in": {"from": [a, ap], "to": [b, bp]}
_T.trust("out = get_json(a)['data']['items'][0]['price']")
_g = {"nodes": [_n("s", "start"), _n("v", "val_number", value=7), _n("p", "n_python", code="out = a * 3", a=None, name="r"), _n("k", "t_rec", tag="k")],
      "wires": [_W("s", "out", "p"), _W("v", "value", "p", "a"), _W("p", "yes", "k"), _W("p", "result", "k", "n")]}
_T.trust("out = a * 3")
check("Python block in a graph: wired number in, out wired on", _play(_g) is None and _log and _log[0][1] == 21)
_py.run_python({"code": "out = get_json(a)['data']['items'][0]['price']", "a": _url}, _c)
check("Python block can call a web API", _c.vars.get("result") == 42)
_srv.shutdown()

print("v3.4: spreadsheet rows, snapshot, focus guard, window size, import warning, failures, timed paths, turned images")
import tempfile as _tf  # noqa: E402
import zipfile as _zf  # noqa: E402
import threading as _th  # noqa: E402
from core import table as _table, screen as _scr, inputs as _IN  # noqa: E402
from core.registry import registry as _reg, ActionType as _AT  # noqa: E402
from core.player import PlayContext as _PC, Player as _Pl  # noqa: E402
_tmp = Path(_tf.mkdtemp())
(_tmp / "p.csv").write_text("First name;Email\nAda;ada@example.com\n\nBob;bob@example.com\n", encoding="utf-8")
_h, _rows = _table.read_rows(_tmp / "p.csv")
check("CSV rows read (semicolons, blank row skipped)", _h == ["First name", "Email"] and [r["First name"] for r in _rows] == ["Ada", "Bob"])
with _zf.ZipFile(_tmp / "p.xlsx", "w") as z:
    z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="People" sheetId="1" r:id="rId1"/></sheets></workbook>')
    z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>Name</t></si><si><t>Age</t></si><si><t>Cy</t></si></sst>')
    z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
               '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
               '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>41.0</v></c></row></sheetData></worksheet>')
_h, _rows = _table.read_rows(_tmp / "p.xlsx", "people")
check("xlsx rows read without Excel (sheet by name, 41.0 -> 41)", _h == ["Name", "Age"] and _rows == [{"Name": "Cy", "Age": "41"}])
_seen = []
_reg.add(_AT("t_seen", "seen", "", "Test", lambda st, c: _seen.append(c.expand(st["text"])), []))
_c = _PC()
_c.run_steps([{"type": "for_rows", "file": str(_tmp / "p.csv"), "start": 2, "end": 2, "delay": 0},
              {"type": "t_seen", "text": "{row}:{First_name}<{Email}>", "delay": 0},
              {"type": "t_seen", "text": "after", "delay": 0}], top=True)
check(f"For each row runs its steps once per row with column variables {_seen}",
      _seen == ["1:Ada<ada@example.com>", "2:Bob<bob@example.com>", "after"])

_scr.freeze(0.3)
_x, _y, _, _ = _scr.vdesk()
_t0 = time.perf_counter()
_px = [_scr.pixel(_x + i, _y + i) for i in range(50)]
_dt = time.perf_counter() - _t0
check(f"snapshot: 50 pixel reads from one grab take {_dt * 1000:.1f} ms", _dt < 0.02 and all(len(p) == 3 for p in _px))
_a, _ox, _oy = _scr.grab_bgr((_x + 10, _y + 10, _x + 30, _y + 20))
check("snapshot: region slices come from the same picture", _a.shape[:2] == (10, 20) and tuple(int(v) for v in _a[0, 0][::-1]) == _scr.pixel(_x + 10, _y + 10))
_img, _, _ = _scr.grab_pil((_x, _y, _x + 8, _y + 6))
check("snapshot: text reads (PIL) crop it too", _img.size == (8, 6) and _img.getpixel((3, 2)) == _scr.pixel(_x + 3, _y + 2))
time.sleep(0.35)
check("snapshot expires: back to live reads", _scr._frozen() is None)

_p = _Pl()
_p.play([{"type": "t_seen", "text": "{nope", "delay": 0}, {"type": "no_such_step_type", "delay": 0}], name="__fail test__",
        on_done=lambda e: _seen.append(e))
_p.thread.join(5)
_err = _seen[-1]
check("a failed run saves a screenshot + note", isinstance(_err, dict) and _err.get("shot") and Path(_err["shot"]).exists()
      and Path(_err["shot"]).with_suffix(".txt").read_text(encoding="utf-8").startswith("Macro: __fail test__"))
if isinstance(_err, dict) and _err.get("shot"):
    Path(_err["shot"]).unlink(); Path(_err["shot"]).with_suffix(".txt").unlink()

_g = _PC(); _g.guard = True
from core import player as _plm  # noqa: E402
_fg = _plm._fg_pid()
check("focus guard adopts the app in front", _g._guard_wait(0) is False and _g.guard_pid == _fg)
_g.guard_pid = 4   # some other process "owns" the macro: the one in front stole focus
_th.Timer(0.3, _g.stop.set).start()
_t0 = time.perf_counter(); _waited = _g._guard_wait(0)
check(f"focus guard waits while another app is in front ({time.perf_counter() - _t0:.2f} s)", _waited and time.perf_counter() - _t0 >= 0.25)
_g2 = _PC(); _g2.guard = True; _g2.rearm(_fg)
check("focus guard: the macro's own app in front = no wait", _g2._guard_wait(0) is False)

_m = {"steps": [{"type": "w_rfile"}, {"type": "click"}], "graph": {"nodes": [{"type": "group", "steps": [{"type": "n_http"}]}]}}
check("import warning: reads files + web", "reads text files" in (app.Api.import_risk(_m) or "") and "web requests" in app.Api.import_risk(_m))
check("import warning: opening programs is risky on its own", "any program" in (app.Api.import_risk({"steps": [{"type": "w_launch"}]}) or ""))
check("import warning: harmless macro passes", app.Api.import_risk({"steps": [{"type": "click"}, {"type": "n_http"}]}) is None)

_raw = [(0.0, "move", 0, 0), (0.1, "move", 10, 0), (0.15, "move", 20, 5), (0.9, "move", 30, 0), (1.0, "move", 40, 0)]
_st = compile_steps(_raw, record_moves=True)
check(f"recorded paths keep their timing {_st[0].get('path')}", _st and _st[0]["type"] == "move" and all(len(p) == 3 for p in _st[0]["path"])
      and _st[0]["path"][0][2] < 0.2)
_moves, _orig_mt = [], _IN.move_to
_IN.move_to = lambda x, y: _moves.append((time.perf_counter(), x, y))
_ev = _th.Event(); _t0 = time.perf_counter()
_IN.glide(40, 0, 0.4, _ev, [[10, 0, 0.1], [20, 5, 0.75]])
_IN.move_to = _orig_mt
_at = [round(t - _t0, 2) for t, _, _ in _moves]
check(f"timed path: points land at their share of the time {_at}", len(_at) == 3 and abs(_at[0] - 0.04) < 0.02 and abs(_at[1] - 0.3) < 0.02 and abs(_at[2] - 0.4) < 0.02)
_IN.move_to = lambda x, y: _moves.append((0, x, y))
_moves.clear(); _IN.glide(40, 0, 0.0, _ev, [[10, 0], [20, 5]]); _IN.move_to = _orig_mt
check("old untimed paths still play", [(x, y) for _, x, y in _moves] == [(10, 0), (20, 5), (40, 0)])

_pc = _IN.Pacer(_th.Event())
for _ in range(10):
    _pc.wait(0.005)
_n, _secs, _rate, _late = _pc.rate()
check(f"pacer reports its real rate ({_rate:.0f}/s, {_late} late)", _n == 10 and 150 < _rate < 220)

_sm = _rng.integers(0, 255, (300, 300, 3), dtype=_np.uint8)
_sm = _cv2.GaussianBlur(_sm, (0, 0), 3)
_sm = _cv2.normalize(_sm, None, 0, 255, _cv2.NORM_MINMAX)
_tpl = _sm[100:160, 100:160].copy()
_cv2.imwrite(str(_vis.IMAGES / "__turn__.png"), _tpl)
_rot = _cv2.warpAffine(_sm, _cv2.getRotationMatrix2D((130, 130), 27, 1.0), (300, 300), borderMode=_cv2.BORDER_REFLECT)
_orig_grab = _vis._screen.grab_bgr
_vis._screen.grab_bgr = lambda region=None: (_rot, 0, 0)
_vis._tpl_cache.clear()
_plain = _vis.find_image_turned("__turn__.png", 0.8, None, 1.0, "no", "exact")
_hit = _vis.find_image_turned("__turn__.png", 0.8, None, 1.0, "up to 45°", "exact")
_vis._screen.grab_bgr = _orig_grab
(_vis.IMAGES / "__turn__.png").unlink()
check(f"turned image: missed when turning is off ({_plain}), found when on ({_hit})", _plain is None and _hit and abs(_hit[0] - 130) <= 4 and abs(_hit[1] - 130) <= 4)

_root = _tk.Tk(); _root.title("WMA place test"); _root.geometry("300x200+200+200"); _root.attributes("-topmost", True)
for _ in range(10):
    _root.update(); time.sleep(0.02)
_w = window_at(_root.winfo_rootx() + 150, _root.winfo_rooty() + 100)
check("window size is stored with the window", _w and _w.get("ww", 0) > 250 and _w.get("wh", 0) > 150)
_dlc.load("workflow")
sys.modules["dlc_workflow"].run_place({"title": "WMA place test", "left": 320, "top": 260, "width": 420, "height": 300}, _PC())
for _ in range(10):
    _root.update(); time.sleep(0.02)
_loc = locate(_w)
check(f"Set window position & size {_loc}", _loc and _loc[:4] == (320, 260, 420, 300))
_c = _PC()
_s = _c.follow({"type": "v_find_image", "ax1": _w["wx"] + 10, "ay1": _w["wy"] + 10, "ax2": _w["wx"] + 50, "ay2": _w["wy"] + 40, "win": _w})
check("search area follows its window", (_s["ax1"] - 10, _s["ay1"] - 10) == (320, 260) and _s["ax2"] - _s["ax1"] == 40)
check("window size change is noticed once", ("WMA place test", _w["exe"]) in {(t, e) for e, t in _c._size_warned})
_root.destroy()

check("CLI: unknown macro name → exit 2 (3 if the app is open)", app.cli_play(["__no such macro__"]) in (2, 3))
_mm = api.new_macro("__cli find test__")
check("CLI finds a macro by name or part of it", app.find_macro("__cli find test__")["id"] == _mm["id"] and app.find_macro("cli find")["id"] == _mm["id"])
api.delete_macro(_mm["id"])


print("FAILED: %d" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
