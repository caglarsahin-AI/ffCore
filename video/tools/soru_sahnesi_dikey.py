# -*- coding: utf-8 -*-
"""Dikey video (1080x1920) soru sahnesi: konuşmacı üstte, altta her soruda değişen tek büyük kart ve ilerleme çizgileri.
Kare kare PNG üretir (30 fps, deterministik: animasyon zamanı her karede elle verilir); MP4 için tools/kodla_mp4.py.

Kullanım (sunum worktree kökünden):
  py -3.12 -X utf8 -I video/tools/soru_sahnesi_dikey.py <kare_klasörü> [--onizleme] [--zaman 2.0,7.2,11.5,17.2,21.5] [--sure 27]
--zaman: her kartın belirdiği saniye. Varsayılan, seslendirme metninden tahmindir (130 kelime/dk, sorular arası 0,6 sn);
HeyGen sesi üretilince gerçek sürelerle yeniden verilir.
--parcali: tek uzun video yerine her soru için ayrı kare klasörü (soru-1 … soru-5). Önerilen yol budur: HeyGen'de her soru
kendi sahnesi olur ve süreyi ses belirler; seslendirme süresini önceden bilmek gerekmez. --zaman ve --sure bu kipte etkisizdir.
--onizleme: konuşmacının yerini kesik çizgiyle gösterir (HeyGen'e yüklenmez).
Görünüm destenin düz tasarımına uyar (ffcore-sunum/style.css): renk geçişi ve parıltı yok, vurgu tek renk (turuncu).
Arka plan: sunumdaki ağ görseli (soru bölümünde ürün gösterilmez; kullanıcı kararı 6 Aralık 2026).
Başlıklar pazarlama/mesaj-cercevesi.md "Beş sorun" tablosuyla aynıdır (ad öbeği, alt açıklama yok; kullanıcı kararı 6 Aralık 2026)."""
import os, sys, pathlib, argparse
from playwright.sync_api import sync_playwright

# Sıra (kullanıcı kararı 6 Aralık 2026): video veri sorusuyla açılır; destedeki "Beş sorun" slaydının sırası değişmez.
TITLES_TR = ["Kontrolsüz veri paylaşımı", "Dağınık bilgi, geç cevap", "Denetimsiz YZ asistanları",
             "Her asistana yeni yazılım işi", "Görünmeyen model maliyeti"]
TITLES_EN = ["Uncontrolled data sharing", "Scattered knowledge, slow answers", "Unsupervised AI assistants",
             "A software project for every assistant", "Invisible model costs"]
ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--onizleme", action="store_true"); ap.add_argument("--parcali", action="store_true"); ap.add_argument("--dil", choices=["tr", "en"], default="tr")
ap.add_argument("--zaman", default="2.0,7.2,11.5,17.2,21.5"); ap.add_argument("--sure", type=float, default=27.0)
a = ap.parse_args()
TITLES = TITLES_EN if a.dil == "en" else TITLES_TR
T = [float(x) * 1000 for x in a.zaman.split(",")]
assert len(T) == len(TITLES) and T == sorted(T) and T[-1] < a.sure * 1000
os.makedirs(a.out, exist_ok=True)
# arka plan: sunumdaki ağ görseli (ffcore-sunum/img/bg-network.jpg), karartılmış; görseldeki küçük siluet kare dışında kalacak biçimde büyütülür
NET = (pathlib.Path(__file__).resolve().parents[2] / "ffcore-sunum" / "img" / "bg-network.jpg").as_uri()
cards = "".join('<div class="card"><div class="n">%d / 5</div><h3>%s</h3></div>' % (i + 1, t) for i, t in enumerate(TITLES))
ph = '<div class="ph">%s</div>' % ("Speaker" if a.dil == "en" else "Konuşmacı") if a.onizleme else ""
HTML = """<!doctype html><html lang="%s"><head><meta charset="utf-8"><style>
:root{--bg:#0d0e12;--border:#363852;--text:#f4f1ff;--muted:#75728c}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1920px;overflow:hidden;background:var(--bg);color:var(--text);font-family:'Segoe UI','Inter',system-ui,sans-serif}
.bg{position:absolute;inset:0;background:var(--bg)}
.net{position:absolute;inset:0;background:url(%s) center -40px/auto 3360px no-repeat;opacity:.38}
.shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(10,14,26,.55) 0%%,rgba(10,14,26,.30) 45%%,rgba(10,14,26,.82) 100%%)}
.ph{position:absolute;left:50%%;top:110px;width:800px;height:1010px;margin-left:-400px;border:3px dashed #4a4d6a;border-radius:400px 400px 40px 40px;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:40px}
.card{position:absolute;left:60px;right:60px;top:1250px;height:340px;border:1.5px solid var(--border);border-radius:14px;padding:0 56px 0 72px;display:flex;flex-direction:column;justify-content:center;
 background:#1c1d28;overflow:hidden;opacity:0}
.card::before{content:"";position:absolute;left:0;top:0;bottom:0;width:10px;background:#FF8A3D}
.card .n{font-size:28px;font-weight:700;letter-spacing:3px;color:var(--muted);margin-bottom:20px}
.card h3{font-size:68px;line-height:1.14;font-weight:700}
.dots{position:absolute;left:60px;right:60px;top:1650px;display:grid;grid-template-columns:repeat(5,1fr);gap:16px}
.dots i{display:block;height:8px;border-radius:4px;background:#363852}
</style></head><body><div class="bg"></div><div class="net"></div><div class="shade"></div>%s%s<div class="dots">%s</div></body></html>""" % (a.dil, NET, ph, cards, "<i></i>" * len(TITLES))
page = pathlib.Path(a.out) / "sahne.html"; page.write_text(HTML, encoding="utf-8", newline="\n")
SETUP = """(T) => {
  const cards = [...document.querySelectorAll('.card')], dots = [...document.querySelectorAll('.dots i')];
  cards.forEach((c, i) => {
    c.animate([{opacity: 0, transform: 'translateY(64px)'}, {opacity: 1, transform: 'none'}], {duration: 650, delay: T[i], easing: 'cubic-bezier(.16,1,.3,1)', fill: 'both'});
    if (i < cards.length - 1) c.animate([{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateY(-40px)'}], {duration: 320, delay: T[i + 1] - 320, easing: 'ease-in', fill: 'forwards'});
    dots[i].animate([{background: '#363852'}, {background: '#FF8A3D'}], {duration: 400, delay: T[i], easing: 'ease-out', fill: 'both'});
  });
  document.getAnimations().forEach(x => x.pause());
  return cards.map(c => { const h = c.querySelector('h3'); return h.scrollWidth > h.clientWidth + 1 || c.scrollHeight > c.clientHeight + 1; });
}"""
FPS = 30
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1080, "height": 1920})
    pg.goto(page.as_uri()); pg.wait_for_timeout(300)
    over = pg.evaluate(SETUP, T); assert not any(over), over
    seek = lambda ms: pg.evaluate("(t) => document.getAnimations().forEach(x => x.currentTime = t)", ms)
    if a.parcali:
        # her soru ayrı klip: önceki kartın çıkışı + yeni kartın girişi (yaklaşık 1,3 sn hareket). Son kare kodla_mp4.py --tut ile uzatılır;
        # HeyGen'de her soru kendi sahnesi olur, sahnenin süresini ses belirler, klip fazlası kesilir. Böylece ses süresini beklemek gerekmez.
        total = 0
        for i, t0 in enumerate(T):
            d = os.path.join(a.out, "soru-%d" % (i + 1)); os.makedirs(d, exist_ok=True)
            start = t0 - (320 if i else 200); n = int(FPS * 1.3)
            for f in range(n):
                seek(start + f * 1000.0 / FPS); pg.screenshot(path=os.path.join(d, "f%05d.png" % f))
            total += n
    else:
        total = int(FPS * a.sure)
        for f in range(total):
            seek(f * 1000.0 / FPS); pg.screenshot(path=os.path.join(a.out, "f%05d.png" % f))
    b.close()
print("kare", total, "taşma yok")
