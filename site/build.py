# -*- coding: utf-8 -*-
"""Axentra · FF ürün ailesi sitesinin üreticisi.

Kullanım:  py -3.12 -X utf8 site/build.py [--release]
Girdi:     content/site.yaml, content/products.yaml, content/pages/*.yaml, src/{site.css,site.js,img,parts}
Çıktı:     dist/ (yayın kökü; file:// ile de açılır)
Kurallar:  metinler {en, tr}; eksik çeviri geliştirmede uyarı, --release'te hata. Yasaklı sözler (TR, görünen metin) her zaman hata.
           status: roadmap | verification_required olan bölümler yayınlanmaz.
"""
import io, os, re, sys, json, shutil, html as H
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ASSETS, "deckkit"))
import yaml
from deckkit import ICONS
import buildinfo

RELEASE = "--release" in sys.argv
WARN = []
BUILD = {}   # üretim damgası (deckkit/buildinfo.py); main() doldurur, head() her sayfaya yazar
def warn(msg): WARN.append(msg)
def die(msg): print("HATA:", msg); sys.exit(1)

def load(p): return yaml.safe_load(io.open(p, encoding="utf-8"))
SITE = load(os.path.join(HERE, "content", "site.yaml"))
PRODUCTS = load(os.path.join(HERE, "content", "products.yaml"))
PAGES = [load(os.path.join(HERE, "content", "pages", n + ".yaml")) for n in ["home", "engine", "governance", "core", "contact", "privacy"]]
S = SITE["site"]; LANGS = S["langs"]; DEFAULT = S["default_lang"]
PROD = {p["id"]: p for p in PRODUCTS["products"]}
BANNED_TR = ["ajan", "sohbet botu", "çağrı merkezi", "dijital çalışan", "kiralayın", "devrim", "sorunsuz"]
# Doğal dil denetimi (pazarlama/mesaj-cercevesi.md "Doğal dil kuralları", 4 Aralık 2026): uyarı verir, derlemeyi durdurmaz.
CLICHE = {
    "tr": ["çözüm sunuyoruz", "geleceğe hazır", "kesintisiz", "güvenle", "tamamen", "akıllı", "uçtan uca çözüm", "yenilikçi"],
    "en": ["seamless", "robust", "leverage", "better together", "empower", "future-proof", "cutting-edge", "game-chang", "unlock"],
}
CLICHE_OK = {"empower"}   # ürün satırındaki tek kelimelik marka fiili (Integrate / Govern / Empower) serbest; cümle içinde uyarı verir
OLD_DOMAIN = "fastflowsuit.com"
BANNED_BRAND = ["FastFlow", "FASTFLOW", "Fastflow", "fastflowtech"]   # bitişik yazım görünen metinde kalmaz (karar 30 Kasım 2026); ayrı "Fast Flow" yalnız çerçevede sayılan yerlerde, alan adı fastflowsuite.com serbest (3 Aralık 2026)

# ---------- i18n ----------
def T(v, lang, ctx=""):
    """{en,tr} sözlüğünü dile çözer; düz metni olduğu gibi verir."""
    if isinstance(v, dict) and ("en" in v or "tr" in v):
        if lang in v and v[lang] is not None: return str(v[lang])
        warn("eksik çeviri [%s] %s: %r" % (lang, ctx, v.get("en") or v.get("tr")))
        return str(v.get("en") or v.get("tr") or "")
    return "" if v is None else str(v)

def lint_text(txt, lang, ctx):
    low = txt.lower()
    if OLD_DOMAIN in low: die("eski alan adı: %s (%s)" % (OLD_DOMAIN, ctx))
    for w in BANNED_BRAND:
        if w in txt: die("eski çatı adı '%s' görünen metinde (%s): %s" % (w, ctx, txt[:80]))
    if lang == "tr":
        plain = re.sub(r"<[^>]+>", " ", low)
        for w in BANNED_TR:
            if re.search(r"(?<![a-zçğıöşü])%s" % re.escape(w), plain):
                if w == "ajan" and "ajans" in plain: continue
                die("yasaklı söz '%s' (%s): %s" % (w, ctx, txt[:80]))
        if re.search(r"(?<![a-zçğıöşü])bağlı(?![a-zçğıöşü])", plain) and "entegre" not in plain:
            warn("'bağlı' kullanımı (%s): %s" % (ctx, txt[:80]))
    vis = re.sub(r"&[a-z#0-9]+;", " ", re.sub(r"<[^>]+>", " ", low)).strip()   # görünen metin: etiket ve HTML varlıkları dışında
    if ";" in vis: warn("noktalı virgül, cümleyi bölün ya da bağlaç kullanın (%s, %s): %s" % (lang, ctx, txt[:80]))
    if vis not in CLICHE_OK:
        for w in CLICHE.get(lang, []):
            if re.search(r"(?<![a-zçğıöşü])%s" % re.escape(w), vis): warn("klişe söz '%s' (%s, %s): %s" % (w, lang, ctx, txt[:80]))
    if RELEASE and re.search(r"\[[A-ZÇĞİÖŞÜ][^\]]{2,}\]", txt): die("yer tutucu kaldı (%s): %s" % (ctx, txt[:80]))
    return txt

def t(v, lang, ctx=""):
    return lint_text(T(v, lang, ctx), lang, ctx)

# ---------- parçalar ----------
PART_DIRS = [os.path.join(HERE, "src", "parts"), os.path.join(ASSETS, "ffcore-sunum", "parts"), os.path.join(ASSETS, "deckkit", "parts")]
def part(name):
    for d in PART_DIRS:
        p = os.path.join(d, name + ".svg")
        if os.path.exists(p): return themeize(io.open(p, encoding="utf-8").read())
    die("çizim yok: " + name)
def themeize(svg):
    return (svg.replace("#9db0c2", "var(--line-2)").replace("#0d0e12", "var(--bg)").replace("#22d3ee", "var(--cyan)")
               .replace('fill="#fff"', 'fill="var(--bg)"'))
def ic(name, cls="icon"):
    return '<span class="%s" aria-hidden="true"><svg viewBox="0 0 24 24">%s</svg></span>' % (cls, ICONS.get(name, ICONS["check"]))

# ---------- yol yardımcıları ----------
def page_rel(page, lang):
    depth = (1 if lang != DEFAULT else 0) + (1 if page["page"]["path"] else 0)
    return "../" * depth
def page_url(page, lang):
    return S["base_url"] + "/" + ("" if lang == DEFAULT else lang + "/") + page["page"]["path"]
CUR = {"lang": DEFAULT}
def href(rel, path):  # path site köküne göre ("engine/", "contact/?product=x", "#products"); TR sayfalarda tr/ öneki eklenir
    if path.startswith("#") or path.startswith("http") or path.startswith("mailto:"): return path
    return rel + ("" if CUR["lang"] == DEFAULT else CUR["lang"] + "/") + path
def img(rel, src): return rel + src

def shot_html(sh, lang, rel, link=None):
    """Cercevesiz urun ekrani; theme: true ise -dark/-light cifti CSS ile secilir (tema dugmesine de uyar)."""
    alt = H.escape(t(sh.get("alt"), lang, "shot alt"))
    if sh.get("theme"):
        pic = '<img class="t-dark" src="%s-dark.png" alt="%s" loading="lazy"><img class="t-light" src="%s-light.png" alt="%s" loading="lazy">' % (img(rel, sh["src"]), alt, img(rel, sh["src"]), alt)
    else:
        pic = '<img src="%s" alt="%s" loading="lazy">' % (img(rel, sh["src"]), alt)
    box = '<a class="shot" href="%s">%s</a>' % (link, pic) if link else '<div class="shot">%s</div>' % pic
    cap = '<figcaption>%s</figcaption>' % t(sh["cap"], lang, "shot cap") if sh.get("cap") else ""
    return box + cap

FAM_ICONS = {   # aile çiziminin halka simgeleri; merkez 0,0, renk halkadan (currentColor)
    "move": '<path d="M-25 -9 v18 a8 3.5 0 0 0 16 0 v-18"/><ellipse cx="-17" cy="-9" rx="8" ry="3.5"/><path d="M-4 0 h8 M1 -4 l4 4 l-4 4"/><path d="M9 -9 v18 a8 3.5 0 0 0 16 0 v-18"/><ellipse cx="17" cy="-9" rx="8" ry="3.5"/>',
    "trace": '<circle cx="-19" cy="0" r="5"/><circle cx="3" cy="-13" r="5"/><circle cx="3" cy="13" r="5"/><circle cx="22" cy="-13" r="4"/><path d="M-14.5 -2.5 L-1.5 -10.5 M-14.5 2.5 L-1.5 10.5 M8 -13 H18"/>',
    "rules": '<path d="M0 -24 l19 7 v12 q0 17 -19 26 q-19 -9 -19 -26 v-12 z"/><path d="M-8 -1 l6 7 l11 -13"/>',
}
def family_html(fam, lang, rel):
    """Ana sayfa açılışındaki FF ürün ailesi çizimi (4 Aralık 2026): sistemlerinizden ekiplerinize tek akış, üç durak.
    Her durak kazancı söyler, ürün adı altında bağlantıdır. HTML olarak kurulur: iki dilde, iki temada ve telefonda metin okunur kalır."""
    rows = "".join(
        '<li class="%s"><span class="fam-ic" aria-hidden="true"><svg viewBox="-32 -32 64 64">%s</svg></span><div><h3>%s</h3><p>%s</p><a href="%s">%s →</a></div></li>' % (
            PROD[it["product"]]["accent"], FAM_ICONS[it["icon"]], t(it["t"], lang, "family"), t(it["d"], lang, "family"),
            href(rel, PROD[it["product"]]["slug"] + "/"), PROD[it["product"]]["name"]) for it in fam["items"])
    end = lambda e: '<div class="fam-end"><b>%s</b>%s</div>' % (t(e["t"], lang, "family"), ' <span>%s</span>' % t(e["d"], lang, "family") if e.get("d") else "")
    return '<figure class="fam"><figcaption>%s</figcaption>%s<ol>%s</ol>%s</figure>' % (t(fam["title"], lang, "family"), end(fam["from"]), rows, end(fam["to"]))

def family_orbit_html(fam, lang, rel):
    """Aile anlatısının tamamen görsel görünümü (4 Aralık 2026, kullanıcı: "tamamen görsel olsun, yazıları kaldır, ürün ailesini tanıtsın").
    Ortada FF rozeti, çevresinde ürün renginde dolu üç karo; karoları açık standart halkası birleştirir. Yazı yalnız ürün adlarıdır.
    Akış görünümünden bilerek farklı dil: çizgi halka yerine dolu yüzey, liste yerine tek resim."""
    import math
    CX, CY, R, T = 280, 262, 178, 148          # merkez, yörünge yarıçapı, karo kenarı
    spots = {"ffcore": -90, "ffengine": 150, "ffgovernance": 30}   # FFCore üstte, FFEngine sol altta, FF Governance sağ altta
    links, tiles, dots = [], [], []
    for it in fam["items"]:
        pr = PROD[it["product"]]; ang = math.radians(spots[it["product"]])
        x, y = CX + R * math.cos(ang), CY + R * math.sin(ang)
        links.append('<line x1="%d" y1="%d" x2="%.0f" y2="%.0f" class="%s"/>' % (CX, CY, x, y, pr["accent"]))
        tiles.append('<a href="%s" class="%s"><rect x="%.0f" y="%.0f" width="%d" height="%d" rx="26"/><g transform="translate(%.0f %.0f) scale(1.75)" class="ink">%s</g>'
                     '<text x="%.0f" y="%.0f" text-anchor="middle">%s</text></a>' % (
                         href(rel, pr["slug"] + "/"), pr["accent"], x - T / 2, y - T / 2, T, T, x, y - 14, FAM_ICONS[it["icon"]], x, y + T / 2 - 18, pr["name"]))
    for k in range(3):   # halkada karolar arasındaki küçük paketler: veri ve metadata paylaşımı
        for d in (-12, 0, 12):
            ang = math.radians(-30 + 120 * k + d)
            dots.append('<circle cx="%.0f" cy="%.0f" r="4.5"/>' % (CX + R * math.cos(ang), CY + R * math.sin(ang)))
    names = ", ".join(PROD[it["product"]]["name"] for it in fam["items"])
    out = ('<figure class="fam fam3"><svg viewBox="0 0 560 500" role="img" aria-label="%s: %s">'
            '<circle cx="%d" cy="%d" r="%d" class="ring"/><g class="dots">%s</g><g class="links">%s</g>'
            '<circle cx="%d" cy="%d" r="74" class="hub"/><image href="%s" x="%d" y="%d" width="120" height="120"/>%s</svg></figure>') % (
        H.escape(t(fam["title"], lang, "family")), names, CX, CY, R, "".join(dots), "".join(links), CX, CY, img(rel, S["family_icon"]), CX - 60, CY - 60, "".join(tiles))
    if fam.get("caption"): out = out.replace("</figure>", '<figcaption class="fam3-cap">%s</figcaption></figure>' % t(fam["caption"], lang, "family"))
    return out
def family_block(fam, lang, rel):
    """slides verilmişse görünümler kendiliğinden döner (yumuşak geçiş; süre: wait saniye, varsayılan 5). Üstte düğme yok, altta küçük noktalar var:
    hareketli içerik durdurulabilir olmalı (üzerine gelince ve odakta durur, noktaya basınca kalıcı durur, "hareketi azalt" ayarında hiç dönmez).
    slides verilmezse yalnız view'daki görünüm (varsayılan list)."""
    views = {"list": family_html, "orbit": family_orbit_html}
    sl = fam.get("slides")
    if not sl: return views[fam.get("view", "list")](fam, lang, rel)
    slides = "".join('<div class="slide%s">%s</div>' % (" on" if i == 0 else "", views[c["view"]](fam, lang, rel)) for i, c in enumerate(sl))
    dots = "".join('<button type="button" aria-label="%s" aria-pressed="%s"></button>' % (H.escape(t(c["label"], lang, "family")), "true" if i == 0 else "false") for i, c in enumerate(sl))
    return '<div class="slider" data-wait="%s"><div class="slides">%s</div><div class="slider-dots">%s</div></div>' % (fam.get("wait", 5), slides, dots)

# ---------- bölüm render ----------
def sec_img(sec, lang, rel):
    """Bölüm görseli (img: {src, alt}); src dile göre {en, tr} olabilir (çizimlerin İngilizce kopyası). Verilmezse boş.
    img.mobile verilirse dar ekranda (640px ve altı) o dosya gösterilir: yatay çizimin dikey sürümü."""
    im = sec.get("img")
    if not im: return ""
    if im.get("mobile"):
        return '<picture><source media="(max-width:640px)" srcset="%s"><img class="sec-img" src="%s" alt="%s" loading="lazy"></picture>' % (
            img(rel, T(im["mobile"], lang, "img mobile")), img(rel, T(im["src"], lang, "img src")), H.escape(t(im.get("alt"), lang, "img alt")))
    return '<img class="sec-img" src="%s" alt="%s" loading="lazy">' % (img(rel, T(im["src"], lang, "img src")), H.escape(t(im.get("alt"), lang, "img alt")))

def r_hero(sec, lang, rel, page):
    pid = page["page"].get("product")
    badges = "".join('<span class="badge %s">%s</span>' % (b.get("cls", "b-blue"), t(b["text"], lang, "badge")) for b in sec.get("badges", []))
    acts = "".join('<a class="btn %s" href="%s">%s</a>' % ("p" if a.get("primary") else "", href(rel, a["href"]), t(a["label"], lang, "cta")) for a in sec.get("actions", []))
    prod = next((p for p in PRODUCTS["products"] if p["id"] == pid), None)
    plogo = ""
    if prod and prod.get("logo"):   # tema başına lockup: koyu temada dark, açık temada light (CSS .t-dark/.t-light)
        plogo = '<img class="prod-logo t-dark" src="%s" alt="%s" height="64"><img class="prod-logo t-light" src="%s" alt="%s" height="64">' % (
            img(rel, prod["logo"]["dark"]), prod["name"], img(rel, prod["logo"]["light"]), prod["name"])
    elif prod and prod.get("icon"):
        plogo = '<img class="prod-logo" src="%s" alt="%s" width="56" height="56">' % (img(rel, prod["icon"]), prod["name"])
    left = (('<div class="plogo plogo-l">%s</div>' % plogo if plogo else '') + '<p class="kicker">%s</p><h1>%s</h1><p class="lead">%s</p>' % (t(sec.get("kicker"), lang, "kicker"), t(sec["h1"], lang, "h1"), t(sec.get("lead"), lang, "lead"))
            + ('<div class="actions">%s</div>' % acts if acts else "") + ('<div class="badges">%s</div>' % badges if badges else ""))
    right = ""
    if sec.get("logo"):
        right = ('<div class="hero-logo"><div class="hero-mark"><img src="%s" alt="" width="160" height="160"><div><div class="hero-cat">%s</div>'
                 '<div class="hero-prod">%s</div></div></div></div>') % (img(rel, S.get("family_icon", S["logo_icon"])), t(S["category"], lang, "category"), "".join('<span class="%s">%s</span>' % (p["accent"], p["name"]) for p in PRODUCTS["products"]))
    elif sec.get("family"):
        right = family_block(sec["family"], lang, rel)
    elif sec.get("shot"):
        right = '<figure class="hero-shot">%s</figure>' % shot_html(sec["shot"], lang, rel)
    elif sec.get("image"):
        im = sec["image"]; alt = H.escape(t(im.get("alt"), lang, "img alt"))
        if im.get("theme"):
            pic = '<picture><source srcset="%s-dark.png" media="(prefers-color-scheme: dark)"><img src="%s-light.png" alt="%s" loading="lazy"></picture>' % (img(rel, im["src"]), img(rel, im["src"]), alt)
        else:
            pic = '<img src="%s" alt="%s" loading="lazy">' % (img(rel, im["src"]), alt)
        if im.get("crop"):  # hero görselleri aynı yükseklikte dursun: 16/10 kutu, üstten hizalı kırpma (kullanıcı isteği 1 Aralık 2026)
            pic = pic.replace("<img ", '<img style="aspect-ratio:%s;object-fit:cover;object-position:top left" ' % im["crop"], 1)
        right = '<div class="frame"><div class="bar"><i></i><i></i><i></i><span>%s</span></div><div class="in">%s</div></div>' % (t(im.get("bar"), lang, "img bar"), pic)
        if plogo: right = '<div class="hero-side"><div class="plogo plogo-r">%s</div>%s</div>' % (plogo, right)
    if sec.get("compact"):
        return '<section class="hero" style="padding:48px 0 24px"><div class="wrap">%s</div></section>' % left
    return '<section class="hero"><div class="wrap hero-grid"><div>%s</div>%s</div></section>' % (left, right)

def r_products(sec, lang, rel, page):
    if sec.get("layout") == "rows":   # kart izgarasi yerine ekran goruntulu satirlar
        rows = []
        for p in PRODUCTS["products"]:
            url = href(rel, p["slug"] + "/"); sh = (sec.get("shots") or {}).get(p["id"])
            rows.append('<article class="prow %s"><div class="prow-t"><p class="verb"><i></i>%s</p><h3><a href="%s">%s</a></h3><p class="cat">%s</p><p>%s</p><p class="for">%s: %s</p>%s'
                        '<a class="more" href="%s">%s →</a></div>%s</article>' % (
                p["accent"], t(p["verb"], lang), url, p["name"], t(p["category"], lang, "cat"), t(p["one_liner"], lang, "one_liner"), {"en": "For", "tr": "Kimin için"}[lang], t(p["audience"], lang, "aud"),
                '<p class="pnote">%s</p>' % t(sec["notes"][p["id"]], lang, "note") if (sec.get("notes") or {}).get(p["id"]) else "",
                url, t(SITE["ui"]["product_more"], lang) % p["name"], '<figure class="prow-s">%s</figure>' % shot_html(sh, lang, rel, url) if sh else ""))
        return '<section class="sec" id="%s"><div class="wrap"><h2>%s</h2><p class="intro">%s</p><div class="prows">%s</div></div></section>' % (
            sec.get("anchor", "products"), t(sec["h2"], lang, "h2"), t(sec.get("intro"), lang, "intro"), "".join(rows))
    cards = []
    for p in PRODUCTS["products"]:
        cards.append('<article class="card product %s"><div class="cat">%s</div><h3>%s</h3><p>%s</p><p style="font-size:.85rem"><b>%s:</b> %s</p>'
                     '<div class="foot"><span class="badge b-grey">%s</span><a class="more" href="%s">%s →</a></div></article>' % (
            p["accent"], t(p["category"], lang, "cat"), p["name"], t(p["one_liner"], lang, "one_liner"), {"en": "For", "tr": "Kimin için"}[lang], t(p["audience"], lang, "aud"),
            t(SITE["ui"]["independent"], lang), href(rel, p["slug"] + "/"), t(p["verb"], lang)))
    return '<section class="sec" id="%s"><div class="wrap"><h2>%s</h2><p class="intro">%s</p><div class="grid g3">%s</div></div></section>' % (
        sec.get("anchor", "products"), t(sec["h2"], lang, "h2"), t(sec.get("intro"), lang, "intro"), "".join(cards))

def r_diagram(sec, lang, rel, page):
    pts = "".join("<li>%s</li>" % t(p, lang, "point") for p in sec.get("points", []))
    return ('<section class="sec alt"><div class="wrap"><h2>%s</h2><div class="diagram"><div class="frame"><div class="bar"><i></i><i></i><i></i><span>%s</span></div><div class="in">%s</div></div>'
            '<div class="card plain"><ul>%s</ul></div></div></div></section>') % (t(sec["h2"], lang, "h2"), t(sec.get("bar"), lang, "bar"), part(sec["part"]), pts)

def r_use_cases(sec, lang, rel, page):
    if sec.get("layout") == "list":   # dert -> urun satirlari
        rows = "".join('<div class="start"><h3>%s</h3><p>%s</p><a href="%s">%s →</a></div>' % (
            t(it["t"], lang, "uc"), t(it["d"], lang, "uc"), href(rel, PROD[it["product"]]["slug"] + "/"), PROD[it["product"]]["name"]) for it in sec["items"])
        return '<section class="sec"><div class="wrap"><h2>%s</h2>%s<div class="starts">%s</div></div></section>' % (
            t(sec["h2"], lang, "h2"), '<p class="intro">%s</p>' % t(sec["intro"], lang) if sec.get("intro") else "", rows)
    cards = []
    for it in sec["items"]:
        status = it.get("status"); tag = '<span class="tag %s">%s</span>' % (status, t(SITE["ui"]["status"][status], lang)) if status else ""
        link = ""
        if it.get("product"):
            p = PROD[it["product"]]; link = '<a class="more" href="%s">%s →</a>' % (href(rel, p["slug"] + "/"), p["name"])
        cards.append('<article class="card %s"><h3>%s%s</h3><p>%s</p>%s</article>' % (PROD[it["product"]]["accent"] if it.get("product") else "", t(it["t"], lang, "uc"), tag, t(it["d"], lang, "uc"), link))
    return '<section class="sec"><div class="wrap"><h2>%s</h2>%s<div class="grid g3">%s</div></div></section>' % (
        t(sec["h2"], lang, "h2"), '<p class="intro">%s</p>' % t(sec["intro"], lang) if sec.get("intro") else "", "".join(cards))

def r_features(sec, lang, rel, page):
    if sec.get("layout") == "plain":   # kutusuz, ikonsuz uc sutun
        cols3 = "".join('<div><h3>%s</h3><p>%s</p></div>' % (t(it["t"], lang, "feat"), t(it["p"], lang, "feat")) for it in sec["items"])
        return '<section class="sec"><div class="wrap"><h2>%s</h2>%s<div class="plain3">%s</div></div></section>' % (
            t(sec["h2"], lang, "h2"), '<p class="intro">%s</p>' % t(sec["intro"], lang) if sec.get("intro") else "", cols3)
    cols = sec.get("cols", 3); cards = []
    for it in sec["items"]:
        body = ""
        if it.get("p"): body += "<p>%s</p>" % t(it["p"], lang, "feat")
        if it.get("ol"): body += "<ol>%s</ol>" % "".join("<li>%s</li>" % t(x, lang, "ol") for x in it["ol"])
        if it.get("list"): body += "<ul>%s</ul>" % "".join("<li>%s</li>" % t(x, lang, "li") for x in it["list"])
        top = sec_img(it, lang, rel).replace('class="sec-img"', 'class="card-img"')   # kart üstü görsel (img verilirse ikon yerine)
        cards.append('<article class="card %s">%s<h3>%s%s</h3>%s</article>' % (it.get("cls", ""), top, "" if top else ic(it.get("icon", "check")), t(it["t"], lang, "feat"), body))
    return '<section class="sec"><div class="wrap"><h2>%s</h2>%s<div class="grid g%d">%s</div></div></section>' % (
        t(sec["h2"], lang, "h2"), '<p class="intro">%s</p>' % t(sec["intro"], lang) if sec.get("intro") else "", cols, "".join(cards))
r_principles = r_features

def r_pains(sec, lang, rel, page):
    rows = []
    for it in sec["items"]:
        status = it.get("status"); tag = ' <span class="tag %s">%s</span>' % (status, t(SITE["ui"]["status"][status], lang)) if status else ""
        rows.append('<div class="pain"><div class="today"><div class="lbl">%s</div><p>%s</p></div><div class="with"><div class="lbl">%s%s</div><p>%s</p></div></div>' % (
            {"en": "Today", "tr": "Bugün"}[lang], t(it["today"], lang, "pain"), {"en": "With %s" % (PROD[page["page"]["product"]]["name"] if page["page"].get("product") else S["name"]), "tr": "%s ile" % (PROD[page["page"]["product"]]["name"] if page["page"].get("product") else S["name"])}[lang], tag, t(it["with"], lang, "pain")))
    return '<section class="sec alt"><div class="wrap"><h2>%s</h2><div class="grid" style="gap:14px">%s</div>%s</div></section>' % (t(sec["h2"], lang, "h2"), "".join(rows), sec_img(sec, lang, rel).replace('class="sec-img"', 'class="sec-img below"'))

def r_steps(sec, lang, rel, page):
    steps = "".join('<div class="step"><div class="n">%02d</div><h4>%s</h4><p>%s</p></div>' % (i + 1, t(s["t"], lang, "step"), t(s.get("d"), lang, "step")) for i, s in enumerate(sec["items"]))
    dia = '<div class="frame" style="margin-top:22px"><div class="in">%s</div></div>' % part(sec["part"]) if sec.get("part") else ""
    return '<section class="sec"%s><div class="wrap"><h2>%s</h2>%s%s<div class="steps">%s</div>%s</div></section>' % (
        ' id="%s"' % sec["anchor"] if sec.get("anchor") else "", t(sec["h2"], lang, "h2"), '<p class="intro">%s</p>' % t(sec["intro"], lang) if sec.get("intro") else "", sec_img(sec, lang, rel), steps, dia)

def r_shots(sec, lang, rel, page):
    items = "".join('<figure style="margin:0"><div class="frame"><div class="bar"><i></i><i></i><i></i><span>%s</span></div><div class="in"><img src="%s" alt="%s" loading="lazy"></div></div></figure>' % (
        t(s.get("bar"), lang, "shot"), img(rel, s["src"]), H.escape(t(s.get("alt"), lang, "shot alt"))) for s in sec["items"])
    return '<section class="sec alt"><div class="wrap"><h2>%s</h2><div class="grid g2">%s</div></div></section>' % (t(sec["h2"], lang, "h2"), items)

def r_table(sec, lang, rel, page):
    head = "".join("<th>%s</th>" % t(h, lang, "th") for h in sec["head"])
    rows = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % t(c, lang, "td") for c in r) for r in sec["rows"])
    intro = '<p class="intro">%s</p>' % t(sec["intro"], lang, "intro") if sec.get("intro") else ""
    note = '<p class="cap">%s</p>' % t(sec["note"], lang, "note") if sec.get("note") else ""
    return '<section class="sec"%s><div class="wrap"><h2>%s</h2>%s<div class="tbl %s"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>%s</div></section>' % (
        ' id="%s"' % sec["anchor"] if sec.get("anchor") else "", t(sec["h2"], lang, "h2"), intro, sec.get("cls", ""), head, rows, note)

def r_audiences(sec, lang, rel, page):
    cards = "".join('<article class="card %s"><div class="who">%s</div><h3>%s</h3><ul>%s</ul></article>' % (
        a.get("cls", ""), t(a["who"], lang, "who"), t(a["t"], lang, "aud"), "".join("<li>%s</li>" % t(x, lang, "aud li") for x in a["list"])) for a in sec["items"])
    return '<section class="sec"><div class="wrap"><h2>%s</h2><div class="aud">%s</div></div></section>' % (t(sec["h2"], lang, "h2"), cards)

def r_deployment(sec, lang, rel, page):
    return r_features({"h2": sec["h2"], "cols": 3, "items": sec["items"]}, lang, rel, page)

def r_callout(sec, lang, rel, page):
    inner = '<img src="%s" alt="">' % img(rel, S.get("family_icon", S["logo_icon"])) if sec.get("logo") else ic("check", "")
    link = ' <a href="%s">%s</a>' % (href(rel, sec["link"]["href"]), t(sec["link"]["label"], lang, "link")) if sec.get("link") else ""
    return '<section class="sec" style="padding-top:0"><div class="wrap"><div class="callout"><div class="ci">%s</div><p>%s%s</p></div></div></section>' % (inner, t(sec["text"], lang, "callout"), link)

def r_statement(sec, lang, rel, page):
    """Tek cümlelik konumlandırma bandı: büyük cümle + bir destek cümlesi."""
    sub = '<p>%s</p>' % t(sec["sub"], lang, "statement") if sec.get("sub") else ""
    return '<section class="statement"><div class="wrap"><p class="st">%s</p>%s</div></section>' % (t(sec["text"], lang, "statement"), sub)

def r_cta(sec, lang, rel, page):
    return '<section class="cta-band"><div class="wrap"><div><h2>%s</h2><p>%s</p></div><a class="btn p" href="%s">%s</a></div></section>' % (
        t(sec["h2"], lang, "h2"), t(sec.get("p"), lang, "p"), href(rel, sec["button"]["href"]), t(sec["button"]["label"], lang, "cta"))

def r_form(sec, lang, rel, page):
    f = sec["fields"]; ep = S["form"].get("endpoint") or ""
    sent = '<div id="sent" class="notice ok" hidden>%s</div>' % t(sec["sent"], lang, "sent")
    if not ep:
        if RELEASE: die("form uç noktası boş (--release)")
        warn("form uç noktası boş: yalnız e-posta gösteriliyor")
        return '<section class="sec"><div class="wrap"><h2>%s</h2><div class="notice">%s</div></div></section>' % (t(sec["h2"], lang, "h2"), t(sec["no_form"], lang, "no_form"))
    opts = "".join('<option value="%s">%s</option>' % (o["value"], t(o["label"], lang, "opt")) for o in PRODUCTS["contact_options"])
    next_url = page_url(page, lang) + "?sent=1"
    form = ('<form id="contact-form" class="form" method="POST" action="%s" accept-charset="UTF-8">'
            '<input type="hidden" name="_language" value="%s"><input type="hidden" name="_next" value="%s"><input type="hidden" name="source_page" id="source_page" value="">'
            '<input class="hp" type="text" name="_gotcha" tabindex="-1" autocomplete="off" aria-hidden="true">'
            '<label>%s<input name="name" required autocomplete="name"></label>'
            '<label>%s<input name="company" required autocomplete="organization"></label>'
            '<label>%s<input name="email" type="email" required autocomplete="email"></label>'
            '<label>%s<select id="product" name="product">%s</select></label>'
            '<label>%s<textarea name="message" required placeholder="%s"></textarea></label>'
            '<label class="check"><input type="checkbox" name="consent" required><span>%s</span></label>'
            '<div><button class="btn p" type="submit">%s</button></div></form>') % (
        H.escape(ep), lang, H.escape(next_url), t(f["name"], lang), t(f["company"], lang), t(f["email"], lang), t(f["product"], lang), opts,
        t(f["message"], lang), H.escape(t(f["message_ph"], lang)), t(f["consent"], lang, "consent").replace('href="privacy/"', 'href="%s"' % href(rel, "privacy/")), t(f["submit"], lang))
    return '<section class="sec"><div class="wrap"><h2>%s</h2>%s%s<p class="cap" style="margin-top:14px">%s</p></div></section>' % (
        t(sec["h2"], lang, "h2"), sent, form, t(sec["no_form"], lang, "no_form"))

def r_prose(sec, lang, rel, page):
    blocks = "".join("<h2>%s</h2><p>%s</p>" % (t(b["h"], lang, "h"), t(b["p"], lang, "p")) for b in sec["blocks"])
    return '<section class="sec" style="padding-top:8px"><div class="wrap prose">%s</div></section>' % blocks

def r_video(sec, lang, rel, page):
    """Dikey tanıtım videosu: sayfada yalnız yerel kapak görseli durur; oynat düğmesine basılınca site.js YouTube oynatıcısını (youtube-nocookie.com) yükler.
    Tıklamadan önce YouTube'a istek gitmez. JS yoksa kapak YouTube sayfasına giden sıradan bağlantıdır. id ve poster dile göre verilir."""
    vid = T(sec["id"], lang, "video id"); url = "https://www.youtube.com/shorts/" + vid
    pts = "".join("<li>%s</li>" % t(x, lang, "video point") for x in sec.get("points", []))
    play = t(sec["play"], lang, "video play")
    box = ('<a class="vid" href="%s" target="_blank" rel="noopener" data-yt="%s" data-title="%s" aria-label="%s"><img src="%s" alt="" loading="lazy" width="540" height="960">'
           '<span class="vid-play" aria-hidden="true"><svg viewBox="0 0 24 24" width="28" height="28"><path d="M8 5v14l11-7z" fill="currentColor"/></svg></span>'
           '<span class="vid-len">%s</span></a>') % (url, vid, H.escape(play), H.escape(play), img(rel, T(sec["poster"], lang, "video poster")), t(sec["length"], lang, "video length"))
    txt = '<div class="vid-txt"><h2>%s</h2><p class="intro">%s</p>%s<p class="cap">%s <a href="%s" target="_blank" rel="noopener">%s</a></p></div>' % (
        t(sec["h2"], lang, "h2"), t(sec["intro"], lang, "intro"), "<ul>%s</ul>" % pts if pts else "", t(sec["note"], lang, "video note"), url, t(sec["watch"], lang, "video watch"))
    return '<section class="sec" id="video"><div class="wrap vid-grid">%s%s</div></section>' % (box, txt)

RENDER = {k[2:]: v for k, v in globals().items() if k.startswith("r_") and callable(v)}

# ---------- sayfa iskeleti ----------
def head(page, lang, rel):
    seo = page["page"]["seo"]; title = t(seo["title"], lang, "title"); desc = H.escape(t(seo["description"], lang, "description"))
    alts = "".join('<link rel="alternate" hreflang="%s" href="%s">' % (l, page_url(page, l)) for l in LANGS) + '<link rel="alternate" hreflang="x-default" href="%s">' % page_url(page, DEFAULT)
    og = S["base_url"] + "/" + seo.get("og_image", S["og_default"])
    robots = '<meta name="robots" content="noindex">' if seo.get("noindex") else ""
    ld = {"@context": "https://schema.org", "@type": "Organization", "name": S["name"], "url": S["base_url"], "email": S["email"], "logo": S["base_url"] + "/" + S["logo_icon"], "legalName": S.get("legal_name", S["name"])}
    pid = page["page"].get("product")
    if pid:
        p = PROD[pid]
        ld = {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": p["name"], "applicationCategory": "BusinessApplication",
              "operatingSystem": "Linux, Kubernetes, Docker", "description": T(p["one_liner"], lang), "url": page_url(page, lang), "publisher": {"@type": "Organization", "name": S["name"], "url": S["base_url"]}}
    return ('<meta charset="utf-8">' + buildinfo.meta_tags(BUILD) + '<meta name="viewport" content="width=device-width, initial-scale=1"><title>%s</title><meta name="description" content="%s">%s'
            '<link rel="canonical" href="%s">%s<meta property="og:type" content="website"><meta property="og:site_name" content="%s"><meta property="og:title" content="%s"><meta property="og:description" content="%s"><meta property="og:url" content="%s"><meta property="og:image" content="%s"><meta property="og:locale" content="%s">'
            '<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="%s"><meta name="twitter:description" content="%s"><meta name="twitter:image" content="%s">'
            '<link rel="icon" href="%s"><link rel="apple-touch-icon" href="%s"><link rel="preload" href="%sassets/fonts/InterVariable.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="%sassets/site.css">'
            '<script type="application/ld+json">%s</script>') % (
        H.escape(title), desc, robots, page_url(page, lang), alts, S["name"], H.escape(title), desc, page_url(page, lang), og, {"en": "en_US", "tr": "tr_TR"}[lang],
        H.escape(title), desc, og, rel + S["favicon"], rel + S.get("apple_icon", S["favicon"]), rel, rel, json.dumps(ld, ensure_ascii=False))

def brand_img(rel):
    """Şirket lockup'ı (Axentra TECHNOLOGY), tema başına iki PNG; CSS .t-dark/.t-light birini gösterir (kullanıcı kararı 1 Aralık 2026)."""
    lk = S["logo_lockup"]
    return '<img class="t-dark" src="%s" alt="%s"><img class="t-light" src="%s" alt="%s">' % (rel + lk["dark"], S["name"], rel + lk["light"], S["name"])

def topbar(page, lang, rel):
    links = []
    for n in SITE["nav"]:
        cur = ' aria-current="page"' if n["id"] == page["page"]["id"] else ""
        cls = ' class="cta"' if n.get("cta") else ""
        links.append('<a href="%s"%s%s>%s</a>' % (href(rel, n["path"] or ("" if lang == DEFAULT else "")), cur, cls, t(n["label"], lang, "nav")))
    other = [l for l in LANGS if l != lang][0]
    other_rel = ("../" * (1 if page["page"]["path"] else 0)) if other == DEFAULT else ("../" * (1 if page["page"]["path"] else 0) + other + "/")
    if lang != DEFAULT: other_rel = "../" + other_rel  # tr/x/ -> ../../x/
    sw = '<a href="%s%s" title="%s" hreflang="%s">%s</a>' % (other_rel, page["page"]["path"], t(SITE["ui"]["switch_lang_title"], lang), other, t(SITE["ui"]["switch_lang"], lang))
    home = rel if lang == DEFAULT else rel + lang + "/"
    return ('<header class="top"><div class="wrap"><a class="brand" href="%s">%s</a>'
            '<button class="menu-btn tools" id="menu-btn" aria-expanded="false" aria-controls="nav">%s</button>'
            '<nav class="nav" id="nav" aria-label="Main">%s</nav><div class="tools">%s<button id="theme-btn" type="button" aria-label="%s">◐</button></div></div></header>') % (
        home, brand_img(rel), t(SITE["ui"]["menu"], lang), "".join(links), sw, t(SITE["ui"]["theme"], lang))

def footer(page, lang, rel):
    F = SITE["footer"]; cols = []
    for c in F["columns"]:
        ls = "".join('<a href="%s">%s</a>' % (c2.get("href") or href(rel, c2["path"]), t(c2["label"], lang, "footer")) for c2 in c["links"])
        cols.append("<div><h4>%s</h4>%s</div>" % (t(c["title"], lang), ls))
    return ('<footer><div class="wrap"><div class="cols"><div><div class="brand">%s</div><p style="margin-top:10px">%s</p><p>%s</p></div>%s</div>'
            '<div class="legal"><span>%s</span><span>%s</span></div></div></footer>') % (
        brand_img(rel), t(F["about"], lang, "about"), t(S["category"], lang), "".join(cols), t(F["legal"]["copyright"], lang, "legal"),
        " · ".join([t(F["legal"]["company"], lang, "legal")] + ([t(F["legal"]["address"], lang, "legal")] if F["legal"].get("address") else [])))

def render_page(page, lang):
    CUR["lang"] = lang; rel = page_rel(page, lang); body = []
    for sec in page["sections"]:
        (kind, v), = sec.items()
        if isinstance(v, dict) and v.get("status") in ("roadmap", "verification_required"):
            warn("yayınlanmayan bölüm (%s): %s · %s" % (v["status"], page["page"]["id"], T(v.get("h2", ""), lang))); continue
        body.append(RENDER[kind](v, lang, rel, page))
    return ('<!doctype html><!-- ÜRETİLMİŞ DOSYA: elle düzenlemeyin. Kaynak: site/content · Üretim: py -3.12 -X utf8 site/build.py -->\n'
            '<html lang="%s"><head>%s</head><body>%s<main>%s</main>%s<script src="%sassets/site.js" defer></script></body></html>') % (
        lang, head(page, lang, rel), topbar(page, lang, rel), "".join(body), footer(page, lang, rel), rel)

def render_404(lang):
    rel = "" if lang == DEFAULT else "../"
    return ('<!doctype html><html lang="%s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>404 · %s</title><meta name="robots" content="noindex"><link rel="stylesheet" href="%sassets/site.css"></head>'
            '<body><section class="cta-band"><div class="wrap"><h2>404 · %s</h2><p><a class="btn" href="%s">%s</a></p></div></section></body></html>') % (
        lang, S["name"], rel, t(SITE["ui"]["not_found"], lang), rel if lang == DEFAULT else rel + lang + "/", t(SITE["ui"]["back_home"], lang))

# ---------- dist ----------
def main():
    dist = os.path.join(HERE, "dist")
    # üretim damgası: yayınlanan docs/version.json (yoksa dist) önceki sürümdür; kaynak aynıysa sürüm değişmez
    state = os.path.join(ASSETS, "docs", "version.json")
    if not os.path.exists(state): state = os.path.join(dist, "version.json")
    BUILD.update(buildinfo.stamp([os.path.join(HERE, "content"), os.path.join(HERE, "src"), os.path.join(HERE, "build.py"), os.path.join(ASSETS, "deckkit")], state, ASSETS))
    if os.path.isdir(dist): shutil.rmtree(dist)
    os.makedirs(os.path.join(dist, "assets"))
    shutil.copy(os.path.join(HERE, "src", "site.css"), os.path.join(dist, "assets", "site.css"))
    shutil.copy(os.path.join(HERE, "src", "site.js"), os.path.join(dist, "assets", "site.js"))
    shutil.copytree(os.path.join(HERE, "src", "img"), os.path.join(dist, "assets", "img"))
    shutil.copytree(os.path.join(HERE, "src", "fonts"), os.path.join(dist, "assets", "fonts"))
    urls = []
    for page in PAGES:
        for lang in LANGS:
            d = os.path.join(dist, "" if lang == DEFAULT else lang, page["page"]["path"]); os.makedirs(d, exist_ok=True)
            io.open(os.path.join(d, "index.html"), "w", encoding="utf-8", newline="").write(render_page(page, lang))
            if not page["page"]["seo"].get("noindex"): urls.append((page, lang))
    io.open(os.path.join(dist, "404.html"), "w", encoding="utf-8", newline="").write(render_404(DEFAULT))
    os.makedirs(os.path.join(dist, "tr"), exist_ok=True)
    io.open(os.path.join(dist, "tr", "404.html"), "w", encoding="utf-8", newline="").write(render_404("tr"))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for page, lang in urls:
        alts = "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s"/>' % (l, page_url(page, l)) for l in LANGS)
        sm.append("<url><loc>%s</loc>%s</url>" % (page_url(page, lang), alts))
    sm.append("</urlset>")
    io.open(os.path.join(dist, "sitemap.xml"), "w", encoding="utf-8", newline="").write("\n".join(sm))
    io.open(os.path.join(dist, "robots.txt"), "w", encoding="utf-8", newline="").write("User-agent: *\nAllow: /\nSitemap: %s/sitemap.xml\n" % S["base_url"])
    buildinfo.write(BUILD, os.path.join(dist, "version.json"))
    # dist doğrulama: iç bağlantılar ve varlıklar
    broken = []
    for root, _, files in os.walk(dist):
        for fn in files:
            if not fn.endswith(".html"): continue
            p = os.path.join(root, fn); txt = io.open(p, encoding="utf-8").read()
            if OLD_DOMAIN in txt: die("dist içinde eski alan adı: " + p)
            for m in re.finditer(r'(?:href|src|srcset)="([^"#?]+)', txt):
                u = m.group(1)
                if u.startswith(("http", "mailto:", "data:")) or u.startswith("#"): continue
                target = os.path.normpath(os.path.join(root, u.split()[0]))
                if os.path.isdir(target): target = os.path.join(target, "index.html")
                if not os.path.exists(target): broken.append((os.path.relpath(p, dist), u))
    if broken: die("bozuk bağlantılar: %s" % broken[:10])
    n = sum(len(f) for _, _, f in os.walk(dist))
    if "--pages" in sys.argv:  # GitHub Pages: dal kökündeki docs/ (yalnız / ya da /docs servis edilir)
        docs = os.path.normpath(os.path.join(ASSETS, "docs"))
        if os.path.isdir(docs): shutil.rmtree(docs)
        shutil.copytree(dist, docs); open(os.path.join(docs, ".nojekyll"), "w").close()
        if S.get("pages_cname"):  # özel alan adı yalnız DNS GitHub'a çevrilince (site.yaml pages_cname); yoksa github.io adresi açık kalır
            io.open(os.path.join(docs, "CNAME"), "w", encoding="utf-8", newline="").write(S["domain"] + "\n")
        print("docs/ güncellendi (GitHub Pages)")
    print("dist hazır: %d sayfa (%d dil), %d dosya · sürüm %s (kaynak %s)" % (len(PAGES) * len(LANGS), len(LANGS), n, BUILD["version"], BUILD["source_hash"]))
    if WARN:
        print("UYARI (%d):" % len(WARN)); [print(" -", w) for w in sorted(set(WARN))]
        if RELEASE: die("release kipinde uyarı kabul edilmez")

if __name__ == "__main__":
    main()
