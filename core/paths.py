"""Where things live, in dev (python app.py) and in the packaged exe."""
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
# Read-only app files (ui/) ship inside the bundle; everything the user owns sits next to the exe.
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
BASE = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent

UI = BUNDLE / "ui"
DATA = BASE / "data"
DLC_DIR = BASE / "dlc"
LIBS = BASE / "libs"          # pip packages that DLCs download on demand (packaged build)

if FROZEN and str(LIBS) not in sys.path:
    LIBS.mkdir(exist_ok=True)
    sys.path.insert(0, str(LIBS))
