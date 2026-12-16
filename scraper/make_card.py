"""Draw the 1200x630 link-preview card (X, Facebook, Messenger): kuryente-watch/card.png
Run once on Windows (uses Segoe UI fonts): python make_card.py
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
BLUE, CORAL, INK, WHITE, PALE, PLAN = "#1638e8", "#ff4d3d", "#10131c", "#ffffff", "#c9d3ff", "#6f8bff"
F = "C:/Windows/Fonts/"
black = lambda s: ImageFont.truetype(F + "seguibl.ttf", s)
bold = lambda s: ImageFont.truetype(F + "segoeuib.ttf", s)
reg = lambda s: ImageFont.truetype(F + "segoeui.ttf", s)

img = Image.new("RGB", (W, H), BLUE)
d = ImageDraw.Draw(img)

# brand
d.ellipse((64, 56, 112, 104), fill=CORAL)
d.polygon([(91, 63), (75, 84), (86, 84), (82, 98), (99, 77), (88, 77)], fill=WHITE)
d.text((128, 58), "Kuryente Watch", font=bold(34), fill=WHITE)

# headline
d.text((64, 150), "May brownout", font=black(84), fill=WHITE)
d.text((64, 246), "ba sa inyo?", font=black(84), fill=WHITE)
d.text((64, 360), "Planned brownouts by barangay from Meralco,", font=reg(30), fill=PALE)
d.text((64, 400), "VECO, Davao Light and Cotabato Light. Free.", font=reg(30), fill=PALE)

# mini week timeline card
x0, y0, x1, y1 = 760, 140, 1136, 470
d.rounded_rectangle((x0, y0, x1, y1), 24, fill=WHITE)
d.text((x0 + 24, y0 + 20), "Your barangay this week", font=bold(22), fill=INK)
days = ["Today", "Thu", "Fri", "Sat", "Sun", "Mon"]
blocks = {1: [(0.0, 0.05, "p"), (0.29, 0.33, "p")], 3: [(0.37, 0.62, "p")], 4: [(0.75, 0.80, "c")]}
bx0, bx1 = x0 + 104, x1 - 24
for i, day in enumerate(days):
    y = y0 + 70 + i * 42
    d.text((x0 + 24, y + 2), day, font=bold(19), fill=CORAL if i == 0 else INK)
    d.rounded_rectangle((bx0, y, bx1, y + 28), 8, fill="#f3f5fb")
    for a, b, k in blocks.get(i, []):
        d.rounded_rectangle((bx0 + a * (bx1 - bx0), y, bx0 + b * (bx1 - bx0) + 6, y + 28), 6, fill=BLUE if k == "p" else CORAL)
    if i == 0:
        nx = bx0 + 0.8 * (bx1 - bx0)
        d.line((nx, y - 2, nx, y + 30), fill=INK, width=3)

# url pill
url = "enrud2-oss.github.io/kuryente-watch"
f = bold(26)
tw = d.textlength(url, font=f)
d.rounded_rectangle((64, 510, 64 + tw + 48, 566), 28, fill=WHITE)
d.text((88, 518), url, font=f, fill=INK)

out = Path(__file__).parent.parent / "kuryente-watch" / "card.png"
img.save(out, optimize=True)
print(out, out.stat().st_size, "bytes")
