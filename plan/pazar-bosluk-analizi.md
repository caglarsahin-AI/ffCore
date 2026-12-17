# FFCore pazar boşluk analizi: beş kategoride piyasanın en iyilerine göre konum

Tarih 17 Aralık 2026. Hazırlayan: yan oturum (koordinatörün görevi). Durum: **analiz, karar değil**.
Kapsam önerileri koordinatör ve kullanıcı onayı olmadan pakete dönüşmez (KARARLAR, CHANGE_CONTROL).

Amaç: 0.2.7 ve sonrasının kapsamını PayCore'un anlık ihtiyacı yerine rekabet gücüne göre
belirlemek. Hedef (kullanıcı, 17 Aralık 2026): FFCore beş kategoride piyasanın en iyi ürünü olur;
PayCore ilk müşteri, tek müşteri değil.

Kategoriler: (1) AI Agent Platform, (2) AI Governance / AI Control Plane, (3) Enterprise RAG /
Knowledge Assistant, (4) AI / LLM Gateway, (5) LLMOps (izleme ve değerlendirme).

## 0. Yöntem ve okuma notu

- **FFCore tarafı koddan ve belgeden.** Her "var / kısmi / yok" hükmü bir dosya yoluyla
  desteklenir. Dosya yolu `backend/ffcore/...`, `docs/...` ya da plan belgesidir. Koddan
  doğrulayamadığım satır "doğrulanmadı" diye işaretlidir.
- **Rakip tarafı kamuya açık kaynaklardan** (ürün sayfası, belge, sürüm notu). Bağlantılar bölüm 7'de.
  Ham araştırma notu: yan oturum not klasöründe `pazar-arastirma-ham.md`. Rakip iddiaları satıcı
  beyanıdır; bağımsız ölçüm değildir.
- **Önem:** yüksek = kurumsal alıcının elemede sorduğu (giriş bileti) ya da kategoride lider
  ayrıştırıcı; orta = karşılaştırmada puan kaybettirir; düşük = niş.
- **Çaba:** S ≤ 3 agent-günü, M 4-8, L 9-15, XL > 15 (PLAN 7'deki agent-günü ölçeği).
- **0.2.6 kapsamı** (WORK_QUEUE, 17 Aralık): 04-10, 10-7, 320b, 323, 325, 326+327, 330, 331, 337,
  339. Bunlar ingest dayanıklılığı, NER sonucu saklama, kurulum sayfası, yeniden üretim kilidi,
  ad maskesi ayarı, toplu gömme, SSL bağlamı, dönüştürücü sınırları ve konsol çekirdek payıdır.
  Kategori konumunu değiştiren yeni yetenek yoktur; bu analizde "var" sayılmadı, sertleştirme
  sayıldı. 0.2.7'de FOLLOWUP-314 (kuruma özel sayfa genişletme noktası) var.

## 1. FFCore'un bugünkü yetenekleri (0.2.5 main + 0.2.6 READY dalları)

Tek ürün, tek Linux sunucu, Docker Compose. İki profil aynı kod: `llmaas` (model sağlayıcıdan,
orta katman kurumda; varsayılan) ve `airgap` (model kurum sunucusunda, dış ağ yok) (PLAN 2b).

### 1.1 Agents (Agent Platform)

| Yetenek | Durum | Kanıt |
|---|---|---|
| Tanımı veri olan agent (JSON, C8), formdan kurulum sihirbazı | var | `backend/ffcore/runtime/definition.py` `AgentDefinition`; `docs/agentlar.md` "Definition" |
| Sürüm, taslak / yayın, manifest dışa ve içe aktarma | var | `docs/agentlar.md` "Lifecycle", "Manifest (06b)" |
| Yayın sınav kapısı (sınavı geçmeyen sürüm yayınlanmaz) | var | `docs/evaluation.md` "The publish gate" (409 `eval_gate_failed`) |
| Bilgi tabanı bağlama `always` / `tool` modu, filtre | var | `runtime/definition.py` `KnowledgeRef.mode` |
| MCP ve OpenAPI araç tüketme, aksiyon bazında açık/kapalı | var | `docs/araclar.md`; `services/mcp_client.py` |
| OpenAPI'yi MCP sunucusu olarak yayınlama | var | `services/mcp_publish.py`; `docs/araclar.md` "Publish an MCP server (05b)" |
| Serbest text-to-SQL (salt-okunur sunum DB'si, sqlglot doğrulama) | var | `services/mcp_sql.py`; `docs/araclar.md` "Built-in: mcp-sql" |
| İnsan onayı (HITL), kanal içinden onay | var | `docs/onaylar.md`; `docs/kanallar.md` "Approvals in the channel" |
| Koşullu onay kuralı ("tutar X'in üstündeyse") | yok | `docs/onaylar.md` "Not yet" |
| Kullanıcıya soru (`ask_user`), yapısal çıktı, bağlam bütçesi | var | `runtime/definition.py` alanları; `docs/agentlar.md` "The context budget" |
| Kullanıcıya özel kalıcı hafıza (kullanıcı kontrolünde) | var | `backend/ffcore/memory/`; `docs/hafiza.md` |
| Kanallar: web widget, Slack, Teams, Mattermost | var | `backend/ffcore/channels/`; `docs/kanallar.md` |
| OpenAI-uyumlu facade üzerinden agent çağrısı | var | `docs/api.md` "OpenAI-compatible facade" |
| Dış agent bağlama (OpenAI-uyumlu uç, metin olarak) | var | `services/facade_external.py` (06b-2) |
| Zamanlanmış ve webhook tetikleyici | yok (enum rezerve) | `runtime/contracts.py:79` `TriggerType.schedule/webhook`; uygulayıcı bulunamadı (grep); PLAN 9 kapsam dışı |
| Çoklu agent / alt agent devri | yok | PLAN 9 "alt agent (sub-agent) devri" kapsam dışı |
| A2A protokolü | yok | kaynakta `a2a` geçmiyor (grep) |
| Görsel akış tasarımcısı | yok (bilinçli) | PLAN 9 |
| Kod çalıştırma sandbox'ı | yok (bilinçli) | PLAN 9; KARARLAR "Reddedilenler" Cognipeer servisleri |
| Tek graf profili (`runtime_profile: default`) | kısmi | `runtime/definition.py:162` |

### 1.2 Governance / Control Plane

| Yetenek | Durum | Kanıt |
|---|---|---|
| Proje, rol (admin/developer/analyst/user) × erişim modu (edit/read) | var | PLAN 2 "Kimlik"; `docs/api.md` "Roles and access mode" |
| SSO: OIDC (Keycloak, Entra ID), LDAP, grup eşleme, devre dışı bırakma eşitlemesi | var | `core/oidc_auth.py`, `core/ldap_auth.py`; `docs/kimlik.md` |
| SAML, SCIM, MFA | yok | `docs/kimlik.md` "Not included" |
| Her mutasyon audit'te, CSV dışa aktarım (≤ 10.000 satır) | var | `core/audit.py`; `docs/api.md` "Audit trail (read)" |
| Saklama sınıfları (retention), elle koşu gerçek silme | var | `services/retention.py`; `docs/api.md` "Retention" |
| Uyarılar ve bildirim (e-posta, webhook, UI) | var | `models/alerts.py:48`; `docs/api.md` "Alerts and notifications" |
| Guardrail motoru: 7 aşama, off/monitor/enforce, fail-closed | var | `guardrails/categories.py`; `docs/guardrail.md` |
| PII: regex + Türkçe NER, redact/mask/tokenize, geri çevirme kuralları | var | `guardrails/recognizers/`; `docs/guardrail.md` (C17) |
| Secrets ve araç argümanı kuralları | var | `guardrails/schemas.py:28` `SUPPORTED_RULE_TYPES` |
| Prompt injection sınıflandırıcısı | **yok** | `guardrails/schemas.py:30` `LATER_RULE_TYPES` (reddedilir); `docs/guardrail.md:351` "injection model is not part of 08 full" |
| Konu (topic), yasaklı sözcük, çıktı biçimi kuralları | yok | aynı satır |
| Akış (stream) aşamasında kural | kısmi, doğrulanmadı | `guardrails/schemas.py` `UNSUPPORTED_STAGES`; `docs/guardrail.md` stream tablosu |
| Dış ağa çıkış izin listesi, SSRF korumalı istemci | var | `core/egress.py`; `docs/kurulum.md` (`EGRESS_ALLOWLIST`) |
| Sağlayıcıya giden her mesajın egress denetimi | var | KARARLAR "Modele giden tüm mesajlar egress'ten geçer" |
| Sağlayıcı anahtarı DB'de Fernet, maskeli | var | KARARLAR "Reddedilenler" (anahtar satırı); `core/secrets.py` |
| Dış kasa (Vault) | yok | KARARLAR: istek gelirse additive sürücü |
| AI envanteri, model/agent kartı, risk sınıfı, EU AI Act / ISO 42001 eşlemesi | **yok** | kaynakta `model_card`, `risk`, `ai_act`, `inventory` geçmiyor (grep) |
| Veri işleme belgesi (sağlayıcıya ne gider) | kısmi (elle belge) | `docs/veri-isleme.md` |

### 1.3 Knowledge (Enterprise RAG)

| Yetenek | Durum | Kanıt |
|---|---|---|
| Üç katman raw/silver/gold, gerekçeli kalite kapıları 0/1/2 | var | `knowledge/gates.py`; `docs/bilgi-tabani.md` "Quality gates" |
| Dönüştürme: PDF, Office, OCR, e-posta temizliği, video | var | `knowledge/convert/`; `knowledge/mail_clean.py`; `docs/bilgi-tabani.md` "Video" |
| Hibrit arama (dense + BM25/sparse, RRF) + reranker, her sorgunun 30 adayı kayıtlı | var | `knowledge/search.py`; `docs/bilgi-tabani.md` "Embedding and search" |
| Yerel embedding (bge-m3), belge dışarı çıkmaz | var | PLAN 2b tablo; `knowledge/embed.py` |
| pgvector / Qdrant sürücüsü, sürücüler arası taşıma | var | `knowledge/vectorstore/`; `docs/bilgi-tabani.md` "migrate-vectors" |
| Veri kaynakları: Confluence (Cloud + DC), Jira, SharePoint Online/OneDrive, ağ klasörü | var (4) | `sources/`; `docs/veri-kaynaklari.md` |
| Zamanlı artımlı senkron (en kısa 5 dk), güvenli silme | var | `docs/veri-kaynaklari.md` "Schedule", "Safe delete" |
| Kaynak yetkisinin indekse taşınması (ACL) | var (senkron anında genişletilir) | `sources/acl.py`; `docs/veri-kaynaklari.md` "Permissions (ACL)" |
| Sorgu anında kaynakta yetki doğrulama (late binding) | yok | aynı bölüm: gruplar senkron anında açılır |
| Kaynak gösterimi, güven skoru (varsayılan kapalı) | var | TERMINOLOGY "güven skoru"; `runtime/definition.py` `AnswerRules` |
| Türkçe normalizer | var (TR katmanı varsayılan kapalı) | `knowledge/normalize.py` |
| Son kullanıcı sohbet ekranı, geri bildirim | var | `docs/chat.md` |
| Sorgu yeniden yazma (rewrite) | doğrulanmadı | PLAN 7 04b satırında var, `knowledge/search.py`'de bulunamadı |
| Kurumsal arama ekranı (sohbet dışı, uygulamalar arası) | yok | konsolda yalnız KB arama paneli (`docs/onyuz.md`) |
| Bağlayıcı genişliği (Google Drive, e-posta kutusu, ServiceNow, web) | yok | PLAN 9 kapsam dışı |
| Bilgi grafı / GraphRAG, tam belge okuma aracı | yok (bilinçli) | KARARLAR "Reddedilenler" (`knowledge_read_document*`) |

### 1.4 Gateway

| Yetenek | Durum | Kanıt |
|---|---|---|
| Tek giriş kapısı `/v1/chat/completions` (OpenAI uyumlu), `/v1/models` | var | `api/facade.py`; `docs/api.md` "Routes" |
| `/v1/embeddings`, Anthropic `/v1/messages`, Responses API | yok | `docs/api.md` "Routes" yalnız iki rota |
| Sağlayıcılar: Anthropic, OpenAI, Azure, Bedrock, Ollama, vLLM (LiteLLM) | var | PLAN 2b; `docs/gateway.md` |
| Tablolardan LiteLLM uzlaştırıcısı, sanal model adı `<proje>.<model>` | var | `services/litellm_reconcile.py`; `docs/gateway.md` "One source" |
| Açık fallback (örtük yok), olay kaydı | var | `docs/gateway.md` "Fallback" |
| API anahtarı: kapsam, CIDR, ACL rolü | var | PLAN 6 (03c); `docs/api.md` "API keys" |
| Kota: proje / anahtar / kullanıcı; rpm…ay, eşzamanlı, token, USD | var | `models/quota.py`; `docs/api.md:293` |
| Model başına fiyat, koşu başına maliyet | var | `docs/gateway.md` "Request settings"; `docs/agentlar.md` "Run cost" |
| Facade'da guardrail ve PII tokenize | var | `services/facade_guard.py` |
| Yanıt önbelleği (tam / anlamsal) | **yok** | kaynakta önbellek kullanımı yok (grep `cache`) |
| Yük dengeleme / dağıtımlar arası yönlendirme | yok | `docs/gateway.md` yalnız fallback anlatır |
| Model başına öncelikli eşzamanlılık yuvası (`LLM_SLOTS`) | var | `runtime/scheduler.py` |
| MCP ağ geçidi (yayınlanan MCP sunucusu + kimlik) | kısmi | `services/mcp_publish.py`; tüketilen MCP'ler için merkezi geçit doğrulanmadı |

### 1.5 Trace ve Eval (LLMOps)

| Yetenek | Durum | Kanıt |
|---|---|---|
| Her LLM ve araç çağrısının izi, maliyet, gecikme (Langfuse) | var | `core/tracing.py`; `docs/izleme.md` |
| Prompt yönetimi (Langfuse, sürüm ve etiket) | var | `core/prompts.py`; `docs/izleme.md` "Prompts" |
| Sınav: dataset, suite, run, 8 scorer (LLM judge, SQL sonucu, kaynak, gecikme/maliyet dahil) | var | `evaluation/scorers.py`; `docs/evaluation.md` "Scorers" |
| Aşama bazlı teşhis (`outcome_label`: not_retrieved, below_rerank_floor…) | var | `evaluation/diagnosis.py`; `docs/evaluation.md` "Stage diagnosis" |
| İki sınavı karşılaştırma, koşudan sınav maddesi | var | `evaluation/compare.py`, `evaluation/from_run.py` |
| Kullanıcı ve uzman geri bildirimi (Langfuse score) | var | `docs/chat.md:63` |
| Panolar: genel bakış, kullanım, sistem durumu, uyarılar | var | `docs/onyuz.md` "Overview", "Operate" |
| Üretim trafiğinde sürekli (online) değerlendirme | **yok** | `evaluation/` yalnız sınav koşusu; "online" geçmiyor (grep) |
| Kalite / drift uyarısı (cevap oranı, red oranı eşiği) | yok | `models/alerts.py` kullanım ve onay odaklı; kalite metriği doğrulanmadı |
| Red team / saldırı sınav setleri | kısmi (test senaryosu) | `services/ticket-desk/README.md` F11 zehirli bilet, ürün özelliği değil |
| OpenTelemetry | doğrulanmadı | `core/tracing.py` OTel izi taşıyor; dış OTel toplayıcıya ihraç belgelenmemiş |

## 2. Pazar resmi (Aralık 2026)

### 2.1 Analist çerçevesi

Gartner üç ayrı Magic Quadrant yayımlıyor. Bizim beş kategorimizden üçü bunlara denk geliyor:

| Rapor | Tarih | Liderler (satıcı ya da basın beyanı) |
|---|---|---|
| AI Governance Platforms (ilk baskı) | Mayıs/Haziran 2026 | IBM, ServiceNow, Truyo; Challenger Holistic AI; Visionary Credo AI, OneTrust, ModelOp, Monitaur, Airia |
| AI Agent Management Platforms (ilk baskı) | 27 Ekim 2026 | Microsoft, IBM, ServiceNow (tek basın kaynağı); Dify Niche Player (kendi beyanı) |
| AI Gateways | Market Guide Ekim 2025, MQ Kasım 2026 | liderler doğrulanmadı; TrueFoundry Visionary (kendi beyanı) |

Enterprise RAG ve LLMOps için MQ yok; bu iki alan ürün karşılaştırmasıyla ölçülüyor.

### 2.2 Belirleyici gözlemler

1. **Kategori liderleri SaaS.** Microsoft, Google, Salesforce ve ServiceNow kurum içine kurulmuyor.
   Açık kurum içi seçeneği olan tek lider IBM (watsonx Orchestrate ve watsonx.governance). Kurum
   içi ve airgap tarafında güçlü olanlar dar ürünler: Dify ve n8n (agent), Onyx, Cohere North ve
   Vectara (RAG), LiteLLM Enterprise, TrueFoundry ve Kong (gateway), Langfuse ve Opik (LLMOps),
   NeMo Guardrails (çalışma anı koruması).
2. **Beş kategoriyi kurum içinde tek üründe toplayan rakip yok.** Kurum içi alıcı bugün üç ile
   beş ürünü yan yana kurup birbirine bağlıyor. FFCore'un pazardaki asıl yeri bu boşluk.
3. **Kategoriler yakınsıyor.** Gateway ürünleri MCP ve A2A trafiğini de yönetiyor (Kong Agent
   Gateway, TrueFoundry, IBM ContextForge). Yönetişim ürünleri agent envanterine ve çalışma anı
   uygulamasına iniyor (ServiceNow AI Control Tower, Credo AI Agent Registry). Pazar 2025-2026'da
   hızla birleşti: Langfuse → ClickHouse, Portkey ve Protect AI → Palo Alto, Lakera → Check Point.
4. **Protokoller.** MCP Aralık 2025'ten beri Linux Foundation Agentic AI Foundation'da ve giriş
   bileti. A2A v1.0 kararlı sürümde; Microsoft 1.0, Google ve IBM v0.3 destekliyor. Liderler
   için giriş biletine dönüşüyor, kurum içi ürünlerde ise hâlâ ayrıştırıcı.
5. **Mevzuat.** EU AI Act Digital Omnibus ile yüksek riskli yükümlülükler 2 Aralık 2027'ye (gömülü
   ürünlerde 2 Ağustos 2028'e) kaydı. Bu süre, kayıt tutma (md. 12/26), insan gözetimi (md. 14),
   envanter ve risk sınıflandırması özelliklerini hazırlamak için zaman tanıyor. ISO/IEC 42001
   satın alma anketlerinde sorulur oldu. NIST AI RMF gönüllü bir çerçeve; üretken yapay zekâ için
   AI 600-1 profili var.

## 3. Kategori tabloları

Sütunlar: yetenek | rakiplerde (araştırma notundaki kodla: A, G, R, W, O) | FFCore'da (bölüm 1
kanıtı) | önem | tahmini çaba. "GB" giriş bileti (table stakes), "AY" ayrıştırıcıdır.

### 3.1 AI Agent Platform

Kurum içinde karşılaştırılan rakipler: IBM watsonx Orchestrate, Dify Enterprise, LangSmith
Deployment (eski LangGraph Platform), n8n, Cohere North. SaaS referansları: Microsoft Copilot
Studio/Foundry, Google Gemini Enterprise Agent Platform, Salesforce Agentforce, ServiceNow.

| Yetenek | Rakiplerde | FFCore | Önem | Çaba |
|---|---|---|---|---|
| Kod yazmadan agent kurma + API/SDK (A1, GB) | herkes | **var**: form sihirbazı, JSON tanım, manifest (1.1) | yüksek | — |
| MCP istemcisi (A2, GB) | herkes | **var**: `services/mcp_client.py` | yüksek | — |
| Agent ya da iş akışını MCP sunucusu olarak yayınlama (A3, AY→GB) | Dify, ServiceNow, Glean, Microsoft | **kısmi**: OpenAPI → MCP var, agent → MCP yok | orta | S |
| A2A gelen ve giden (A4, AY) | Microsoft, Google, IBM, ServiceNow, Salesforce | **yok** | yüksek (2027'de GB) | M |
| Agent / MCP kayıt defteri, üçüncü taraf agent'lar dahil (A5, AY) | Google, Microsoft, IBM, ServiceNow | **kısmi**: agent, araç ve MCP sunucu listeleri var; dış agent yalnız OpenAI uyumlu | orta | M |
| Kalıcı durumlu koşu, kaldığı yerden devam (A6, GB) | LangSmith Deployment, Foundry, Orchestrate | **var**: checkpoint ve devam (`runtime/checkpoints.py`, `runtime/resume.py`) | yüksek | — |
| İnsan onayı (A7, GB) | herkes | **var** ve kanal içinden; koşullu kural yok | yüksek | S (koşullu kural) |
| Deterministik akış + agent adımı (A8, GB) | Copilot Studio, Dify, n8n | **yok** (bilinçli; görsel tasarımcı PLAN 9) | orta | — (önerilmez) |
| Çoklu agent orkestrasyonu (A9, GB) | Microsoft, IBM, CrewAI, LangGraph | **yok** (PLAN 9) | yüksek | M (agent-as-tool) |
| Agent sınavı ve yayın kalite kapısı (A10, AY) | Salesforce Testing Center, Copilot Studio, LangSmith | **var**, rakiplerden derin: sürüm özetine bağlı yayın kapısı (`docs/evaluation.md`) | yüksek | — |
| Agent başına kimlik, en az yetki, on-behalf-of (A11, AY) | Microsoft Entra Agent ID | **kısmi**: `X-On-Behalf-Of`, upstream kimlik (`docs/araclar.md` "Upstream identity"); agent'ın kendi kimliği yok | orta | M |
| Zamanlanmış ve olay tetikleyici (A6/A8 içinde, GB) | LangSmith cron, n8n, Copilot Studio | **yok**: enum rezerve | yüksek | M |
| Bilgisayar kullanımı (computer use) agent'ı (A12, AY) | Copilot Studio | yok | düşük | — (önerilmez) |
| Hazır agent şablon kataloğu (A13, GB) | IBM, Glean, Dify | **kısmi**: 13a iki şablon, plan/18 senaryoları | orta | S |
| Kurum içi + airgap (A14, AY) | Dify, n8n, Cohere North, IBM | **var**, iki profil tek kod | yüksek | — |
| Oturumlar arası hafıza (A15, AY) | Cohere North 2, Glean, LangGraph store | **var**, kullanıcı kontrolünde (`docs/hafiza.md`) | orta | — |
| Kanallar (Slack, Teams, widget) | Copilot Studio, Agentforce, n8n | **var**: dört kanal, kanal içi onay | orta | — |

### 3.2 AI Governance / AI Control Plane

Rakipler: IBM watsonx.governance (kurum içi), ServiceNow AI Control Tower, Credo AI, Holistic AI,
OneTrust, Microsoft Purview. Çalışma anı katmanı: NVIDIA NeMo Guardrails (açık kaynak, kurum içi),
Palo Alto Prisma AIRS, Check Point (Lakera).

| Yetenek | Rakiplerde | FFCore | Önem | Çaba |
|---|---|---|---|---|
| AI envanteri: kullanım alanı, model, agent, sağlayıcı (G1, GB) | IBM, ServiceNow, Credo, Holistic, OneTrust | **kısmi**: kayıtlar tablolarda var (agents, models, providers, tools, KB); envanter görünümü, sahip, amaç alanı yok | yüksek | M |
| Model / agent kartı, yaşam döngüsünden dolan (G3, GB) | IBM factsheets, Credo agent cards | **yok**; manifest kartın ham maddesi | yüksek | S-M |
| Mevzuat politika paketleri: EU AI Act, ISO 42001, NIST (G4, GB) | IBM, Credo, Holistic, OneTrust | **yok** | yüksek | M |
| Kullanım alanı başına risk sınıfı ve etki değerlendirmesi (G5, GB) | IBM, Credo, Holistic | **yok** | yüksek | S (alan + form) |
| Onay akışı: devreye alma onayı (G6, GB) | IBM, ServiceNow, Credo | **kısmi**: sınav kapılı yayın + rol; ikinci kişi onayı yok | orta | S |
| Agent'a özgü yönetişim: bağımlılık grafı, durdurma (G7, AY) | ServiceNow, Credo, IBM | **kısmi**: yayından kaldırma var (doğrulanmadı: anlık durdurma düğmesi), bağımlılık grafı yok | orta | S |
| Çalışma anı koruması: prompt injection, PII, toksisite, konu (G8, GB) | NeMo, Lakera, Prisma AIRS, Kong, LiteLLM | **kısmi**: PII (TR NER dahil), secrets, tool_args var; **injection, konu, yasaklı sözcük yok** | **yüksek** | M |
| Otomatik red team (G9, AY) | Holistic, Prisma AIRS, Lakera | **kısmi**: test senaryosu (zehirli bilet F11), ürün özelliği değil | orta | M |
| Sürekli değerlendirme kanıtının yönetişim kaydına bağlanması (G10, AY) | IBM, Holistic | **kısmi**: sınav sonuçları var, üretim trafiği değerlendirilmiyor | orta | (Öneri 3 ile) |
| Değiştirilemez audit, uyum dışa aktarımı (G11, GB) | Purview, IBM, LiteLLM | **var**: her mutasyon + CSV; değiştirilemezlik (append-only, hash zinciri) doğrulanmadı | yüksek | S (hash zinciri) |
| Yapay zekâ trafiğinde veri koruma, DLP (G12, AY) | Purview, Cloudflare, Glean Protect | **var**: egress aşaması, tokenize ve geri çevirme (C17); kurum içi alıcı için güçlü | yüksek | — |
| Kurum içi yönetişim (G13, AY, nadir) | IBM, NeMo | **var** | yüksek | — |
| Gölge AI keşfi (G2, AY) | Holistic, Credo, Prisma, Purview | yok | düşük | — (önerilmez: ağ izleme işi) |
| SSO / SCIM / MFA (W11, GB) | LiteLLM Ent, Portkey, Kong, TrueFoundry | **kısmi**: OIDC + LDAP var; SAML, SCIM yok (`docs/kimlik.md`) | yüksek | M |

### 3.3 Enterprise RAG / Knowledge Assistant

Rakipler: Glean (müşteride barındırılan, Dell ile kurum içi), Microsoft 365 Copilot, Elastic,
Cohere North (airgap), Onyx (açık kaynak, airgap). Ek: Vectara, Coveo, Atlassian Rovo.

| Yetenek | Rakiplerde | FFCore | Önem | Çaba |
|---|---|---|---|---|
| Kaynak ACL'siyle yetkili arama (R1, GB) | Glean, M365, Onyx, Coveo, Elastic DLS | **var**: grup eşleme, senkronda genişletme; sorgu anında doğrulama yok | yüksek | — |
| Bağlayıcı kataloğu ve artımlı senkron (R2, GB) | Glean 275+, Onyx 40+, Coveo, M365 | **zayıf**: 4 kaynak | **yüksek** | L (SDK + 4-6 kaynak) |
| Hibrit arama + reranker (R3, GB) | herkes | **var**, her sorgu adaylarıyla kayıtlı (`kb_queries`) | yüksek | — |
| Kaynak gösterimi (R4, GB) | herkes | **var** | yüksek | — |
| Ingest: ayrıştırma, OCR, çok biçim (R5, GB) | Dify, Vectara, Elastic, Cohere | **var**, gerekçeli kapılarla rakiplerden derin | yüksek | — |
| Dış agent'lara arama API'si (R6, AY→GB) | Coveo, Vectara, Glean, Elastic | **kısmi**: KB arama API'si (`docs/api.md` "Knowledge bases (04a)"); API anahtarı kapsamıyla dışa açık olduğu doğrulanmadı | orta | S |
| Bilgiyi MCP sunucusu olarak sunma (R7, AY) | Glean, Atlassian, Coveo | **kısmi**: `mcp-search` iç servis; dış MCP istemcisine açık değil (doğrulanmadı) | orta | S |
| Kurumsal bilgi grafı (R8, AY) | Glean, Atlassian, M365 | yok (bilinçli) | düşük | — (önerilmez) |
| Cevap başına dayanaklılık skoru (R9, AY) | Vectara HHEM | **kısmi**: güven skoru (`cited`) hesaplanır, rozet kapalı; ölçülmüş dayanaklılık modeli yok | orta | M |
| KB üstünde aksiyonlu asistan (R10, GB) | Glean, Cohere, Onyx, Rovo | **var**: agent + araç + onay | yüksek | — |
| İndekslenmiş derlemde hassas içerik tespiti (R11, AY) | Glean Protect, Purview | **kısmi**: Kapı 0 secrets, ingest PII maskesi; derlem taraması raporu yok | orta | S |
| Kurum içi + yerel model (R12, AY) | Onyx, Cohere North, Vectara | **var** | yüksek | — |
| Oturumlar arası hafıza (R13, AY) | Glean, Cohere North 2 | **var** | orta | — |
| Türkçe dil derinliği (normalizer, NER, TR sınav seti) | rakiplerde belirgin değil | **var** | yüksek (bölge pazarı) | — |

### 3.4 AI / LLM Gateway

Rakipler: LiteLLM Enterprise (airgap), Kong AI Gateway, Portkey (Palo Alto), TrueFoundry (airgap),
Azure APIM AI gateway, Cloudflare AI Gateway (SaaS).

| Yetenek | Rakiplerde | FFCore | Önem | Çaba |
|---|---|---|---|---|
| OpenAI uyumlu tek API, yerel modeller dahil (W1, GB) | herkes | **var**: chat + models; `/v1/embeddings` ve diğer API biçimleri yok | yüksek | S |
| Proje / anahtar / kullanıcı başına sanal anahtar (W2, GB) | LiteLLM, Portkey, TrueFoundry | **var** | yüksek | — |
| Para birimiyle bütçe + uyarı (W3, GB) | LiteLLM, Portkey, TrueFoundry | **var** | yüksek | — |
| Token tabanlı, çok pencereli limit (W4, GB) | herkes | **var** (rpm…ay, eşzamanlı, token) | yüksek | — |
| Fallback, yeniden deneme, **yük dengeleme** (W5, GB) | herkes | **kısmi**: açık fallback ve yeniden deneme var; dağıtımlar arası dengeleme yok | orta | S |
| Maliyet ve kullanım atfı (W6, GB) | herkes | **var** | yüksek | — |
| Tam ve anlamsal önbellek (W7, GB/AY) | Kong, APIM, Portkey, Cloudflare | **yok** | orta | S-M |
| Yoldaki guardrail: PII, injection, içerik (W8, GB) | herkes | **kısmi**: injection yok (3.2) | yüksek | (Öneri 1) |
| MCP ağ geçidi: kayıt, merkezi OAuth, araç başına RBAC, limit, log (W9, AY→GB) | Kong, TrueFoundry, Portkey, APIM, IBM | **kısmi**: araç kaydı, aksiyon açık/kapalı, onay, upstream kimlik var; dış MCP istemcileri için geçit yok | yüksek | M |
| A2A / agent ağ geçidi (W10, AY) | Kong, TrueFoundry, Google | yok | orta | (Öneri 4) |
| SSO / SCIM / RBAC + yönetim audit'i (W11, GB) | herkes (kurumsal) | **kısmi**: SCIM yok | yüksek | (Öneri 10) |
| OTel ile log ve iz ihracı (W12, GB) | herkes | **kısmi**: Langfuse'a iz var; kurumun kendi OTel toplayıcısına ihraç belgelenmemiş | orta | S |
| Koşullu yönlendirme, A/B (W13, AY) | Cloudflare, Portkey, TrueFoundry | yok | düşük | — ("auto" değilse ileride) |
| İki düzlem birden airgap (W14, AY) | TrueFoundry, LiteLLM Ent | **var**: tek düzlem, `OFFLINE=true` | yüksek | — |
| Uygulamadan önce yalnız uyar modu (W15, AY) | TrueFoundry | **kısmi**: guardrail'de monitor var; kotada doğrulanmadı | düşük | S |

### 3.5 LLMOps (izleme ve değerlendirme)

Rakipler: Langfuse (FFCore'un içinde), LangSmith, Arize Phoenix/AX, Braintrust, Datadog LLM
Observability. Ek: W&B Weave, Galileo, Comet Opik.

| Yetenek | Rakiplerde | FFCore | Önem | Çaba |
|---|---|---|---|---|
| OTel uyumlu iz: LLM, araç, arama, çok adımlı agent (O1, GB) | herkes | **var** (Langfuse) | yüksek | — |
| Maliyet / token / gecikme panoları (O2, GB) | herkes | **var**: konsol genel bakış + Langfuse | yüksek | — |
| Prompt yönetimi, sürüm ve etiket (O3, GB) | Langfuse, LangSmith, Phoenix | **var** (Langfuse) | yüksek | — |
| Playground, modelleri yan yana deneme (O4, GB) | Langfuse, LangSmith, Braintrust | **kısmi**: agent test paneli ve Langfuse playground; konsolda yan yana model karşılaştırma doğrulanmadı | orta | S |
| Dataset + çevrimdışı deney (O5, GB) | herkes | **var** | yüksek | — |
| LLM-as-judge (O6, GB) | herkes | **var**, FFCore motorunda (KARARLAR 4 Kasım) | yüksek | — |
| Üretim trafiğinde örneklemeli online değerlendirme (O7, GB) | Langfuse, LangSmith, Arize AX, Datadog | **yok** | **yüksek** | M |
| İnsan etiketleme kuyruğu, geri bildirim (O8, GB) | Langfuse, LangSmith, Arize | **kısmi**: kullanıcı ve uzman geri bildirimi var; kuyruk Langfuse'ta, konsola bağlı değil | orta | S |
| Agent gidişat görünümü ve araç doğruluğu sınavı (O9, AY) | Datadog, Arize, LangSmith | **kısmi**: koşu olayları ve aşama teşhisi var; araç seçimi doğruluk scorer'ı yok | orta | S |
| Hataların otomatik kümelenmesi (O10, AY) | LangSmith Insights, Braintrust Loop | **kısmi**: `outcome_label` ile kural tabanlı sınıf; kümeleme yok | düşük | — |
| CI/CD sınav kapısı (O12, AY) | Braintrust, Salesforce, LangSmith | **var**: yayın kapısı (API ile CI'dan çağrılabilir) | yüksek | — |
| Saklamadan önce PII maskeleme (O13, GB) | Datadog SDS, Galileo | **var**: egress ve iz öncesi tokenize (C17) | yüksek | — |
| Küçük amaçlı değerlendirme modelleri (O14, AY) | Galileo Luna-2, Vectara HHEM | yok | düşük | (Öneri 1 ve 3 ile kısmen) |
| Tam kurum içi, açık lisans (O15, AY) | Langfuse, Opik, Phoenix | **var** | yüksek | — |

## 4. Önceliklendirilmiş ilk 10 boşluk

Sıralama ölçütü: (a) kaç kategoride giriş biletini kapatıyor, (b) kurum içi alıcının elemesinde
sorulup sorulmadığı, (c) çaba, (d) altındaki platformun (LiteLLM, Langfuse, LangGraph, Postgres,
arq) zaten sunup sunmadığı (ARCH-09). Öneri numaraları taslaktır; FOLLOWUP ya da paket numarasını
koordinatör verir.

| # | Boşluk | Güçlendirdiği kategori | Çaba | PLAN değişikliği |
|---|---|---|---|---|
| 1 | Prompt injection ve içerik kuralları (injection, topic, banned_words) | Governance, Gateway, Agent | M | yok (brief 08'de var, ertelenmiş) |
| 2 | Online değerlendirme ve kalite uyarısı | LLMOps, Governance | M | yok |
| 3 | AI envanteri, agent/model kartı, risk sınıfı ve uyum kanıt paketi | Governance | M-L | yeni paket |
| 4 | Çoklu agent: agent-as-tool ve A2A | Agent, Gateway | M-L | **evet** (PLAN 9 "alt agent devri") |
| 5 | Zamanlanmış ve webhook tetikleyici | Agent | M | **evet** (PLAN 9) |
| 6 | MCP ağ geçidi ve bilgiyi MCP olarak sunma | Gateway, RAG, Agent | M | yok (05b genişlemesi) |
| 7 | Gateway genişliği: önbellek, yük dengeleme, embeddings, OTel ihracı | Gateway, LLMOps | S-M | yok |
| 8 | Bağlayıcı SDK'sı ve ikinci dalga kaynaklar | RAG | L | **evet** (PLAN 9 bağlayıcı listesi) |
| 9 | Red team sınav setleri | Governance, LLMOps | S-M | yok |
| 10 | SCIM ve SAML (Keycloak aracılığıyla) | Governance, Gateway | M | yok (17 genişlemesi) |

### Öneri 1: Prompt injection ve içerik kuralları

- **Boşluk:** `guardrails/schemas.py:30` `injection`, `topic`, `banned_words` ve `output_format`
  kurallarını reddediyor. Bütün gateway ve çalışma anı koruma rakiplerinde bu bir giriş bileti
  (G8, W8). FFCore'un kendi test senaryosu bile zehirli bilet (F11) üzerine kurulu; ürün bu
  saldırıya karşı yalnız araç onayı ve egress ile korunuyor.
- **80/20:** Sınıflandırıcıyı biz eğitmiyoruz. Kurum içinde çalışan açık bir model (Prompt
  Guard sınıfı küçük bir sınıflandırıcı ya da NeMo Guardrails'ın jailbreak rail'i) mevcut kural
  motoruna yeni bir `engine` olarak bağlanıyor. Bu, NER'in bağlandığı yolun aynısı: süreç içi
  model, yerel ağırlık (KARARLAR "Model ağırlıkları ve dış ağ"). `topic` ve `banned_words`
  regex motoruyla ucuza çıkıyor. Varsayılan monitor modu; enforce açık tercih, "auto" yok.
  `tool.post` aşamasında araç çıktısına uygulanması dolaylı injection'ı (belge ya da bilet
  içinden gelen talimat) kapatıyor. Rakiplerin çoğu bunu yapmıyor.
- **Ölçüm şartı:** Türkçe injection örnekleri için 13a'ya bir set ekleniyor; model seçimi bu
  setteki recall ve yanlış pozitif oranıyla yapılıyor (NER aday seçimindeki desen).
- **Taslak:** `FOLLOWUP-öneri-1 / paket 08-2 "injection ve içerik kuralları"`; touch-zone
  `backend/ffcore/guardrails/**`, `docs/guardrail.md`, 13a seti. C4'e additive (yeni kural
  türleri, aşama değişmiyor).

### Öneri 2: Online değerlendirme ve kalite uyarısı

- **Boşluk:** Sınav yalnız elle ya da yayın öncesinde koşuyor. Üretimdeki cevap kalitesi
  ölçülmüyor (O7, G10). Langfuse, LangSmith, Arize AX ve Datadog'da bu standart.
- **80/20:** Yeni motor kurulmuyor. Mevcut scorer'lar (`evaluation/scorers.py`) ve FFCore judge'ı
  (KARARLAR 4 Kasım: judge FFCore'da koşar) yayınlanmış agent'ın koşularından açık bir oranla
  örneklenen kısma, `llm-background` kuyruğunda ve arka plan penceresinde uygulanıyor. Sonuç
  Langfuse score olarak yazılıyor; ayrı tablo yok. Kalite metrikleri (`outcome_label` dağılımı,
  judge ortalaması, `declined` oranı) mevcut `alert_rules`'a yeni metrik olarak ekleniyor.
  Örnekleme oranının varsayılanı 0 (kapalı), açmak açık tercih. Referans cevabı olmayan
  üretim koşusunda yalnız referanssız scorer'lar (judge'ın dayanaklılık rubriği,
  `cites_source` varlığı, gecikme/maliyet) çalışıyor. Bu ayrım belgeye yazılıyor (ARCH-13).
- **Değer:** Yönetişim kaydına "sürekli değerlendirme kanıtı" veriyor (Öneri 3'ün girdisi).
  Kurum içinde rakipsiz bir yetenek: Langfuse online değerlendiricisi modeli Langfuse'tan
  çağırıyor, FFCore ise `LLM_SLOTS` ve egress denetiminden geçiriyor.
- **Taslak:** paket `09-3 online değerlendirme`; touch-zone `backend/ffcore/evaluation/**`,
  `services/alerts.py`, `docs/evaluation.md`, 10c uyarı ekranı.

### Öneri 3: AI envanteri, kart, risk sınıfı ve uyum kanıt paketi

- **Boşluk:** Yönetişim MQ'sundaki herkesin giriş bileti: envanter, kart, risk sınıfı, politika
  paketi (G1, G3, G4, G5). FFCore'da ham veri var ama görünüm ve kanıt dışa aktarımı yok.
- **80/20:** GRC ürünü kurulmuyor (OneTrust ya da Credo'yla genişlikte yarışılmaz, ARCH-12).
  FFCore'un elinde rakiplerin dışarıdan topladığı kanıt zaten var: agent sürümleri, model ve
  sağlayıcı kataloğu, bağlı KB ve araçlar, guardrail politikası, sınav sonuçları, onaylar, audit.
  Önerilen üç parça: (1) agent'a ve modele sahip, amaç, risk sınıfı (`minimal|limited|high`,
  açık seçim, varsayılan boş = "sınıflandırılmadı", yayında uyarı) alanları; (2) bu tablolardan
  üretilen agent kartı (JSON + PDF/Markdown dışa aktarım); (3) bir tarih aralığı için uyum kanıt
  paketi: EU AI Act md. 12 (kayıt), md. 14 (insan gözetimi = onaylar), md. 13 (şeffaflık = kart)
  ve ISO 42001 Annex A denetim maddelerine eşlenmiş tablo. Eşleme bir belge (`docs/uyum-esleme.md`)
  ve statik bir YAML; motor değil. Audit'e hash zinciri (append-only kanıtı) aynı pakette.
- **Değer:** "Kurum içinde kalan yönetişim" (G13) iddiasını kanıtla doldurur. Hastane ve finans
  (PayCore) alıcısının denetçisine verilecek belgeyi üretir.
- **Taslak:** yeni paket `20 yönetişim kaydı`; C3 additive kolonlar, 10c ekranı, `docs/`.
  Hukuki yorum değildir; belge bunu söylemeli.

### Öneri 4: Çoklu agent (agent-as-tool) ve A2A

- **Boşluk:** Çoklu agent orkestrasyonu agent platformlarında giriş bileti (A9). A2A, Gartner
  liderlerinin hepsinde var (A4). FFCore'da ikisi de PLAN 9 ile kapsam dışı.
- **80/20:** Orkestrasyon motoru yazılmıyor; LangGraph bunu sunuyor (ARCH-09). En küçük dilim:
  yayınlanmış bir agent'ı başka bir agent'ın `tools[]` listesine araç olarak bağlamak. Çağrı alt
  koşu (`runs.parent_run_id`) olarak açılıyor; onay, bütçe, guardrail ve iz mevcut yoldan
  geçiyor. A2A için: (a) gelen yönde facade'da yayınlanmış agent'lar için agent card ve A2A
  ucu; (b) giden yönde 06b-2 dış agent'ın A2A türü. İkisi de C11'e additive. Derinlik sınırı
  açık (`limits.max_depth`, varsayılan 1), sonsuz devir fail-loud.
- **Karar gerekiyor:** PLAN 9'daki "alt agent devri kapsam dışı" maddesi tersine döner. CPU
  `airgap`'te iç içe koşu süreyi katlar; bu yüzden yalnız `llmaas` ve GPU kabul sütunu öneriliyor.
- **Taslak:** paket `06c agent-as-tool + A2A` (iki PR: 06c-1 agent-as-tool, 06c-2 A2A).

### Öneri 5: Zamanlanmış ve webhook tetikleyici

- **Boşluk:** `TriggerType.schedule/webhook` rezerve, uygulayıcı yok. Otomasyon agent'ları
  (gece raporu, bilet geldiğinde sınıflandırma) bu olmadan kurulamıyor. n8n, LangSmith cron ve
  Copilot Studio'da standart.
- **80/20:** Zamanlayıcı yazılmıyor; `arq cron_jobs` ve 16-5'teki dakikalık takvim deseni
  kullanılıyor (KARARLAR: APScheduler reddi). Webhook, imzalı (HMAC) ve API anahtarı kapsamlı bir
  uç; gövde agent değişkenlerine açık eşlemeyle geçiyor. Koşu `trigger_type` ile ayrışıyor,
  onay gerekirse bekliyor (sahibi tanımda açık). Arka plan sınıfı ve pencere mevcut.
- **Karar gerekiyor:** PLAN 9 "zamanlanmış görevler, webhook tetikleyici" maddesi.
- **Taslak:** paket `06d tetikleyiciler`; touch-zone `runtime/`, `api/agents.py`, 10b ekranı.

### Öneri 6: MCP ağ geçidi ve bilgiyi MCP olarak sunma

- **Boşluk:** 2026'da gateway ürünlerinin hepsi MCP trafiğini yönetiyor (W9). Glean, Atlassian
  ve Coveo bilgiyi MCP sunucusu olarak dışa açıyor (R7). FFCore'un araç kaydı, aksiyon bazlı
  aç/kapa, onay ve upstream kimliği güçlü; ama bunlar yalnız FFCore agent'larına çalışıyor. Kurumun
  IDE'si ya da başka bir agent'ı FFCore'un yönettiği araçlara ve KB'ye ulaşamıyor.
- **80/20:** Yeni sunucu yazılmıyor. 05b'deki MCP yayınlama altyapısı (`services/mcp_publish.py`)
  iki kaynağa genişliyor: (a) KB araması (`mcp-search` mantığı, kullanıcının ACL'siyle), (b)
  kayıtlı araçların proje bazlı birleşik görünümü. API anahtarı kapsamı, kota, guardrail
  `tool.pre/post` ve audit mevcut yoldan geçiyor. Agent'ı MCP aracı olarak yayınlamak (A3)
  aynı yolla ve Öneri 4'le birlikte geliyor.
- **Taslak:** paket `05c MCP geçidi`; C7 ve C11'e additive.

### Öneri 7: Gateway genişliği

- **Boşluk:** Önbellek (W7), dağıtımlar arası dengeleme (W5), `/v1/embeddings` (W1) ve OTel
  ihracı (W12) yok. Gateway rakiplerinde bunlar giriş bileti.
- **80/20:** Dördünü de LiteLLM zaten sunuyor (Redis önbelleği, router stratejileri, embeddings
  rotası). Yeni iş, uzlaştırıcının (`services/litellm_reconcile.py`) bunları tablodaki açık
  ayarlardan LiteLLM'e geçirmesi ve facade'ın rotayı eklemesi. Önbellek model başına açık ayar,
  varsayılan kapalı. Guardrail ve PII tokenize'dan sonra anahtarlanıyor, böylece önbellekte ham
  kişi verisi durmuyor. Anlamsal önbellek embedding gerektiriyor; yerel bge-m3 süreç içinde
  hazır. Dengeleme yalnız aynı sanal modelin açık listelenmiş dağıtımları arasında yapılıyor; "auto"
  model seçimi yok. OTel ihracı yalnızca bir ortam değişkeni ve belge.
- **Taslak:** `FOLLOWUP-öneri-7` (01 ve 06b genişlemesi), 2-3 küçük PR.

### Öneri 8: Bağlayıcı SDK'sı ve ikinci dalga kaynaklar

- **Boşluk:** Dört kaynak, rakiplerde 40 ile 275 arası (R2). RAG kategorisinde en görünür eksik.
- **80/20:** 275 bağlayıcıyla yarışılmaz (ARCH-12). Önerilen sıra: (1) `sources/base.py`
  sözleşmesini belgeli bir SDK'ya çevirmek (uzantı noktası C14'e additive; müşteri kendi
  kaynağını yazabilsin, PayCore terfi kuralıyla uyumlu); (2) pazar sıklığına göre 4 kaynak:
  Google Drive, S3/MinIO uyumlu nesne deposu, web sitesi taraması (yalnız izin listesindeki
  alan), ServiceNow bilgi bankası. ACL, üç katman, Kapı 0 ve güvenli silme mevcut motordan geliyor.
- **Karar gerekiyor:** PLAN 9 bağlayıcı listesi. Kaynak seçimi alıcı verisiyle teyit edilmeli
  (doğrulanmadı: hangi kaynakların hedef müşterilerde yaygın olduğu).
- **Taslak:** paket `16-7 bağlayıcı SDK'sı` + `16-8..` kaynak başına alt paket.

### Öneri 9: Red team sınav setleri

- **Boşluk:** Otomatik red team yönetişimde ayrıştırıcı (G9), alıcı denetimlerinde giderek
  soruluyor. FFCore'da saldırı senaryosu yalnız test kodunda (F11).
- **80/20:** Saldırı üreteci yazılmıyor. Açık lisanslı saldırı setleri (injection, jailbreak,
  veri sızdırma, araç kötüye kullanımı) ve plan/18 zehirli senaryoları bir sınav suite'i olarak
  geliyor. Mevcut sınav motoru, `declined` beklentisi, `unanswerable_*` ve guardrail olayları
  scorer olarak kullanılıyor. Sonuç Öneri 3'ün kanıt paketine giriyor. Öneri 1'in ölçüm setiyle
  aynı malzeme.
- **Taslak:** `FOLLOWUP-öneri-9` (09 ve 13a genişlemesi).

### Öneri 10: SCIM ve SAML

- **Boşluk:** `docs/kimlik.md` SAML, SCIM ve MFA'yı dışarıda bırakıyor. Kurumsal gateway ve
  yönetişim alımında SCIM ile kullanıcı yaşam döngüsü giriş bileti (W11).
- **80/20:** SAML yazılmıyor. Keycloak SAML'ı OIDC'ye köprülüyor; bu bir belge ve test işi. MFA
  kimlik sağlayıcısında kalıyor (zaten öyle). Gerçek iş SCIM 2.0 `Users/Groups` ucu: 17'deki
  `identity_sync` devre dışı bırakma ve grup eşlemesi zaten var. SCIM yalnız tetikleyicisini
  itme modeline çeviriyor.
- **Taslak:** paket `17-4 SCIM` + `docs/kimlik.md` SAML köprüsü bölümü.

### Önerilen sıra

- **0.2.7:** FOLLOWUP-314 (alındı) + Öneri 1 + Öneri 7'nin önbellek ve embeddings parçası. Bu
  üçü PLAN değişikliği gerektirmiyor; Öneri 1 en yüksek güvenlik ve satış etkisini taşıyor.
- **0.2.8:** Öneri 2 + Öneri 9 (aynı ölçüm malzemesi) + Öneri 10.
- **0.3.0 (yönetişim sürümü):** Öneri 3 + Öneri 6.
- **PLAN 9 kararından sonra:** Öneri 4, 5, 8.

### İlk 10'a girmeyenler ve neden

| Konu | Neden şimdi değil |
|---|---|
| Görsel akış tasarımcısı, deterministik iş akışı (A8) | n8n ve Dify'ın genişlik ekseni (ARCH-12); tanım-veri modeli ve formlar korunur |
| Kod çalıştırma sandbox'ı, computer use (A12) | Kalıcı güvenlik yüzeyi; Cognipeer reddi geçerli |
| Kurumsal bilgi grafı (R8) | Pahalı, ölçülmüş değer yok; hibrit arama + ACL yeterli |
| Gölge AI keşfi (G2) | Ağ ve uç nokta izleme işi; platformun katmanı değil |
| Koşullu yönlendirme / A/B (W13) | "auto" seçim riski; açık A/B istek gelirse additive |
| Hataların otomatik kümelenmesi (O10) | `outcome_label` kural tabanlı teşhisi şimdilik yeterli |
| Koşullu onay kuralı | Küçük (S), ama Öneri 5 ile değeri artar; onunla birlikte ele alınmalı |
| **Yüksek erişilebilirlik / Kubernetes** | Aşağıdaki not |

**Tek sunucu kararına itiraz notu (META-03).** KARARLAR "Reddedilenler" Kubernetes'i "tek Linux
sunucu, tek müşteri tipi" gerekçesiyle reddediyor. Hedef "tek müşteri değil, piyasanın en iyisi"
olunca bu gerekçenin ilk yarısı zayıflıyor. Kurum içi rakiplerin hepsi (Dify, LangSmith, Onyx,
TrueFoundry, Langfuse) Helm ile kuruluyor. Büyük alıcı yüksek erişilebilirliği elemede soruyor.
Önerim K8s'i ürün çekirdeğine almak değil. Önerim, ikinci bir kurulum hedefi olarak Helm şeması
ve "durumsuz servisler yatay ölçeklenir, Postgres/Redis/Qdrant müşterinin HA çözümünde" belgesi
için bir `DECISION-` kaydı açmak. Bu kategoriye bağlı bir boşluk değil, beşinin de satış
engeli. Karar kullanıcının.

## 5. FFCore'un farkı: korunacak güçlü yanlar

1. **Beş kategori, kurum içinde tek ürün.** Kurum içi alıcı bugün Dify + Onyx + LiteLLM +
   Langfuse + NeMo'yu yan yana kurup aralarındaki kimlik, kota, audit ve PII boşluklarını kendisi
   kapatıyor. FFCore'da bunlar tek kimlik, tek audit, tek guardrail motoru ve tek kota. Rakip
   tablosundaki "kurum içi" satırlarının hepsini tek pakette karşılayan başka ürün bulunmadı.
   *Koru:* yeni yetenek ayrı servis olarak değil, mevcut kimlik / kota / audit / guardrail
   yolundan geçerek eklenir.
2. **Veri sınırı tasarımın kendisi.** Egress aşaması, PII tokenize ve bağlama duyarlı geri
   çevirme (C17), izin listeli dış ağ, sağlayıcıya giden her mesajın denetimi. Purview ya da
   Cloudflare DLP bunu SaaS'ta yapıyor; FFCore'da kurumun içinde ve modelden bağımsız.
   *Koru:* her yeni yol (A2A, MCP geçidi, önbellek) egress'ten geçer, istisna açılmaz.
3. **İki profil, tek kod.** `llmaas` ve `airgap` aynı kod tabanında, fark yapılandırma değeri.
   Rakiplerin airgap'i çoğunlukla "Enterprise katmanı" ya da ayrı bir kurulum.
4. **Fail-loud ve gerekçeli red.** Kalite kapıları her reddi kaydediyor, her arama 30 adayını
   tutuyor (`kb_queries`), sınav sonucu aşama aşama teşhis veriyor (`outcome_label`). Rakipler
   "neden cevap vermedi" sorusuna bu derinlikte cevap vermiyor. Satışta "açıklanabilir RAG" diye
   anlatılmalı.
5. **Sınav kapılı yayın.** Tanımın özetine bağlı, eski sınavı kabul etmeyen yayın kapısı.
   Salesforce Testing Center'ın CLI kapısına denk; kurum içi rakiplerde (Dify, Onyx, n8n) yok.
6. **Türkçe derinlik.** Türkçe NER, normalizer, TR sınav seti, TR arayüz. Bölge pazarında
   (finans, sağlık, kamu) küresel rakiplerin sığ kaldığı yer (ARCH-12: dar ve derin).
7. **Kullanıcı kontrolündeki hafıza ve kanal içi onay.** Hafıza kurum içinde ve kullanıcı
   tarafından yönetiliyor. Onay Slack, Teams ve Mattermost içinden doğrulanmış kimlikle veriliyor.
8. **Açık kontrol, "auto" yok.** Açık fallback, açık sürücü seçimi, açık örnekleme. Denetçi için
   öngörülebilirlik; yeni özelliklerde de (önbellek, yönlendirme, online değerlendirme) korunur.
9. **Altındaki platformun üstünde ince katman.** LiteLLM, Langfuse ve LangGraph'ın sunduğu
   yeniden yazılmıyor. Önerilerin çoğu bu yüzden S-M çabada: iş, var olanı açık ayara ve
   kurumsal sınırdan geçen yola bağlamak.

## 6. Açık noktalar ve doğrulanmayanlar

- Konsoldan anlık agent durdurma (kill switch) var mı? Yayından kaldırma ile koşan koşuların
  durması aynı şey mi? Doğrulanmadı.
- Audit tablosunun değiştirilemezliği (append-only, tetikleyici ya da hash) doğrulanmadı.
- 04b "rewrite" (sorgu yeniden yazma) kodda bulunamadı. Teslim edilip edilmediği doğrulanmadı.
- KB arama API'sinin ve `mcp-search`'ün API anahtarıyla dışarıya açık olup olmadığı doğrulanmadı.
- Akış aşamasında (`output.stream.delta`) hangi kuralların çalıştığı belgeler arasında tutarsız.
  `docs/guardrail.md` 08-lite metniyle başlıyor; 08 tam sonrası güncellenmemiş olabilir (DOC-19).
- Rakip iddialarının bir kısmı tek kaynaklı ya da satıcı beyanı (ham notta "unverified").
  Özellikle Gartner AMP liderleri, ServiceNow ve IBM AI Gateway'in kurum içi durumu, LiteLLM MCP
  geçidinin ayrıntısı.
- Cognipeer için güncel kaynak bulunamadı. `cognipeer-analiz.md` (23 Ekim 2026) geçerli referans.

## 7. Kaynaklar

Tam liste ve ürün başına ayrıntı: yan oturum not klasöründe `pazar-arastirma-ham.md`
(`C:\Users\caglar.sahin\AppData\Roaming\Claude\side-session-notes\local_5113c38c-fa44-42e9-a63e-ca1c86cb324c\`). Seçilmiş birincil kaynaklar:

**Analist ve mevzuat**
- Gartner AI Governance Platforms MQ özeti: https://www.onetrust.com/blog/onetrust-debuts-as-a-visionary-in-the-2026-gartner-magic-quadrant-for-ai-governance-platforms-heres-why-it-matters/
- Gartner AI Agent Management Platforms: https://www.gartner.com/doc/8557473 ; https://cxtoday.com/gartner-unveils-inaugural-magic-quadrant-for-ai-agent-management
- EU AI Act Digital Omnibus: https://www.europarl.europa.eu/legislative-train/package-digital-package/file-digital-omnibus-on-ai ; https://digital-strategy.ec.europa.eu/en/news/eu-agrees-simplify-ai-rules-boost-innovation-and-ban-nudification-apps-protect-citizens
- ISO/IEC 42001: https://www.bsigroup.com/en-GB/insights-and-media/media-centre/press-releases/2026/november/bsi-awards-its-50th-iso-iec-42001-certificate/
- NIST AI RMF: https://www.nist.gov/itl/ai-risk-management-framework
- MCP Agentic AI Foundation: https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation
- A2A: https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year

**Agent Platform**
- Microsoft Foundry A2A: https://techcommunity.microsoft.com/blog/azure-ai-foundry-blog/a2a-endpoints-and-a2a-tool-in-microsoft-foundry-agents/4557115
- Google Gemini Enterprise Agent Platform: https://cloud.google.com/blog/products/ai-machine-learning/introducing-gemini-enterprise-agent-platform
- IBM watsonx Orchestrate: https://developer.ibm.com/articles/watsonx-orchestrate-agentic-control-plane/
- Salesforce Agentforce Testing Center: https://www.salesforce.com/blog/agentforce-testing-center/
- Dify Enterprise ve çevrimdışı kurulum: https://dify.ai/dify-enterprise ; https://enterprise-docs.dify.ai/en/3.2.x/deploy/advanced-configuration/offline-deployment.md
- LangSmith Deployment (kurum içi): https://docs.langchain.com/langsmith/self-hosted
- n8n Enterprise: https://n8n.io/enterprise

**Governance**
- IBM watsonx.governance: https://www.ibm.com/products/watsonx-governance
- ServiceNow AI Control Tower: https://thenewstack.io/servicenow-launches-a-control-tower-for-agents/
- Credo AI Agent Registry: https://www.credo.ai/ai-agent-registry
- Holistic AI: https://www.holisticai.com/ai-governance-platform
- Microsoft Purview (agent'lar için): https://learn.microsoft.com/en-us/purview/ai-agent-365
- NVIDIA NeMo Guardrails: https://docs.nvidia.com/nemo/guardrails/
- Palo Alto Prisma AIRS: https://www.paloaltonetworks.com/prisma/prisma-ai-runtime-security
- Check Point / Lakera: https://www.checkpoint.com/press-releases/check-point-acquires-lakera-to-deliver-end-to-end-ai-security-for-enterprises/

**Enterprise RAG**
- Glean dağıtım ve bağlayıcılar: https://docs.glean.com/get-started/prepare/about-deployment ; https://www.glean.com/platform/connectors
- Elastic airgap vektör arama: https://www.elastic.co/blog/advanced-vector-search-in-air-gapped-environments
- Cohere North / özel kurulum: https://cohere.com/private-deployments
- Onyx bağlayıcı ve yetki eşitleme: https://docs.onyx.app/admins/connectors/overview.md ; https://docs.onyx.app/enterprise_edition/permissioning
- Vectara değerlendirme (HHEM): https://www.vectara.com/business/platform/vectara-for-evaluation
- Coveo Passage Retrieval API: https://coveo.com/blog/passage-retrieval-api
- Atlassian Rovo MCP: https://developer.atlassian.com/cloud/rovo-mcp/

**Gateway**
- LiteLLM Enterprise: https://docs.litellm.ai/docs/enterprise
- Kong AI Gateway ve Agent Gateway: https://developer.konghq.com/ai-gateway/ ; https://konghq.com/blog/product-releases/kong-agent-gateway
- Portkey açık kaynak: https://www.globenewswire.com/news-release/2026/03/24/3261574/0/en/Portkey-s-Gateway-is-Now-Fully-Open-Source-Processing-over-1-Trillion-Tokens-Every-Day.html
- TrueFoundry AI Gateway: https://www.truefoundry.com/ai-gateway
- Azure APIM AI gateway: https://learn.microsoft.com/en-us/azure/api-management/ai-gateway-overview
- Cloudflare AI Gateway: https://developers.cloudflare.com/ai-gateway/features/

**LLMOps**
- Langfuse: https://langfuse.com/docs ; https://clickhouse.com/blog/clickhouse-acquires-langfuse-open-source-llm-observability
- LangSmith değerlendirme: https://www.langchain.com/langsmith/evaluation
- Arize Phoenix / AX: https://arize.com/resources/arize-ax-or-phoenix/
- Braintrust kurum içi: https://braintrust.dev/docs/admin/self-hosting
- Datadog LLM Observability: https://datadoghq.com/product/llm-observability
- Comet Opik: https://github.com/comet-ml/opik
