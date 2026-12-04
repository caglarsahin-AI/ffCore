# -*- coding: utf-8 -*-
"""FFEngine sayfasının çizimlerini sunum dalından alır ve İngilizce kopyalarını üretir (4 Aralık 2026).

Kaynak: sunum worktree'si, ffengine-sunum/img/cizim-*.svg ve ffengine-sunum/parts/goc-mimarisi.svg
        (üreten betik orada: ffengine-sunum/tools/cizimler.py). Çizim değişirse önce orada üretilir, sonra bu betik çalıştırılır.
Çıktı:  site/src/img/engine/<ad>-tr.svg ve <ad>-en.svg
Çalıştırma: py -3.12 -X utf8 site/tools/engine_cizimleri.py   (dal kökünden)

İngilizce kopya, çizimdeki Türkçe metinlerin birebir değiştirilmesiyle üretilir; eşleşmeyen Türkçe metin kalırsa betik durur.
Göç çizimi sunumda zeminsizdir (slayta gömülür); sitede <img> olarak kullanıldığı için koyu zemin ve yazı tipi eklenir.
"""
import io, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "..", "..", "sunum", "ffengine-sunum"))
OUT = os.path.normpath(os.path.join(HERE, "..", "src", "img", "engine"))
FONT = "'Segoe UI',Inter,system-ui,sans-serif"

FILES = {  # çıktı adı: kaynak yolu
    "cizim-standartsiz-depo": "img/cizim-standartsiz-depo.svg",
    "cizim-uc-faz-pano": "img/cizim-uc-faz-pano.svg",
    "cizim-secenek-1": "img/cizim-secenek-1.svg",
    "cizim-secenek-2": "img/cizim-secenek-2.svg",
    "cizim-secenek-3": "img/cizim-secenek-3.svg",
    "cizim-goc": "parts/goc-mimarisi.svg",
    "cizim-goc-dikey": "img/cizim-goc-dikey.svg",   # telefon sürümü; sayfada img.mobile ile bağlanır
}
EN = {  # çizimlerdeki metin → İngilizce (metin düğümünün tamamı eşleşir)
    "Standart yok": "No standard", "on mühendis, on farklı tarz": "ten engineers, ten styles", "Tek biçim": "One format", "her akış aynı kalıpta": "every pipeline the same shape",
    "akis_1.yaml": "pipeline_1.yaml", "akis_2.yaml": "pipeline_2.yaml", "akis_3.yaml": "pipeline_3.yaml",
    "metadata okunur": "metadata is read", "hedef hazırlanır": "target is prepared", "veri akışla taşınır": "data moves as a stream",
    "sizin senaryonuz": "your scenario", "Kaynak": "Source", "Hedef": "Target",
    "test ortamınız": "your test environment", "mevcut kurulum": "existing installation", "deneme kurulumu": "trial installation",
    "kurulum": "installed", "ilk akış": "first pipeline", "ekip dener": "team tries it",
    "Ana sistem": "Main system", "üretim akışları · dokunulmaz": "production pipelines · untouched", "ayrı hat · akışla taşıma": "separate line · streaming transfer",
    "Mevcut varlıklarınız": "Your existing estate", "Informatica deposu": "Informatica repository", "yalnız okuma erişimi": "read-only access",
    "Dönüşüm aracı": "Conversion tool", "okur, çevirir, üretir": "reads, converts, generates", "veriye dokunmadan": "without touching data",
    "Kontrol kapısı": "Control gate", "doğrulama ve yetki": "validation and permissions", "belirsiz nokta sizin onayınızda": "unclear points await your approval",
    "FFEngine'de çalışır": "Runs on FFEngine", "Airflow iş akışları": "Airflow pipelines", "sürümlü yapılandırma": "versioned configuration",
    "çevrilemeyenler": "not converted:", "raporda adıyla": "named in the report", "Kanıt": "Proof", "paralel koşu": "parallel run",
    "eski sistem": "old system", "iki çıktı satır satır": "both outputs compared", "karşılaştırılır": "row by row",
}
KEEP = {"Plan", "Prepare", "Run", "PLAN", "PREPARE", "RUN", "FFEngine", "Apache Airflow"}   # iki dilde aynı kalanlar
TR_CHARS = set("çğıöşüÇĞİÖŞÜ")


def to_en(svg, name):
    def rep(m):
        txt = m.group(2)
        if txt in EN: return m.group(1) + EN[txt] + m.group(3)
        if txt in KEEP or txt.endswith(".py") or re.fullmatch(r"[\d\s+!✓=·.-]*", txt): return m.group(0)
        if TR_CHARS & set(txt) or " " in txt: sys.exit("HATA: çevirisi olmayan metin (%s): %r" % (name, txt))
        return m.group(0)
    return re.sub(r"(<text\b[^>]*>)([^<]+)(</text>)", rep, svg)


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, rel in FILES.items():
        svg = io.open(os.path.join(SRC, rel), encoding="utf-8").read()
        if name == "cizim-goc":   # zeminsiz çizime koyu zemin, kenar boşluğu ve yazı tipi
            svg = svg.replace('viewBox="0 0 1536 470" font-family="inherit"', 'viewBox="-24 -24 1584 518" font-family="%s"' % FONT, 1)
            svg = re.sub(r"(<svg\b[^>]*>)", r'\1<rect x="-24" y="-24" width="1584" height="518" fill="#0d0e12"/>', svg, count=1)
            assert "#0d0e12" in svg and "inherit" not in svg.split(">", 1)[0]
        io.open(os.path.join(OUT, name + "-tr.svg"), "w", encoding="utf-8", newline="").write(svg)
        io.open(os.path.join(OUT, name + "-en.svg"), "w", encoding="utf-8", newline="").write(to_en(svg, name))
        print("ok", name)


if __name__ == "__main__":
    main()
