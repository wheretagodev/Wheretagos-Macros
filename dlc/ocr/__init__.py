"""Text Reader (OCR) DLC: find, wait for, branch on and read text on screen.

Uses the free Tesseract engine (tesseract.exe) directly: the screenshot is piped in as PNG and
Tesseract answers with a TSV table of words and their boxes. No Python wrapper, no numpy needed.
"""
import io
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from core import inputs as IN
from core import screen as SCREEN
from core.flow import AREA_FIELD, BRANCH, EFFORT_FIELD, NotFound, area, branch, effort
from core.inputs import glide, sleep
from core.registry import ActionType

class MissingEngine(RuntimeError):
    need = "tesseract"   # the app offers to install it


INSTALL_HINT = ("Text Reader needs the free Tesseract engine. Install it with:  "
                "winget install UB-Mannheim.TesseractOCR  (or from github.com/UB-Mannheim/tesseract), "
                "then turn this pack on again.")


def find_tesseract():
    for c in (os.environ.get("WMA_TESSERACT"), shutil.which("tesseract"),
              r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
              str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe")):
        if c and Path(c).is_file():
            return c
    return None


TESS = None


# ---------- OCR ----------
def _prepare(img, scale):
    """Grayscale, upscale (small UI text reads much better bigger), dark backgrounds inverted."""
    from PIL import Image, ImageOps, ImageStat
    g = img.convert("L")
    if scale != 1.0:
        g = g.resize((int(g.width * scale), int(g.height * scale)), Image.LANCZOS)
    if ImageStat.Stat(g).mean[0] < 110:   # light text on dark: Tesseract wants dark on light
        g = ImageOps.invert(g)
    return g


def ocr_words(img, scale=1.5, lang="eng"):
    """[{text, x, y, w, h, conf, line}] in the image's own pixel coordinates (scale undone)."""
    buf = io.BytesIO()
    _prepare(img, scale).save(buf, "PNG")
    r = subprocess.run([TESS, "stdin", "stdout", "-l", lang, "--psm", "11", "tsv"], input=buf.getvalue(),
                       capture_output=True, timeout=60, creationflags=0x08000000)  # no console window
    if r.returncode:
        raise RuntimeError("Tesseract failed: " + r.stderr.decode(errors="replace").strip()[-200:])
    words = []
    for row in r.stdout.decode("utf-8", errors="replace").splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12 or not c[11].strip():
            continue
        words.append({"text": c[11].strip(), "x": int(c[6]) / scale, "y": int(c[7]) / scale,
                      "w": int(c[8]) / scale, "h": int(c[9]) / scale, "conf": float(c[10]),
                      "line": (c[2], c[3], c[4])})
    return words


def _norm(s):
    return " ".join(re.sub(r"[^\w]+", " ", s.lower()).split())


def match_text(words, target, mode="contains"):
    """Find `target` (one or more words) among OCR words. Returns (x, y, w, h, text) of the match."""
    want = _norm(target)
    if not want:
        return None
    lines = {}
    for w in words:
        lines.setdefault(w["line"], []).append(w)
    for ws in lines.values():
        ws.sort(key=lambda w: w["x"])
        for i in range(len(ws)):
            joined = ""
            for j in range(i, len(ws)):
                joined = (joined + " " + ws[j]["text"]).strip()
                n = _norm(joined)
                hit = n == want if mode == "exact" else want in n
                if hit:
                    part = ws[i:j + 1]
                    x1, y1 = min(w["x"] for w in part), min(w["y"] for w in part)
                    x2, y2 = max(w["x"] + w["w"] for w in part), max(w["y"] + w["h"] for w in part)
                    return x1, y1, x2 - x1, y2 - y1, joined
                if len(n) > len(want) + 40:
                    break
    return None


def find_text(target, region=None, scale=1.5, mode="contains"):
    """Screen position (center x, center y, matched text) of `target`, or None."""
    img, ox, oy = SCREEN.grab_pil(region)
    m = match_text(ocr_words(img, scale), target, mode)
    if not m:
        return None
    x, y, w, h, text = m
    return int(ox + x + w / 2), int(oy + y + h / 2), text


def read_text(region=None, scale=1.5):
    img, _, _ = SCREEN.grab_pil(region)
    lines = {}
    for w in ocr_words(img, scale):
        lines.setdefault(w["line"], []).append(w)
    out = []
    for ws in sorted(lines.values(), key=lambda ws: (min(w["y"] for w in ws), min(w["x"] for w in ws))):
        out.append(" ".join(w["text"] for w in sorted(ws, key=lambda w: w["x"])))
    return "\n".join(out)


# ---------- steps ----------
def _poll(check, timeout_ms, ctx, interval):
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


def _find(step, ctx):
    ef = effort(step)
    return find_text(ctx.expand(step.get("text", "")), area(step), ef["ocr_scale"], step.get("match", "contains"))


def run_find_text(step, ctx):
    ef = effort(step)
    found = _poll(lambda: _find(step, ctx), step.get("timeout", 5000), ctx, ef["interval"])
    if not found:
        if not ctx.stop.is_set():
            _fail(step, f"Text \"{step.get('text', '')}\" not found on screen")
        return None
    x, y, text = found
    x += step.get("offset_x", 0)
    y += step.get("offset_y", 0)
    ctx.vars.update(found_x=x, found_y=y, found_text=text)
    act = step.get("then", "click")
    dur = 0.15 / ctx.speed
    if act == "drag to it":   # hold the button where the cursor is now, release on the text
        IN.button("left", True)
        try:
            sleep(0.03, ctx.stop)
            glide(x, y, max(dur, 0.25 / ctx.speed), ctx.stop, None, ctx.curve)
        finally:
            IN.button("left", False)
        return None
    if act != "nothing":
        glide(x, y, dur, ctx.stop, None, ctx.curve)
    if act in ("click", "double click", "right click"):
        b = "right" if act == "right click" else "left"
        for i in range(2 if act == "double click" else 1):
            if i and not sleep(0.04, ctx.stop):   # was time.sleep: Stop had to wait, and a lone click waited for nothing
                return None
            IN.click(b)
    return None


def run_wait_text(step, ctx):
    want = step.get("until", "appears") == "appears"
    ok = _poll(lambda: bool(_find(step, ctx)) == want, step.get("timeout", 10000), ctx, effort(step)["interval"])
    if not ok and not ctx.stop.is_set():
        _fail(step, f"Text \"{step.get('text', '')}\" never {'appeared' if want else 'went away'}")


def run_if_text(step, ctx):
    return branch(step, bool(_find(step, ctx)))


def run_read_text(step, ctx):
    name = step.get("name", "text").strip().strip("{}") or "text"
    ctx.vars[name] = read_text(area(step), effort(step)["ocr_scale"])


TEXT = {"key": "text", "label": "Text to find ({variables} work)", "type": "text", "default": "OK"}
MATCH = {"key": "match", "label": "Match", "type": "select", "default": "contains", "options": ["contains", "exact"]}
FAIL = {"key": "on_fail", "label": "If not found", "type": "select", "default": "stop", "options": ["stop", "continue"]}


def register(registry):
    global TESS
    TESS = find_tesseract()
    if not TESS:
        raise MissingEngine(INSTALL_HINT)
    G = "Text Reader"
    registry.add(ActionType("o_find_text", "Find text", "textsearch", G, run_find_text, [
        TEXT, MATCH,
        {"key": "then", "label": "Then", "type": "select", "default": "click",
         "options": ["click", "double click", "right click", "move cursor", "drag to it", "nothing"]},
        {"key": "offset_x", "label": "Offset X", "type": "number", "default": 0},
        {"key": "offset_y", "label": "Offset Y", "type": "number", "default": 0},
        {"key": "timeout", "label": "Wait up to ms", "type": "number", "default": 5000, "min": 0},
        AREA_FIELD, EFFORT_FIELD, FAIL],
        "\"{text}\" · {then} · {effort}"))
    registry.add(ActionType("o_wait_text", "Wait for text", "hourglass", G, run_wait_text, [
        TEXT, MATCH, {"key": "until", "label": "Until it", "type": "select", "default": "appears", "options": ["appears", "disappears"]},
        {"key": "timeout", "label": "Timeout ms", "type": "number", "default": 10000, "min": 0},
        AREA_FIELD, EFFORT_FIELD, FAIL],
        "\"{text}\" {until} · {effort}"))
    registry.add(ActionType("o_if_text", "If text on screen", "branch", G, run_if_text, [
        TEXT, MATCH, AREA_FIELD, EFFORT_FIELD, *BRANCH],
        "\"{text}\" · yes: {yes_do}, no: {no_do}"))
    def on_screen(s, c):
        f = _find(s, c)
        return {"value": bool(f), "x": f[0] if f else None, "y": f[1] if f else None}
    registry.add(ActionType("o_text_on", "Text on screen?", "textsearch", "Values", None, [
        TEXT, MATCH, AREA_FIELD, EFFORT_FIELD, {"key": "value", "out": True}, {"key": "x", "out": True}, {"key": "y", "out": True}],
        "\"{text}\" ({match})", pure=on_screen))
    registry.add(ActionType("o_read_text", "Read text into variable", "type", G, run_read_text, [
        {"key": "name", "label": "Variable", "type": "text", "default": "text"}, AREA_FIELD, EFFORT_FIELD],
        "into {name}"))
