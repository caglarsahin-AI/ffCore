# -*- coding: utf-8 -*-
"""Axentra ribbon-A mark: hand-written SVG, palette variants, lockups, PNG renders,
and the palette selection sheet. Usage:

    py -3.12 -X utf8 site/tools/make_axentra.py

Outputs: site/src/img/brand/axentra/  (SVG + PNG, README listed there)
         pazarlama/logo-taslaklari/palet/sheet.html + sheet.png
PNGs are rendered with the Playwright Chromium already on this machine
(headless, transparent default background). No AI image generation, no network.
"""
import glob
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.normpath(os.path.join(HERE, ".."))
OUT = os.path.normpath(os.path.join(SITE, "..", "brand", "axentra"))      # marka kaynağı: tüm paletler
SITE_OUT = os.path.join(SITE, "src", "img", "brand", "axentra")              # siteye yalnız seçilen palet (P2) kopyalanır
SELECTED = ["mark-p2.svg", "mark-p2-64.png", "mark-p2-192.png", "mark-p2-512.png", "lockup-p2-dark-tech-900.png", "lockup-p2-light-tech-900.png",
            "lockup-p2-dark-tech.svg", "lockup-p2-light-tech.svg"]
SHEET_DIR = os.path.normpath(os.path.join(SITE, "..", "pazarlama", "logo-taslaklari", "palet"))
FF_MARK = os.path.join(SITE, "src", "img", "brand", "ff-mark.png")

DARK_BG = "#0A192F"
TEXT_ON_DARK = "#F4F1FF"
TEXT_ON_LIGHT = "#0A192F"
FONT = "Inter, 'Segoe UI', Arial, sans-serif"

# ---------------------------------------------------------------- geometry
# viewBox 0 0 100 100. Leg direction (36, 86); horizontal band width 22.
# Left leg (front, light) rises to a flat crease at y=8; right leg (behind,
# darker) descends from the same crease; cyan triangle is the clipped
# lower-right corner of the right leg.
LEFT = [(4, 90), (40, 8), (62, 8), (24, 98)]           # outer-bottom, outer-top, inner-top, inner-bottom (perp cut)
RIGHT = [(40, 8), (62, 8), (98, 94), (76, 94)]         # inner-top, outer-top, outer-bottom, inner-bottom
TRI = [(77, 94), (98, 94), (85.4, 64)]                 # accent piece


def pts(p):
    return " ".join(f"{x:g},{y:g}" for x, y in p)


# ---------------------------------------------------------------- palettes
# left: (top, bottom) gradient or single; right: (top, bottom) or single; accent.
PALETTES = {
    "p1": dict(name="Referans", left=("#3DB8F7", "#1A46D6"), right=("#0F2FA6", "#1A5FD8"), accent="#46E8F6",
               why="Seçilen görselin kendisi: açık-koyu mavi gradyan, camgöbeği uç; en zengin, ekran için."),
    "p2": dict(name="FF uyumlu", left=("#1E88E5", "#1565C0"), right=("#1565C0", "#0D47A1"), accent="#FF6B00",
               why="FF rozetinin mavisi ve turuncusu; şirket ve ürün ailesi aynı iki renkten konuşur."),
    "p3": dict(name="Lacivert kurumsal", left="#1E88E5", right="#0A192F", right_on_dark="#14305F", accent="#00E5FF",
               why="İki düz renk, gradyan yok; baskı ve kurumsal evrak için sakin. Koyu zeminde sağ bacak #14305F'e açılır."),
    "p4": dict(name="Tek renk mavi", left="#1E6BFF", right="#1446B8", accent="#1E6BFF",
               why="Tek ailenin iki tonu; küçük boyut, tek renk baskı ve nakış için güvenli."),
    "p5": dict(name="Mono", left="#000000", right="#000000", accent="#000000",
               why="Kaşe, faks, filigran; şerit katları ince boşluklarla okunur."),
}


def _fill(defs, gid, spec, top=(0, 0), bottom=(0, 100)):
    """Return a fill reference for a (top,bottom) gradient or a flat colour."""
    if isinstance(spec, tuple):
        defs.append(
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{top[0]}" y1="{top[1]}" x2="{bottom[0]}" y2="{bottom[1]}">'
            f'<stop offset="0" stop-color="{spec[0]}"/><stop offset="1" stop-color="{spec[1]}"/></linearGradient>')
        return f"url(#{gid})"
    return spec


def mark_body(pal, uid, on_dark=False, mono=None):
    """Inner SVG (defs + shapes) for the mark in viewBox 0 0 100 100."""
    defs, shapes = [], []
    if mono:
        left = right = accent = mono
    else:
        left, right, accent = pal["left"], (pal.get("right_on_dark") if on_dark and pal.get("right_on_dark") else pal["right"]), pal["accent"]
    fl = _fill(defs, f"{uid}l", left, (40, 8), (4, 94))
    fr = _fill(defs, f"{uid}r", right, (62, 8), (98, 94))
    if mono:
        # transparent hairline gaps so the fold and the cut stay legible in one colour
        defs.append(
            f'<mask id="{uid}m"><rect width="100" height="100" fill="#fff"/>'
            f'<line x1="62" y1="8" x2="24" y2="98" stroke="#000" stroke-width="3"/>'
            f'<line x1="77" y1="94" x2="85.4" y2="64" stroke="#000" stroke-width="2.4"/></mask>')
        shapes.append(f'<polygon points="{pts(RIGHT)}" fill="{fr}" mask="url(#{uid}m)"/>')
    else:
        shapes.append(f'<polygon points="{pts(RIGHT)}" fill="{fr}"/>')
        # crease shadow: the ribbon turns at the top, right leg darkens under the fold
        defs.append(
            f'<linearGradient id="{uid}s" gradientUnits="userSpaceOnUse" x1="51" y1="8" x2="60" y2="34">'
            f'<stop offset="0" stop-color="#000" stop-opacity=".35"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient>')
        shapes.append(f'<polygon points="40,8 62,8 73,34 51,34.3" fill="url(#{uid}s)"/>')
    shapes.append(f'<polygon points="{pts(TRI)}" fill="{accent}"/>')
    shapes.append(f'<polygon points="{pts(LEFT)}" fill="{fl}"/>')
    return "<defs>" + "".join(defs) + "</defs>" + "".join(shapes)


def mark_svg(pal, uid, on_dark=False, mono=None):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img" aria-label="Axentra">'
            + mark_body(pal, uid, on_dark, mono) + "</svg>")


# ---------------------------------------------------------------- lockups
# Mark 160 high at x=40; "Axentra" 112px/800; "TECHNOLOGY" 33px/400, 23px tracking (user decision 1 Dec 2026:
# company name "Axentra TECHNOLOGY"; the subtitle spans the wordmark width).
# Widths measured with Segoe UI (PIL): Axentra 419, TECHNOLOGY 209 + 9*23 = 416.
MARK_X, MARK_Y, MARK_S = 40, 36, 168
TXT_X = MARK_X + MARK_S + 44
LOCK_W = TXT_X + 419 + 48           # 719 -> round
LOCK_W = 720
LOCK_H = 240


def lockup_svg(pal, uid, on_dark, tech, mono=None):
    text = mono or (TEXT_ON_DARK if on_dark else TEXT_ON_LIGHT)
    body = mark_body(pal, uid, on_dark, mono)
    if tech:
        word_y, sub_y = 142, 196
    else:
        word_y, sub_y = 164, None
    s = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LOCK_W} {LOCK_H}" width="{LOCK_W}" height="{LOCK_H}" role="img" aria-label="Axentra Technology">'
         f'<g transform="translate({MARK_X} {MARK_Y}) scale({MARK_S / 100})">{body}</g>'
         f'<text x="{TXT_X}" y="{word_y}" fill="{text}" font-family="{FONT}" font-weight="800" font-size="112" letter-spacing="-1">Axentra</text>')
    if tech:
        s += (f'<text x="{TXT_X + 2}" y="{sub_y}" fill="{text}" fill-opacity=".86" font-family="{FONT}" font-weight="400" '
              f'font-size="33" letter-spacing="23">TECHNOLOGY</text>')
    return s + "</svg>"


# ---------------------------------------------------------------- render
# chrome-headless-shell renders in ~5 s; full chrome.exe on this machine loads policy
# extensions and waits ~70 s on GCM networking before writing the screenshot.
_PW = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
CHROME = (sorted(glob.glob(os.path.join(_PW, "chromium_headless_shell-*", "chrome-headless-shell-win64", "chrome-headless-shell.exe")))
          or sorted(glob.glob(os.path.join(_PW, "chromium-*", "chrome-win64", "chrome.exe"))))
if not CHROME:
    raise SystemExit("Playwright Chromium not found under %LOCALAPPDATA%/ms-playwright")
CHROME = CHROME[-1]
TMP = tempfile.mkdtemp(prefix="axentra-")


def shot(html_path, out_png, w, h):
    udd = tempfile.mkdtemp(prefix="udd-", dir=TMP)
    cmd = [CHROME, "--headless" if CHROME.endswith("chrome-headless-shell.exe") else "--headless=new",
           "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
           "--disable-extensions", "--disable-background-networking", "--disable-sync", "--disable-component-update",
           f"--user-data-dir={udd}", "--default-background-color=00000000", f"--window-size={w},{h}",
           f"--screenshot={out_png}", "file:///" + html_path.replace("\\", "/")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not os.path.exists(out_png):
        raise RuntimeError(f"chromium failed for {out_png}: {r.stderr[-400:]}")


def render_svg(svg_path, out_png, w, h):
    html = os.path.join(TMP, os.path.basename(out_png) + ".html")
    with open(html, "w", encoding="utf-8", newline="\n") as f:
        f.write(f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;background:transparent}}'
                f'img{{display:block;width:{w}px;height:{h}px}}</style></head><body>'
                f'<img src="file:///{svg_path.replace(chr(92), "/")}"></body></html>')
    shot(html, out_png, w, h)


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")


# ---------------------------------------------------------------- sheet
SHEET_CSS = """
*{box-sizing:border-box}
body{margin:0;width:1600px;background:#F3F4F6;color:#0A192F;font-family:Inter,'Segoe UI',Arial,sans-serif}
header{padding:26px 40px 6px;display:flex;align-items:baseline;gap:18px}
header h1{margin:0;font-size:26px;font-weight:800;letter-spacing:-.5px}
header span{color:#5B6472;font-size:14px}
table{border-collapse:separate;border-spacing:0 14px;margin:0 40px;width:1520px}
th{font-size:12px;font-weight:600;color:#5B6472;text-align:left;padding:0 10px 0;letter-spacing:.06em;text-transform:uppercase}
td{background:#fff;border-top:1px solid #E1E4E8;border-bottom:1px solid #E1E4E8;padding:12px 10px;vertical-align:middle}
td:first-child{border-left:1px solid #E1E4E8;border-radius:10px 0 0 10px}
td:last-child{border-right:1px solid #E1E4E8;border-radius:0 10px 10px 0}
.k{display:inline-block;background:#0A192F;color:#fff;border-radius:4px;padding:2px 7px;font-size:12px;font-weight:700}
.nm{font-weight:700;font-size:15px;margin:6px 0 2px}
.why{font-size:12px;line-height:1.45;color:#2C3440;margin:0}
.lk{border-radius:8px;padding:10px 12px;display:flex;align-items:center;height:104px}
.lk img{width:100%;height:auto;display:block}
.dark{background:#0A192F}.light{background:#fff;border:1px solid #E8EAED}
.fav{display:flex;gap:8px;align-items:center}
.fav span{display:inline-flex;align-items:center;justify-content:center;border-radius:6px}
.fav .fl{background:#fff;border:1px solid #E1E4E8}.fav .fd{background:#0A192F}
.fav img{display:block}
.fam{background:#0A192F;border-radius:8px;height:104px;display:flex;align-items:center;gap:0;padding:0 14px}
.fam .ax{height:76px;width:auto}
.fam .sep{width:1px;height:62px;background:rgba(255,255,255,.22);margin:0 18px}
.fam .ff{height:46px;width:auto}
.fam .prod{color:#F4F1FF;font-weight:700;font-size:14px;line-height:1.5;margin-left:10px;white-space:nowrap}
.fam .prod b{color:#FF8A3D;font-weight:800}
.hex{display:flex;gap:6px;margin-top:8px;flex-wrap:wrap}
.hex i{display:inline-flex;align-items:center;gap:5px;font-style:normal;font-size:11px;color:#2C3440}
.hex i::before{content:"";width:14px;height:14px;border-radius:4px;background:var(--c);border:1px solid #E1E4E8}
footer{padding:4px 40px 28px;font-size:12px;color:#5B6472;line-height:1.5}
"""


def sheet_html():
    rel = "../../../site/src/img/brand/axentra/"
    ff = "../../../site/src/img/brand/ff-mark.png"
    rows = []
    for key, pal in PALETTES.items():
        if key == "p5":
            dark, light = rel + "lockup-p5-white.svg", rel + "lockup-p5-black.svg"
            mk_l, mk_d = rel + "mark-p5-black.svg", rel + "mark-p5-white.svg"
            hexes = ["#000000", "#FFFFFF"]
        else:
            dark, light = rel + f"lockup-{key}-dark-tech.svg", rel + f"lockup-{key}-light-tech.svg"
            mk_l = mk_d = rel + ("mark.svg" if key == "p1" else f"mark-{key}.svg")
            if pal.get("right_on_dark"):
                mk_d = rel + f"mark-{key}-dark.svg"
            hexes = []
            for spec in (pal["left"], pal["right"], pal["accent"]):
                hexes += list(spec) if isinstance(spec, tuple) else [spec]
            if pal.get("right_on_dark"):
                hexes.append(pal["right_on_dark"])
        hexes = list(dict.fromkeys(hexes))
        hx = "".join(f'<i style="--c:{h}">{h}</i>' for h in hexes)
        fav = "".join(
            f'<span class="fl" style="width:{s + 14}px;height:{s + 14}px"><img src="{mk_l}" width="{s}" height="{s}"></span>'
            f'<span class="fd" style="width:{s + 14}px;height:{s + 14}px"><img src="{mk_d}" width="{s}" height="{s}"></span>'
            for s in (16, 32, 64))
        rows.append(f"""<tr>
<td style="width:250px"><span class="k">{key.upper()}</span><div class="nm">{pal['name']}</div><p class="why">{pal['why']}</p><div class="hex">{hx}</div></td>
<td style="width:330px"><div class="lk dark"><img src="{dark}"></div></td>
<td style="width:330px"><div class="lk light"><img src="{light}"></div></td>
<td style="width:280px"><div class="fav">{fav}</div></td>
<td><div class="fam"><img class="ax" src="{dark}"><span class="sep"></span><img class="ff" src="{ff}"><div class="prod"><b>FF</b>Core<br><b>FF</b>Engine<br><b>FF</b> Governance</div></div></td>
</tr>""")
    return f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><title>Axentra palet seçimi</title><style>{SHEET_CSS}</style></head><body>
<header><h1>Axentra — işaret paleti seçimi</h1><span>katlanmış şerit A · elle yazılmış SVG · 5 palet · 30 Kasım 2026</span></header>
<table><thead><tr><th>Palet</th><th>Koyu zemin (altyazılı)</th><th>Açık zemin (altyazılı)</th><th>İşaret 16 / 32 / 64 px</th><th>Aile şeridi</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<footer>Wordmark font'a bağlı (Inter yoksa Segoe UI); seçim sonrası outline'a çevrilecek. Her palette P5 mono ayrıca üretilir. Kaynak: site/src/img/brand/axentra/, betik site/tools/make_axentra.py.</footer>
</body></html>"""


# ---------------------------------------------------------------- main
def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(SHEET_DIR, exist_ok=True)
    jobs = []  # (svg_path, png_path, w, h)

    for key, pal in PALETTES.items():
        if key == "p5":
            for tone, col in (("black", "#000000"), ("white", "#FFFFFF")):
                p = os.path.join(OUT, f"mark-p5-{tone}.svg")
                write(p, mark_svg(pal, f"ax{key}{tone}", mono=col))
                lp = os.path.join(OUT, f"lockup-p5-{tone}.svg")
                write(lp, lockup_svg(pal, f"axl{key}{tone}", on_dark=(tone == "white"), tech=True, mono=col))
                jobs.append((lp, os.path.join(OUT, f"lockup-p5-{tone}-900.png"), 900, 300))
            continue
        name = "mark.svg" if key == "p1" else f"mark-{key}.svg"
        p = os.path.join(OUT, name)
        write(p, mark_svg(pal, f"ax{key}"))
        if pal.get("right_on_dark"):   # P3: navy leg would vanish on the navy background
            write(os.path.join(OUT, f"mark-{key}-dark.svg"), mark_svg(pal, f"ax{key}d", on_dark=True))
        for s in (64, 192, 512):
            jobs.append((p, os.path.join(OUT, f"mark-{key}-{s}.png"), s, s))
        if key == "p1":
            for s in (16, 32, 48):
                jobs.append((p, os.path.join(OUT, f"favicon-{s}.png"), s, s))
        for bg in ("dark", "light"):
            for tech in (False, True):
                suf = "-tech" if tech else ""
                lp = os.path.join(OUT, f"lockup-{key}-{bg}{suf}.svg")
                write(lp, lockup_svg(pal, f"axl{key}{bg}{int(tech)}", on_dark=(bg == "dark"), tech=tech))
                jobs.append((lp, os.path.join(OUT, f"lockup-{key}-{bg}{suf}-900.png"), 900, 300))

    sheet = os.path.join(SHEET_DIR, "sheet.html")
    write(sheet, sheet_html())

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(lambda j: render_svg(*j), jobs))
    shot(sheet, os.path.join(SHEET_DIR, "sheet.png"), 1600, 1040)
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"{len(jobs) + 1} PNG, {len(glob.glob(os.path.join(OUT, '*.svg')))} SVG -> {OUT}")


if __name__ == "__main__":
    main()

# ---------------------------------------------------------------- siteye seçilen palet (P2, kullanıcı kararı 30 Kasım 2026)
import shutil
from PIL import Image as _Image
os.makedirs(SITE_OUT, exist_ok=True)
for _f in SELECTED:
    shutil.copy2(os.path.join(OUT, _f), os.path.join(SITE_OUT, _f))
_src = _Image.open(os.path.join(OUT, "mark-p2-512.png")).convert("RGBA")
for _n in (16, 32, 48, 180):
    _im = _src.copy(); _im.thumbnail((_n, _n), _Image.LANCZOS)
    _c = _Image.new("RGBA", (_n, _n), (0, 0, 0, 0)); _c.paste(_im, ((_n - _im.width) // 2, (_n - _im.height) // 2), _im)
    _c.save(os.path.join(SITE_OUT, "favicon-p2-%d.png" % _n))
print("site kopyası:", SITE_OUT, len(SELECTED) + 4, "dosya")
