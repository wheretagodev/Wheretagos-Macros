# Build the packaged app into dist\WheretagoMacro\ (folder build: fast startup, no unpacking to temp,
# and far fewer antivirus false positives than PyInstaller's one-file mode).
# Heavy DLC libraries (numpy, OpenCV) are deliberately NOT bundled; they download when that DLC is enabled.
# No UPX: compressed exes are a classic antivirus red flag.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$version = & .venv\Scripts\python tools\version_info.py
# OpenCV/numpy wheels (downloaded later by DLCs) use the stable ABI and need python3.dll next to the exe.
$py3 = Join-Path (Split-Path (& .venv\Scripts\python -c "import sys; print(sys.base_prefix + '\\python.exe')")) "python3.dll"
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --noupx --name WheretagoMacro `
  --icon assets\icon.ico `
  --version-file build\version_info.txt `
  --add-data "ui;ui" `
  --add-data "assets\icon.ico;assets" `
  --add-binary "$py3;." `
  --collect-all pip `
  --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 `
  --hidden-import PIL.ImageGrab `
  --collect-submodules core `
  --hidden-import io --hidden-import shutil --hidden-import subprocess --hidden-import re --hidden-import json `
  --hidden-import random --hidden-import datetime --hidden-import urllib.request --hidden-import tempfile `
  --hidden-import csv --hidden-import math --hidden-import statistics --hidden-import string `
  --hidden-import itertools --hidden-import collections --hidden-import webbrowser --hidden-import winreg `
  --hidden-import urllib.parse --hidden-import urllib.error --hidden-import http.client --hidden-import ssl `
  --hidden-import hashlib --hidden-import hmac --hidden-import base64 --hidden-import uuid --hidden-import zlib --hidden-import html --hidden-import http.server --hidden-import socketserver --hidden-import xml.etree.ElementTree `
  --hidden-import PIL.ImageOps --hidden-import PIL.ImageStat --hidden-import PIL.ImageChops `
  --exclude-module numpy --exclude-module cv2 --exclude-module tkinter --exclude-module PyInstaller `
  --exclude-module PIL._avif --exclude-module PIL.AvifImagePlugin `
  --exclude-module PIL._webp --exclude-module PIL.WebPImagePlugin `
  --exclude-module PIL._imagingcms --exclude-module PIL.ImageCms `
  app.py | Out-Null
if ($LASTEXITCODE) { throw "pyinstaller failed" }
$out = "dist\WheretagoMacro"
Copy-Item -Recurse -Force dlc "$out\dlc"
Get-ChildItem "$out\dlc" -Recurse -Include __pycache__ | Remove-Item -Recurse -Force
"v{0}  {1:N1} MB  {2}" -f $version, ((Get-ChildItem $out -Recurse | Measure-Object Length -Sum).Sum / 1MB), (Resolve-Path $out)
