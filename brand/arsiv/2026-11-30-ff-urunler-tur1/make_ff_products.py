# -*- coding: utf-8 -*-
"""FF product marks (FFEngine, FF Governance): hand-written SVG concepts, PNG renders
and the selection sheet. Usage (one command regenerates everything):

    py -3.12 -X utf8 brand/ff-products/make_ff_products.py

Outputs: brand/ff-products/            SVG + PNG (192, 512, badge-512)
         pazarlama/logo-taslaklari/ff-urunler/sheet.html + sheet.png
PNGs are rendered with the Playwright Chromium already on this machine (headless,
transparent background). No AI image generation, no network.
"""
import glob
import os

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.normpath(os.path.join(HERE, "..", ".."))
SHEET_DIR = os.path.join(ASSETS, "pazarlama", "logo-taslaklari", "ff-urunler")
FF_MARK = os.path.join(ASSETS, "site", "src", "img", "brand", "ff-mark-512.png")
FFCORE_ICON = os.path.join(ASSETS, "site", "src", "img", "brand", "ffcore-icon-512.png")

# ---------------------------------------------------------------- colours
# Family: the two tones of ff-mark. Product accents: site.css --cyan / --violet
# (dark-theme value as the light stop, light-theme value as the deep stop).
BLUE = ("#1E88E5", "#1565C0")
ORANGE = ("#FF8A3D", "#FF6B00")
CYAN = ("#22D3EE", "#0E9BB8")
VIOLET = ("#8B7CF6", "#6D5BD0")
BADGE_BG = ("#16213A", "#0F1724")      # ffcore-icon background is #0F1724
BADGE_RADIUS = 0.215                   # corner radius / side, measured on ffcore-icon-512.png
DARK_BG = "#0A192F"
LIGHT_BG = "#F4F6FA"

# ---------------------------------------------------------------- letter geometry
# One italic F in local units (top-left at 0,0; y down), slanted by skewX(-14deg)
# (tan = 0.25). Stem 14, top arm 40 x 12, middle arm 22 x 11, rounded outer corner,
# tapered arm ends; same rhythm as ff-mark (left F high, right F lower and in front).
F_PATH = ("M0,50 L0,10 Q0,0 10,0 L40,0 L37,12 L14,12 L14,21 L22,21 L19.5,32 L14,32 "
          "L14,47.5 Z")
LEFT_AT = (26, 18)     # translate of the left F
RIGHT_AT = (49, 34)    # translate of the right F
SKEW = -14


def grad(gid, stops, x1=0, y1=0, x2=0, y2=100):
    return (f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
            f'<stop offset="0" stop-color="{stops[0]}"/><stop offset="1" stop-color="{stops[1]}"/></linearGradient>')


def f_use(at, fill, extra=""):
    return f'<path d="{F_PATH}" transform="translate({at[0]},{at[1]}) skewX({SKEW})" fill="{fill}"{extra}/>'


def letters(lf, rf, s=1.0, dx=0.0, dy=0.0):
    """Both Fs; scaled by s about (50,50) then moved by (dx,dy)."""
    t = f"translate({50 + dx:g},{50 + dy:g}) scale({s:g}) translate(-50,-50)"
    return f'<g transform="{t}">{f_use(LEFT_AT, lf)}{f_use(RIGHT_AT, rf)}</g>', t


def knockout_mask(mid, t, gap=3.4):
    """Mask that hides an accent element where it passes behind the letters (plus a gap)."""
    ko = "".join(f_use(at, "#000", f' stroke="#000" stroke-width="{gap * 2:g}" stroke-linejoin="round"')
                 for at in (LEFT_AT, RIGHT_AT))
    return f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100">' \
           f'<rect width="100" height="100" fill="#fff"/><g transform="{t}">{ko}</g></mask>'


# ---------------------------------------------------------------- concepts
# Each returns (defs, body) given fills for left F, right F, element.
def engine_a(uid, lf, rf, el):
    """Streams: two flow lines trail into the left F at its arm heights."""
    g, t = letters(lf, rf, s=0.92, dx=6)
    # arm centres in letter space: top 24, middle 44.5 -> mapped through s about 50
    def y(v): return 50 + (v - 50) * 0.92
    body = (f'<rect x="3" y="{y(24) - 3.6:.2f}" width="22" height="7.2" rx="3.6" fill="{el}"/>'
            f'<rect x="9" y="{y(44.5) - 3.6:.2f}" width="12" height="7.2" rx="3.6" fill="{el}"/>' + g)
    return "", body


def engine_b(uid, lf, rf, el):
    """Pipeline: one band runs through both letters at the right F's middle-arm height."""
    t = "translate(50,50) scale(1) translate(-50,-50)"
    ko = f_use(RIGHT_AT, "#000", ' stroke="#000" stroke-width="6.8" stroke-linejoin="round"')
    defs = (f'<mask id="{uid}m" maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100">'
            f'<rect width="100" height="100" fill="#fff"/>{ko}</mask>')
    # left F, then the band (crossing in front of it), then the right F with a gap around it
    body = (f'<g transform="{t}">{f_use(LEFT_AT, lf)}'
            f'<rect x="3" y="56.1" width="94" height="8.8" rx="4.4" fill="{el}" mask="url(#{uid}m)"/>'
            f'{f_use(RIGHT_AT, rf)}</g>')
    return defs, body


def engine_c(uid, lf, rf, el):
    """Tasks: each top arm ends in a node, the two nodes linked like a DAG edge."""
    g, t = letters(lf, rf, s=0.9, dx=-7)
    def p(x, yv): return 50 - 7 + (x - 50) * 0.9, 50 + (yv - 50) * 0.9
    n1 = p(73, 24)
    n2 = p(95.5, 40)
    body = (g + f'<line x1="{n1[0]:.2f}" y1="{n1[1]:.2f}" x2="{n2[0]:.2f}" y2="{n2[1]:.2f}" stroke="{el}" stroke-width="4.2" stroke-linecap="round"/>'
            f'<circle cx="{n1[0]:.2f}" cy="{n1[1]:.2f}" r="6.4" fill="{el}"/>'
            f'<circle cx="{n2[0]:.2f}" cy="{n2[1]:.2f}" r="6.4" fill="{el}"/>')
    return "", body


def gov_a(uid, lf, rf, el):
    """Ring: one thin ring holds both letters in view."""
    g, t = letters(lf, rf, s=0.74, dx=1)
    return "", f'<circle cx="50" cy="50" r="44.5" fill="none" stroke="{el}" stroke-width="6"/>' + g


def gov_b(uid, lf, rf, el):
    """Frame: four corner brackets square the letters into a checked field."""
    g, t = letters(lf, rf, s=0.8, dx=1)
    a, lo, hi = 17, 6, 94
    d = (f"M{lo},{lo + a} V{lo} H{lo + a} M{hi - a},{lo} H{hi} V{lo + a} "
         f"M{hi},{hi - a} V{hi} H{hi - a} M{lo + a},{hi} H{lo} V{hi - a}")
    return "", f'<path d="{d}" fill="none" stroke="{el}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>' + g


def gov_c(uid, lf, rf, el):
    """Status: a run-status dot sits in the open corner of the right F."""
    g, t = letters(lf, rf, s=0.94, dx=-3)
    return "", g + f'<circle cx="80" cy="76" r="8.5" fill="{el}"/>'


PRODUCTS = {
    "ffengine": dict(name="FFEngine", accent=CYAN, concepts={
        "a": (engine_a, "Akış çizgileri", "Sol F'nin iki koluna aynı yükseklikte iki akış çizgisi girer: veri harfin içinden akıyor."),
        "b": (engine_b, "Boru hattı", "Tek bir şerit iki harfin içinden boydan boya geçer ve sağ F'nin orta koluyla birleşir: hat."),
        "c": (engine_c, "Görev düğümleri", "İki üst kol birer düğümde biter, düğümler bir kenarla bağlanır: Airflow DAG'ındaki görev zinciri."),
    }),
    "ffgovernance": dict(name="FF Governance", accent=VIOLET, concepts={
        "a": (gov_a, "Halka", "İnce bir halka iki harfi tek çerçevede tutar: tüm hat görünür alanda."),
        "b": (gov_b, "Köşe çerçevesi", "Dört köşe parantezi harfleri hizalı, kontrol edilmiş bir alana oturtur."),
        "c": (gov_c, "Durum noktası", "Sağ F'nin açık köşesinde tek bir durum noktası: her çalışmanın durumu bir bakışta."),
    }),
}

VARIANTS = {
    # family: blue + orange letters, element in orange (Engine) / blue (Governance)
    # accent: blue left F (family constant), right F + element carry the product colour
    "family": "aile paleti",
    "accent": "ürün rengi",
}


def build_svg(prod, key, variant):
    p = PRODUCTS[prod]
    fn = p["concepts"][key][0]
    uid = f"{prod[2:5]}{key}{variant[0]}"
    defs = [grad(f"{uid}l", BLUE, 40, 18, 14, 68), grad(f"{uid}r", ORANGE, 60, 32, 36, 82),
            grad(f"{uid}x", p["accent"], 50, 0, 50, 100), grad(f"{uid}o", ORANGE, 50, 0, 50, 100),
            grad(f"{uid}b", BLUE, 50, 0, 50, 100)]
    lf = f"url(#{uid}l)"
    if variant == "family":
        rf = f"url(#{uid}r)"
        el = f"url(#{uid}o)" if prod == "ffengine" else f"url(#{uid}b)"
    else:
        defs.append(grad(f"{uid}a", p["accent"], 60, 32, 36, 82))
        rf = f"url(#{uid}a)"
        el = f"url(#{uid}x)"
    d2, body = fn(uid, lf, rf, el)
    # a stroke/line with a userSpace gradient on a zero-height bbox is fine; fills use userSpace too
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img" aria-label="{p["name"]}">'
            f'<defs>{"".join(defs)}{d2}</defs>{body}</svg>')


def badge_svg(inner_svg, uid):
    """Dark rounded-square badge (ffcore-icon proportions) with the mark at 70 %."""
    r = BADGE_RADIUS * 100
    inner = inner_svg.split(">", 1)[1].rsplit("</svg>", 1)[0]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img">'
            f'<defs>{grad(uid + "bg", BADGE_BG, 50, 0, 50, 100)}</defs>'
            f'<rect width="100" height="100" rx="{r:g}" fill="url(#{uid}bg)"/>'
            f'<rect x=".6" y=".6" width="98.8" height="98.8" rx="{r - .6:g}" fill="none" stroke="#FFFFFF" stroke-opacity=".08" stroke-width="1.2"/>'
            f'<g transform="translate(15,15) scale(.7)">{inner}</g></svg>')


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")


def uri(path):
    return "file:///" + path.replace("\\", "/")


# ---------------------------------------------------------------- sheet
SHEET_CSS = """
*{box-sizing:border-box}html,body{margin:0}
body{width:1600px;font-family:Inter,'Segoe UI',Arial,sans-serif;background:#E9EDF3;color:#0A192F;padding:36px 40px}
h1{font-size:26px;margin:0 0 4px}p.lead{margin:0 0 26px;color:#4a5a73;font-size:15px}
h2{font-size:21px;margin:30px 0 12px;display:flex;align-items:center;gap:10px}
h2 i{display:inline-block;width:14px;height:14px;border-radius:4px}
.row{display:grid;grid-template-columns:230px 1fr 1fr 330px;gap:12px;margin-bottom:12px}
.cap{background:#fff;border-radius:12px;padding:16px}
.cap b{display:block;font-size:17px;margin-bottom:6px}.cap span{font-size:13.5px;color:#4a5a73;line-height:1.45}
.cap em{display:block;font-style:normal;font-family:Consolas,monospace;font-size:12px;color:#6f7f99;margin-top:8px}
.pan{border-radius:12px;padding:14px;display:flex;align-items:center;justify-content:space-around}
.pan.l{background:#F4F6FA;border:1px solid #d5dce7}.pan.d{background:#0A192F}
.big{width:132px;height:132px}.sm{display:flex;flex-direction:column;gap:10px;align-items:center}
.sm img{width:32px;height:32px}
.fam{background:#fff;border-radius:12px;padding:12px;display:grid;grid-template-columns:repeat(4,1fr);align-items:center;justify-items:center;gap:4px}
.fam img{width:64px;height:64px}.fam small{grid-column:span 4;font-size:11.5px;color:#6f7f99}
.tag{font-size:11px;color:#8a97ab;text-align:center;margin-top:4px}.d .tag{color:#6f7f99}
.cell{display:flex;flex-direction:column;align-items:center}
"""


def sheet_html(rel):
    out = ['<!doctype html><html><head><meta charset="utf-8"><title>FF product marks</title>'
           f'<style>{SHEET_CSS}</style></head><body>'
           '<h1>FFEngine ve FF Governance: logo konseptleri</h1>'
           '<p class="lead">Her satır: açık zemin, koyu zemin (büyük + 32 px), aile yan yana (ff-mark, FFCore ikonu, '
           'rozet aile paleti, rozet ürün rengi). Sol F aile mavisi sabit; ürün rengi varyantında sağ F ve öğe ürün rengini taşır.</p>']
    for prod, p in PRODUCTS.items():
        out.append(f'<h2><i style="background:{p["accent"][1]}"></i>{p["name"]}</h2>')
        for key, (_, title, idea) in p["concepts"].items():
            base = f"{prod}-{key}"
            fam, acc = rel(f"{base}.svg"), rel(f"{base}-accent.svg")
            pans = []
            for cls in ("l", "d"):
                pans.append(
                    f'<div class="pan {cls}"><div class="cell"><img class="big" src="{fam}"><div class="tag">aile</div></div>'
                    f'<div class="cell"><img class="big" src="{acc}"><div class="tag">ürün rengi</div></div>'
                    f'<div class="sm"><img src="{fam}"><img src="{acc}"><img src="{rel(base + "-badge-512.png")}">'
                    f'<img src="{rel(base + "-accent-badge-512.png")}"><div class="tag">32 px</div></div></div>')
            out.append(
                f'<div class="row"><div class="cap"><b>{key.upper()} · {title}</b><span>{idea}</span><em>{base}.svg</em></div>'
                + "".join(pans)
                + f'<div class="fam"><img src="{rel_ff_mark}"><img src="{rel_ffcore}">'
                  f'<img src="{rel(base + "-badge-512.png")}"><img src="{rel(base + "-accent-badge-512.png")}">'
                  f'<small>ff-mark · FFCore · rozet aile · rozet ürün rengi</small></div></div>')
    out.append("</body></html>")
    return "".join(out)


def main():
    os.makedirs(SHEET_DIR, exist_ok=True)
    jobs = []  # (svg_text, png_path, size)
    for prod, p in PRODUCTS.items():
        for key in p["concepts"]:
            for variant in VARIANTS:
                base = f"{prod}-{key}" + ("" if variant == "family" else "-accent")
                svg = build_svg(prod, key, variant)
                write(os.path.join(HERE, base + ".svg"), svg)
                for size in (192, 512):
                    jobs.append((svg, os.path.join(HERE, f"{base}-{size}.png"), size))
                jobs.append((badge_svg(svg, f"bd{prod[2:5]}{key}{variant[0]}"), os.path.join(HERE, f"{base}-badge-512.png"), 512))

    global rel_ff_mark, rel_ffcore
    rel_ff_mark = os.path.relpath(FF_MARK, SHEET_DIR).replace("\\", "/")
    rel_ffcore = os.path.relpath(FFCORE_ICON, SHEET_DIR).replace("\\", "/")
    rel_brand = os.path.relpath(HERE, SHEET_DIR).replace("\\", "/")
    sheet_path = os.path.join(SHEET_DIR, "sheet.html")
    write(sheet_path, sheet_html(lambda f: f"{rel_brand}/{f}"))

    pw_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
    shell = sorted(glob.glob(os.path.join(pw_dir, "chromium_headless_shell-*", "chrome-headless-shell-win64", "chrome-headless-shell.exe")))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shell[-1] if shell else None,
                                     args=["--disable-background-networking", "--disable-component-update"])
        page = browser.new_page()
        for svg, png, size in jobs:
            page.set_viewport_size({"width": size, "height": size})
            page.set_content(f'<html><body style="margin:0;background:transparent">'
                             f'<div style="width:{size}px;height:{size}px">{svg.replace("<svg ", f"<svg width=\"{size}\" height=\"{size}\" ", 1)}</div></body></html>')
            page.screenshot(path=png, omit_background=True, clip={"x": 0, "y": 0, "width": size, "height": size})
        page.set_viewport_size({"width": 1600, "height": 900})
        page.goto(uri(sheet_path))
        page.wait_for_load_state("load")
        page.screenshot(path=os.path.join(SHEET_DIR, "sheet.png"), full_page=True)
        browser.close()
    print(f"{len(jobs)} PNG + sheet -> {SHEET_DIR}")


rel_ff_mark = rel_ffcore = ""

if __name__ == "__main__":
    main()
