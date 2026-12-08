# -*- coding: utf-8 -*-
"""Dikey video (1080x1920): tam ekran konuşmacının üstüne binen saydam kartlar (PNG, alfa kanallı).
HeyGen'de konuşmacı sahnesinde avatar bütün kareyi kaplar; bu kartlar görüntü öğesi olarak eklenir ve kareye sığdırılır.
Her PNG tam kare boyutundadır (1080x1920), yalnız kart ve ilerleme çizgileri çizilidir; konum ayarı gerekmez.
Güvenli bant (YouTube Shorts kaplamaları): kart yüksekliğin %62'sinde biter, sağda 180 px boş kalır; alt %27 ve sağ %12 arayüzün altında kalır.

Kullanım (sunum worktree kökünden):
  py -3.12 -X utf8 -I video/tools/bindirme_dikey.py <klasör> [--dil tr|en] [--onizleme]
--onizleme: saydam yerine koyu zemin üstünde üretir (göz kontrolü için; HeyGen'e yüklenmez).
Görünüm destenin düz tasarımına uyar: renk geçişi ve parıltı yok, vurgu tek renk (turuncu). Metinler video/ffcore-heygen-1dk.md ile aynıdır."""
import os, pathlib, argparse
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--dil", choices=["tr", "en"], default="tr"); ap.add_argument("--onizleme", action="store_true")
a = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[2]
IMG = (ROOT / "ffcore-sunum" / "img").as_uri() + "/"
L = {
 "tr": dict(sorular=["Kontrolsüz veri paylaşımı", "Dağınık bilgi, geç cevap", "Denetimsiz YZ asistanları", "Her asistana yeni yazılım işi", "Görünmeyen model maliyeti"],
            teshis="Kimse tam bilmiyor.", ad="Sistemlerinize entegre YZ asistanları", vaat=("Sistemlerinize entegre YZ asistanları,", "kontrol sizde"),
            analiz=("Önce süreç analizi", "öncelikli senaryo listesi"), pilot=("6 hafta · 2 senaryo", "sayılarla gösteriyoruz")),
 "en": dict(sorular=["Uncontrolled data sharing", "Scattered knowledge, slow answers", "Unsupervised AI assistants", "A software project for every assistant", "Invisible model costs"],
            teshis="Nobody quite knows.", ad="AI assistants integrated with your systems", vaat=("AI assistants integrated with your systems,", "under your control"),
            analiz=("First, a process review", "a prioritised scenario list"), pilot=("6 weeks · 2 scenarios", "measured results")),
}[a.dil]
ACC = "#FF8A3D"
def card(inner): return '<div class="card">%s</div>' % inner
def dots(n, t=5): return '<div class="dots" style="grid-template-columns:repeat(%d,1fr)">%s</div>' % (t, "".join('<i%s></i>' % (' class="on"' if i < n else "") for i in range(t)))
S = [("bind-soru-%d" % (i + 1), card('<div class="n">%d / 5</div><h3>%s</h3>' % (i + 1, t)) + dots(i + 1)) for i, t in enumerate(L["sorular"])]
S += [
 ("bind-teshis", card('<h3>%s</h3>' % L["teshis"])),
 ("bind-ffcore", card('<img class="lock" src="%sffcore-lockup-dark.png" alt=""><h3 class="s">%s</h3>' % (IMG, L["ad"]))),
 ("bind-kontrol", card('<h3 class="s">%s</h3><h3 style="color:%s">%s</h3>' % (L["vaat"][0], ACC, L["vaat"][1]))),
 ("bind-pilot-1", card('<div class="n">1 / 2</div><h3>%s</h3><h3 style="color:%s">%s</h3>' % (L["analiz"][0], ACC, L["analiz"][1])) + dots(1, 2)),
 ("bind-pilot-2", card('<div class="n">2 / 2</div><h3>%s</h3><h3 style="color:%s">%s</h3>' % (L["pilot"][0], ACC, L["pilot"][1])) + dots(2, 2)),
]
HTML = """<!doctype html><html lang="%s"><head><meta charset="utf-8"><style>
:root{--border:#363852;--text:#f4f1ff;--muted:#75728c;--sub:#b9b6cc}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1920px;overflow:hidden;background:%s;color:var(--text);font-family:'Segoe UI','Inter',system-ui,sans-serif}
.card{position:absolute;left:60px;right:180px;bottom:730px;min-height:300px;border:1.5px solid var(--border);border-radius:14px;padding:44px 56px 44px 72px;display:flex;flex-direction:column;justify-content:center;
 background:#1c1d28;overflow:hidden}
.card::before{content:"";position:absolute;left:0;top:0;bottom:0;width:10px;background:#FF8A3D}
.card .n{font-size:28px;font-weight:700;letter-spacing:3px;color:var(--muted);margin-bottom:20px}
.card h3{font-size:66px;line-height:1.14;font-weight:700;text-wrap:balance}
.card h3.s{font-size:50px;line-height:1.2;font-weight:600}
.card .lock{height:92px;width:auto;display:block;margin-bottom:26px;align-self:flex-start}
.dots{position:absolute;left:60px;right:180px;top:1206px;display:grid;grid-template-columns:repeat(5,1fr);gap:16px}
.dots i{display:block;height:8px;border-radius:4px;background:#363852}.dots i.on{background:#FF8A3D}
</style></head><body>%s</body></html>"""
os.makedirs(a.out, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1080, "height": 1920})
    for name, inner in S:
        f = pathlib.Path(a.out) / (name + ".html")
        f.write_text(HTML % (a.dil, "#3a3f55" if a.onizleme else "transparent", inner), encoding="utf-8", newline="\n")
        pg.goto(f.resolve().as_uri()); pg.wait_for_timeout(300)
        box = pg.evaluate("() => { const c = document.querySelector('.card'), r = c.getBoundingClientRect(); return {top: Math.round(r.top), bottom: Math.round(r.bottom), over: c.scrollWidth > c.clientWidth + 1}; }")
        assert box["top"] >= 790 and box["bottom"] <= 1192 and not box["over"], (name, box)   # yüze ve Shorts alt kaplamasına taşmaz
        pg.screenshot(path=os.path.join(a.out, name + ".png"), omit_background=not a.onizleme)
        f.unlink()
        print(name, box)
    b.close()
