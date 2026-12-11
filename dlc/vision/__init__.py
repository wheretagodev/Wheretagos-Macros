"""Vision Pack DLC: pixel colors and image search on screen."""
import ctypes
import time
from pathlib import Path


from core import inputs as IN
from core.inputs import glide, sleep
from core import screen as _screen
from core.flow import AREA_FIELD, BRANCH, EFFORT_FIELD, NotFound, area, branch, effort
from core.paths import DATA
from core.registry import ActionType

IMAGES = DATA / "images"
_gdi, _u32 = ctypes.windll.gdi32, ctypes.windll.user32


# ---------- pixels ----------
def pixel(x, y):
    return _screen.pixel(x, y)  # backend chosen in Settings -> Screen reading


def hex_rgb(h):
    h = (h or "#000000").lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def color_match(a, b, tol):
    return all(abs(p - q) <= tol for p, q in zip(a, b))


def pixel_matches(step):
    from core.actions import _pt   # empty X/Y = where the mouse is
    return color_match(pixel(*_pt(step)), hex_rgb(step.get("color")), step.get("tolerance", 10))


# ---------- images ----------
_tpl_cache = {}   # (name, scale) -> template


def _cv():
    """OpenCV + numpy are big: import them only the first time an image step actually runs."""
    import cv2
    import numpy as np
    return cv2, np


def _template(name, scale=1.0):
    cv2, _ = _cv()
    key = (name, scale)
    if key not in _tpl_cache:
        img = cv2.imread(str(IMAGES / name), cv2.IMREAD_COLOR)
        if img is None:
            raise RuntimeError(f"Image '{name}' is missing; capture it again")
        if scale != 1.0:
            img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        _tpl_cache[key] = img
    return _tpl_cache[key]


def find_image(name, confidence=0.85, screen=None, region=None, scale=1.0):
    """Returns (center_x, center_y, score) of the best match, or None.
    scale < 1 searches a shrunken copy: much less CPU, slightly less precise."""
    cv2, np = _cv()
    tpl = _template(name, scale)
    if screen is None:
        screen, ox, oy = _screen.grab_bgr(region)
    else:
        ox = oy = 0
    if scale != 1.0:
        screen = cv2.resize(screen, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    if screen.shape[0] < tpl.shape[0] or screen.shape[1] < tpl.shape[1]:
        return None
    res = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(res)
    if score < confidence:
        return None
    return (ox + int((x + tpl.shape[1] / 2) / scale), oy + int((y + tpl.shape[0] / 2) / scale), float(score))


TURNS = {"no": [0], "up to 15°": [-15, -10, -5, 0, 5, 10, 15],
         "up to 45°": list(range(-45, 46, 9)), "any angle": list(range(0, 360, 15))}
SIZES = {"exact": [1.0], "±10%": [0.9, 1.0, 1.1], "±25%": [0.75, 0.875, 1.0, 1.125, 1.25]}


def _variants(name, scale, turns, sizes):
    """The template turned and resized: [(image, mask, (size, angle))]. The mask marks its real pixels
    (turning adds empty corners)."""
    cv2, np = _cv()
    key = (name, scale, turns, sizes)
    if key not in _tpl_cache:
        base, out = _template(name, scale), []
        for size in SIZES.get(sizes, [1.0]) if isinstance(sizes, str) else sizes:
            img = base if size == 1.0 else cv2.resize(base, None, fx=size, fy=size, interpolation=cv2.INTER_AREA)
            h, w = img.shape[:2]
            if h < 4 or w < 4:
                continue
            for ang in TURNS.get(turns, [0]) if isinstance(turns, str) else turns:
                if ang == 0:
                    out.append((img, None, (size, ang)))
                    continue
                m = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
                c, si = abs(m[0, 0]), abs(m[0, 1])
                nw, nh = int(h * si + w * c), int(h * c + w * si)
                m[0, 2] += nw / 2 - w / 2
                m[1, 2] += nh / 2 - h / 2
                rot = cv2.warpAffine(img, m, (nw, nh))
                mask = cv2.warpAffine(np.full((h, w), 255, np.uint8), m, (nw, nh), flags=cv2.INTER_NEAREST)
                out.append((rot, mask, (size, ang)))
        _tpl_cache[key] = out
    return _tpl_cache[key]


def _best(screen, variants, scale, ox, oy):
    """Best (x, y, score, (size, angle)) of the variants on an already-scaled screen."""
    cv2, np = _cv()
    best = None
    for tpl, mask, what in variants:
        if screen.shape[0] < tpl.shape[0] or screen.shape[1] < tpl.shape[1]:
            continue
        res = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED, mask=mask) if mask is not None \
            else cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
        res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)   # flat patches divide by zero under a mask
        _, score, _, (x, y) = cv2.minMaxLoc(res)
        if best is None or score > best[2]:
            best = (ox + int((x + tpl.shape[1] / 2) / scale), oy + int((y + tpl.shape[0] / 2) / scale), float(score), what)
    return best


def find_image_turned(name, confidence=0.85, region=None, scale=1.0, turns="no", sizes="exact"):
    """Like find_image, but the target may be turned and/or resized (a spinning or zoomed icon).
    Tries every angle × size, so it is slower: give it a search area when you can."""
    if turns == "no" and sizes == "exact":
        return find_image(name, confidence, region=region, scale=scale)
    cv2, _ = _cv()
    full, ox, oy = _screen.grab_bgr(region)
    variants = _variants(name, scale, turns, sizes)
    small = min(scale / 2, 640 / max(full.shape[1], 1), 12 / max(min(_template(name, 1.0).shape[:2]), 1) * 2)
    f = max(small, 12 / max(min(_template(name, 1.0).shape[:2]), 1))   # the shrunk template keeps >= 12 px a side
    if len(variants) > 3 and f <= scale / 2:
        # coarse to fine: every angle × size on a shrunk screen (~640 px wide) picks the likely one,
        # then only that one is checked at full size
        half = cv2.resize(full, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        guess = _best(half, _variants(name, f, turns, sizes), f, ox, oy)
        if not guess or guess[2] < confidence * 0.8:
            return None
        variants = [v for v in variants if v[2] == guess[3]]
    screen = full if scale == 1.0 else cv2.resize(full, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    best = _best(screen, variants, scale, ox, oy)
    return best[:3] if best and best[2] >= confidence else None


def find_color(rgb, tol=16, region=None, min_px=30, gap=8):
    """Center of the biggest patch of one color on screen: (x, y, matching pixels), or None.
    Unlike an image search this doesn't care about rotation or size (a spinning golden cookie, a
    glowing button). Matching pixels up to `gap` px apart count as one patch (textured things match
    in specks); stray pixels elsewhere don't count, and the patch needs at least `min_px` of them."""
    cv2, np = _cv()
    a, ox, oy = _screen.grab_bgr(region)
    m = (np.abs(a.astype(np.int16) - np.array(rgb[::-1], dtype=np.int16)) <= tol).all(axis=2)
    if m.sum() < min_px:
        return None
    joined = cv2.dilate(m.astype(np.uint8), np.ones((gap, gap), np.uint8))
    n, labels = cv2.connectedComponents(joined)
    counts = np.bincount(labels[m], minlength=n)   # real matching pixels in each patch
    counts[0] = 0
    best = int(counts.argmax())
    if counts[best] < min_px:
        return None
    ys, xs = np.nonzero(m & (labels == best))
    return int(ox + xs.mean()), int(oy + ys.mean()), int(counts[best])   # plain ints: they land in variables


def _poll(check, timeout_ms, ctx, interval=0.05):
    end = time.perf_counter() + timeout_ms / 1000
    while not ctx.stop.is_set():
        r = check()
        if r:
            return r
        if time.perf_counter() >= end:
            return None
        sleep(interval, ctx.stop)
    return None


def _fail(step, what):
    if step.get("on_fail", "stop") == "stop":
        raise NotFound(what)


# ---------- steps ----------
def run_wait_color(step, ctx):
    want = step.get("until", "matches") == "matches"
    if not _poll(lambda: pixel_matches(step) == want, step.get("timeout", 10000), ctx, effort(step)["pixel"]):
        if not ctx.stop.is_set():
            _fail(step, f"Pixel at {step['x']},{step['y']} never {'matched' if want else 'changed from'} {step.get('color')}")


def run_if_color(step, ctx):
    return branch(step, pixel_matches(step))


def run_find_image(step, ctx):
    conf, ef, reg = step.get("confidence", 85) / 100, effort(step), area(step)
    found = _poll(lambda: find_image_turned(step.get("image"), conf, reg, ef["scale"],
                                            step.get("turned", "no"), step.get("sizes", "exact")),
                  step.get("timeout", 5000), ctx, ef["interval"])
    if not found:
        if not ctx.stop.is_set():
            _fail(step, "Image not found on screen")
        return None
    return _act(step, ctx, *found[:2])


def _act(step, ctx, x, y):
    """What Find image / Find color do with what they found."""
    x += step.get("offset_x", 0)
    y += step.get("offset_y", 0)
    ctx.vars["found"] = (x, y)
    act = step.get("then", "click")
    if act in ("move", "click", "double click", "right click"):
        glide(x, y, 0.15 / ctx.speed, ctx.stop, None, ctx.curve)
    if act in ("click", "double click", "right click"):
        b = "right" if act == "right click" else "left"
        for i in range(2 if act == "double click" else 1):
            if i and not sleep(0.04, ctx.stop):   # was time.sleep: Stop had to wait, and a lone click waited for nothing
                return None
            IN.click(b)
    return None


def run_find_color(step, ctx):
    ef, reg, rgb = effort(step), area(step), hex_rgb(step.get("color"))
    found = _poll(lambda: find_color(rgb, step.get("tolerance", 16), reg, step.get("min_px", 30)),
                  step.get("timeout", 0), ctx, ef["interval"])
    if not found:
        if not ctx.stop.is_set():
            _fail(step, f"No patch of {step.get('color')} on screen")
        return None
    return _act(step, ctx, *found[:2])


def run_if_image(step, ctx):
    hit = find_image_turned(step.get("image"), step.get("confidence", 85) / 100, area(step), effort(step)["scale"],
                            step.get("turned", "no"), step.get("sizes", "exact"))
    return branch(step, hit)


def run_freeze(step, ctx):
    """One screen grab for the checks that follow (until it expires): 10 color checks cost one grab, not 10."""
    ms = float(step.get("keep", 200) or 0)
    if ms <= 0:
        _screen.thaw()
    else:
        _screen.freeze(ms / 1000)
        ctx.cleanup["screen_freeze"] = _screen.thaw   # never leave a stale picture behind after Stop


PIX = {"type": "pixel", "keys": ["x", "y", "color"], "label": "Pixel"}
TOL = {"key": "tolerance", "label": "Tolerance", "type": "number", "default": 12, "min": 0}
IMG = {"key": "image", "label": "Image", "type": "image", "default": ""}
CONF = {"key": "confidence", "label": "Match %", "type": "number", "default": 85, "min": 50}
TURNED = {"key": "turned", "label": "Also find it turned (slower)", "type": "select", "default": "no", "options": list(TURNS)}
SIZED = {"key": "sizes", "label": "Also find it resized (slower)", "type": "select", "default": "exact", "options": list(SIZES)}
FAIL = {"key": "on_fail", "label": "If not found", "type": "select", "default": "stop", "options": ["stop", "continue"]}


def register(registry):
    G = "Vision"
    registry.add(ActionType("v_wait_color", "Wait for color", "◐", G, run_wait_color, [
        PIX, TOL, {"key": "until", "label": "Until it", "type": "select", "default": "matches", "options": ["matches", "changes"]},
        {"key": "timeout", "label": "Timeout ms", "type": "number", "default": 10000, "min": 0}, EFFORT_FIELD, FAIL],
        "{x}, {y} {until} {color} · {effort}"))
    registry.add(ActionType("v_if_color", "If color", "◑", G, run_if_color, [PIX, TOL, *BRANCH],
                            "{x}, {y} is {color} · yes: {yes_do}, no: {no_do}"))
    registry.add(ActionType("v_find_image", "Find image", "⌕", G, run_find_image, [
        IMG, CONF, TURNED, SIZED, {"key": "then", "label": "Then", "type": "select", "default": "click",
                    "options": ["click", "double click", "right click", "move", "nothing"]},
        {"key": "offset_x", "label": "Offset X", "type": "number", "default": 0},
        {"key": "offset_y", "label": "Offset Y", "type": "number", "default": 0},
        {"key": "timeout", "label": "Wait up to ms", "type": "number", "default": 5000, "min": 0},
        AREA_FIELD, EFFORT_FIELD, FAIL],
        "{then} it · ≥{confidence}% · {effort}"))
    registry.add(ActionType("v_find_color", "Find color", "⌕", G, run_find_color, [
        {"key": "color", "label": "Color", "type": "color", "default": "#c8b868"},
        {"key": "tolerance", "label": "Tolerance", "type": "number", "default": 16, "min": 0},
        {"key": "min_px", "label": "Smallest patch (pixels)", "type": "number", "default": 30, "min": 1},
        {"key": "then", "label": "Then", "type": "select", "default": "click",
         "options": ["click", "double click", "right click", "move", "nothing"]},
        {"key": "offset_x", "label": "Offset X", "type": "number", "default": 0},
        {"key": "offset_y", "label": "Offset Y", "type": "number", "default": 0},
        {"key": "timeout", "label": "Wait up to ms", "type": "number", "default": 0, "min": 0},
        AREA_FIELD, EFFORT_FIELD, FAIL],
        "{color} ±{tolerance} · {then} it"))
    registry.add(ActionType("v_freeze", "Snapshot screen", "camera", G, run_freeze, [
        {"key": "keep", "label": "Use it for ms (0 = back to live reads)", "type": "number", "default": 200, "min": 0}],
        "color, image and text checks read one picture for {keep} ms"))
    from core import graph
    graph.OUTPUTS["v_find_color"] = graph.OUTPUTS["v_find_image"]   # found x / y
    registry.add(ActionType("v_if_image", "If image on screen", "⌕?", G, run_if_image, [IMG, CONF, TURNED, SIZED, AREA_FIELD, EFFORT_FIELD, *BRANCH],
                            "≥{confidence}% · yes: {yes_do}, no: {no_do}"))
