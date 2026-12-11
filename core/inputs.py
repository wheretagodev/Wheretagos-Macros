"""Low-level input shared by the core actions, the recorder and DLCs.

Every step talks to ONE small interface (move_to / button / scroll / key / type_char) and a
swappable backend does the actual work:

  sendinput  (default) Win32 SendInput with hardware *scan codes*: the lowest level a normal
             program can reach. Games that read raw input / DirectInput (Roblox, most shooters)
             see these like a real keyboard.
  legacy     keybd_event / mouse_event: exactly what pywin32's win32api exposes.
  pynput     pynput's controllers (virtual-key codes).
  pyautogui  pyautogui (downloaded the first time it's chosen).

Anything below this needs a kernel driver; see docs in README.
"""
import ctypes
import math
import random
import threading
import time
from ctypes import wintypes

from pynput import keyboard, mouse

# Physical-pixel coordinates on high-DPI screens (must run before any window exists).
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# Private DLL handles: setting argtypes on the shared ctypes.windll ones would break pywebview's own calls.
u32 = ctypes.WinDLL("user32")
u32.VkKeyScanW.restype = ctypes.c_short
u32.MapVirtualKeyW.restype = wintypes.UINT
ULONG_PTR = ctypes.c_size_t
TAG = 0x574D4100  # dwExtraInfo on our own events ("WMA"), so our hooks can tell them apart


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.LONG),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    u32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, KEYEVENTF_SCANCODE = 0x1, 0x2, 0x4, 0x8
EXTENDED_VK = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D,
               0x6F, 0x90, 0xA3, 0xA5}
MOVE, LDOWN, LUP, RDOWN, RUP, MDOWN, MUP = 0x1, 0x2, 0x4, 0x8, 0x10, 0x20, 0x40
WHEEL, HWHEEL, VIRTUALDESK, ABSOLUTE = 0x800, 0x1000, 0x4000, 0x8000
BTN_FLAGS = {"left": (LDOWN, LUP), "right": (RDOWN, RUP), "middle": (MDOWN, MUP)}

LAST_SET = (None, None, 0.0)   # where *we* last put the cursor (x, y, time)


def moved_by_us(x, y, window=0.3):
    lx, ly, t = LAST_SET
    return lx is not None and abs(lx - x) <= 3 and abs(ly - y) <= 3 and time.perf_counter() - t < window


def _mark(x, y):
    global LAST_SET
    LAST_SET = (int(x), int(y), time.perf_counter())


# ---------- keys <-> strings ----------
def key_to_str(key) -> str:
    if isinstance(key, keyboard.Key):
        return key.name
    vk = getattr(key, "vk", None)
    if vk is not None:
        if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
            return chr(vk).lower()
        return f"vk:{vk}"
    return key.char or "?"


def str_to_key(s: str):
    if s in keyboard.Key.__members__:
        return keyboard.Key[s]
    if s.startswith("vk:"):
        return keyboard.KeyCode.from_vk(int(s[3:]))
    if len(s) == 1 and s.isalnum():
        return keyboard.KeyCode.from_vk(ord(s.upper()))
    return keyboard.KeyCode.from_char(s)


def vk_of(name: str) -> int:
    if name.startswith("vk:"):
        return int(name[3:])
    if len(name) == 1:
        if name.isalnum():
            return ord(name.upper())
        r = u32.VkKeyScanW(ord(name))
        if r != -1:
            return r & 0xFF
        raise ValueError(f"No key for '{name}' on this keyboard layout")
    if name in keyboard.Key.__members__:
        return keyboard.Key[name].value.vk
    raise ValueError(f"Unknown key '{name}'")


def scan_of(vk: int):
    """(scan code, extended?) for a virtual key, using the current keyboard layout."""
    sc = u32.MapVirtualKeyW(vk, 4)  # MAPVK_VK_TO_VSC_EX: 0xE0xx for extended keys
    ext = (sc >> 8) in (0xE0, 0xE1) or vk in EXTENDED_VK
    return sc & 0xFF, ext


def cursor():
    p = wintypes.POINT()
    u32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def _vdesk():
    gm = u32.GetSystemMetrics
    return gm(76), gm(77), max(gm(78), 1), max(gm(79), 1)


# ---------- backends ----------
class SendInputBackend:
    id, label = "sendinput", "SendInput · scan codes (games)"

    def move_to(self, x, y):
        vx, vy, vw, vh = _vdesk()
        # Windows maps 0..65535 to pixels with floor(n * size / 65536); ceil here lands exactly on the pixel.
        nx = min(65535, max(0, ((int(x) - vx) * 65536 + vw - 1) // vw))
        ny = min(65535, max(0, ((int(y) - vy) * 65536 + vh - 1) // vh))
        _mark(x, y)
        _send(INPUT(type=0, u=_U(mi=MOUSEINPUT(nx, ny, 0, MOVE | ABSOLUTE | VIRTUALDESK, 0, TAG))))
        if cursor() != (int(x), int(y)):  # odd multi-monitor layouts: fall back to exact placement
            u32.SetCursorPos(int(x), int(y))

    def move_by(self, dx, dy):
        # relative move: what games read as raw mouse motion (camera turns), even when the cursor is locked
        _send(INPUT(type=0, u=_U(mi=MOUSEINPUT(int(dx), int(dy), 0, MOVE, 0, TAG))))

    def button(self, b, down):
        _send(INPUT(type=0, u=_U(mi=MOUSEINPUT(0, 0, 0, BTN_FLAGS[b][0 if down else 1], 0, TAG))))

    def scroll(self, dx, dy):
        if dy:
            _send(INPUT(type=0, u=_U(mi=MOUSEINPUT(0, 0, int(dy * 120), WHEEL, 0, TAG))))
        if dx:
            _send(INPUT(type=0, u=_U(mi=MOUSEINPUT(0, 0, int(dx * 120), HWHEEL, 0, TAG))))

    def key(self, name, down):
        vk = vk_of(name)
        sc, ext = scan_of(vk)
        up = 0 if down else KEYEVENTF_KEYUP
        if sc:
            flags = KEYEVENTF_SCANCODE | up | (KEYEVENTF_EXTENDEDKEY if ext else 0)
            _send(INPUT(type=1, u=_U(ki=KEYBDINPUT(vk, sc, flags, 0, TAG))))
        else:  # media keys etc. have no scan code
            _send(INPUT(type=1, u=_U(ki=KEYBDINPUT(vk, 0, up, 0, TAG))))

    def type_char(self, ch):
        units = ch.encode("utf-16-le")
        for i in range(0, len(units), 2):
            code = int.from_bytes(units[i:i + 2], "little")
            _send(INPUT(type=1, u=_U(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, TAG))),
                  INPUT(type=1, u=_U(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, TAG))))


class LegacyBackend(SendInputBackend):
    id, label = "legacy", "keybd_event / mouse_event (win32api)"

    def move_to(self, x, y):
        _mark(x, y)
        u32.SetCursorPos(int(x), int(y))

    def move_by(self, dx, dy):
        u32.mouse_event(MOVE, int(dx), int(dy), 0, TAG)

    def button(self, b, down):
        u32.mouse_event(BTN_FLAGS[b][0 if down else 1], 0, 0, 0, TAG)

    def scroll(self, dx, dy):
        if dy:
            u32.mouse_event(WHEEL, 0, 0, int(dy * 120), TAG)
        if dx:
            u32.mouse_event(HWHEEL, 0, 0, int(dx * 120), TAG)

    def key(self, name, down):
        vk = vk_of(name)
        sc, ext = scan_of(vk)
        u32.keybd_event(vk, sc, (0 if down else KEYEVENTF_KEYUP) | (KEYEVENTF_EXTENDEDKEY if ext else 0), TAG)


class PynputBackend:
    id, label = "pynput", "pynput (virtual keys)"
    BTN = {"left": mouse.Button.left, "right": mouse.Button.right, "middle": mouse.Button.middle}

    def __init__(self):
        self.M, self.K = mouse.Controller(), keyboard.Controller()

    def move_to(self, x, y):
        _mark(x, y)
        self.M.position = (int(x), int(y))

    move_by = SendInputBackend.move_by  # pynput's move() just repositions the pointer

    def button(self, b, down):
        (self.M.press if down else self.M.release)(self.BTN[b])

    def scroll(self, dx, dy):
        self.M.scroll(dx, dy)

    def key(self, name, down):
        (self.K.press if down else self.K.release)(str_to_key(name))

    def type_char(self, ch):
        self.K.type(ch)


class PyautoguiBackend:
    id, label = "pyautogui", "pyautogui (downloads ~1 MB)"
    NAMES = {"ctrl_l": "ctrlleft", "ctrl_r": "ctrlright", "ctrl": "ctrl", "shift": "shiftleft", "shift_l": "shiftleft",
             "shift_r": "shiftright", "alt_l": "altleft", "alt": "alt", "alt_r": "altright", "alt_gr": "altright",
             "cmd": "winleft", "cmd_l": "winleft", "cmd_r": "winright", "caps_lock": "capslock", "page_up": "pageup",
             "page_down": "pagedown", "print_screen": "printscreen", "scroll_lock": "scrolllock",
             "num_lock": "numlock", "menu": "apps"}

    def __init__(self):
        from . import dlc
        dlc.ensure({"pyautogui": "pyautogui"})
        import pyautogui
        pyautogui.PAUSE = 0
        pyautogui.FAILSAFE = False  # we have our own corner fail-safe
        self.p = pyautogui
        self._fallback = SendInputBackend()

    def move_to(self, x, y):
        _mark(x, y)
        self.p.moveTo(int(x), int(y), _pause=False)

    move_by = SendInputBackend.move_by  # pyautogui's moveRel() just repositions the pointer

    def button(self, b, down):
        (self.p.mouseDown if down else self.p.mouseUp)(button=b, _pause=False)

    def scroll(self, dx, dy):
        if dy:
            self.p.scroll(int(dy * 120), _pause=False)
        if dx:
            self.p.hscroll(int(dx * 120), _pause=False)

    def key(self, name, down):
        k = self.NAMES.get(name, name)
        if name.startswith("vk:") or k not in self.p.KEYBOARD_KEYS:
            return self._fallback.key(name, down)  # pyautogui has no name for it
        (self.p.keyDown if down else self.p.keyUp)(k, _pause=False)

    def type_char(self, ch):
        self.p.write(ch, _pause=False) if len(ch) == 1 and ch.isascii() else self._fallback.type_char(ch)


BACKENDS = {b.id: b for b in (SendInputBackend, LegacyBackend, PynputBackend, PyautoguiBackend)}
_backend = SendInputBackend()


def set_backend(name):
    """Swap how input is sent. Raises if the backend can't start (e.g. download failed)."""
    global _backend
    cls = BACKENDS.get(name, SendInputBackend)
    if type(_backend) is not cls:
        _backend = cls()
    return _backend.id


def backend():
    return _backend


# ---------- the interface every step uses ----------
def move_to(x, y):
    _backend.move_to(x, y)


def move_by(dx, dy):
    _backend.move_by(dx, dy)


class _CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hCursor", wintypes.HANDLE), ("pt", wintypes.POINT)]


def cursor_locked():
    """A game holds the pointer (Roblox shift lock / first person): it is clipped to a tiny box,
    or hidden at the centre of the foreground window. Absolute moves then turn the camera.
    shortcut: heuristic, a game that keeps a visible, unclipped cursor at its centre isn't caught."""
    u32 = ctypes.windll.user32
    r = wintypes.RECT()
    if u32.GetClipCursor(ctypes.byref(r)) and r.right - r.left < 50 and r.bottom - r.top < 50:
        return True
    ci = _CURSORINFO(cbSize=ctypes.sizeof(_CURSORINFO))
    if not u32.GetCursorInfo(ctypes.byref(ci)) or ci.flags & 1:  # 1 = CURSOR_SHOWING
        return False
    hwnd = u32.GetForegroundWindow()
    c = wintypes.RECT()
    if not hwnd or not u32.GetClientRect(hwnd, ctypes.byref(c)):
        return False
    o = wintypes.POINT(0, 0)
    u32.ClientToScreen(hwnd, ctypes.byref(o))
    cx, cy = o.x + c.right // 2, o.y + c.bottom // 2
    return abs(ci.pt.x - cx) <= 3 and abs(ci.pt.y - cy) <= 3  # hide-while-typing leaves it anywhere


def button(b, down):
    _backend.button(b, down)


def click(b="left"):
    _backend.button(b, True)
    _backend.button(b, False)


def scroll(dx, dy):
    _backend.scroll(dx, dy)


def key(name, down):
    _backend.key(name, down)


def tap(name, hold=0.0, stop=None):
    _backend.key(name, True)
    try:
        if hold:
            sleep(hold, stop) if stop else time.sleep(hold)
    finally:
        _backend.key(name, False)


def type_char(ch):
    _backend.type_char(ch)


# ---------- timing ----------
def _credit(stop, seconds):
    slept = getattr(stop, "slept", None)
    if slept is not None:  # playback counts deliberate waits (holds, glides, waits) for its timeline, per thread
        me = threading.get_ident()
        slept[me] = slept.get(me, 0.0) + seconds


def sleep(seconds: float, stop) -> bool:
    """Interruptible precise sleep. Returns False if stopped."""
    _credit(stop, seconds)
    return sleep_until(time.perf_counter() + seconds, stop)


class Pacer:
    """A fixed schedule for loops (glides, turns, auto clickers): each wait(s) ends s after the
    previous tick was DUE, not after now, so the work done each tick never adds up.
    A tick more than LATE behind (the PC stalled) restarts the schedule instead of bursting."""
    LATE = 0.05

    def __init__(self, stop):
        self.stop, self.due = stop, time.perf_counter()
        self.start, self.ticks, self.late = self.due, 0, 0   # for the console's "real rate" line

    def wait(self, seconds) -> bool:
        _credit(self.stop, seconds)
        self.ticks += 1
        self.due += seconds
        now = time.perf_counter()
        if now > self.due + 0.001:   # this tick's work overran its slot
            self.late += 1
        if now - self.due > self.LATE:
            self.due = now
        return sleep_until(self.due, self.stop)

    def rate(self):
        """(ticks, seconds since the first tick, ticks per second, late ticks)."""
        secs = max(time.perf_counter() - self.start, 1e-9)
        return self.ticks, secs, self.ticks / secs, self.late


def sleep_until(end: float, stop) -> bool:
    """Wait until perf_counter() reaches `end`: OS sleep for the bulk, then spin the last ~1.5 ms
    (an OS sleep can overshoot by a millisecond or more). Returns False if stopped."""
    while True:
        if stop.is_set():
            return False
        left = end - time.perf_counter()
        if left <= 0:
            return True
        time.sleep(min(left - 0.0015, 0.01) if left > 0.002 else 0)


# ---------- mouse motion ----------
def turn(dx, dy, duration, stop, path=None):
    """Relative motion (game camera). path = equal-time [dx, dy] chunks summing to (dx, dy);
    without one (or after dx/dy were edited) the motion is spread evenly with easing."""
    pace = Pacer(stop)
    if path and [sum(p[0] for p in path), sum(p[1] for p in path)] == [dx, dy]:
        per = duration / len(path)
        for px, py in path:
            if px or py:
                move_by(px, py)
            if per and not pace.wait(per):
                return False
        return True
    steps = max(int(duration * 120), 1)
    done_x = done_y = 0
    for i in range(1, steps + 1):
        t = _ease(i / steps)
        nx, ny = round(dx * t), round(dy * t)
        if nx != done_x or ny != done_y:
            move_by(nx - done_x, ny - done_y)
            done_x, done_y = nx, ny
        if steps > 1 and not pace.wait(duration / steps):
            return False
    return True


def _ease(t):  # smooth in/out, reads as human motion
    return 0.5 - math.cos(math.pi * t) / 2


def glide(x, y, duration, stop, path=None, curve=False):
    """Move the cursor to (x, y) over `duration` seconds, optionally along a recorded path
    or (curve=True) along a randomized human-like arc."""
    pace = Pacer(stop)
    if curve and not path and duration > 0:
        sx, sy = cursor()
        dx, dy = x - sx, y - sy
        bend = random.uniform(-0.25, 0.25)
        cx, cy = sx + dx / 2 - dy * bend, sy + dy / 2 + dx * bend   # control point off the line
        steps = max(int(duration * 120), 2)
        for i in range(1, steps + 1):
            t = _ease(i / steps)
            px = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t * t * x
            py = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t * t * y
            move_to(round(px), round(py))
            if not pace.wait(duration / steps):
                return False
        return True
    if duration <= 0 and not path:
        move_to(x, y)
        return True
    if path and all(len(p) > 2 for p in path):   # recorded with timing: each point at its own moment
        _credit(stop, duration)   # the player's timeline counts this wait as on purpose
        start = time.perf_counter()
        for px, py, share in path:
            if not sleep_until(start + share * duration, stop):
                return False
            move_to(px, py)
        if not sleep_until(start + duration, stop):
            return False
        move_to(x, y)
        return True
    if path:   # older recordings: an even pace per point
        pts = [tuple(p[:2]) for p in path] + [(x, y)]
        per = duration / max(len(pts), 1)
        for px, py in pts:
            move_to(px, py)
            if not pace.wait(per):
                return False
        return True
    sx, sy = cursor()
    steps = max(int(duration * 120), 2)  # ~120 Hz
    for i in range(1, steps + 1):
        t = _ease(i / steps)
        move_to(round(sx + (x - sx) * t), round(sy + (y - sy) * t))
        if not pace.wait(duration / steps):
            return False
    return True
