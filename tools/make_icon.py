# make_icon.py — run once: python tools/make_icon.py
#   -> src/claudeusagebar/resources/claudeusagebar.ico
# Reuses the tray icon design from src/claudeusagebar/tray.py (navy circle + white "C" arc),
# drawn at 256px and saved as a multi-resolution Windows .ico.

from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "src" / "claudeusagebar" / "resources" / "claudeusagebar.ico"

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

m = S * 2 // 64
d.ellipse([m, m, S - m, S - m], fill=(0, 31, 91, 255))

am = S * 12 // 64
d.arc([am, am, S - am, S - am], start=50, end=310, fill=(255, 255, 255, 255), width=S * 6 // 64)

img.save(
    OUT,
    sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print(f"Wrote {OUT}")
