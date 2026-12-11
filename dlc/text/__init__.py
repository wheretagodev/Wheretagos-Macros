"""Example DLC: adds a 'Type text' step. Template for every future DLC."""
from core import inputs as IN
from core.registry import ActionType


def run_type(step, ctx):
    per = step.get("interval", 15) / 1000 / ctx.speed
    pace = IN.Pacer(ctx.stop)   # fixed schedule: long texts no longer run slow
    for ch in ctx.expand(step.get("text", "")):
        if ctx.stop.is_set():
            return
        IN.type_char(ch)
        if per and not pace.wait(per):
            return


def register(registry):
    registry.add(ActionType(
        "type_text", "Type text", "type", "Text Typer", run_type,
        [{"key": "text", "label": "Text", "type": "text", "default": "Hello!"},
         {"key": "interval", "label": "Per char ms", "type": "number", "default": 15, "min": 0}],
        "“{text}”"))
