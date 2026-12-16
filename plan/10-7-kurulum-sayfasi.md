# 10-7 · Kurulum sayfası ve kullanılan vektör deposu (0.2.6)

**Kaynak:** kullanıcı, 16 Aralık 2026 (FOLLOWUP-321): Qdrant konsolda görünmüyor; "provider kararında pgvektor kurlursa onunda listede gösterilmesi gerekir", "kurulum geneli sayfası olmalı", kapsam kararı "Yalnız göstersin"; başlatma onayı 17 Aralık "Evet, başlat" (K-106-0035, K-106-0050). **Sınıf:** [B/C], additive API alanları, göç yok. **Taban ve dal:** `main` → `feat/10-7-kurulum-sayfasi`.

## Durum (kodda doğrulandı)

- Depoyu yalnız `VECTOR_BACKEND` seçer (`knowledge/jobs.py` `get_vector_store`), kurulum genelinde. Provider kaydı vektörlerin yerini değiştirmez.
- `api/projects.py` proje readiness'inde `vector_provider`, projeye atanmış `vector` alanlı provider arıyor; depo çalışırken de olumsuz çıkar.
- "System status" ekranı `/readyz` sonucunu gösteriyor; içinde `vector_store` satırı var, sürümler yok.

## Kararlar

1. "System status" ekranı "Installation" sayfasına genişler (EN "Installation", TR "Kurulum"); adres `/system-status` çalışmayı sürdürür. Readiness bölümü aynen kalır.
2. Yeni bölümler, hepsi salt okunur: vektör deposu (Qdrant ya da pgvector, durumu, "bütün projeler için geçerli, kurulum ayarı"); sürümler (FFCore, Postgres, vektör deposu, Redis, LiteLLM, Langfuse): çalışan ve FFCore'un test edildiği sürüm yan yana; modeller (gömme, sıralama, NER, sohbet modeli kaydına bağ). Depo değiştirme: var olan `docs/bilgi-tabani.md` "Moving vectors between drivers" adımlarına kısa yönlendirme. Seçim, düğme ya da sürüm değiştirme yok.
3. Okunamayan sürüm "bilinmiyor" yazar ve nedeni görünür; tahmin edilmez. Test edilen sürümle fark uyarıdır, readiness'i düşürmez. Sayfa açılışı servis yavaşsa takılmaz (kısa süre sınırı).
4. Test edilen sürümler tek yerde durur ve compose'taki sürümlerle eşitliğini bir test denetler.
5. Adres, bağlantı dizesi, anahtar ya da parola gösterilmez ve API'den dönmez. Sürüm bilgisi saldırgana da yarar: yalnız giriş yapmış ve uygun roldeki kullanıcı görür; `/readyz` (girişsiz) yeni alan almaz. Rol seçimi var olan yönetim ekranlarının kuralına uyar.
6. Providers ekranı: kullanılan depo en üstte salt okunur satır. `qdrant` ve `pgvector` "Add provider" seçeneklerinde sunulmaz. API değerleri kalır (C sözleşmeleri additive); var olan vektör kayıtları listede kalır, "etkisi yok" notu alır ve silinebilir.
7. Proje readiness'inde `vector_provider` anahtarı kalır, anlamı "kurulumun vektör deposu cevap veriyor" olur.

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Qdrant ve pgvector kurulumunda doğru depo ve durum; depo kapalıyken olumsuz | integration |
| 2 | Sürümler; okunamayan servis; fark uyarısı | birim + integration |
| 3 | Test edilen sürümler compose ile eşit | birim |
| 4 | Yetkisiz kullanıcı göremez; yanıtta adres ve sır yok | integration |
| 5 | Provider kaydı olmadan proje readiness'i olumlu, depo kapalıyken olumsuz | integration |
| 6 | Providers: salt okunur satır, sunulmayan seçenekler, eski kayıt | vitest + e2e |
| 7 | EN/TR metin, iki tema, erişilebilirlik; API belgesi, `docs/degisiklikler.md` | vitest + e2e |

## Felsefe

ARCH-06: konsol gerçekte kullanılanı gösterir. ARCH-07: "Qdrant tanımlı mı" sorusunu kapatır. ARCH-10: depo açık kurulum ayarıdır; konsol değiştirmez.
