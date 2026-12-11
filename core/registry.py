"""Action registry.

Every step type (core or DLC) registers here with:
  - a run(step, ctx) function that performs it
  - a field schema the UI uses to build its editor (so DLCs need no UI code)
"""
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class ActionType:
    id: str
    label: str
    icon: str                      # short glyph shown in the UI
    group: str                     # "Mouse", "Keyboard", "Flow", or a DLC name
    run: Callable                  # run(step: dict, ctx: PlayContext) -> None
    fields: list = field(default_factory=list)  # [{key, label, type, default, options?}]
    summary: str = ""              # template for the one-line summary, e.g. "{button} at {x}, {y}"
    pure: Callable | None = None   # node-graph value block: pure(step, ctx) -> {output: value}, no flow
    nodes_only: bool = False       # only makes sense in the node editor (Start, values...)

    def describe(self):
        from .graph import outs_of, values_of   # node ports, derived from the fields
        return {
            "id": self.id, "label": self.label, "icon": self.icon,
            "group": self.group, "fields": self.fields, "summary": self.summary,
            "outs": [] if self.pure else outs_of(self), "values": values_of(self),
            "pure": bool(self.pure), "nodes_only": self.nodes_only or bool(self.pure),
        }


@dataclass
class TriggerType:
    """Starts a macro by itself. check(trigger, state, now) -> True to fire. `state` persists per trigger."""
    id: str
    label: str
    icon: str
    check: Callable
    fields: list = field(default_factory=list)
    summary: str = ""

    def describe(self):
        return {"id": self.id, "label": self.label, "icon": self.icon, "fields": self.fields, "summary": self.summary}


class Registry:
    def __init__(self):
        self.types: dict[str, ActionType] = {}
        self.triggers: dict[str, TriggerType] = {}

    def add_trigger(self, t: TriggerType):
        self.triggers[t.id] = t

    def describe_triggers(self):
        return [t.describe() for t in self.triggers.values()]

    def add(self, action: ActionType):
        self.types[action.id] = action

    def get(self, type_id: str) -> ActionType | None:
        return self.types.get(type_id)

    def describe(self):
        return [t.describe() for t in self.types.values()]


registry = Registry()
