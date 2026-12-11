"""Python Code DLC: a block that runs your own Python.

Inside the code:  a, b, c        the block's inputs (wire values in)
                  out = ...      the block's output (also saved to the chosen variable)
                  ok = False     take the No output (default Yes)
                  vars           the macro's variables, e.g. vars["count"]
                  key("name")    an API key saved on this PC (DLC packs > keys)
                  get_json(url) / post_json(url, data, headers)   simple web calls
                  wait(seconds), stop(), log(text)

Code only runs if this PC trusts it (core.trust): typed here, or read and approved with Trust.
It runs in the macro's own thread, so a loop that never ends can't be force-stopped:
check `stopped()` in long loops.
"""
import json
import logging

from core import graph, keys, trust
from core.flow import BRANCH, branch
from core.inputs import sleep
from core.player import StopMacro
from core.registry import ActionType

log = logging.getLogger("wma")


def _web(method, url, data=None, headers=None):
    from dlc_web import http   # shared with the Web & AI pack when it's on
    _, text = http(method, url, data, headers)
    try:
        return json.loads(text)
    except ValueError:
        return text


def _fallback_http(method, url, data=None, headers=None):
    import urllib.request
    body = json.dumps(data).encode() if data is not None else None
    h = {"User-Agent": "WheretagoMacros", **({"Content-Type": "application/json"} if body else {}), **(headers or {})}
    with urllib.request.urlopen(urllib.request.Request(url, body, h, method=method), timeout=60) as r:
        text = r.read().decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except ValueError:
        return text


def web(method, url, data=None, headers=None):
    try:
        return _web(method, url, data, headers)
    except ImportError:
        return _fallback_http(method, url, data, headers)


def run_python(step, ctx):
    code = step.get("code", "")
    if not trust.trusted(code):
        raise RuntimeError("This Python code isn't trusted on this PC. Open the block, read the code, then click Trust")

    def stop():
        raise StopMacro()
    env = {"a": step.get("a", ""), "b": step.get("b", ""), "c": step.get("c", ""), "vars": ctx.vars, "out": None, "ok": True,
           "key": keys.get, "get_json": lambda url, headers=None: web("GET", url, None, headers),
           "post_json": lambda url, data=None, headers=None: web("POST", url, data, headers),
           "wait": lambda s: sleep(float(s), ctx.stop), "stop": stop, "stopped": ctx.stop.is_set,
           "log": lambda *a: log.info("python block: %s", " ".join(map(str, a)))}
    try:
        exec(compile(code, "<python block>", "exec"), env)
    except StopMacro:
        raise
    except Exception as e:
        tb = e.__traceback__
        line = None
        while tb:
            if tb.tb_frame.f_code.co_filename == "<python block>":
                line = tb.tb_lineno
            tb = tb.tb_next
        raise RuntimeError(f"{type(e).__name__}: {e}" + (f" (line {line})" if line else "")) from None
    ctx.vars[_var(step)] = env.get("out")
    return branch(step, env.get("ok", True))


def _var(step):
    return step.get("name", "result").strip().strip("{}") or "result"


EXAMPLE = '''# a, b, c come in · set out (and ok = False for the No output)
out = f"{a} and {b}"
'''


def register(registry):
    registry.add(ActionType("n_python", "Python code", "code", "Python", run_python, [
        {"key": "code", "label": "Code", "type": "code", "default": EXAMPLE},
        # no default: a wired number arrives as a number, not as text
        {"key": "a", "label": "a", "type": "text", "default": None},
        {"key": "b", "label": "b", "type": "text", "default": None},
        {"key": "c", "label": "c", "type": "text", "default": None},
        {"key": "name", "label": "Save out to variable", "type": "text", "default": "result"},
        *[dict(f, default="continue") if f["key"] == "no_do" else f for f in BRANCH]],
        "{name} = …"))
    graph.OUTPUTS["n_python"] = {"result": lambda s, c: c.vars.get(_var(s))}   # not "out": that name is the flow output
