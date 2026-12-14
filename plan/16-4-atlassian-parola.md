# 16-4 · Şirket içi Atlassian'a kullanıcı adı ve parola ile bağlanma (FOLLOWUP-277)

**Karar:** kullanıcı, 14 Aralık 2026 ("kullanıcı adı şifre ile girişi jira ve confluence için geliştir", alt ajanlarla). **Sınıf:** [B] (additive; göç, yeni bağımlılık, yeni ortam değişkeni yok). **Taban:** main.

**Neden:** Confluence 7.9 ve Jira 8.14 öncesinde kişisel erişim belirteci (PAT) yok; PayCore Confluence'ı 6.0.2. `deployment: server` yalnız PAT alıyor, kaynak bağlanamıyor.

## Davranış

1. `server` kaynağı **ya** `{"token"}` **ya** `{"username", "password"}` alır; ikisi birden, yarım çift ya da `email`/`api_token` ile karışık gövde `422 secret_invalid`. `cloud` değişmez: yalnız `email` + `api_token`. Yöntem gövdeden açıkça bellidir; biri düşerse ötekine geçiş yok.
2. Parola ile gönderim `Authorization: Basic base64(utf-8 "username:password")`. Kullanıcı adında `:` ve denetim karakteri, parolada denetim karakteri reddedilir (RFC 7617).
3. Parola yalnız `https` `base_url` ile: kayıtta, adres değişikliğinde (PATCH, saklı parola ile) ve koşuda `http` → `secret_invalid`. İstisna yok (loopback dahil). PAT davranışı değişmez.
4. Parola da PAT gibi: Fernet ile şifreli, API yanıtında `***`, hata ayrıntısında, günlükte, `repr`'de, koşu hatasında yok. Baş ve son boşluk korunur (parola kırpılmaz).
5. 401/403 tekrar denenmez (bugünkü davranış; testle sabitlenir): üst üste yanlış parola hesabı CAPTCHA'ya ya da AD kilidine düşürür.
6. Konsol: `server` seçiliyken açık "Giriş yöntemi" seçimi (varsayılan: erişim belirteci). Düzenlemede saklı yöntem `secret` alan adlarından okunur ve gösterilir; yöntem değişince yeni bilgiler zorunlu olur. Metinler en + tr.
7. Belge: `docs/veri-kaynaklari.md` (yöntem, https kuralı, kilitlenme uyarısı, en az yetkili salt okur hesap, parola süresi dolunca ne olur), `docs/degisiklikler.md`.

## Dokunma alanı

- **Backend (16-4a, `feat/16-4a-atlassian-basic`):** `backend/ffcore/sources/{atlassian,confluence,jira}.py`, `backend/tests/**` (yalnız 16-2/16-4 testleri ve `fakes/fake_atlassian.py` gerekirse), `backend/openapi/16.yaml` (yalnız açıklama gerekiyorsa), `docs/veri-kaynaklari.md`, `docs/degisiklikler.md`.
- **Konsol (16-4b, `feat/16-4b-atlassian-basic-ui`):** `frontend/components/data-sources/source-form.tsx`, `frontend/messages/{en,tr}.json`, `frontend/tests/unit/test_16_4_*`.
- Kapsam dışı: OAuth, çerez oturumu, sertifikayla giriş, Jira araçları (MCP/OpenAPI), SharePoint, senkron mantığı.

## Kabul

| # | Kriter | Kanıt |
|---|---|---|
| 1 | Confluence ve Jira `server` kaynağı parola ile sayar, listeler, ek indirir; başlık doğru (Türkçe karakterli parola dahil) | birim, sahte sunucu |
| 2 | Karışık, yarım, boş, yanlış dağıtım gövdeleri `secret_invalid`; PAT ve Cloud testleri değişmeden geçer | birim |
| 3 | `http` + parola üç yolda da reddedilir; saklı parolalı kaynağın adresi `http` yapılamaz | birim + integration |
| 4 | Parola API yanıtı, hata, günlük ve `repr`'de geçmez; DB'de şifreli | birim + integration |
| 5 | 401'de tek istek gider | birim |
| 6 | Form iki yöntemi gönderir, düzenlemede saklı yöntemi gösterir, yöntem değişince eksik bilgiyle kaydetmez; en/tr anahtarları eşit | vitest |
| 7 | Birim + sözleşme iki profilde, 16 test-int iki profilde, lint, vitest, tsc yeşil | `state/evidence/16-4-*` |
| 8 | Gerçek Confluence 6.0.2 denemesi | `PENDING_ENV`: sunucuda kullanıcı |

## Felsefe

ARCH-07: PAT'siz her eski Atlassian kurulumu; eklenen yalnız bir kimlik biçimi. ARCH-09: alt platform kaynak kimliği sunmuyor, mevcut tek HTTP yolu (`AtlassianHttp`) kullanılır. ARCH-10/06: yöntem açık seçim, otomatik geçiş yok, her red kodlu.
