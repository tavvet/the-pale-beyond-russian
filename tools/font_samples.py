"""Render side-by-side font samples in the game's look (light text on dark panels).

usage: font_samples.py <out.png> <spec.json>
spec: {"width": 1700, "size": 34, "rows": [{"label": "...", "font": "path[#idx]", "scale": 1.0, "text": "..."}]}
"""
import json
import sys
from PIL import Image, ImageDraw, ImageFont

out, spec_path = sys.argv[1:3]
spec = json.load(open(spec_path, encoding="utf-8"))
W, size = spec["width"], spec["size"]
rows = spec["rows"]
row_h = int(size * 2.6)
img = Image.new("RGB", (W, 30 + row_h * len(rows)), (18, 22, 28))
d = ImageDraw.Draw(img)
label_font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 17)
for i, r in enumerate(rows):
    y = 15 + i * row_h
    d.rectangle([250, y, W - 15, y + row_h - 12], fill=(32, 36, 44))
    d.text((12, y + row_h // 2 - 18), r["label"], font=label_font, fill=(150, 160, 175))
    path, idx = (r["font"].split("#") + ["0"])[:2]
    f = ImageFont.truetype(path, int(size * r.get("scale", 1.0)), index=int(idx))
    d.text((265, y + 10), r["text"], font=f, fill=(236, 232, 222))
img.save(out)
print("saved", out)
