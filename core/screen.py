"""Screen reading for detection steps (pixel color, image search), with swappable backends.

  gdi        (default) GetPixel for single pixels, BitBlt into a raw buffer -> numpy array for
             image search. Fast, no extra download (numpy comes with the Vision pack).
  pil        Pillow's ImageGrab (also GDI underneath, simplest code path).
  pyautogui  pyautogui.pixel / screenshot (downloads ~1 MB).
  dxgi       DXGI Desktop Duplication through dxcam. The only one that sees fullscreen
             (exclusive) DirectX games, which GDI captures as black. Primary monitor only.
"""
import ctypes
from ctypes import wintypes

# Private DLL handles: setting argtypes on the shared ctypes.windll ones would break pywebview's own calls.
u32, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
HANDLE = ctypes.c_void_p
for fn, res, args in [
    (u32.GetDC, HANDLE, [HANDLE]), (u32.ReleaseDC, ctypes.c_int, [HANDLE, HANDLE]),
    (gdi.CreateCompatibleDC, HANDLE, [HANDLE]), (gdi.CreateCompatibleBitmap, HANDLE, [HANDLE, ctypes.c_int, ctypes.c_int]),
    (gdi.SelectObject, HANDLE, [HANDLE, HANDLE]), (gdi.DeleteObject, wintypes.BOOL, [HANDLE]),
    (gdi.DeleteDC, wintypes.BOOL, [HANDLE]), (gdi.GetPixel, wintypes.DWORD, [HANDLE, ctypes.c_int, ctypes.c_int]),
    (gdi.BitBlt, wintypes.BOOL, [HANDLE, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, HANDLE,
                                 ctypes.c_int, ctypes.c_int, wintypes.DWORD]),
]:
    fn.restype, fn.argtypes = res, args


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def vdesk():
    gm = u32.GetSystemMetrics
    return gm(76), gm(77), gm(78), gm(79)


def bitblt(x, y, w, h):
    """Raw BGRA bytes of a screen rectangle (top-down rows)."""
    src = u32.GetDC(None)
    mem = gdi.CreateCompatibleDC(src)
    bmp = gdi.CreateCompatibleBitmap(src, w, h)
    old = gdi.SelectObject(mem, bmp)
    try:
        gdi.BitBlt(mem, 0, 0, w, h, src, x, y, 0x00CC0020 | 0x40000000)  # SRCCOPY | CAPTUREBLT
        bmi = BITMAPINFOHEADER(biSize=40, biWidth=w, biHeight=-h, biPlanes=1, biBitCount=32)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi.GetDIBits(ctypes.c_void_p(mem), ctypes.c_void_p(bmp), 0, h, buf, ctypes.byref(bmi), 0)
        return buf.raw
    finally:
        gdi.SelectObject(mem, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(mem)
        u32.ReleaseDC(None, src)


class GdiScreen:
    id, label = "gdi", "GDI · GetPixel / BitBlt + numpy"

    def pixel(self, x, y):
        dc = u32.GetDC(None)
        try:
            c = gdi.GetPixel(dc, int(x), int(y))
        finally:
            u32.ReleaseDC(None, dc)
        return (c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF)

    def grab_bgr(self):
        """Whole virtual screen as a numpy BGR array, plus its top-left origin."""
        import numpy as np
        x, y, w, h = vdesk()
        a = np.frombuffer(bitblt(x, y, w, h), dtype=np.uint8).reshape(h, w, 4)
        return np.ascontiguousarray(a[:, :, :3]), x, y

    def grab_region_bgr(self, r):
        import numpy as np
        x1, y1, x2, y2 = r
        a = np.frombuffer(bitblt(x1, y1, x2 - x1, y2 - y1), dtype=np.uint8).reshape(y2 - y1, x2 - x1, 4)
        return np.ascontiguousarray(a[:, :, :3]), x1, y1

    def grab_region_pil(self, r):
        from PIL import Image
        x1, y1, x2, y2 = r
        return Image.frombuffer("RGB", (x2 - x1, y2 - y1), bitblt(x1, y1, x2 - x1, y2 - y1), "raw", "BGRX", 0, 1)


class PilScreen(GdiScreen):
    id, label = "pil", "Pillow ImageGrab"

    def pixel(self, x, y):
        from PIL import ImageGrab
        return ImageGrab.grab((int(x), int(y), int(x) + 1, int(y) + 1), all_screens=True).getpixel((0, 0))[:3]

    def grab_bgr(self):
        import numpy as np
        from PIL import ImageGrab
        x, y, _, _ = vdesk()
        return np.ascontiguousarray(np.asarray(ImageGrab.grab(all_screens=True))[:, :, 2::-1]), x, y


class PyautoguiScreen(GdiScreen):
    id, label = "pyautogui", "pyautogui (downloads ~1 MB)"

    def __init__(self):
        from . import dlc
        dlc.ensure({"pyautogui": "pyautogui"})
        import pyautogui
        self.p = pyautogui

    def pixel(self, x, y):
        return tuple(self.p.pixel(int(x), int(y)))[:3]

    def grab_bgr(self):
        import numpy as np
        return np.ascontiguousarray(np.asarray(self.p.screenshot())[:, :, ::-1]), 0, 0


class DxgiScreen(GdiScreen):
    id, label = "dxgi", "DXGI · dxcam (fullscreen games, downloads)"

    def __init__(self):
        from . import dlc
        dlc.ensure({"dxcam": "dxcam"})
        import dxcam
        self.cam = dxcam.create(output_color="BGR")
        self.last = None

    def _frame(self):
        f = self.cam.grab()  # None when nothing changed since the last frame
        if f is not None:
            self.last = f
        if self.last is None:
            raise RuntimeError("DXGI capture returned no frame yet")
        return self.last

    def pixel(self, x, y):
        b, g, r = self._frame()[int(y), int(x)]
        return int(r), int(g), int(b)

    def grab_bgr(self):
        return self._frame(), 0, 0


BACKENDS = {b.id: b for b in (GdiScreen, PilScreen, PyautoguiScreen, DxgiScreen)}
_cur = GdiScreen()


def set_backend(name):
    global _cur
    cls = BACKENDS.get(name, GdiScreen)
    if type(_cur) is not cls:
        _cur = cls()
    return _cur.id


# ---------- snapshot: one screen grab shared by many checks ----------
# Every screen read costs ~7 ms (Windows waits for the compositor), so ten pixel checks cost 70 ms.
# After freeze(), reads come from one grab until it expires: ten checks then cost one grab.
_snap = None   # {"raw": BGRA bytes or None, "np": BGR array or None, x, y, w, h, "until": perf_counter}


def freeze(seconds):
    """Grab the whole screen once; pixel/image/color/text reads use it for `seconds`."""
    import time
    global _snap
    x, y, w, h = vdesk()
    if type(_cur) in (GdiScreen, PilScreen):
        snap = {"raw": bitblt(x, y, w, h), "np": None}
    else:
        a, x, y = _cur.grab_bgr()
        h, w = a.shape[:2]
        snap = {"raw": None, "np": a}
    snap.update(x=x, y=y, w=w, h=h, until=time.perf_counter() + seconds)
    _snap = snap


def thaw():
    global _snap
    _snap = None


def _frozen():
    import time
    global _snap
    s = _snap
    if s and time.perf_counter() > s["until"]:
        _snap = s = None
    return s


def _snap_bgr(s):
    import numpy as np
    if s["np"] is None:
        s["np"] = np.ascontiguousarray(np.frombuffer(s["raw"], dtype=np.uint8).reshape(s["h"], s["w"], 4)[:, :, :3])
    return s["np"]


def pixel(x, y):
    s = _frozen()
    if s:
        px, py = int(x) - s["x"], int(y) - s["y"]
        if 0 <= px < s["w"] and 0 <= py < s["h"]:
            if s["raw"] is not None:
                i = (py * s["w"] + px) * 4
                b, g, r = s["raw"][i], s["raw"][i + 1], s["raw"][i + 2]
            else:
                b, g, r = (int(v) for v in s["np"][py, px])
            return r, g, b
    return _cur.pixel(x, y)


def grab_bgr(region=None):
    """(BGR numpy array, origin x, origin y). region = (x1, y1, x2, y2) in screen pixels, or None."""
    s = _frozen()
    if s:
        a = _snap_bgr(s)
        if region is None:
            return a, s["x"], s["y"]
        x1, y1, x2, y2 = region
        return a[max(0, y1 - s["y"]):max(0, y2 - s["y"]), max(0, x1 - s["x"]):max(0, x2 - s["x"])], x1, y1
    if region is None:
        return _cur.grab_bgr()
    if type(_cur) is GdiScreen:
        return _cur.grab_region_bgr(region)   # only copies the part we need
    a, ox, oy = _cur.grab_bgr()
    x1, y1, x2, y2 = region
    return a[max(0, y1 - oy):max(0, y2 - oy), max(0, x1 - ox):max(0, x2 - ox)], x1, y1


def grab_pil(region=None):
    """(RGB PIL image, origin x, origin y), no numpy needed for the default backend."""
    if region is None:
        x, y, w, h = vdesk()
        region = (x, y, x + w, y + h)
    s = _frozen()
    if s and s["raw"] is not None:
        from PIL import Image
        full = Image.frombuffer("RGB", (s["w"], s["h"]), s["raw"], "raw", "BGRX", 0, 1)
        x1, y1, x2, y2 = region
        return full.crop((x1 - s["x"], y1 - s["y"], x2 - s["x"], y2 - s["y"])), x1, y1
    if type(_cur) in (GdiScreen, PilScreen):
        if type(_cur) is PilScreen:
            from PIL import ImageGrab
            return ImageGrab.grab(region, all_screens=True), region[0], region[1]
        return _cur.grab_region_pil(region), region[0], region[1]
    from PIL import Image
    a, ox, oy = grab_bgr(region)
    return Image.fromarray(a[:, :, ::-1]), ox, oy
