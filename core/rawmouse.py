"""Raw mouse movement (Windows Raw Input), used while recording.

Games like Roblox lock the cursor while you turn the camera (right-drag, shift lock, first person):
the pointer stays put, so the normal position hook sees almost nothing. Raw Input reports what the
mouse itself moved, so the recorder can turn that into a "Turn camera" step.
Our own playback (SendInput) comes with no device handle and is skipped.
"""
import ctypes
import threading
from ctypes import wintypes

u32 = ctypes.WinDLL("user32")
WM_INPUT, WM_QUIT = 0x00FF, 0x0012
RIDEV_INPUTSINK, RIDEV_REMOVE = 0x100, 0x1
RID_INPUT, RIM_TYPEMOUSE = 0x10000003, 0
MOUSE_MOVE_ABSOLUTE = 0x1
HWND_MESSAGE = wintypes.HWND(-3)


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT),
                ("dwFlags", wintypes.DWORD), ("hwndTarget", wintypes.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD),
                ("hDevice", wintypes.HANDLE), ("wParam", wintypes.WPARAM)]


class RAWMOUSE(ctypes.Structure):
    _fields_ = [("usFlags", wintypes.USHORT), ("ulButtons", wintypes.ULONG), ("ulRawButtons", wintypes.ULONG),
                ("lLastX", wintypes.LONG), ("lLastY", wintypes.LONG), ("ulExtraInformation", wintypes.ULONG)]


class RAWINPUT(ctypes.Structure):
    _fields_ = [("header", RAWINPUTHEADER), ("mouse", RAWMOUSE)]


u32.CreateWindowExW.restype = wintypes.HWND
u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u32.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID,
                                ctypes.POINTER(wintypes.UINT), wintypes.UINT]
u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
u32.DestroyWindow.argtypes = [wintypes.HWND]
u32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


class RawMouse:
    """RawMouse(on_move).start() ... .stop(); on_move(dx, dy) runs on its own thread."""

    def __init__(self, on_move):
        self.on_move = on_move
        self._tid = None
        self._thread = None

    def start(self):
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), daemon=True, name="rawmouse")
        self._thread.start()
        ready.wait(2)

    def stop(self):
        if self._tid:
            u32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(1)
        self._tid = self._thread = None

    def _run(self, ready):
        self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
        hwnd = u32.CreateWindowExW(0, "Message", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        dev = RAWINPUTDEVICE(1, 2, RIDEV_INPUTSINK, hwnd)  # generic desktop / mouse, even when not focused
        ok = hwnd and u32.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(dev))
        ready.set()
        if not ok:
            return
        ri, size = RAWINPUT(), wintypes.UINT()
        msg = wintypes.MSG()
        try:
            while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_INPUT:
                    size.value = ctypes.sizeof(ri)
                    n = u32.GetRawInputData(msg.lParam, RID_INPUT, ctypes.byref(ri), ctypes.byref(size),
                                            ctypes.sizeof(RAWINPUTHEADER))
                    m = ri.mouse
                    if (0 < n <= ctypes.sizeof(ri) and ri.header.dwType == RIM_TYPEMOUSE and ri.header.hDevice
                            and not m.usFlags & MOUSE_MOVE_ABSOLUTE and (m.lLastX or m.lLastY)):
                        try:
                            self.on_move(m.lLastX, m.lLastY)
                        except Exception:
                            pass
                u32.TranslateMessage(ctypes.byref(msg))
                u32.DispatchMessageW(ctypes.byref(msg))
        finally:
            u32.RegisterRawInputDevices(ctypes.byref(RAWINPUTDEVICE(1, 2, RIDEV_REMOVE, None)), 1,
                                        ctypes.sizeof(RAWINPUTDEVICE))
            u32.DestroyWindow(hwnd)
