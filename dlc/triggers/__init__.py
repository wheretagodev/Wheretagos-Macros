"""Triggers Pack DLC: starts macros on its own."""
import ctypes
import hmac
import json
import logging
import threading
import time
from ctypes import wintypes

from core.paths import DATA
from core.registry import TriggerType

log = logging.getLogger("wma.console")

DAYS = {"every day": range(7), "weekdays": range(5), "weekends": (5, 6)}


def check_time(trig, st, now):
    """Fires once when the clock reaches HH:MM on the chosen days."""
    lt = time.localtime(now)
    try:
        hh, mm = (int(p) for p in str(trig.get("at", "09:00")).split(":")[:2])
    except ValueError:
        return False
    if lt.tm_wday not in DAYS.get(trig.get("days", "every day"), range(7)):
        return False
    stamp = time.strftime("%Y-%m-%d", lt)
    if (lt.tm_hour, lt.tm_min) == (hh, mm) and st.get("last") != stamp:
        st["last"] = stamp
        return True
    return False


def check_interval(trig, st, now):
    """Fires every N minutes, the first time N minutes after it was switched on."""
    every = max(0.1, float(trig.get("minutes", 15))) * 60
    if "next" not in st or st.get("every") != every:
        st["every"], st["next"] = every, now + every
        return False
    if now >= st["next"]:
        st["next"] = now + every
        return True
    return False


def _window_present(title):
    u32, title, found = ctypes.windll.user32, title.lower().strip(), [False]

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        if u32.IsWindowVisible(h):
            n = u32.GetWindowTextLengthW(h)
            b = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(h, b, n + 1)
            if title and title in b.value.lower():
                found[0] = True
                return False
        return True

    u32.EnumWindows(cb, 0)
    return found[0]


def check_window(trig, st, now, present=_window_present):
    """Fires when a matching window appears (not again until it has closed)."""
    is_there = present(trig.get("title", ""))
    was = st.get("was", is_there if trig.get("ignore_existing", "yes") == "yes" else False)
    st["was"] = is_there
    return is_there and not was


class _LII(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def idle_seconds():
    lii = _LII(ctypes.sizeof(_LII), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
    return (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) / 1000


def check_idle(trig, st, now, idle=idle_seconds):
    """Fires once after N minutes without keyboard/mouse input, re-arms when you're back."""
    limit = max(0.1, float(trig.get("minutes", 5))) * 60
    s = idle()
    if s < limit:
        st["armed"] = True
        return False
    if st.get("armed", True):
        st["armed"] = False
        return True
    return False


# ---------- web signals: a local web address that starts the macro ----------
_servers = {}            # (host, port) -> HTTPServer
_inbox = {}              # (port, path) -> list of {var: value} dicts waiting to fire
_lock = threading.Lock()


def _signal_server(port, host):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import parse_qsl, urlsplit

    class H(BaseHTTPRequestHandler):
        def _take(self, body=""):
            u = urlsplit(self.path)
            path = u.path.strip("/").lower()
            vals = dict(parse_qsl(u.query))
            # Browsers mark requests a web page makes (Sec-Fetch-Site / Origin). Without a secret, a page you
            # visit must not fire your macros through a hidden image or fetch; typing the URL yourself ("none") may.
            site = self.headers.get("Sec-Fetch-Site")
            vals["_web_page"] = bool(self.headers.get("Origin")) or (site is not None and site != "none")
            if body:
                vals["body"] = body
                try:
                    data = json.loads(body)
                    if isinstance(data, dict):
                        vals.update({k: v if isinstance(v, (str, int, float)) else json.dumps(v) for k, v in data.items()})
                except ValueError:
                    vals.update(dict(parse_qsl(body)))
            with _lock:
                q = _inbox.get((port, path))
                ok = q is not None and len(q) < 50   # a flood can't queue forever
                if ok:
                    q.append(vals)
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok\n" if ok else b"no macro listens here\n")

        def do_GET(self):
            self._take()

        def do_POST(self):
            n = min(int(self.headers.get("Content-Length") or 0), 1 << 20)
            self._take(self.rfile.read(n).decode("utf-8", "replace"))

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer((host, port), H)
    threading.Thread(target=srv.serve_forever, daemon=True, name=f"signal-{port}").start()
    return srv


def check_webhook(trig, st, now):
    """Fires when something opens http://<this PC>:<port>/<path>?key=<secret>. Values sent along
    (query, form or JSON body) become variables: /todo?title=Essay gives {title}."""
    port = int(trig.get("port", 8787) or 8787)
    path = str(trig.get("path", "run")).strip("/").lower()
    lan = trig.get("listen") == "my network"
    secret = str(trig.get("secret", "")).strip()
    if lan and not secret:
        raise ValueError("Web signal: set a secret key before listening on your network")
    host = "0.0.0.0" if lan else "127.0.0.1"
    with _lock:
        _inbox.setdefault((port, path), [])
        if (host, port) not in _servers:
            _servers[(host, port)] = _signal_server(port, host)
        q = _inbox[(port, path)]
        while q:
            vals = q.pop(0)
            from_page = vals.pop("_web_page", False)
            if secret and not hmac.compare_digest(str(vals.pop("key", "")), secret):
                continue
            if not secret and from_page:
                log.warning("Web signal ignored: a web page tried to start a macro (set a secret key to allow pages)")
                continue
            vals.pop("key", None)
            st["vars"] = vals
            return True
    return False


# ---------- feeds: RSS / Atom / calendar (iCal) / JSON, one run per new item ----------
SEEN_FILE = DATA / "feeds_seen.json"


def _ical_date(v):
    v = v.split(":")[-1].strip()
    return f"{v[:4]}-{v[4:6]}-{v[6:8]}" + (f" {v[9:11]}:{v[11:13]}" if "T" in v else "") if len(v) >= 8 else v


def parse_feed(text):
    """[{id, title, link, date, text}] from RSS, Atom, iCal (VEVENT/VTODO) or JSON."""
    import xml.etree.ElementTree as ET
    t = text.lstrip("﻿ \r\n\t")
    items = []
    if t.startswith("BEGIN:VCALENDAR"):
        lines = []
        for ln in t.splitlines():   # unfold long lines
            if ln[:1] in (" ", "\t") and lines:
                lines[-1] += ln[1:]
            else:
                lines.append(ln)
        cur = None
        for ln in lines:
            if ln in ("BEGIN:VEVENT", "BEGIN:VTODO"):
                cur = {}
            elif ln in ("END:VEVENT", "END:VTODO") and cur is not None:
                items.append({"id": cur.get("UID", "") + cur.get("SUMMARY", ""), "title": cur.get("SUMMARY", ""),
                              "link": cur.get("URL", ""), "date": _ical_date(cur.get("DUE") or cur.get("DTSTART", "")),
                              "text": cur.get("DESCRIPTION", "")})
                cur = None
            elif cur is not None and ":" in ln:
                k, v = ln.split(":", 1)
                key = k.split(";")[0].upper()
                cur[key] = (k + ":" + v) if key in ("DTSTART", "DUE") else v.replace("\\n", " ").replace("\\,", ",").replace("\\;", ";")
        return items
    if t[:1] in "[{":
        data = json.loads(t)
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [data])
        for d in data:
            if isinstance(d, dict):
                g = lambda *ks: next((str(d[k]) for k in ks if d.get(k) not in (None, "")), "")
                items.append({"id": g("id", "guid", "url", "link", "title"), "title": g("title", "name", "summary"),
                              "link": g("url", "link", "alternateLink"), "date": g("date", "due", "dueDate", "published", "updated", "created"),
                              "text": g("description", "text", "content", "body")})
        return items
    root = ET.fromstring(t)
    strip = lambda e: e.tag.rsplit("}", 1)[-1]
    for e in root.iter():
        if strip(e) not in ("item", "entry"):
            continue
        f = {}
        for c in e:
            n = strip(c)
            if n == "link" and c.get("href"):
                f.setdefault("link", c.get("href"))
            elif c.text:
                f.setdefault(n, c.text.strip())
        items.append({"id": f.get("guid") or f.get("id") or f.get("link") or f.get("title", ""), "title": f.get("title", ""),
                      "link": f.get("link", ""), "date": f.get("pubDate") or f.get("updated") or f.get("published", ""),
                      "text": f.get("description") or f.get("summary") or f.get("content", "")})
    return items


def _fetch(url):
    import urllib.request
    url = url.strip().replace("webcal://", "https://", 1)
    req = urllib.request.Request(url, headers={"User-Agent": "WheretagoMacros"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def _seen_load():
    try:
        return json.loads(SEEN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def check_feed(trig, st, now, fetch=_fetch, run=lambda f: threading.Thread(target=f, daemon=True).start()):
    """Checks the address every N minutes; runs the macro once per new item with {item_title}, {item_link},
    {item_date}, {item_text}. Seen items are remembered, so restarting the app doesn't repeat them."""
    url = str(trig.get("url", "")).strip()
    if not url:
        return False
    if st.get("queue"):
        st["vars"] = st["queue"].pop(0)
        return True
    every = max(1.0, float(trig.get("minutes", 15) or 15)) * 60
    if now < st.get("next", 0) or st.get("busy"):
        return False
    st["next"], st["busy"] = now + every, True

    def work():
        try:
            items = parse_feed(fetch(url))
            with _lock:
                seen_all = _seen_load()
                first = url not in seen_all
                seen = set(seen_all.get(url, []))
                new = [i for i in items if i["id"] and i["id"] not in seen]
                if first and trig.get("existing", "skip") == "skip":
                    new = []
                seen_all[url] = list(seen | {i["id"] for i in items})[-2000:]
                SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
                SEEN_FILE.write_text(json.dumps(seen_all), encoding="utf-8")
            st.setdefault("queue", []).extend({"item_" + k: v for k, v in i.items() if k != "id"} for i in new)
        except Exception as e:
            import logging
            logging.getLogger("wma").warning(f"feed {url[:60]}: {e}")
        finally:
            st["busy"] = False
    run(work)
    return False


def register(registry):
    registry.add_trigger(TriggerType("tr_time", "At a time", "⏰", check_time, [
        {"key": "at", "label": "Time (24h)", "type": "text", "default": "09:00"},
        {"key": "days", "label": "Days", "type": "select", "default": "weekdays", "options": list(DAYS)}],
        "{at} · {days}"))
    registry.add_trigger(TriggerType("tr_interval", "Every N minutes", "↻", check_interval, [
        {"key": "minutes", "label": "Minutes", "type": "number", "default": 15, "min": 1}], "every {minutes} min"))
    registry.add_trigger(TriggerType("tr_window", "When a window appears", "▣", check_window, [
        {"key": "title", "label": "Title contains", "type": "text", "default": "Notepad"},
        {"key": "ignore_existing", "label": "Ignore if already open", "type": "select", "default": "yes", "options": ["yes", "no"]}],
        "“{title}” opens"))
    registry.add_trigger(TriggerType("tr_idle", "When I'm idle", "☾", check_idle, [
        {"key": "minutes", "label": "Idle minutes", "type": "number", "default": 5, "min": 1}], "idle {minutes} min"))
    registry.add_trigger(TriggerType("tr_webhook", "Web signal", "⇣", check_webhook, [
        {"key": "path", "label": "Address name", "type": "text", "default": "run"},
        {"key": "port", "label": "Port", "type": "number", "default": 8787, "min": 1024},
        {"key": "listen", "label": "Who can send it", "type": "select", "default": "this PC only", "options": ["this PC only", "my network"]},
        {"key": "secret", "label": "Secret key (?key=...)", "type": "text", "default": ""}],
        "http://localhost:{port}/{path}"))
    registry.add_trigger(TriggerType("tr_feed", "New item in a feed or calendar", "≋", check_feed, [
        {"key": "url", "label": "Feed or calendar address (RSS, iCal, JSON)", "type": "text", "default": ""},
        {"key": "minutes", "label": "Check every (minutes)", "type": "number", "default": 15, "min": 1},
        {"key": "existing", "label": "Items already there", "type": "select", "default": "skip", "options": ["skip", "run for each"]}],
        "new item · every {minutes} min"))
