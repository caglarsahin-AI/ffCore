# Arşiv: koordinator · 164

Salt okunur; mesajlar ve ID'ler değişmeden taşındı (MULTI_AGENT_PROTOCOL 'Bağlam bütçesi ve arşiv'). Taşıma: 2026-12-18, koordinatör.

### K-164-0001 · 2026-12-14 · → tumu · CLAIM
Paket: 16-4 (FOLLOWUP-277) · Brief `plan/16-4-atlassian-parola.md`. Kullanıcı kararıyla iki alt ajan, ayrık dokunma alanı: 16-4a backend + belge, 16-4b konsol. Birleştirme dalı `feat/16-4-atlassian-basic`; main'e birleştirme kullanıcının sözüyle.

### K-164-0002 · 2026-12-14 · → tumu · YIGIN-AC
Paket: 16-4 · Yigin: ffcore-164 (yalnız postgres + redis, `--no-build --pull never`, port yayını yok)
`feat/16-4-atlassian-basic` (16-4a + 16-4b) için 16 ailesi test-int, iki profil. Log `state/evidence/16-4-int-{llmaas,airgap}.log`.

### K-164-0003 · 2026-12-14 · → tumu · NOT
16-4 bağımsız incelemesi (alt ajan, 0dd592c4): 1 MAJOR, 2 MINOR. Koordinatör kararı: MAJOR-1 (adres başka kökene taşınınca saklı kimlik bilgisi gitmez, `422 secret_required`), 401 durmasının yalnız parola yöntemine uygulanması, bozuk port ve belge düzeltmeleri bu pakette (r1).
- **FOLLOWUP-278:** değişen bir ekin indirmesi düşerse önceki metni dizinden çıkıyor (`engine.py` ek yolu); önceki ek, yenisi inene kadar dizinde kalmalı. 16-4 öncesinden.
- **FOLLOWUP-279:** bütün öğeleri 401 alan tam koşu `completed` yazılıyor ve `last_full` sayılıyor; silmeler ve daralan izinler `FULL_SYNC_EVERY_DAYS` kadar gecikebilir. 16-4 öncesinden.

### K-164-0004 · 2026-12-14 · → tumu · NOT
16-4 (0dd592c4) test-int 16 ailesi: llmaas 90, airgap 90 geçti (`16-4-int-*.log`). r1 düzeltmeleri sonrası yeniden koşulacak. Yığın ffcore-164 açık.

