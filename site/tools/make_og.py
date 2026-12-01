# -*- coding: utf-8 -*-
"""1200×630 OpenGraph kartları (PIL). Kullanım: py -3.12 -X utf8 site/tools/make_og.py → src/img/og/"""
import os
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); SITE = os.path.normpath(os.path.join(HERE, ".."))
OUT = os.path.join(SITE, "src", "img", "og"); os.makedirs(OUT, exist_ok=True)
def font(size, bold=False):
    for name in (["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]):
        p = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        if os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default()
def lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
DOMAIN = ""  # site domain line at the bottom; empty = not drawn
BLUE, ORANGE, BG, TEXT, SUB = (74, 143, 255), (255, 138, 61), (13, 14, 18), (244, 241, 255), (167, 164, 192)
def card(name, title, subtitle, accent_from=BLUE, accent_to=ORANGE):
    im = Image.new("RGB", (1200, 630), BG); d = ImageDraw.Draw(im)
    for x in range(1200): d.line([(x, 0), (x, 10)], fill=lerp(accent_from, accent_to, x / 1199))
    glow = Image.new("RGB", (1200, 630), BG); gd = ImageDraw.Draw(glow)
    for r in range(420, 0, -6):
        gd.ellipse([1000 - r, 80 - r, 1000 + r, 80 + r], fill=lerp(BG, accent_to, 0.16 * (1 - r / 420)))
    im = Image.blend(im, glow, 0.9); d = ImageDraw.Draw(im)
    logo = os.path.join(SITE, "src", "img", "brand", "axentra", "mark-p2-192.png")   # şirket işareti P2 (kullanıcı kararı 30 Kasım 2026)
    lg = Image.open(logo).convert("RGBA"); lg.thumbnail((72, 72)); im.paste(lg, (80, 70), lg)
    d.text((170, 84), "AXENTRA", fill=SUB, font=font(26, True))
    y = 220
    for line in title.split("\n"):
        d.text((80, y), line, fill=TEXT, font=font(64, True)); y += 78
    d.text((80, y + 10), subtitle, fill=SUB, font=font(30))
    if DOMAIN:
        d.text((80, 540), DOMAIN, fill=SUB, font=font(26))
    im.save(os.path.join(OUT, name + ".png"), optimize=True); print(name)
card("og-axentra", "Integrate. Govern.\nEmpower.", "Enterprise Data & AI Solutions")
card("og-ffengine", "FFEngine", "Airflow-native enterprise data integration", (34, 211, 238), BLUE)
card("og-ffgovernance", "FF Governance", "Operational data governance for Airflow pipelines", (139, 124, 246), BLUE)
card("og-ffcore", "FFCore", "Enterprise AI Agent Platform · AI assistants, under your control", BLUE, ORANGE)
