"""Core (free, built-in) step types: mouse + keyboard."""
from . import inputs as IN
from .inputs import glide, sleep
from .registry import ActionType, registry

BTN = {"key": "button", "label": "Button", "type": "select", "default": "left",
       "options": ["left", "right", "middle"]}
AT = {"type": "point", "keys": ["x", "y"], "label": "At"}
TO = {"type": "point", "keys": ["x", "y"], "label": "To"}
FROM = {"type": "point", "keys": ["x1", "y1"], "label": "From"}
DUR = {"key": "duration", "label": "Duration ms", "type": "number", "default": 250, "min": 0}
KEY = {"key": "key", "label": "Key", "type": "key", "default": "a"}


def _d(step, ctx, k="duration"):
    return step.get(k, 0) / 1000 / ctx.speed


def _pt(step, kx="x", ky="y"):
    """A step's point; an empty X or Y means "where the mouse is now"."""
    cur = IN.cursor()
    return tuple(c if step.get(k) in (None, "") else int(float(step[k])) for k, c in ((kx, cur[0]), (ky, cur[1])))


def run_click(step, ctx):
    IN.move_to(*_pt(step))
    b = step.get("button", "left")
    n = int(step.get("count", 1) or 1)
    for i in range(n):
        IN.click(b)
        if i < n - 1 and not sleep(0.04, ctx.stop):
            return


def run_move(step, ctx):
    if IN.cursor_locked():
        return  # a game holds the pointer: jumping it would flick the camera (use Turn for that)
    glide(*_pt(step), _d(step, ctx), ctx.stop, step.get("path"), ctx.curve)


def run_caret(step, ctx):
    """Move to (or click) the blinking text cursor: where typing would land right now."""
    from . import caret
    from .flow import NotFound
    found = caret.find()
    if not found:
        ctx.vars.update(caret_x=None, caret_y=None)
        if step.get("on_fail", "stop") == "stop":
            raise NotFound("No text cursor found (click into a text field first)")
        return None
    x, y, _how = found
    x, y = x + int(step.get("offset_x", 0) or 0), y + int(step.get("offset_y", 0) or 0)
    ctx.vars.update(caret_x=x, caret_y=y)
    act = step.get("then", "move")
    if act != "nothing" and not IN.cursor_locked():
        glide(x, y, _d(step, ctx), ctx.stop, None, ctx.curve)
    if act == "click":
        IN.click("left")
    return None


def run_drag(step, ctx):
    b = step.get("button", "left")
    IN.move_to(*_pt(step, "x1", "y1"))
    IN.button(b, True)
    try:
        sleep(0.03, ctx.stop)
        glide(*_pt(step), _d(step, ctx), ctx.stop, step.get("path"), ctx.curve)
    finally:
        IN.button(b, False)  # never leave a button stuck down


def run_turn(step, ctx):
    """Move the mouse BY an amount (relative), optionally holding a button: turns game cameras
    (Roblox: hold right), which ignore jumps to a screen position."""
    b = step.get("button", "right")
    b = None if b == "none" else b
    if b:
        IN.button(b, True)
    try:
        if b:
            sleep(0.03, ctx.stop)
        IN.turn(int(step.get("dx", 0)), int(step.get("dy", 0)), _d(step, ctx), ctx.stop, step.get("path"))
    finally:
        if b:
            IN.button(b, False)


def run_mouse_down(step, ctx):
    IN.move_to(*_pt(step))
    IN.button(step.get("button", "left"), True)
    ctx.held_buttons.add(step.get("button", "left"))


def run_mouse_up(step, ctx):
    IN.move_to(*_pt(step))
    IN.button(step.get("button", "left"), False)
    ctx.held_buttons.discard(step.get("button", "left"))


def run_scroll(step, ctx):
    IN.move_to(*_pt(step))
    IN.scroll(step.get("dx", 0), step.get("dy", -1))


def run_key_down(step, ctx):
    IN.key(step["key"], True)
    ctx.held_keys.add(step["key"])


def run_key_up(step, ctx):
    IN.key(step["key"], False)
    ctx.held_keys.discard(step["key"])


def run_key_tap(step, ctx):
    IN.tap(step["key"], _d(step, ctx, "hold"), ctx.stop)


def run_wait(step, ctx):
    pass  # the step's own delay does the waiting


def run_repeat(step, ctx):
    """Run steps #start..#end (1-based, inclusive) `times` times (0 = until stopped), then carry
    on after whichever comes last: this step or the block."""
    steps, me, top = ctx.cur_steps, ctx.cur_index, ctx.cur_top
    a, b = sorted((int(step.get("start", 1)) - 1, int(step.get("end", 1)) - 1))
    a, b = max(0, a), min(len(steps) - 1, b)
    if a > b:
        raise RuntimeError("Repeat: those step numbers don't exist")
    times = int(step.get("times", 3))
    n = 0
    while (times == 0 or n < times) and not ctx.stop.is_set():
        ctx.run_steps(steps, ctx.loop, top=top, start=a, end=b + 1, skip=me)
        n += 1
    ctx.cur_steps, ctx.cur_index, ctx.cur_top = steps, me, top
    return {"index": b + 1} if b > me else None


ROWS_FIELDS = [
    {"key": "file", "label": "Spreadsheet (.csv or .xlsx; first row = column names)", "type": "text",
     "default": r"%USERPROFILE%\Documents\people.csv"},
    {"key": "sheet", "label": "Sheet (.xlsx only, empty = first)", "type": "text", "default": ""},
]


def run_for_rows(step, ctx):
    """Like Repeat steps, once per spreadsheet row: each column becomes a {variable} for that round."""
    from .table import read_rows, set_row
    _, rows = read_rows(ctx.expand(step.get("file", "")), ctx.expand(step.get("sheet", "")))
    steps, me, top = ctx.cur_steps, ctx.cur_index, ctx.cur_top
    a, b = sorted((int(step.get("start", 1)) - 1, int(step.get("end", 1)) - 1))
    a, b = max(0, a), min(len(steps) - 1, b)
    if a > b:
        raise RuntimeError("For each row: those step numbers don't exist")
    for n, row in enumerate(rows, 1):
        if ctx.stop.is_set():
            break
        set_row(ctx, n, row)
        ctx.run_steps(steps, ctx.loop, top=top, start=a, end=b + 1, skip=me)
    ctx.cur_steps, ctx.cur_index, ctx.cur_top = steps, me, top
    return {"index": b + 1} if b > me else None


for a in [
    ActionType("click", "Click", "◉", "Mouse", run_click,
               [AT, BTN, {"key": "count", "label": "Clicks", "type": "number", "default": 1, "min": 1}],
               "{button} ×{count} at {x}, {y}"),
    ActionType("move", "Move to", "➚", "Mouse", run_move, [TO, DUR], "to {x}, {y} in {duration}ms"),
    ActionType("caret", "Move to text cursor", "type", "Mouse", run_caret, [
        {"key": "then", "label": "Then", "type": "select", "default": "move", "options": ["move", "click", "nothing"]},
        {"key": "offset_x", "label": "Offset X", "type": "number", "default": 0},
        {"key": "offset_y", "label": "Offset Y", "type": "number", "default": 0},
        DUR,
        {"key": "on_fail", "label": "If no text cursor", "type": "select", "default": "stop", "options": ["stop", "continue"]}],
        "{then} · x/y in caret_x, caret_y"),
    ActionType("drag", "Click & drag to", "⇢", "Mouse", run_drag, [FROM, TO, BTN, DUR],
               "{x1}, {y1} → {x}, {y}"),
    ActionType("turn", "Turn camera (move by)", "turn", "Mouse", run_turn, [
        {"key": "dx", "label": "Right (+) / left (-) px", "type": "number", "default": 300},
        {"key": "dy", "label": "Down (+) / up (-) px", "type": "number", "default": 0},
        {"key": "button", "label": "Hold", "type": "select", "default": "right",
         "options": ["right", "none", "left", "middle"]},
        DUR], "{dx}, {dy} holding {button}"),
    ActionType("mouse_down", "Mouse down", "▼", "Mouse", run_mouse_down, [AT, BTN], "{button} at {x}, {y}"),
    ActionType("mouse_up", "Mouse up", "▲", "Mouse", run_mouse_up, [AT, BTN], "{button} at {x}, {y}"),
    ActionType("scroll", "Scroll", "↕", "Mouse", run_scroll,
               [AT, {"key": "dy", "label": "Amount", "type": "number", "default": -3}], "{dy} at {x}, {y}"),
    ActionType("key_down", "Key down", "⤓", "Keyboard", run_key_down, [KEY], "{key}"),
    ActionType("key_up", "Key up", "⤒", "Keyboard", run_key_up, [KEY], "{key}"),
    ActionType("key_tap", "Key press", "⌨", "Keyboard", run_key_tap,
               [KEY, {"key": "hold", "label": "Hold ms", "type": "number", "default": 30, "min": 0}], "{key}"),
    ActionType("wait", "Wait", "◷", "Flow", run_wait, [], "pause"),
    ActionType("repeat", "Repeat steps", "repeat", "Flow", run_repeat, [
        {"key": "start", "label": "From step #", "type": "number", "default": 1, "min": 1},
        {"key": "end", "label": "To step #", "type": "number", "default": 1, "min": 1},
        {"key": "times", "label": "Times (0 = until stopped)", "type": "number", "default": 3, "min": 0}],
        "steps {start} to {end}, {times} times"),
    ActionType("for_rows", "For each spreadsheet row", "table", "Flow", run_for_rows, [
        *ROWS_FIELDS,
        {"key": "start", "label": "From step #", "type": "number", "default": 1, "min": 1},
        {"key": "end", "label": "To step #", "type": "number", "default": 1, "min": 1}],
        "steps {start} to {end} for each row of {file}"),
]:
    registry.add(a)
