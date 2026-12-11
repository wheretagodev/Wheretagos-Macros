"""Runs every block type as a node, one by one. Run: .venv\\Scripts\\python tools\\test_nodes.py

Mouse and keyboard go to a fake backend (nothing is really clicked or typed), web messages to a fake
server call (nothing is sent), and Open app / Focus window are recorded, not done. Screen readers (text,
color, image) run for real against a small test window this script opens. Excel runs on a hidden temp
workbook if Excel is installed."""
import copy
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app  # noqa: E402,F401  (DPI awareness, settings, registry)
from core import dlc, inputs as IN, registry as R  # noqa: E402
from core.player import Player  # noqa: E402

PACKS = ("workflow", "ocr", "vision", "gaming", "web", "python", "office", "media", "text", "triggers")
for d in PACKS:
    try:
        dlc.load(d)
    except Exception as e:
        print("skip pack", d, e)
reg = R.registry
fails, tested = 0, set()


def check(name, cond, detail=""):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else f"   [{detail}]"))
    fails += 0 if cond else 1


# ---------- fakes: input, launching, focusing, web ----------
class Fake:
    def __init__(self):
        self.calls, self.pos = [], [500, 400]

    def move_to(self, x, y):
        self.pos = [int(x), int(y)]; self.calls.append(("move", int(x), int(y)))

    def move_by(self, dx, dy):
        self.pos[0] += dx; self.pos[1] += dy; self.calls.append(("by", dx, dy))

    def button(self, b, down):
        self.calls.append(("btn", b, down))

    def scroll(self, dx, dy):
        self.calls.append(("scroll", dx, dy))

    def key(self, name, down):
        self.calls.append(("key", name, down))

    def type_char(self, ch):
        self.calls.append(("char", ch))

    def of(self, kind):
        return [c for c in self.calls if c[0] == kind]


F = Fake()
REAL_BACKEND, REAL_CURSOR = IN._backend, IN.cursor
IN._backend, IN.cursor = F, lambda: tuple(F.pos)
gm = sys.modules.get("dlc_gaming")
if gm:
    gm.scan = lambda name, up=False: F.calls.append(("scan", name, not up))
launched = []
os.startfile = lambda t, *a, **k: launched.append((t, k.get("arguments") or (a[1] if len(a) > 1 else "")))
wf = sys.modules["dlc_workflow"]
focused = []
wf.focus = lambda h: focused.append(h) or True
web = sys.modules.get("dlc_web")
sent = []
if web:
    real_need = web.keys.need
    web.keys.need = lambda k, label: f"KEY-{k}"
    real_http = web.http
    import json
    web.http = lambda method, url, data=None, headers=None, form=False: (sent.append((method, url, data)) or (200, json.dumps(
        {"choices": [{"message": {"content": "fake answer"}}], "content": [{"type": "text", "text": "fake answer"}], "ok": True})))


def defaults(type_id, **over):
    t = reg.get(type_id)
    step = {"type": type_id, "delay": 0}
    for f in t.fields:
        if f.get("type") in ("point", "pixel"):
            for k in f["keys"]:
                step[k] = None
        elif f.get("key") and not f.get("out"):
            step[f["key"]] = copy.deepcopy(f.get("default"))
    step.update(over)
    return step


def run(nodes, wires=None, chain=True, vars=None, pump=None, timeout=30, load=None):
    """Start -> nodes (wired in order unless chain=False). Returns (ctx, error)."""
    tested.update(n["type"] for n in nodes)
    ns = [{"id": "s", "type": "start", "pos": [0, 0]}]
    for i, n in enumerate(nodes):
        ns.append({**n, "id": n.get("id") or f"n{i + 1}", "pos": [0, 100 * (i + 1)]})
    ws = list(wires or [])
    if chain:
        flow = [n for n in ns if not (reg.get(n["type"]) and reg.get(n["type"]).pure)]
        ws += [{"from": [a["id"], "out"], "to": [b["id"], "in"]} for a, b in zip(flow, flow[1:])]
    F.calls.clear()
    p, err = Player(), {}
    p.load_macro = load
    p.play([], graph={"nodes": ns, "wires": ws}, anchor=False, on_done=lambda e: err.__setitem__("e", e),
           pre=lambda ctx: ctx.vars.update(vars or {}) or True)
    end = time.time() + timeout
    while p.thread.is_alive() and time.time() < end:
        if pump:
            pump()
        p.thread.join(0.02)
    if p.thread.is_alive():
        p.stop(); p.thread.join(3)
        return p.ctx, {"msg": "timed out"}
    return p.ctx, err.get("e")


def wire(a, ap, b, bp="in"):
    return {"from": [a, ap], "to": [b, bp]}


# ================= mouse =================
print("mouse")
c, e = run([defaults("click", x=100, y=200, count=2)])
check("Click at 100,200 twice", not e and F.pos == [100, 200] and F.of("btn").count(("btn", "left", True)) == 2, (e, F.calls[-6:]))
F.pos = [321, 123]
c, e = run([defaults("click")])
check("Click with empty X/Y clicks where the mouse is", not e and F.pos == [321, 123] and ("btn", "left", True) in F.calls, (e, F.pos))
c, e = run([defaults("move", x=300, y=310, duration=0)])
check("Move to", not e and F.pos == [300, 310], (e, F.pos))
c, e = run([defaults("drag", x1=10, y1=20, x=200, y=220, duration=0)])
check("Click & drag", not e and ("btn", "left", True) in F.calls and ("btn", "left", False) in F.calls and F.pos == [200, 220], (e, F.calls[:4], F.pos))
c, e = run([defaults("turn", duration=0)])
check("Turn camera moves by 300, 0", not e and sum(x[1] for x in F.of("by")) == 300, (e, F.of("by")))
c, e = run([defaults("mouse_down", button="right", x=50, y=60), defaults("mouse_up", button="right", x=50, y=60)])
check("Mouse down / up", not e and F.of("btn") == [("btn", "right", True), ("btn", "right", False)], (e, F.calls))
c, e = run([defaults("scroll", x=None, y=None)])
check("Scroll -3", not e and F.of("scroll") and F.of("scroll")[0][2] == -3, (e, F.calls))

# ================= keyboard =================
print("keyboard")
c, e = run([defaults("key_down", key="shift"), defaults("key_up", key="shift"), defaults("key_tap", key="f5", hold=0)])
check("Key down / up / press", not e and F.of("key") == [("key", "shift", True), ("key", "shift", False), ("key", "f5", True), ("key", "f5", False)], (e, F.calls))
c, e = run([defaults("type_text", text="Hi {who}", interval=0)], vars={"who": "Bo"})
check("Type text fills {vars}", not e and "".join(x[1] for x in F.of("char")) == "Hi Bo", (e, F.calls))

# ================= flow =================
print("flow")
t0 = time.perf_counter()
c, e = run([{**defaults("wait"), "delay": 150}])
check("Wait 150 ms", not e and 0.13 < time.perf_counter() - t0 < 1.0, time.perf_counter() - t0)
inc = lambda nid, name="count", op="add", v="1": {**defaults("var_change", name=name, op=op, value=v), "id": nid}
c, e = run([{**defaults("repeat", times=3), "id": "r"}, inc("a")], [wire("s", "out", "r"), wire("r", "loop", "a")], chain=False)
check("Repeat runs its loop 3 times", not e and c.vars.get("count") == 3, (e, c.vars))
c, e = run([{**defaults("for", name="i", **{"from": 1, "to": 4}), "id": "f"}, inc("a", "sum", "add", "{i}")], [wire("s", "out", "f"), wire("f", "loop", "a")], chain=False)
check("For 1..4 (sum of i = 10)", not e and c.vars.get("sum") == 10, (e, c.vars))
c, e = run([{**defaults("while", max=5), "id": "w"}, inc("a")], [wire("s", "out", "w"), wire("w", "loop", "a")], chain=False)
check("While with at-most 5 rounds", not e and c.vars.get("count") == 5, (e, c.vars))
_csv = Path(tempfile.mkdtemp()) / "rows.csv"
_csv.write_text("Name,Points\nAda,3\nBo,4\n", encoding="utf-8")
c, e = run([{**defaults("for_rows", file=str(_csv)), "id": "r"}, inc("a", "sum", "add", "{Points}"),
            {**defaults("val_var", name="Name"), "id": "nv"}],
           [wire("s", "out", "r"), wire("r", "loop", "a")], chain=False)
check("For each spreadsheet row: loop per row, columns as variables", not e and c.vars.get("sum") == 7 and c.vars.get("Name") == "Bo"
      and c.vars.get("row") == 2, (e, c.vars))
from core import screen as _scr  # noqa: E402
_held = []
R.registry.add(R.ActionType("t_snap", "snap", "", "Test", lambda s, ctx: _held.append(_scr._frozen() is not None)))
c, e = run([defaults("v_freeze", keep=5000), {"type": "t_snap", "delay": 0}])
check("Snapshot screen: checks after it read the snapshot; Stop/end lets it go", not e and _held == [True] and _scr._frozen() is None, (e, _held))
c, e = run([defaults("w_place", title="no window is called this 9f3k")])
check("Set window position & size: a missing window is a clear error", e and "9f3k" in e["msg"], e)
c, e = run([{**defaults("repeat", times=0), "id": "r"}, inc("a"), {**defaults("decision", a="{count}", op=">=", b="3"), "id": "d"}, {**defaults("break"), "id": "b"}],
           [wire("s", "out", "r"), wire("r", "loop", "a"), wire("a", "out", "d"), wire("d", "yes", "b")], chain=False)
check("Decision + Break end an endless Repeat at 3", not e and c.vars.get("count") == 3, (e, c.vars))
c, e = run([{**defaults("if", cond="no"), "id": "i"}, inc("y", "yes"), inc("n", "no")], [wire("s", "out", "i"), wire("i", "yes", "y"), wire("i", "no", "n")], chain=False)
check("If no takes the No wire", not e and c.vars.get("no") == 1 and "yes" not in c.vars, (e, c.vars))
c, e = run([{**defaults("wait_until", cond="yes"), "id": "u"}, inc("a")], [wire("s", "out", "u"), wire("u", "out", "a")], chain=False)
check("Wait until (already yes)", not e and c.vars.get("count") == 1, (e, c.vars))
c, e = run([defaults("group", steps=[defaults("key_tap", key="x", hold=0), defaults("key_tap", key="y", hold=0)])])
check("Step list plays its steps", not e and [x[1] for x in F.of("key") if x[2]] == ["x", "y"], (e, F.calls))
c, e = run([defaults("bgroup"), inc("a")])
check("Group block itself never plays (blocks inside play in place)", not e and c.vars.get("count") == 1, (e, c.vars))

# ================= values (each wired into a Change variable) =================
print("values")


def value_of(type_id, port="value", vars=None, **over):
    c, e = run([{**defaults(type_id, **over), "id": "v"}, {**defaults("var_change", name="out", op="set to", value=""), "id": "k"}],
               [wire("s", "out", "k"), wire("v", port, "k", "value")], chain=False, vars=vars)
    return (c.vars.get("out") if c else None), e


for tid, over, want, vars in [
    ("val_compare", {"a": "{count}", "op": ">", "b": "10"}, "True", {"count": 11}),
    ("val_and", {"a": "yes", "b": "no"}, "False", None), ("val_or", {"a": "yes", "b": "no"}, "True", None),
    ("val_not", {"a": "yes"}, "False", None), ("val_number", {"value": 42}, 42, None),
    ("val_var", {"name": "lives", "start": "3"}, 3, None), ("val_math", {"a": 6, "op": "×", "b": 7}, 42, None),
    ("val_text", {"text": "Hello {count}"}, "Hello 5", {"count": 5}),
]:
    v, e = value_of(tid, vars=vars, **over)
    check(f"{reg.get(tid).label} gives {want!r}", not e and v == want, (e, v))
v, e = value_of("val_random", min=5, max=6)
check("Random number in range", not e and v in (5, 6), (e, v))
F.pos = [77, 88]
v, e = value_of("val_cursor", port="x")
check("Mouse position x", not e and v == 77, (e, v))
c, e = run([inc("a", "n", "set to", "10"), inc("b", "n", "multiply by", "3"), inc("c", "n", "subtract", "5"), inc("d", "n", "divide by", "5")])
check("Change variable: set, multiply, subtract, divide", not e and c.vars.get("n") == 5, (e, c.vars))

# ================= workflow =================
print("workflow")
p = Player()
seen = []
R.registry.add(R.ActionType("t_mark", "mark", "", "Test", lambda s, ctx: seen.append(s.get("m"))))
p.play([{"type": "w_label", "label": "top"}, {"type": "t_mark", "m": 1}, {"type": "w_goto", "label": "top", "times": 2}]); p.thread.join(5)
tested.update(["w_label", "w_goto"])
check("Label + Go to label (list macro)", seen == [1, 1, 1], seen)
c, e = run([defaults("w_macro", macro="m2", times=2)], load=lambda mid: {"steps": [defaults("var_change", name="runs")]})
check("Run macro twice", not e and c.vars.get("runs") == 2, (e, c.vars))
c, e = run([defaults("w_launch", target="notepad.exe", args="{file}")], vars={"file": "a.txt"})
check("Open app with arguments (recorded, not opened)", not e and launched[-1] == ("notepad.exe", "a.txt"), (e, launched))
tmp = Path(tempfile.mkdtemp()) / "todo.txt"
c, e = run([defaults("w_wfile", path=str(tmp), text="- {item_title}"), defaults("w_wfile", path=str(tmp), text="- Lab"),
            defaults("w_rfile", path=str(tmp), which="number of lines", name="lines")], vars={"item_title": "Essay"})
check("Write / read text file", not e and tmp.read_text(encoding="utf-8") == "- Essay\n- Lab\n" and c.vars.get("lines") == 2, (e, c.vars))
from core.windows import recent_window  # noqa: E402
title = recent_window()[:30] or "Program Manager"
c, e = run([defaults("w_focus", title=title, timeout=2000), defaults("w_waitwin", title=title, timeout=2000)])
check(f"Focus window / Wait for window ('{title}', focus recorded)", not e and focused, (e, focused))
c, e = run([defaults("w_focus", title="no window has this title 9x7", timeout=300)])
check("Focus window: missing window is a clear error", e and "9x7" in str(e.get("msg")), e)
try:
    import pyperclip  # noqa: F401
except ImportError:
    pass
old_clip = wf.get_clipboard() if hasattr(wf, "get_clipboard") else None
c, e = run([defaults("w_clip", text="clip {n}", paste="no")], vars={"n": 7})
import ctypes  # noqa: E402


def read_clip():
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")   # own handles: 64-bit restype set here only
    u.GetClipboardData.restype = ctypes.c_void_p
    u.OpenClipboard(0)
    try:
        k.GlobalLock.restype = ctypes.c_wchar_p
        hnd = u.GetClipboardData(13)
        return k.GlobalLock(ctypes.c_void_p(hnd)) if hnd else ""
    finally:
        u.CloseClipboard()


check("Set clipboard", not e and read_clip() == "clip 7", (e, read_clip()))
if old_clip is not None:
    wf.set_clipboard(old_clip)
c, e = run([defaults("w_setvar", name="hp", op="set", value="5"), {**defaults("w_ifvar", name="hp", op="is less than", value="10"), "id": "i"}, inc("y", "low")],
           [wire("s", "out", "n1"), wire("n1", "out", "i"), wire("i", "yes", "y")], chain=False)
check("Set variable + If variable", not e and c.vars.get("low") == 1, (e, c.vars))
t0 = time.perf_counter()
c, e = run([defaults("w_rwait", min=100, max=120)])
check("Random wait 100-120 ms", not e and 0.09 < time.perf_counter() - t0 < 1, time.perf_counter() - t0)
c, e = run([defaults("w_stop"), inc("a")])
check("Stop macro ends it (nothing after runs)", not e and "count" not in c.vars, (e, c.vars))

# ================= gaming =================
print("gaming")
c, e = run([defaults("g_autoclick", count=5, cps=200, jitter=0)])
check("Auto clicker: 5 clicks", not e and F.of("btn").count(("btn", "left", True)) == 5, (e, len(F.of("btn"))))
c, e = run([defaults("g_spam", key="e", count=4, rate=200, jitter=0)])
check("Key spam: 4 presses", not e and [x for x in F.of("scan") if x[2]].count(("scan", "e", True)) == 4, (e, F.calls[:10]))
c, e = run([defaults("g_hold", key="w", duration=60)])
check("Hold key", not e and ("scan", "w", True) in F.calls and ("scan", "w", False) in F.calls, (e, F.calls))
c, e = run([defaults("g_combo", keys="q w e", gap=0, hold=0)])
check("Key combo q w e", not e and [x[1] for x in F.of("scan") if x[2]] == ["q", "w", "e"], (e, F.calls))
c, e = run([defaults("g_scan", key="space", action="press")])
check("Game key (scan code)", not e and ("scan", "space", True) in F.calls, (e, F.calls))

# ================= media =================
print("media")
c, e = run([defaults("m_key", **{"do": "next track"}, times=2)])
check("Media: next track ×2", not e and [x for x in F.of("key") if x[2]] == [("key", "media_next", True)] * 2, (e, F.calls))
c, e = run([defaults("m_volume", level=30)])
downs = [x for x in F.of("key") if x[2] and x[1] == "media_volume_down"]
ups = [x for x in F.of("key") if x[2] and x[1] == "media_volume_up"]
check("Set volume 30%: all the way down, then 15 up", not e and len(downs) == 50 and len(ups) == 15, (e, len(downs), len(ups)))

# ================= web & AI (fake server call: nothing is sent) =================
if web:
    print("web & AI")
    for tid, host in [("n_pushover", "pushover"), ("n_discord", "KEY-discord_webhook"), ("n_telegram", "telegram")]:
        c, e = run([defaults(tid, message="Done {n}")], vars={"n": 3})
        check(f"{reg.get(tid).label} builds its message", not e and sent and host in sent[-1][1] and "Done 3" in str(sent[-1][2]), (e, sent[-1:]))
    c, e = run([defaults("n_ai", prompt="Say hi to {n}", name="answer")], vars={"n": "Bo"})
    check("Ask AI (ChatGPT) stores the answer", not e and c.vars.get("answer") == "fake answer" and "Say hi to Bo" in str(sent[-1][2]), (e, c.vars.get("answer")))
    c, e = run([defaults("n_ai", provider="Claude", prompt="Hi", name="answer")])
    check("Ask AI (Claude) stores the answer", not e and c.vars.get("answer") == "fake answer" and "anthropic" in sent[-1][1], (e, c.vars.get("answer")))
    import tempfile
    web.BANKS = Path(tempfile.mkdtemp())
    web.bank_dir("Me").mkdir(); (web.bank_dir("Me") / "a.md").write_text("Color: red", encoding="utf-8")
    c, e = run([{**defaults("n_infobank", bank="Me"), "id": "b"}, {**defaults("n_ai", provider="Claude", prompt="Hi"), "id": "a"}],
               [wire("s", "out", "a"), wire("b", "text", "a", "input")], chain=False)
    check("Info bank text wires into Ask AI", not e and "Color: red" in str(sent[-1][2]), (e, sent[-1:]))
    real_ask = web.ask_ai
    web.ask_ai = lambda *a, **k: '{"actions": [], "status": "done", "submit": null, "note": "all done"}'
    c, e = run([{**defaults("n_ai_form", ax1=0, ay1=0, ax2=300, ay2=200), "id": "f"}, inc("y", "ok")],
               [wire("s", "out", "f"), wire("f", "out", "y")], chain=False)
    web.ask_ai = real_ask
    check("AI fill form finishes and sets form_done / form_log", not e and c.vars.get("form_done") is True
          and c.vars.get("form_log") == "1. all done" and c.vars.get("ok") == 1, (e, c.vars))
    web.http = real_http
    from http.server import BaseHTTPRequestHandler, HTTPServer  # noqa: E402

    class _H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(b'{"data": {"price": 42}}')

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    c, e = run([defaults("n_http", url=f"http://127.0.0.1:{srv.server_port}/x", path="data.price", name="price")])
    check("Web request reads data.price", not e and str(c.vars.get("price")) == "42", (e, c.vars.get("price")))
    web.keys.need = real_need
    if not (web.keys.get("discord_webhook") if hasattr(web.keys, "get") else None):
        c, e = run([defaults("n_discord")])
        check("Missing key is a clear error", e and "Discord" in str(e.get("msg")), e)

# ================= python =================
if "n_python" in reg.types:
    print("python")
    c, e = run([defaults("n_python", code="out = a * 3", a=21, name="result")])
    check("Python code from someone else stays blocked until trusted", e and "trusted" in str(e.get("msg")), e)
    from core import trust
    real_trusted, trust.trusted = trust.trusted, lambda code: True   # as if you clicked Trust (nothing saved)
    c, e = run([defaults("n_python", code="out = a * 2", a=21, name="result")])
    trust.trusted = real_trusted
    check("Python code (trusted): out = a * 2", not e and c.vars.get("result") == 42, (e, c.vars.get("result")))

# ================= Then do (Find text / Find image) =================
print("then do")
order = []
R.registry.add(R.ActionType("t_find", "find", "", "Test", lambda s, ctx: order.append("find"), [
    {"key": "then", "type": "select", "default": "nothing"}, {"key": "on_fail", "type": "select", "default": "stop"}]))
R.registry.add(R.ActionType("t_rec", "rec", "", "Test", lambda s, ctx: order.append(s.get("m"))))
c, e = run([{"type": "t_find", "id": "f"}, {"type": "t_rec", "m": "then-1", "id": "t1"}, {"type": "t_rec", "m": "then-2", "id": "t2"}, {"type": "t_rec", "m": "next", "id": "x"}],
           [wire("s", "out", "f"), wire("f", "then", "t1"), wire("t1", "out", "t2"), wire("f", "out", "x")], chain=False)
check("Then do runs its whole chain, then Next carries on", not e and order == ["find", "then-1", "then-2", "next"], (e, order))
check("Find text / Find image have a Then do output", all(["then", "Then do"] in reg.get(t).describe()["outs"] for t in ("o_find_text", "v_find_image") if reg.get(t)))

# ================= pause points / step =================
print("pause & step")
p, err, paused = Player(), {}, []
p.on_pause = lambda w: paused.append(w)
g = {"nodes": [{"id": "s", "type": "start", "pos": [0, 0]}, {**defaults("var_change"), "id": "a", "pos": [0, 0]},
               {**defaults("var_change"), "id": "b", "bp": True, "pos": [0, 0]}, {**defaults("var_change"), "id": "c", "pos": [0, 0]}],
     "wires": [wire("s", "out", "a"), wire("a", "out", "b"), wire("b", "out", "c")]}
p.play([], graph=g, anchor=False, on_done=lambda e: err.__setitem__("e", e))
time.sleep(0.3)
at_bp = p.ctx.vars.get("count")
p.step_once(); time.sleep(0.3)
after_step = p.ctx.vars.get("count")
p.pause(False); p.thread.join(3)
check("Pause point stops before its block, Step runs one, Resume finishes",
      at_bp == 1 and after_step == 2 and p.ctx.vars.get("count") == 3 and paused[0] == "b", (at_bp, after_step, p.ctx.vars, paused))

# ================= screen readers: text, color, image (live, on a test window) =================
print("screen (live test window)")
import tkinter as tk  # noqa: E402

root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
root.geometry("+120+120")
cv = tk.Canvas(root, width=640, height=220, bg="white", highlightthickness=0)
cv.pack()
cv.create_rectangle(20, 20, 140, 110, fill="#12AB34", outline="")
cv.create_rectangle(170, 30, 230, 100, fill="#E5242B", outline="#000000", width=4)
cv.create_text(330, 160, text="WHERETAGO 4821", font=("Arial", 40, "bold"), fill="black")
for dx in (420, 520, 600):   # stray green specks: Find color must pick the box, not these
    cv.create_rectangle(dx, 30, dx + 3, 33, fill="#12AB34", outline="")
for _ in range(30):
    root.update(); time.sleep(0.02)
X, Y = root.winfo_rootx(), root.winfo_rooty()
pump = root.update
gx, gy = X + 80, Y + 65
c, e = run([defaults("v_wait_color", x=gx, y=gy, color="#12AB34", timeout=3000)], pump=pump)
check("Wait for color (green box)", not e, e)
c, e = run([{**defaults("v_if_color", x=gx, y=gy, color="#0000FF"), "id": "i"}, inc("y", "blue"), inc("n", "notblue")],
           [wire("s", "out", "i"), wire("i", "yes", "y"), wire("i", "no", "n")], chain=False, pump=pump)
check("If color: not blue goes No", not e and c.vars.get("notblue") == 1, (e, c.vars))
F.pos = [gx, gy]
c, e = run([{**defaults("v_if_color", color="#12AB34"), "id": "i"}, inc("y", "green")], [wire("s", "out", "i"), wire("i", "yes", "y")], chain=False, pump=pump)
check("If color with empty X/Y reads under the mouse", not e and c.vars.get("green") == 1, (e, c.vars))
if "v_find_color" in reg.types:
    F.pos = [0, 0]
    c, e = run([defaults("v_find_color", color="#12AB34", tolerance=10, then="move", timeout=2000)], pump=pump)
    check("Find color goes to the green box, not the specks", not e and abs(F.pos[0] - gx) < 6 and abs(F.pos[1] - gy) < 6
          and c.vars.get("found") == (F.pos[0], F.pos[1]) and type(F.pos[0]) is int, (e, F.pos, (gx, gy)))
    c, e = run([{**defaults("v_find_color", color="#0000FF", then="nothing"), "id": "f"}, inc("n", "nf")],
               [wire("s", "out", "f"), wire("f", "no", "n")], chain=False, pump=pump)
    check("Find color: a color that isn't there takes Not found", not e and c.vars.get("nf") == 1, (e, c.vars))
try:
    from PIL import ImageGrab
    vis = sys.modules["dlc_vision"]
    vis.IMAGES.mkdir(parents=True, exist_ok=True)
    ImageGrab.grab((X + 160, Y + 20, X + 240, Y + 110), all_screens=True).save(vis.IMAGES / "_node_test.png")
    c, e = run([defaults("v_find_image", image="_node_test.png", then="click", timeout=3000)], pump=pump)
    ok = not e and F.pos and abs(F.pos[0] - (X + 200)) < 8 and abs(F.pos[1] - (Y + 65)) < 8
    check("Find image finds the red box and clicks it", ok, (e, F.pos, (X + 200, Y + 65)))
    c, e = run([{**defaults("v_if_image", image="_node_test.png"), "id": "i"}, inc("y", "seen")], [wire("s", "out", "i"), wire("i", "yes", "y")], chain=False, pump=pump)
    check("If image on screen", not e and c.vars.get("seen") == 1, (e, c.vars))
    (vis.IMAGES / "_node_test.png").unlink(missing_ok=True)
except Exception as ex:
    check("image blocks", False, ex)
if "o_find_text" in reg.types:
    area = {"area": [X, Y + 110, X + 640, Y + 220]}
    c, e = run([defaults("o_find_text", text="4821", then="move cursor", timeout=6000, **area)], pump=pump)
    check("Find text finds 4821 and moves there", not e and F.pos and Y + 120 < F.pos[1] < Y + 215, (e, F.pos))
    c, e = run([defaults("o_wait_text", text="WHERETAGO", timeout=6000, **area)], pump=pump)
    check("Wait for text", not e, e)
    c, e = run([{**defaults("o_if_text", text="BANANA", **area), "id": "i"}, inc("n", "missing")], [wire("s", "out", "i"), wire("i", "no", "n")], chain=False, pump=pump)
    check("If text on screen: missing goes No", not e and c.vars.get("missing") == 1, (e, c.vars))
    c, e = run([defaults("o_read_text", name="txt", **area)], pump=pump)
    check("Read text into variable", not e and "4821" in str(c.vars.get("txt")), (e, c.vars.get("txt")))
    v, e = value_of("o_text_on", text="WHERETAGO", **area)
    check("Text on screen? gives yes", not e and v in (True, "True"), (e, v))
root.destroy()

# ================= Excel (hidden temp workbook) =================
xl_mod = sys.modules.get("dlc_office")
if xl_mod:
    print("excel")
    try:
        xl = xl_mod._excel(); had = xl.Workbooks.Count
        f = str(Path(tempfile.mkdtemp()) / "nodes.xlsx")
        wb = xl.Workbooks.Add(); wb.SaveAs(f); name = wb.Name; wb.Close(False)
        c, e = run([defaults("x_open", path=f), defaults("x_write", workbook=name, cell="A1", value="Title"),
                    defaults("x_next_row", workbook=name, name="row"), defaults("x_write", workbook=name, cell="A{row}", value="{item}"),
                    defaults("x_read", workbook=name, cell="A2", name="got"), defaults("x_save", workbook=name)], vars={"item": "Essay"})
        check("Excel: open, write, next row, read, save", not e and c.vars.get("row") == 2 and c.vars.get("got") == "Essay", (e, c.vars))
        c, e = run([defaults("x_macro", macro="NoSuchMacro123")])
        check("Run Excel macro: a missing macro is a clear error", bool(e), e)
        for i in range(xl.Workbooks.Count, 0, -1):
            if xl.Workbooks(i).Name == name:
                xl.Workbooks(i).Close(False)
        if had == 0 and xl.Workbooks.Count == 0:
            xl.Quit()
        elif had == 0:
            xl.Visible = False
    except Exception as ex:
        check("Excel blocks (needs Excel)", False, ex)

IN._backend, IN.cursor = REAL_BACKEND, REAL_CURSOR
missing = sorted(set(reg.types) - tested - {"t_mark", "t_find", "t_rec", "t_snap", "start"})
print("\nblock types not run here:", ", ".join(missing) or "none")
print("all passed" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
