# -*- coding: utf-8 -*-
"""FFEngine dikey videosu (1080x1920): konuşmacının üstüne binen saydam kartlar ve tam ekran klipler.
Metinler video/ffengine-heygen-1dk.md ile aynıdır. Düzen FFCore v7 ile aynı güvenli bandı kullanır (YouTube Shorts):
kart %45-60 bandında; tam ekran kliplerde içerik 140-1200 px arasında durur, altyazı (Y 1310) ve Shorts arayüzü altta kalır, sağda 130 px boşluk vardır.

Kullanım (sunum worktree kökünden):
  py -3.12 -X utf8 -I video/tools/ffengine_dikey.py <mutlak klasör> [--dil tr|en] [--onizleme] [--yalniz <ad>]
Çıktı: e-bind-*.png (saydam kartlar) ve her klip için kare klasörü (MP4: kodla_mp4.py). --onizleme: her sahne için tek PNG, kartlar koyu zeminde.
Ekran görüntüleri iki dilde aynıdır (kullanıcı kararı 9 Aralık 2026; telefonda ayrıntı okunmaz). Çizimler destedeki göç, üç faz ve mimari görsellerinin dikey karşılığıdır.
Görünüm düz tasarımdır: renk geçişi ve parıltı yok, vurgu tek renk (turuncu)."""
import os, pathlib, argparse
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--dil", choices=["tr", "en"], default="tr")
ap.add_argument("--onizleme", action="store_true"); ap.add_argument("--yalniz", default="")
a = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[2]
IMG = (ROOT / "ffcore-sunum" / "img").as_uri() + "/"
EIMG = (ROOT / "ffengine-sunum" / "img").as_uri() + "/"
CSS = (ROOT / "deckkit" / "deck.css").read_text(encoding="utf-8") + (ROOT / "ffcore-sunum" / "style.css").read_text(encoding="utf-8")
ACC = "#FF8A3D"
L = {
 "tr": dict(
    sorular=["Yüksek lisans bedeli", "Yavaş aktarım", "Standartsız aktarım", "Baştan başlayan yükleme", "Tercih edilmeyen legacy araçlar"],
    teshis="Pahalı, yavaş, dağınık.", ad="Kurumsal veri entegrasyon motoru", secim=("Açık çekirdek,", "seçim sizde"),
    goc_kart=("Mevcut ETL geliştirmeleriniz", "elle yeniden yazılmaz"),
    c_ekran="Akış ekrandan, birkaç seçimle", bar_ekran="Flow Studio · Airflow için form arayüzü (gerçek ekran)", sec=["Kaynak", "Hedef", "Yükleme yöntemi"],
    c_git="Açık çekirdek, akışlar kendi Git'inizde", git=[("Ekrandaki seçim", "akış tanımı"), ("Tek biçim", "her akış aynı standartta"), ("Kendi Git'iniz", "kim, neyi, ne zaman")], bar_git="Sürüm geçmişi (gerçek ekran)",
    c_akis="Streaming ile sabit bellek, bölüm bölüm", faz=[("Plan", "bölüm planı çıkar"), ("Prepare", "hedef hazırlanır"), ("Run", "veri streaming ile taşınır")], bolum="Bölüm", tekrar="yalnız bu bölüm yeniden denenir",
    c_ortam="İstediğiniz ortam, tek aktarım motoru", ortam=[("Apache Airflow", "güçlendirilir"), ("AWS Lambda", "sunucusuz"), ("Bağımsız", "Docker, komut satırı")], motor=("FFEngine", "tek aktarım motoru"), kaynak="Kaynak", hedef="Hedef", ayni="aynı tanım",
    c_gov="Köken ve şema değişikliği tek ekranda", gov_etiket="Airflow'da çalışan akışlar için", gov_bar=("Genel bakış (gerçek ekran)", "Şema sapması (gerçek ekran)"),
    c_goc="Migration: elle yeniden yazmak yok", pilot_etiket="Pilotla birlikte gelir",
    goc=[("Mevcut ETL geliştirmeleriniz", "salt okunur taranır, sizin ağınızda"), ("Dönüşüm aracı", "aylar değil, günler içinde çevirir"), ("FFEngine'de çalışır", "sürümlü yapılandırma")],
    c_par="Pilotta eski ve yeni yan yana", eski="Eski sistem", yeni="FFEngine", zincir="seçtiğiniz iş zinciri", karsi="Çıktılar satır satır karşılaştırılır", karar="Kararı sonuca bakarak verirsiniz",
    son=("Veri aktarımında", "modern tek standart")),
 "en": dict(
    sorular=["High licence cost", "Slow transfers", "No common standard", "Loads that start over", "Legacy tools nobody wants"],
    teshis="Expensive, slow, inconsistent.", ad="Enterprise data integration engine", secim=("Open core,", "your choice"),
    goc_kart=("Your existing ETL jobs", "are not rewritten by hand"),
    c_ekran="Set up on screen, with a few choices", bar_ekran="Flow Studio · form UI for Airflow (real screen)", sec=["Source", "Target", "Load method"],
    c_git="Open core, pipelines in your own Git", git=[("Choices on screen", "pipeline definition"), ("One format", "every pipeline to the same standard"), ("Your own Git", "who, what, when")], bar_git="Revision history (real screen)",
    c_akis="Streaming at constant memory, partition by partition", faz=[("Plan", "partition plan"), ("Prepare", "target made ready"), ("Run", "data moves as a stream")], bolum="Partition", tekrar="only this partition retries",
    c_ortam="Any runtime you choose, one transfer engine", ortam=[("Apache Airflow", "made stronger"), ("AWS Lambda", "serverless"), ("Standalone", "Docker, command line")], motor=("FFEngine", "one transfer engine"), kaynak="Source", hedef="Target", ayni="same definition",
    c_gov="Lineage and schema changes on one screen", gov_etiket="For pipelines running on Airflow", gov_bar=("Overview (real screen)", "Schema drift (real screen)"),
    c_goc="Migration: no rewriting by hand", pilot_etiket="Comes with the pilot",
    goc=[("Your existing ETL jobs", "scanned read-only, inside your network"), ("Conversion tool", "converts in days, not months"), ("Runs on FFEngine", "versioned configuration")],
    c_par="In the pilot, old and new side by side", eski="Old system", yeni="FFEngine", zincir="a job chain you choose", karsi="Outputs are compared row by row", karar="You decide on the result",
    son=("For data transfer,", "one modern standard")),
}[a.dil]

# ---------- kartlar (saydam PNG) ----------
def card(inner): return '<div class="card">%s</div>' % inner
def dots(n, t): return '<div class="dots" style="grid-template-columns:repeat(%d,1fr)">%s</div>' % (t, "".join('<i%s></i>' % (' class="on"' if i < n else "") for i in range(t)))
NS = len(L["sorular"])
KART = [("e-bind-soru-%d" % (i + 1), card('<div class="n">%d / %d</div><h3>%s</h3>' % (i + 1, NS, t)) + dots(i + 1, NS)) for i, t in enumerate(L["sorular"])]
KART += [
 ("e-bind-teshis", card('<h3>%s</h3>' % L["teshis"])),
 ("e-bind-ffengine", card('<img class="lock" src="%sffengine-lockup-dark.png" alt=""><h3 class="s">%s</h3>' % (IMG, L["ad"]))),
 ("e-bind-goc", card('<div class="n">MIGRATION</div><h3 class="s">%s</h3><h3 style="color:%s">%s</h3>' % (L["goc_kart"][0], ACC, L["goc_kart"][1]))),
]
KART_CSS = """
:root{--border:#363852;--text:#f4f1ff;--muted:#75728c;--sub:#b9b6cc}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1920px;overflow:hidden;background:%s;color:var(--text);font-family:'Segoe UI','Inter',system-ui,sans-serif}
.card{position:absolute;left:60px;right:180px;bottom:620px;min-height:300px;border:1.5px solid var(--border);border-radius:14px;padding:44px 56px 44px 72px;display:flex;flex-direction:column;justify-content:center;background:#1c1d28;overflow:hidden}
.card::before{content:"";position:absolute;left:0;top:0;bottom:0;width:10px;background:#FF8A3D}
.card .n{font-size:28px;font-weight:700;letter-spacing:3px;color:var(--muted);margin-bottom:20px}
.card h3{font-size:66px;line-height:1.14;font-weight:700;text-wrap:balance}
.card h3.s{font-size:50px;line-height:1.2;font-weight:600}
.card .lock{height:92px;width:auto;display:block;margin-bottom:26px;align-self:flex-start}
.dots{position:absolute;left:60px;right:180px;top:1316px;display:grid;gap:16px}
.dots i{display:block;height:8px;border-radius:4px;background:#363852}.dots i.on{background:#FF8A3D}
"""

# ---------- klipler ----------
def box(t, s, cls=""): return '<div class="bx step %s"><b>%s</b><small>%s</small></div>' % (cls, t, s)
ARR = '<div class="ar step">↓</div>'
def shot(src, x, y, w, h, width, marks=""):
    k = width / float(w)
    return ('<div class="shot" style="width:%dpx;height:%dpx"><img src="%s" alt="" style="left:%dpx;top:%dpx;width:%dpx">%s</div>'
            % (width, round(h * k), src, round(-x * k), round(-y * k), round(NAT[src][0] * k),
               "".join('<i class="mk step" style="left:%dpx;top:%dpx;width:%dpx;height:%dpx"><em>%s</em></i>' % (round((mx - x) * k) - 4, round((my - y) * k) - 4, round(mw * k) + 8, round(mh * k) + 8, t) for mx, my, mw, mh, t in marks)))
FS, REV = EIMG + "flow_studio_ui_v3.png", (ROOT.parent / "site" / "site" / "src" / "img" / "engine" / "ff_cap_4_revisions.jpg").as_uri()
GOV1, GOV2 = EIMG + "ff_cap_5_governance_overview.png", EIMG + "ff_cap_7_comparisons.png"
NAT = {FS: (1301, 943), REV: (1288, 386), GOV1: (1852, 554), GOV2: (1243, 372)}
W = 858   # panel içi genişlik
ekran = ('<div class="panel enter"><div class="bar">%s</div>%s</div>'
         % (L["bar_ekran"], shot(FS, 62, 66, 1236, 870, W, [(491, 149, 386, 36, L["sec"][0]), (888, 149, 386, 36, L["sec"][1]), (703, 540, 551, 36, L["sec"][2])])))
git = ('<div class="panel enter col">%s%s%s%s%s<div class="bar step" style="margin-top:12px">%s</div><div class="step">%s</div></div>'
       % (box(*L["git"][0]), ARR, box(*L["git"][1]), ARR, box(*L["git"][2], cls="on"), L["bar_git"], shot(REV, 40, 14, 1248, 362, W)))
bolumler = "".join('<div class="pt step%s"><b>%s %d</b><span>%s</span></div>' % (" re" if i == 2 else "", L["bolum"], i + 1, "↻" if i == 2 else "✓") for i in range(4))
akis = ('<div class="panel enter col"><div class="row3">%s</div>%s<div class="pts">%s</div><div class="note step">%s</div></div>'
        % ("".join(box(t, s, "on" if t == "Run" else "") for t, s in L["faz"]), ARR, bolumler, L["tekrar"]))
ortam = ('<div class="panel enter col"><div class="row3">%s</div><div class="ar step">↓ &nbsp; ↓ &nbsp; ↓<small>%s</small></div>'
         '<div class="bx step on big"><img src="%sffengine-lockup-dark.png" alt=""><small>%s</small></div>%s<div class="row2 step"><div class="bx"><b>%s</b></div><span>→</span><div class="bx"><b>%s</b></div></div></div>'
         % ("".join(box(t, s) for t, s in L["ortam"]), L["ayni"], IMG, L["motor"][1], ARR, L["kaynak"], L["hedef"]))
gov = ('<div class="panel enter col"><img class="glock step" src="%sffgov-lockup-dark.png" alt=""><div class="tag step">%s</div><div class="bar step">%s</div><div class="step">%s</div>'
       '<div class="bar step" style="margin-top:18px">%s</div><div class="step">%s</div></div>'
       % (IMG, L["gov_etiket"], L["gov_bar"][0], shot(GOV1, 0, 0, 1852, 554, W - 26), L["gov_bar"][1], shot(GOV2, 0, 0, 1243, 372, W - 26)))
goc = ('<div class="panel enter col"><div class="tag step">%s</div>%s</div>'
       % (L["pilot_etiket"], ARR.join(box(t, s, "on" if i == 2 else "") for i, (t, s) in enumerate(L["goc"]))))
par = ('<div class="panel enter col"><div class="tag step">%s</div><div class="bx step"><b>%s</b></div>'
       '<div class="row2w"><div class="lane step"><b>%s</b><i></i><i></i><i></i></div><div class="lane step on"><b>%s</b><i></i><i></i><i></i></div></div>%s'
       '<div class="bx step gate"><b>%s</b></div>%s<div class="bx step on"><b>%s</b></div></div>'
       % (L["pilot_etiket"], L["zincir"], L["eski"], L["yeni"], ARR, L["karsi"], ARR, L["karar"]))
fam = "".join('<img class="step" src="%s%s-lockup-dark.png" alt="">' % (IMG, n) for n in ("ffengine", "ffgov", "ffcore"))
son = ('<div class="end"><div class="efam">%s</div><h1 class="step"><span class="l1">%s</span><br><span style="color:%s">%s</span></h1>'
       '<div class="e3 step">fastflowsuite.com</div><div class="e3 e4 step">contact@fastflowsuite.com</div><div class="eco step"><img src="%saxentra-lockup-dark.png" alt=""></div></div>'
       % (fam, L["son"][0], ACC, L["son"][1], IMG))
# (ad, alt başlık, içerik, adım aralığı ms, hareket süresi sn, toplam süre sn)
KLIP = [
 ("e-tam-03-ekran", L["c_ekran"], ekran, 900, 4.0, 12),
 ("e-tam-04-git", L["c_git"], git, 550, 5.0, 12),
 ("e-tam-05-akis", L["c_akis"], akis, 500, 5.6, 14),
 ("e-tam-07-ortam", L["c_ortam"], ortam, 550, 4.6, 12),
 ("e-tam-09-gov", L["c_gov"], gov, 650, 5.4, 14),
 ("e-tam-11-goc", L["c_goc"], goc, 800, 7.6, 14),
 ("e-tam-12-paralel", L["c_par"], par, 700, 7.2, 14),
 ("e-13-kapanis", None, son, 350, 3.4, 8),
]
KLIP_CSS = """
html,body{width:1080px;height:1920px;overflow:hidden;background:#0d0e12;color:var(--text);font-family:'Segoe UI','Inter',system-ui,sans-serif}
.cap{position:absolute;left:50px;right:130px;top:200px;font-size:50px;font-weight:700;line-height:1.18;color:var(--text);text-wrap:balance}
.cap::before{content:"";display:block;width:64px;height:6px;background:#FF8A3D;margin-bottom:18px}
.panel{position:absolute;left:50px;width:900px;top:400px;border:1.5px solid var(--border);border-radius:14px;background:#1c1d28;padding:18px;overflow:hidden}
.panel.col{display:flex;flex-direction:column;align-items:stretch;padding:26px 30px}
.bar{font-size:24px;color:var(--sub);margin:0 0 12px 2px}
.shot{position:relative;overflow:hidden;border-radius:10px}.shot img{position:absolute;max-width:none;height:auto}
.mk{position:absolute;border:5px solid #FF8A3D;border-radius:8px}.mk em{position:absolute;left:-5px;bottom:100%;margin-bottom:4px;background:#FF8A3D;color:#0d0e12;font:700 24px/1 'Segoe UI',sans-serif;padding:6px 10px;border-radius:6px;white-space:nowrap}
.bx{border:1.5px solid var(--border);border-radius:12px;background:#24263a;padding:22px 26px;text-align:center}
.bx b{display:block;font-size:40px;font-weight:700;line-height:1.15}.bx small{display:block;margin-top:8px;font-size:28px;color:var(--sub);line-height:1.2}
.bx.on{border-color:#FF8A3D;border-width:3px}.bx.gate{border-style:dashed;border-color:#b9b6cc}
.bx.big img{height:84px;width:auto;display:block;margin:4px auto 0}
.ar{text-align:center;font-size:40px;line-height:1;color:var(--sub);padding:8px 0}.ar small{display:block;font-size:26px;margin-top:8px;color:var(--sub)}
.row3{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.row3 .bx{padding:22px 10px}.row3 .bx b{font-size:32px}.row3 .bx small{font-size:24px}
.row2{display:grid;grid-template-columns:1fr auto 1fr;gap:18px;align-items:center}.row2 span{font-size:44px;color:#FF8A3D}
.pts{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.pt{border:1.5px solid var(--border);border-radius:12px;background:#24263a;padding:26px 6px;text-align:center}
.pt b{display:block;font-size:26px;font-weight:600;color:var(--sub)}.pt span{display:block;margin-top:14px;font-size:54px;line-height:1;color:var(--text)}
.pt.re{border:3px solid #FF8A3D}.pt.re span{color:#FF8A3D}
.note{margin-top:20px;font-size:32px;color:#FF8A3D;font-weight:600;text-align:center}
.tag{align-self:flex-start;border:2px solid #FF8A3D;color:#FF8A3D;border-radius:999px;padding:8px 20px;font-size:26px;font-weight:700;margin-bottom:20px}
.glock{height:80px;width:auto;display:block;align-self:flex-start;margin:2px 0 18px}
.row2w{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:18px}
.lane{border:1.5px solid var(--border);border-radius:12px;background:#24263a;padding:22px 22px 26px}.lane.on{border:3px solid #FF8A3D}
.lane b{display:block;font-size:34px;text-align:center;margin-bottom:18px}.lane i{display:block;height:16px;border-radius:8px;background:#4a4d6b;margin-top:14px}.lane.on i{background:#FF8A3D}
.end{position:absolute;left:70px;right:70px;top:300px;text-align:center}
.end h1{margin-top:44px;font-size:76px;line-height:1.14;font-weight:800;letter-spacing:-1px}.end h1 .l1{font-size:52px;white-space:nowrap;letter-spacing:-.6px}
.end .e3{margin-top:60px;font-size:46px;font-weight:600}.end .e4{margin-top:14px;font-weight:400;color:var(--sub)}
.end .efam{display:flex;align-items:center;justify-content:center;gap:48px;margin-bottom:80px}.end .efam img{height:84px;width:auto;display:block}
.end .eco{margin:70px auto 0;padding-top:40px;border-top:1px solid var(--border);width:560px}.end .eco img{height:104px;width:auto;display:block;margin:0 auto}
"""
SETUP = """(step) => {
  const ease = 'cubic-bezier(.16,1,.3,1)';
  const cap = document.querySelector('.cap');
  if (cap) cap.animate([{opacity: 0, transform: 'translateY(20px)'}, {opacity: 1, transform: 'none'}], {duration: 500, delay: 100, easing: ease, fill: 'both'});
  document.querySelectorAll('.enter').forEach(e => e.animate([{opacity: 0, transform: 'translateY(56px)'}, {opacity: 1, transform: 'none'}], {duration: 650, delay: 250, easing: ease, fill: 'both'}));
  [...document.querySelectorAll('.step')].forEach((e, i) => e.animate([{opacity: 0, transform: 'translateY(24px)'}, {opacity: 1, transform: 'none'}], {duration: 550, delay: 600 + i * step, easing: ease, fill: 'both'}));
  document.querySelectorAll('.lane i').forEach((e, i) => e.animate([{transform: 'scaleX(0)', transformOrigin: 'left'}, {transform: 'scaleX(1)', transformOrigin: 'left'}], {duration: 900, delay: 2600 + (i % 3) * 450, easing: 'ease-out', fill: 'both'}));
  document.getAnimations().forEach(x => x.pause());
  const c = document.querySelector('.cap'), p = document.querySelector('.panel');
  if (c && p) {   // alt başlık ve panel birlikte 140-1200 bandında ortalanır
    const gap = 34, h = c.offsetHeight + gap + p.offsetHeight, top = Math.round(140 + (1060 - h) / 2);
    c.style.top = top + 'px'; p.style.top = (top + c.offsetHeight + gap) + 'px';
    return {top: top, bottom: top + h, over: p.scrollWidth > p.clientWidth + 1};
  }
  const e = document.querySelector('.end').getBoundingClientRect(); return {top: Math.round(e.top), bottom: Math.round(e.bottom), over: document.querySelector('.l1').getBoundingClientRect().width > 940};
}"""
os.makedirs(a.out, exist_ok=True)
FPS = 30
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1080, "height": 1920})
    for name, inner in KART:
        if a.yalniz and name != a.yalniz: continue
        f = pathlib.Path(a.out) / (name + ".html")
        f.write_text('<!doctype html><html lang="%s"><head><meta charset="utf-8"><style>%s</style></head><body>%s</body></html>' % (a.dil, KART_CSS % ("#3a3f55" if a.onizleme else "transparent"), inner), encoding="utf-8", newline="\n")
        pg.goto(f.resolve().as_uri()); pg.wait_for_timeout(300)
        bx = pg.evaluate("() => { const c = document.querySelector('.card'), r = c.getBoundingClientRect(); return {top: Math.round(r.top), bottom: Math.round(r.bottom), over: c.scrollWidth > c.clientWidth + 1}; }")
        assert bx["top"] >= 900 and bx["bottom"] <= 1302 and not bx["over"], (name, bx)   # yüze ve Shorts alt kaplamasına taşmaz
        pg.screenshot(path=os.path.join(a.out, name + ".png"), omit_background=not a.onizleme)
        f.unlink(); print(name, bx)
    for name, cap, content, step, move, total in KLIP:
        if a.yalniz and name != a.yalniz: continue
        html = ('<!doctype html><html lang="%s"><head><meta charset="utf-8"><style>%s%s</style></head><body>%s%s</body></html>'
                % (a.dil, CSS, KLIP_CSS, '<div class="cap">%s</div>' % cap if cap else "", content))
        f = pathlib.Path(a.out) / (name + ".html"); f.write_text(html, encoding="utf-8", newline="\n")
        pg.goto(f.resolve().as_uri()); pg.wait_for_timeout(500)
        bx = pg.evaluate(SETUP, step)
        lim = 1200 if cap else 1700
        assert bx["top"] >= 140 and bx["bottom"] <= lim and not bx["over"], (name, bx)
        seek = lambda ms: pg.evaluate("(t) => document.getAnimations().forEach(x => x.currentTime = t)", ms)
        n_anim = pg.evaluate("() => Math.max(...document.getAnimations().map(x => x.effect.getComputedTiming().endTime))")
        assert n_anim <= move * 1000, (name, n_anim, move)   # hareket klibin hareketli bölümünde biter
        if a.onizleme:
            seek(60000); pg.screenshot(path=os.path.join(a.out, name + ".png"))
        else:
            d = os.path.join(a.out, name); os.makedirs(d, exist_ok=True)
            for i in range(int(FPS * move)):
                seek(i * 1000.0 / FPS); pg.screenshot(path=os.path.join(d, "f%05d.png" % i))
            pathlib.Path(d, "sure.txt").write_text(str(total), encoding="ascii")
        f.unlink(); print(name, bx)
    b.close()
