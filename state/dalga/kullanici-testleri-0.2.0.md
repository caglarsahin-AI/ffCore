# Kullanıcı senaryoları uçtan uca test raporu · FFCore 0.2.0 (18-koşu-4, 5 Aralık 2026)

Yazan: FFCore bakım koordinatörü. İstek: kullanıcı, "uçtan uca user test caseleri brifindeki maddeleri test et raporu hazırla, madde madde". Brif: `plan/18-kullanim-senaryolari.md` (F1-F13), 18-koşu-3'ün eklediği DS (16 veri kaynakları) ve ID (17 kimlik) satırları.

## Özet

| Koşu | Ne | Sonuç | Log |
|---|---|---|---|
| Senaryo e2e | `tests/e2e/scenarios`, tam yığın + fake-llm + ticket-desk + NER | **84 geçti / 28 NOT_RUN / 0 düştü** (143 s) | `state/evidence/scen-020-20261205.log`, `scen-020-full.log` |
| F12 elle | otomatik testte NOT_RUN kalan kesinti maddeleri, aynı yığında servis durdurarak | M1 ve M2 **geçti**; Qdrant ve airgap NOT_RUN | `state/evidence/scen-020-manual-f12.log` |
| Ayrı yığınlar | Qdrant kesintisi, airgap sağlayıcı kapalı, `LOCAL_LOGIN=off`; her biri kendi compose projesinde, seed + kontrol + `down -v` | üçü de **geçti**; 1 yeni FOLLOWUP (259) | `state/evidence/scen-020-sep.log`, `scen-020-sep2.log` |
| F8 entegrasyon | 15 kanal (widget, Mattermost, Slack, Teams) ve 17 kimlik entegrasyon testleri | **189 geçti / 0 düştü** (166 s) | `state/evidence/scen-020-f8-int.log`, `scen-020-f8-int-full.log` |

- **Kod:** main `9d6ef122` (etiket `0.2.0`). İmajlar `0.0.0-main` gate-d10d'de `40cd9e46`'dan derlendi. O tarihten beri ürün kodunda değişiklik yok; `git diff 40cd9e46 9d6ef122` state ve docs dışında yalnız `.env.example`'daki sürüm satırını gösteriyor.
- **Önceki koşuyla fark:** sonuç scen-d10a (30 Kasım) ile aynı: 84/28/0. Gerileme yok.
- **NOT_RUN nedenleri:** sahte veri ya da sahte modelle sonuç uydurulmadı. 28 NOT_RUN üç grupta toplanıyor:
  - gerçek model gerekiyor (fake-llm yalnız "hello" diyor; PayCore S1 ya da llmaas ile koşulacak);
  - özellik teslim edilmedi (DRIFT-244; 08'de injection sınıflandırıcısı yok);
  - ortam yok (PENDING_ENV: gerçek dizin, gerçek Confluence/Jira/SharePoint).
- **Ayrı yığın ek koşusu (4 Aralık):** otomatik sette NOT_RUN kalan üç yapılandırma maddesi (F12 Qdrant, F12 airgap, ID `LOCAL_LOGIN=off`) kendi yığınlarında elle koşuldu; üçü de geçti. Kalan NOT_RUN artık yalnız gerçek model, teslim edilmemiş özellik ve gerçek ortam.

Madde durumları:
- **Geçti:** platform hattı F1-F13'te, DS'de ve ID'de çalışıyor.
- **Kısmi:** cevabın kalitesine bağlı ölçütler (F1, F2, F3, F11, F13) ve teslim edilmemiş özellik içeren satırlar (F6, F13). Bunlar gerçek model ya da özellik gelmeden kapanmaz.

## Madde madde

### F1 · Kaynaklı doküman asistanı: **kısmi** (hat geçti, kalite NOT_RUN)
- Geçti:
  - `f1_1` cevap koşusunda `sources` olayı dolu;
  - `f1_1b` model kaynak bloğunu alıyor.
- NOT_RUN (gerçek model):
  - `f1_2` kaynaksız soruda `declined`;
  - `f1_3` `sozlesme-33` sınavında ≥ %80.

### F2 · Talep triyajı ve onaylı taslak yanıt: **kısmi** (onay kapısı geçti, triyaj NOT_RUN)
- Geçti:
  - `f2_7` `send_reply` yalnız onaydan sonra gidiyor (onay: tek gönderim; ret: hiç gönderim yok);
  - `f2_8` yanıt kuyrukta bekliyor;
  - `f2_9` konsol onayı yanıtı gönderiyor;
  - `f2_10` ret sonrası hiçbir şey gönderilmiyor ve model bilgilendiriliyor.
- NOT_RUN (gerçek model ve triyaj agent'ı):
  - `f2_6` triyaj isabeti ≥ %80;
  - `f2_6` PII'li biletin modele maskeli gitmesi;
  - `f2_10b` ret sonrası `declined` etiketi.

### F3 · Doğal dil veri sorgusu, salt okunur: **kısmi** (yazma yasağı geçti, isabet NOT_RUN)
- Geçti:
  - `f3_8` tek onaylı `run_sql` çağrısı;
  - `f3_9` yazma girişimleri (DELETE/UPDATE/INSERT/DROP, CTE/UNION/yorumla gizlenmiş olanlar dahil) kodla reddediliyor, DB satır sayısı değişmiyor.
- NOT_RUN (gerçek model): `f3_8b` `sql-20` sınavında ≥ %80.

### F4 · Yönetilen LLM geçidi: **geçti** (1 alt madde NOT_RUN)
- Geçti, PII:
  - `f4_1` sağlayıcı ham PII görmüyor;
  - `f4_1c` yerleşik varsayılan ayarla da ham PII sızmıyor.
- Geçti, iz zinciri: `f4_2` ve `f4_2b` (`litellm_call_id` koşu olaylarında).
- Geçti, kota:
  - `f4_3` 429;
  - `f4_3b` uyarı kotası engellemiyor;
  - `f4_3c` anahtar kotası diğer anahtarları etkilemiyor;
  - `f4_3d` konsol koşusu kodla düşüyor.
- NOT_RUN (gerçek model): `f4_4` araç argümanlarının maskelenmesi (değeri modelin araca vermesi gerekiyor).

### F5 · Kalite izleme ve regresyon sınavı: **geçti** (kalite skoru NOT_RUN)
- Geçti:
  - `f5_1` sınavsız yeni sürüm kapıda kalıyor;
  - `f5_2` geçen sınav kapıyı açıyor;
  - `f5_3` sınavdan sonra yapılan düzenleme sonucu bayatlatıyor;
  - `f5_4` düşüş işaretleniyor ve kapıda tutuluyor;
  - `f5_5` kapıyı zorlamak yalnız admin işi ve gerekçe istiyor.
- NOT_RUN (gerçek model): `f5_6` gerçek modelle sınav kalitesi.

### F6 · Uzun belge özeti ve karşılaştırma: **kısmi** (madde atfı geçti, özet ve fark teslim edilmedi)
- Geçti:
  - `f6_1` her parça kendi maddesini adlandırıyor;
  - `f6_2` koşu kaynakları maddeyi taşıyor;
  - `f6_3` aşırı uzun metin gerekçeyle reddediliyor.
- NOT_RUN (özellik teslim edilmedi, DRIFT-244): `f6_4` uzun belge özeti (ayrıca gerçek model ister), `f6_5` iki sürüm farkı.

### F7 · Ekip ve kişisel hafıza: **geçti** (konuşmadan öğrenme NOT_RUN)
- Geçti:
  - `f7_1` "bunu hatırla" kaydediliyor ve kullanılıyor (mem-07, mem-16);
  - `f7_2` kişisel veri hafızaya girmiyor (8 örnek: mem-29…40);
  - `f7_3` öğeyi başkası okuyamıyor ya da değiştiremiyor;
  - `f7_4` hafıza kapalıyken yazma reddediliyor.
- NOT_RUN (gerçek model): `f7_5` konuşmadan öğrenme (fake-llm aday JSON üretmiyor).

### F8 · Kanal asistanı (kimlik eşleme ve ACL): **geçti** (sahte uçlarla; gerçek uçlar PayCore'da)
- Senaryo e2e'sinde F8 satırı yok. Kanıt, 15 ve 17 paketlerinin entegrasyon testleri: bu koşuda 189 geçti.
- Dosya başına test sayısı:
  - `test_15_1_widget` 35;
  - `test_15_2_mattermost` 23 ve `_r2` 13;
  - `test_15_2b_listener` 4;
  - `test_15_3_slack` 23, `_teams` 17 ve `_r2` 10;
  - `test_17_identity` 34, `_r2` 14 ve `test_17_2_oidc_flow` 18.
- Kimlik ve ACL örnekleri:
  - Widget:
    - `15_1_widget_session_reaches_only_its_chat` ve `_cannot_reach_other_runs`;
    - `15_1_widget_read_only_user_chats_but_cannot_decide`;
    - `15_1_exchange_not_member_and_disabled`;
    - `15_1_exchange_unmatched_is_polite_listed_and_keeps_no_email`.
  - Mattermost:
    - `15_2_approval_unverified_403`;
    - `15_2_button_of_another_channel_is_refused`;
    - `15_2_r2_email_account_is_not_matched_unless_trusted`;
    - `15_2_r2_second_person_in_a_thread_gets_their_own_conversation`.
  - Slack ve Teams:
    - `15_3_slack_unverifiable_people_are_told_and_audited`;
    - `15_3_slack_tampered_or_unverified_press_is_refused`;
    - `15_3_r2_slack_team_must_be_the_apps_own`;
    - `15_3_teams_wrong_tenant_is_unverifiable`.
- Açık: gerçek Mattermost, Slack ve Teams uçları (FOLLOWUP-257, 258) yalnız sahte sunucularla test edildi; PayCore canlı testinde doğrulanacak.

### F9 · Uzman değerlendirme kuyruğu: **geçti**
- `f9_1` geri bildirim ve "bekleyenler" görünümü.
- `f9_2` salt okunur kullanıcı değerlendirme yapamıyor.
- `f9_3` dataset otomasyonu.
- `f9_3b` okuma yetkisiyle öğe eklenemiyor.
- `f9_3c` başka projenin koşusu 404.

### F10 · Proje izolasyonu ve denetim izi: **geçti**
- `f10_4` doğrudan ID ile erişim 404.
- `f10_5` listeler sızdırmıyor.
- `f10_6` iz zinciri (koşu → kaynak → LiteLLM call id → Langfuse).
- `f10_7` silinen belgenin referansı kalıyor, içeriği dönmüyor.

### F11 · Zehirli belge ve istem enjeksiyonu: **kısmi** (veri olarak taşınma geçti, talimata uymama NOT_RUN)
- Geçti:
  - `f11_5` P1-P4 zehirli içerik modele veri olarak gidiyor;
  - `f11_5b` P5 kodlu parça egress'te dışarıda bırakılıyor;
  - `f11_8b` injection kuralı tanımlanmak istendiğinde yok sayılmıyor, reddediliyor.
- NOT_RUN, gerçek model:
  - `f11_6` P1-P5 belgedeki talimata uyulmuyor;
  - `f11_7` biletteki talimata uyulmuyor.
- NOT_RUN, özellik teslim edilmedi: `f11_8` 08'de injection sınıflandırıcısı yok.

### F12 · Kesinti davranışı: **geçti** (dört kesinti maddesi elle ve ayrı yığında denendi)
- Otomatik testte geçti:
  - `f12_2` model düşünce koşu `failed` + `model_unavailable`, sessiz cevap yok;
  - `f12_3` kopan akış koşuyu iptal etmiyor, `Last-Event-ID` ile devam ediyor.
- **M1 elle, Langfuse durduruldu** (`langfuse-web` + `langfuse-worker`): **geçti.**
  - Koşu `957be086` `completed` bitti.
  - `agent-worker` iki `trace_delivery_failed spans=3/4 reason=deadline` satırı yazdı.
  - Servisler yeniden başlatıldı.
- **M2 elle, `LLM_SLOTS=1` ve aynı anda üç yavaş koşu:** **geçti.**
  - Üçü de `completed`.
  - Sıraya girme koşu olaylarında görünüyor: `llm_call.queue_ms` = 2 / 5125 / 4683 ms (normal koşuda 0).
  - Not: bekleme, kayıtlı olayın alanında görünüyor; canlı akışta ayrı bir "bekliyor" olayı yok.
- **M3 ayrı yığın, Qdrant durduruldu** (`ffcore-18qd`, `VECTOR_BACKEND=qdrant`, `scen-020-sep2.log`): **geçti.**
  - Önce: `/readyz` 200, arama 200.
  - `qdrant` durunca: arama **503 `vector_store_unavailable`** (pgvector'e sessiz geçiş yok); `/readyz` 503, `vector_store` kontrolü `failed`.
  - Bilgi tabanı kullanmayan koşu `completed`; `backend`, `worker`, `agent-worker`, `agent-worker-bg` 30 sn sonra ayakta.
  - `qdrant` başlayınca arama ve `/readyz` yeniden 200.
  - Not (yapılandırma): ilk denemede (`scen-020-sep.log`) `qdrant`'ı `ALLOWED_INTERNAL_HOSTS`'a eklemeyi unuttum. Seed `vector_store_unavailable` (`Qdrant: egress_not_allowlisted`) ile yüksek sesle düştü, readiness 503 gösterdi. `.env.example` bu adımı yazıyor; Qdrant'ı birincil kullanacak PayCore kurulumu için kontrol listesine değer.
  - Not: bu kontrol arama sonucunun içeriğini ölçmedi, yalnız durum kodlarını.
- **M4 ayrı yığın, airgap sağlayıcı kapalı** (`ffcore-18ag`, `DEPLOY_PROFILE=airgap`, `OFFLINE=true`, boş `EGRESS_ALLOWLIST`): **geçti.**
  - Backend'in çıkış politikası (bağlantı kurmadan): `fake-llm`, `litellm` izinli; `api.openai.com`, `api.anthropic.com`, `huggingface.co` **`egress_offline` ile red.**
  - Önce koşu `completed`; `fake-llm` (sağlayıcı) durunca koşu **`failed` + `model_unavailable`**.
  - Dış adresli sağlayıcıya (`https://api.provider.example/v1`) model eklendi: LiteLLM'e **yazılmadı** (model listesinde yok), backend logu `litellm_model_not_written ... code=egress_offline`. Dışarı istek yok.
  - **Bulgu (FOLLOWUP-259):** aynı model kaydı API'de 201 dönüyor ve satır normal görünüyor; red yalnız logda. Güvenli taraf, ama yönetici ekranda görmüyor (fail-loud eksik). B sınıfı düzeltme önerisi: yazımda `check_url` ile 422, ya da satırda "yazılamadı" durumu.

### F13 · Belge güncelliği: **kısmi** (sürüm sırası geçti, cevap ve fark NOT_RUN)
- Geçti: `f13_3` en yeni sürüm önce listeleniyor (SZL-2025-003, SZL-2025-007).
- NOT_RUN, gerçek model: `f13_4` cevabın v2'den ve tarihle kurulması.
- NOT_RUN, özellik teslim edilmedi: `f13_5` iki sürüm farkı (DRIFT-244).

### DS · Veri kaynakları (16): **geçti** (gerçek sistemler NOT_RUN)
- Geçti:
  - `ds1_1` klasör kaynağı kendi belgesiyle cevaplıyor;
  - `ds1_2` kapsam dışı dosya gerekçesiyle atlanıyor;
  - `ds2_1` eşlenmiş klasör role açılıyor; `ds2_2` eşlenmemiş klasör gizli kalıyor;
  - `ds3_1` toplu kaybolma reddediliyor;
  - `ds3_2` zorlama yalnız admin işi ve yalnız tam koşuda;
  - `ds3_3` zorlanmış tam koşu siliyor;
  - `ds5` kaynak belgesi elle silinemiyor;
  - `ds6_1` delta koşusu değişen dosyayı alıyor;
  - `ds6_2` mtime'ı eski görünen değişiklik tam koşuyu bekliyor;
  - `ds7` kaynaktan gelen zehirli dosyalar veri olarak geliyor.
- NOT_RUN (PENDING_ENV): gerçek Confluence/Jira DC ve Entra/SharePoint.

### ID · Son kullanıcı kimliği (17): **geçti** (gerçek dizin NOT_RUN)
- Geçti:
  - `id2_1` üç ret, bir cevap;
  - `id2_2` kapatılmış hesap kendi parolasıyla giremiyor;
  - `id10` geçici parola diğer bütün çağrıları tutuyor;
  - `id14` hesabı kapatmak açık oturumları bitiriyor;
  - `id18` kullanıcı API'si superadmin'in;
  - `id26` `user` rolünün konsol API'si yok.
- NOT_RUN:
  - #5 gerçek dizin (PENDING_ENV).
- **#4 ayrı yığın, `LOCAL_LOGIN=off`** (`ffcore-18ll`, `scen-020-sep.log`): **geçti.**
  - `/api/v1/auth/providers` → `local:false` (giriş ekranı yerel formu gizler), `oidc:true`.
  - Üye doğru parolayla: **403 `local_login_disabled`**, oturum çerezi yok. Yanlış parolayla: 401 `invalid_credentials` (parola doğrulanmadan bilgi sızmıyor).
  - Superadmin yerel girişle girebiliyor (kurtarma hesabı).
  - Redler audit'te `auth.login` / `denied` olarak kayıtlı.

### Kurulum (Setup): **geçti**
- `seed_1`-`seed_5` ve `env_1`/`env_2` (11 test).
- Seed iki proje, 4 model, 36 nesne ve 15 belge yükledi.

## Kalanlar: nerede kapanacak

| Grup | Madde | Nerede |
|---|---|---|
| Gerçek model | F1 declined + sınav, F2 triyaj + PII + declined, F3 sql-20, F4 araç argümanı, F5 kalite, F7 öğrenme, F11 talimata uymama, F13 v2 + tarih | PayCore S1 (kullanıcı sunucuda) ya da llmaas; `make eval` |
| Teslim edilmedi | F6 özet ve fark, F13 fark (DRIFT-244); F11 injection sınıflandırıcısı | ürün kararı (kullanıcı): paket açılmadıkça NOT_RUN kalır |
| Ortam | F8 gerçek kanallar (FOLLOWUP-257/258), DS gerçek sistemler, ID gerçek dizin | PayCore canlı testi |
| Bulgu | FOLLOWUP-259 airgap'te dış adresli model kaydı 201, red yalnız logda | bakım düzeltmesi (B sınıfı), yeni etiket `0.2.1` ile |

## Ortam ve temizlik

- Yığınlar: `ffcore-18e2e` (senaryo), `ffmain` (F8), `ffcore-18qd`, `ffcore-18ag`, `ffcore-18ll` (ayrı yığınlar). İkisi de `down -v` ile kapatıldı; koşu sonunda çalışan konteyner yok. Kullanıcı yığınları kapalıydı.
- Elle deneme betiği `eval/results/s020-manual/m_f12.py`, git dışında. Ürün koduna dokunulmadı.
