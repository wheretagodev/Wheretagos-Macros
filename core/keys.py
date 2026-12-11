"""API keys and other secrets, saved on this PC only (data/keys.json), never inside macros,
so a shared .wmacro never carries your keys. The UI can set a key and see whether it is set,
but never reads a value back."""
import json

from .paths import DATA

FILE = DATA / "keys.json"


def _all():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get(name):
    return _all().get(name, "")


def put(name, value):
    d = _all()
    if value:
        d[name] = value.strip()
    else:
        d.pop(name, None)
    DATA.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(d, indent=2), encoding="utf-8")


def status(names):
    d = _all()
    return {n: bool(d.get(n)) for n in names}


def need(name, label):
    """The key's value, or a clear error naming where to set it."""
    v = get(name)
    if not v:
        raise RuntimeError(f"Set your {label} first: DLC packs > the pack's keys")
    return v
