# -*- coding: utf-8 -*-
"""FF product marks, round 2 (FFEngine, FF Governance): the letterforms themselves
carry the product idea (no bolted-on elements). Hand-written SVG, PNG renders and
the selection sheet. Usage (one command regenerates everything):

    py -3.12 -X utf8 brand/ff-products-v2/make_ff_products_v2.py

Outputs: brand/ff-products-v2/                SVG + PNG (192, 512, badge-512)
         pazarlama/logo-taslaklari/ff-urunler-v2/sheet.html + sheet.png
PNGs are rendered with the Playwright Chromium already on this machine (headless,
transparent background). No AI image generation, no network.

Each concept is drawn in its own local coordinate system (left F's top-left at 0,0,
y down, un-slanted). The script slants it (skewX -14, the family italic), measures
the rendered bounding box once, and fits it into the 100 x 100 viewBox (FIT units
wide, centred). Letters only; no text anywhere in the marks.
"""
import glob
import io
import os

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.normpath(os.path.join(HERE, "..", ".."))
SHEET_DIR = os.path.join(ASSETS, "pazarlama", "logo-taslaklari", "ff-urunler-v2")
FF_MARK = os.path.join(ASSETS, "site", "src", "img", "brand", "ff-mark-512.png")
FFCORE_ICON = os.path.join(ASSETS, "site", "src", "img", "brand", "ffcore-icon-512.png")

# ---------------------------------------------------------------- colours
# Family: the two tones of ff-mark. Product accents: site.css --cyan / --violet
# (dark-theme value as the light stop, light-theme value as the deep stop).
BLUE = ("#1E88E5", "#1565C0")
ORANGE = ("#FF8A3D", "#FF6B00")
CYAN = ("#22D3EE", "#0E9BB8")
VIOLET = ("#8B7CF6", "#6D5BD0")
BADGE_BG = "#0F1724"                   # ffcore-icon background
BADGE_RADIUS = 0.215                   # corner radius / side, measured on ffcore-icon-512.png
DARK_BG = "#0A192F"
LIGHT_BG = "#F4F6FA"

SKEW = -14          # family italic
FIT = 86            # mark width/height inside the 100 viewBox (ff-mark fills about the same)
MIN_STROKE = 6      # thinnest feature in viewBox units (~1.9 px at 32 px)


# ---------------------------------------------------------------- primitives (local coords)
def fpath(sw=14, sh=50, tw=40, th=12, mw=22, mh=11, my=21, r=10, tp=3, bt=2.5, mid=True):
    """Family F: stem sw x sh, top arm tw x th, middle arm mw x mh at y=my, rounded
    outer corner r, tapered arm tips (tp) and a slightly tapered stem foot (bt).
    r=tp=bt=0 gives the square 'ledger' F."""
    d = [f"M0,{sh}", f"L0,{r}", f"Q0,0 {r},0" if r else "", f"L{tw},0", f"L{tw - tp},{th}", f"L{sw},{th}"]
    if mid:
        d += [f"L{sw},{my}", f"L{mw},{my}", f"L{mw - tp * mh / th:.1f},{my + mh}", f"L{sw},{my + mh}"]
    d += [f"L{sw},{sh - bt}", "Z"]
    return " ".join(x for x in d if x)


def P(d, fill, extra=""):
    return f'<path d="{d}" fill="{fill}"{extra}/>'


def at(x, y, inner):
    return f'<g transform="translate({x:g},{y:g})">{inner}</g>'


def grad(gid, stops, x1, y1, x2, y2):
    return (f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}">'
            f'<stop offset="0" stop-color="{stops[0]}"/><stop offset="1" stop-color="{stops[1]}"/></linearGradient>')


def mix(a, b, t):
    """Tint between two hex colours (used only to continue a gradient seamlessly)."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb))


def mask(mid, black, box=(-60, -60, 320, 320)):
    x, y, w, h = box
    return (f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="{x}" y="{y}" width="{w}" height="{h}">'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff"/>{black}</mask>')


# ---------------------------------------------------------------- concepts
# Each returns (defs, body) in local coordinates for colour stops L (left F) and R
# (right F / product colour). uid prefixes gradient and mask ids.

def engine_a(uid, L, R):
    """Hand-off: the left F's middle arm IS the right F's top arm, one continuous bar."""
    dx, dy = 23, 21
    # the bar leaves the stem at x=14 in the stem's colour at that height, then turns to R
    defs = (grad(uid + "l", L, 0, 0, 0, 50) + grad(uid + "r", R, 0, dy, 0, dy + 50)
            + grad(uid + "h", (mix(L[0], L[1], (dy + 6) / 50), R[1]), 14, 0, 40, 0))
    left = P(fpath(mid=False), f"url(#{uid}l)")
    bar = P(f"M14,{dy} L{dx + 40},{dy} L{dx + 37},{dy + 12} L14,{dy + 12} Z", f"url(#{uid}h)")
    right = P(f"M{dx},{dy + 50} L{dx},{dy} L{dx + 14},{dy} L{dx + 14},{dy + 21} L{dx + 22},{dy + 21} "
              f"L{dx + 19.5},{dy + 32} L{dx + 14},{dy + 32} L{dx + 14},{dy + 47.5} Z", f"url(#{uid}r)")
    return defs, left + bar + right


def engine_b(uid, L, R):
    """Channel: a heavy F with an open negative channel running in at the middle arm's
    tip, into the stem and out at the foot; the top arm stays solid so the F silhouette
    holds at 32 px. The letter is the pipe."""
    dx, dy = 36, 22
    heavy = dict(sw=20, sh=56, tw=44, th=16, mw=30, mh=19, my=27, r=12, tp=3, bt=3)
    chan = '<path d="M38,36.5 H18 Q10,36.5 10,44.5 V64" fill="none" stroke="#000" stroke-width="6.5"/>'
    # the mask is in each path's own user space, so one mask serves both letters
    # gradients and masks live in the referencing path's user space: inside at() that is letter-local
    defs = grad(uid + "l", L, 0, 0, 0, 56) + grad(uid + "r", R, 0, 0, 0, 56) + mask(uid + "m", chan)
    left = P(fpath(**heavy), f"url(#{uid}l)", f' mask="url(#{uid}m)"')
    right = at(dx, dy, P(fpath(**heavy), f"url(#{uid}r)", f' mask="url(#{uid}m)"'))
    return defs, left + right


def engine_c(uid, L, R):
    """Loop: the right F's stem runs down, turns under the left F and back up into
    it: one ribbon, the two letters are stations on the same line."""
    dx, dy, yb = 26, 16, 64
    cx = (14 + dx) / 2          # 20: centre of the U
    ro, ri = cx, cx - 14        # outer 20, inner 6
    # the U turns from the left stem's foot colour to R across the bend (x 12 -> 28)
    defs = grad(uid + "l", L, 0, 0, 0, yb) + grad(uid + "u", (L[1], R[1]), 12, 0, 28, 0) + grad(uid + "r", R, 0, 0, 0, yb + ro - dy)
    left = P(fpath(sh=yb, bt=0), f"url(#{uid}l)")
    u = P(f"M0,{yb} A{ro},{ro} 0 0 0 {2 * cx},{yb} L{dx},{yb} A{ri},{ri} 0 0 1 14,{yb} Z", f"url(#{uid}u)")
    right = at(dx, dy, P(fpath(sh=yb - dy, bt=0), f"url(#{uid}r)"))
    return defs, left + u + right


def engine_d(uid, L, R):
    """Branching stream: monoline F; the top arm is the stem folding over, the middle
    arm peels off the stem on a curve, like a stream splitting from a channel."""
    w, dx, dy = 11, 34, 18
    sty = f'fill="none" stroke-width="{w}" stroke-linecap="round"'
    def f(col):
        return (f'<path d="M5.5,58 V14 Q5.5,5.5 14,5.5 H42" {sty} stroke="{col}"/>'
                f'<path d="M5.5,20 Q5.5,30 14,30 H24" {sty} stroke="{col}"/>')
    defs = grad(uid + "l", L, 0, 0, 0, 60) + grad(uid + "r", R, 0, 0, 0, 60)
    return defs, f(f"url(#{uid}l)") + at(dx, dy, f(f"url(#{uid}r)"))


def gov_a(uid, L, R):
    """Ledger: square-cut F, both arms equal and measured, both letters on one
    20-unit row grid: the right F's top arm shares the left F's middle row."""
    dx, dy = 38, 20
    sq = dict(sw=12, sh=50, tw=32, th=10, mw=32, mh=10, my=20, r=0, tp=0, bt=0)
    defs = grad(uid + "l", L, 0, 0, 0, 50) + grad(uid + "r", R, 0, 0, 0, 50)
    return defs, P(fpath(**sq), f"url(#{uid}l)") + at(dx, dy, P(fpath(**sq), f"url(#{uid}r)"))


def gov_b(uid, L, R):
    """Mirror: the second F is the first turned 180 degrees; together they close a
    point-symmetric frame of two letters, nothing added."""
    W, H = 63, 64
    f = fpath(sw=13, sh=56, tw=42, th=12, mw=26, mh=11, my=20)
    defs = grad(uid + "l", L, 0, 0, 0, 56) + grad(uid + "r", R, 0, 0, 0, 56)
    return defs, P(f, f"url(#{uid}l)") + f'<g transform="translate({W},{H}) rotate(180)">{P(f, f"url(#{uid}r)")}</g>'


def gov_c(uid, L, R):
    """Lineage: the right F grows out of the left F's stem; its stem bends down and
    joins the trunk, parent and child in one line of descent."""
    dx, dy = 32, 18          # 10 units clear of the left F's middle arm so the two do not fuse
    # "b" (global) and "r" (letter-local) are the same gradient: stem colour continues into the branch
    defs = grad(uid + "l", L, 0, 0, 0, 80) + grad(uid + "b", R, 0, dy, 0, dy + 55) + grad(uid + "r", R, 0, 0, 0, 55)
    branch = (f'<path d="M{dx + 7},{dy} V44 Q{dx + 7},66 7,66" fill="none" stroke="url(#{uid}b)" stroke-width="14"/>')
    right = at(dx, dy, P(fpath(sh=26, bt=0), f"url(#{uid}r)"))
    left = P(fpath(sh=80), f"url(#{uid}l)")
    return defs, branch + right + left


def gov_d(uid, L, R):
    """Layers: the left F sits in front for once and one row-pitch above the right;
    the four arms stack as four equal, evenly spaced layers."""
    dx, dy, p, t = 24, 18, 18, 9
    sq = dict(sw=10, sh=4 * p - 2, tw=44, th=t, mw=44, mh=t, my=2 * p, r=0, tp=0, bt=0)
    defs = grad(uid + "l", L, 0, 0, 0, 4 * p) + grad(uid + "r", R, 0, 0, 0, 4 * p)
    return defs, at(dx, dy, P(fpath(**sq), f"url(#{uid}r)")) + P(fpath(**sq), f"url(#{uid}l)")


PRODUCTS = {
    "ffengine": dict(name="FFEngine", accent=CYAN, concepts={
        "a": (engine_a, "Aktarma", "Sol F'nin orta kolu kesintisiz tek şerit olarak sağ F'nin üst kolu olur: bir akış, iki aşama."),
        "b": (engine_b, "Kanal", "Ağır F'nin içinden açık bir negatif kanal geçer: orta kol ucundan girer, gövdeden iner, ayaktan çıkar; harf borunun kendisi."),
        "c": (engine_c, "Döngü", "Sağ F'nin gövdesi aşağı iner, sol F'nin altından dönüp onun gövdesi olur: tek şerit, iki durak."),
        "d": (engine_d, "Dallanan akış", "Tek kalınlıkta şerit F: üst kol gövdenin kıvrılıp devamı, orta kol gövdeden kavisle ayrılan kol; akış dallanıyor."),
    }),
    "ffgovernance": dict(name="FF Governance", accent=VIOLET, concepts={
        "a": (gov_a, "Defter", "Köşeli kesim, iki kol eşit ve ölçülü; iki harf aynı 20 birimlik satır ızgarasında, sağ F'nin üst kolu sol F'nin orta satırını paylaşır."),
        "b": (gov_b, "Ayna", "İkinci F birincinin 180° dönmüşü; iki harf eklemesiz, kapalı ve nokta simetrik bir çerçeve kurar."),
        "c": (gov_c, "Soyağacı", "Sağ F sol F'nin gövdesinden çıkar: gövdesi kavisle iner ve ana gövdeye bağlanır; ebeveyn ve çocuk tek soy hattında."),
        "d": (gov_d, "Katmanlar", "Sol F bu kez önde ve bir satır yukarıda; dört kol eşit aralıklı dört katman olarak üst üste durur."),
    }),
}

VARIANTS = {"family": "aile paleti", "accent": "ürün rengi"}


# ---------------------------------------------------------------- SVG assembly
def concept_parts(prod, key, variant):
    p = PRODUCTS[prod]
    fn = p["concepts"][key][0]
    uid = f"{prod[2:5]}{key}{variant[0]}"
    R = ORANGE if variant == "family" else p["accent"]
    return fn(uid, BLUE, R)


def wrap(defs, body, transform, size=None, viewbox="0 0 100 100", label=""):
    wh = f' width="{size}" height="{size}"' if size else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}"{wh} role="img" aria-label="{label}">'
            f'<defs>{defs}</defs><g transform="{transform}">{body}</g></svg>')


def probe_svg(defs, body):
    """Un-fitted render used to measure the slanted drawing's bounding box."""
    return wrap(defs, body, f"skewX({SKEW})", size=800, viewbox="-150 -150 400 400")


def fit_transform(bbox):
    """Scale + translate that puts the local bbox (slanted) centred in the viewBox at FIT units."""
    x0, y0, x1, y1 = bbox
    s = FIT / max(x1 - x0, y1 - y0)
    tx = 50 - s * (x0 + x1) / 2
    ty = 50 - s * (y0 + y1) / 2
    return f"translate({tx:.3f},{ty:.3f}) scale({s:.4f}) skewX({SKEW})"


def badge_svg(mark_svg, uid):
    """Dark rounded-square badge (ffcore-icon proportions, flat #0F1724) with the mark at 70 %."""
    r = BADGE_RADIUS * 100
    inner = mark_svg.split(">", 1)[1].rsplit("</svg>", 1)[0]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img">'
            f'<rect width="100" height="100" rx="{r:g}" fill="{BADGE_BG}"/>'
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


def sheet_html(rel, rel_ff_mark, rel_ffcore):
    out = ['<!doctype html><html><head><meta charset="utf-8"><title>FF product marks v2</title>'
           f'<style>{SHEET_CSS}</style></head><body>'
           '<h1>FFEngine ve FF Governance: logo konseptleri, 2. tur</h1>'
           '<p class="lead">Bu turda öğe eklenmedi; F harflerinin gövdesi, kolları, negatif alanı ya da iki F\'nin ilişkisi fikri taşır. '
           'Her satır: açık zemin, koyu zemin (büyük + 32 px), aile yan yana (ff-mark, FFCore ikonu, rozet aile paleti, rozet ürün rengi). '
           'Sol F aile mavisi sabit; ürün rengi varyantında sağ F ürün rengini taşır.</p>']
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


# ---------------------------------------------------------------- main
def alpha_bbox(png_bytes):
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    return im.getbbox() if im.getchannel("A").getbbox() is None else im.getchannel("A").getbbox()


def render(page, svg, size):
    page.set_viewport_size({"width": size, "height": size})
    page.set_content(f'<html><body style="margin:0;background:transparent">'
                     f'<div style="width:{size}px;height:{size}px">{svg.replace("<svg ", f"<svg width=\"{size}\" height=\"{size}\" ", 1)}</div></body></html>')
    return page.screenshot(omit_background=True, clip={"x": 0, "y": 0, "width": size, "height": size})


def main():
    os.makedirs(SHEET_DIR, exist_ok=True)
    pw_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
    shell = sorted(glob.glob(os.path.join(pw_dir, "chromium_headless_shell-*", "chrome-headless-shell-win64", "chrome-headless-shell.exe")))
    n = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shell[-1] if shell else None,
                                     args=["--disable-background-networking", "--disable-component-update"])
        page = browser.new_page()
        for prod, p in PRODUCTS.items():
            for key in p["concepts"]:
                # measure once (geometry is shared by both variants), then fit
                d0, b0 = concept_parts(prod, key, "family")
                px = alpha_bbox(render(page, probe_svg(d0, b0), 800))
                bbox = tuple(v / 2 - 150 for v in px)           # 800 px over 400 units
                tr = fit_transform(bbox)
                for variant in VARIANTS:
                    base = f"{prod}-{key}" + ("" if variant == "family" else "-accent")
                    defs, body = concept_parts(prod, key, variant)
                    svg = wrap(defs, body, tr, label=p["name"])
                    write(os.path.join(HERE, base + ".svg"), svg)
                    for size in (192, 512):
                        with open(os.path.join(HERE, f"{base}-{size}.png"), "wb") as f:
                            f.write(render(page, svg, size))
                    with open(os.path.join(HERE, f"{base}-badge-512.png"), "wb") as f:
                        f.write(render(page, badge_svg(svg, f"bd{prod[2:5]}{key}{variant[0]}"), 512))
                    n += 3
        rel_ff_mark = os.path.relpath(FF_MARK, SHEET_DIR).replace("\\", "/")
        rel_ffcore = os.path.relpath(FFCORE_ICON, SHEET_DIR).replace("\\", "/")
        rel_brand = os.path.relpath(HERE, SHEET_DIR).replace("\\", "/")
        sheet_path = os.path.join(SHEET_DIR, "sheet.html")
        write(sheet_path, sheet_html(lambda f: f"{rel_brand}/{f}", rel_ff_mark, rel_ffcore))
        page.set_viewport_size({"width": 1600, "height": 900})
        page.goto(uri(sheet_path))
        page.wait_for_load_state("load")
        page.screenshot(path=os.path.join(SHEET_DIR, "sheet.png"), full_page=True)
        browser.close()
    print(f"{n} PNG + sheet -> {SHEET_DIR}")


if __name__ == "__main__":
    main()
