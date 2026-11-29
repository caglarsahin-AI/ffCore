# Dalga raporu · 26 Kasım 2026 (dalga 9: kullanıcı hafızası, veri kaynakları, son kullanıcı açılışı, senaryo kanıtı; kapanış) · ONAYLANDI 2026-11-29 (7a A, 8 A)

Yazan: koordinatör (lease ffcore-koordinator-20261102, Opus 5.5). Şablon: docs/takim/ajanlarla-gelistirme.md 9.3. Önceki rapor: state/dalga/dalga-8-kapanis.md (onaylı, "A: 14 + triage-2"). Onay: kullanıcı. Dalga 10'u ayrı bir koordinatör oturumu yürütür (KARARLAR 25 Kasım "Dalga 10 koordinatörü ayrı oturum").

## 1. Dalga, paketler, main, kapı logları

Dalga 9 planı (22-23 Kasım, onaylı A): triage-2 + 14 (isci-b / isci-c), ardından 16 (isci-b) ve 17 (isci-c) paralel şeritler, kapanıştan önce 18-koşu-3 (test oturumu). Araya kullanıcı onayıyla mkt-ekran (pazarlama ekran görüntüleri) girdi. Hepsi main'de; kapı logları `state/evidence/gate-*.log`.

| Paket | Merge | Main kapısı | Log |
|---|---|---|---|
| triage-2: FOLLOWUP 214/215/216/219/220/221 (zone yolları, e2e node_modules imaj katmanı, `context_window`, kapı e2e docs/images'ı kirletmez) | e74276c | yeşil | gate-tr2 |
| 14-1: kullanıcı hafızası çekirdeği (çıkarım, onaylı yazım, NER şartı, maske, opt-out, gerçek silme) | 5c0354a | yeşil 2202×2, test-int 1260/42, e2e 1+203 | gate-141 |
| 14-2: `/memory` ekranı, 'dikkate aldım', `/settings` Hafıza | 782812e | yeşil test-int 1262/42, Vitest 349, e2e 1+203 (8 hafıza spec'i NER'siz skip) | gate-142 |
| 16-1: ağ klasörü kaynağı + senkron motoru (`sync-worker`) | 558178a | yeşil 2265×2, test-int 1320/42, e2e 1+211 (NER kopyası adımı eklendi, skip 0) | gate-161 |
| 16-2: Confluence / Jira bağlayıcıları | c626a25 | yeşil* 2346×2, test-int 1381/42; test-samples kırmızısı gözden kaçtı (FOLLOWUP-234) → fix/16-2-jira-sample b6d4a10d | gate-162 |
| 17-1: LDAP bind, JIT, grup → proje/rol eşlemesi | 874e24a | yeşil 2294×2, test-int 1371/42, e2e 1+211 | gate-171c |
| 17-2: OIDC (PKCE) | b7c19350 | yeşil* 2382×2, test-int 1406/42 (test-samples aynı kırmızı, yukarıda düzeltildi) | gate-172 |
| 16-3-1: SharePoint / OneDrive (Graph) | 2ad3b799 | KIRMIZI (e2e 188/5, VM diski dolu, ENV-235) → yeniden koşu yeşil e2e 1+211 | gate-1631, gate-1631e |
| 17-3: `/identity` ekranı, Kimlik ayarları, `/account/password` | fdb34172 | ABORT (qdrant imajı silinmiş, ENV-238) → KIRMIZI (yük, ENV-240) → yeşil 2410×2, test-int 1429/42, e2e 1+222 | gate-173, 173b, 173c |
| 16-3-2: Veri Kaynakları ekranları | 0f1dbebe | yeşil 2419×2, test-int 1440/42, Vitest 391, e2e 1+227 | gate-1632 |
| mkt-ekran: kurgusal seed + fake-llm senaryo modu + ayrı Playwright config (yalnız test/araç) | cbb6bb61 | ayrı kapı yok (test/araç kodu) | işçi kanıtı |
| 18-koşu-3: 16/17 ve PoC sonrası boşlukların senaryo kanıtı (yalnız test) | 828d574e | tam yığın koşusu: 108 passed / 2 beklenen kırmızı (BUG-246/247) / 28 NOT_RUN; Playwright 15/15 | `state/evidence/18k3-*.log` |
| Pazarlama varlıkları (yalnız `assets/`): mkt-sunum-video, mkt-mesaj, mkt-kapanis | 8b670d03, 456752a1, c17b3d9e | gerekmez | — |

Sayılar dalga boyunca: birim+sözleşme 2159 → **2419** (profil başına), entegrasyon 1190 → **1440**, Vitest 323 → **391**, e2e tam yığın 203 → **227**. İnceleme turları: her kod paketinde r1 + r2 (16-1 r3); toplam B0, MAJOR'lar (16-1, 16-3-1, 17-1, 17-3, 14-1) r2'de kapandı. Paketler: **14, 16, 17 DONE**; 18-koşu-3 DONE.

## 2. Bu dalgada alınan kararlar (KARARLAR; tek cümle)

- 22 Kasım · Dalga 9: 14 + triage-2; ardından 16 (ikinci şerit) ve 17 (üçüncü şerit); 15 tam paket 17'den sonra.
- 22-23 Kasım · 14, 16, 16-2, 16-3, 17, 17-2, 17-3 plan kararları (hepsi S* A); 16 `sync-worker` compose servisi [B, devredilmiş yetki]; 17-2 C2 bekçisi istisnası (`core/oidc_auth.py` dış id_token).
- 23 Kasım · 16-3-1 delta tombstone: `prune_refused` olursa belirteç ilerlemez (sessiz silme yok).
- 22-24 Kasım · İnceleyici modeli Fable 5.2 → yeniden Opus 5.5; koordinatör de Opus 5.5 (kullanıcı kararları).
- 24 Kasım · gate-162/172 "yeşil" yazılmıştı ama test-samples kırmızıydı → kapı betiğine çıkış özeti (`GATE=YESIL/KIRMIZI`) ve kırmızı adımın kendisi zorunlu.
- 24 Kasım · ENV-238: `docker image prune` digest-pinli üçüncü taraf imajları siler; hiçbir betikte yok, kapı başında imaj varlık denetimi.
- 25 Kasım · ENV-240: kapı ve tam yığın e2e süresince kullanıcının kendi yığınları da kapalı.
- 25 Kasım · mkt-ekran paketi (kullanıcı A: şimdi, paralel).
- 25 Kasım · Dalga 10 koordinatörü ayrı oturum.
- 26 Kasım · 18-koşu-3 PLAN-ONAY (S1-S4 A); DRIFT-244 açıldı; BUG-246/247 açıldı; 18-koşu-3 merge edildi.

## 3. Tersine dönen kararlar

- gate-162 ve gate-172 yeşil kaydedildi; test-samples adımı kırmızıydı (yalnız son satır okunmuştu). Kayıt düzeltildi, jira örneği üreticiden üretilir hale geldi, kapı şablonu tüm adımların çıkış kodunu özetler.
- gate-1631 kırmızısı önce koda yazılabilirdi; tanı koşusu VM diskinin dolduğunu gösterdi (ENV-235). gate-173b kırmızısı da kod değil yüktü (42 konteyner, ENV-240).
- Koordinatörün temizlik betiğindeki `image prune -f` qdrant'ı sildi (gate-173 ABORT); betikler düzeltildi, kullanıcı imajı çekip etiketledi.
- İnceleyici modeli 22 Kasım'da Fable 5.2'ye alındı, 23 Kasım'da yeniden Opus 5.5 (kullanıcı kararı).

## 4. İnsana kalan açık konular

- **Push:** son push ef6bc20; o günden beri main'de 226 commit (14, 16, 17, 18-koşu-3, mkt, state). `FFCORE_PUSH_OK=1` ile origin ve paycore aynası, yalnız "push yap" talimatıyla.
- **Oturum arşivi ve worktree temizliği (kullanıcı):** RETIRED oturumlar isci-c-14, isci-b-triage2, isci-b-16, isci-c-17, isci-c-mkt, Fable inceleyici (d9); test-18-kosu-3 HANDOFF sonrası RETIRED. Worktree'ler (dalga 9): 14 ×2, triage-2, 16 ×4 + fix/16-2-jira-sample, 17 ×3, mkt-ekran, mkt-mesaj, mkt-kapanis, boş mkt-sunum-video, test/18-kosu-3; önceki dalgalardan kalan 19 worktree de `.worktrees/` altında (dalga 8 raporundaki liste). `assets/mimari-ffcore.html` izlenmeyen, sahibi belirsiz (kullanıcı karar verir).
- **12 PENDING_ENV** (kullanıcı donanımı): GPU vLLM + 10 eşzamanlı RAG, ağsız tools derlemesi, test VM provası, iki sürüm geri alma, kurumsal CA, gerçek sağlayıcıya proxy. Ek: FOLLOWUP-243 (vLLM araç çağrısı bayrakları; aşağıda).
- **DECISION-1/2/3** açık (alan adı; `rewrite`/judge; NER eşiği).
- **ENV-217 kalıntısı:** PoC volume'ları ve Docker VM diski (118 GB, %80 dolu; kapı tabanı 15 GB).

## 5. Açık kayıt sayıları ve en riskli üçü

BLOCKERS.md 77 KB (>30 KB; DRIFT/kapalı kayıtların arşive taşınması dalga 10'un ilk koordinatör işi olmalı). Açık: FOLLOWUP 71, DRIFT 34, ENV 9, DECISION 3, BUG 2. Bu dalgada kapanan: FOLLOWUP 214, 215, 216, 219, 220, 221, 234(a); ENV 235, 236, 238, 239, 240, 245. Açılan: FOLLOWUP 222-234, 237, 241, 242, 243; DRIFT 244; BUG 246, 247.

En riskli üçü:
1. **BUG-246 (MAJOR, 08 `secrets` × 16):** veri kaynağı belge yolları (`ik-paylasim/politikalar/izin`) egress denetiminde API_TOKEN sayılıyor; `secrets` kuralı enforce iken veri kaynağından gelen her cevap `guardrail_block` ile düşer. Pilotta ilk günü bozar. BUG-247 (Türkçe "şifre sıfırlama" PASSWORD) aynı kuralda; ikisi bir fix paketinde. Kabul: `test_18_ds1_1` ve `test_18_ds7` yeşil, `ds2_2` sıkılaştırma (18-koşu-3 r1).
2. **FOLLOWUP-243 (airgap / vLLM):** `deploy/docker-compose.vllm.yml` vLLM'i `--enable-auto-tool-choice` ve `--tool-call-parser` olmadan başlatıyor; GPU'lu airgap kurulumda araç çağrısı, dolayısıyla onaylı işlemler ve `ask_user` çalışmayabilir (doğrulanmadı: GPU yok). Ollama yolu ölçülü çalışıyor.
3. **FOLLOWUP-237 (önyüz):** ortak tablo kaydırma bölgesi erişilebilirliği ve telefon genişliğinde tablolar (16-3-2, 17-3 NOTE'larından); son kullanıcı açılışıyla (17) görünür hale geldi.

## 6. Hook kayıtları

Bu dalga için hook satırları derlenmedi (`state/evidence/hook-guard.log` güncel, commit edilmemiş satırlar var); block kipinde reddedilen komut bildirilmedi. Dalga 10 koordinatörü ilk raporunda derler.

## 7. Kullanıcı kararları

### 7a. DRIFT-244: plan/18 F6/F13 "iki sürüm farkı" ve "uzun belge özeti" (önerim A)

plan/18 bu iki kalemi 04b kabulüne bağlıyor; plan/04 04b kabul kriterlerinde ikisi de yok, ürün kodunda fark/karşılaştırma ucu yok. 18-koşu-3'te `NOT_RUN: özellik teslim edilmedi`.
- **A (önerim): kapsamdan çıkar, plan/18 metnini düzelt.** Maddeye atıf ve v1/v2 sıralaması zaten test ediliyor; sürüm farkı bir ürün özelliği olarak istenirse ayrı brief ile gelir. Etki: senaryo tablosu dürüstleşir, iş eklenmez.
- **B: dalga 10'a özellik olarak al** (04c: iki sürüm farkı + uzun belge özeti). Etki: ~3-4 gün; 80/20 açısından çekirdek değere katkısı belirsiz.
- **C: plan/18'de "PoC sonrası, planlanmadı" diye işaretle, karar sonraya.** Etki: açık DRIFT kalır.

### 7b. BUG-246/247 zamanlaması (önerim A)

- **A (önerim): dalga 10'un ilk işi** (küçük fix paketi, iki dar düzeltme + olumsuz testler; yeni koordinatör ilk GOREV olarak yazar).
- **B: dalga 9 kapanmadan** (yeni işçi + inceleme + kapı; kapanış ~yarım gün gecikir).

## 8. Sıradaki dalga için seçenekler (karar kullanıcıda; önerim A)

- **A (önerim): fix/secrets-paths (BUG-246/247) önce, sonra 15 Kanallar (web widget + Slack/Teams); paralel triage-3.** 15'in bağımlılıkları (06a, 07, 11, 03b, 17) artık tamam; brief 7 gün, iki PR (widget önce, ardından Slack/Teams). isci-c şeridi. Paralel küçük dilim (isci-b) triage-3: FOLLOWUP-243 vLLM bayrakları (zorunlu `VLLM_TOOL_CALL_PARSER` + preflight), 237 tablo erişilebilirliği, 241/242 NOTE'ları, DRIFT-244 plan metni (7a A seçilirse), BLOCKERS arşivi. Etki: son 8 çekirdek özellikten kanal asistanı (F8) kapanır; pilot için secrets düzeltmesi en başta.
- **B: yalnız sağlamlaştırma dalgası (fix + triage-3 + 12 PENDING_ENV hazırlığı), 15 sonra.** Etki: pilot kurulum riski azalır, yeni özellik yok; F8 bir dalga daha açık kalır.
- **C: 15 yalnız web widget + fix paketi.** Etki: daha kısa dalga (~3 gün); Slack/Teams ayrı dalgaya, 15 ikiye bölünür.

Her seçenekte: inceleyici tek oturum (Opus 5.5) sürer; dalga 10 koordinatörü yeni oturum, ilk işi bu raporun onayını WORK_QUEUE "Kapılar" tablosuna yazmak.

## Onay

Kullanıcı bu raporu okuyup onaylar ya da bir maddeyi geri çevirir; 7a, 7b ve 8 için seçimini yazar. Onay ve GOREV'ler dalga 10 koordinatörü tarafından kaydedilir; devir notu `state/HANDOFF-koordinator-dalga9.md`.
