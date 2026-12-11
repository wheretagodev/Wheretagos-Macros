"""Workflow Pack DLC: control flow + desktop automation."""
import ctypes
import os
import random
import time
from ctypes import wintypes

from core import inputs as IN
from core.inputs import sleep
from core.flow import BRANCH, NotFound, branch
from core.player import StopMacro
from core.registry import ActionType

u32 = ctypes.WinDLL("user32")   # private handles: argtypes set here must not leak into pywebview
_k32 = ctypes.WinDLL("kernel32")


# ---------- windows ----------
def _windows():
    out = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        if u32.IsWindowVisible(h):
            n = u32.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u32.GetWindowTextW(h, b, n + 1)
                out.append((h, b.value))
        return True

    u32.EnumWindows(cb, 0)
    return out


def find_window(title):
    title = title.lower().strip()
    for h, t in _windows():
        if title in t.lower():
            return h
    return None


def focus(h):
    if u32.IsIconic(h):
        u32.ShowWindow(h, 9)
    # Windows only lets the foreground app change focus; a tapped Alt lifts that lock.
    u32.keybd_event(0x12, 0, 0, 0)
    u32.keybd_event(0x12, 0, 2, 0)
    u32.SetForegroundWindow(h)
    u32.BringWindowToTop(h)


# ---------- clipboard ----------
def set_clipboard(text):
    k32 = _k32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    data = text.encode("utf-16-le") + b"\0\0"
    for _ in range(10):
        if u32.OpenClipboard(0):
            break
        time.sleep(0.02)
    else:
        raise RuntimeError("Clipboard is busy")
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(data))
        ctypes.memmove(k32.GlobalLock(h), data, len(data))
        k32.GlobalUnlock(h)
        u32.SetClipboardData(13, h)  # CF_UNICODETEXT
    finally:
        u32.CloseClipboard()


# ---------- steps ----------
def run_label(step, ctx):
    pass


def run_goto(step, ctx):
    key = (ctx.cur, "goto")
    times = int(step.get("times", 0))
    done = ctx.counters.get(key, 0)
    if times and done >= times:
        ctx.counters[key] = 0          # reset so an outer loop can run it again
        return None
    ctx.counters[key] = done + 1
    return {"goto": step.get("label", "")}


def run_macro(step, ctx):
    if ctx.depth >= 8:
        raise RuntimeError("Run macro nested too deep (8 levels)")
    m = ctx.load_macro(step.get("macro")) if ctx.load_macro else None
    if not m:
        raise RuntimeError("Run macro: the chosen macro no longer exists")
    ctx.depth += 1
    try:
        for _ in range(max(1, int(step.get("times", 1)))):
            if m.get("graph"):
                from core.graph import GraphRunner
                GraphRunner(m["graph"], ctx).run()
            else:
                ctx.run_steps(m["steps"])
            if ctx.stop.is_set():
                return
    finally:
        ctx.depth -= 1


def run_launch(step, ctx):
    target = step.get("target", "").strip()
    if not target:
        raise RuntimeError("Launch: nothing to open")
    target = os.path.expandvars(ctx.expand(target))
    args = ctx.expand(step.get("args", "")).strip()
    os.startfile(target, arguments=args) if args else os.startfile(target)
    if hasattr(ctx, "rearm"):
        ctx.rearm()   # focus guard: the app that opens is the macro's window from now on


def _file(step, ctx):
    from pathlib import Path
    return Path(os.path.expandvars(ctx.expand(step.get("path", "")).strip().strip('"'))).expanduser()


def run_write_file(step, ctx):
    """Add a line to (or replace) a text file, e.g. a to-do list you keep open in Notepad."""
    f = _file(step, ctx)
    f.parent.mkdir(parents=True, exist_ok=True)
    text = ctx.expand(str(step.get("text", "")))
    if step.get("mode", "add a line") == "add a line":
        with f.open("a", encoding="utf-8") as fh:
            if f.exists() and f.stat().st_size and not f.read_text(encoding="utf-8", errors="replace").endswith("\n"):
                fh.write("\n")
            fh.write(text + "\n")
    else:
        f.write_text(text, encoding="utf-8")


def run_read_file(step, ctx):
    f = _file(step, ctx)
    if not f.exists():
        raise RuntimeError(f"No file at {f}")
    lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
    which = step.get("which", "whole file")
    ctx.vars[step.get("name", "text").strip().strip("{}") or "text"] = (
        "\n".join(lines) if which == "whole file" else (lines[-1] if lines else "") if which == "last line" else len(lines))


def run_focus(step, ctx):
    end = time.perf_counter() + step.get("timeout", 5000) / 1000
    while not ctx.stop.is_set():
        h = find_window(step.get("title", ""))
        if h:
            focus(h)
            pid = ctypes.c_ulong()
            u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if hasattr(ctx, "rearm"):
                ctx.rearm(pid.value or None)   # focus guard follows the window this step put in front
            return
        if time.perf_counter() >= end:
            if step.get("on_fail", "stop") == "stop":
                raise NotFound(f"No window matching '{step.get('title')}'")
            return
        sleep(0.1, ctx.stop)


def run_place(step, ctx):
    """Put a window at a fixed spot and size, so every position in the macro lines up the same way."""
    h = find_window(ctx.expand(step.get("title", "")))
    if not h:
        if step.get("on_fail", "stop") == "stop":
            raise NotFound(f"No window matching '{step.get('title')}'")
        return
    if u32.IsZoomed(h) or u32.IsIconic(h):
        u32.ShowWindow(h, 9)   # SW_RESTORE: a maximized window ignores a new size
    r = wintypes.RECT()
    u32.GetWindowRect(h, ctypes.byref(r))
    w = int(step.get("width", 0) or 0) or r.right - r.left
    hh = int(step.get("height", 0) or 0) or r.bottom - r.top
    u32.MoveWindow(h, int(step.get("left", 0) or 0), int(step.get("top", 0) or 0), w, hh, True)   # not x/y: humanize would jitter those


def run_wait_window(step, ctx):
    want_open = step.get("state", "appears") == "appears"
    end = time.perf_counter() + step.get("timeout", 10000) / 1000
    while not ctx.stop.is_set():
        if bool(find_window(step.get("title", ""))) == want_open:
            if want_open and hasattr(ctx, "rearm"):
                ctx.rearm()
            return
        if time.perf_counter() >= end:
            if step.get("on_fail", "stop") == "stop":
                raise NotFound(f"Timed out waiting for '{step.get('title')}' to {step.get('state', 'appear')}")
            return
        sleep(0.1, ctx.stop)


def run_clipboard(step, ctx):
    set_clipboard(ctx.expand(step.get("text", "")))
    if step.get("paste", "no") == "yes":
        IN.key("ctrl_l", True)
        try:
            IN.tap("v", 0.02)
        finally:
            IN.key("ctrl_l", False)


def get_clipboard():
    u32.GetClipboardData.restype = ctypes.c_void_p
    k32 = _k32
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    if not u32.OpenClipboard(0):
        return ""
    try:
        h = u32.GetClipboardData(13)
        if not h:
            return ""
        p = k32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p)
        finally:
            k32.GlobalUnlock(h)
    finally:
        u32.CloseClipboard()


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def run_set_var(step, ctx):
    name = step.get("name", "x").strip()
    op = step.get("op", "set")
    if op == "from clipboard":
        ctx.vars[name] = get_clipboard()
        return
    val = ctx.expand(step.get("value", ""))
    if op == "add":
        cur, inc = _num(ctx.vars.get(name, 0)) or 0, _num(val)
        if inc is None:
            raise RuntimeError(f"Can't add '{val}' to {name}: not a number")
        ctx.vars[name] = cur + inc
    else:
        n = _num(val)
        ctx.vars[name] = n if n is not None and val.strip() != "" else val


OPS = ["is", "is not", "is more than", "is less than", "is at least", "is at most", "contains",
       "doesn't contain", "starts with", "ends with", "is empty", "is not empty", "is a number"]
NO_VALUE = ["is empty", "is not empty", "is a number"]
OLD_OPS = {"==": "is", "!=": "is not", ">": "is more than", "<": "is less than", ">=": "is at least", "<=": "is at most"}


def check(a, op, b):
    """The plain-words comparisons used by If variable. Numbers compare as numbers when both are."""
    op = OLD_OPS.get(op, op)
    sa, sb = str(a).strip(), str(b).strip()
    na, nb = _num(sa), _num(sb)
    if op == "is":
        return na == nb if na is not None and nb is not None else sa.lower() == sb.lower()
    if op == "is not":
        return not check(a, "is", b)
    if op in ("is more than", "is less than", "is at least", "is at most"):
        if na is None or nb is None:
            return False
        return {"is more than": na > nb, "is less than": na < nb, "is at least": na >= nb, "is at most": na <= nb}[op]
    if op == "contains":
        return sb.lower() in sa.lower()
    if op == "doesn't contain":
        return sb.lower() not in sa.lower()
    if op == "starts with":
        return sa.lower().startswith(sb.lower())
    if op == "ends with":
        return sa.lower().endswith(sb.lower())
    if op == "is empty":
        return sa == ""
    if op == "is not empty":
        return sa != ""
    if op == "is a number":
        return na is not None
    raise RuntimeError(f"Unknown check '{op}'")


def compare(a, op, b):
    na, nb = _num(a), _num(b)
    if op in (">", "<", ">=", "<=") and (na is None or nb is None):
        return False
    return {"==": lambda: (na == nb) if na is not None and nb is not None else str(a) == str(b),
            "!=": lambda: not compare(a, "==", b),
            ">": lambda: na > nb, "<": lambda: na < nb, ">=": lambda: na >= nb, "<=": lambda: na <= nb,
            "contains": lambda: str(b).lower() in str(a).lower()}[op]()


def run_if_var(step, ctx):
    a = ctx.vars.get(step.get("name", "x").strip().strip("{}"), "")
    hit = check(a, step.get("op", "is"), ctx.expand(step.get("value", "")))
    return branch(step, hit)


def run_random_wait(step, ctx):
    lo, hi = sorted((step.get("min", 200), step.get("max", 800)))
    sleep(random.uniform(lo, hi) / 1000 / ctx.speed, ctx.stop)


def run_stop(step, ctx):
    raise StopMacro()


FAIL = {"key": "on_fail", "label": "If not found", "type": "select", "default": "stop", "options": ["stop", "continue"]}


def register(registry):
    G = "Workflow"
    registry.add(ActionType("w_label", "Label", "⚑", G, run_label, [
        {"key": "label", "label": "Name", "type": "text", "default": "start"}], "{label}"))
    registry.add(ActionType("w_goto", "Go to label", "↺", G, run_goto, [
        {"key": "label", "label": "Label", "type": "text", "default": "start"},
        {"key": "times", "label": "Times (0 = forever)", "type": "number", "default": 3, "min": 0}],
        "→ {label} ×{times}"))
    registry.add(ActionType("w_macro", "Run macro", "▶", G, run_macro, [
        {"key": "macro", "label": "Macro", "type": "macro", "default": ""},
        {"key": "times", "label": "Times", "type": "number", "default": 1, "min": 1}], "{macro} ×{times}"))
    registry.add(ActionType("w_launch", "Open app / file / link", "↗", G, run_launch, [
        {"key": "target", "label": "Program, file or link", "type": "program", "default": "notepad.exe"},
        {"key": "args", "label": "Arguments (optional)", "type": "text", "default": ""}], "{target}"))
    registry.add(ActionType("w_wfile", "Write to text file", "file", G, run_write_file, [
        {"key": "path", "label": "File", "type": "text", "default": r"%USERPROFILE%\Documents\todo.txt"},
        {"key": "mode", "label": "Do", "type": "select", "default": "add a line", "options": ["add a line", "replace the file"]},
        {"key": "text", "label": "Text ({vars} work, or wire one in)", "type": "text", "default": "- {item_title} (due {item_date})"}],
        "{mode}: {text}"))
    registry.add(ActionType("w_rfile", "Read text file", "file", G, run_read_file, [
        {"key": "path", "label": "File", "type": "text", "default": r"%USERPROFILE%\Documents\todo.txt"},
        {"key": "which", "label": "Read", "type": "select", "default": "whole file", "options": ["whole file", "last line", "number of lines"]},
        {"key": "name", "label": "Save to variable", "type": "text", "default": "text"}], "{which} → {name}"))
    from core import graph
    graph.OUTPUTS["w_rfile"] = {"text": lambda s, c: c.vars.get(s.get("name", "text").strip().strip("{}") or "text")}
    registry.add(ActionType("w_focus", "Focus window", "▣", G, run_focus, [
        {"key": "title", "label": "Title contains", "type": "text", "default": "Notepad"},
        {"key": "timeout", "label": "Wait up to ms", "type": "number", "default": 5000, "min": 0}, FAIL],
        "“{title}”"))
    registry.add(ActionType("w_place", "Set window position & size", "window", G, run_place, [
        {"key": "title", "label": "Title contains", "type": "text", "default": "Notepad"},
        {"key": "left", "label": "Left", "type": "number", "default": 0},
        {"key": "top", "label": "Top", "type": "number", "default": 0},
        {"key": "width", "label": "Width (0 = keep)", "type": "number", "default": 1280, "min": 0},
        {"key": "height", "label": "Height (0 = keep)", "type": "number", "default": 800, "min": 0}, FAIL],
        "“{title}” at {left}, {top}, {width}×{height}"))
    registry.add(ActionType("w_waitwin", "Wait for window", "⧗", G, run_wait_window, [
        {"key": "title", "label": "Title contains", "type": "text", "default": "Notepad"},
        {"key": "state", "label": "Until it", "type": "select", "default": "appears", "options": ["appears", "closes"]},
        {"key": "timeout", "label": "Timeout ms", "type": "number", "default": 10000, "min": 0}, FAIL],
        "“{title}” {state}"))
    registry.add(ActionType("w_clip", "Set clipboard", "⎘", G, run_clipboard, [
        {"key": "text", "label": "Text", "type": "text", "default": ""},
        {"key": "paste", "label": "Paste it", "type": "select", "default": "no", "options": ["no", "yes"]}],
        "“{text}”"))
    registry.add(ActionType("w_setvar", "Set variable", "𝑥", G, run_set_var, [
        {"key": "name", "label": "Name", "type": "text", "default": "count"},
        {"key": "op", "label": "Do", "type": "select", "default": "set", "options": ["set", "add", "from clipboard"]},
        {"key": "value", "label": "Value ({vars}, {random:1-6}, {date}…)", "type": "text", "default": "0"}],
        "{name} {op} {value}"))
    registry.add(ActionType("w_ifvar", "If variable", "⋔", G, run_if_var, [
        {"key": "name", "label": "Variable", "type": "text", "default": "count"},
        {"key": "op", "label": "Check", "type": "select", "default": "is less than", "options": OPS},
        {"key": "value", "label": "Value (text, number or {variable})", "type": "text", "default": "10",
         "show_if": {"op": [o for o in OPS if o not in NO_VALUE]}},
        *BRANCH],
        "{name} {op} {value}  ·  yes: {yes_do}, no: {no_do}"))
    registry.add(ActionType("w_rwait", "Random wait", "⁇", G, run_random_wait, [
        {"key": "min", "label": "Min ms", "type": "number", "default": 200, "min": 0},
        {"key": "max", "label": "Max ms", "type": "number", "default": 800, "min": 0}], "{min}–{max}ms"))
    registry.add(ActionType("w_stop", "Stop macro", "■", G, run_stop, [], "end here"))
