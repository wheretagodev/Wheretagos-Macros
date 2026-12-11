"""Builds the Cookie Clicker demo macro (examples/cookie-clicker.wmacro) and, with --install, saves it
into data/macros so it shows up in the app.

Layout it expects: Cookie Clicker (orteil.dashnet.org/cookieclicker) in a 1280x1040 browser window at the
top-left of the screen (any other spot works: every click follows the window). 100% zoom.
Needs the Gaming, Vision and Workflow packs.
"""
import json
import sys
import time
import uuid
from pathlib import Path

WIN = {"title": "Cookie Clicker", "exe": "chrome.exe", "wx": 0, "wy": 0}   # clicks follow this window
COOKIE = (198, 451)
UPGRADE = (987, 469)                                    # first upgrade in the store (cheapest)
PRODUCT = lambda k: (1107, 579 + 64 * k)                # store rows: Cursor, Grandma, Farm, Mine, Factory, Bank
# golden cookies never spawn over the store; skip the big cookie (its Frenzy glow is gold too) and the ad box
GOLD_AREAS = [(380, 31, 950, 1000), (8, 31, 380, 250), (8, 640, 380, 1000)]


def gold(area, note):
    x1, y1, x2, y2 = area
    return {"type": "v_find_color", "color": "#c8b868", "tolerance": 16, "min_px": 80, "then": "click",
            "timeout": 0, "ax1": x1, "ay1": y1, "ax2": x2, "ay2": y2, "effort": "normal", "on_fail": "continue",
            "delay": 0, "note": note}


def click(xy, note, count=1, delay=150):
    return {"type": "click", "x": xy[0], "y": xy[1], "button": "left", "count": count, "win": WIN, "delay": delay, "note": note}


steps = [
    {"type": "w_focus", "title": "Cookie Clicker", "timeout": 5000, "on_fail": "stop", "delay": 0,
     "note": "Bring the game to the front"},
    {"type": "w_label", "label": "cycle", "delay": 0},
    {"type": "g_autoclick", "button": "left", "cps": 20, "where": "point", "x": COOKIE[0], "y": COOKIE[1],
     "count": 0, "seconds": 3, "jitter": 10, "win": WIN, "delay": 0, "note": "Click the big cookie for 3 s"},
    gold(GOLD_AREAS[0], "Golden cookie? (middle)"),
    gold(GOLD_AREAS[1], "Golden cookie? (top left)"),
    gold(GOLD_AREAS[2], "Golden cookie? (bottom left)"),
    {"type": "repeat", "start": 3, "end": 6, "times": 7, "delay": 0, "note": "24 s of clicking, a golden-cookie look every 3 s"},
    click(UPGRADE, "Buy the cheapest upgrades", 2),
    *[click(PRODUCT(k), f"Buy up to 3: {name}", 3) for k, name in
      reversed(list(enumerate(["Cursor", "Grandma", "Farm", "Mine", "Factory", "Bank"])))],
    {"type": "w_goto", "label": "cycle", "times": 0, "delay": 100, "note": "Forever (Esc stops)"},
]

macro = {"id": "cookiebot01", "name": "Cookie Clicker bot", "group": "Examples", "steps": steps, "speed": 1.0,
         "loops": 1, "hotkey": None, "mode": "toggle", "anchor": True, "start_delay": 0,
         "created": time.time(), "updated": time.time()}

if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    (here / "cookie-clicker.wmacro").write_text(json.dumps(macro, indent=2), encoding="utf-8")
    if "--install" in sys.argv:
        dst = here.parent / "data" / "macros" / f"{macro['id']}.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(macro, indent=2), encoding="utf-8")
        print("saved", dst)
