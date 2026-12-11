"""Writes build/version_info.txt for PyInstaller: the exe's Properties > Details tab.
An exe with a real name, publisher and version looks far less suspicious to antivirus heuristics
than a blank one."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.version import APP_NAME, PUBLISHER, VERSION  # noqa: E402

nums = tuple(int(x) for x in (VERSION.split(".") + ["0"] * 4)[:4])
text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', {PUBLISHER!r}),
      StringStruct('FileDescription', {APP_NAME!r}),
      StringStruct('FileVersion', {VERSION!r}),
      StringStruct('InternalName', 'WheretagoMacro'),
      StringStruct('LegalCopyright', 'Copyright (c) 2026 {PUBLISHER}'),
      StringStruct('OriginalFilename', 'WheretagoMacro.exe'),
      StringStruct('ProductName', {APP_NAME!r}),
      StringStruct('ProductVersion', {VERSION!r})])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
out = ROOT / "build" / "version_info.txt"
out.parent.mkdir(exist_ok=True)
out.write_text(text, encoding="utf-8")
print(VERSION)
