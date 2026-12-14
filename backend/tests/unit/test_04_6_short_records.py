"""04-6 item 5 (FOLLOWUP-286): short support records and the prose rule of Kapı 2.

The function-word ratio is taken over running text only (headings, `- Field: value` lines and
mask tokens diluted it), and short Turkish sentences without a listed function word are prose.
Everything the rule rejected for a reason stays rejected. All records here are synthetic, in the
shape the Jira driver renders.
"""

import pytest

from ffcore.knowledge import gates

META = """- Project: DEMO
- Type: Destek
- Status: Kapalı
- Priority: Orta
- Resolution: Çözüldü
- Labels: terminal, kurulum
- Created: 2026-12-03
- Updated: 2026-12-04
"""


def record(summary, description, *comments):
    text = f"# DEMO-1: {summary}\n\n{META}\n## Description\n\n{description}\n"
    for n, comment in enumerate(comments, 1):
        text += f"\n## Comment {n} (2026-12-04)\n\n{comment}\n"
    return text


ADMITTED = {
    # ratio 0: no listed function word at all
    "printer": record(
        "Yazıcı kurulumu",
        "Yeni bilgisayara yazıcı kurulması gerekiyor. Kullanıcı yazıcı listesinde cihazı "
        "göremiyor. Kurulum sonrası test çıktısı alınmasını rica ederim.",
        "Yazıcı sürücüsü yüklendi, test sayfası alındı. Kayıt kapatılıyor.",
    ),
    "masked names": record(
        "Yetki talebi",
        "[PERSON] raporlama ekranına giremiyor. Yetki tanımlanmasını rica ederim.",
        "[PERSON] tarafında yetki tanımlandı. Kullanıcı ekranı açabildi, kayıt kapatılıyor.",
    ),
    "questions": record(
        "Şifre sıfırlama",
        "Merhaba, kullanıcının şifresi kilitlendi. Şifre sıfırlanabilir? Kullanıcı bugün "
        "sisteme giremiyor, işlem yapamıyor.",
        "Şifre sıfırlandı, kullanıcı bilgilendirildi.",
    ),
    "list of steps": record(
        "Terminal değişimi",
        "- Arızalı terminal söküldü.\n- Yedek terminal mağazaya gönderildi.\n"
        "- Kurulum tamamlandı, deneme satışı yapıldı.\n- Arızalı cihaz depoya teslim edildi.",
    ),
    "last line without a full stop": record(
        "Disk alanı",
        "Sunucuda disk alanı doldu, yedekleme işi yarıda kesildi. Eski yedeklerin silinmesi "
        "gerekiyor. Uygulama ekibi bilgilendirildi",
    ),
    # diluted ratio: function words in the text, few beside the fields
    "vpn": record(
        "VPN erişimi",
        "Evden çalışma için VPN erişimi açılmasını rica ederim. Kullanıcı şifre ekranında hata "
        "alıyor ve bağlantı kurulamıyor.",
        "Yetki tanımlandı, bağlantı test edildi.",
    ),
    "diluted, English": record(
        "Printer setup",
        "The printer is missing from the list. Please install the driver and send a test page "
        "to the user.",
    ),
    "diluted, no full stop": record(
        "Kart okuyucu",
        "Kart okuyucu kasada çalışmıyor ve satış yapılamıyor\nYeni cihaz için depoya talep "
        "açıldı, kurulum yarın yapılacak",
    ),
}

FIELDS = "\n".join(
    f"- {k}: {v}"
    for k, v in (
        ("Müşteri", "Örnek Mağaza"),
        ("Şube", "Ankara Çankaya"),
        ("Cihaz", "Terminal X100"),
        ("Durum", "Kurulum tamamlandı."),
        ("Açıklama", "Yazılım güncellendi."),
        ("Sonuç", "Başarılı işlem."),
    )
)
REJECTED = {
    "small table": "| Kod | Açıklama | Durum |\n|---|---|---|\n"
    + "\n".join(f"| K{n} | Yazıcı kurulumu tamamlandı. | Kapalı |" for n in range(8)),
    "delimited rows": "\n".join(
        f"K{n};Yazıcı kurulumu tamamlandı.;Cihaz teslim edildi.;Ankara" for n in range(8)
    ),
    "link list": "\n".join(
        f"- [Yazıcı kurulumu tamamlandı {n}](https://wiki.example.test/{n})" for n in range(8)
    ),
    "menu": "Anasayfa Ürünler Hakkımızda İletişim Giriş Çıkış Ayarlar Profil Bildirimler "
    "Raporlar Kullanıcılar Yetkiler Şubeler Cihazlar Terminaller Siparişler Faturalar Destek "
    "Arama Yardım",
    "title case labels with full stops": "Ödeme Tutarı Birim Fiyatı. Müşteri Numarası Hesap "
    "Kodu. İşlem Tarihi Şube Adı. Cihaz Seri Numarası. Yazıcı Sürücü Sürümü. Kart Son "
    "Kullanım Tarihi.",
    "field list": FIELDS,
    "headings": "\n\n".join(f"## Yazıcı kurulumu tamamlandı {n}." for n in range(8)),
    "code": "```\n"
    + "\n".join(f"print('Yazıcı kurulumu başarıyla tamamlandı {n}.')" for n in range(8))
    + "\n```",
    "log with levels": "\n".join(
        f"INFO yazıcı servisi yeniden başlatıldı {n}. Bağlantı kuruldu." for n in range(8)
    ),
    "log with times": "\n".join(
        f"[10:15:0{n}] yazıcı servisi yeniden başlatıldı. Bağlantı kuruldu." for n in range(8)
    ),
    "German": record(
        "Printer",
        "Der Drucker wurde gestern neu installiert. Benutzer sehen keinen Drucker mehr. "
        "Techniker prüft morgen früh den Anschluss. Vielen Dank für Ihre Geduld.",
    ),
    "French": record(
        "Printer",
        "Bonjour, imprimante bloquée depuis hier. Veuillez réinstaller le pilote rapidement. "
        "Utilisateurs toujours bloqués ce matin. Merci beaucoup.",
    ),
    "French, no accents": record(
        "Imprimante",
        "Imprimante de caisse en panne. Merci pour votre aide rapide. Remplacement urgent du "
        "terminal principal, magasin ferme. Technicien attendu demain matin, client informe, "
        "nouveau terminal commande hier, livraison prochaine semaine.",
    ),
    "Uzbek": record(
        "Printer",
        "Printer o'rnatildi. Foydalanuvchi hujjatni chop qildi. Drayver yangilandi, sinov "
        "sahifasi chiqarildi. Foydalanuvchi tizimga kirdi. Murojaat yopildi.",
    ),
    "Azerbaijani": record(
        "Printer",
        "Printer siyahıda görünmür. İstifadəçi sənədi çap edə bilmir. Zəhmət olmasa "
        "sürücünü yenidən quraşdırın. Problem həll olundu, sorğu bağlandı.",
    ),
    "Kurdish": record(
        "Printer",
        "Çapker naxebite. Bikarhêner nikare pelê çap bike. Ji kerema xwe ajokarê ji nû ve "
        "saz bikin. Pirsgirêk çareser bû, spas dikin.",
    ),
    "Romanian": record(
        "Printer",
        "Imprimanta nu funcționează astăzi. Utilizatorul nu găsește dispozitivul. Vă "
        "rugăm reinstalați driverul. Mulțumim pentru răbdare şi ajutor.",
    ),
    "fields with one short sentence": record("Yazıcı", "Çözüldü, kapatıldı."),
}


@pytest.mark.parametrize("name", ADMITTED)
def test_04_6_5_short_records_are_prose_at_both_levels(name):
    text = ADMITTED[name]
    document = gates.document_quality(text, title="DEMO-1.md", has_attachment_text=False)
    assert document == ("ok", None)
    assert gates.text_quality(text, title=None) == ("ok", None)  # its only chunk


@pytest.mark.parametrize("name", REJECTED)
def test_04_6_5_everything_else_stays_out(name):
    text = REJECTED[name]
    for verdict in (
        gates.document_quality(text, title="DEMO-1.md", has_attachment_text=False),
        gates.text_quality(text, title=None),
    ):
        assert verdict[0] == "skipped", verdict
        assert verdict[1] in {"no_prose", "boilerplate", "code_heavy"}


def test_04_6_5_turkish_sentences_stay_out_where_turkish_is_not_allowed():
    text = ADMITTED["printer"]
    assert gates.gate1(text, title="T", allowed_languages=("tr", "en")) == ("ok", None)
    assert gates.gate1(text, title="T", allowed_languages=("en",)) == (
        "skipped",
        "language_not_allowed",
    )


def test_04_6_5_a_long_text_without_prose_is_flagged_as_before():
    table = "\n".join(f"KOD{i} TANIM{i} DEGER{i}" for i in range(200))
    assert gates.text_quality(table, title="T") == ("flagged", "no_prose")
