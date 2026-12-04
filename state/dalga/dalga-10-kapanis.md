# Dalga raporu · 5 Aralık 2026 (dalga 10: kanallar, secrets düzeltmesi, triage-3; FFCore planının son dalgası) · ONAYLANDI (5 Aralık 2026)

Yazan: koordinatör (dalga 10 oturumu, Opus 5.5). Şablon: docs/takim/ajanlarla-gelistirme.md 9.3. Önceki rapor: state/dalga/dalga-9-kapanis.md (onaylı 29 Kasım, "Approve, A/A"). Onay: kullanıcı. Kullanıcı kararı 5 Aralık: "A ile devam" (dalga 10 raporla kapanır, sonra PayCore'a geçilir; FFCore'da dalga 11 yok).

## 1. Dalga, paketler, main, kapı logları

Dalga 10 planı (dalga 9 raporu 8 A): BUG-247 fix + 15-1 paralel, ardından triage-3 + 15-2, kullanıcı kararıyla (2 Aralık "B: 15-3'ü aç") 15-3. Hepsi main'de; kapı logları `state/evidence/gate-d10*.log`.

| Paket | Merge | Main kapısı | Log |
|---|---|---|---|
| fix/247-assignment: `secrets` kuralında ayırıcısız atama değeri düzyazı sayılır; `DB_PASSWORD=` sol sınır kaçağı kapandı | 241cf022 | gate-d10a (yalnız widget e2e kırmızı) → gate-d10b YEŞİL | gate-d10a, gate-d10b |
| 15-1: intranet widget (iframe, aynı origin, kanal başı imza anahtarı) | 45d6f977 + 53ba2822 (widget e2e fix) | gate-d10b YEŞİL, e2e 233 | gate-d10b |
| triage-3: FOLLOWUP 243, 248-253 (`kb_id` ürün hatası dahil) | 423e8ece | gate-d10c YEŞİL | gate-d10c |
| 15-2: kanal toplayıcı/çevirici, kanal içi onay, Mattermost dinleyicisi (`channel-listener`) | bfc8dc52 | gate-d10c YEŞİL, test-int 1540, e2e 233 | gate-d10c |
| 15-3: Slack (Socket Mode) + Microsoft Teams (Bot Framework), yalnız llmaas | 40cd9e46 (r3 a9d885b5) | gate-d10d YEŞİL: 2852×2, test-int 1588/42, smoke, Vitest 418, e2e 1+233 | gate-d10d-20261204 |

Senaryo kanıtı: scen-d10a 84 passed / 28 NOT_RUN / 0 failed (BUG-246 `ds1_1` ve BUG-247 yeşil; ikisi kapandı).

Sayılar dalga boyunca: birim+sözleşme 2419 → **2852** (profil başına), entegrasyon 1440 → **1588**, Vitest 391 → **418**, e2e tam yığın 227 → **233**. İnceleme turları: 15-2 r1+r2, 15-3 r1-r3 (r1 MAJOR: internete açık Teams ucu; r3 yalnız fark). Paketler: **15 DONE**; böylece PLAN 7'deki 00-19 paketlerinin hepsi DONE.

## 2. Bu dalgada alınan kararlar (KARARLAR; tek cümle)

- 30 Kasım · fix/247 PLAN-ONAY (V2 A: sol sınır `(?<![^\W_])`); 15-1 PLAN-ONAY (S1-S7 A: widget Next rota grubu, CORS yok, yeni servis yok).
- 1 Aralık · 15-2b Mattermost: ince istemci (httpx + zaten kilitte olan `websockets`), `channel-listener` compose servisi (kullanıcı A/A).
- 1 Aralık · main geçmişinden pazarlama yolları ayıklandı (kural istisnası, kullanıcı doğrudan onayı); yedek dal `main-backup-20261201`.
- 2 Aralık · 15-3 açıldı (kullanıcı B); PLAN-ONAY S1-S6 A: Slack/Teams ince istemci, yeni paket yok (`slack-bolt`/`botbuilder-core` reddi: egress/SSRF denetimini atlarlar).
- 2 Aralık · 15-3 C2 bekçisi istisnası: `channels/teams.py` Bot Framework token'ını doğrular; CONTRACTS C2 additive not.
- 3-4 Aralık · 15-3 r2 (MAJOR-1 A: başlık önce, 256 KB akış sınırı, nginx 1 MB + `limit_req`, kimliksiz ret penceresi; MINOR-1 A: Slack uygulama tekilliği) ve r3 (Teams tekilleştirme konuşma başına; onaylı SHA'ya commit eklendiği için fark incelemesi).
- 2 ve 5 Aralık · Push: origin (GitHub) iki kez fast-forward (son `c87f88f5`); paycore (Bitbucket) aynası kullanıcı kimliğiyle.

## 3. Tersine dönen kararlar

- "Push yok B" (1 Aralık) aynı gün geçmiş temizliğiyle tersine döndü (kullanıcı doğrudan onayı).
- 15-3 r2 ONAY'ı merge'e gitmedi: MINOR-1 (Teams tekilleştirmede sessiz düşürme) fail-loud ihlali sayıldı, r3 hafif tur açıldı.
- gate-d10a kırmızısı koda değil test kurgusuna (Chromium yerel ağ denetimi) çıktı; düzeltme fix dalıyla.

## 4. İnsana kalan açık konular

- **paycore push:** `git -C C:\ai_paycore\ffcore push paycore main` (kullanıcı kimliği).
- **FFCore sürüm etiketi:** paycoreLLM hâlâ `FFCORE_VERSION=0.1.0-m3`'te; dalga 6-10'un hepsi etiketsiz. PayCore canlı testi için yeni etiket (öneri `0.2.0`) ve imajlar (Jenkins/Nexus, `docs/paycore/m3-jenkins-nexus.md`) gerekir; ilk PayCore adımı.
- **Temizlik (kullanıcı kararı bekliyor):** 15-1 ve BUG-247 worktree'leri (iş main'de, dallar eski geçmişte), `0.0.0-rv` imajları (~19 GB, inceleyici), boş 15-2/15-3 worktree klasörleri (oturumlar arşivlenince silinir), `ffcore-15-nm` volume'u, `.worktrees/` altındaki eski dalga worktree'leri.
- **Oturum arşivi:** RETIRED işçiler isci-b-247, isci-c-15, isci-b-tr3, isci-c-152, isci-c-153; inceleyici (dalga 9b) boşta.
- **PENDING_ENV** (kullanıcı donanımı): ENV-45 sunucu ölçümleri, ENV-177 NER gecikmesi hedef donanımda, GPU vLLM ve diğerleri (dalga 9 raporu 4).
- **DECISION-1/2/3** açık (alan adı; M3 `rewrite`/judge modeli; NER eşiği). 2 ve 3 PayCore'daki gerçek veriyle ölçülerek kapanabilir.

## 5. Açık kayıt sayıları ve en riskli üçü

BLOCKERS.md 85 KB (>30 KB; kapalı ve DRIFT kayıtlarının arşive taşınması yapılmadı, devralan oturumun ilk temizlik işi). Açık: FOLLOWUP 74, DRIFT 34, ENV 9, DECISION 3, BUG 0. Bu dalgada kapanan: BUG 246, 247; FOLLOWUP 243, 248-254. Açılan: FOLLOWUP 255-258.

En riskli üçü (hepsi gerçek uç ister, PayCore canlı testinde doğrulanır):
1. **FOLLOWUP-257 (Mattermost kimlik):** admin olmayan bot `auth_service`'i göremiyorsa varsayılan ayarda herkes `channel_identity_unverifiable` ile reddedilir (güvenli taraf ama kanal kullanılamaz).
2. **FOLLOWUP-258 (Slack/Teams gerçek uç):** Slack `connection_info.app_id` denetimi yok; gerçek `auth.test`, Socket Mode dağıtımı, Bot Framework `activity.id` biçimi ve `serviceurl` iddiası yalnız sahte uçlarla test edildi.
3. **FOLLOWUP-256 (TLS güven zinciri):** `TRUSTED_PROXIES` tls-proxy konteyner IP'sine bağlı; konteyner yeniden yaratılınca adres değişir (fail-closed: ret, ama kurulumda şaşırtır).

## 6. Hook kayıtları

Dalga boyunca hook reddi kanala yansımadı; koordinatör tarafında iki betik kodlama hatası (Bash heredoc ve bir Write dosyası) Python dosyasıyla yeniden yazılarak geçildi (hafıza: tırnaksız heredoc yok).

## 7. Kullanıcı kararları

Yok (dalga içindeki kararlar alındı). Onay yalnız bu rapor için.

## 8. Sonrası (kullanıcı kararı 5 Aralık: A)

FFCore planı tamam; dalga 11 açılmaz. PayCore LLM canlı testi ayrı koordinatörle paycoreLLM deposunda yürür; devir belgesi `state/devir-paycore-koordinator.md`. FFCore ürün kodunda çıkan hata FFCore deposunda düzeltilir (bkz. devir belgesi 'FFCore'a dönen düzeltmeler').

## Onay

Kullanıcı 5 Aralık 2026: "dalga 10 un kapanışını onaylıyorum". Aynı gün: FFCore `0.2.0` etiketi (kullanıcı talimatı); bu koordinatör oturumu kapanmaz, FFCore bakım koordinatörü olarak FOLLOWUP, use case testleri ve yerel Docker FFCore testleriyle sürer.
