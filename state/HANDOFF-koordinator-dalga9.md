# Koordinatör devir notu · dalga 9 → dalga 10 · 26 Kasım 2026

Yazan: koordinatör (lease `ffcore-koordinator-20261102`, oturum local_709fab08, Opus 5.5). Okuyan: dalga 10 koordinatörü (yeni oturum, Opus 5.5). Bu not tek kaynak değildir; olgular KARARLAR, WORK_QUEUE, BLOCKERS ve kanallarda. Doğrulanmamış iddia "doğrulanmadı" diye işaretli.

## 1. Durum (26 Kasım 2026 23:30)

- **main:** `cf510cbd` üstü (dalga 9 kapanış raporu + bu devir). Son kod merge'ü `828d574e` (18-koşu-3, yalnız test). Son tam kapı **gate-1632** yeşil (main 0f1dbebe; sonrasında main'e yalnız test/araç/assets/state girdi).
- **Push yok:** son push `ef6bc20`; o günden beri 226+ commit. Push yalnız kullanıcı "push yap" deyince, `FFCORE_PUSH_OK=1` önekiyle (origin + paycore aynası). `origin` için fetch de yok.
- **Dalga 9 DONE:** triage-2, 14, 16, 17, mkt-ekran, 18-koşu-3. Rapor `state/dalga/dalga-9-kapanis.md` **TASLAK, kullanıcı onayı bekliyor**: 7a DRIFT-244 (önerim A), 7b BUG-246/247 zamanlaması (önerim A: dalga 10 ilk iş), 8 dalga 10 seçeneği (önerim A: fix/secrets-paths → 15 Kanallar + paralel triage-3).
- **Açık oturumlar:** inceleyici `ffcore-inceleyici-d9b` (local_feddf3b9, Opus 5.5, AKTIF, konteyneri yok, dalga 10 koordinatörünü bekliyor). Başka aktif işçi/test yok. `state/oturumlar.json`'da `durum` alanı boş eski kayıtlar (isci-a-hook, isci-b-hook2, isci-c-sse, isci-c-10c2, isci-b-05b, isci-c-10c3) dalga 6-8'den; fiilen kapalı, kayıt temizliği dalga 10'a.
- **Docker:** 0 konteyner. VM disk 118 GB, ~23 GB boş (26 Kasım 22:40). Kullanıcı yığınları (airflow_project_dev, kullanıcının `ffcore` dev yığını) kullanıcı tarafından durduruldu; `ffcore-worker-1`'in restart politikası `no` yapıldı (kullanıcı komutu).

## 2. İlk işler (önerilen sıra)

1. Kullanıcıdan dalga 9 raporu onayını ve 7a/7b/8 seçimlerini al; WORK_QUEUE "Kapılar" satırına tarih + "kullanıcı onayladı" yaz. **YAPILDI 2026-11-29:** onay A/A (7a A, 8 A). BUG-246 dalga 9 koordinatöründe MERGED 2c88a2aa, gate-fsp3 YESIL; kayıt `ds1_1` senaryo koşusunda kapanır. Dalga 10 ilk işleri: BUG-247 fix paketi; DRIFT-244 için plan/18 F6/F13 metin düzeltmesi; ardından 15 Kanallar (isci-c) + triage-3 (isci-b).
2. Seçime göre GOREV'leri yaz. 7b A ise ilk GOREV `fix/secrets-paths` (BUG-246 + 247; kabul BLOCKERS 246 satırında: `ds1_1` yeşil, `ds7` 246+247 ile yeşil, `ds2_2` koşu durumu + boş olmayan kaynak assert'i, DS paket SHA'sında yeniden koşu, `f6_2`/`id2_1` sıkılaştırma; eşik gevşetilmez). Kaynak: `backend/ffcore/guardrails/rules.py` (`_TOKEN` `/` içeriyor, `_SEGMENTS = [-_]`; `_ASSIGNMENT` ayırıcısı isteğe bağlı).
3. BLOCKERS.md 77 KB: kapalı ENV/FOLLOWUP ve eski DRIFT'leri `state/arsiv/`'e taşı (bağlam bütçesi kararı 16 Kasım).
4. Hook kayıtları dalga 9 için derlenmedi; dalga 10 ilk raporunda derle.

## 3. Açık kayıtlar (öne çıkanlar)

- **BUG-246 (MAJOR)** / **BUG-247 (MINOR)**: yukarıda.
- **FOLLOWUP-243:** vLLM overlay araç çağrısı bayrakları yok (doğrulanmadı, GPU yok); airgap + GPU'da onaylı işlemler/`ask_user` çalışmayabilir. Ollama yolu ölçülü çalışıyor (`docs/donanim.md`).
- **DRIFT-244:** plan/18 F6/F13 "iki sürüm farkı"/"uzun belge özeti" 04b'de yok; kullanıcı kararı 7a.
- **FOLLOWUP-237** (tablo a11y + telefon), **241** (16-3-2 NOTE'ları), **242** (breadcrumb ilk başlıklar, alıntılanmayan kaynaklar, mkt NOTE'ları), **222-233** (14/16/17 artıkları; 229 kod + PENDING_ENV).
- **12 PENDING_ENV** ve **DECISION-1/2/3** kullanıcıda.
- Sayılar (26 Kasım): açık FOLLOWUP 71, DRIFT 34, ENV 9 (çoğu PENDING_ENV), DECISION 3, BUG 2.

## 4. Kapı şablonu ve dersler

- **Şablon:** koordinatör scratchpad'indeki son betik `gate_1632_20261125.sh` (oturuma özel, kalıcı değil). Adımlar: disk tabanı 15 GB (Docker VM'den: `MSYS_NO_PATHCONV=1 docker run --rm --network none ffcore/tools:0.0.0-main df -h /`) → üçüncü taraf imaj varlığı (`compose config --images`, hepsi yerelde) → hooks testleri (host `py -3.12`) → `compose config` ×4 (iki profil × overlay) → tools imajı `up --build --pull never --no-start --no-deps tools` → `up -d --wait` → `make lint` → `alembic heads` → `make test` ×2 (iki profil) → `make test-samples` → `make test-int` (`-rfEs`) → `make smoke` → önyüz typecheck / check:api / Vitest (`--network none`) → NER ağırlığı ağsız kopya → e2e A (`@model-missing`) + e2e B tam yığın (`FAKE_EMBED=1`, NER, `ALLOWED_INTERNAL_HOSTS` içinde `fake-oidc`) → `docs/images` sayısı (114) değişmedi → `down -v` → **çıkış özeti** `GATE=YESIL/KIRMIZI` + her adımın çıkış kodu. Tüm çıktı `tee` ile `state/evidence/gate-<id>-<tarih>.log`, e2e tam çıktı ayrı dosya.
- **Dersler (dalga 9):** (1) yalnız son satırı okuma; her adımın çıkış kodu özetlenir (gate-162/172 yanlış yeşil). (2) `docker image prune` (−f dahil) hiçbir betikte, kullanıcıya verilen komutta da yok (ENV-218/238; digest-pinli qdrant silindi). (3) Kapı ve tam yığın e2e süresince kullanıcı yığınları kapalı; aynı anda tek ağır koşu, işçi hafif yığınları en çok iki (ENV-240; 42 konteyner = kırmızı). (4) Kırmızıyı koda yazmadan tanı koşusu: disk (ENV-235), yük (ENV-240), imaj (ENV-238). (5) Ayrı `compose build` yok; imaj kurma yalnız `up --build --pull never --no-start --no-deps <servis>`. (6) Her konteyner koşusu YIGIN-AÇ / YIGIN-KAPA kanal kaydıyla. (7) `make e2e` senaryo örtüsü (`tests/e2e/scenarios/e2e.env`) `.env.test`'le eş tutulmalı (18-koşu-3 `fake-oidc` bulgusu; kapı `make e2e` koşmuyor).
- **Kanal yazımı:** Python betiği Write ile scratchpad'e (benzersiz tarih+konu adı), `python -X utf8 -I`, `newline=''`. Merge öncesi kanallar commit edilir. Kanal arşivi paket başına: `^### ` ile böl, ID'de `-<ETİKET>-` olanları `state/kanal/arsiv/<rol>-<paket>.md`'ye taşı, sayım `kanal-arsiv-<paket>.log`.
- **Oturum açma:** `start_session` yalnız kullanıcının başlattığı turda çalışır (peer mesajı turunda reddedilir). Roller Opus 5.5; açışta model doğrulanır; her oturum `state/oturumlar.json`'a.
- **Sessiz işçi:** koordinatör SendMessage ile uyandırır; kullanıcıdan uyandırma istenmez.

## 5. Kullanıcı tarafı temizlik (kullanıcının işi)

- RETIRED oturumların arşivi (isci-c-14, isci-b-triage2, isci-b-16, isci-c-17, isci-c-mkt, Fable inceleyici d9, test-18-kosu-3, bu koordinatör).
- Merge edilmiş worktree'lerin kaldırılması (`.worktrees/feat|fix|test/**`; liste kapanış raporu bölüm 4).
- `assets/mimari-ffcore.html` izlenmeyen, sahibi belirsiz.
- Pazarlama oturumu ("FFCore pazarlama içeriği", local_dec5d19c) kullanıcıyla doğrudan çalışıyor; `assets/` merge isteklerini koordinatöre gönderir (yalnız `assets/`, içerik ana kopyayla birebir doğrulanıp merge edildi). Bu düzen dalga 10'da da geçerli.
