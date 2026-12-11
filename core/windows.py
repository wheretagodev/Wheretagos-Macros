"""Window helpers: which window is under a point, and where that window is now."""
import ctypes
import os
from ctypes import wintypes

u32, k32 = ctypes.WinDLL("user32"), ctypes.windll.kernel32   # private user32: argtypes set here must not leak into pywebview
GA_ROOT = 2


class _PT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


u32.WindowFromPoint.argtypes = [_PT]
u32.WindowFromPoint.restype = wintypes.HWND
u32.GetAncestor.restype = wintypes.HWND


def _title(h):
    n = u32.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1)
    u32.GetWindowTextW(h, b, n + 1)
    return b.value


def _exe(h):
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    hp = k32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not hp:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        size = wintypes.DWORD(520)
        if k32.QueryFullProcessImageNameW(hp, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        k32.CloseHandle(hp)


def _rect(h):
    r = wintypes.RECT()
    u32.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


PROGRAM_TYPES = (".exe", ".lnk", ".url", ".bat", ".cmd", ".appref-ms")
SHORTCUT_DIRS = (r"%ProgramData%\Microsoft\Windows\Start Menu\Programs", r"%AppData%\Microsoft\Windows\Start Menu\Programs",
                 r"%UserProfile%\Desktop", r"%UserProfile%\OneDrive\Desktop", r"%Public%\Desktop",
                 r"%AppData%\Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar")
_apps_cache = None


def installed_apps():
    """Every app in the Start menu (desktop and Store apps): [{"name", "target"}]. `target` is what
    os.startfile opens: a shortcut path, or "shell:AppsFolder" + the app id for Store apps. Cached after the first call."""
    global _apps_cache
    if _apps_cache is not None:
        return _apps_cache
    import json
    import subprocess
    apps = {}
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
                             capture_output=True, text=True, timeout=20, creationflags=0x08000000).stdout
        for a in json.loads(out or "[]"):
            apps.setdefault(a["Name"].lower(), {"name": a["Name"], "target": "shell:AppsFolder\\" + a["AppID"]})
    except Exception:
        pass
    # shortcuts too (and the only source if PowerShell isn't allowed): Start menu, desktops, taskbar pins
    from pathlib import Path
    for root in SHORTCUT_DIRS:
        root = Path(os.path.expandvars(root))
        if not root.is_dir():
            continue
        for f in (root.rglob("*") if "Start Menu" in str(root) else root.glob("*")):
            if f.suffix.lower() in PROGRAM_TYPES and not any(w in f.stem.lower() for w in ("uninstall", "readme", "help", "website", "license")):
                apps.setdefault(f.stem.lower(), {"name": f.stem, "target": str(f)})
    _apps_cache = sorted((a for a in apps.values() if not any(w in a["name"].lower() for w in ("uninstall", "readme"))),
                         key=lambda a: a["name"].lower())
    return _apps_cache


class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


class _BIH(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("w", wintypes.LONG), ("h", wintypes.LONG), ("planes", wintypes.WORD),
                ("bits", wintypes.WORD), ("comp", wintypes.DWORD), ("img", wintypes.DWORD), ("xp", wintypes.LONG),
                ("yp", wintypes.LONG), ("used", wintypes.DWORD), ("imp", wintypes.DWORD)]


def app_icon(target, size=32):
    """A program's icon as a small PNG data URL, or "" if Windows has none. Cached as a file in data/iconcache
    (1-3 KB each), so nothing stays in memory and the list opens fast the next time."""
    import base64
    import hashlib
    import io
    import shutil
    import uuid
    from .paths import DATA
    cache = DATA / "iconcache" / (hashlib.md5(f"{target}|{size}".encode()).hexdigest() + ".png")
    url = lambda b: "data:image/png;base64," + base64.b64encode(b).decode() if b else ""
    if cache.exists():
        return url(cache.read_bytes())
    path = os.path.expandvars(target)
    if not path.lower().startswith("shell:") and not os.path.exists(path):
        path = shutil.which(path) or path
    ole32, shell32, gdi32 = ctypes.windll.ole32, ctypes.WinDLL("shell32"), ctypes.windll.gdi32   # argtypes go on a private shell32
    ole32.CoInitialize(None)
    iid = _GUID.from_buffer_copy(uuid.UUID("bcc18b79-ba16-442f-80c4-8a59c30c463b").bytes_le)   # IShellItemImageFactory
    ptr, hbmp, data = ctypes.c_void_p(), wintypes.HBITMAP(), b""
    shell32.SHCreateItemFromParsingName.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    try:
        if shell32.SHCreateItemFromParsingName(path, None, ctypes.byref(iid), ctypes.byref(ptr)) == 0 and ptr.value:
            vt = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            get = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.SIZE, ctypes.c_int, ctypes.POINTER(wintypes.HBITMAP))(vt[3])
            ok = get(ptr, wintypes.SIZE(size, size), 0x4, ctypes.byref(hbmp)) == 0   # SIIGBF_ICONONLY
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt[2])(ptr)        # Release
            if ok and hbmp:
                from PIL import Image
                bih = _BIH(ctypes.sizeof(_BIH), size, -size, 1, 32, 0, 0, 0, 0, 0, 0)
                buf = ctypes.create_string_buffer(size * size * 4)
                dc = u32.GetDC(None)
                got = gdi32.GetDIBits(dc, hbmp, 0, size, buf, ctypes.byref(bih), 0)
                u32.ReleaseDC(None, dc)
                if got:
                    img = Image.frombuffer("RGBA", (size, size), buf.raw, "raw", "BGRA", 0, 1)
                    out = io.BytesIO(); img.save(out, "PNG"); data = out.getvalue()
    finally:
        if hbmp:
            gdi32.DeleteObject(hbmp)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(data)   # an empty file means "no icon", so it isn't asked for again
    return url(data)


def recent_window():
    """Title of the window you were using last (the topmost visible one that isn't this app)."""
    me = os.getpid()
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        if u32.IsWindowVisible(h) and not u32.IsIconic(h):
            t, pid = _title(h), wintypes.DWORD()
            u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if t and pid.value != me and t not in ("Program Manager", "Windows Input Experience"):
                found.append(t)
                return False
        return True
    u32.EnumWindows(cb, 0)
    return found[0] if found else ""


def window_at(x, y):
    """Info about the top-level window under a screen point: {title, exe, wx, wy} or None."""
    h = u32.WindowFromPoint(_PT(int(x), int(y)))
    if not h:
        return None
    h = u32.GetAncestor(h, GA_ROOT) or h
    title = _title(h)
    if not title or _exe(h) in ("explorer.exe",) and title in ("Program Manager", ""):
        return None
    left, top, right, bottom = _rect(h)
    return {"title": title, "exe": _exe(h), "wx": left, "wy": top, "ww": right - left, "wh": bottom - top}


def locate(win):
    """Current (left, top, width, height) of the window a step was recorded in, or None if it's gone.
    Matches by exe + exact title first, then exe + similar title, then exact title anywhere."""
    if not win:
        return None
    best = None
    want_t, want_e = win.get("title", ""), win.get("exe", "")

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        nonlocal best
        if not u32.IsWindowVisible(h) or u32.IsIconic(h):
            return True
        t = _title(h)
        if not t:
            return True
        e = _exe(h) if want_e else ""
        score = 0
        if e == want_e and t == want_t:
            score = 3
        elif e == want_e and want_e and (want_t.split(" - ")[-1] == t.split(" - ")[-1]):
            score = 2
        elif t == want_t:
            score = 1
        if score and (not best or score > best[0]):
            best = (score, h)
        return score < 3

    u32.EnumWindows(cb, 0)
    if not best:
        return None
    left, top, right, bottom = _rect(best[1])
    return left, top, right - left, bottom - top
