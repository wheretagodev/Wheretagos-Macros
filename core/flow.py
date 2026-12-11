"""Shared pieces for condition and detector steps (core and DLCs use these).

BRANCH: one simple model for every "If ..." step:
    If yes -> continue | skip next step | go to label | stop macro
    If no  -> continue | skip next step | go to label | stop macro
EFFORT: how hard detectors search. Higher = checks more often (reacts faster, more CPU).
AREA:   optional screen region to search in (smaller = faster and lighter).
"""
import threading

from .player import StopMacro


class NotFound(RuntimeError):
    """A detector gave up. In a node graph this takes the "Not found" wire instead of failing."""


_T = threading.local()


def report(hit):
    """Tell the node runner a step's yes/no result (each thread keeps its own)."""
    _T.hit = bool(hit)


def take():
    """The last reported result on this thread, then forget it (None if nothing was reported)."""
    hit = getattr(_T, "hit", None)
    _T.hit = None
    return hit

DO = ["continue", "skip next step", "go to label", "stop macro"]

BRANCH = [
    {"key": "yes_do", "label": "If yes", "type": "select", "default": "continue", "options": DO},
    {"key": "yes_label", "label": "Yes: go to label", "type": "text", "default": "", "show_if": {"yes_do": ["go to label"]}},
    {"key": "no_do", "label": "If no", "type": "select", "default": "skip next step", "options": DO},
    {"key": "no_label", "label": "No: go to label", "type": "text", "default": "", "show_if": {"no_do": ["go to label"]}},
]


def branch(step, hit):
    """Turn a yes/no result into what the player should do next."""
    report(hit)
    if "yes_do" not in step and ("then" in step or "otherwise" in step):  # steps saved before v2.3
        target = step.get("then") if hit else step.get("otherwise")
        return {"goto": target} if target else None
    do = step.get("yes_do", "continue") if hit else step.get("no_do", "skip next step")
    if do == "skip next step":
        return {"skip": 1}
    if do == "go to label":
        label = step.get("yes_label" if hit else "no_label", "")
        return {"goto": label} if label else None
    if do == "stop macro":
        raise StopMacro()
    return None


EFFORT_FIELD = {"key": "effort", "label": "Search speed (higher = faster, more CPU)", "type": "select",
                "default": "normal", "options": ["eco", "normal", "fast", "max"]}
# interval: seconds between checks while waiting · scale: image-search resolution · pixel: seconds between pixel checks
EFFORT = {
    "eco": {"interval": 0.5, "scale": 0.5, "pixel": 0.2, "ocr_scale": 1.0},
    "normal": {"interval": 0.15, "scale": 1.0, "pixel": 0.05, "ocr_scale": 1.5},
    "fast": {"interval": 0.04, "scale": 1.0, "pixel": 0.01, "ocr_scale": 2.0},
    "max": {"interval": 0.0, "scale": 1.0, "pixel": 0.0, "ocr_scale": 2.0},
}


def effort(step):
    return EFFORT.get(step.get("effort", "normal"), EFFORT["normal"])


AREA_FIELD = {"type": "area", "keys": ["ax1", "ay1", "ax2", "ay2"], "label": "Search area"}


def area(step):
    """(x1, y1, x2, y2) or None for the whole screen."""
    x1, y1, x2, y2 = (int(step.get(k, 0) or 0) for k in AREA_FIELD["keys"])
    if x2 - x1 < 4 or y2 - y1 < 4:
        return None
    return x1, y1, x2, y2
