"""Node-graph macros: blocks joined by wires, like signals.

A graph macro stores {"nodes": [...], "wires": [...]} instead of a step list.
  node: {"id", "type", "pos": [x, y], ...the same fields a list step has (delay, enabled, note...)}
  wire: {"from": [node_id, out_port], "to": [node_id, in_port]}

Two kinds of wire:
  flow  (to port "in"): what runs next. An output may fan out to several blocks: the first runs on
        the same thread, the others start in parallel (a signal splitting). Wires may loop back.
  value (to a field key): carries a result (a found x/y, read text, a number) into another block's
        field, read the moment that block runs. Value blocks (Math, Variable...) have no flow.

Every list step type works as a node. Its outputs come from its fields:
  "If ..." steps -> Yes / No        detectors with "If not found" -> Next / Not found
  Repeat -> Loop (runs that branch N times) / Done        Stop macro -> none
An unwired "Not found" still stops the macro with the error, like the list editor does.
Several Start blocks run side by side.
Loops (Repeat, For, While) run their Loop wire to its end each round; a Break block inside
ends the nearest loop (it carries on from Done) or stops the macro.
A Step list block holds a plain step list (an old-style macro) and plays it as one block.
"""
import copy
import json
import random
import threading
import time

from . import flow, inputs as IN
from .inputs import sleep_until
from .paths import DATA
from .player import CATCH_UP, StopMacro, humanize
from .registry import ActionType, registry

FLOW_IN = "in"
# list-editor flow fields that wires replace in the node editor
WIRED_FIELDS = {"yes_do", "yes_label", "no_do", "no_label", "on_fail"}

# value outputs of step types (DLCs included; harmless while a DLC is off): port -> read(step, ctx)
OUTPUTS = {
    "o_find_text": {"x": lambda s, c: c.vars.get("found_x"), "y": lambda s, c: c.vars.get("found_y"),
                    "text": lambda s, c: c.vars.get("found_text")},
    "v_find_image": {"x": lambda s, c: (c.vars.get("found") or (None, None))[0],
                     "y": lambda s, c: (c.vars.get("found") or (None, None))[1]},
    "caret": {"x": lambda s, c: c.vars.get("caret_x"), "y": lambda s, c: c.vars.get("caret_y")},
    "o_read_text": {"text": lambda s, c: c.vars.get((s.get("name", "text").strip().strip("{}") or "text"))},
    "w_setvar": {"value": lambda s, c: c.vars.get(s.get("name", "x").strip())},
    "for": {"i": lambda s, c: c.vars.get(s.get("name", "i").strip().strip("{}") or "i")},
    "for_rows": {"row": lambda s, c: c.vars.get("row")},
    "var_change": {"value": lambda s, c: c.vars.get(s.get("name", "").strip().strip("{}") or "count")},
}
LOOPS = ("repeat", "for", "while", "for_rows")


class LoopBreak(Exception):
    """A Break block: ends the nearest loop around it (or just its own branch if there is none)."""


def outs_of(t: ActionType):
    keys = {f.get("key") for f in t.fields}
    if t.id in LOOPS:
        return [["loop", "Loop"], ["out", "Done"]]
    if t.id in ("w_stop", "break"):
        return []
    if t.id == "wait_until":
        return [["out", "Ready"], ["no", "Timed out"]]
    if "yes_do" in keys or t.id in ("decision", "if"):
        return [["yes", "Yes"], ["no", "No"]]
    then = [["then", "Then do"]] if "then" in keys else []   # Find text / Find image: blocks to run on what was found
    if "on_fail" in keys:
        return [["out", "Next"], *then, ["no", "Not found"]]
    return [["out", "Next"], *then]


def values_of(t: ActionType):
    if t.pure:
        return [f["key"] for f in t.fields if f.get("out")] or ["value"]
    return list(OUTPUTS.get(t.id, {}))


class NodeError(RuntimeError):
    def __init__(self, msg, node):
        super().__init__(msg)
        self.node = node


def _coerce(v, like):
    """Fit a wired value to the field it lands in (numbers stay numbers)."""
    if isinstance(like, bool):
        return bool(v)
    if isinstance(like, (int, float)) and not isinstance(v, (int, float)):
        try:
            f = float(str(v).strip())
            return int(f) if isinstance(like, int) and f.is_integer() else f
        except ValueError:
            return like
    if isinstance(like, int) and isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(like, str) and not isinstance(v, str):
        return "" if v is None else str(int(v) if isinstance(v, float) and v.is_integer() else v)
    return v


class GraphRunner:
    def __init__(self, graph, ctx):
        self.ctx = ctx
        self.nodes = {n["id"]: n for n in graph.get("nodes", [])}
        self.flow, self.data = {}, {}
        for w in graph.get("wires", []):
            (a, ap), (b, bp) = w["from"], w["to"]
            if a not in self.nodes or b not in self.nodes:
                continue
            if bp == FLOW_IN:
                self.flow.setdefault((a, ap), []).append(b)
            else:
                self.data[(b, bp)] = (a, ap)
        self.outputs = {}          # node id -> {port: value} from its last run
        self.threads = []
        self.errors = []
        self.lock = threading.Lock()

    # ---------- values ----------
    def value(self, src, port, depth=0):
        node = self.nodes[src]
        t = registry.get(node["type"])
        if t and t.pure:
            if depth > 30:
                raise NodeError("Values are wired in a circle", src)
            return t.pure(self.resolve(node, depth + 1), self.ctx).get(port)
        return self.outputs.get(src, {}).get(port)

    def resolve(self, node, depth=0):
        """The node as a step: its own settings with wired values filled in."""
        step = {k: v for k, v in node.items() if k not in ("id", "pos")}
        for (dst, key), (src, port) in self.data.items():
            if dst == node["id"]:
                v = self.value(src, port, depth)
                if v is not None:
                    step[key] = v if step.get(key) is None else _coerce(v, step[key])
        return step

    # ---------- flow ----------
    def targets(self, nid, port):
        return self.flow.get((nid, port), [])

    def fork(self, nids, due):
        """Fan-out: every target but the first runs on its own thread (with its own timeline)."""
        for n in nids[1:]:
            th = threading.Thread(target=self.chain_safe, args=(n, due), daemon=True, name="wma-branch")
            with self.lock:
                self.threads.append(th)
            th.start()
        return nids[0] if nids else None

    def chain_safe(self, nid, due=None):
        try:
            self.chain(nid, due)
        except LoopBreak:
            pass
        except StopMacro:
            self.ctx.stop.set()
        except Exception as e:
            with self.lock:
                self.errors.append(e)
            self.ctx.stop.set()

    def chain(self, nid, due=None):
        """Run from a node until the wires run out. Returns when this branch ends."""
        ctx = self.ctx
        due = [due]
        while nid and not ctx.stop.is_set():
            node = self.nodes.get(nid)
            if node is None:
                return
            if node.get("enabled", True) is False:   # switched off: the signal passes straight through
                nid = self.fork(self.targets(nid, "out") or self.targets(nid, "yes"), due[0])
                continue
            nid = self.step(node, due)

    def step(self, node, due):
        ctx, nid = self.ctx, node["id"]
        t = registry.get(node["type"])
        if t is None:
            raise NodeError(f"Block type '{node['type']}' needs a DLC that isn't enabled", nid)
        if t.pure:
            return None
        try:
            step = self.resolve(node)
        except NodeError:
            raise
        except Exception as e:
            raise NodeError(str(e) or repr(e), nid)
        if ctx.anchor and step.get("win"):
            step = ctx.follow(step)
        if ctx.hz:
            step = humanize(step, ctx.hz)
        if ctx.checkpoint(nid, node.get("bp")):   # paused (debug): start the wait from now
            due[0] = None
        # same fixed timeline as the list player: overhead never piles up
        if due[0] is None:
            due[0] = time.perf_counter()
        due[0] += step.get("delay", 0) / 1000 / ctx.speed
        if not sleep_until(due[0], ctx.stop):
            return None
        ctx.top_i = nid
        if ctx.on_step:
            ctx.on_step(nid, ctx.loop)

        if node["type"] in LOOPS:
            self.loop(node, step, due)
            due[0] = time.perf_counter()
            return self.fork(self.targets(nid, "out"), due[0])
        if node["type"] == "wait_until":
            return self.wait_until(node, step, due)

        for k in WIRED_FIELDS:
            step.pop(k, None)
        step["yes_do"] = step["no_do"] = "continue"   # wires decide where yes/no go
        step["on_fail"] = "stop"                        # raises NotFound, taken as the "Not found" wire
        me = threading.get_ident()
        slept = ctx.stop.slept.get(me, 0.0)
        flow.take()
        port = "out"
        try:
            t.run(step, ctx)
        except flow.NotFound as e:
            if not self.targets(nid, "no"):
                raise NodeError(str(e), nid)
            port = "no"
        except (StopMacro, NodeError, LoopBreak):
            raise
        except Exception as e:
            raise NodeError(str(e) or repr(e), nid)
        hit = flow.take()
        if hit is not None and outs_of(t)[0][0] == "yes":
            port = "yes" if hit else "no"
        if node["type"] in OUTPUTS:
            self.outputs[nid] = {k: f(step, ctx) for k, f in OUTPUTS[node["type"]].items()}
        ideal = due[0] + (ctx.stop.slept.get(me, 0.0) - slept)
        now = time.perf_counter()
        due[0] = ideal if now - ideal < CATCH_UP else now
        if port == "out" and self.targets(nid, "then"):   # "Then do": its chain runs to the end, then Next carries on
            for b in self.targets(nid, "then"):
                self.chain(b, due[0])
            due[0] = time.perf_counter()
        return self.fork(self.targets(nid, port), due[0])

    def wait_until(self, node, step, due):
        """Check the wired Yes/No every few ms until it's yes (Ready) or the time limit passes (Timed out)."""
        nid, every = node["id"], max(20, int(_num(step.get("every", 250)) or 250)) / 1000
        limit = _num(step.get("timeout", 0)) or 0
        end, port = time.perf_counter() + limit, "out"
        while not truthy(self.resolve(node).get("cond", "yes")):
            if limit and time.perf_counter() >= end:
                if not self.targets(nid, "no"):
                    raise NodeError(f"Waited {limit:g} s and it never became yes", nid)
                port = "no"
                break
            if self.ctx.stop.wait(every):
                return None
        due[0] = time.perf_counter()
        return self.fork(self.targets(nid, port), due[0])

    def loop(self, node, step, due):
        """Repeat N times / For a counter / While a condition holds, running the Loop wire each round."""
        nid, ctx, body = node["id"], self.ctx, self.targets(node["id"], "loop")

        def round_():   # False once a Break ends the loop
            try:
                for b in body:
                    self.chain(b, due[0])
            except LoopBreak:
                return False
            if not body:
                ctx.stop.wait(0.01)   # nothing wired: don't spin a core
            return True
        if node["type"] == "repeat":
            times, n = int(step.get("times", 3)), 0
            while (times == 0 or n < times) and not ctx.stop.is_set() and round_():
                n += 1
        elif node["type"] == "for":
            name = step.get("name", "i").strip().strip("{}") or "i"
            a, b, by = (_num(step.get(k, d)) for k, d in (("from", 1), ("to", 10), ("by", 1)))
            a, b, by = a or 0, b or 0, abs(by or 1)
            i = a
            while (i <= b if a <= b else i >= b) and not ctx.stop.is_set():
                ctx.vars[name] = i
                self.outputs[nid] = {"i": i}
                if not round_():
                    break
                i += by if a <= b else -by
        elif node["type"] == "for_rows":
            from .table import read_rows, set_row
            _, rows = read_rows(ctx.expand(step.get("file", "")), ctx.expand(step.get("sheet", "")))
            for n, row in enumerate(rows, 1):
                if ctx.stop.is_set():
                    break
                set_row(ctx, n, row)
                self.outputs[nid] = {"row": n}
                if not round_():
                    break
        else:   # while: the condition is read again (wired values too) before every round
            most, n = int(step.get("max", 0) or 0), 0
            until = step.get("mode", "while yes") == "until yes"
            while not ctx.stop.is_set() and (most == 0 or n < most):
                if truthy(self.resolve(node).get("cond", "yes")) == until:
                    break
                if not round_():
                    break
                n += 1

    def run(self, start=None):
        """Run every Start block side by side (or just from `start`), wait for all branches."""
        firsts = [start] if start else [n["id"] for n in self.nodes.values() if n["type"] == "start"]
        if not firsts:
            raise RuntimeError("Add a Start block and wire it to the first block")
        self.fork([None] + firsts, None)   # every start on its own thread
        while True:
            with self.lock:
                alive = [t for t in self.threads if t.is_alive()]
            if not alive:
                break
            alive[0].join(0.05)
        if self.errors:
            raise self.errors[0]


# ---------- list -> graph ----------
def from_steps(steps):
    """A step list as a graph: Start, then the steps top to bottom. Labels and go-tos become wires,
    Repeat ranges become a Loop wire (into the block, or into a copy of it if it sits before the Repeat)."""
    labels = {s.get("label"): i for i, s in enumerate(steps) if s.get("type") == "w_label"}

    def entry(j, seen=()):
        while j < len(steps) and steps[j].get("type") in ("w_label", "w_goto"):
            if steps[j]["type"] == "w_goto":
                to = labels.get(steps[j].get("label"))
                if to is None or j in seen:
                    return None
                seen, j = seen + (j,), to
            j += 1
        return f"n{j + 1}" if j < len(steps) else None

    nodes = [{"id": "n0", "type": "start", "pos": [60, 40]}]
    wires = []

    def link(a, port, b):
        if b:
            wires.append({"from": [a, port], "to": [b, FLOW_IN]})
    link("n0", "out", entry(0))
    k = 0
    for i, s in enumerate(steps):
        if s.get("type") in ("w_label", "w_goto"):
            continue
        k += 1
        nid = f"n{i + 1}"
        node = {kk: v for kk, v in s.items() if kk not in WIRED_FIELDS}
        node.update(id=nid, pos=[60, 40 + 120 * k])
        nodes.append(node)
        if "yes_do" in s or s.get("type") in ("v_if_color", "v_if_image", "o_if_text", "w_ifvar"):
            for port, dflt in (("yes", "continue"), ("no", "skip next step")):
                do = s.get(f"{port}_do", dflt)
                if do == "continue":
                    link(nid, port, entry(i + 1))
                elif do == "skip next step":
                    link(nid, port, entry(i + 2))
                elif do == "go to label" and s.get(f"{port}_label") in labels:
                    link(nid, port, entry(labels[s[f"{port}_label"]]))
        elif s.get("type") != "w_stop":
            link(nid, "out", entry(i + 1))
            if s.get("on_fail") == "continue":
                link(nid, "no", entry(i + 1))
    for i, s in enumerate(steps):
        if s.get("type") in ("repeat", "for_rows"):
            _repeat(i, s, steps, nodes, wires, entry, link)
    return {"nodes": nodes, "wires": wires}


def _repeat(i, s, steps, nodes, wires, entry, link):
    rid = f"n{i + 1}"
    node = next(n for n in nodes if n["id"] == rid)
    a, b = sorted((int(s.get("start", 1)) - 1, int(s.get("end", 1)) - 1))
    a, b = max(0, a), min(len(steps) - 1, b)
    node.pop("start", None)
    node.pop("end", None)
    wires[:] = [w for w in wires if w["from"][0] != rid]
    if a > b:
        link(rid, "out", entry(i + 1))
        return
    if a > i:   # block after the Repeat: loop into it; the block's end ends each round
        link(rid, "loop", entry(a))
        wires[:] = [w for w in wires if not (w["from"][0] == f"n{b + 1}" and w["to"][0] == entry(b + 1))]
        link(rid, "out", entry(b + 1))
        return
    # block before (or around) the Repeat: it already ran once in sequence; loop over a copy of it
    ids = {f"n{j + 1}" for j in range(a, b + 1)} - {rid}
    copy = {o: f"{o}_r{i + 1}" for o in ids if any(n["id"] == o for n in nodes)}
    for n in [n for n in nodes if n["id"] in copy]:
        nodes.append({**n, "id": copy[n["id"]], "pos": [n["pos"][0] + 280, n["pos"][1]]})
    for w in [w for w in wires if w["from"][0] in copy and w["to"][0] in copy]:
        wires.append({"from": [copy[w["from"][0]], w["from"][1]], "to": [copy[w["to"][0]], w["to"][1]]})
    first = entry(a)
    link(rid, "loop", copy.get(first))
    link(rid, "out", entry(max(i, b) + 1))


# ---------- node-only blocks ----------
def _num(v):
    try:
        f = float(str(v).strip())
        return int(f) if f.is_integer() else f
    except ValueError:
        return None


CMP = ["is", "is not", ">", "<", ">=", "<=", "contains"]
YN = ["yes", "no"]


def truthy(v):
    """Yes/No of a wired value: False, 0, "", "no", "false", "none" are no."""
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "no", "false", "none", "off")
    return bool(v)


def run_group(step, ctx):
    """Play the block's own step list (labels, Repeat, If... all work inside) on a copy of the
    context: same stop, variables and held keys, its own timeline."""
    sub = copy.copy(ctx)
    sub.due = None
    sub.run_steps(step.get("steps") or [])


def run_break(step, ctx):
    if step.get("do", "exit the loop") == "stop the macro":
        raise StopMacro()
    raise LoopBreak()


# ---------- variables ----------
KEEP = ["reset", "remember"]
VARS_FILE = DATA / "vars.json"   # remembered variables, shared by every macro on this PC


def _vname(s):
    return s.get("name", "").strip().strip("{}")


def _saved():
    try:
        return json.loads(VARS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def prepare_vars(graph, ctx):
    """At Play: every Variable block sets its start value, or the remembered one if it keeps its value."""
    saved = _saved()
    for n in graph.get("nodes", []):
        if n.get("type") == "val_var" and _vname(n):
            start = n.get("start", "0")
            start = _num(start) if _num(start) is not None else start
            ctx.vars[_vname(n)] = saved.get(_vname(n), start) if n.get("keep") == "remember" else start


def keep_vars(graph, ctx):
    """When the macro ends (or is stopped): write the remembered variables back."""
    names = [_vname(n) for n in graph.get("nodes", []) if n.get("type") == "val_var" and n.get("keep") == "remember" and _vname(n)]
    if not names:
        return
    saved = _saved()
    saved.update({k: ctx.vars[k] for k in names if k in ctx.vars and isinstance(ctx.vars[k], (int, float, str, bool))})
    VARS_FILE.parent.mkdir(parents=True, exist_ok=True)
    VARS_FILE.write_text(json.dumps(saved, indent=1), encoding="utf-8")


def run_var_change(step, ctx):
    name = _vname(step) or "count"
    raw = step.get("value", "")
    v = raw if isinstance(raw, (int, float)) else ctx.expand(str(raw))
    op = step.get("op", "add")
    if op == "set to":
        ctx.vars[name] = _num(v) if _num(v) is not None else v
        return
    a, b = _num(ctx.vars.get(name, 0)) or 0, _num(v)
    if b is None:
        raise RuntimeError(f"Can't {op} '{v}': it isn't a number")
    r = {"add": a + b, "subtract": a - b, "multiply by": a * b, "divide by": a / b if b else 0}[op]
    ctx.vars[name] = int(r) if isinstance(r, float) and r.is_integer() else r


def compare(a, op, b):
    na, nb = _num(a), _num(b)
    both = na is not None and nb is not None
    if op in (">", "<", ">=", "<="):
        return both and {">": na > nb, "<": na < nb, ">=": na >= nb, "<=": na <= nb}[op]
    if op == "contains":
        return str(b).lower() in str(a).lower()
    same = na == nb if both else str(a).strip().lower() == str(b).strip().lower()
    return same if op == "is" else not same


def run_decision(step, ctx):
    flow.report(compare(ctx.expand(step.get("a", "")), step.get("op", "is"), ctx.expand(step.get("b", ""))))


def _math(s, c):
    a, b = _num(s.get("a", 0)) or 0, _num(s.get("b", 0)) or 0
    op = s.get("op", "+")
    r = {"+": a + b, "-": a - b, "×": a * b, "÷": a / b if b else 0, "%": a % b if b else 0,
         "min": min(a, b), "max": max(a, b)}[op]
    return {"value": int(r) if isinstance(r, float) and r.is_integer() else r}


V = "Values"
for _a in [
    ActionType("start", "Start", "play", "Flow", lambda s, c: None, [], "when the macro plays", nodes_only=True),
    ActionType("decision", "Decision", "branch", "Flow", run_decision, [
        {"key": "a", "label": "Value ({vars} work, or wire one in)", "type": "text", "default": "{count}"},
        {"key": "op", "label": "Check", "type": "select", "default": ">", "options": CMP},
        {"key": "b", "label": "Against", "type": "text", "default": "10"}], "{a} {op} {b}", nodes_only=True),
    ActionType("group", "Step list", "list", "Flow", run_group, [
        {"key": "steps", "label": "Steps", "type": "steps", "default": []}], "{steps}", nodes_only=True),
    ActionType("if", "If", "branch", "Flow", lambda s, c: flow.report(truthy(s.get("cond", "yes"))), [
        {"key": "cond", "label": "Condition (wire a Yes/No in: Compare, And, Text on screen...)", "type": "select",
         "default": "yes", "options": YN}], "{cond}", nodes_only=True),
    ActionType("for", "For", "repeat", "Flow", lambda s, c: None, [
        {"key": "name", "label": "Counter variable", "type": "text", "default": "i"},
        {"key": "from", "label": "From", "type": "number", "default": 1},
        {"key": "to", "label": "To", "type": "number", "default": 10},
        {"key": "by", "label": "Step by", "type": "number", "default": 1, "min": 1}], "{name} = {from} to {to}", nodes_only=True),
    ActionType("while", "While", "repeat", "Flow", lambda s, c: None, [
        {"key": "cond", "label": "Condition (wire a Yes/No in)", "type": "select", "default": "yes", "options": YN},
        {"key": "mode", "label": "Loop", "type": "select", "default": "while yes", "options": ["while yes", "until yes"]},
        {"key": "max", "label": "At most rounds (0 = no limit)", "type": "number", "default": 0, "min": 0}],
        "{mode} · {cond}", nodes_only=True),
    ActionType("wait_until", "Wait until", "clock", "Flow", lambda s, c: None, [
        {"key": "cond", "label": "Condition (wire a Yes/No in: Text on screen?, Compare...)", "type": "select", "default": "yes", "options": YN},
        {"key": "every", "label": "Check every ms", "type": "number", "default": 250, "min": 20},
        {"key": "timeout", "label": "Give up after seconds (0 = never)", "type": "number", "default": 0, "min": 0}],
        "until {cond}", nodes_only=True),
    ActionType("break", "Break", "octagon", "Flow", run_break, [
        {"key": "do", "label": "Do", "type": "select", "default": "exit the loop", "options": ["exit the loop", "stop the macro"]}],
        "{do}", nodes_only=True),
    ActionType("bgroup", "Group", "folder", "Flow", None, [
        {"key": "name", "label": "Name", "type": "text", "default": "Group"}], "{name}", nodes_only=True,
        pure=lambda s, c: {}),   # a folder of blocks on the canvas; the blocks inside play where they're wired
    ActionType("val_compare", "Compare", "branch", V, None, [
        {"key": "a", "label": "A ({vars} work)", "type": "text", "default": "{count}"},
        {"key": "op", "label": "Check", "type": "select", "default": ">", "options": CMP},
        {"key": "b", "label": "B", "type": "text", "default": "10"}], "{a} {op} {b}",
        pure=lambda s, c: {"value": compare(c.expand(s.get("a", "")), s.get("op", "is"), c.expand(s.get("b", "")))}),
    ActionType("val_and", "And", "link", V, None, [
        {"key": "a", "label": "A", "type": "select", "default": "yes", "options": YN},
        {"key": "b", "label": "B", "type": "select", "default": "yes", "options": YN}], "{a} and {b}",
        pure=lambda s, c: {"value": truthy(s.get("a", "yes")) and truthy(s.get("b", "yes"))}),
    ActionType("val_or", "Or", "link", V, None, [
        {"key": "a", "label": "A", "type": "select", "default": "no", "options": YN},
        {"key": "b", "label": "B", "type": "select", "default": "no", "options": YN}], "{a} or {b}",
        pure=lambda s, c: {"value": truthy(s.get("a", "no")) or truthy(s.get("b", "no"))}),
    ActionType("val_not", "Not", "octagon", V, None, [
        {"key": "a", "label": "Value", "type": "select", "default": "yes", "options": YN}], "not {a}",
        pure=lambda s, c: {"value": not truthy(s.get("a", "yes"))}),
    ActionType("val_number", "Number", "hash", V, None, [
        {"key": "value", "label": "Number", "type": "number", "default": 100, "out": True}], "{value}",
        pure=lambda s, c: {"value": s.get("value", 0)}),
    ActionType("val_var", "Variable", "variable", V, None, [
        {"key": "name", "label": "Name ({name} in any field reads it too)", "type": "text", "default": "count"},
        {"key": "start", "label": "Start value", "type": "text", "default": "0"},
        {"key": "keep", "label": "Each time the macro plays", "type": "select", "default": "reset", "options": KEEP}],
        "{name} · {keep}",
        pure=lambda s, c: {"value": c.vars.get(_vname(s), _num(s.get("start", "")) if _num(s.get("start", "")) is not None else s.get("start", ""))}),
    ActionType("var_change", "Change variable", "variable", "Flow", run_var_change, [
        {"key": "name", "label": "Variable", "type": "text", "default": "count"},
        {"key": "op", "label": "Do", "type": "select", "default": "add", "options": ["set to", "add", "subtract", "multiply by", "divide by"]},
        {"key": "value", "label": "Value ({vars} work, or wire one in)", "type": "text", "default": "1"}],
        "{name} {op} {value}"),
    ActionType("val_math", "Math", "hash", V, None, [
        {"key": "a", "label": "A", "type": "number", "default": 0},
        {"key": "op", "label": "Do", "type": "select", "default": "+", "options": ["+", "-", "×", "÷", "%", "min", "max"]},
        {"key": "b", "label": "B", "type": "number", "default": 0}], "{a} {op} {b}", pure=_math),
    ActionType("val_random", "Random number", "shuffle", V, None, [
        {"key": "min", "label": "From", "type": "number", "default": 1},
        {"key": "max", "label": "To", "type": "number", "default": 100}], "{min} to {max}",
        pure=lambda s, c: {"value": random.randint(min(int(s.get("min", 1)), int(s.get("max", 100))),
                                                   max(int(s.get("min", 1)), int(s.get("max", 100))))}),
    ActionType("val_text", "Text", "type", V, None, [
        {"key": "text", "label": "Text ({vars} work)", "type": "text", "default": "Hello {count}"}], "“{text}”",
        pure=lambda s, c: {"value": c.expand(s.get("text", ""))}),
    ActionType("val_cursor", "Mouse position", "pointer", V, None, [
        {"key": "x", "out": True}, {"key": "y", "out": True}], "x, y",
        pure=lambda s, c: dict(zip(("x", "y"), IN.cursor()))),
]:
    registry.add(_a)
