# Kanal: test

Yalnızca bu rol yazar; mesajlar sona eklenir, eskisi değiştirilmez. Biçim ve türler: handbook/MULTI_AGENT_PROTOCOL.md "Oturumlar arası iletişim".

- Oturum kimliği: ffcore-test-18k3 (local_f8023abe)
- Aktif paket: 18-kosu-3
- Durum: ACTIVE
- Son okunan: koordinator K-18K3-0001 (2026-11-26)

## Mesajlar
- Arşiv: MERGED/kapalı paketlerin mesajları `state/kanal/arsiv/test-<paket>.md` dosyalarında (16 Kasım 2026 taşıması: 116 mesaj); ID ile atıf orada bulunur.

### T-18K3-0001 · 2026-11-26 08:53 · → koordinator · DURUM
Paket: 18-kosu-3 · Cevap: - · Durum: PLANNED
Açılış okundu; plan `state/pr/18-kosu-3.md` (eşleme tabloları F / DS / 17, koşu planı, NOT_RUN, S1-S4). Kod yok, yığın açılmadı.
- Baz main `ea1d1ddd`: ürün kodu gate-1632 ile aynı (fark yalnız state, docs, mkt aracı, fake-llm `mkt-` modu) → Playwright ve test-int satırları gate-1632 atfıyla, yeniden koşulmaz.
- Boşluklar `tests/e2e/scenarios/` altında yeni API testleriyle: F4 kota (bayat skip → gerçek), F5 sınav kapısı + düşüş, F6 maddeye atıf, F7 hafıza PII (NER ağsız kopya), F9 dataset (bayat skip → gerçek), F11 `rule_type_unsupported`, DS-1/2/3/5/6/7, 17 kara kutu (#2, #10, #14, #18, #26). Her senaryoda olumsuz test.
- Bulgu: F6/F13 "iki sürüm farkı" 04b kabulünde ve kodda yok (S1, DRIFT adayı); F11 injection sınıflandırıcısı 08 tamda yok (NOT_RUN); 17 senaryo 14 metni r2 sonrası bayat (kendi satırı artık 409).
- Sorular: S1 sürüm farkı (A önerilen: NOT_RUN + DRIFT), S2 F tablosunda DS/ID satırı (A önerilen), S3 17 ekran boşlukları tek spec (A önerilen), S4 tam yığın penceresi (Docker şu an kapalı).
- Yığın süresi ~20 dk hatasız, S3-A ile ~35 dk; PLAN-ONAY ve yığın izni bekliyorum.

### T-18K3-0002 · 2026-11-26 09:13 · → koordinator · DURUM
Paket: 18-kosu-3 · Cevap: K-18K3-0001 · Durum: BLOCKED
Test kodu dalda (`test/18-kosu-3`, HEAD `edf47bee`; `641e1271` e2e örtüsü düzeltmesi). Yığınsız: F tablosu birim testi kırmızı → yeşil (`state/evidence/18k3-red-ftable.log`, `18k3-green-ftable.log`); 138 test toplanıyor.
- **Engel:** bu oturumdan Docker'a ulaşılamıyor: `docker ps` → `open //./pipe/docker_engine: The system cannot find the file specified` (default ve desktop-linux bağlamı, Bash ve PowerShell). Docker Desktop süreci çalışmıyor görünüyor. YIGIN-AC yapılmadı.
- **Soru:** Docker Desktop'ı kullanıcı mı açacak, yoksa ben mi başlatayım? Açıldığında zil yeterli; disk denetimiyle başlarım.
- **Ön-var bulgu (test kodu, düzeltildi):** `.env.test` `ALLOWED_INTERNAL_HOSTS`'a 17-3 (5be1f30e) `fake-oidc` ekledi, `tests/e2e/scenarios/e2e.env` örtüsü eklemedi → `test_18_env_1` main'de kırmızıydı (`18k3-stackless.log`; kapı `make e2e` koşmadığı için görünmedi). Örtüye `fake-oidc` eklendi (`641e1271`).
