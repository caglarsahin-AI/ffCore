# -*- coding: utf-8 -*-
"""Dikey video (1080x1920): soru bölümünden sonraki sahneler. Her sahne ayrı kliptir; kısa bir giriş hareketi, sonra son kare durur.
HeyGen'de her sahnenin arka planına kendi klibi konur, süreyi ses belirler (bkz. soru_sahnesi_dikey.py --parcali).

Yerleşim: konuşmacı üstte; altta kısa alt başlık ve içerik paneli (gerçek konsol ekranından kesit, çizim ya da temsili sohbet).
Arka plan: "Buna FFCore diyoruz" cümlesine kadar sunumdaki ağ görseli, sonrasında ürün ailesi (dikey/arka-aile.png; önce
aile_arka_plani_dikey.py çalıştırılmış olmalı). Kapanış kartında konuşmacı yoktur.

Kullanım (sunum worktree kökünden):
  py -3.12 -X utf8 -I video/tools/sahneler_dikey.py <kare_klasörü>             # her sahne için kare klasörü (MP4: kodla_mp4.py)
  py -3.12 -X utf8 -I video/tools/sahneler_dikey.py <klasör> --onizleme        # sahne başına tek PNG, konuşmacının yeri işaretli
  --dil en                                                                      # İngilizce metinler (varsayılan tr)
Görünüm destenin düz tasarımına uyar (ffcore-sunum/style.css): renk geçişi ve parıltı yok, vurgu tek renk (turuncu).
Metinler video/ffcore-heygen-1dk.md sahne planındaki alt başlıklarla aynıdır; rakamlar kurgusaldır."""
import os, pathlib, argparse
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--onizleme", action="store_true"); ap.add_argument("--dil", choices=["tr", "en"], default="tr"); ap.add_argument("--yalniz", default="")
ap.add_argument("--tam", action="store_true")   # konuşmacısız tam ekran düzen: yalnız alt başlıklı içerik sahneleri, blok dikeyde ortalanır, ad "tam-" ile başlar
a = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[2]
IMG = (ROOT / "ffcore-sunum" / "img").as_uri() + "/"
NET = IMG + "bg-network.jpg"
AILE = (ROOT / "video" / "dikey" / "arka-aile.png"); assert AILE.exists(), "önce aile_arka_plani_dikey.py"
LOGO = (ROOT / "video" / "ffcore-logo.png").as_uri()
CSS = (ROOT / "deckkit" / "deck.css").read_text(encoding="utf-8") + (ROOT / "ffcore-sunum" / "style.css").read_text(encoding="utf-8")   # düz tasarım ortak stili ezer
def part(name):
    for d in (ROOT / "ffcore-sunum" / "parts", ROOT / "deckkit" / "parts"):
        q = d / (name + ".svg")
        if q.exists(): return q.read_text(encoding="utf-8")
    raise FileNotFoundError(name)
def crop(name, x, y, w, h, scale):
    return ('<div style="width:%dpx;height:%dpx;overflow:hidden;position:relative;border-radius:10px;flex:none">'
            '<img src="%s%s-dark.png" alt="" style="position:absolute;left:%dpx;top:%dpx;width:%dpx;max-width:none;height:auto"></div>'
            % (round(w * scale), round(h * scale), IMG, name, round(-x * scale), round(-y * scale), round(1280 * scale)))
K = 940 / 990.0
cite = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h6M9 16h6"/></svg>'
# Metinler iki dilde. Sohbet örneği açıklama gerektirmeyen bir İK sorusudur; ikinci soru kaynaklarda olmadığı için cevaplanmaz (kullanıcı kararı 6 Aralık 2026).
L = {
 "tr": dict(q1="Evlilik izni kaç gün?", a1="Evlilik izni <b>3 iş günüdür</b>.", src="<b>Kaynak:</b> İK yönetmeliği › Mazeret izinleri",
            q2="Bayram ikramiyesi ne zaman yatacak?", a2="Bu bilgi kaynaklarımda yok; İK ekibine iletiyorum.",
            teshis="Kimse tam bilmiyor.", cevap="Kaynaklı, yetkinize göre cevap", veri="Kişisel veri maskeli", merkez="Bütün asistanlar tek merkezde",
            kurulum="Yeni asistan ekrandan kurulur", harcama="Harcama tek ekranda, bütçe sizde", vaat=("Sistemlerinize entegre YZ asistanları,", "kontrol sizde"),
            pilot=("6 hafta · 2 senaryo", "sayılarla gösteriyoruz"),
            aile_cap="Üç ürün, tek aile", aile=("Veriyi toplar ve standartlaştırır", "Verinin kökenini izler", "Veriyi YZ asistanlarına açar"), sub="Kurumsal Yapay Zeka Platformu", cizim="veri-siniri",
            merkez_k=[("10c2-overview", 268, 200, 990, 216), ("10c2-overview", 268, 742, 990, 306)], kurulum_k=[("10bp2-agent-wizard-tools", 268, 108, 990, 500)],
            harcama_k=[("10c2-usage", 268, 268, 990, 306), ("10c2-usage", 268, 986, 990, 160)]),
 "en": dict(q1="How many days of marriage leave do I get?", a1="Marriage leave is <b>3 working days</b>.", src="<b>Source:</b> HR policy › Special leave",
            q2="When will the holiday bonus be paid?", a2="That is not in my sources; I am forwarding it to HR.",
            teshis="Nobody quite knows.", cevap="Sourced answers, within your permissions", veri="Personal data masked", merkez="All assistants in one place",
            kurulum="New assistants, set up on screen", harcama="Spending on one screen, your budget", vaat=("AI assistants integrated with your systems,", "under your control"),
            pilot=("6 weeks · 2 scenarios", "measured results"),
            aile_cap="Three products, one family", aile=("Collects and standardises your data", "Tracks where the data came from", "Opens the data to AI assistants"), sub="Enterprise AI Platform", cizim="veri-siniri-en",
            merkez_k=[("10c2-overview-en", 268, 224, 990, 216), ("10c2-overview-en", 268, 766, 990, 196)], kurulum_k=[("10bp2-agent-wizard-tools-en", 268, 108, 990, 524)],
            harcama_k=[("10c2-usage-en", 268, 268, 990, 306), ("10c2-usage-en", 268, 986, 990, 160)]),
}[a.dil]
CHAT = ('<div class="chat" style="zoom:2.25;font-size:13px;gap:10px;padding:10px;width:418px">'
        '<div class="bub u step">%s</div><div class="bub a step">%s<div class="src">%s<span>%s</span></div></div>'
        '<div class="bub u step">%s</div><div class="bub a step" style="border-color:var(--warn)">%s</div></div>') % (L["q1"], L["a1"], cite, L["src"], L["q2"], L["a2"])
GRAD = "color:#FF8A3D"   # vurgu tek renk; destenin düz tasarımı (ffcore-sunum/style.css), renk geçişi yok
def text_card(l1, l2=None):
    return ('<div class="tcard enter"><h3>%s</h3>%s</div>' % (l1, '<h3 style="%s">%s</h3>' % (GRAD, l2) if l2 else ""))
def end(sub, l1, l2):
    # Düzen destenin kapanış slaydıyla aynı (kullanıcı kararı 6 Aralık 2026): üstte üç ürün sırayla, ortada vaat ve iletişim, en altta firma en son.
    fam = "".join('<img class="step" src="%s%s-lockup-dark.png" alt="">' % (IMG, n) for n in ("ffcore", "ffengine", "ffgov"))
    return ('<div class="end"><div class="efam">%s</div>'
            '<h1 class="step"><span class="l1">%s</span><br><span style="%s">%s</span></h1><div class="e3 step">fastflowsuite.com</div><div class="e3 e4 step">contact@fastflowsuite.com</div>'
            '<div class="eco step"><img src="%saxentra-lockup-dark.png" alt=""></div></div>'
            % (fam, sub, GRAD, l2, IMG))   # ilk satır ürün tanımı (kullanıcı kararı 6 Aralık 2026), ikinci satır vaadin sonu
# Ürün ailesi sahnesi (kullanıcı kararı 6 Aralık 2026): üç ürünün logosu ve birer satırlık işi, veri toplamadan başlayarak sırayla belirir.
AILE_PANEL = '<div class="panel enter fam">%s</div>' % "".join(
    '<div class="frow step"><img src="%s%s-lockup-dark.png" alt=""><span>%s</span></div>' % (IMG, n, t)
    for n, t in zip(("ffengine", "ffgov", "ffcore"), L["aile"]))
# (dosya adı, arka plan, konuşmacı bölgesi, alt başlık, içerik, adım aralığı ms, hareket süresi sn, toplam süre sn)
# Onay ekranı sahnesi yok (kullanıcı kararı 6 Aralık 2026). Konsol kesitleri dile göre seçilir (L içindeki *_k): Türkçe ve İngilizce arayüz ayrı çekimdir,
# yerleşimleri birkaç piksel farklıdır. Tutarlar dolardır (mkt-ekran çekimi 6 Aralık 2026; görüntüler ffcore-sunum/img).
S = [
 ("02-teshis", "net", "buyuk", None, text_card(L["teshis"]), 0, 1.3, 8),
 ("03-cevap", "net", "ust", L["cevap"], '<div class="panel enter">%s</div>' % CHAT, 1300, 5.6, 14),
 ("04-veri", "net", "ust", L["veri"], '<div class="panel enter" style="padding:22px 16px">%s</div>' % part(L["cizim"]), 0, 1.3, 12),
 ("05-tek-merkez", "net", "ust", L["merkez"], '<div class="panel enter stack">%s</div>' % "".join(crop(*c, K) for c in L["merkez_k"]), 0, 1.3, 12),
 ("06-kurulum", "net", "ust", L["kurulum"], '<div class="panel enter stack">%s</div>' % "".join(crop(*c, K) for c in L["kurulum_k"]), 0, 1.3, 12),
 ("07-harcama", "net", "ust", L["harcama"], '<div class="panel enter stack">%s</div>' % "".join(crop(*c, K) for c in L["harcama_k"]), 0, 1.3, 12),
 ("08-vaat", "aile", "orta", None, text_card(*L["vaat"]), 0, 1.3, 12),
 ("09-aile", "duz", "ust", L["aile_cap"], AILE_PANEL, 1200, 4.6, 14),
 ("10-pilot", "aile", "orta", None, text_card(*L["pilot"]), 0, 1.3, 12),
 ("11-kapanis", "duz", None, None, end(L["sub"], *L["vaat"]), 350, 3.4, 8),
]
BASE = "#0d0e12"   # düz zemin, parıltı yok
BG = {"net": '<div class="l" style="background:#0d0e12"></div><div class="l" style="background:url(%s) center -40px/auto 3360px no-repeat;opacity:.38"></div>'
             '<div class="l" style="background:linear-gradient(180deg,rgba(10,14,26,.55) 0%%,rgba(10,14,26,.30) 45%%,rgba(10,14,26,.82) 100%%)"></div>' % NET,
      "aile": '<div class="l" style="background:url(%s) center/cover"></div>' % AILE.as_uri(),
      "duz": '<div class="l" style="background:%s"></div>' % BASE}
PH = {"buyuk": (110, 800, 1010), "ust": (70, 620, 780), "orta": (560, 560, 640)}   # top, width, height
STYLE = """
html,body{width:1080px;height:1920px;overflow:hidden;background:#0d0e12;color:var(--text);font-family:'Segoe UI','Inter',system-ui,sans-serif}
.l{position:absolute;inset:0}
.ph{position:absolute;left:50%;border:3px dashed #5a5d7a;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:40px}
.cap{position:absolute;left:60px;right:60px;top:896px;font-size:46px;font-weight:700;line-height:1.2;color:var(--text);text-align:left}
.cap::before{content:"";display:block;width:64px;height:6px;background:#FF8A3D;margin-bottom:18px}
.panel{position:absolute;left:50px;right:50px;top:1040px;border:1.5px solid var(--border);border-radius:14px;background:#1c1d28;padding:18px;overflow:hidden}
.panel.stack{display:flex;flex-direction:column;gap:14px;align-items:center}
.panel svg.d{width:100%;height:auto;display:block}
.panel.fam{padding:14px 44px}.frow{padding:38px 0;border-top:1px solid var(--border)}.frow:first-child{border-top:0}
.frow img{height:74px;width:auto;display:block}.frow span{display:block;margin-top:18px;font-size:40px;line-height:1.25;color:var(--sub)}
.tcard{position:absolute;left:60px;right:60px;top:1250px;min-height:340px;border:1.5px solid var(--border);border-radius:14px;padding:56px 56px 56px 72px;display:flex;flex-direction:column;justify-content:center;
 background:#1c1d28;overflow:hidden}
.tcard::before{content:"";position:absolute;left:0;top:0;bottom:0;width:10px;background:#FF8A3D}
.tcard h3{font-size:62px;line-height:1.16;font-weight:700;display:block}
.end{position:absolute;left:70px;right:70px;top:470px;text-align:center}
.end .e1{display:flex;align-items:center;justify-content:center;gap:26px;font-size:84px;font-weight:800;letter-spacing:-1px}.end .e1 img{width:150px;height:150px;border-radius:34px}
.end .e2{margin-top:44px;font-size:30px;letter-spacing:5px;text-transform:uppercase;color:var(--sub)}
.end h1{margin-top:44px;font-size:76px;line-height:1.14;font-weight:800;letter-spacing:-1px}
.end h1 .l1{font-size:58px;white-space:nowrap;letter-spacing:-.6px}.end .e3{margin-top:70px;font-size:46px;font-weight:600}.end .e4{margin-top:14px;font-weight:400;color:var(--sub)}
.end .efam{display:flex;align-items:center;justify-content:center;gap:48px;margin-bottom:90px}.end .efam img{height:84px;width:auto;display:block}
.end .eco{margin:90px auto 0;padding-top:44px;border-top:1px solid var(--border);width:560px}.end .eco img{height:104px;width:auto;display:block;margin:0 auto}
"""
SETUP = """(step) => {
  const ease = 'cubic-bezier(.16,1,.3,1)';
  const cap = document.querySelector('.cap');
  if (cap) cap.animate([{opacity: 0, transform: 'translateY(20px)'}, {opacity: 1, transform: 'none'}], {duration: 500, delay: 100, easing: ease, fill: 'both'});
  document.querySelectorAll('.enter').forEach(e => e.animate([{opacity: 0, transform: 'translateY(56px)'}, {opacity: 1, transform: 'none'}], {duration: 650, delay: 250, easing: ease, fill: 'both'}));
  [...document.querySelectorAll('.step')].forEach((e, i) => e.animate([{opacity: 0, transform: 'translateY(24px)'}, {opacity: 1, transform: 'none'}], {duration: 550, delay: 500 + i * step, easing: ease, fill: 'both'}));
  document.getAnimations().forEach(x => x.pause());
  const p = document.querySelector('.panel, .tcard, .end'); const r = p.getBoundingClientRect();
  return {bottom: Math.round(r.bottom), top: Math.round(r.top)};
}"""
os.makedirs(a.out, exist_ok=True)
FPS = 30
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1080, "height": 1920})
    for name, bg, zone, cap, content, step, move, total in S:
        if a.yalniz and name != a.yalniz: continue   # --yalniz <sahne adı>: tek sahne üret
        if a.tam:
            if not (zone == "ust" and cap): continue   # tam ekran yalnız seslendirmeyle oynayan içerik sahneleri içindir (avatar kendi sahnesinde tam ekran durur)
            name, zone = "tam-" + name, None
        ph = ""
        if a.onizleme and zone:
            t, w, h = PH[zone]
            ph = '<div class="ph" style="top:%dpx;width:%dpx;height:%dpx;margin-left:%dpx;border-radius:%dpx %dpx 40px 40px">Konuşmacı</div>' % (t, w, h, -w // 2, w // 2, w // 2)
        html = ('<!doctype html><html lang="%s"><head><meta charset="utf-8"><style>%s%s</style></head><body>%s%s%s%s</body></html>'
                % (a.dil, CSS, STYLE, BG[bg], ph, '<div class="cap">%s</div>' % cap if cap else "", content))
        f = pathlib.Path(a.out) / (name + ".html"); f.write_text(html, encoding="utf-8", newline="\n")
        pg.goto(f.as_uri()); pg.wait_for_timeout(500)
        box = pg.evaluate(SETUP, step)
        assert box["bottom"] <= 1880, (name, box)
        if a.tam:
            # alt başlık ve panel birlikte 0–1720 aralığında ortalanır; alttaki 200 piksel HeyGen altyazısına kalır
            box = pg.evaluate("""() => { const c = document.querySelector('.cap'), p = document.querySelector('.panel');
              const top = c.offsetTop, bottom = p.offsetTop + p.offsetHeight, d = Math.round((1720 - (bottom - top)) / 2) - top;
              c.style.top = (c.offsetTop + d) + 'px'; p.style.top = (p.offsetTop + d) + 'px';
              return {top: c.offsetTop, bottom: p.offsetTop + p.offsetHeight}; }""")
            assert box["top"] >= 60 and box["bottom"] <= 1720, (name, box)
        seek = lambda ms: pg.evaluate("(t) => document.getAnimations().forEach(x => x.currentTime = t)", ms)
        if a.onizleme:
            seek(60000); pg.screenshot(path=os.path.join(a.out, name + ".png"))
        else:
            d = os.path.join(a.out, name); os.makedirs(d, exist_ok=True)
            for i in range(int(FPS * move)):
                seek(i * 1000.0 / FPS); pg.screenshot(path=os.path.join(d, "f%05d.png" % i))
            pathlib.Path(d, "sure.txt").write_text(str(total), encoding="ascii")
        print(name, box)
    b.close()
