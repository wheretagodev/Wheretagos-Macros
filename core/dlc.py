"""DLC loader. A DLC is a folder in /dlc with a dlc.json manifest and an __init__.py
that exposes register(registry). Only enabled DLCs are imported, so the base app
stays as light as mouse + keyboard."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from .registry import registry

from .paths import DLC_DIR as ROOT, FROZEN, LIBS


def available():
    out = []
    for folder in sorted(ROOT.glob("*/dlc.json")):
        try:
            meta = json.loads(folder.read_text(encoding="utf-8-sig"))
            meta["id"] = meta.get("id", folder.parent.name)
            meta["path"] = str(folder.parent)
            out.append(meta)
        except Exception as e:
            out.append({"id": folder.parent.name, "name": folder.parent.name, "error": str(e)})
    return out


_loaded = set()


def _manifest(dlc_id):
    return json.loads((ROOT / dlc_id / "dlc.json").read_text(encoding="utf-8-sig"))


def missing_requirements(dlc_id):
    """dlc.json "requires": {"import_name": "pip-package", ...}. Returns the pip packages not installed."""
    req = _manifest(dlc_id).get("requires", {})
    return [pkg for mod, pkg in req.items() if importlib.util.find_spec(mod) is None]


def install_requirements(dlc_id):
    return ensure(_manifest(dlc_id).get("requires", {}))


def ensure(req):
    """Install whatever of {"import_name": "pip-package"} is missing. Returns what was installed."""
    pkgs = [pkg for mod, pkg in req.items() if importlib.util.find_spec(mod) is None]
    if pkgs and FROZEN:
        # Packaged app: no separate Python, so run the bundled pip in-process into ./libs
        from pip._internal.cli.main import main as pip_main
        from pip._vendor import distlib
        from pip._vendor.distlib import resources
        # distlib looks resources up by loader type; teach it PyInstaller's frozen loader
        # (pip's data files are collected as real files, so the filesystem finder works).
        resources.register_finder(distlib.__loader__, resources.ResourceFinder)
        import logging
        try:
            code = pip_main(["install", "--disable-pip-version-check", "-q", "--only-binary=:all:",
                             "--target", str(LIBS), "--log", str(LIBS.parent / "data" / "pip.log"), *pkgs])
        finally:
            for name in ("wma", ""):  # pip's logging setup disables existing loggers; undo that
                logging.getLogger(name).disabled = False
        if code:
            raise RuntimeError(f"Couldn't download {', '.join(pkgs)} (pip exit {code})")
        importlib.invalidate_caches()
    elif pkgs:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", *pkgs],
                           capture_output=True, text=True, creationflags=0x08000000)  # no console window
        if r.returncode:
            raise RuntimeError(f"Couldn't install {', '.join(pkgs)}: {r.stderr.strip()[-300:]}")
        importlib.invalidate_caches()
    return pkgs


def load(dlc_id):
    if dlc_id in _loaded:
        return True
    install_requirements(dlc_id)
    path = ROOT / dlc_id / "__init__.py"
    spec = importlib.util.spec_from_file_location(f"dlc_{dlc_id}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    mod.register(registry)
    _loaded.add(dlc_id)
    return True


def is_loaded(dlc_id):
    return dlc_id in _loaded
