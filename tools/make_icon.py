"""Build assets/icon.ico + icon-64.png: the mono logo (ui/logo-mono.svg) on a white circle, with a small "m" badge.

The SVG is rasterised by Edge in headless mode (already on every Windows 10/11 PC), so no extra library is needed.
"""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
RED, VOID, WHITE = (229, 36, 43, 255), (10, 10, 11, 255), (255, 255, 255, 255)
S = 1024

tmp = Path(tempfile.mkdtemp())
(tmp / "r.html").write_text(f'<html><body style="margin:0;background:transparent"><img src="{(ROOT / "ui" / "logo-mono.svg").as_uri()}" '
                            f'style="width:{S}px;height:{S}px;display:block"></body></html>', encoding="utf-8")
subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--default-background-color=00000000",
                f"--window-size={S},{S}", f"--screenshot={tmp / 'pig.png'}", (tmp / "r.html").as_uri()], check=True, capture_output=True)
logo = Image.open(tmp / "pig.png").convert("RGBA")
tile = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(tile).ellipse((0, 0, S - 1, S - 1), fill=WHITE)   # same white circle as the title bar
inner = int(S * 0.74)
tile.alpha_composite(logo.resize((inner, inner), Image.LANCZOS), ((S - inner) // 2, (S - inner) // 2))

# small "m" badge, bottom-right
b = S * 0.30; x0, y0 = S - b - S * 0.01, S - b - S * 0.01
dr = ImageDraw.Draw(tile)
dr.ellipse((x0 - S * 0.025, y0 - S * 0.025, x0 + b + S * 0.025, y0 + b + S * 0.025), fill=VOID)   # gap ring
dr.ellipse((x0, y0, x0 + b, y0 + b), fill=RED)
font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", int(b * 0.82))
l, t, r, btm = dr.textbbox((0, 0), "m", font=font)   # center the letter's ink, not its line box ("m" has no ascender)
dr.text((x0 + (b - (r - l)) / 2 - l, y0 + (b - (btm - t)) / 2 - t), "m", font=font, fill=WHITE)

out = ROOT / "assets"
tile.resize((64, 64), Image.LANCZOS).save(out / "icon-64.png")
tile.resize((256, 256), Image.LANCZOS).save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon written")
