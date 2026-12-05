# Kurs karşılaştırması: microsoft/ai-agents-for-beginners ve FFCore

Tarih: 5 Aralık 2026 · Hazırlayan: pazarlama yan oturumu · Kullanıcı kararı: "A ile devam et"

Kapsam: kursun altı dersi (6 güvenilir agent, 10 üretim ve değerlendirme, 11 protokoller, 12 bağlam mühendisliği, 13 hafıza, 18 imzalı makbuzlar) FFCore koduyla karşılaştırıldı. Ders metinleri ham Markdown'dan okundu. Kod taraması üç alt agent ile yapıldı. "Doğrulama" sütununda **K** yazan satırları ayrıca kaynaktan kendim okudum, diğerleri alt agent raporuna dayanır. Canlı koşu yapılmadı. Yollar `C:\ai_paycore\ffcore\backend\ffcore` altına göredir.

Bu dosya bir aday listesidir. `state/BLOCKERS.md` numarası verilmedi (tek yazar kuralı, yazma kancası bu oturumu reddetti). Numarayı ve sürüm atamasını bakım koordinatörü yapar.

## Kullanıcı kararı (5 Aralık 2026)

"K1-K3, 0.2.2'ye": K1, K2 ve K3 0.2.2 sürümüne girer. K4, K5 ve K6 0.3.0'a kalır. Karar bakım koordinatörüne iletildi; kayıt numaraları ondan gelir.

## Sonuç

FFCore, kursun "platform yapmalı" dediği başlıkların çoğunu karşılıyor. Erişim sınırı, onay, maskeleme, hafıza yaşam döngüsü ve sınav kapısı kursun anlattığından ileride. Taramada üç gerçek kusur ve iki değerli eksik çıktı. Çoklu agent, A2A, kod sandbox'ı ve bilgi grafiği PLAN'da bilinçli olarak kapsam dışı. Kurs bunu değiştirecek bir gerekçe vermiyor.

## Adaylar (öncelik sırasıyla)

| Aday | Tür | Bulgu | Kanıt | Doğrulama |
|---|---|---|---|---|
| K1 | kusur | `runs.cost_usd` hiçbir yerde yazılmıyor. Koşu maliyeti boş kalıyor, sınavın `eval_runs.cost_usd` toplamı hep boş, `latency_cost` puanlayıcısında `max_usd` verilirse sonuç hep `not_measured` (başarısız). | `models/runs.py:104`; okurlar `evaluation/engine.py:318`, `evaluation/runner.py:595-596`, `evaluation/scorers.py:132-133`; yazan yok (`grep cost_usd`) | K (grep; canlı koşu yok) |
| K2 | kusur | Bağlam bütçesinde üç pay (geçmiş, RAG, hafıza) ayrı ayrı `left` ile sınırlanıyor, toplamları denetlenmiyor. Pencere aşılabilir. `trim_order` ve `tools_schema_max_tokens` tanımlı ama okunmuyor, `prompting.py:12` docstring'i uygulandığını söylüyor. Araç döngüsünde bütçe yeniden hesaplanmıyor. FOLLOWUP-88 (`history_summarize`) ile birlikte ele alınmalı. | `runtime/prompting.py:131-146`; `runtime/definition.py:117,121,123` | K (kod okundu; test yazılmadı) |
| K3 | karar + kusur | Onay: (a) aynı koşuda aynı eylem ve aynı argümanla ikinci çağrı, onaylanmış "ikiz" kayıt üzerinden sorulmadan yürür. Tasarım tercihi, ama iade ya da transfer gibi eylemlerde tek onayla iki işlem demek. Öneri: eylem başına "her çağrıda onay" bayrağı. (b) `args_hash` saklanıyor ama araç çalışırken yeniden karşılaştırılmıyor. Bağ LangGraph checkpoint'ine güveniyor. | `services/approvals.py:214-227`; `runtime/graph.py:517-526`; `args_hash` kullanımları yalnız `services/approvals.py` | K |
| K4 | eksik | Denetim kaydı değişmez ama kurcalama kanıtı yok. `audit_events` tetikleyicilerle append-only, hash zinciri ya da imza yok. Araç çağrıları yalnız `run_events`'te ve o tabloda append-only tetikleyici yok. Öneri: `audit_events`'e önceki kaydın özeti (hash zinciri) ve araç çağrısı özetinin denetim kaydına yazılması. İmza ve dış çapa (ders 18'in geri kalanı) şimdilik gerekmez. | `alembic/versions/03b_0001_audit_events.py:44-66`; `06a_0001_agents_runs.py` içinde tetikleyici yok | K |
| K5 | eksik | Prompt injection kuralı yok. `injection` kural tipi `LATER_RULE_TYPES` içinde ve reddediliyor. Zaten "08 tam" planında, DRIFT-8 açık. Yeni kayıt gerekmez, öncelik sorusu. | `guardrails/schemas.py:28-30` | K |
| K6 | küçük | Değerlendirme döngüsü: `failed` koşu sınava eklenemiyor (409 `run_not_completed`), yalnız tamamlanmış ama yanlış cevaplar eklenebiliyor. Agent sürüm kimliği Langfuse izine yazılmıyor. | `api/eval.py:426-427`; `core/tracing.py:199-209` | K (ilk), alt agent (ikinci) |

## Tam tablo

Karar: VAR, KISMEN, YOK. "Kapsam dışı", PLAN ya da KARARLAR'da bilinçli olarak dışarıda bırakılmış demek.

### Güvenilir agent ve güvenlik (ders 6, 18)

| Başlık | Karar | Not |
|---|---|---|
| Tehlikeli girdi süzgeci | YOK | K5. Girdi aşamasında yalnız PII ve secret kuralları çalışıyor. |
| Tur ve adım sınırı | VAR | `max_tool_calls`, `max_turns`, `run_timeout_s`, eylem başına `max_calls_per_run`. |
| Gerektiği kadar erişim | VAR | Agent başına araç listesi, eylem başına aç/kapa, proje kapsamı. Yeni keşfedilen eylem kapalı ve onaylı başlar. |
| Kimlikli ve denetimli araç çağrısı | VAR | Egress izin listesi, IP sabitleme, şifreli kimlik bilgisi, çağrı başına kullanıcı adına imzalı token. En güçlü alan. |
| Hız sınırı | KISMEN | Model çağrıları kota altında (proje, anahtar, kullanıcı). Araçlarda yalnız koşu başına sayı var, zaman pencereli sınır yok. |
| Bilgi tabanına yazma kısıtı | KISMEN | Rol kapılı ve denetimli. İçerik bütünlüğü ya da belgeye gömülü talimat taraması yok. |
| Kısıtlı çalışma ortamı | Kapsam dışı | Kod çalıştıran araç yok. SQL aracı salt okunur ve doğrulayıcılı. |
| Yeniden deneme ve yedek | KISMEN | Model tarafında yeniden deneme ve `chat-fallback` var. Başarısız araç çağrısı yeniden denenmez, hata modele döner. |
| İnsan onayı | VAR | Eylem bayrağı ya da agent listesi. Yalnız konsol kullanıcısı, rol eşiğiyle onaylar. Sayısal risk kademesi yok. |
| Denetim kaydı | KISMEN | K4. |
| İmzalı makbuz, hash zinciri | YOK | K4 kapsamında yalnız zincir öneriliyor. |
| Onayın eyleme bağlanması | KISMEN | K3. Süre sonu var, özet saklanıyor. Tek kullanım ve yeniden karşılaştırma yok. |
| PII maskeleme | VAR | Girdi, araç öncesi ve sonrası, çıktı, bilgi tabanına alım ve log. Yerleşik politika varsayılan olarak izleme kipinde. |

### Üretim ve değerlendirme (ders 10)

| Başlık | Karar | Not |
|---|---|---|
| İz ve adımlar | VAR | Langfuse span'leri ve `run_events`. Koşu ayrıntı ekranında zaman çizelgesi. |
| OpenTelemetry | KISMEN | Yalnız Langfuse SDK'sının içinde. Genel OTLP hedefi yok. |
| Özel iz öznitelikleri | KISMEN | Kullanıcı, koşu, proje, kanal var. Agent sürümü yok (K6). |
| Gecikme | VAR | Koşu toplamları ve adım süreleri. |
| Maliyet | KISMEN | K1. Günlük kullanım ve bütçe eşiği uyarısı var. Koşu başına maliyet yazılmıyor, ani artış uyarısı yok. |
| Hata izleme | VAR | Kodlu hata, yeniden deneme, yedek model olayı. |
| Açık geri bildirim | VAR | Beğeni, not, uzman oyu. Langfuse puanı olarak da yazılır. |
| Örtük geri bildirim | YOK | Sohbette yeniden dene düğmesi de yok. |
| Koşuda etiket ve puan | VAR | Sonuç etiketi her koşuda, sınav puanları test koşularında. |
| LLM hakemi, RAG ölçütleri | KISMEN | Hakem ve sekiz puanlayıcı var. RAGAS türü ölçütler (sadakat, bağlam kesinliği) yok. |
| Çevrimdışı değerlendirme | KISMEN | Veri kümesi, sınav ve yayın kapısı var. CI hattı yok, `make eval` hep 0 döner. |
| Canlı değerlendirme, A/B | KISMEN | Sürümleme, yayın ve geri alma var. Canlı trafikte değerlendirme, A/B ve gölge koşu yok. |
| Koşudan sınava | KISMEN | K6. |
| Maliyet denetimi | KISMEN | Sınırlar ve kotalar var. Karmaşıklığa göre küçük modele yönlendirme ve cevap önbelleği yok. |

### Protokoller (ders 11)

| Başlık | Karar | Not |
|---|---|---|
| MCP istemcisi | VAR | Resmi SDK, akışlı HTTP, yönetici tetiklemeli keşif. Şemalar saklanır. |
| MCP sunucusu | KISMEN | OpenAPI belgesini ya da uzak MCP sunucusunu anahtar, kota ve koruma ile yeniden yayımlar. Yalnız araçlar var, kaynak ve prompt ilkelleri yok. Agent'lar MCP aracı olarak sunulmuyor. |
| A2A | YOK | Planda da geçmiyor. |
| NLWeb | YOK | Ürünle ilgisi yok. |

### Bağlam ve hafıza (ders 12, 13)

| Başlık | Karar | Not |
|---|---|---|
| Bağlam kurulumu | VAR | Platform kuralları, agent talimatı, hafıza bloğu, geçmiş, kaynaklar. |
| Koşu durumu | VAR | Checkpoint'li `RunState`. Koşu bitince silinir. |
| Sıkıştırma | KISMEN | K2 ve FOLLOWUP-88. Kırpma sessiz değil, `budget` olayında görünür. Özetleme yok. |
| Çoklu agent | Kapsam dışı | PLAN.md:253. |
| Sandbox | Kapsam dışı | PLAN.md:253. |
| Bağlam incelemesi | VAR | `llm_call` olayında maskeli istek, bütçe, kaynak ve hafıza kimlikleri. İçerik özeti (hash) yok. |
| Hafızaya yazmadan doğrulama | KISMEN | Şema, güven eşiği ve PII denetimi var. Reddedilenler sayılır ve atılır, inceleme kuyruğu yok. |
| Araç seçimi | KISMEN | Agent başına sabit liste. Araç sayısı sınırı ve açıklama üzerinden seçim yok. |
| Çelişen bilgi | VAR | En yeni kaynak önce gelir, hafızada yenisi eskisini arşivler. Bilgi tabanı içi çelişki tespit edilmez. |
| Oturum hafızası | VAR | `conversations` ve `messages`. |
| Uzun dönem hafıza | VAR | Kullanıcı başına profil, tercih, olgu, karar. Proje ya da agent bazında kapalı başlar. |
| Varlık hafızası, bilgi grafiği | Kapsam dışı | Yalnız yapılandırılmış çıkarım var. |
| Epizodik hafıza | YOK | Koşudan sınav maddesi elle üretilir. |
| Hafıza yaşam döngüsü | VAR | Düzenle, sil, hepsini sil, vazgeç, süre. Metni yalnız sahibi okur, yönetici yalnız sayı görür. |
| Arka plan çıkarım işi | VAR | Koşu sonrası arq işi. |
| Persona | VAR | Agent talimatı ve değişkenler. Talimat üreten şablon yok. |

## Yapılmaması önerilenler (80/20)

A2A, NLWeb, çoklu agent, kod sandbox'ı, bilgi grafiği, epizodik hafıza, MCP kaynak ve prompt ilkelleri, karmaşıklığa göre model yönlendirme, cevap önbelleği, imzalı makbuzun imza ve dış çapa kısmı. Hiçbiri bugünkü müşteri ihtiyacından gelmiyor. Çoğu PLAN'da kapsam dışı ya da LiteLLM ve Langfuse'un işi.

## Emin olunmayanlar

- K1: Python dışında bir yazan (ör. veritabanı tetikleyicisi) alembic'te bulunmadı. Canlı koşuyla teyit edilmedi.
- K3 (b): maskeli argümanların MCP çağrısından önce gerçek değere dönüşü izlenmedi. Çalıştırılan yükün tam hali doğrulanmadı.
- MCP sunucusu: `mcp-search`'e dışarıdan anahtarla erişilip erişilemediği izlenmedi.
- LiteLLM `num_retries` ve yedek model ayarı dağıtım yapılandırmasında açılıp okunmadı.
