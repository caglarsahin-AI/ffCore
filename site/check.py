# -*- coding: utf-8 -*-
"""Görsel kontrol: her sayfa × dil × tema × genişlik için headless Chromium karesi ve kontak föyü.
Kullanım: py -3.12 -X utf8 site/check.py  → site/shots/
"""
import os, glob, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(HERE, "dist"); OUT = os.path.join(HERE, "shots")
os.makedirs(OUT, exist_ok=True)
cands = glob.glob(os.path.expanduser(r"~\AppData\Local\ms-playwright\chromium-*\chrome-win64\chrome.exe"))
if not cands: sys.exit("Chromium bulunamadı (ms-playwright)")
CH = sorted(cands)[-1]
PAGES = ["", "engine/", "governance/", "core/", "contact/", "privacy/"]
SIZES = [("desk", "1280,2200"), ("mob", "390,3200")]
for lang in ["", "tr/"]:
    for p in PAGES:
        url = "file:///" + os.path.join(DIST, lang, p, "index.html").replace("\\", "/")
        for name, size in SIZES:
            for theme, flag in [("dark", ["--force-dark-mode"]), ("light", ["?theme=light"])]:
                out = os.path.join(OUT, "%s%s-%s-%s.png" % (lang.strip("/") + "-" if lang else "", (p.strip("/") or "home"), name, theme))
                subprocess.run([CH, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=" + size, "--virtual-time-budget=2500", "--screenshot=" + out, url + (flag[0] if flag and flag[0].startswith("?") else "")] + [f for f in flag if not f.startswith("?")], capture_output=True)
try:
    from PIL import Image
    files = sorted(glob.glob(os.path.join(OUT, "*-desk-dark.png")))
    W, H = 640, 1100
    sheet = Image.new("RGB", (W * 4, H * ((len(files) + 3) // 4)), "black")
    for i, f in enumerate(files):
        im = Image.open(f); im = im.crop((0, 0, im.width, min(im.height, 2200))).resize((W, H))
        sheet.paste(im, ((i % 4) * W, (i // 4) * H))
    sheet.save(os.path.join(OUT, "sheet-desk-dark.png")); print("kontak föyü:", os.path.join(OUT, "sheet-desk-dark.png"))
except ImportError:
    pass
print("kareler:", len(glob.glob(os.path.join(OUT, "*.png"))))
