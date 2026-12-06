# -*- coding: utf-8 -*-
"""HeyGen B-roll kareleri: FFCore destesinden nötr (müşteri adı yok) 8 kare + 2 kapanış kartı (09 TR, 10 EN) + 3 kare (11-13, video v5), 1280x720.
Kare alma: tools/render_broll.py (Playwright, tam 1280x720 görüntü alanı)."""
import io, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.normpath(os.path.join(HERE, "..", "..", "exporgin-sunum"))
OUT = os.path.normpath(os.path.join(HERE, "..", "broll"))
os.makedirs(OUT, exist_ok=True)
KIT = os.path.normpath(os.path.join(HERE, "..", "..", "deckkit"))
CSS = io.open(os.path.join(KIT, "deck.css"), encoding="utf-8").read()
FFDECK = os.path.normpath(os.path.join(HERE, "..", "..", "ffcore-sunum"))
def part(name):
    # FFCore destesinin çizimi (ffcore-sunum/parts) ortak olanı ezer; deste ile video aynı çizimi kullanır
    for d in (os.path.join(FFDECK, "parts"), os.path.join(KIT, "parts")):
        q = os.path.join(d, name + ".svg")
        if os.path.exists(q):
            return io.open(q, encoding="utf-8").read()
    raise FileNotFoundError(name)

def svg_from(src, label):
    m = re.search(r'<svg class="d" viewBox="[^"]*" role="img" aria-label="%s">.*?</svg>' % re.escape(label), src, flags=re.S)
    assert m, label
    return m.group(0)

org = part("org-chart")
layers = part("katmanlar")
boundary = part("veri-siniri")
pilot = part("pilot-takvimi")
anomaly = part("anomali")

cite = '<svg width="12" height="12" viewBox="0 0 24 24"><path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h6M9 16h6"/></svg>'
chat = ('<div class="chat" style="font-size:15px;gap:12px;padding:16px">'
 '<div class="bub u">Yıllık izin devri nasıl işliyor, kaç gün devredebilirim?</div>'
 '<div class="bub a">Kullanılmayan iznin en çok <b>10 günü</b> bir sonraki yıla devreder; devir için yönetici onayı gerekmez, Mart sonuna kadar kullanılır.'
 '<div class="src" style="font-size:12px">%s<span><b>Kaynak:</b> İK politikası › 4.2 İzin devri · güncelleme 03.11.2026</span></div></div>'
 '<div class="bub u">Yurt dışı ofis için kural farklı mı?</div>'
 '<div class="bub a" style="border-color:var(--warn)">Bu bilgi kaynaklarımda yok; İK ekibine iletiyorum. <span class="mask">Kayıtlı ret</span></div>'
 '</div>') % cite
appr = ('<div style="padding:16px"><div class="appr" style="font-size:14px;padding:14px 16px"><b>Tedarikçi ödemesi · 12.400 € · Fatura #F-2026-0412</b><br>'
 '<span style="color:var(--sub)">YZ asistanı: fatura, sipariş ve teslimat belgesi eşleşti; ödeme talimatı hazır. Onaylayan: Finans müdürü</span>'
 '<div class="row" style="margin-top:10px"><span class="btn p" style="font-size:13px;padding:5px 14px">Onayla</span><span class="btn" style="font-size:13px;padding:5px 14px">Reddet</span></div></div></div>')

def frame(inner, bar, style=""):
    return ('<div class="frame" style="%s"><div class="bar"><i></i><i></i><i></i><span>%s</span></div><div class="in">%s</div></div>' % (style, bar, inner))

def shot(name, alt):
    return '<img src="../../ffcore-sunum/img/%s-dark.png" alt="%s" style="width:100%%;height:auto;display:block;border-radius:6px">' % (name, alt)

FRAMES = [
 ("Herkesin bir YZ asistanı", '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:1120px">%s</div></div>' % frame(org, "Hedef yapı · her insanın yanında bir YZ asistanı · aynı platform, aynı denetim izi")),
 ("Bilgi · Araçlar · Kurallar · Model", '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:760px">%s</div></div>' % layers),
 ("Kaynaklı cevap · kayıtlı ret · onay", '<div style="flex:1;display:flex;align-items:center;justify-content:center;gap:24px"><div style="width:620px">%s</div><div style="width:460px">%s</div></div>' % (frame(chat, "YZ asistanı · temsili"), frame(appr, "Onay kuyruğu · temsili"))),
 ("Onay kuyruğu", '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:960px">%s</div></div>' % frame(shot("10bp2-approval-detail", "Onay ekranı"), "Konsol · onay ekranı: YZ asistanı durdu, yetkili karar verir")),
 ("Kişi verisi modele gitmez", '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:900px">%s</div></div>' % boundary),
 ("Beş sorun", '<div style="flex:1;display:flex;align-items:center;justify-content:center;gap:14px">%s</div>' % "".join('<div class="card warm" style="width:222px;height:290px;padding:22px 18px;justify-content:flex-start"><div style="font-size:13px;font-weight:700;letter-spacing:1.6px;color:var(--muted);margin-bottom:10px">%s</div><h3 style="font-size:19px;line-height:1.25;margin-bottom:12px;min-height:98px;align-items:flex-start">%s</h3><p style="font-size:15px;line-height:1.45">%s</p></div>' % (n, t, d) for n, t, d in [("1", "Dağınık bilgi, geç cevap", "Bir konuyu sorduğunuzda cevap kaç saatte, kaç günde geliyor?"), ("2", "Kontrolsüz veri paylaşımı", "Hangi belge hangi yapay zeka aracına yükleniyor?"), ("3", "Denetimsiz YZ asistanları", "Ekipler kendi asistanlarını kurduğunda kim ne yapıyor, takip edebiliyor musunuz?"), ("4", "Her asistana yeni yazılım işi", "Her yeni asistan için yeniden yazılım projesi mi başlatıyorsunuz?"), ("5", "Görünmeyen model maliyeti", "Hangi model size kaça mal oluyor, biliyor musunuz?")])),
 ("Geçen hafta ne oldu, neden?", '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:900px">%s</div></div>' % frame(anomaly, "Haftalık özet ve neden analisti · temsili")),
 ("6 hafta · 2 senaryo · ölçülebilir çıkış", '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:1168px">%s</div></div>' % frame(pilot, "Pilot · 6 hafta · karar toplantısı")),
]

# Kapanış kartları (09 TR, 10 EN): vaat ve iletişim; mesajlar pazarlama/mesaj-cercevesi.md
SITE, MAIL = "fastflowsuite.com", "contact@fastflowsuite.com"
def endcard(sub, l1, l2):
    return ('<div class="logos"><div class="ff"><img src="../ffcore-logo.png" alt="FFCore">FFCore</div></div>'
            '<div style="font-size:15px;letter-spacing:2px;text-transform:uppercase;color:var(--sub);margin-bottom:18px">%s</div>'
            '<h1>%s<br><span class="accent">%s</span></h1>'
            '<div style="margin-top:30px;font-size:24px;font-weight:600">%s<span style="color:var(--muted);margin:0 16px">·</span>%s</div>'
            % (sub, l1, l2, SITE, MAIL))
ENDCARDS = [("tr", endcard("Kurumsal Yapay Zeka Platformu", "Sistemlerinize entegre YZ asistanları,", "kontrol sizde")),
            ("en", endcard("Enterprise AI Agent Platform", "AI assistants integrated with your systems,", "under your control"))]
secs = []
for i, (kick, body) in enumerate(FRAMES, 1):
    secs.append('<section class="slide%s"><div class="body">%s</div></section>' % (" active" if i == 1 else "", body))
for lang, card in ENDCARDS:  # lang: büyük harf dönüşümü (tr'de i -> İ) karta göre
    secs.append('<section class="slide cover" lang="%s">%s</section>' % (lang, card))
# Yeni kareler (6 Aralık 2026, v5): kapanış kartlarından SONRA eklenir ki 09 ve 10 numaraları değişmesin -> 11..13.
# Üçü de gerçek konsol ekranıdır (Türkçe arayüz, kurgusal veri; mkt-ekran çekimi 6 Aralık 2026). 11 ve 13 uzun ekranlardan kesittir.
# Uyarılar ekranı kare yapılmadı: ayrıntı sütunu ham metin (FOLLOWUP-276); düzelince eklenebilir (görüntü: mkt-screens/v5-20261206).
def crop(name, x, y, w, h, scale=1.0):
    # 1280 genişlikli ekran görüntüsünden (x, y, w, h) kesiti; ölçek yalnız büyütme için
    return ('<div style="width:%dpx;height:%dpx;overflow:hidden;position:relative;border-radius:6px;flex:none">'
            '<img src="../../ffcore-sunum/img/%s-dark.png" alt="" style="position:absolute;left:%dpx;top:%dpx;width:%dpx;max-width:none;height:auto"></div>'
            % (round(w * scale), round(h * scale), name, round(-x * scale), round(-y * scale), round(1280 * scale)))
def stack(*parts):
    return '<div style="display:flex;flex-direction:column;gap:10px;padding:10px;width:100%%;align-items:center">%s</div>' % "".join(parts)
FRAMES2 = [
 '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:1010px">%s</div></div>'
   % frame(stack(crop("10c2-overview", 268, 200, 990, 216), crop("10c2-overview", 268, 742, 990, 306)), "Konsol · genel bakış: kullanım, bekleyen onaylar, açık uyarılar ve en yeni koşular (gerçek ekran, kurgusal veri)"),
 '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:960px">%s</div></div>' % frame(shot("10bp2-agent-wizard-tools", "Asistan kurulum ekranı"), "Konsol · asistan kurulumu: araçlar ve onaylayan ekrandan seçilir"),
 '<div style="flex:1;display:flex;align-items:center;justify-content:center"><div style="width:1010px">%s</div></div>'
   % frame(stack(crop("10c2-usage", 268, 268, 990, 306), crop("10c2-usage", 268, 986, 990, 160)), "Konsol · kullanım: güne ve modele göre token ve harcama (gerçek ekran, kurgusal veri)"),
]
for body in FRAMES2:
    secs.append('<section class="slide"><div class="body">%s</div></section>' % body)
EXTRA = """
.slide{padding:28px 56px 40px}.kick{font-size:13px;letter-spacing:2px;text-transform:uppercase;color:var(--sub);margin-bottom:14px;display:flex;align-items:center;gap:10px}
.kick::before{content:"";width:28px;height:3px;background:var(--gradient);border-radius:2px}
.frame{flex:none}.frame .in{align-items:center}.frame .in>svg{width:100%;height:auto}.chat{min-height:0}
"""
JS = "const sl=[...document.querySelectorAll('.slide')];const h=parseInt(location.hash.slice(1),10)||1;sl.forEach((s,i)=>s.classList.toggle('active',i===h-1));"
html = '<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>FFCore B-roll</title><style>%s%s</style></head><body><div class="deck">%s</div><script>%s</script></body></html>' % (CSS, EXTRA, "".join(secs), JS)
io.open(os.path.join(OUT, "broll.html"), "w", encoding="utf-8", newline="").write(html)
print("broll.html", len(html), "frames", len(secs))
