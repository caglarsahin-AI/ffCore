"""Uc urun lockup'inin sozcuk kismini tek fontla yeniden yazar: Poppins SemiBold Italic (kullanici karari 1 Aralik 2026).

Neden: kullanicinin verdigi raster gorselde Engine ve Gov farkli olcekteydi, Core ise o harflerden elle birlestirilmisti;
uc sozcuk ayni font ve olcude degildi. Bindirme denemesi (scratchpad, 1 Aralik 2026) mevcut Engine sozcugunun
Poppins SemiBold Italic ile genislik/yukseklik olarak +-2 px ortustugunu gosterdi; font bu secildi.
Font: brand/fonts/poppins/Poppins-SemiBoldItalic.ttf (Google Fonts, github.com/google/fonts/ofl/poppins, SIL OFL 1.1).

Olcu: buyuk harf yuksekligi 114 px (eski Core ile ayni), buyuk harf ustu y=72, lockup yuksekligi 268, aile isareti
ff-mark-512 230 px, isaret-sozcuk boslugu 26 (compose_with_family_mark.py ile ayni duzen). Renkler recolor_words.py ile ayni.
Cikti: ff{core,engine,gov}-lockup-{dark,light}.png (burada + site/src/img/brand kopyasi).
Calistirma: py -3.12 -X utf8 brand/ff-products-final/render_words_poppins.py
"""
from pathlib import Path
import shutil
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
SITE = HERE.parents[1] / "site" / "src" / "img" / "brand"
FONT = HERE.parents[1] / "brand" / "fonts" / "poppins" / "Poppins-SemiBoldItalic.ttf"
H, MARK_H, GAP, CAP, CAP_TOP = 268, 230, 26, 114, 72
WORDS = {"ffcore": "Core", "ffengine": "Engine", "ffgov": "Gov"}
COLORS = {  # urun: (koyu tema, acik tema) — site.css cip renkleri
    "ffcore": ("#FF8A3D", "#e06a1c"),
    "ffengine": ("#22d3ee", "#0e9bb8"),
    "ffgov": ("#8b7cf6", "#6d5bd0"),
}


def font_for_cap(cap):
    """'E' harfinin yuksekligi cap olan en kucuk punto."""
    for size in range(60, 400):
        f = ImageFont.truetype(str(FONT), size)
        l, t, r, b = f.getbbox("E")
        if b - t >= cap:
            return f, t
    raise SystemExit("cap bulunamadi")


def word_image(font, cap_offset, text, color):
    im = Image.new("RGBA", (1600, H), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((40, CAP_TOP - cap_offset), text, font=font, fill=color)
    bb = im.getbbox()
    return im.crop((bb[0], 0, bb[2], H))  # yatay sikilastir, dikey satirlari koru


mark = Image.open(SITE / "ff-mark-512.png").convert("RGBA")
mark = mark.crop(mark.getbbox())
mark = mark.resize((round(mark.width * MARK_H / mark.height), MARK_H), Image.LANCZOS)
font, cap_offset = font_for_cap(CAP)
print("font", FONT.name, font.size, "px; cap", CAP)

for prod, text in WORDS.items():
    for theme, color in zip(("dark", "light"), COLORS[prod]):
        word = word_image(font, cap_offset, text, color)
        out = Image.new("RGBA", (mark.width + GAP + word.width + 8, H), (0, 0, 0, 0))
        out.alpha_composite(mark, (0, (H - MARK_H) // 2))
        out.alpha_composite(word, (mark.width + GAP, 0))
        p = HERE / f"{prod}-lockup-{theme}.png"
        out.save(p); shutil.copy(p, SITE / p.name); print("ok", p.name, out.size)
