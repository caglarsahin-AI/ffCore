"""Urun lockup'larinin sozcuk kismini urun rengine boyar (kullanici karari 1 Aralik 2026).

FF isareti (x < 334) dokunulmaz; sozcuk pikselleri (x >= 334) tema basina urun rengini alir,
kenar yumusatma orijinal alfa ve parlakliktan korunur. Renkler site.css cip renkleri:
koyu tema --accent-2 / --cyan / --violet, acik tema ayni degiskenlerin acik tema degerleri.
Calistirma: py -3.12 -X utf8 brand/ff-products-final/recolor_words.py
Girdi: *-lockup-{dark,light}.png (beyaz / #0A192F sozcuklu), cikti ayni ad, site kopyasi dahil.
"""
from pathlib import Path
import shutil
import numpy as np
from PIL import Image

HERE = Path(__file__).parent
SITE = HERE.parents[1] / "site" / "src" / "img" / "brand"
SPLIT = 334  # isaret | sozcuk siniri (ucunde de ayni: isaret 0-326, bosluk, sozcuk 334+)
COLORS = {  # urun: (koyu tema, acik tema)
    "ffcore": ("#FF8A3D", "#e06a1c"),
    "ffengine": ("#22d3ee", "#0e9bb8"),
    "ffgov": ("#8b7cf6", "#6d5bd0"),
}


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def recolor(path, color):
    a = np.array(Image.open(path).convert("RGBA")).astype(np.float32)
    word = a[:, SPLIT:, :]
    lum = word[:, :, :3].max(axis=2)
    # koyu temada sozcuk beyaz (lum ~250), acik temada #0A192F (lum ~47): alfa zaten kenari tasir,
    # parlaklik yalniz beyaz sozcukte ek bilgi verir -> beyazsa alfa*lum/255, degilse alfa
    white = lum.mean() > 128
    alpha = word[:, :, 3] * (np.clip(lum / 250.0, 0, 1) if white else 1.0)
    out = np.zeros_like(word)
    out[:, :, :3] = hex_rgb(color)
    out[:, :, 3] = alpha
    a[:, SPLIT:, :] = out
    Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(path)


for prod, (dark, light) in COLORS.items():
    for theme, color in (("dark", dark), ("light", light)):
        p = HERE / f"{prod}-lockup-{theme}.png"
        recolor(p, color)
        shutil.copy(p, SITE / p.name)
        print("ok", p.name, color)
