# -*- coding: utf-8 -*-
"""FFEngine destesi için aday vektör çizimler (3 Aralık 2026).

Kaynak destedeki yapay zekâ üretimi illüstrasyonların (img/il-*.jpg) karşısına konacak, elle kodlanmış SVG adayları üretir.
Desteyi değiştirmez; çıktılar img/cizim-*.svg. Hangisinin kullanılacağına kullanıcı karar verir.
Çalıştırma: py -3.12 -X utf8 ffengine-sunum/tools/cizimler.py
Renkler deckkit/deck.css ile aynı. Rastgele yerleşim sabit tohumla üretilir; her çalıştırmada aynı dosya çıkar.
"""
import io, math, os, random

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "img")
BG, PANEL, PANEL2, LINE = "#0d0e12", "#1c1d28", "#252636", "#363852"
TEXT, SUB, MUTED = "#f4f1ff", "#a7a4c0", "#75728c"
BLUE, ORANGE, GREEN, RED, CYAN, YELLOW = "#4A8FFF", "#FF8A3D", "#34d27d", "#ef4444", "#22d3ee", "#fbbf24"
FONT = "'Segoe UI',Inter,system-ui,sans-serif"


def svg(w, h, body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="%s">'
            '<rect width="%d" height="%d" fill="%s"/>%s</svg>\n') % (w, h, w, h, FONT, w, h, BG, body)


def t(x, y, s, size=28, fill=TEXT, w=400, anchor="start", extra=""):
    return '<text x="%d" y="%d" font-size="%d" font-weight="%d" fill="%s" text-anchor="%s" %s>%s</text>' % (x, y, size, w, fill, anchor, extra, s)


def box(x, y, w, h, fill=PANEL, stroke=LINE, rx=18, sw=2, extra=""):
    return '<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="%s" stroke="%s" stroke-width="%s" %s/>' % (x, y, w, h, rx, fill, stroke, sw, extra)


def line(x1, y1, x2, y2, stroke=LINE, sw=3, extra=""):
    return '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="%s" stroke-linecap="round" %s/>' % (x1, y1, x2, y2, stroke, sw, extra)


def arrow(x1, y1, x2, y2, stroke=SUB, sw=4):
    a = math.atan2(y2 - y1, x2 - x1); L = 18
    p = "%d,%d %d,%d %d,%d" % (x2, y2, x2 - L * math.cos(a - .45), y2 - L * math.sin(a - .45), x2 - L * math.cos(a + .45), y2 - L * math.sin(a + .45))
    return line(x1, y1, x2 - 8 * math.cos(a), y2 - 8 * math.sin(a), stroke, sw) + '<polygon points="%s" fill="%s"/>' % (p, stroke)


def db(cx, cy, w=120, h=130, stroke=BLUE, fill=PANEL2):
    """Veritabanı silindiri."""
    rx, ry = w / 2, 18
    return ('<path d="M%d %d v%d a%d %d 0 0 0 %d 0 v-%d" fill="%s" stroke="%s" stroke-width="4"/>' % (cx - rx, cy - h / 2, h, rx, ry, w, h, fill, stroke)
            + '<ellipse cx="%d" cy="%d" rx="%d" ry="%d" fill="%s" stroke="%s" stroke-width="4"/>' % (cx, cy - h / 2, rx, ry, fill, stroke)
            + '<path d="M%d %d a%d %d 0 0 0 %d 0" fill="none" stroke="%s" stroke-width="3" opacity=".6"/>' % (cx - rx, cy - h / 2 + h / 3, rx, ry, w, stroke)
            + '<path d="M%d %d a%d %d 0 0 0 %d 0" fill="none" stroke="%s" stroke-width="3" opacity=".6"/>' % (cx - rx, cy - h / 2 + 2 * h / 3, rx, ry, w, stroke))


def gear(cx, cy, r=34, stroke=ORANGE):
    teeth = "".join('<rect x="%d" y="%d" width="12" height="16" rx="3" fill="%s" transform="rotate(%d %d %d)"/>' % (cx - 6, cy - r - 10, stroke, a, cx, cy) for a in range(0, 360, 45))
    return teeth + '<circle cx="%d" cy="%d" r="%d" fill="%s" stroke="%s" stroke-width="8"/>' % (cx, cy, r - 6, PANEL, stroke) + '<circle cx="%d" cy="%d" r="%d" fill="%s"/>' % (cx, cy, r / 3, stroke)


def lock(cx, cy, s=1.0, stroke=RED):
    w, h = 90 * s, 70 * s
    return ('<path d="M%d %d v-%d a%d %d 0 0 1 %d 0 v%d" fill="none" stroke="%s" stroke-width="%d" stroke-linecap="round"/>' % (cx - 26 * s, cy - h / 2, 26 * s, 26 * s, 26 * s, 52 * s, 26 * s, stroke, 9 * s)
            + box(cx - w / 2, cy - h / 2, w, h, PANEL2, stroke, 12, 5) + '<circle cx="%d" cy="%d" r="%d" fill="%s"/>' % (cx, cy - 4 * s, 9 * s, stroke)
            + line(cx, cy, cx, cy + 16 * s, stroke, 6 * s))


def person(cx, cy, s=1.0, fill=SUB):
    return '<circle cx="%d" cy="%d" r="%d" fill="%s"/>' % (cx, cy - 22 * s, 14 * s, fill) + '<path d="M%d %d a%d %d 0 0 1 %d 0 v%d h-%d z" fill="%s"/>' % (cx - 24 * s, cy + 30 * s, 24 * s, 30 * s, 48 * s, 6 * s, 48 * s, fill)


# ---------- 1 · dört darboğaz (3:2) ----------
def darbogazlar():
    b = []
    tiles = [(48, 48), (788, 48), (48, 536), (788, 536)]
    W, H = 700, 440
    # maliyet
    x, y = tiles[0]; b += [box(x, y, W, H), t(x + 40, y + 72, "Yüksek toplam maliyet", 40, TEXT, 700), t(x + 40, y + 116, "lisans · bakım · donanım · yükseltme", 26, SUB)]
    for i, hh in enumerate((70, 110, 150, 200, 250)):
        b.append(box(x + 60 + i * 120, y + H - 40 - hh, 84, hh, RED if i > 2 else ORANGE, "none", 8, 0, 'opacity="%.2f"' % (.55 + i * .1)))
    b.append('<path d="M%d %d L%d %d" stroke="%s" stroke-width="5" stroke-dasharray="10 10" fill="none"/>' % (x + 60, y + H - 130, x + 640, y + 150, YELLOW))
    b.append(t(x + 640, y + 140, "her yıl", 24, YELLOW, 600, "end"))
    # bağımlılık
    x, y = tiles[1]; b += [box(x, y, W, H), t(x + 40, y + 72, "Tedarikçi bağımlılığı", 40, TEXT, 700), t(x + 40, y + 116, "kapalı biçim · tek satıcı · zor çıkış", 26, SUB)]
    b.append(lock(x + 350, y + 280, 1.6))
    for dx, lab in ((90, "tanımlar"), (610, "eşlemeler")):
        b += [box(x + dx - 80, y + 240, 160, 80, PANEL2, LINE, 12), t(x + dx, y + 290, lab, 26, SUB, 400, "middle")]
    b += [line(x + 170, y + 280, x + 270, y + 280, RED, 6, 'stroke-dasharray="4 14"'), line(x + 430, y + 280, x + 530, y + 280, RED, 6, 'stroke-dasharray="4 14"')]
    # yetkinlik
    x, y = tiles[2]; b += [box(x, y, W, H), t(x + 40, y + 72, "Yetkinlik ve kuşak değişimi", 40, TEXT, 700), t(x + 40, y + 116, "ekip Python'a yöneliyor", 26, SUB)]
    for i in range(3): b.append(person(x + 110 + i * 70, y + 280, 1.0, MUTED if i else SUB))
    for i in range(4): b.append(person(x + 400 + i * 70, y + 280, 1.0, BLUE))
    b += [arrow(x + 290, y + 280, x + 360, y + 280, SUB, 5), t(x + 180, y + 380, "eski araç bilen", 26, MUTED, 400, "middle"), t(x + 505, y + 380, "Python bilen", 26, BLUE, 600, "middle")]
    # yavaş geliştirme
    x, y = tiles[3]; b += [box(x, y, W, H), t(x + 40, y + 72, "Yavaş geliştirme", 40, TEXT, 700), t(x + 40, y + 116, "bir akış günler, bazen haftalar alır", 26, SUB)]
    steps = ["arayüz", "eşleme", "test", "taşıma", "onay"]
    for i, s in enumerate(steps):
        cx = x + 90 + i * 130
        b += ['<circle cx="%d" cy="%d" r="26" fill="%s" stroke="%s" stroke-width="4"/>' % (cx, y + 250, PANEL2, ORANGE), t(cx, y + 259, str(i + 1), 26, ORANGE, 700, "middle"), t(cx, y + 320, s, 24, SUB, 400, "middle")]
        if i < 4: b.append(line(cx + 34, y + 250, cx + 96, y + 250, LINE, 4, 'stroke-dasharray="8 8"'))
    b.append(t(x + 350, y + 395, "her tablo için baştan", 24, MUTED, 400, "middle"))
    return svg(1536, 1024, "".join(b))


# ---------- 2 · dağıtık ölçek (3:2) ----------
def dagitik():
    b = [box(568, 120, 400, 130, PANEL2, BLUE, 22, 4), t(768, 180, "Scheduler", 44, TEXT, 700, "middle"), t(768, 222, "hangi görev, ne zaman", 26, SUB, 400, "middle"),
         arrow(768, 250, 768, 340), box(368, 340, 800, 110, PANEL, LINE, 22, 3), t(768, 392, "Executor", 38, TEXT, 700, "middle"), t(768, 430, "Kubernetes ya da Celery", 26, SUB, 400, "middle")]
    xs = [128 + i * 213 for i in range(7)]
    for i, x in enumerate(xs):
        ghost = i >= 5
        b.append(line(768, 450, x, 600, LINE, 3, 'stroke-dasharray="6 10"' if ghost else ""))
        b.append(box(x - 80, 600, 160, 150, PANEL if ghost else PANEL2, MUTED if ghost else ORANGE, 18, 3, 'stroke-dasharray="10 10"' if ghost else ""))
        b.append(t(x, 695 if ghost else 725, "+" if ghost else "Worker", 60 if ghost else 30, MUTED if ghost else TEXT, 600, "middle"))
        if not ghost: b.append(gear(x, 655, 24, ORANGE))
    b += [t(768, 850, "Yük artınca worker eklenir, azalınca kapanır", 34, SUB, 400, "middle"),
          '<path d="M1090 800 h300" stroke="%s" stroke-width="4" stroke-dasharray="10 10"/>' % MUTED]
    return svg(1536, 1024, "".join(b))


# ---------- 3 · standart olmadan büyüyen depo (3:2) ----------
def kaos():
    rnd = random.Random(7)
    names = ["etl_musteri.py", "dag_v2_son.py", "load_tmp.py", "rapor_eski.py", "odeme_dag.py", "kopya_kopya.py", "satis_etl.py", "fix_acil.py", "test_dag3.py"]
    b = [t(384, 90, "Standart yok", 44, TEXT, 700, "middle"), t(384, 134, "on mühendis, on farklı tarz", 28, SUB, 400, "middle"),
         t(1152, 90, "Tek biçim", 44, TEXT, 700, "middle"), t(1152, 134, "her akış aynı kalıpta", 28, SUB, 400, "middle"),
         line(768, 60, 768, 964, LINE, 3, 'stroke-dasharray="6 12"')]
    pts = [(150 + (i % 3) * 235 + rnd.randint(-45, 45), 290 + (i // 3) * 250 + rnd.randint(-55, 55)) for i in range(len(names))]   # 3×3 ızgara + sapma: etiketler üst üste binmez
    for _ in range(17):
        (x1, y1), (x2, y2) = rnd.sample(pts, 2); cx, cy = rnd.randint(80, 690), rnd.randint(200, 930)
        b.append('<path d="M%d %d Q%d %d %d %d" fill="none" stroke="%s" stroke-width="3" opacity=".75"/>' % (x1, y1, cx, cy, x2, y2, RED))
    for (x, y), n in zip(pts, names):
        w = 26 + len(n) * 13
        b += [box(x - w / 2, y - 26, w, 52, PANEL2, MUTED, 10, 2, 'transform="rotate(%d %d %d)"' % (rnd.randint(-9, 9), x, y)), t(x, y + 8, n, 22, SUB, 400, "middle")]
    for r in range(3):
        y = 300 + r * 220
        for c in range(3):
            x = 900 + c * 210; col = (BLUE, ORANGE, GREEN)[c]
            b += [box(x - 86, y - 40, 172, 80, PANEL2, col, 12, 3), t(x, y + 9, ("Plan", "Prepare", "Run")[c], 26, TEXT, 600, "middle")]
            if c < 2: b.append(arrow(x + 90, y, x + 120, y, SUB, 4))
        b.append(t(820, y - 60, "akis_%d.yaml" % (r + 1), 22, MUTED))
    return svg(1536, 1024, "".join(b))


# ---------- 4 · üç faz panosu (1536×480) ----------
def pano():
    b = []
    data = [(256, BLUE, "PLAN", "metadata okunur"), (768, ORANGE, "PREPARE", "hedef hazırlanır"), (1280, GREEN, "RUN", "veri akışla taşınır")]
    for i, (cx, col, lab, cap) in enumerate(data):
        b += [t(cx, 62, lab, 34, col, 700, "middle", 'letter-spacing="6"'),
              '<circle cx="%d" cy="240" r="128" fill="%s" stroke="%s" stroke-width="10"/>' % (cx, PANEL, col),
              t(cx, 440, cap, 30, SUB, 400, "middle")]
        if i < 2: b.append(arrow(cx + 150, 240, cx + 362, 240, SUB, 6))
    # plan: tablo + büyüteç
    cx = 256
    b.append(box(cx - 70, 185, 110, 100, PANEL2, BLUE, 8, 4))
    b += [line(cx - 70, 218, cx + 40, 218, BLUE, 3), line(cx - 70, 251, cx + 40, 251, BLUE, 3), line(cx - 33, 185, cx - 33, 285, BLUE, 3), line(cx + 3, 185, cx + 3, 285, BLUE, 3)]
    b += ['<circle cx="%d" cy="275" r="30" fill="%s" stroke="%s" stroke-width="7"/>' % (cx + 48, PANEL, TEXT), line(cx + 70, 297, cx + 92, 319, TEXT, 9)]
    # prepare: veritabanı + çark
    b += [db(768 - 22, 240, 110, 120, ORANGE), gear(768 + 58, 285, 30, ORANGE)]
    # run: şimşek
    cx = 1280
    b.append('<polygon points="%d,150 %d,250 %d,250 %d,335 %d,225 %d,225" fill="%s"/>' % (cx + 18, cx - 52, cx - 2, cx - 22, cx + 52, cx + 0, GREEN))
    return svg(1536, 480, "".join(b))


# ---------- 5 · senaryolarınıza göre demo (3:2; kartta orta bant görünür) ----------
def secenek1():
    b = [box(318, 250, 900, 480, PANEL, BLUE, 26, 5), line(318, 322, 1218, 322, LINE, 3)]
    b += ['<circle cx="%d" cy="286" r="10" fill="%s"/>' % (360 + i * 34, LINE) for i in range(3)]
    b.append(t(480, 296, "sizin senaryonuz", 28, SUB))
    nodes = [(470, "Kaynak", CYAN), (768, "FFEngine", ORANGE), (1066, "Hedef", GREEN)]
    for i, (x, lab, col) in enumerate(nodes):
        b += [box(x - 110, 470, 220, 110, PANEL2, col, 16, 4), t(x, 536, lab, 34, TEXT, 600, "middle")]
        if i < 2: b.append(arrow(x + 116, 525, x + 182, 525, SUB, 6))
    b += ['<circle cx="768" cy="400" r="40" fill="%s"/>' % BLUE, '<polygon points="756,378 756,422 792,400" fill="%s"/>' % TEXT,
          line(430, 660, 1106, 660, LINE, 8), line(430, 660, 800, 660, BLUE, 8), '<circle cx="800" cy="660" r="14" fill="%s"/>' % TEXT,
          box(668, 730, 200, 26, PANEL2, LINE, 6, 2), box(568, 756, 400, 22, PANEL2, LINE, 8, 2)]
    return svg(1536, 1024, '<g transform="translate(768 512) scale(1.35) translate(-768 -500)">%s</g>' % "".join(b))


# ---------- 6 · test ortamında deneme (3:2) ----------
def secenek2():
    b = [box(298, 230, 940, 560, "none", GREEN, 30, 5, 'stroke-dasharray="18 14"'), t(338, 290, "test ortamınız", 32, GREEN, 600)]
    b += [box(368, 340, 360, 180, PANEL2, CYAN, 20, 4), t(548, 420, "Apache Airflow", 36, TEXT, 700, "middle"), t(548, 466, "mevcut kurulum", 26, SUB, 400, "middle"),
          box(368, 560, 360, 180, PANEL2, ORANGE, 20, 4), t(548, 640, "FFEngine", 36, TEXT, 700, "middle"), t(548, 686, "deneme kurulumu", 26, SUB, 400, "middle"),
          line(548, 520, 548, 560, SUB, 5)]
    for i, lab in enumerate(("kurulum", "ilk akış", "ekip dener")):
        y = 400 + i * 120
        b += ['<circle cx="840" cy="%d" r="34" fill="%s" stroke="%s" stroke-width="5"/>' % (y, PANEL, GREEN),
              '<path d="M824 %d l12 13 l22 -26" fill="none" stroke="%s" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>' % (y, GREEN), t(900, y + 12, lab, 34, TEXT)]
    return svg(1536, 1024, '<g transform="translate(768 512) scale(1.35) translate(-768 -510)">%s</g>' % "".join(b))


# ---------- 7 · yük devri (3:2) ----------
def secenek3():
    b = [db(250, 512, 190, 230, BLUE), t(250, 700, "Ana sistem", 34, TEXT, 600, "middle"), db(1286, 512, 190, 230, GREEN), t(1286, 700, "Hedef", 34, TEXT, 600, "middle")]
    b += ['<path d="M360 440 C 560 300, 976 300, 1176 440" fill="none" stroke="%s" stroke-width="10" stroke-dasharray="4 18" stroke-linecap="round"/>' % MUTED,
          t(768, 318, "üretim akışları · dokunulmaz", 30, MUTED, 400, "middle"),
          '<path d="M360 590 C 480 760, 560 760, 628 700" fill="none" stroke="%s" stroke-width="12" stroke-linecap="round"/>' % ORANGE,
          '<path d="M908 700 C 976 760, 1056 760, 1164 600" fill="none" stroke="%s" stroke-width="12" stroke-linecap="round"/>' % ORANGE,
          '<polygon points="1176,590 1136,602 1164,632" fill="%s"/>' % ORANGE,
          box(628, 630, 280, 140, PANEL2, ORANGE, 22, 5), t(768, 700, "FFEngine", 40, TEXT, 700, "middle"), t(768, 742, "ayrı hat · akışla taşıma", 26, SUB, 400, "middle")]
    return svg(1536, 1024, '<g transform="translate(768 512) scale(1.12) translate(-768 -530)">%s</g>' % "".join(b))


# ---------- 8 · göç: bir Informatica eşlemesinin dönüşümü (1536×400) ----------
def goc():
    """15. slaytın ana görseli. İçerik 6 Ekim 2026 kavram kanıtı dönüşümünden (FFEngine Informatica Göçü belgesi): sentetik veri, Oracle test ortamı."""
    MONO = "font-family=\"Consolas,'Cascadia Mono',ui-monospace,monospace\""
    b = []
    # sol: Informatica eşlemesi
    b += [box(16, 16, 440, 318, PANEL, LINE, 16), t(40, 54, "BUGÜN · INFORMATICA", 19, MUTED, 700, "start", 'letter-spacing="2"'),
          t(40, 86, "m_D_YSM_YSR_TCUSTOMER", 22, TEXT, 600, "start", MONO)]
    rows = ["7 × Source Qualifier", "Joiner · JNR_CUSTOMER", "Expression · ETL_DATE = SYSDATE", "Session · commit 10000", "Target · D_YSM_YSR_TCUSTOMER"]
    for i, r in enumerate(rows):
        y = 104 + i * 44
        b += [box(40, y, 392, 36, PANEL2, LINE, 8, 2), t(56, y + 25, r, 20, SUB)]
        if i < 4: b.append(line(236, y + 36, 236, y + 44, MUTED, 3))
    # orta: dönüşüm motoru
    b += [arrow(462, 175, 520, 175, ORANGE, 6), box(526, 60, 250, 230, PANEL2, ORANGE, 16, 4), t(651, 96, "FFEngine", 24, TEXT, 700, "middle"), t(651, 124, "dönüşüm motoru", 20, SUB, 400, "middle")]
    for i, r in enumerate(("tanımı okur", "ara modele çevirir", "yapılandırmayı üretir")):
        y = 142 + i * 46
        b += [box(546, y, 210, 36, PANEL, LINE, 18, 2), t(651, y + 25, r, 19, TEXT, 400, "middle")]
    b.append(arrow(782, 175, 840, 175, ORANGE, 6))
    # sağ: üretilen yapılandırma
    b += [box(846, 16, 674, 318, PANEL, GREEN, 16, 3), t(870, 54, "SONRA · FFENGINE YAPILANDIRMASI", 19, GREEN, 700, "start", 'letter-spacing="2"')]
    code = [("source_type", " sql"), ("inline_sql", " |"), (None, "  SELECT g.TARAF_ID, g.AD, g.SOYAD, …"), (None, "         SYSDATE AS ETL_DATE"),
            (None, "  FROM EDWH.YSM_TARAF_GUNCEL g"), (None, "  JOIN … 6 tablo daha"), ("target_table", " D_YSM_YSR_TCUSTOMER"),
            ("load_method", " create_if_not_exists_or_truncate"), ("batch_size", " 10000")]
    for i, (k, v) in enumerate(code):
        y = 90 + i * 27
        v = v.replace(" ", "\u00a0")
        if k: b.append('<text x="870" y="%d" font-size="20" %s><tspan fill="%s">%s:</tspan><tspan fill="%s">%s</tspan></text>' % (y, MONO, CYAN, k, TEXT, v))
        else: b.append('<text x="870" y="%d" font-size="20" fill="%s" %s>%s</text>' % (y, SUB, MONO, v))
    b += [line(1300, 150, 1300, 198, YELLOW, 3), line(1300, 174, 1328, 174, YELLOW, 3), t(1338, 168, "Joiner + Expression", 18, YELLOW, 600), t(1338, 190, "kaynakta çalışan", 18, YELLOW), t(1338, 212, "tek SQL oldu", 18, YELLOW)]
    # alt: dönüşüm raporu
    chips = [(GREEN, "✓ 3 workflow → 3 DAG"), (GREEN, "✓ 7 tablolu join tek SQL"), (GREEN, "✓ 115 kolonluk upsert"), (YELLOW, "! 2 uyarı raporda onayınızı bekliyor: join koşulu, upsert anahtarı")]
    x = 16
    for col, lab in chips:
        w = 34 + len(lab) * 10.2
        b += [box(x, 350, w, 40, PANEL, col, 20, 2), t(x + 18, 377, lab, 19, TEXT if col == GREEN else YELLOW, 600)]
        x += w + 14
    return svg(1536, 400, "".join(b))


if __name__ == "__main__":
    for name, fn in (("cizim-darbogazlar", darbogazlar), ("cizim-dagitik-olcek", dagitik), ("cizim-standartsiz-depo", kaos), ("cizim-uc-faz-pano", pano),
                     ("cizim-secenek-1", secenek1), ("cizim-secenek-2", secenek2), ("cizim-secenek-3", secenek3), ("cizim-goc", goc)):
        io.open(os.path.join(OUT, name + ".svg"), "w", encoding="utf-8", newline="").write(fn()); print("ok", name)
