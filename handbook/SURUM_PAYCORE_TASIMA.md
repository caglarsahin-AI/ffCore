# Yeni FFCore sürümünü PayCore sunucusuna taşımak

Bir FFCore sürümünün etiketlenmesinden PayCore sunucusunda çalışmasına kadar her seferinde aynı
sıra. Aşağıda `X` yeni sürüm (ör. `0.2.4`), `E` sunucudaki eski sürüm (ör. `0.2.3`).

| Bölüm | Kim yapar | Sizin işiniz |
|---|---|---|
| A. Sürümü hazırlamak | FFCore koordinatörü | iki onay: main'e alma, push |
| B. İmajları derlemek | siz (Jenkins) | işi koşturup iki satırı iletmek |
| C. İmaj id'lerini kaydetmek | FFCore koordinatörü | bir onay: push |
| D. Sunucuyu yükseltmek | siz (sunucu) | komutlar |
| E. Yükseltmeden sonra | siz (konsol) | sürüm notundaki tek seferlik işler |

Her adımın sonunda "Beklenen" satırı var. O görülmeden sonraki adıma geçilmez.

## A. Sürümü hazırlamak (FFCore koordinatörü)

1. **Testler.** Paketler ayrı bir dalda birleşir; iki profilde birim+sözleşme ve entegrasyon,
   konsol testleri ve ekran testleri koşar.
   Beklenen: düşen test yok, sonuçlar `state/evidence/` altında.
2. **Main'e alma.** Koordinatör sorar, siz onaylarsınız.
3. **Sürüm kaydı.** Koordinatör yazar:
   - `docs/degisiklikler.md`: "release · Version X" girdisi. "Upgrading from E" satırı yükseltmede
     yapılacakları söyler: Alembic revizyonu var mı, yeni `.env` anahtarı var mı, tek seferlik işler.
   - `.env.example`: `FFCORE_VERSION=X`.
   - `deploy/offline/images.txt`: iki FFCore satırı yer tutucuya döner:
     `ffcore/backend:<FFCORE_VERSION> local-build PENDING linux/amd64` (frontend aynı).
4. **Etiket ve push.** Koordinatör `X` etiketini açar, sizden push onayı ister. Main ve etiket hem
   Bitbucket'a (`git.paycore.com/scm/dwh/ffcore.git`) hem GitHub'a gider.
   Beklenen: koordinatör iki taraftaki commit ve etiket kimliğini bildirir.

## B. İmajları derlemek (siz, Jenkins)

5. **Jenkins işi** `DWH.PaycoreLLM.FFCoreBuilder.Test`, parametreler:

   | Parametre | Değer | Not |
   |---|---|---|
   | `FFCORE_REF` | `X` | git etiketi |
   | `FFCORE_VERSION` | `X` | imaj etiketi, noktalarıyla (`024` değil `0.2.4`) |
   | `BUILD_MODELS` | model listesi değiştiyse `true`, yoksa `false` | değişip değişmediğini koordinatör söyler. Kurulum, model paketini `FFCORE_MODELS_VERSION` ile seçer (D-12); liste aynıysa sunucuda doğrulanmış eski paket kullanılır |
   | `BUILD_BGE` | `false` | bge-m3 ve reranker sunucudaki kopyadan gelir (`BGE_SOURCE=server`) |
   | `MIRROR_THIRD_PARTY` | `false` | Nexus üçüncü taraf imajları kendisi çekiyor |
   | `BASE_REGISTRY_PREFIX` | boş | |

   Beklenen: iş yeşil. Log'da `== images.txt lines (commit in FFCore) ==` altında iki satır:
   `ffcore/backend:X local-build sha256:… linux/amd64` ve `ffcore/frontend:X …`.
6. **Satırları iletin.** O iki satırı olduğu gibi FFCore koordinatörüne (ya da PayCore
   koordinatörüne) yapıştırın.

**Dikkat:** İş her koşuda iki imajı yeniden derler ve Nexus'taki `X` etiketini yeni imaja taşır;
id'ler değişir. İşi ikinci kez koşturursanız yalnız **son** koşunun satırları geçerlidir. Satırlar
kaydedildikten sonra işi yeniden koşturmayın; koşturduysanız yeni satırları yeniden iletin.

## C. İmaj id'lerini kaydetmek (FFCore koordinatörü)

7. Koordinatör iki satırı `deploy/offline/images.txt`'e yazar, main'e commit eder, sizden push
   onayı ister ve iki uzak depoya gönderir.
   Beklenen: koordinatör bir commit kimliği verir. Bu kimlik **IMAGES_COMMIT**'tir. Sunucu imaj
   id'lerini ve `verify.sh`'ı bu commit'ten okur. Etiket `X`'te dosya hâlâ `PENDING`'dir, o yüzden
   etiket değil bu commit kullanılır.

## D. Sunucuyu yükseltmek (siz, sunucuda)

Komutlar `/opt/llm/paycorellm` içinde, `svc_dwh` kullanıcısıyla. Kısaltma (runbook
`m3-sunucu.md` "Kısaltmalar"):

```bash
cd /opt/llm/paycorellm
C="docker compose -f compose.yml -f compose.ffcore.yml -f compose.server.yml --profile server --profile ffcore"
```

Sunucuda ek bir compose dosyası kullanılıyorsa (ör. Atlassian adlarını iç adrese bağlayan
`compose.ffcore-hosts.yml`), o dosya her `$C` çağrısına `-f` ile eklenir; eksik kalırsa yeniden
kalkan servisler Jira ve Confluence'a ulaşamaz (`egress_timeout`). TLS vekili açıksa `$C` yerine `CT="$C -f compose.tls.yml --profile ffcore-tls"` kullanılır ve
kurulum komutuna `FFCORE_TLS=1` eklenir.

8. **Koşan iş kalmasın.** Konsolda her veri kaynağının ve bilgi tabanının koşu listesinde
   `running` ya da `queued` olmasın. Dakikalık ya da saatlik takvimi olan kaynakların takvimini
   yükseltme bitene kadar "manual" yapın. Eski sürümde başlamış bir koşu yeni sürümde devam
   etmez; kaynak 13 saat kilitli kalır.
9. **Yedek.** Postgres dökümü, vektör deposu ve bilgi deposu aynı anda alınır: runbook
   `m3-sunucu.md` §8.1'deki beş komut, dosya adlarında `bos-sistem` yerine `oncesi-X`.
   Beklenen: üç dosya; son komut yığını yeniden kaldırır.
10. **`.env`.** Sunucunun `.env`'inde `FFCORE_VERSION=X` (noktalarıyla). Sürüm notu yeni bir
    `.env` anahtarı söylüyorsa onu da ekleyin.
11. **FFCore klasörünü `X`'e getirin.** Kurulum betiği `/opt/ffcore`'u yalnız tam `X`
    etiketinde ve temizse kullanır; eski sürümdeyse durur. `svc_dwh` `/opt` altında klasör
    taşıyamadığı için klasör yerinde güncellenir (betik origin'i her koşuda yeniden kaldırır):

    ```bash
    git -C /opt/ffcore remote add origin https://git.paycore.com/scm/dwh/ffcore.git
    ```

    ```bash
    git -C /opt/ffcore fetch origin main --tags
    ```

    ```bash
    git -C /opt/ffcore checkout --detach X
    ```

    Beklenen: `git -C /opt/ffcore describe --tags --exact-match` `X` yazar,
    `git -C /opt/ffcore status --porcelain` boştur.

12. **Kurulum betiği.** PayCore deposunu güncelleyin (Jenkins deploy işi `git pull` yapıyorsa o
    yeter), sonra:

    ```bash
    PAYCORE_LLM_VERSION=<PayCore sürüm numarası> FFCORE_REF=X IMAGES_COMMIT=<C adımındaki kimlik> BGE_SOURCE=server bash deploy/jenkins/ffcore-deploy.sh
    ```

    - `FFCORE_REF=X` yazılmazsa betik kendi eski varsayılanıyla koşar.
    - Model paketinin sürümü ayrı bir değişkendir: `FFCORE_MODELS_VERSION` (PayCore betiğinde
      varsayılanı var). `FFCORE_VERSION` ile verilmez.
    - Betik beş adımı `== ffcore-deploy step N` diye basar ve ilk hatada durur: FFCore klasörü,
      veri dizinleri, modeller, `compose pull`, `verify.sh`.

    Beklenen: `FFCore X; images.txt from <IMAGES_COMMIT>` satırı ve en sonda `verify: OK`.
13. **Yığını kaldırın.** `ffcore-migrate` önce veritabanı geçişlerini koşar, backend onun bitmesini
    bekler.

    ```bash
    $C up -d --no-build
    ```

    ```bash
    $C logs --tail 30 ffcore-migrate
    ```

    Beklenen: `ffcore-migrate` hatasız biter (Exited 0), konsol açılır. Bütün servisler birlikte
    yeni sürümle kalkar; tek bir servisi ayrıca yeniden başlatmayın.

## E. Yükseltmeden sonra (siz, konsolda)

14. **Sürüm notundaki tek seferlik işler.** `docs/degisiklikler.md` içinde `X` girdisi ve
    altındaki paket girdilerinin "What to do" satırları. Örnek, 0.2.4: her Jira ve Confluence
    kaynağında tam ham eşitleme, sonra bu kaynakların bilgi tabanlarında tüm belgelerle `silver`
    yeniden üretimi.
15. **Takvimleri geri açın** (8. adımda kapattıysanız).
16. **Sonucu bildirin.** Kurulum çıktısının son satırlarını ve sorunları koordinatöre iletin.

## Sorun çıkarsa

| Belirti | Neden | Ne yapılır |
|---|---|---|
| step 1: `/opt/ffcore is at E, not X` | klasör eski etikette | 11. adım |
| step 1: `IMAGES_COMMIT … is not in /opt/ffcore` | commit Bitbucket'a push edilmemiş | koordinatöre sorun, push edilsin |
| step 1: `does not descend from X` | yanlış `IMAGES_COMMIT` ya da `FFCORE_REF` | C adımındaki kimliği ve `FFCORE_REF=X`'i kontrol edin |
| step 3: `ffcore/models:<sürüm>` çekilemiyor | o sürüm için model paketi derlenmemiş | model listesi değişmediyse (koordinatöre sorun) `FFCORE_MODELS_VERSION`'a sunucuda doğrulanmış son paketin sürümünü verin (ör. `0.2.3`). Değiştiyse Jenkins işini `BUILD_MODELS=true` ile yeniden koşturun; id'ler değişir, B-6 ve C yeniden. Bunun için `FFCORE_VERSION`'ı değiştirmeyin: o, FFCore imajlarının sürümüdür |
| step 4: `has no images.txt line` | `.env`'deki `FFCORE_VERSION` yanlış yazılmış | `.env`'i düzeltin (10. adım) |
| step 5: `verify` kırmızı, `PENDING` | `IMAGES_COMMIT` yerine etiket verildi | C adımındaki kimlik |
| step 5: `verify` kırmızı, id farklı | Jenkins satırlar kaydedildikten sonra yeniden koştu | yeni satırları iletin, C yeniden |

**Geri dönüş:** `.env`'de `FFCORE_VERSION=E`, `/opt/ffcore`'u 11. adımdaki gibi `E` etiketine
getirin, `$C up -d --no-build`. Sürüm yeni bir Alembic revizyonu getirdiyse (sürüm notu söyler) eski
sürüme dönmeden önce koordinatöre gelin: veritabanı da geri alınmalı. 9. adımdaki üç yedek birlikte
tam geri dönüştür (runbook §13).
