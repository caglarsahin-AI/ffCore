# Devir · FFCore dalga 10 koordinatörü → PayCore LLM koordinatörü (5 Aralık 2026)

Bu belge PayCore LLM deposunda (`C:\ai_paycore\paycoreLLM`) açılacak yeni koordinatör oturumunun ilk okumasıdır. Yazan: FFCore dalga 10 koordinatörü. Kullanıcı kararı 5 Aralık: FFCore planı tamam (00-19 DONE, dalga 11 yok); sıradaki iş PayCore canlı testi, ayrı koordinatörle.

## 1. Durum (tek paragraf)

FFCore main `82b31600` (origin'de `c87f88f5` + iki state commit'i), dalga 10 kapanış raporu `state/dalga/dalga-10-kapanis.md` (onaylı 5 Aralık). **FFCore `0.2.0` etiketi atıldı (5 Aralık), origin ve paycore'da.** **`0.2.1` (4 Aralık, FOLLOWUP-259: modelde `gateway_problem`; göç/ayar yok) origin ve paycore'da; PayCore koordinatörüne bildirildi.** PLAN 7'deki bütün paketler DONE; son tam kapı gate-d10d YEŞİL (birim+sözleşme 2852×2, test-int 1588/42, Vitest 418, e2e 1+233). paycoreLLM `master` `5b203cc`'de ve **`FFCORE_VERSION=0.1.0-m3`**'te: M3 sonrası FFCore'daki her şey (03c, 06b, 08 tam, 09, 10c, 04b, 05b, 11, 12, 14, 16, 17, 15) PayCore'a henüz gelmedi.

## 2. Okuma sırası (PayCore koordinatörü için)

1. `paycoreLLM/CLAUDE.md` ve `paycoreLLM/docs/paycore/KURALLAR.md` (sıkı kurallar: dış servise veri yok, `.env`/`data/**`/`eval/results/**` okunmaz, sunucuya ajan bağlanmaz, Jira yazma kapısı kapalı, bellek bütçesi).
2. `ffcore/FELSEFE.md`, `ffcore/CLAUDE.md` (anayasa paycoreLLM kökünde de geçerli; PLAN 2d.2).
3. `ffcore/PLAN.md` 2d (PayCore entegrasyonu, 8 karar) ve `ffcore/docs/paycore-entegrasyon.md` (depo modeli, C14 uzantı noktaları, sürüm eşlemesi, açık noktalar U1/U16).
4. `paycoreLLM/docs/paycore/m3-sunucu.md`, `m3-jenkins-nexus.md`, `bellek.md`, `s1-taban.md`.
5. `ffcore/handbook/MULTI_AGENT_PROTOCOL.md` (roller, kanal, tek yazar) ve bu belgenin 4. bölümü.

## 3. PayCore canlı testine taşınan açıklar

Sunucu ya da gerçek uç olmadan kapanamayan kayıtlar (`ffcore/state/BLOCKERS.md`):

| Kayıt | Konu | PayCore'da ne yapılır |
|---|---|---|
| ENV-45 | sunucu ölçümleri (S1 tabanı, bellek) | kullanıcı sunucuda koşar, çıktıyı `docs/paycore/` belgelerine işler |
| ENV-177 / FOLLOWUP-179 | NER gecikmesi hedef donanımda (P95 < 300 ms); `GUARDRAIL_EGRESS_NER=true` öncesi `make test-ner-latency` yeşil | runbook adımı, kullanıcı koşar |
| DECISION-2 | M3 `rewrite` ve judge modeli | S1 ölçümüyle karar (kullanıcı) |
| DECISION-3 | M4 ad-soyad NER eşiği | PayCore verisiyle ölçüp karar (kullanıcı) |
| FOLLOWUP-257 | Mattermost bot `auth_service`'i görüyor mu | yalnız PayCore Mattermost kullanıyorsa; gerçek sunucuda okunur |
| FOLLOWUP-258 | Slack `connection_info.app_id`; gerçek Slack/Teams uçları | yalnız llmaas; PayCore `airgap` ise kapsam dışı, Türkiye Hastanesi kurulumuna kalır |
| FOLLOWUP-256 | `TRUSTED_PROXIES` tls-proxy IP'sine bağlı | PayCore tls profili kullanıyorsa kurulumda sabit IP |
| FOLLOWUP-39, 40, 158, ENV-138 | paycoreLLM `init.sql` Alembic'e sahiplenilmedi; Jenkins'te test aşaması yok; `uv.lock` bayat; test venv'de `bs4` yok | paycoreLLM deposunun kendi işleri |
| U1 (DRIFT-12), U16 (DRIFT-13) | Open WebUI kimliği; Langfuse OTel uçtan uca | 11 sohbet ekranı ve 03b geldiği için U1 PayCore'da Open WebUI'den FFCore `/chat`'e geçişle kapanabilir; U16 sunucuda doğrulanır |

## 4. Çalışma düzeni önerisi (yeni koordinatör kullanıcıyla teyit eder)

- **Kendi durum dosyaları:** paycoreLLM `CLAUDE.md` bugün çalışma kuyruğunu `../ffcore/state/` diye gösteriyor. Ayrı koordinatörle iki tek yazarlı kuyruk çakışmasın diye öneri: PayCore işleri `paycoreLLM/state/` altında (WORK_QUEUE, BLOCKERS, kanal) tutulur; `ffcore/state/` yalnız FFCore ürün işleri için kalır. Bu, paycoreLLM `CLAUDE.md` madde 1'de küçük bir değişiklik ister (kullanıcı onayı).
- **FFCore'a dönen düzeltmeler:** PayCore'da bulunan FFCore ürün hatası **paycoreLLM'de yamalanmaz** (tek yön `paycore_llm → ffcore`, FFCore kodu kopyalanmaz). Akış: PayCore koordinatörü hatayı kendi BLOCKERS'ına yazar ve kullanıcıya bildirir → kullanıcı hatayı **FFCore bakım koordinatörüne** (dalga 10 koordinatör oturumu, kapanmadı; FOLLOWUP, use case ve yerel Docker testleri orada sürüyor) iletir → düzeltme FFCore'da test + inceleme + kapıyla merge edilir → yeni FFCore etiketi → paycoreLLM `FFCORE_VERSION`'ı yükseltir. PayCore'a özgü değişiklik (jira/prsim/router uzantıları, runbook, compose) paycoreLLM'de kalır; ikinci müşteride de işe yarayan uzantı C14 ile FFCore'a terfi eder (FFCore tarafında paket).
- **İlk adım önerisi:** FFCore `0.2.1` etiketi hazır (0.2.0 + FOLLOWUP-259) (5 Aralık; yükseltme notu `ffcore/docs/degisiklikler.md` "Version 0.2.0") → Jenkins/Nexus ile imajlar (`m3-jenkins-nexus.md`) → paycoreLLM'de `FFCORE_VERSION` yükseltme dalı + `make test` → sunucuda kullanıcı eliyle kurulum ve S1 koşusu. 0.1.0-m3 → 0.2.0 arasında göçler (Alembic) ve yeni compose servisleri (`sync-worker`, `channel-listener`) ve 08 tam'ın NER modeli ihtiyacı var; sürüm notu `ffcore/docs/degisiklikler.md`.

## 5. Ortam notları (bu makinede öğrenilenler)

- Docker Desktop VM diski: tam kapı için en az 15 GB boş; `docker image prune` yasak (digest-pinli üçüncü taraf imajları siler, ENV-238); temizlik yalnız adla. 5 Aralık itibarıyla ~29 GB boş.
- Kapı ve tam yığın koşularında kullanıcının kendi yığınları kapalı (ENV-240); her konteyner koşusu YIGIN-AÇ / down -v / YIGIN-KAPA.
- Windows'ta Python ile dosya yazımı `newline=''`; Markdown içeren metin tırnaksız heredoc'tan geçmez, Write + .py dosyası.
- Push yalnız kullanıcı "push yap" dediğinde: origin (GitHub) `FFCORE_PUSH_OK=1`; paycore (Bitbucket) aynası kullanıcı kimliğiyle.

## 6. Model

**Fable 5.2** (`claude-fable-5-2`; kullanıcı kararı 5 Aralık 2026). Oturumu açarken modeli doğrula. FFCore'da 24 Kasım'dan beri bütün roller Opus 5.5; PayCore'da açılacak işçi ve inceleyicilerin modeli ayrıca kullanıcıyla teyit edilir.
