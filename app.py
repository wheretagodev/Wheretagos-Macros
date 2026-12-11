"""Wheretago's Macros: Python engine + WebView2 UI (pywebview)."""
import base64
import ctypes
from ctypes import wintypes
import json
import os
import threading
import time
import uuid
from pathlib import Path

from pynput import keyboard, mouse

from core import actions  # noqa: F401  (registers core step types)
from core import flow, graph, installers, keys, overlay, trust, version  # noqa: F401  (DLCs import these at runtime: keep them in the exe)
from core import dlc
from core import inputs as IN
from core import screen as SCREEN
from core.inputs import key_to_str, moved_by_us
from core.player import Player
from core.recorder import Recorder, cap_waits, only
from core.triggers import TriggerService
from core.registry import registry

from core.paths import DATA, UI

import logging
DATA.mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=DATA / "app.log", level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("wma")
MACROS = DATA / "macros"
IMAGES = DATA / "images"
SETTINGS = DATA / "settings.json"
MACROS.mkdir(parents=True, exist_ok=True)

TITLE = "Wheretago's Macros"
MODS = {"ctrl": "ctrl", "ctrl_l": "ctrl", "ctrl_r": "ctrl", "shift": "shift", "shift_l": "shift",
        "shift_r": "shift", "alt": "alt", "alt_l": "alt", "alt_r": "alt", "alt_gr": "alt",
        "cmd": "win", "cmd_l": "win", "cmd_r": "win"}
MOD_ORDER = ["ctrl", "alt", "shift", "win"]
_VK_MODS = {"ctrl": (0x11,), "alt": (0x12,), "shift": (0x10,), "win": (0x5B, 0x5C)}


def physical_mods():
    ks = ctypes.windll.user32.GetAsyncKeyState
    return {m for m, vks in _VK_MODS.items() if any(ks(v) & 0x8000 for v in vks)}


def single_instance():
    """Only one copy may run (two would double every hotkey). Returns False if another is open."""
    k32 = ctypes.windll.kernel32
    global _MUTEX
    _MUTEX = k32.CreateMutexW(None, False, "Local\\WheretagoMacroApp")
    if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        u32 = ctypes.windll.user32
        h = u32.FindWindowW(None, TITLE)
        if h:
            u32.ShowWindow(h, 9)
            u32.SetForegroundWindow(h)
        return False
    return True

DEFAULT_SETTINGS = {
    "hotkeys": {"record": "f9", "play": "f10", "stop": "esc"},
    "dlc": [],
    "record_moves": False,
    "minimize_on_record": True,
    "show_overlay": True,
    "record_countdown": 3,
    "minimize_on_play": True,
    "input_backend": "sendinput",
    "screen_backend": "gdi",
    "theme": "redline",
    "merge_taps": False,
    "new_as_nodes": True,
    "corner_stop": True,
    "close_action": "ask",   # ask / background / quit
    "cap_waits": 0,
    "record_only": "both",
    "rec_keys": True,
    "rec_clicks": True,
    "accent": "purple",
    "settings_v": 3,
}


def _read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2), encoding="utf-8")
    tmp.replace(path)


VK2KEY = {k.value.vk: k for k in keyboard.Key if getattr(k.value, "vk", None)}


def _own_window_in_front():
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.windll.user32.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value == os.getpid()


class Api:
    def __init__(self):
        self._window = None
        saved = _read(SETTINGS, {})
        self._settings = {**DEFAULT_SETTINGS, **saved}
        if saved.get("settings_v", 1) < 2:   # v2.1: countdown on by default, play hides the window
            self._settings.update(record_countdown=3, minimize_on_play=True, settings_v=2)
        if self._settings.get("settings_v", 1) < 3:   # v2.2: "Capture" became three listen toggles
            ro = self._settings.get("record_only", "both")
            self._settings.update(rec_keys=ro != "mouse", rec_clicks=ro != "keyboard", record_only="both", settings_v=3)
        self._apply_backends()
        for d in self._settings["dlc"]:
            try:
                dlc.load(d)
            except Exception as e:
                print("DLC failed:", d, e)
        self._player = Player()
        self._player.load_macro = lambda mid: _read(MACROS / f"{mid}.json", None)
        self._tsvc = TriggerService(
            load_all=lambda: [m for m in (_read(p, None) for p in MACROS.glob("*.json")) if m],
            fire=self._fire_trigger)
        self._tsvc.paused = bool(self._settings.get("pause_triggers"))
        self._recorder = Recorder()
        self._recorder.on_event = lambda n: self._emit("rec_count", n)
        self._current = None          # macro the hotkeys act on
        self._pick = None
        self._mods, self._down = set(), {}
        self._phys_mods = physical_mods   # tests set this to None to use tracked state only
        self._held_trigger = None
        self._playing_id = None
        self._ms = None               # mouse side-button hook, only while a hotkey uses one
        self._overlay = None
        self._counting = False
        self._cancel_count = False
        self._console, self._vars_sent = False, 0.0
        api_ref = self

        class _ToConsole(logging.Handler):   # warnings and errors (a feed that failed...) show in the open console
            def emit(self, rec):
                if api_ref._console:
                    api_ref._emit("log", {"level": rec.levelname.lower(), "msg": rec.getMessage()[:400]})
        to_console = _ToConsole(logging.INFO)
        to_console.addFilter(lambda rec: rec.levelno >= logging.WARNING or rec.name == "wma.console")   # info only when meant for the console
        log.addHandler(to_console)
        self._hid_for_play = False
        self._sync_ignored()
        self._swallowed = set()
        self._kb = keyboard.Listener(on_press=self._press, on_release=self._release,
                                     win32_event_filter=self._key_filter)
        self._kb.daemon = True
        self._kb.start()

    # ---------- plumbing ----------
    def _emit(self, kind, data=None):
        if self._window:
            payload = json.dumps({"kind": kind, "data": data})
            try:
                self._window.evaluate_js(f"window.onHub && window.onHub({payload})")
            except Exception:
                pass

    def _sync_ignored(self):
        self._recorder.ignore_keys = {c.split("+")[-1] for c in self._settings["hotkeys"].values()}
        # per-macro trigger hotkeys: combo -> (macro id, mode)
        self._triggers = {}
        for p in MACROS.glob("*.json"):
            m = _read(p, None)
            if m and m.get("hotkey"):
                self._triggers[m["hotkey"]] = (m["id"], m.get("mode", "toggle"))
        self._recorder.ignore_keys |= {c.split("+")[-1] for c in self._triggers}
        self._sync_mouse()

    def _sync_mouse(self):
        """Mouse 4/5 (side buttons) as hotkeys. The mouse hook only runs while some hotkey uses one."""
        want = any(c and c.split("+")[-1] in XBUTTONS.values() for c in [*self._settings["hotkeys"].values(), *self._triggers])
        if want and not self._ms:
            self._ms = mouse.Listener(win32_event_filter=self._mouse_filter)
            self._ms.daemon = True
            self._ms.start()
        elif not want and self._ms:
            self._ms.stop()
            self._ms = None

    def _mouse_filter(self, msg, d):
        if msg not in (0x20B, 0x20C) or d.flags & 0x01:   # only real XBUTTON down/up
            return True
        k = XBUTTONS.get(d.mouseData >> 16)
        if not k:
            return True
        if msg == 0x20C:
            if k in self._swallowed:
                self._swallowed.discard(k)
                self._release(k)
                self._ms.suppress_event()
            return True
        if not _own_window_in_front() and self._is_mine(k):
            self._swallowed.add(k)
            self._press(k)
            self._ms.suppress_event()   # the browser's Back never fires for a hotkey
        return True

    def _is_mine(self, k):
        mods = self._mods & self._phys_mods() if self._phys_mods else self._mods
        combo = "+".join([m for m in MOD_ORDER if m in mods] + [k])
        hk = self._settings["hotkeys"]
        return combo in (hk["record"], hk["play"]) or combo in self._triggers or (combo == hk["stop"] and self._player.playing)

    def _key_filter(self, msg, d):
        """Runs in the keyboard hook. Injected keys (ours, or other tools') are ignored. The app's own
        hotkeys are handled here and swallowed, so the app you're in never sees them: F10 is Windows'
        menu key, and letting it through opened Notepad's menu and sent the macro's keys into it."""
        if d.flags & 0x10:
            return False
        vk, down = d.vkCode, msg in (0x100, 0x104)
        if not down:
            if vk in self._swallowed:
                self._swallowed.discard(vk)
                self._release(VK2KEY.get(vk) or keyboard.KeyCode.from_vk(vk))
                self._kb.suppress_event()
            return True
        key = VK2KEY.get(vk) or keyboard.KeyCode.from_vk(vk)
        k = key_to_str(key)
        # only named keys (F-keys, Insert...): a letter hotkey still types, as it always did
        if vk not in self._swallowed and (vk not in VK2KEY or MODS.get(k) or _own_window_in_front()):
            return True   # in our own window, keys stay ours (e.g. to set a hotkey)
        if vk in self._swallowed or self._is_mine(k):
            self._swallowed.add(vk)
            self._press(key)
            self._kb.suppress_event()
        return True

    def _press(self, key):
        k = key if isinstance(key, str) else key_to_str(key)   # str: a mouse side button
        mod = MODS.get(k)
        if mod:
            self._mods.add(mod)
        if self._pick and k == "esc":
            self._pick_done(None)
            return
        if not isinstance(key, str):
            self._recorder.key(key, True)
        now = time.monotonic()
        repeat = k in self._down and now - self._down[k] < 0.6  # auto-repeat refreshes this; a lost release expires
        self._down[k] = now
        if mod or repeat:
            return  # modifiers alone and auto-repeat never trigger
        if self._phys_mods:
            # Trust the real keyboard: releases get lost on Win+L / Ctrl+Alt+Del / UAC prompts.
            self._mods &= self._phys_mods()
        combo = "+".join([m for m in MOD_ORDER if m in self._mods] + [k])
        hk = self._settings["hotkeys"]
        go = lambda fn, *a: threading.Thread(target=fn, args=a, daemon=True).start()
        if combo == hk["record"]:
            go(self._toggle_record)
        elif self._recorder.recording:
            return
        elif combo == hk["stop"] and self._player.playing:
            self._player.stop()
        elif combo == hk["play"]:
            go(self._toggle_play)
        elif combo in self._triggers:
            mid, mode = self._triggers[combo]
            go(self._trigger, mid, mode, k)

    def _release(self, key):
        k = key if isinstance(key, str) else key_to_str(key)
        self._mods.discard(MODS.get(k))
        self._down.pop(k, None)
        if not isinstance(key, str):
            self._recorder.key(key, False)
        if self._held_trigger and self._held_trigger == k:
            self._held_trigger = None
            self._player.stop()

    def _trigger(self, mid, mode, k):
        playing_this = self._player.playing and self._playing_id == mid
        if self._player.playing:
            self._player.stop()
            self._player.thread.join(1)
            if playing_this and mode != "once":
                return  # second press stops it
        m = _read(MACROS / f"{mid}.json", None)
        if not m:
            return
        if mode == "hold":
            self._held_trigger = k
            m = {**m, "loops": 0}
        elif mode == "toggle":
            pass
        self.play(m)

    def _fire_trigger(self, m, trig):
        if self._player.playing or self._recorder.recording or self._counting:
            return  # never interrupt something already running
        self._emit("triggered", {"name": m["name"], "type": trig.get("type")})
        self.play({**m, "_vars": trig["_vars"]} if trig.get("_vars") else m)

    def _toggle_record(self):
        if self._counting:
            self._cancel_count = True   # a second press during the countdown cancels it
        elif self._recorder.recording:
            self.stop_record()
        else:
            self.start_record()

    def _toggle_play(self):
        if self._player.playing:
            self._player.stop()
        elif self._current:
            self.play(self._current)

    # ---------- state ----------
    def bootstrap(self):
        return {
            "types": registry.describe(),
            "triggers": registry.describe_triggers(),
            "settings": self._settings,
            "macros": self.list_macros(),
            "dlc": self.list_dlc(),
        }

    def _apply_backends(self, patch=None):
        """Switch input / screen backends. Returns an error message, or None."""
        err = None
        for key, mod, default in (("input_backend", IN, "sendinput"), ("screen_backend", SCREEN, "gdi")):
            if patch is not None and key not in patch:
                continue
            try:
                mod.set_backend(self._settings.get(key, default))
            except BaseException as e:  # pip can raise SystemExit
                log.exception(f"{key} {self._settings.get(key)} failed")
                err = f"Couldn't start {self._settings.get(key)}: {e}"
                self._settings[key] = default
                mod.set_backend(default)
        return err

    def backends(self):
        return {"input": [[b.id, b.label] for b in IN.BACKENDS.values()],
                "screen": [[b.id, b.label] for b in SCREEN.BACKENDS.values()]}

    def save_settings(self, patch):
        accent_hex = patch.pop("accent_hex", None)
        self._settings.update(patch)
        err = self._apply_backends(patch)
        if accent_hex:
            self._settings["accent_hex"] = accent_hex
        if self._overlay and ("theme" in patch or accent_hex):
            self._overlay.theme(*theme_of(self._settings))
        if "pause_triggers" in patch:
            self._tsvc.paused = bool(patch["pause_triggers"])
        _write(SETTINGS, self._settings)
        self._sync_ignored()
        return {**self._settings, "_error": err} if err else self._settings

    # ---------- macros ----------
    def list_macros(self):
        out = []
        for p in MACROS.glob("*.json"):
            m = _read(p, None)
            if isinstance(m, dict) and "id" in m:  # skip broken / foreign files instead of failing the list
                out.append({"id": m["id"], "name": m.get("name") or m["id"], "count": len(m.get("steps") or []) or len((m.get("graph") or {}).get("nodes", [])), "group": m.get("group") or "",
                            "hotkey": m.get("hotkey"), "created": m.get("created", m.get("updated", 0)),
                            "runs": m.get("stats", {}).get("runs", 0), "last": m.get("stats", {}).get("last")})
        return sorted(out, key=lambda m: -m["created"])

    def duplicate_macro(self, mid):
        m = _read(MACROS / f"{mid}.json", None)
        if not m:
            return None
        m = {**m, "id": uuid.uuid4().hex[:10], "name": m["name"] + " copy", "hotkey": None, "created": time.time()}
        return self.save_macro(m)

    def export_macro(self, mid):
        m = _read(MACROS / f"{mid}.json", None)
        safe = "".join(c for c in m["name"] if c.isalnum() or c in " -_").strip() or "macro"
        import webview
        res = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename=f"{safe}.wmacro",
                                              file_types=("Wheretago macro (*.wmacro)",))
        if not res:
            return False
        path = res if isinstance(res, str) else res[0]
        trig = [{k: v for k, v in t.items() if k != "secret"} for t in m.get("triggers") or []]   # a shared file never carries your web-signal secret
        Path(path).write_text(json.dumps({**m, "hotkey": None, "triggers": trig}, indent=2), encoding="utf-8")
        return True

    READS = {"w_rfile": "reads text files", "x_open": "opens Excel files", "x_read": "reads Excel cells",
             "for_rows": "reads a spreadsheet", "n_infobank": "reads your info bank", "o_read_text": "reads text on screen",
             "w_clip": "uses the clipboard"}   # Python is listed once, under SENDS: it can do both
    SENDS = {"n_http": "sends web requests", "n_pushover": "sends Pushover messages", "n_discord": "posts to Discord",
             "n_telegram": "sends Telegram messages", "n_ai": "sends text to an AI", "n_ai_form": "sends screenshots to an AI",
             "n_python": "runs Python code"}

    RUNS = {"w_launch": "opens programs, files or links", "x_macro": "runs Excel macros"}   # risky on their own

    @classmethod
    def import_risk(cls, m):
        """A warning when an imported macro could read your data AND send it somewhere, else None."""
        found = set()

        def walk(steps):
            for s in steps or []:
                if isinstance(s, dict):
                    found.add(s.get("type"))
                    walk(s.get("steps") if isinstance(s.get("steps"), list) else None)   # Step list blocks
        walk(m.get("steps"))
        walk((m.get("graph") or {}).get("nodes"))
        runs = sorted({cls.RUNS[t] for t in found if t in cls.RUNS})
        if runs:
            return f"It {' and '.join(runs)}: that can run any program on this PC."
        reads = sorted({cls.READS[t] for t in found if t in cls.READS})
        sends = sorted({cls.SENDS[t] for t in found if t in cls.SENDS})
        if reads and sends:
            return f"It {', '.join(reads)} and {', '.join(sends)}: it could send your data somewhere."
        return None

    def import_file(self, path):
        """Add a .wmacro to the library as a new macro (with "risk" set when it needs a warning), or None."""
        m = _read(Path(path), None)
        if not (isinstance(m, dict) and isinstance(m.get("steps"), list)):
            return None
        m.update(id=uuid.uuid4().hex[:10], hotkey=None, created=time.time())
        m.setdefault("name", Path(path).stem)
        risk = self.import_risk(m)
        if risk:
            m.pop("triggers", None)   # a risky macro never starts on its own
        saved = self.save_macro(m)
        return {**saved, "risk": risk} if risk else saved

    def import_macros(self):
        import webview
        res = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True,
                                              file_types=("Wheretago macro (*.wmacro;*.json)",))
        last = None
        for path in res or []:
            last = self.import_file(path) or last
        return last

    def take_opened(self):
        """.wmacro files double-clicked in Explorer (queued by main(), also while this window was open)."""
        try:
            paths = OPEN_Q.read_text(encoding="utf-8").splitlines()
            OPEN_Q.unlink()
        except OSError:
            return []
        return [m for m in (self.import_file(p) for p in paths if p.strip()) if m]

    def check_hotkey(self, combo, mid):
        """Returns who already owns this hotkey (or None)."""
        for k, v in self._settings["hotkeys"].items():
            if v == combo:
                return f"the global {k} hotkey"
        for p in MACROS.glob("*.json"):
            m = _read(p, None)
            if m and m["id"] != mid and m.get("hotkey") == combo:
                return f"“{m['name']}”"
        return None

    def load_macro(self, mid):
        m = _read(MACROS / f"{mid}.json", None)
        self._current = m
        return m

    def new_macro(self, name="Untitled macro", nodes=False):
        m = {"id": uuid.uuid4().hex[:10], "name": name, "steps": [], "speed": 1.0, "loops": 1,
             "hotkey": None, "mode": "toggle", "created": time.time(), "updated": time.time()}
        if nodes:
            m["graph"] = {"nodes": [{"id": "n0", "type": "start", "pos": [60, 40]}], "wires": []}
        return self.save_macro(m)

    def save_macro(self, m):
        if m.get("graph"):
            m["steps"] = []   # the simple view's rows are only a view of the graph
        m["updated"] = time.time()
        m.setdefault("created", m["updated"])
        old = _read(MACROS / f"{m['id']}.json", {})
        if old.get("stats"):
            m["stats"] = old["stats"]  # the engine owns run stats; the UI copy may be stale
        _write(MACROS / f"{m['id']}.json", m)
        self._current = m
        if old.get("hotkey") != m.get("hotkey") or old.get("mode") != m.get("mode"):
            self._sync_ignored()
        if old.get("triggers") != m.get("triggers"):
            self._tsvc.reload()
        return m

    def delete_macro(self, mid):
        (MACROS / f"{mid}.json").unlink(missing_ok=True)
        if self._current and self._current["id"] == mid:
            self._current = None
        self._sync_ignored()
        self._tsvc.reload()
        return self.list_macros()

    def set_current(self, m):
        self._current = m

    # ---------- overlay ----------
    def _ov(self, mode=None, title="", sub="", key=""):
        ov = self._overlay
        if not ov or not self._settings.get("show_overlay", True):
            return
        try:
            if mode is None:
                ov.hide()
            else:
                ov.show(mode, title, sub, key)
        except Exception:
            pass

    def _hk_label(self, which):
        return self._settings["hotkeys"][which].replace("+", " + ").upper()

    # ---------- record ----------
    def start_record(self):
        if self._recorder.recording or self._player.playing or self._counting:
            return False
        st = self._settings
        if not (st.get("rec_keys", True) or st.get("rec_clicks", True) or st.get("record_moves")):
            self._emit("notice", "Recording is set to listen to nothing. Turn something on next to Record.")
            return False
        if self._settings["minimize_on_record"] and self._window:
            self._window.minimize()
        self._counting = True
        self._cancel_count = False
        try:
            for n in range(int(self._settings.get("record_countdown", 0)), 0, -1):
                self._ov("count", f"Recording in {n}", f"Get into position · {self._hk_label('record')} cancels", "")
                self._emit("countdown", n)
                for _ in range(10):
                    time.sleep(0.1)
                    if self._cancel_count:
                        break
                if self._cancel_count:
                    break
        finally:
            self._counting = False
        if self._cancel_count:
            self._ov(None)
            if self._window:
                self._window.restore()
            self._emit("recorded", [])
            return False
        self._recorder.ignore_rect = None  # the pill is click-through now
        self._recorder.start(st["record_moves"], keys=st.get("rec_keys", True), clicks=st.get("rec_clicks", True))
        self._emit("recording", True)
        t0 = time.time()

        def tick():
            while self._recorder.recording:
                s = int(time.time() - t0)
                self._ov("rec", f"REC {s // 60}:{s % 60:02d}", f"{len(self._recorder.raw)} events", self._hk_label("record"))
                time.sleep(0.5)
        threading.Thread(target=tick, daemon=True).start()
        return True

    def stop_record(self):
        if not self._recorder.recording:
            return []
        steps = self._recorder.stop(merge_taps=self._settings.get("merge_taps", False))
        steps = only(steps, self._settings.get("record_only", "both"))
        steps = cap_waits(steps, int(self._settings.get("cap_waits", 0)))
        self._ov(None)
        if self._window:
            self._window.restore()
        self._emit("recorded", steps)
        return steps

    # ---------- play ----------
    def play_ui(self, m):
        return self.play(m, from_ui=True)

    def play_from(self, m, start):
        return self.play(m, start if m.get("graph") else int(start), from_ui=True)

    def test_node(self, m, nid):
        """Run one block of a graph macro now, with its wired values."""
        one = {**m, "_test": True, "start_delay": 0, "loops": 1,
               "graph": {"nodes": [{**n, "delay": 0, "enabled": True} if n["id"] == nid else n for n in m["graph"]["nodes"]],
                         "wires": [w for w in m["graph"]["wires"] if w["to"][1] != graph.FLOW_IN]}}
        return self.play(one, nid, from_ui=True)

    def to_graph(self, m):
        """Convert a list macro to nodes (from then on both views show the same graph)."""
        return self.save_macro({**m, "graph": graph.from_steps(m.get("steps", [])), "steps": []})

    def test_step(self, m, i):
        """Run one step right now (no wait before it), e.g. to check a click lands."""
        one = {**m, "_test": True, "start_delay": 0,
               "steps": [{**m["steps"][int(i)], "delay": 0, "enabled": True}], "loops": 1}
        return self.play(one, offset=int(i), from_ui=True)

    def play(self, m, start=0, offset=0, from_ui=False):
        """from_ui: the Play button was clicked, so this window has keyboard focus. Get out of
        the way first, or every recorded keystroke would type into the macro app itself."""
        if self._player.playing:
            return False   # checked first: a second Play used to start a fail-safe mouse hook that was never stopped
        self._playing_id = m.get("id")
        name = m.get("name", "")
        self._player.on_pause = lambda where: self._emit("paused", where)

        corner = {"l": None}
        if self._settings.get("corner_stop", True):
            corner["l"] = mouse.Listener(on_move=self._corner_check, win32_event_filter=lambda msg, d: not (d.flags & 0x01))
            corner["l"].start()

        silent = bool(m.get("silent"))
        hide = bool(from_ui and self._window and self._settings.get("minimize_on_play", True) and not silent)
        ov = (lambda *a, **k: None) if silent else self._ov
        delay_ms = 0 if m.get("_test") else int(m.get("start_delay", 0) or 0)

        def pre(ctx):
            ctx.vars.update(m.get("_vars") or {})   # from a web signal or a feed item
            if hide:
                self._hid_for_play = True
                self._window.minimize()   # focus goes back to the window you were using
                if not IN.sleep(0.2, ctx.stop):
                    return False
            left = delay_ms / 1000
            while left > 0:
                n = int(left + 0.999)
                ov("count", f"Starting in {n}", f"{name[:28]} · {self._hk_label('stop')} cancels")
                self._emit("countdown_play", n)
                chunk = left - (n - 1)
                if not IN.sleep(chunk, ctx.stop):
                    return False
                left -= chunk
            return True

        def done(err):
            if self._hid_for_play:
                self._hid_for_play = False
                try:
                    self._window.restore()
                except Exception:
                    pass
            if corner["l"]:
                corner["l"].stop()
            if not m.get("_test"):
                self._record_run(m.get("id"), err)
            ov(None)
            if err and isinstance(err.get("step"), int):
                err["step"] += offset
            self._emit("done", err)

        def step(i, n):
            if self._console and time.perf_counter() - self._vars_sent > 0.25:   # live variables, a few times a second
                self._vars_sent = time.perf_counter()
                self._emit("vars", self._vars_now())
            if isinstance(i, str):   # a node id (graph macro)
                self._emit("step", {"node": i, "loop": n})
                ov("play", name[:22], f"loop {n + 1}" if n else "running", self._hk_label("stop"))
                return
            i += offset
            self._emit("step", {"i": i, "loop": n})
            sub = f"step {i + 1}/{len(m['steps'])}" + (f" · loop {n + 1}" if n else "")
            ov("play", name[:22], sub, self._hk_label("stop"))

        ok = self._player.play(m.get("steps") or [], m.get("speed", 1.0), int(m.get("loops", 1)), graph=m.get("graph"),
                               on_step=step, on_done=done, hz=m.get("humanize"),
                               anchor=m.get("anchor", True), start=start, name=name,
                               guard=bool(m.get("focus_guard")) and not m.get("_test"),
                               pre=pre if (hide or delay_ms or m.get("_vars")) else None)
        if ok:
            self._emit("playing", {"id": m.get("id"), "name": name})
        return ok

    def stop(self):
        self._player.stop()
        if self._recorder.recording:
            self.stop_record()

    # ---------- console (debug) ----------
    def set_console(self, on):
        """The console only costs anything while it's open: variables and log lines are sent only then."""
        self._console = bool(on)
        return self._console

    def pause(self, on=True):
        self._player.pause(on)

    def step_once(self):
        self._player.step_once()

    def _vars_now(self):
        ctx = self._player.ctx
        if not ctx:
            return {}
        out = {}
        for k, v in list(ctx.vars.items())[:200]:
            if isinstance(v, (int, float, str, bool)) or v is None:
                out[k] = v if not isinstance(v, str) else v[:200]
            elif isinstance(v, (tuple, list)) and len(v) <= 4:
                out[k] = ", ".join(map(str, v))
        return out

    # ---------- pick a point on screen ----------
    def pick_point(self, keep_hidden=False):
        """Hide, wait for one click anywhere (it is caught, not passed on), return its position."""
        from core.picker import Picker
        picker = Picker()
        self._pick = {"picker": picker}
        try:
            if self._window:
                self._window.minimize()
                time.sleep(0.25)  # let the minimize animation finish so the click is on what's behind
            pos = picker.pick(60)
        finally:
            self._pick = None
        if not keep_hidden and self._window:
            self._window.restore()
        return pos

    def pick_pixel(self):
        """Pick a point and read its on-screen color (window stays hidden while reading)."""
        pos = self.pick_point(keep_hidden=True)
        color = None
        if pos:
            time.sleep(0.05)
            dc = ctypes.windll.user32.GetDC(0)
            c = ctypes.windll.gdi32.GetPixel(dc, pos[0], pos[1])
            ctypes.windll.user32.ReleaseDC(0, dc)
            color = "#%02x%02x%02x" % (c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF)
        self._window.restore()
        return pos and {"x": pos[0], "y": pos[1], "color": color}

    def pick_area(self):
        """Click two opposite corners; returns [x1, y1, x2, y2] (sorted) or None."""
        a = self.pick_point(keep_hidden=True)
        b = a and self.pick_point(keep_hidden=True)
        if self._window:
            self._window.restore()
        if not (a and b):
            return None
        return [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]

    def capture_image(self):
        """Click two opposite corners; that screen region is saved as a template image."""
        from PIL import ImageGrab
        a = self.pick_point(keep_hidden=True)
        b = a and self.pick_point(keep_hidden=True)
        name = None
        if a and b:
            x1, x2 = sorted((a[0], b[0]))
            y1, y2 = sorted((a[1], b[1]))
            if x2 - x1 >= 4 and y2 - y1 >= 4:
                time.sleep(0.05)
                img = ImageGrab.grab((x1, y1, x2, y2), all_screens=True)
                IMAGES.mkdir(parents=True, exist_ok=True)
                name = uuid.uuid4().hex[:10] + ".png"
                img.save(IMAGES / name)
        self._window.restore()
        return name and {"image": name, "thumb": self.image_thumb(name)}

    def image_thumb(self, name):
        path = IMAGES / (name or "")
        if not name or not path.exists():
            return None
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()

    def _pick_done(self, pos):
        if self._pick:
            self._pick["picker"].cancel()

    def window_at(self, x, y):
        from core.windows import window_at
        return window_at(x, y)

    def cursor(self):
        return list(IN.cursor())

    # ---------- DLC ----------
    def list_dlc(self):
        out = []
        for d in dlc.available():
            try:
                needs = dlc.missing_requirements(d["id"])
            except Exception:
                needs = []
            out.append({**d, "enabled": d["id"] in self._settings["dlc"], "loaded": dlc.is_loaded(d["id"]),
                        "needs": needs, "keys_set": keys.status([k["key"] for k in d.get("keys", [])])})
        return out

    def set_dlc(self, dlc_id, enabled):
        lst = [d for d in self._settings["dlc"] if d != dlc_id]
        if enabled:
            try:
                dlc.load(dlc_id)
            except BaseException as e:  # pip can raise SystemExit
                log.exception(f"enabling DLC {dlc_id} failed")
                return {"error": str(e) or repr(e), "need": getattr(e, "need", None),
                        "dlc": self.list_dlc(), "types": registry.describe()}
            lst.append(dlc_id)
        self.save_settings({"dlc": lst})
        self._tsvc.reload()
        return {"dlc": self.list_dlc(), "types": registry.describe(), "triggers": registry.describe_triggers()}

    def set_key(self, name, value):
        """Save an API key on this PC (never in a macro). The UI never reads values back."""
        keys.put(name, value)
        return self.list_dlc()

    def code_trusted(self, code):
        return trust.trusted(code)

    def trust_code(self, code):
        """Only the app's own UI calls this: when you type code, or read it and click Trust."""
        trust.trust(code)
        return True

    def install_engine(self, name):
        """Install an outside engine a DLC needs (Windows asks for permission). Returns {ok} or {error}."""
        if name != "tesseract":
            return {"error": f"Unknown engine {name}"}
        from core.installers import install_tesseract
        try:
            spec = __import__("importlib.util").util.spec_from_file_location("_ocr_probe", dlc.ROOT / "ocr" / "__init__.py")
            mod = __import__("importlib.util").util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            path = install_tesseract(mod.find_tesseract)
            log.info(f"tesseract ready at {path}")
            return {"ok": True}
        except Exception as e:
            log.exception("tesseract install failed")
            return {"error": str(e)}

    def app_info(self):
        from core.version import VERSION
        return {"version": VERSION}

    # ---------- window ----------
    def win_minimize(self):
        self._window.minimize()

    def win_fullscreen(self):
        """Borderless fullscreen, like a game's borderless-windowed mode."""
        self._window.toggle_fullscreen()
        self._full = not getattr(self, "_full", False)
        return self._full

    # ---------- memory ----------
    def _lean(self, low):
        """While minimized, ask WebView2 to drop caches and trim our own working set."""
        if self._pick:
            return  # a quick pick, not worth trimming (and paging back in makes it laggy)
        try:
            from System import Action
            from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as Lvl
            form = self._window.native
            wv = form.browser.webview

            def apply():
                wv.CoreWebView2.MemoryUsageTargetLevel = Lvl.Low if low else Lvl.Normal
            form.Invoke(Action(apply))
        except Exception as e:
            log.info(f"memory target not applied: {e!r}")
        if low:
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.SetProcessWorkingSetSize.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t]
            k32.SetProcessWorkingSetSize(k32.GetCurrentProcess(), ctypes.c_size_t(-1).value, ctypes.c_size_t(-1).value)

    def _record_run(self, mid, err):
        """Bump run stats on the saved macro (not on test/one-off runs)."""
        path = MACROS / f"{mid}.json"
        m = _read(path, None) if mid else None
        if not m:
            return
        st = m.setdefault("stats", {})
        st["runs"] = st.get("runs", 0) + 1
        st["last"] = time.time()
        if err:
            st["fails"] = st.get("fails", 0) + 1
        _write(path, m)
        self._emit("stats", {"id": mid, "stats": st})

    def _corner_check(self, px, py):
        """Fail-safe: a real (not macro-made) move into the top-left corner stops playback."""
        if px <= 2 and py <= 2 and self._player.playing and not moved_by_us(px, py):
            self._player.stop()
            self._emit("failsafe", None)
            return True
        return False

    def _save_geometry(self):
        try:
            w = self._window
            if not ctypes.windll.user32.IsIconic(ctypes.windll.user32.GetForegroundWindow()) and w.width > 300:
                self._settings["win"] = [w.x, w.y, w.width, w.height]
                _write(SETTINGS, self._settings)
        except Exception:
            pass

    def win_close(self, mode="quit"):
        """mode "background": the window goes away and a small window-less copy keeps the hotkeys
        and triggers working (no WebView, a few MB). Opening the app again brings the window back."""
        self._save_geometry()
        if mode == "background":
            if not start_background(os.getpid()):
                mode = "quit"
        self._player.stop()
        self._window.destroy()
        return mode

    def installed_apps(self):
        from core.windows import installed_apps
        return installed_apps()

    def app_icon(self, target):
        from core.windows import app_icon
        try:
            return app_icon(target)
        except Exception:
            return ""

    def pick_program(self):
        """Browse for a program: starts in Program Files, shows only things Windows can run."""
        import webview
        start = os.environ.get("ProgramFiles", "C:\\Program Files")
        res = self._window.create_file_dialog(webview.OPEN_DIALOG, directory=start, file_types=(
            "Programs (*.exe;*.lnk;*.url;*.bat;*.cmd;*.appref-ms)", "All files (*.*)"))
        return (res if isinstance(res, str) else res[0]) if res else None

    def recent_window(self):
        from core.windows import recent_window
        try:
            return recent_window()
        except Exception:
            return ""

    def win_resize(self, edge):
        """Resize from an edge/corner while the left button is held (the window is frameless).
        Follows the cursor from here: WebView2 holds the mouse capture, so SC_SIZE never starts."""
        u32 = ctypes.WinDLL("user32")   # private handle: restypes here must not leak into pywebview
        u32.FindWindowW.restype = ctypes.c_void_p
        hwnd = u32.FindWindowW(None, TITLE)
        if not hwnd or not edge or edge.strip("nsew"):
            return
        hwnd = ctypes.c_void_p(hwnd)
        u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))   # real pixels for cursor and window alike
        r, p = wintypes.RECT(), wintypes.POINT()
        u32.GetWindowRect(hwnd, ctypes.byref(r)); u32.GetCursorPos(ctypes.byref(p))
        l, t, rt, b, sx, sy = r.left, r.top, r.right, r.bottom, p.x, p.y
        k = u32.GetDpiForWindow(hwnd) / 96 or 1
        mw, mh = int(760 * k), int(480 * k)   # same as min_size
        while u32.GetAsyncKeyState(0x01) & 0x8000:   # VK_LBUTTON held
            u32.GetCursorPos(ctypes.byref(p)); dx, dy = p.x - sx, p.y - sy
            x0, y0, x1, y1 = l, t, rt, b
            if "w" in edge: x0 = min(l + dx, rt - mw)
            if "e" in edge: x1 = max(rt + dx, l + mw)
            if "n" in edge: y0 = min(t + dy, b - mh)
            if "s" in edge: y1 = max(b + dy, t + mh)
            u32.SetWindowPos(hwnd, None, x0, y0, x1 - x0, y1 - y0, 0x0014)   # SWP_NOZORDER | SWP_NOACTIVATE
            time.sleep(1 / 60)

    def win_pin(self, on):
        """Keep on top. Done with Win32 directly: pywebview's on_top setter touches the
        WinForms form from this (non-UI) thread, which can take the app down."""
        u32 = ctypes.WinDLL("user32")
        u32.FindWindowW.restype = ctypes.c_void_p
        u32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
        hwnd = u32.FindWindowW(None, TITLE)
        if hwnd:
            u32.SetWindowPos(hwnd, ctypes.c_void_p(-1 if on else -2), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # NOSIZE|NOMOVE|NOACTIVATE
        return bool(on)


# Measured with tools/memory.ps1: 231 MB -> 151 MB private. A simple 2D UI doesn't need the GPU.
LEAN_ARGS = os.environ.get("WMA_ARGS", " ".join([
    "--disable-gpu", "--disable-software-rasterizer", "--in-process-gpu",
    "--disable-site-isolation-trials",
    "--renderer-process-limit=1",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    "--disable-features=msSmartScreenProtection,Translate,OptimizationHints,MediaRouter,"
    "SpareRendererForSitePerProcess,msEdgeEnhanceTextContrast,AutofillServerCommunication",
    "--js-flags=--max-old-space-size=48",
]))


XBUTTONS = {1: "mouse4", 2: "mouse5"}


def theme_of(st):
    """(base "dark"/"light", accent, background or None) for the window and the status pill."""
    base = st.get("theme_base") or ("light" if st.get("theme") in ("light", "jade") else "dark")
    if st.get("theme") in ("dark", "redline") and not st.get("accent_hex"):   # the default: Black & red
        return "dark", "#E5242B", "#0A0A0B"
    return base, st.get("accent_hex"), st.get("theme_bg")
BG_MUTEX, BG_QUIT = "Local\\WheretagoMacroBg", "Local\\WheretagoMacroBgQuit"


def start_background(ui_pid):
    """Launch the window-less copy. It waits for this window process to end before it takes the hotkeys."""
    import subprocess
    import sys
    from core.paths import FROZEN
    exe = [sys.executable] if FROZEN else [str(Path(sys.executable).with_name("pythonw.exe")), str(Path(__file__).resolve())]
    try:
        subprocess.Popen(exe + ["--background", str(ui_pid)], creationflags=0x08000000 | 0x00000200,   # no window, own group
                         close_fds=True)
        return True
    except OSError:
        log.exception("couldn't start the background copy")
        return False


def stop_background():
    """Opening the app ends the background copy first (two copies would fire every hotkey twice)."""
    k32 = ctypes.windll.kernel32
    ev = k32.OpenEventW(0x0002, False, BG_QUIT)   # EVENT_MODIFY_STATE
    if not ev:
        return
    k32.SetEvent(ev)
    k32.CloseHandle(ev)
    for _ in range(60):   # up to 3 s for it to let go of its mutex
        m = k32.OpenMutexW(0x00100000, False, BG_MUTEX)   # SYNCHRONIZE
        if not m:
            return
        k32.CloseHandle(m)
        time.sleep(0.05)


def run_background(ui_pid):
    """The background copy: hotkeys, per-macro hotkeys, mouse side buttons and triggers; no window."""
    k32 = ctypes.windll.kernel32
    if ui_pid:   # wait for the window process to close
        h = k32.OpenProcess(0x00100000, False, int(ui_pid))
        if h:
            k32.WaitForSingleObject(h, 10000)
            k32.CloseHandle(h)
    global _BG
    _BG = k32.CreateMutexW(None, True, BG_MUTEX)
    if k32.GetLastError() == 183:
        return
    quit_ev = k32.CreateEventW(None, True, False, BG_QUIT)
    log.info("running in the background")
    api = Api()
    api._settings["minimize_on_play"] = False
    while k32.WaitForSingleObject(quit_ev, 500) != 0:   # 0 = signalled
        pass
    api._player.stop()
    log.info("background copy closed")
    os._exit(0)


def cli_install(dlc_id):
    """WheretagoMacro.exe --install-dlc vision  → download a DLC's libraries without opening the UI."""
    import sys
    try:
        got = dlc.install_requirements(dlc_id)
        dlc.load(dlc_id)
        log.info(f"cli install {dlc_id}: ok {got}")
        return 0
    except BaseException as e:
        import traceback
        with open(DATA / "install-error.txt", "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        log.disabled = False
        log.exception(f"cli install {dlc_id} failed: {e!r}")
        return 1
    finally:
        sys.stdout and sys.stdout.flush()


OPEN_Q = DATA / "open_queue.txt"


def find_macro(name):
    """A saved macro by id, exact name, or the only name containing `name` (case ignored)."""
    ms = [m for m in (_read(p, None) for p in MACROS.glob("*.json")) if m]
    key = name.strip().lower()
    for m in ms:
        if m.get("id") == name or m.get("name", "").lower() == key:
            return m
    hits = [m for m in ms if key in m.get("name", "").lower()]
    return hits[0] if len(hits) == 1 else None


def cli_play(args):
    """WheretagoMacro.exe --play "Cookie Clicker bot" [--minutes 20] [--loops 3]
    Plays a saved macro with no window; the stop hotkey and the corner fail-safe still work.
    Exit code: 0 done, 1 the macro failed, 2 no such macro, 3 the app is already open."""
    import argparse
    p = argparse.ArgumentParser(prog="WheretagoMacro --play", add_help=False)
    p.add_argument("name")
    p.add_argument("--minutes", type=float, default=0)
    p.add_argument("--loops", type=int, default=None)
    a, _ = p.parse_known_args(args)
    k32 = ctypes.windll.kernel32
    m = k32.OpenMutexW(0x00100000, False, "Local\\WheretagoMacroApp")
    if m:   # the window copy owns the hotkeys: two copies would fire them twice
        k32.CloseHandle(m)
        log.warning("cli play: the app is open, close it first")
        return 3
    stop_background()
    macro = find_macro(a.name)
    if not macro:
        log.warning(f"cli play: no macro called {a.name!r}")
        return 2
    if a.loops is not None:
        macro["loops"] = max(0, a.loops)
    api = Api()
    api._tsvc.paused = True   # only this macro runs, not other macros' triggers
    result = {}
    api._emit = lambda kind, data=None: result.update(err=data) if kind == "done" else None
    log.info(f"cli play: {macro['name']} loops={macro.get('loops', 1)} minutes={a.minutes or 'no limit'}")
    if not api.play(macro):
        return 1
    end = time.perf_counter() + a.minutes * 60 if a.minutes else None
    while api._player.playing:
        if end and time.perf_counter() >= end:
            api.stop()
            end = None
        time.sleep(0.1)
    if api._player.thread:
        api._player.thread.join(5)
    err = result.get("err")
    log.info(f"cli play: finished{' with error: ' + err['msg'] if err else ''}")
    return 1 if err else 0


def set_icon(title):
    """Golden logo in the title bar / taskbar / Alt+Tab, also when running from source (pythonw)."""
    from core.paths import BUNDLE
    ico = BUNDLE / "assets" / "icon.ico"
    u32 = ctypes.WinDLL("user32")  # private handle: argtypes here must not leak into pywebview
    u32.FindWindowW.restype = ctypes.c_void_p
    u32.LoadImageW.restype = ctypes.c_void_p
    u32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    u32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
    hwnd = u32.FindWindowW(None, title)
    if not hwnd or not ico.exists():
        return
    for which, size in ((1, 48), (0, 16)):   # ICON_BIG, ICON_SMALL
        h = u32.LoadImageW(None, str(ico), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if h:
            u32.SendMessageW(hwnd, 0x80, which, h)  # WM_SETICON


def main():
    import sys
    try:  # own taskbar identity, so Windows doesn't group us under python.exe's icon
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Wheretago.Macros")
    except Exception:
        pass
    if len(sys.argv) > 2 and sys.argv[1] == "--install-dlc":
        raise SystemExit(cli_install(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--play":
        raise SystemExit(cli_play(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--background":
        return run_background(sys.argv[2] if len(sys.argv) > 2 else None)
    opened = [a for a in sys.argv[1:] if a.lower().endswith(".wmacro")]
    if opened:   # double-clicked in Explorer: the open window (or the one starting now) imports them
        DATA.mkdir(parents=True, exist_ok=True)
        with open(OPEN_Q, "a", encoding="utf-8") as f:
            f.write("".join(p + "\n" for p in opened))
    stop_background()
    if not single_instance():
        return
    import webview
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", LEAN_ARGS)
    api = Api()
    geo = api._settings.get("win") or [None, None, 1200, 740]
    vx, vy = ctypes.windll.user32.GetSystemMetrics(76), ctypes.windll.user32.GetSystemMetrics(77)
    vw, vh = ctypes.windll.user32.GetSystemMetrics(78), ctypes.windll.user32.GetSystemMetrics(79)
    if geo[0] is not None and not (vx <= geo[0] < vx + vw - 100 and vy <= geo[1] < vy + vh - 100):
        geo = [None, None, geo[2], geo[3]]  # saved spot is off-screen now (monitor unplugged)
    base, _, tbg = theme_of(api._settings)
    bg = tbg or ("#FFFFFF" if base == "light" else "#0B0A12")
    api._window = webview.create_window(
        TITLE, str(UI / "index.html"), js_api=api,
        x=geo[0], y=geo[1], width=max(760, geo[2]), height=max(480, geo[3]),
        min_size=(760, 480), frameless=True, easy_drag=False, background_color=bg)
    from core.overlay import Overlay
    api._overlay = Overlay()
    api._overlay.theme(*theme_of(api._settings))
    api._window.events.closing += api._save_geometry
    api._window.events.shown += lambda: set_icon(TITLE)
    api._window.events.minimized += lambda: threading.Thread(target=api._lean, args=(True,), daemon=True).start()
    api._window.events.restored += lambda: threading.Thread(target=api._lean, args=(False,), daemon=True).start()
    demo = os.environ.get("WMA_EVAL")  # dev: script a UI state for screenshots
    if demo:
        def run_demo():
            time.sleep(2.5)
            api._window.evaluate_js(demo)
        api._window.events.loaded += lambda: threading.Thread(target=run_demo, daemon=True).start()
    webview.start(debug=False)


if __name__ == "__main__":
    main()
