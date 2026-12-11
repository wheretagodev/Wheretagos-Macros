"""Which Python code this PC trusts. Code is trusted by its SHA-256, so a macro from someone else
can't mark its own code as trusted: the code only runs after the user typed it here or read it and
clicked Trust. Stored in data/trusted_code.json."""
import hashlib
import json

from .paths import DATA

FILE = DATA / "trusted_code.json"


def _h(code):
    return hashlib.sha256((code or "").strip().encode("utf-8")).hexdigest()


def _all():
    try:
        return set(json.loads(FILE.read_text(encoding="utf-8")))
    except Exception:
        return set()


def trusted(code):
    return not (code or "").strip() or _h(code) in _all()


def trust(code):
    s = _all()
    s.add(_h(code))
    DATA.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(sorted(s)), encoding="utf-8")
