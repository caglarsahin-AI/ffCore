# FFEngine ürün tanıtım destesi

- İçerik: `slides.yaml` (17 slayt). Düzenleme burada yapılır; `index.html` üretilmiş çıktıdır, elle düzenlenmez.
- Görünüm: `style.css` (düz tasarım; ffcore-sunum ile aynı temel, bu destede yazılar bir boy büyük).
- Üretim: `py -3.12 deckkit/build.py ffengine-sunum`
- Sunum: `index.html` çift tıkla açılır (ok tuşları, N notlar, P yazdır, `#12` ile slayta git).

## Kaynak ve taşıma (3 Aralık 2026)

Kaynak: masaüstündeki elle yazılmış `FFEngine_Urun_Tanitim_Sunum.html` (v6.7, 18 slayt). O dosya değiştirilmedi.
Slayt akışı korundu; "Teşekkürler" slaytı son slaytla birleşti.

Değişenler:
- **Marka:** "Fast Flow Engine" başlığı ve fastflow logoları kalktı; FF rozeti + Poppins "Engine" lockup'ı geldi. Bitişik "FastFlow" yok;
  ayrı "Fast Flow" yalnız kapanış kutusunda. İletişim `fastflowsuite.com` ve `contact@fastflowsuite.com` (kaynakta ffengine.com idi).
- **Görseller:** gerçek ekran görüntüleri + yedi vektör çizim (`img/cizim-*.svg`, üreten betik `tools/cizimler.py`). Kaynak destedeki yapay zeka üretimi
  illüstrasyonlar önce çıkarıldı, kullanıcı kararıyla geri kondu, sonra yan yana karşılaştırmada kullanıcı yedisinde de yeni çizimi seçti (3 Aralık 2026).
  Eski illüstrasyonlar `img/il-*.jpg` olarak klasörde duruyor (kullanılmıyor; geri dönmek için slides.yaml'da dosya adını değiştirmek yeter).
  Kaynaktan aynen kalanlar: Airflow sürüm listesi, Python logosu, Airflow slaytının arka planı. Soyağacı ekranı alınmadı (görüntüde "unknown / OM not reachable" yazıyor).
- **Dil:** İngilizce jargon sadeleşti (vendor lock-in → tedarikçi bağımlılığı, time-to-market → geliştirme süresi vb.).
- **Yumuşatılan iddialar** (rakam ve mutlak ifade yok kuralı): "%100 uyumlu", "hatasız tamamlar", "sıfır kesinti", "OOM hatasına son",
  "saatler dakikalara iner", "saniyeler içinde", "sınırsız ölçeklenebilirlik", "50+ DAG" çıkarıldı ya da "risk azalır / süre kısalır" biçimine çevrildi.
  "Stratejik kaldıraç" alıntısı alınmadı. Taşınma slaytına "otomatik ve eksiksiz dönüşüm vaadi yok" notu eklendi.

Doğrulanmadı / kontrol edilecek:
- Rakip sütunlarındaki ifadeler kaynak destedendir; müşterinin kullandığı sürüm için geçerliliği teyit edilmedi.
- ODI Studio ve PowerCenter ekran görüntüleri üçüncü taraf ürün görüntüsüdür; müşteri sunumunda kullanım izni kontrol edilmeli.
- AWS Lambda ve bağımsız CLI paketleri kaynak destede anlatılan seçeneklerdir; ürün tarafında teyit edilmedi.
