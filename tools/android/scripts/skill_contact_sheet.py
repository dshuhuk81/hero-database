#!/usr/bin/env python3
"""Contact sheet of skill icons per hero in site order (skill_1..4, relic) to compare against the game.

Usage: python3 -I scripts/skill_contact_sheet.py STAGING_DIR OUT.png hero_id [hero_id ...]
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

ORDER = ["skill_1", "skill_2", "skill_3", "skill_4", "relic"]
staging, out, heroes = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
cell, label_w, pad = 110, 130, 8
sheet = Image.new("RGB", (label_w + 5 * (cell + pad), len(heroes) * (cell + pad) + 30), (24, 24, 28))
d = ImageDraw.Draw(sheet)
for c, name in enumerate(ORDER):
    d.text((label_w + c * (cell + pad) + 4, 8), name, fill=(200, 200, 210))
for r, h in enumerate(heroes):
    y = 30 + r * (cell + pad)
    d.text((6, y + cell // 2 - 6), h, fill=(255, 255, 255))
    for c, name in enumerate(ORDER):
        f = staging / "skills" / f"{h}_{name}.webp"
        if f.exists():
            sheet.paste(Image.open(f).convert("RGBA").resize((cell, cell)), (label_w + c * (cell + pad), y))
        else:
            d.rectangle((label_w + c * (cell + pad), y, label_w + c * (cell + pad) + cell, y + cell), outline=(90, 90, 90))
            d.text((label_w + c * (cell + pad) + 40, y + 50), "fehlt", fill=(120, 120, 120))
sheet.save(out)
print(out)
