# 16-6 · Uzun silver/gold koşusu sınırda kesilmez

**Kaynak:** 0.2.4 incelemesi (14 Aralık 2026) ve koordinatör doğrulaması. **Kayıt:** BUG-288. **Sınıf:** [B] (additive; göç ve yeni ortam değişkeni yok). **Taban:** `feat/024-birlesik`.

## Durum (kodda doğrulandı)

`knowledge/worker.py` `WorkerSettings.job_timeout = 3600`, `max_jobs = 1`. Veri kaynağının silver/gold koşusu (`source_layer_job`) ve `reindex_job` tek iş olarak koşar. CPU'da binlerce kayıt (dönüşüm, NER, embedding) 1 saati aşar: iş iptal edilir, koşu `running` kalır, kaynak `run_abandoned`'a kadar 13 saat yeni koşu alamaz. Öğe düzeyindeki ilerleme (`silver_hash`) kalır. Süreyi tek başına uzatmak çözüm değil: `max_jobs = 1` olduğundan bütün yüklemeler saatlerce bekler.

## Davranış

1. Koşu dilimlere bölünür: iş, sınırın güvenle altında bir süre dolunca öğeler arasında durur ve **aynı koşuyu** kaldığı yerden sürdürmek üzere kendini kuyruğun sonuna koyar. Bekleyen yüklemeler araya girer. Sayaçlar ve hatalar birikir, koşu tek satır kalır, yalnız son dilimde biter. `full` koşuda hiçbir öğe atlanmaz ya da iki kez işlenmez.
2. `reindex_job` (silver, gold, ön ayar) aynı biçimde.
3. Yine de iptal ya da zaman aşımı olursa koşu kodlu biter (`run_timeout` ya da var olan uygun kod), `running` kalmaz; sonraki koşu kalanı işler. Kullanıcının iptali dilimler arasında da geçerli.
4. İşçi dilimler arasında ölürse bugünkü kural (`run_abandoned`) geçerli; 13 saatlik eşik, süren dilimli bir koşuyu ölü saymamalı.
5. Konsol ve belge: süren koşu ilerlemesini bugünkü alanlarla gösterir; `docs` sınırı ve davranışı yazar.

## Kabul

Küçük süre bütçesiyle test: 3+ dilim, sayaç toplamı, araya giren yükleme işi, dilim arası iptal, dilimde hata, zaman aşımı, 13 saatten uzun süren ama ilerleyen koşu. Birim + integration.
