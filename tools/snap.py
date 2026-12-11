"""Dev tool: small JPEG of the app window, even if it's covered or the screen is off.
Usage: python tools/snap.py out.jpg [width] [window title]"""
import ctypes
import sys
from ctypes import wintypes

from PIL import Image

ctypes.windll.shcore.SetProcessDpiAwareness(2)
u, g = ctypes.windll.user32, ctypes.windll.gdi32
hwnd = None
TITLE = sys.argv[3] if len(sys.argv) > 3 else "Wheretago's Macros"


@ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
def _find(h, _):
    global hwnd
    n = u.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1)
    u.GetWindowTextW(h, b, n + 1)
    cls = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(h, cls, 256)
    if b.value == TITLE and "CabinetWClass" not in cls.value and u.IsWindowVisible(h):
        hwnd = h
        return False
    return True


u.EnumWindows(_find, 0)
if not hwnd:
    sys.exit("window not found")
r = wintypes.RECT()
u.GetWindowRect(hwnd, ctypes.byref(r))
w, h = r.right - r.left, r.bottom - r.top
hdc = u.GetWindowDC(hwnd)
mdc = g.CreateCompatibleDC(hdc)
bmp = g.CreateCompatibleBitmap(hdc, w, h)
g.SelectObject(mdc, bmp)
u.PrintWindow(hwnd, mdc, 2)  # PW_RENDERFULLCONTENT: works for WebView2


class BIH(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("a", wintypes.DWORD), ("b", ctypes.c_long), ("c", ctypes.c_long), ("d", wintypes.DWORD), ("e", wintypes.DWORD)]


bi = BIH(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
buf = ctypes.create_string_buffer(w * h * 4)
g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
g.DeleteObject(bmp); g.DeleteDC(mdc); u.ReleaseDC(hwnd, hdc)
img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
width = int(sys.argv[2]) if len(sys.argv) > 2 else 900
if img.width > width:
    img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
img.save(sys.argv[1] if len(sys.argv) > 1 else "snap.jpg", quality=74, optimize=True)
print("saved", img.size)
