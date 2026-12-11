"""Pick a point on screen: a see-through window over every monitor catches one click.

No global mouse hook involved. Windows silently drops a low-level hook that answers slowly
(e.g. right after the app minimized and trimmed its memory), which made Pick hang and miss clicks.
The click lands on this window, so it never reaches the app underneath.
"""
import ctypes
import threading
from ctypes import wintypes

u32 = ctypes.WinDLL("user32")
k32 = ctypes.WinDLL("kernel32")
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

WS_POPUP, WS_VISIBLE = 0x80000000, 0x10000000
WS_EX_TOPMOST, WS_EX_LAYERED, WS_EX_TOOLWINDOW = 0x8, 0x80000, 0x80
LWA_ALPHA = 0x2
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP = 0x201, 0x202, 0x204, 0x205
WM_KEYDOWN, WM_CLOSE, WM_DESTROY, WM_QUIT = 0x100, 0x10, 0x2, 0x12
VK_ESCAPE, IDC_CROSS = 0x1B, 32515


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


u32.DefWindowProcW.restype = LRESULT
u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u32.CreateWindowExW.restype = wintypes.HWND
u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u32.LoadCursorW.restype = wintypes.HANDLE
u32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
u32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD]
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u32.DestroyWindow.argtypes = [wintypes.HWND]
u32.SetForegroundWindow.argtypes = [wintypes.HWND]
u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
k32.GetModuleHandleW.restype = wintypes.HMODULE
k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]

_CLASS = "WMA_Picker"
_registered = False
_proc_ref = None
_active = {}          # hwnd -> Picker


def _wndproc(hwnd, msg, wp, lp):
    p = _active.get(hwnd)
    if p:
        if msg in (WM_LBUTTONDOWN, WM_RBUTTONDOWN):
            pt = wintypes.POINT()
            u32.GetCursorPos(ctypes.byref(pt))  # physical screen pixels (the process is DPI aware)
            p.pos = [pt.x, pt.y]
            return 0
        if msg in (WM_LBUTTONUP, WM_RBUTTONUP) and p.pos:
            u32.DestroyWindow(hwnd)   # finish on release, so the up-click doesn't hit what's below
            return 0
        if msg == WM_KEYDOWN and wp == VK_ESCAPE or msg == WM_CLOSE:
            p.pos = None
            u32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            _active.pop(hwnd, None)
            u32.PostQuitMessage(0)
            return 0
    return u32.DefWindowProcW(hwnd, msg, wp, lp)


def _register():
    global _registered, _proc_ref
    if _registered:
        return
    _proc_ref = WNDPROC(_wndproc)
    wc = WNDCLASSW(0, _proc_ref, 0, 0, k32.GetModuleHandleW(None), None,
                   u32.LoadCursorW(None, ctypes.c_void_p(IDC_CROSS)), None, None, _CLASS)
    u32.RegisterClassW(ctypes.byref(wc))
    _registered = True


class Picker:
    def __init__(self):
        self.pos = None
        self.hwnd = None
        self._ready = threading.Event()

    def _run(self):
        _register()
        gm = u32.GetSystemMetrics
        x, y, w, h = gm(76), gm(77), gm(78), gm(79)   # the whole virtual desktop (all monitors)
        self.hwnd = u32.CreateWindowExW(WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TOOLWINDOW, _CLASS, "Pick",
                                        WS_POPUP | WS_VISIBLE, x, y, w, h, None, None,
                                        k32.GetModuleHandleW(None), None)
        if self.hwnd:
            _active[self.hwnd] = self
            u32.SetLayeredWindowAttributes(self.hwnd, 0, 1, LWA_ALPHA)  # invisible, yet catches clicks
            u32.SetForegroundWindow(self.hwnd)
        self._ready.set()
        if not self.hwnd:
            return
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))

    def cancel(self):
        if self.hwnd:
            u32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    def pick(self, timeout=60):
        """Block until one click (returns [x, y]), Esc / cancel() / timeout (returns None)."""
        t = threading.Thread(target=self._run, daemon=True, name="picker")
        t.start()
        self._ready.wait(2)
        t.join(timeout)
        if t.is_alive():
            self.pos = None
            self.cancel()
            t.join(1)
        return self.pos
