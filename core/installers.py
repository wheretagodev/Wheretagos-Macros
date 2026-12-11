"""Installs outside engines a DLC needs (currently Tesseract for the Text Reader pack).

1. winget (built into Windows 10/11): downloads from the official source and checks the hash.
2. Fallback: the latest official installer from github.com/UB-Mannheim/tesseract, run silently.
Either way Windows shows its own permission prompt, since the engine installs for all users.
"""
import ctypes
import json
import re
import shutil
import subprocess
import tempfile
import urllib.request
from ctypes import wintypes
from pathlib import Path

NO_WINDOW = 0x08000000
UA = {"User-Agent": "WheretagoMacros-installer"}


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


def run_elevated(exe, args, timeout_s=900):
    """Run an installer with the Windows permission prompt and wait for it. Returns the exit code."""
    sh32, k32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("kernel32")
    info = SHELLEXECUTEINFOW(cbSize=ctypes.sizeof(SHELLEXECUTEINFOW), fMask=0x40,  # NOCLOSEPROCESS
                             lpVerb="runas", lpFile=str(exe), lpParameters=args, nShow=0)
    if not sh32.ShellExecuteExW(ctypes.byref(info)):
        raise RuntimeError("The install was cancelled")
    k32.WaitForSingleObject(info.hProcess, timeout_s * 1000)
    code = wintypes.DWORD()
    k32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
    k32.CloseHandle(info.hProcess)
    return code.value


def _winget_tesseract():
    if not shutil.which("winget"):
        return False
    r = subprocess.run(["winget", "install", "--id", "UB-Mannheim.TesseractOCR", "--exact", "--silent",
                        "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"],
                       capture_output=True, text=True, timeout=1200, creationflags=NO_WINDOW)
    return r.returncode == 0 or "already installed" in (r.stdout or "").lower()


def latest_tesseract_url():
    req = urllib.request.Request("https://api.github.com/repos/UB-Mannheim/tesseract/releases/latest", headers=UA)
    rel = json.load(urllib.request.urlopen(req, timeout=30))
    for a in rel.get("assets", []):
        if re.search(r"w64-setup.*\.exe$", a["name"]):
            return a["browser_download_url"], a["name"]
    raise RuntimeError("Couldn't find the Tesseract installer on GitHub")


def _github_tesseract():
    url, name = latest_tesseract_url()
    path = Path(tempfile.mkdtemp(prefix="wma-")) / name
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(path, "wb") as f:
        shutil.copyfileobj(r, f)
    try:
        run_elevated(path, "/S")   # NSIS silent install into Program Files
    finally:
        try:
            path.unlink()
        except OSError:
            pass


def install_tesseract(find):
    """find() returns tesseract.exe's path or None. Returns that path, or raises with a reason."""
    if find():
        return find()
    errors = []
    try:
        _winget_tesseract()
    except Exception as e:
        errors.append(f"winget: {e}")
    if not find():
        try:
            _github_tesseract()
        except Exception as e:
            errors.append(f"download: {e}")
    path = find()
    if not path:
        raise RuntimeError("Tesseract didn't install" + (f" ({'; '.join(errors)})" if errors else ""))
    return path
