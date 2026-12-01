# triage-3 r2 inceleme (kısa)

**Dal:** `claude/fix-followup-triage-3-fc32d7` · **SHA:** `30e7c5ba842d93307d022d19d7063a4228308a32`
**Delta:** `802eda96..30e7c5ba`, 3 commit (`20cd5b30` test, `e5fe5c61` kod, `30e7c5ba` docs), 5 dosya +23/−7
**İstek:** K-TR3-0011 · **İnceleyici:** ffcore-inceleyici-d9b (Opus 5.5) · **Yığın:** yok

**Sonuç: ONAY** · B0 M0 m0 N1

r1 MINOR-1 kapandı. `/0` ağları, eşdeğer yazımları dahil, açılışta açık bir hatayla reddediliyor. Dar ağlar ve boş liste etkilenmiyor.

## Yöntem

- `git archive 30e7c5ba` ve kırmızı için `20cd5b30` kopyaları; tools imajı, `--network none`, env dosyasız.
- Prob: `state/reviews/probes/triage-3/rv_tr3_r2_probe.py`, 19 girdi.
- Log: `state/evidence/triage-3-r2-rv-check.log` (`HEAD=30e7c5ba…`).

## Odaklar

### (1) MINOR-1 kapandı

- `config.py`: girdi önce ayrıştırılıyor; `/` içeren ve `prefixlen == 0` olan ağ şu hatayla reddediliyor: `TRUSTED_PROXIES entry '…' covers every address; list the proxy's own address or network`.
- **Prob, reddedilenler:**
  - `0.0.0.0/0`, `::/0`;
  - netmask yazımı `0.0.0.0/0.0.0.0`;
  - `::0/0`, `0:0:0:0:0:0:0:0/0`;
  - boşluklu ` ::/0 `;
  - listede `10.0.0.5, 0.0.0.0/0`.
- `0/0` ve `1.2.3.4/0` (host bitleri dolu) ise "not an IP address or a network" ile reddediliyor; yine açılışta duruyor.
- **Etkilenmeyenler:** boş liste `[]`; `172.18.0.9`, `172.18.0.9/32`, `10.0.1.0/24`, `10.0.0.0/8`, `fd00::/8` olduğu gibi kabul ediliyor.
- `0.0.0.0` ve `::` tek adres olarak kabul ediliyor. Bunlar gerçek bir eşin adresi olamaz, yani hiçbir şeye güvenilmiyor; zararsız.

### (2) Kanıt

| Kanıt | HEAD | Sonuç |
|---|---|---|
| İşçi kırmızı `red-252-r2-llmaas.log` | `802eda96` + yeni test (`DIRTY_FILES=1`) | 4 FAILED (yeni dört vaka) |
| İşçi yeşil `green-252-r2-{llmaas,airgap}.log` | `30e7c5ba`, `DIRTY_FILES=0` | 58 test (252 + compose preflight), `EXIT=0` ×2 |
| Ben, kırmızı `20cd5b30` | test commit'i | 4 failed, 14 passed |
| Ben, `test_tr3_252_trusted_proxies.py` + `test_01_config.py` ×2 | `30e7c5ba` | 21 / 21 passed |
| Ben, ruff check ve format | `30e7c5ba` | temiz |

İşçinin yeşil logları `-q` nokta satırıyla bitiyor, özet satırı yok. 58 sayısı nokta sayımından geliyor; `EXIT=0` var.

### (3) Docs

`kurulum.md`, `degisiklikler.md` ve `.env.example` aynı kuralı yazıyor: `*`, `0.0.0.0/0` ve `::/0` açılışı durdurur.

## Bulgular

### NOTE-1 · Denetim girdi başına; bölünmüş tam kapsama geçiyor

- `0.0.0.0/1,128.0.0.0/1` kabul ediliyor (prob). İki girdi birlikte bütün IPv4'ü kapsıyor.
- Bilinçli bir operatör tercihi gerektirdiği için kabul edilebilir.
- İstenirse toplam kapsama denetimi eklenebilir (`ipaddress.collapse_addresses` sonucu `/0` ise reddet). Bilgi.

## Koşulan komutlar

| Komut | SHA | Sonuç |
|---|---|---|
| Prob, 19 girdi | `30e7c5ba` | yukarıda |
| pytest 252 + 01_config ×2 | `30e7c5ba` | 21 / 21 |
| pytest 252 | `20cd5b30` | 4 failed |
| ruff | `30e7c5ba` | temiz |

Koşu sonunda açık `ffcore-rv` konteyneri 0.
