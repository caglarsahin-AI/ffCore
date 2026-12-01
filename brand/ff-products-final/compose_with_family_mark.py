"""Lockup'lari sitedeki FF aile rozetiyle (ff-mark-512, mavi-turuncu) yeniden kurar (kullanici karari 1 Aralik 2026).

Girdi: *-lockup-{dark,light}.png (sozcuk kismi x >= 334, recolor_words.py ile boyanmis); ChatGPT'nin mavi FF isareti atilir,
yerine ff-mark-512.png glyph'i (seffaf) 230 px yuksekliginde konur; sozcuk satirlari aynen tasinir (ortak taban cizgisi).
Cikti: ayni dosyalar (268 px yukseklik) + site kopyasi; ff*-mark*.png artik aile rozetinin kopyasi.
Calistirma: py -3.12 -X utf8 brand/ff-products-final/compose_with_family_mark.py
"""
from pathlib import Path
import shutil
import numpy as np
from PIL import Image

HERE = Path(__file__).parent
SITE = HERE.parents[1] / "site" / "src" / "img" / "brand"
SPLIT, H, MARK_H, GAP = 334, 268, 230, 26

mark = Image.open(SITE / "ff-mark-512.png").convert("RGBA")
mark = mark.crop(mark.getbbox())
mark = mark.resize((round(mark.width * MARK_H / mark.height), MARK_H), Image.LANCZOS)

for prod in ("ffcore", "ffengine", "ffgov"):
    for theme in ("dark", "light"):
        p = HERE / f"{prod}-lockup-{theme}.png"
        src = Image.open(p).convert("RGBA")
        word = src.crop((SPLIT, 0, src.width, H))
        bb = word.getbbox(); word = word.crop((bb[0], 0, bb[2], H))  # yatay sikilastir, dikey satirlari koru
        out = Image.new("RGBA", (mark.width + GAP + word.width + 8, H), (0, 0, 0, 0))
        out.alpha_composite(mark, (0, (H - MARK_H) // 2))
        out.alpha_composite(word, (mark.width + GAP, 0))
        out.save(p); shutil.copy(p, SITE / p.name); print("ok", p.name, out.size)
    for name, size in ((f"{prod}-mark.png", 256), (f"{prod}-mark-512.png", 512)):
        sq = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        m = Image.open(SITE / "ff-mark-512.png").convert("RGBA"); m = m.crop(m.getbbox())
        s = round(size * 0.8); m = m.resize((s, round(m.height * s / m.width)), Image.LANCZOS)
        sq.alpha_composite(m, ((size - m.width) // 2, (size - m.height) // 2)); sq.save(HERE / name)
