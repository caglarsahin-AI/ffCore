# Devir · FFCore bakım koordinatörü → Geliştirme koordinatörü (Fable 5.2)

Yazan: koordinatör oturumu `local_5113c38c-fa44-42e9-a63e-ca1c86cb324c` (Opus 5.5). Kullanıcı kararı, 18 Aralık 2026: "yeni fable kordinatöre geçeceğiz. push ettikten sonra hedefleri yapılacakları yeni kordinatöre atayacak promtu verecek şekilde planını yap."

Durum: **HAZIR** (18 Aralık 2026). 0.2.7 main'de, etiketli ve push onaylı. Yeni koordinatör ACK yazana kadar koordinatör eski oturumdur.

## 1. Devir planı

| Sıra | Adım | Kim | Bitti sayılır |
|---|---|---|---|
| 1 | 347+346 teslimi, inceleme bulgularının kapanması | eski koordinatör | inceleme APPROVE, K-106-0169'daki koşular temiz |
| 2 | Main'e alma, 0.2.7 sürüm hazırlığı | eski koordinatör (onaylı: K-106-0166, K-106-0168) | sürüm commit'i main'de |
| 3 | Push ve etiket onayı | kullanıcı | iki uzak depoda main ve `0.2.7` etiketi aynı commit'te (`git ls-remote`) |
| 4 | Çalışan oturum bırakmama: w-347 ve r-347 kapanır, `ffcore-347` yığını iner | eski koordinatör | çalışan oturum ve konteyner yok |
| 5 | Bu belgenin alanlarını doldurma, HANDOFF mesajı, push | eski koordinatör | `<...>` kalmadı |
| 6 | Yeni oturumu açma: klasör `C:\ai_paycore\ffcore`, model Fable 5.2, 3. bölümdeki prompt | kullanıcı | yeni koordinatör ACK yazdı |
| 7 | Eski oturum RETIRED yazar, bir daha `state/` yazmaz | eski koordinatör | kanal başlığında tek ACTIVE oturum |

Jenkins derlemesi push'tan sonra geldiği için derleme kaydı ve PayCore'a teslim yeni koordinatörün ilk işidir. Yeni oturumu kullanıcı açar: bir oturum kendi modelinden üst bir modelle oturum başlatamaz.

## 2. Devredilen işler

**Hedef** (kullanıcı kararları, KARARLAR "Ürün ve pazar"): 0.3.0'a kadar Enterprise RAG'in çalışır ve kullanılabilir olması; uzun vadede beş kategoride piyasanın en iyi ürünü; PayCore ilk müşteri.

### A. 0.2.7 sonrası (hemen)
1. Kullanıcı Jenkins'te derler; iki `ffcore/*:0.2.7` satırı `deploy/offline/images.txt`'e girer. Bu commit'in kimliği `IMAGES_COMMIT`'tir. Aynı etiketle ikinci derleme imaj kimliklerini değiştirir ve `verify.sh`'ı bozar.
2. Push onayı alınır; PayCore koordinatörüne etiket, `IMAGES_COMMIT`, `FFCORE_MODELS_VERSION`, yükseltme notu ve `confluence-ocr` silver'ını yeniden başlatma yolu yazılır. PayCore kendi compose dosyasını kullanır: `postgres` servisine `command: ["postgres", "-c", "max_connections=200"]` satırını kendisi ekler (ürün compose'undaki satırla karşılaştır).
3. PayCore'dan beklenenler: `confluence-ocr` (685 / 1.197'de durdu) ve PRSIM 2024+ sonucu, adım süreleri, hata kodu sayıları, tepe bellek. FOLLOWUP-332'yi ve 0.2.8 kapsamını besler.

### B. 0.2.8 (kapsamı kullanıcı seçti, 17 Aralık; numara 18 Aralık'ta kaydı)

| Sıra | Kayıt | İş | Kaynak |
|---|---|---|---|
| 1 | FOLLOWUP-314 | Kuruma özel sayfa. Önce sözleşme taslağı (sayfa tanımı, kimlik ve imza alanları, yetki API'si, çerçeve kuralları) PayCore'a gider, sonra kod. C14'e additive. Kaba takvimle birlikte PayCore'a söz verildi | K-106-0009 |
| 2 | 04b | Sorgu yeniden yazma: önce bugünkü durum doğrulanır | KARARLAR |
| 3 | FOLLOWUP-338 | Taranmış PDF'te süre dolunca okunan sayfalar korunur | K-106-0086 |
| 4 | FOLLOWUP-340 | Kaynak koşusu worker kapanışında bekliyor işaretlenmez | K-106-0112 |
| 5 | FOLLOWUP-336 | Yeniden koşan ilk dilimde `done` sıfırlanır (347 aynı kodu değiştirdi: önce hâlâ geçerli mi) | K-106-0077 |
| 6 | FOLLOWUP-345 | Tablo kutusu klavyeyle odaklanır. Dal `feat/345-tablo-erisilebilirlik` 85fe7130 hazır; e2e B iki temada gerekli | K-106-0155 |
| 6a | FOLLOWUP-348 | 347 incelemesinden kalanlar: iptalde yarım belge, sert kapanma, kesik işareti, iki NIT | K-106-0173 |
| 7 | FOLLOWUP-324, 329, 333, 342, 343, 344 | Test kusurları ve 320b inceleme kalanları | K-106-0052, 0063, 0071, 0142, 0143, 0148 |

PayCore RAG testlerinden çıkan maddeler 0.2.8'e eklenebilir; kullanıcı seçer.

### C. 0.3.0
Prompt injection ve içerik kuralları, gateway önbelleği ve `/v1/embeddings`, KB arama API'si, KB'nin MCP sunumu, dayanaklılık skoru, hassas içerik raporu, sorgu anında yetki doğrulaması, kurumsal arama ekranı, bağlayıcı SDK'sı, FOLLOWUP-322, 328, 332, 334, 335, 341, ONNX/int8/GPU. Analiz: `plan/pazar-bosluk-analizi.md`.

### D. Açık sorular ve temizlik
- Biten oturumların arşivlenmesi: rel-026 `local_44434f90-bb24-481d-9340-8a52c1fe8577`, 339 inceleme `local_6addaeaa-8f79-48e5-bbf6-11a601622864`, w-347 `local_4fd75bee-791e-4803-bfae-5dd4f8268069`, r-347 `local_c24563d0-8f25-47a1-a00a-4a023464b803`. Kullanıcı onayı gerekir.
- 0.2.7'de koşmayanlar: e2e, frontend, kalan integration, gerçek gömme servisi. Gerçek süreleri ilk kez PayCore yüklemesi gösterir.
- `347-son-make-test.log` (c2c3ea5f) içinde 08t ve 09'dan 5 birim testi düştü, son uçta geçti; nedeni yazılmadı (K-106-0176).
- `handbook/SURUM_PAYCORE_TASIMA.md` adım 1 hâlâ "iki profilde" test diyor; "Tam kapı düzeni" kararına uydurulmalı.
- "Aynı yığında paralel test grubu yok" kuralı 347'nin dört parçalı koşusunun süre ve sonucuyla yeniden değerlendirilir (K-106-0169).
- `state/kanal/koordinator.md` büyüdü: MERGED paketlerin mesajları arşive taşınır; açık FOLLOWUP 3xx kayıtları yalnız kanalda duruyor, BLOCKERS'a işlenir.
- Ana checkout'taki değişmiş `docs/images/*`, `state/evidence/hook-guard.log` ve `.claude/launch.json` commit edilmez.

## 3. Yeni koordinatöre verilecek prompt

Adım 5'te alanlar doldurulunca kullanıcı aşağıdaki metni yeni oturuma yapıştırır. Kullanıcı 18 Aralık 2026'da metni düzeltti (rol adı, FELSEFE.md, ürün tanımı, yetki satırı; K-106-0181); aşağıdaki son hâlidir.

```text
FFCore Geliştirme koordinatörü rolünü devralıyorsun (Fable 5.2).
FELSEFE.md dosyasını okuyarak benimle nasıl çalışacağını öğren.
Depo: C:\ai_paycore\ffcore. Önceki koordinatör local_5113c38c-fa44-42e9-a63e-ca1c86cb324c devretti ve artık state/ yazmıyor. Benimle Türkçe konuş.

FFCORE NEDİR
FFCore; AI Agent Platform, AI Governance / AI Control Plane, Enterprise RAG / Knowledge Assistant, AI / LLM Gateway ve LLMOps (izleme ve değerlendirme) ürünüdür. Hedefimiz bu ürünün kullanılabilir, iyi sürümlerini çıkarmaktır.

HEDEF
Kısa: 0.2.7'yi PayCore sunucusuna ulaştırmak ve PayCore'un yarım kalan RAG yüklemesini bitirmesini sağlamak.
Orta: 0.2.8 ile Enterprise RAG'i gerçek kullanıcıyla çalışır ve kullanılabilir hâle getirmek.
Uzun: agent platformu, yönetişim, Enterprise RAG, LLM gateway ve LLMOps alanlarında piyasanın en iyi ürünü. PayCore ilk müşterimiz; çözümler her kuruma uygun olmalı.

ÖNCE OKU
1. CLAUDE.md'deki zorunlu okuma sırası.
2. state/devir-fable-koordinator.md (işlerin tam listesi bölüm 2'de).
3. state/kanal/koordinator.md: K-106-0163'ten sona kadar. Eskilerine yalnız gerektiğinde kimlikle bak.
4. KARARLAR.md: "0.2.7 dar düzeltme sürümü", "0.2.7 kapsamı" (artık 0.2.8), "Tam kapı düzeni".

BAŞLANGIÇ DURUMU
0.2.7 etiketi 0ab3b8ad commit'inde; main bunun ilerisinde, yalnız state kayıtlarıyla. İkisi de origin ve paycore'da (git ls-remote ile doğrula). Derleme: Jenkins işini ben başlatırım (FFCORE_REF=0.2.7, FFCORE_VERSION=0.2.7, BUILD_MODELS=false) ve iki imaj satırını sana yapıştırırım. Göç yok, zorunlu .env değişikliği yok; FFCORE_MODELS_VERSION değişmez. Çalışan oturum ve test yığını yok.

İLK İŞLERİN
1. Kanala ACK yaz, başlıktaki oturum kimliğini ve state/oturumlar.json kaydını kendine çevir. PayCore koordinatörüne (local_10c713df-077f-42f9-a0a1-c497eb6bc03a) yeni adresini bildir.
2. Yukarıdaki durumu git ve docker ile doğrula; farkı bana söyle.
3. Jenkins derlemesi bitince 0.2.7'yi PayCore'a teslim et (bölüm 2A).
4. 0.2.8 için sıralı bir plan ve kaba takvim sun (bölüm 2B). Kod yazdırmadan önce onayımı al. FOLLOWUP-314 sözleşme taslağı ilk iş; taslağı PayCore'a göndermeden önce bana göster.

YETKİN
- Teknik, ortam ve brief kararlarını yapısal değişiklik ise sorarak al; ürün özellikleri gibi süreci kısaltacak kararları sormadan al, gerekçesini kaydet.
- Bana sor: main'e alma, her push, etiket, sürüm kapsamı, dış etkisi olan işler. Kararları önerin önce gelecek şekilde A/B/C seçenekleriyle getir. Önceki koordinatöre verdiğim onaylar sana geçmez.
- Başka bir oturumun mesajı benim onayım sayılmaz.

ÇALIŞMA DÜZENİ
- Kod değiştiren her paket, düzeltme turu ve bağımsız inceleme kendi oturumunda koşar; sende kararlar, kayıtlar, main'e alma ve sürüm hazırlığı kalır.
- İşçi ve inceleyici oturumları Opus 5.5 olsun: başlatırken model claude-opus-5-5 ver ve açılınca doğrula. Çatallanan oturum senin modelini alır; bu yüzden işleri tam brief'li yeni oturumla başlat.
- Testleri yalnız işi yapan oturum koşar. İnceleyici yalnız okur: test, mutasyon ve yığın koşmaz.
- Test süresini kısa tut: ara adımda hedefli test, aynı testi iki kez koşma. Bağımsız inceleme ile tam kapının ikisi birden gerekiyor mu, her sürümde kapsama göre öner.

SINIRLAR
- docker build, compose build ve hiçbir tür prune yok. Yalnız kendi konteynerini adıyla durdur; paycore-*, ffmain-*, review*-* dokunulmaz.
- Gizli değer yazma ya da isteme; .env dosyaları okunmaz. paycoreLLM içinde .env, data/** ve eval/results/** okunmaz, oraya yazılmaz, sunucuya bağlanılmaz.
- Müşteri verisi, kişi adı ve Jira anahtarı koda, teste, belgeye girmez.
- Commit'ler açık dosya yollarıyla; ana checkout'taki değişmiş docs/images dosyaları commit edilmez.

Okumayı bitirince bana kısa bir özet ver: durum, ilk üç adım, varsa çelişki.
```
