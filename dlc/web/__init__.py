"""Web & AI DLC: phone notifications, chat messages, Ask AI and plain web requests.

Standard library only (urllib), so nothing extra to download. Keys live in data/keys.json
(core.keys), never in the macro, so sharing a macro never shares your keys.
"""
import base64
import io
import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from core import graph, keys
from core import inputs as IN
from core import screen as SCREEN
from core.flow import AREA_FIELD, area
from core.paths import DATA
from core.registry import ActionType

TIMEOUT = 60


def http(method, url, data=None, headers=None, form=False):
    """(status, text). JSON bodies by default; form=True sends url-encoded form fields."""
    body = None
    headers = dict(headers or {})
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode()
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        elif isinstance(data, (dict, list)):
            body = json.dumps(data).encode()
            headers.setdefault("Content-Type", "application/json")
        else:
            body = str(data).encode()
    headers.setdefault("User-Agent", "WheretagoMacros")
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{url.split('/')[2]} answered {e.code}: {text[:300]}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Couldn't reach {url.split('/')[2]}: {e.reason}") from None


def dig(obj, path):
    """data.items.0.name -> obj["data"]["items"][0]["name"] (None if it isn't there)."""
    for part in [p for p in path.split(".") if p]:
        if isinstance(obj, list) and part.lstrip("-").isdigit():
            i = int(part)
            obj = obj[i] if -len(obj) <= i < len(obj) else None
        elif isinstance(obj, dict):
            obj = obj.get(part)
        else:
            return None
    return obj


def _var(step, default):
    return step.get("name", default).strip().strip("{}") or default


# ---------- notifications ----------
def run_pushover(step, ctx):
    http("POST", "https://api.pushover.net/1/messages.json", {
        "token": keys.need("pushover_token", "Pushover app token"),
        "user": keys.need("pushover_user", "Pushover user key"),
        "title": ctx.expand(step.get("title", "")) or "Wheretago's Macros",
        "message": ctx.expand(step.get("message", "")) or "(empty)",
        "priority": {"quiet": -1, "normal": 0, "high": 1}.get(step.get("priority"), 0),
    }, form=True)


def run_discord(step, ctx):
    http("POST", keys.need("discord_webhook", "Discord webhook URL"),
         {"content": (ctx.expand(step.get("message", "")) or "(empty)")[:2000]})


def run_telegram(step, ctx):
    tok = keys.need("telegram_token", "Telegram bot token")
    http("POST", f"https://api.telegram.org/bot{tok}/sendMessage",
         {"chat_id": keys.need("telegram_chat", "Telegram chat ID"), "text": ctx.expand(step.get("message", "")) or "(empty)"})


# ---------- info bank ----------
BANKS = DATA / "infobank"
BANK_README = """# Info bank

Put .txt or .md files in this folder: everything in them is given to the AI as facts it may use
(your name, email, address, favourite things, how you like to write...). This README is not sent.
Keep passwords, card numbers and ID numbers out of here: the form filler never types those anyway.
"""


def bank_dir(name):
    return BANKS / (re.sub(r'[\\/:*?"<>|.]+', "", (name or "").strip()) or "Personal information")


def infobank(name, limit=30000):
    """Every .txt/.md file of an info bank, as one text ("" when there's no bank or it is empty).
    The folder is created (with a README) the first time a bank is used, so it's easy to find."""
    if not (name or "").strip():
        return ""
    d = bank_dir(name)
    if not d.exists():
        d.mkdir(parents=True)
        (d / "README.md").write_text(BANK_README, encoding="utf-8")
    parts = [f"## {f.stem}\n{f.read_text(encoding='utf-8', errors='replace').strip()}"
             for f in sorted(d.iterdir()) if f.suffix.lower() in (".txt", ".md") and f.name.lower() != "readme.md"]
    return "\n\n".join(parts)[:limit]


# ---------- AI ----------
DEFAULT_MODEL = {"ChatGPT": "gpt-5-mini", "Claude": "claude-opus-5-5"}
PROVIDERS = ["ChatGPT", "Claude", "Agent on this PC"]
BRIDGE = DATA / "ai_bridge"


def _bridge(prompt, images, system, stop, timeout=600):
    """"Agent on this PC": the question goes to data/ai_bridge/<id>.json (+ <id>-N.png screenshots) and the
    answer is whatever text lands in <id>.answer.txt. Any local agent or script can answer, no API key needed."""
    BRIDGE.mkdir(parents=True, exist_ok=True)
    rid = time.strftime("%Y%m%d-%H%M%S") + f"-{random.randrange(1000):03d}"
    shots = []
    for n, png in enumerate(images):
        f = BRIDGE / f"{rid}-{n}.png"
        f.write_bytes(png)
        shots.append(str(f))
    tmp = BRIDGE / f"{rid}.tmp"
    tmp.write_text(json.dumps({"system": system, "prompt": prompt, "images": shots,
                               "answer_to": str(BRIDGE / f"{rid}.answer.txt")}, indent=1), encoding="utf-8")
    tmp.replace(BRIDGE / f"{rid}.json")   # appears whole, never half written
    ans, end = BRIDGE / f"{rid}.answer.txt", time.time() + timeout
    try:
        while time.time() < end:
            if stop is not None and stop.is_set():
                return ""
            if ans.exists():
                time.sleep(0.1)   # let the writer finish
                return ans.read_text(encoding="utf-8", errors="replace").strip()
            time.sleep(0.25)
        raise RuntimeError(f"No answer from the agent on this PC after {timeout // 60} min (it reads {BRIDGE})")
    finally:
        for f in [BRIDGE / f"{rid}.json", ans, *map(__import__("pathlib").Path, shots)]:
            f.unlink(missing_ok=True)


def ask_ai(provider, model, prompt, images=(), system="", stop=None):
    """The AI's text answer. images: PNG bytes it should look at. Keys come from data/keys.json."""
    if provider == "Agent on this PC":
        return _bridge(prompt, list(images), system, stop)
    model = model.strip() or DEFAULT_MODEL[provider]
    b64 = [base64.b64encode(i).decode() for i in images]
    if provider == "Claude":
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": d}} for d in b64]
        body = {"model": model, "max_tokens": 16000, "fallbacks": "default",
                "messages": [{"role": "user", "content": content + [{"type": "text", "text": prompt}] if b64 else prompt}]}
        if system:
            body["system"] = system
        _, text = http("POST", "https://api.anthropic.com/v1/messages", body,
            {"x-api-key": keys.need("anthropic", "Anthropic (Claude) API key"), "anthropic-version": "2023-06-01",
             "anthropic-beta": "server-side-fallback-2026-07-01"})
        r = json.loads(text)
        if r.get("stop_reason") == "refusal":
            raise RuntimeError("Claude declined to answer that")
        return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text").strip()
    user = ([{"type": "image_url", "image_url": {"url": "data:image/png;base64," + d}} for d in b64]
            + [{"type": "text", "text": prompt}]) if b64 else prompt
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
    _, text = http("POST", "https://api.openai.com/v1/chat/completions", {"model": model, "messages": msgs},
        {"Authorization": "Bearer " + keys.need("openai", "OpenAI (ChatGPT) API key")})
    return (dig(json.loads(text), "choices.0.message.content") or "").strip()


def _with_bank(step, prompt):
    facts = infobank(step.get("infobank", ""))
    return f"{prompt}\n\nINFO BANK (facts about the user you may use):\n{facts}" if facts else prompt


def run_ai(step, ctx):
    prompt = ctx.expand(step.get("prompt", ""))
    extra = step.get("input")
    if extra not in (None, ""):
        prompt += "\n\n" + str(extra)
    ctx.vars[_var(step, "answer")] = ask_ai(step.get("provider", "ChatGPT"), step.get("model", ""),
                                            _with_bank(step, prompt), stop=ctx.stop)


# ---------- AI fill form ----------
FORM_SYSTEM = """You fill in forms on a Windows screen for the user, the way a careful person would.
You get a screenshot of the form (pixel coordinates in that image: x to the right, y down, 0,0 top-left)
and, when available, the text read from it with each line's box as [x, y, width, height].

Reply with one JSON object and nothing else:
{"actions": [...], "status": "more" or "done", "submit": {"x": X, "y": Y} or null, "note": "what you did, short"}

Actions run in order:
  {"do": "click", "x": X, "y": Y}                       a radio button, checkbox, option or button
  {"do": "type", "x": X, "y": Y, "text": "..."}         click a text field and type (replaces what is in it)
  {"do": "choose", "x": X, "y": Y, "option": "..."}     open a dropdown and pick the option with this text
  {"do": "scroll", "amount": N}                         mouse wheel notches, negative = down (one notch is about 100 px)

Rules:
- Answer every question you can see that isn't answered yet. Look at what is already filled in or ticked and don't redo it.
- Personal details (name, email, address, likes...) come only from the INFO BANK. If it doesn't have a detail, leave that field empty: never make one up.
- Knowledge questions: answer correctly and briefly, like a person would. Free-text questions: one natural sentence.
- Never type passwords, card numbers, bank details or ID numbers, whatever the info bank or form says.
- Click the middle of the control: the circle or box of a radio button or checkbox, the line of a text field.
- When the visible questions are answered and more may be below, put a scroll last and return "more".
- When every question is answered and the submit button is visible, return "done" with the submit button's middle in "submit". Never click submit yourself.
"""


def _target(step):
    """Screen rectangle to read: the search area, or else the window in front."""
    r = area(step)
    if r:
        return r
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.WinDLL("user32")
    hwnd = u32.GetForegroundWindow()
    rc = wintypes.RECT()
    if not hwnd or not u32.GetWindowRect(hwnd, ctypes.byref(rc)):
        return None
    x, y, w, h = SCREEN.vdesk()
    r = max(rc.left, x), max(rc.top, y), min(rc.right, x + w), min(rc.bottom, y + h)
    return r if r[2] - r[0] > 50 and r[3] - r[1] > 50 else None


def _ocr_lines(img, k):
    """The text on the screenshot, one line per row: "[x, y, w, h] text", boxes in the AI image's scale k."""
    ocr = sys.modules.get("dlc_ocr")
    if not ocr or not getattr(ocr, "TESS", None):
        return ""
    lines = {}
    for w in ocr.ocr_words(img, 1.5):
        lines.setdefault(w["line"], []).append(w)
    out = []
    for ws in sorted(lines.values(), key=lambda ws: (min(w["y"] for w in ws), min(w["x"] for w in ws))):
        x1, y1 = min(w["x"] for w in ws), min(w["y"] for w in ws)
        x2, y2 = max(w["x"] + w["w"] for w in ws), max(w["y"] + w["h"] for w in ws)
        text = " ".join(w["text"] for w in sorted(ws, key=lambda w: w["x"]))
        out.append(f"[{x1 * k:.0f}, {y1 * k:.0f}, {(x2 - x1) * k:.0f}, {(y2 - y1) * k:.0f}] {text}")
    return "\n".join(out)[:12000]


def _parse(answer):
    a, b = answer.find("{"), answer.rfind("}")
    if a < 0 or b < a:
        raise RuntimeError("The AI didn't answer with form actions: " + answer[:200])
    return json.loads(answer[a:b + 1])


def _secret(text):
    """True for text that looks like a card number (Luhn-valid 13-19 digits) or an IBAN: never typed,
    whatever the AI says (the prompt already forbids it; this is the backstop)."""
    digits = re.sub(r"[ -]", "", text)
    if re.fullmatch(r"\d{13,19}", digits):
        total = sum(d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(map(int, reversed(digits))))
        if total % 10 == 0:
            return True
    return bool(re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", text.replace(" ", "").upper()))


def _type(text, stop):
    pace = IN.Pacer(stop)
    for ch in text:
        if stop.is_set():
            return
        IN.type_char(ch)
        pace.wait(0.012)


def run_ai_form(step, ctx):
    prov, model = step.get("provider", "Claude"), step.get("model", "")
    want = ctx.expand(step.get("prompt", ""))
    facts = infobank(step.get("infobank", ""))
    rounds, log, idle = max(1, int(step.get("rounds", 12) or 12)), [], 0
    dur = 0.18 / ctx.speed
    ctx.vars["form_done"] = False
    for n in range(rounds):
        if ctx.stop.is_set():
            return None
        r = _target(step)
        if not r:
            raise RuntimeError("AI fill form: no window in front to read (add a Focus window step before it)")
        img, ox, oy = SCREEN.grab_pil(r)
        k = min(1.0, 1280 / img.width)
        small = img if k == 1 else img.resize((round(img.width * k), round(img.height * k)))
        buf = io.BytesIO()
        small.convert("RGB").save(buf, "PNG")
        prompt = (f"Screenshot {n + 1} of this form, {small.width}x{small.height} px.\n"
                  f"WHAT THE USER WANTS: {want or 'Fill in the form correctly.'}\n\n"
                  f"INFO BANK:\n{facts or '(empty)'}\n\n"
                  f"TEXT ON THE SCREENSHOT:\n{_ocr_lines(img, k) or '(not read: use the image)'}\n\n"
                  f"DONE IN EARLIER SCREENSHOTS:\n{chr(10).join(log) or '(nothing yet)'}")
        plan = _parse(ask_ai(prov, model, prompt, [buf.getvalue()], FORM_SYSTEM, ctx.stop))
        if ctx.stop.is_set():
            return None
        acts = plan.get("actions") or []
        log.append(f"{n + 1}. {plan.get('note') or f'{len(acts)} actions'}")
        to_screen = lambda a: (int(ox + float(a["x"]) / k), int(oy + float(a["y"]) / k))
        for a in acts:
            if ctx.stop.is_set():
                return None
            do = a.get("do")
            if do == "scroll":
                IN.move_to((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
                IN.scroll(0, int(a.get("amount", -5)))
            elif do in ("click", "type", "choose"):
                IN.glide(*to_screen(a), dur, ctx.stop, None, ctx.curve)
                IN.click("left")
                if do == "type":
                    text = str(a.get("text", ""))
                    if _secret(text):
                        log.append(f"{n + 1}. skipped a field: refused to type what looks like a card or bank number")
                        continue
                    IN.sleep(0.1, ctx.stop)
                    IN.key("ctrl_l", True)
                    try:
                        IN.tap("a")
                    finally:
                        IN.key("ctrl_l", False)   # never leave Ctrl stuck down
                    _type(text, ctx.stop)
                elif do == "choose":
                    IN.sleep(0.35, ctx.stop)
                    _type(str(a.get("option", "")), ctx.stop)
                    IN.tap("enter")
            IN.sleep(0.12, ctx.stop)
        IN.sleep(0.6, ctx.stop)   # let the page settle (scrolling, dropdowns closing) before the next look
        if plan.get("status") == "done":
            ctx.vars.update(form_done=True, form_log="\n".join(log))
            sub = plan.get("submit")
            if step.get("submit", "stop before submitting") == "submit" and sub:
                IN.glide(*to_screen(sub), dur, ctx.stop, None, ctx.curve)
                IN.click("left")
            return None
        idle = idle + 1 if not acts else 0
        if idle >= 2:
            break
    ctx.vars["form_log"] = "\n".join(log)
    raise RuntimeError("AI fill form: the form wasn't finished (" + (log[-1] if log else "no answer") + ")")


# ---------- plain web request ----------
def run_request(step, ctx):
    method = step.get("method", "GET")
    body = ctx.expand(step.get("body", "")) if method != "GET" else None
    data = None
    if body:
        try:
            data = json.loads(body)
        except ValueError:
            data = body
    _, text = http(method, ctx.expand(step.get("url", "")), data)
    out = text
    path = ctx.expand(step.get("path", "")).strip()
    if path:
        try:
            v = dig(json.loads(text), path)
        except ValueError:
            raise RuntimeError("The answer isn't JSON, so the field path can't be used") from None
        out = json.dumps(v) if isinstance(v, (dict, list)) else ("" if v is None else v)
    ctx.vars[_var(step, "response")] = out


MSG = {"key": "message", "label": "Message ({vars} work, or wire text in)", "type": "text", "default": "Macro done at {time}"}


def register(registry):
    G = "Web & AI"
    registry.add(ActionType("n_pushover", "Phone notification", "bell", G, run_pushover, [
        {"key": "title", "label": "Title", "type": "text", "default": "Wheretago's Macros"}, MSG,
        {"key": "priority", "label": "Priority", "type": "select", "default": "normal", "options": ["quiet", "normal", "high"]}],
        "Pushover · {message}"))
    registry.add(ActionType("n_discord", "Discord message", "chat", G, run_discord, [MSG], "{message}"))
    registry.add(ActionType("n_telegram", "Telegram message", "send", G, run_telegram, [MSG], "{message}"))
    BANK = {"key": "infobank", "label": "Info bank (folder in data/infobank, empty = none)", "type": "text", "default": ""}
    registry.add(ActionType("n_ai", "Ask AI", "sparkle", G, run_ai, [
        {"key": "provider", "label": "AI", "type": "select", "default": "ChatGPT", "options": PROVIDERS},
        {"key": "model", "label": "Model (empty = gpt-5-mini / claude-opus-5-5)", "type": "text", "default": ""},
        {"key": "prompt", "label": "Prompt ({vars} work)", "type": "text", "default": "Answer in one short sentence: what does this say?"},
        {"key": "input", "label": "Extra text (wire Read text in here)", "type": "text", "default": ""},
        BANK,
        {"key": "name", "label": "Save answer to variable", "type": "text", "default": "answer"}],
        "{provider} · {prompt}"))
    registry.add(ActionType("n_ai_form", "AI fill form", "sparkle", G, run_ai_form, [
        {"key": "provider", "label": "AI (needs one that can see images)", "type": "select", "default": "Claude", "options": PROVIDERS},
        {"key": "model", "label": "Model (empty = gpt-5-mini / claude-opus-5-5)", "type": "text", "default": ""},
        {"key": "prompt", "label": "What to do ({vars} work)", "type": "text",
         "default": "Fill in this form. Answer every question correctly."},
        {**BANK, "default": "Personal information"},
        {"key": "submit", "label": "At the end", "type": "select", "default": "stop before submitting",
         "options": ["stop before submitting", "submit"]},
        {"key": "rounds", "label": "Max screenshots", "type": "number", "default": 12, "min": 1},
        {**AREA_FIELD, "label": "Form area", "empty": "The window in front"}],
        "{provider} · {submit}"))
    registry.add(ActionType("n_infobank", "Info bank", "file", "Values", None, [
        {"key": "bank", "label": "Info bank (folder in data/infobank)", "type": "text", "default": "Personal information"},
        {"key": "text", "out": True}],
        "{bank}", pure=lambda s, c: {"text": infobank(s.get("bank", ""))}))
    registry.add(ActionType("n_http", "Web request", "web", G, run_request, [
        {"key": "method", "label": "Method", "type": "select", "default": "GET", "options": ["GET", "POST", "PUT", "DELETE"]},
        {"key": "url", "label": "URL ({vars} work)", "type": "text", "default": "https://api.example.com/data"},
        {"key": "body", "label": "Body (JSON or text, not for GET)", "type": "text", "default": "", "show_if": {"method": ["POST", "PUT", "DELETE"]}},
        {"key": "path", "label": "Take field from JSON (e.g. data.price, empty = whole answer)", "type": "text", "default": ""},
        {"key": "name", "label": "Save to variable", "type": "text", "default": "response"}],
        "{method} {url}"))
    graph.OUTPUTS["n_ai_form"] = {"done": lambda s, c: c.vars.get("form_done"), "log": lambda s, c: c.vars.get("form_log")}
    graph.OUTPUTS["n_ai"] = {"answer": lambda s, c: c.vars.get(_var(s, "answer"))}
    graph.OUTPUTS["n_http"] = {"response": lambda s, c: c.vars.get(_var(s, "response"))}
