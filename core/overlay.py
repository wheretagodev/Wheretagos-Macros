"""The floating REC / PLAY / countdown pill, drawn with plain Win32 GDI on its own thread.

A second WebView2 window for this cost ~10 MB and a renderer; this costs almost nothing.
The window is click-through (WS_EX_TRANSPARENT) and never takes focus, so recordings and
playback go straight through it.
"""
import ctypes
import threading
from ctypes import wintypes as W

# Private DLL handles: setting argtypes on the shared ctypes.windll ones would break pywebview's own calls.
u32, gdi, k32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
H = ctypes.c_void_p
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", H), ("hIcon", H), ("hCursor", H), ("hbrBackground", H),
                ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", H), ("fErase", W.BOOL), ("rcPaint", W.RECT), ("fRestore", W.BOOL),
                ("fIncUpdate", W.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


I = ctypes.c_int
for fn, res, args in [
    (u32.DefWindowProcW, LRESULT, [W.HWND, W.UINT, W.WPARAM, W.LPARAM]),
    (u32.CreateWindowExW, W.HWND, [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, I, I, I, I, W.HWND, H, H, H]),
    (u32.RegisterClassW, W.ATOM, [ctypes.POINTER(WNDCLASSW)]),
    (u32.BeginPaint, H, [W.HWND, ctypes.POINTER(PAINTSTRUCT)]),
    (u32.EndPaint, W.BOOL, [W.HWND, ctypes.POINTER(PAINTSTRUCT)]),
    (u32.FillRect, I, [H, ctypes.POINTER(W.RECT), H]),
    (u32.DrawTextW, I, [H, W.LPCWSTR, I, ctypes.POINTER(W.RECT), W.UINT]),
    (u32.SetWindowRgn, I, [W.HWND, H, W.BOOL]),
    (u32.SetWindowPos, W.BOOL, [W.HWND, W.HWND, I, I, I, I, W.UINT]),
    (u32.PostMessageW, W.BOOL, [W.HWND, W.UINT, W.WPARAM, W.LPARAM]),
    (u32.SetLayeredWindowAttributes, W.BOOL, [W.HWND, W.DWORD, ctypes.c_ubyte, W.DWORD]),
    (u32.InvalidateRect, W.BOOL, [W.HWND, H, W.BOOL]),
    (gdi.CreateSolidBrush, H, [W.DWORD]),
    (gdi.CreatePen, H, [I, I, W.DWORD]),
    (gdi.CreateFontW, H, [I, I, I, I, I, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR]),
    (gdi.SelectObject, H, [H, H]),
    (gdi.DeleteObject, W.BOOL, [H]),
    (gdi.CreateCompatibleDC, H, [H]),
    (gdi.CreateCompatibleBitmap, H, [H, I, I]),
    (gdi.DeleteDC, W.BOOL, [H]),
    (gdi.BitBlt, W.BOOL, [H, I, I, I, I, H, I, I, W.DWORD]),
    (gdi.RoundRect, W.BOOL, [H, I, I, I, I, I, I]),
    (gdi.Ellipse, W.BOOL, [H, I, I, I, I]),
    (gdi.Polygon, W.BOOL, [H, ctypes.POINTER(W.POINT), I]),
    (gdi.CreateRoundRectRgn, H, [I, I, I, I, I, I]),
    (gdi.SetBkMode, I, [H, I]),
    (gdi.SetTextColor, W.DWORD, [H, W.DWORD]),
    (k32.GetModuleHandleW, H, [W.LPCWSTR]),
    (u32.ShowWindow, W.BOOL, [W.HWND, I]),
    (u32.GetClientRect, W.BOOL, [W.HWND, ctypes.POINTER(W.RECT)]),
    (gdi.GetStockObject, H, [I]),
]:
    fn.restype, fn.argtypes = res, args

WM_PAINT, WM_ERASEBKGND, WM_APP = 0x000F, 0x0014, 0x8000
WS_POPUP = 0x80000000
WS_EX = 0x8 | 0x80 | 0x08000000 | 0x80000 | 0x20  # TOPMOST TOOLWINDOW NOACTIVATE LAYERED TRANSPARENT
DT = 0x20 | 0x4 | 0x8000 | 0x800  # SINGLELINE VCENTER END_ELLIPSIS NOPREFIX


def rgb(hexstr):
    h = hexstr.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return r | (g << 8) | (b << 16)


THEMES = {
    "dark": {"bg": "#0B0A12", "line": "#352D4B", "text": "#EEEAF8", "dim": "#A79EC2", "accent": "#8A5CFF"},
    "light": {"bg": "#FFFFFF", "line": "#D3DAD6", "text": "#14201B", "dim": "#56635D", "accent": "#0F6B4A"},
}
REC, WARN = "#FF4D5E", "#F5B748"


class Overlay:
    def __init__(self):
        self.hwnd = None
        self.state = None            # (mode, title, sub, key) or None when hidden
        self.colors = dict(THEMES["dark"])
        self.blink = False
        self._ready = threading.Event()
        self._proc = WNDPROC(self._wndproc)  # keep a reference: ctypes callbacks die with it
        threading.Thread(target=self._loop, daemon=True, name="overlay").start()
        self._ready.wait(3)

    # ---- public (any thread) ----
    def show(self, mode, title, sub="", key=""):
        self.state = (mode, title, sub, key)
        self.blink = not self.blink
        self._post(1)

    def hide(self):
        self.state = None
        self._post(1)

    def theme(self, name, accent=None, bg=None):
        self.colors = dict(THEMES.get(name, THEMES["dark"]))
        if accent:
            self.colors["accent"] = accent
        if bg:
            self.colors["bg"] = bg

    def rect(self):
        return self._geom("rec")

    # ---- window thread ----
    def _post(self, what):
        if self.hwnd:
            u32.PostMessageW(self.hwnd, WM_APP + what, 0, 0)

    def _scale(self):
        try:
            return u32.GetDpiForSystem() / 96
        except Exception:
            return 1.0

    def _geom(self, mode):
        s = self._scale()
        w, h = (int(340 * s), int(84 * s)) if mode == "count" else (int(300 * s), int(40 * s))
        sw = u32.GetSystemMetrics(0)
        x, y = (sw - w) // 2, int(14 * s)
        return x, y, w, h

    def _loop(self):
        hinst = k32.GetModuleHandleW(None)
        wc = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName="WMAOverlay")
        u32.RegisterClassW(ctypes.byref(wc))
        x, y, w, h = self._geom("rec")
        self.hwnd = u32.CreateWindowExW(WS_EX, "WMAOverlay", "WMA overlay", WS_POPUP, x, y, w, h, None, None, hinst, None)
        u32.SetLayeredWindowAttributes(self.hwnd, 0, 246, 2)  # LWA_ALPHA
        self._shape(w, h)
        self._ready.set()
        msg = W.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))

    def _shape(self, w, h):
        r = int(12 * self._scale())
        u32.SetWindowRgn(self.hwnd, gdi.CreateRoundRectRgn(0, 0, w + 1, h + 1, r, r), True)

    def _apply(self):
        if not self.state:
            u32.ShowWindow(self.hwnd, 0)
            return
        x, y, w, h = self._geom(self.state[0])
        u32.SetWindowPos(self.hwnd, H(-1), x, y, w, h, 0x10 | 0x40)  # HWND_TOPMOST, NOACTIVATE|SHOWWINDOW
        self._shape(w, h)
        u32.InvalidateRect(self.hwnd, None, False)

    def _wndproc(self, hwnd, msg, wp, lp):
        if msg == WM_APP + 1:
            self._apply()
            return 0
        if msg == WM_ERASEBKGND:
            return 1
        if msg == WM_PAINT:
            ps = PAINTSTRUCT()
            hdc = u32.BeginPaint(hwnd, ctypes.byref(ps))
            try:
                self._paint(hwnd, hdc)
            finally:
                u32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        return u32.DefWindowProcW(hwnd, msg, wp, lp)

    def _paint(self, hwnd, hdc):
        st = self.state
        if not st:
            return
        mode, title, sub, key = st
        c = self.colors
        rc = W.RECT()
        u32.GetClientRect(hwnd, ctypes.byref(rc))
        w, h, s = rc.right, rc.bottom, self._scale()
        mem = gdi.CreateCompatibleDC(hdc)
        bmp = gdi.CreateCompatibleBitmap(hdc, w, h)
        old_bmp = gdi.SelectObject(mem, bmp)
        objs = []

        def obj(o):
            objs.append(o)
            return o
        try:
            u32.FillRect(mem, ctypes.byref(rc), obj(gdi.CreateSolidBrush(rgb(c["line"]))))
            gdi.SelectObject(mem, obj(gdi.CreateSolidBrush(rgb(c["bg"]))))
            gdi.SelectObject(mem, obj(gdi.CreatePen(0, max(1, int(s)), rgb(c["line"]))))
            r = int(12 * s)
            gdi.RoundRect(mem, 0, 0, w, h, r, r)
            gdi.SetBkMode(mem, 1)
            pad = int(16 * s)
            if mode == "count":
                big = obj(gdi.CreateFontW(-int(30 * s), 0, 0, 0, 700, 0, 0, 0, 0, 0, 0, 5, 0, "Segoe UI"))
                small = obj(gdi.CreateFontW(-int(13 * s), 0, 0, 0, 500, 0, 0, 0, 0, 0, 0, 5, 0, "Segoe UI"))
                gdi.SelectObject(mem, big)
                gdi.SetTextColor(mem, rgb(c["text"]))
                t = W.RECT(0, int(10 * s), w, int(52 * s))
                u32.DrawTextW(mem, title, -1, ctypes.byref(t), 0x1 | 0x20 | 0x4 | 0x800)  # CENTER
                gdi.SelectObject(mem, small)
                gdi.SetTextColor(mem, rgb(c["dim"]))
                t = W.RECT(0, int(50 * s), w, int(74 * s))
                u32.DrawTextW(mem, sub, -1, ctypes.byref(t), 0x1 | 0x20 | 0x4)
            else:
                color = REC if mode == "rec" else c["accent"]
                cy, d = h // 2, int(9 * s)
                gdi.SelectObject(mem, obj(gdi.CreateSolidBrush(rgb(color))))
                gdi.SelectObject(mem, obj(gdi.CreatePen(0, 1, rgb(color))))
                if mode == "play":
                    pts = (W.POINT * 3)(W.POINT(pad, cy - d // 2 - 1), W.POINT(pad + d, cy), W.POINT(pad, cy + d // 2 + 1))
                    gdi.Polygon(mem, pts, 3)
                elif not (mode == "rec" and self.blink):
                    gdi.Ellipse(mem, pad, cy - d // 2, pad + d, cy + d // 2)
                f_b = obj(gdi.CreateFontW(-int(12.5 * s), 0, 0, 0, 700, 0, 0, 0, 0, 0, 0, 5, 0, "Cascadia Mono"))
                f_n = obj(gdi.CreateFontW(-int(12.5 * s), 0, 0, 0, 500, 0, 0, 0, 0, 0, 0, 5, 0, "Segoe UI"))
                x = pad + d + int(10 * s)
                gdi.SelectObject(mem, f_b)
                gdi.SetTextColor(mem, rgb(c["text"]))
                t = W.RECT(x, 0, x + int(150 * s), h)
                u32.DrawTextW(mem, title, -1, ctypes.byref(t), DT | 0x400)  # CALCRECT to measure
                t = W.RECT(x, 0, min(t.right, x + int(150 * s)), h)
                u32.DrawTextW(mem, title, -1, ctypes.byref(t), DT)
                x = t.right + int(10 * s)
                gdi.SelectObject(mem, f_n)
                kw = int(44 * s) if key else 0
                if key:
                    gdi.SetTextColor(mem, rgb(c["dim"]))
                    kr = W.RECT(w - pad - kw, 0, w - pad, h)
                    u32.DrawTextW(mem, key, -1, ctypes.byref(kr), DT | 0x2)  # RIGHT
                gdi.SetTextColor(mem, rgb(c["dim"]))
                t = W.RECT(x, 0, w - pad - kw - int(6 * s), h)
                u32.DrawTextW(mem, sub, -1, ctypes.byref(t), DT)
            gdi.BitBlt(hdc, 0, 0, w, h, mem, 0, 0, 0x00CC0020)
        finally:
            gdi.SelectObject(mem, gdi.GetStockObject(0))   # deselect ours so they can be deleted
            gdi.SelectObject(mem, gdi.GetStockObject(7))
            gdi.SelectObject(mem, gdi.GetStockObject(13))
            gdi.SelectObject(mem, old_bmp)
            for o in objs:
                gdi.DeleteObject(o)
            gdi.DeleteObject(bmp)
            gdi.DeleteDC(mem)
