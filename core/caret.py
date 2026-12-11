"""Where the blinking text cursor (caret) is, in screen pixels.

Three ways, best first:
  1. GetGUIThreadInfo: classic Win32 edit boxes (Notepad, Office, most dialogs).
  2. MSAA OBJID_CARET: browsers and Electron apps publish their caret this way.
  3. UI Automation: the focused control's box (no caret, but at least the field it's in).
"""
import ctypes
from ctypes import wintypes

u32 = ctypes.WinDLL("user32")   # private handle: argtypes set here must not leak into pywebview
oleacc = ctypes.WinDLL("oleacc")


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u32.GetWindowThreadProcessId.restype = wintypes.DWORD
u32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]
u32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
u32.GetForegroundWindow.restype = wintypes.HWND


def _win32():
    fg = u32.GetForegroundWindow()
    if not fg:
        return None
    gi = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if not u32.GetGUIThreadInfo(u32.GetWindowThreadProcessId(fg, None), ctypes.byref(gi)) or not gi.hwndCaret:
        return None
    r = gi.rcCaret
    if r.right == r.left and r.bottom == r.top == 0:
        return None
    p = wintypes.POINT(r.left, r.top)
    u32.ClientToScreen(gi.hwndCaret, ctypes.byref(p))
    return p.x + max(1, r.right - r.left) // 2, p.y + max(1, r.bottom - r.top) // 2, "caret"


def _msaa():
    import comtypes
    import comtypes.client
    acc_mod = comtypes.client.GetModule("oleacc.dll")
    fg = u32.GetForegroundWindow()
    if not fg:
        return None
    ptr = ctypes.POINTER(acc_mod.IAccessible)()
    OBJID_CARET = 0xFFFFFFF8
    hr = oleacc.AccessibleObjectFromWindow(wintypes.HWND(fg), wintypes.DWORD(OBJID_CARET),
                                           ctypes.byref(acc_mod.IAccessible._iid_), ctypes.byref(ptr))
    if hr or not ptr:
        return None
    x, y, w, h = ptr.accLocation(0)
    if w <= 0 and h <= 0 and x == 0 and y == 0:
        return None
    return x + max(w, 1) // 2, y + h // 2, "caret"


def _uia():
    import comtypes.client
    uia_mod = comtypes.client.GetModule("UIAutomationCore.dll")
    uia = comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=uia_mod.IUIAutomation)
    el = uia.GetFocusedElement()
    if el.CurrentControlType not in (50003, 50004):   # combo box / edit; a focused page or window says nothing useful
        return None
    r = el.CurrentBoundingRectangle
    if r.right <= r.left or r.bottom <= r.top:
        return None
    return r.left + min(12, (r.right - r.left) // 2), (r.top + r.bottom) // 2, "field"


def find():
    """(x, y, how) with how = "caret" or "field" (only the focused control's box was found), or None."""
    for way in (_win32, _msaa, _uia):
        try:
            r = way()
        except Exception:
            r = None
        if r:
            return int(r[0]), int(r[1]), r[2]
    return None
