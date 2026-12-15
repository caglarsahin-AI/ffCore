"""04-7 B (FOLLOWUP-295): repeated quotes, signatures and notices leave e-mail text; content stays.

Every name, address and message is made up. The negative cases are the point: a message whose
only copy is inside a quote, text after a signature and lines that merely look like one stay.
"""

import time

import pytest

from ffcore.knowledge.mail_clean import MailCleaner, read_when

FIRST = (
    "Merhaba,\n\nKasadaki yazıcı dün akşamdan beri fiş basmıyor ve ekranda kağıt uyarısı çıkıyor.\n"
    "\nKağıt değiştirildi ama uyarı gitmedi, destek rica ederiz."
)
SECOND = (
    "Merhaba,\n\nYazıcı kapağının sensörü kirlenmiş olabilir, kuru bezle silip yeniden dener "
    "misiniz? Sonucu bu kayda yazın ve kaydı açık bırakın."
)
THIRD = "Sensör silindi, yazıcı şimdi düzgün çalışıyor ve fiş basıyor, kaydı kapatabilirsiniz."
SIGN = "Saygılarımla,\nDeniz Örnek\nBilgi Sistemleri Uzmanı\nTel: +90 212 000 00 00\nwww.ornek.test"
NOTICE = (
    "Bu e-posta ve ekleri gizli bilgiler içerebilir ve yalnız alıcısı içindir. Yetkisiz kişilerce "
    "kopyalanması ve dağıtılması yasaktır. Mesajı yanlışlıkla aldıysanız göndereni "
    "bilgilendirip iletiyi siliniz."
)
NOTICE_EN = (
    "This e-mail and its attachments are confidential and intended solely for the recipient. "
    "Unauthorized disclosure is prohibited. If you received this message in error, please notify "
    "the sender and delete the e-mail."
)


def mail(
    body,
    *,
    subject="Yazıcı",
    sender="Deniz <deniz@ornek.test>",
    date="2026-12-14 10:15:00+03:00",
):
    return f"# {subject}\n\nFrom: {sender}\nDate: {date}\n\n## Body\n\n{body}"


def outlook_tr(body, when="14 Aralık 2026 Pazartesi 10:15", who="Deniz <deniz@ornek.test>"):
    return (
        f"Kimden: {who}\nGönderildi: {when}\nKime: Ege <ege@ornek.test>; Su <su@ornek.test>\n"
        f"Bilgi: Destek <destek@ornek.test>\nKonu: Yazıcı\n\n{body}"
    )


def outlook_en(body, when="Monday, December 14, 2026 10:15 AM", who="Deniz <deniz@ornek.test>"):
    return (
        f"-----Original Message-----\nFrom: {who}\nSent: {when}\nTo: Ege <ege@ornek.test>\n"
        f"Subject: Printer\n\n{body}"
    )


def quoted(text):
    return "\n".join(f"> {line}".rstrip() for line in text.split("\n"))


def gmail_tr(body, when="14 Ara 2026 Pzt, 10:15"):
    return f"{when} tarihinde Deniz <deniz@ornek.test> şunu yazdı:\n\n{quoted(body)}"


def gmail_en(body, when="Mon, Dec 14, 2026 at 10:15 AM"):
    return f"On {when} Deniz <deniz@ornek.test>\nwrote:\n\n{quoted(body)}"


def apple(body):
    return (
        "Kimden: Deniz <deniz@ornek.test>\nKonu: Yazıcı\nTarih: 14 Aralık 2026 10:15\n"
        f"Kime: Ege <ege@ornek.test>\n\n{body}"
    )


def html_lines(body):
    """What `html_body_text` leaves of a bold header: label and value in lines of their own."""
    return (
        "From:\n\nDeniz <deniz@ornek.test>\n\nSent:\n\nMonday, December 14, 2026 10:15 AM\n\nTo:\n"
        f"Ege <ege@ornek.test>\n\nSubject:\n\nPrinter\n\n{body}"
    )


STYLES = [outlook_tr, outlook_en, gmail_tr, gmail_en, apple, html_lines]


def clean(*mails, body=""):
    """The texts as one record keeps them, in order, and the counts."""
    cleaner, out = MailCleaner(), []
    if body:
        first = cleaner.record(body)
        cleaner.keep(first)
        out.append(first.text)
    for text in mails:
        done = cleaner.mail(text)
        cleaner.keep(done)
        out.append("" if done.repeated else done.text)
    return out, dict(cleaner.counts)


def content(text):
    return " ".join(text.replace(">", " ").split())


def times(phrase, texts):
    return sum(content(t).count(content(phrase)) for t in texts)


# --- repeated quotes ---


@pytest.mark.parametrize("style", STYLES, ids=[s.__name__ for s in STYLES])
def test_04_7_a_quote_of_a_kept_mail_goes(style):
    texts, counts = clean(
        mail(FIRST), mail(f"{SECOND}\n\n{style(FIRST)}", date="2026-12-14 11:40:00+03:00")
    )
    assert times("fiş basmıyor", texts) == 1 and "fiş basmıyor" in texts[0]
    assert times("kuru bezle silip", texts) == 1
    assert "ege@ornek.test" not in texts[1] and "wrote" not in texts[1]
    assert counts == {"quotes": 1}


@pytest.mark.parametrize("style", STYLES, ids=[s.__name__ for s in STYLES])
def test_04_7_a_message_whose_only_copy_is_the_quote_stays(style):
    texts, counts = clean(mail(f"{SECOND}\n\n{style(FIRST)}"))
    for phrase in ("fiş basmıyor", "Kağıt değiştirildi", "kuru bezle silip"):
        assert times(phrase, texts) == 1
    assert "deniz@ornek.test" in texts[0].split("## Body")[1]  # who wrote the quoted message
    if style not in (gmail_tr, gmail_en):
        assert "ege@ornek.test" not in texts[0] and "destek@ornek.test" not in texts[0]
    assert "quotes" not in counts


@pytest.mark.parametrize("outer", STYLES, ids=[s.__name__ for s in STYLES])
def test_04_7_a_chain_of_three_levels_keeps_each_message_once(outer):
    chain = f"{SECOND}\n\n{outlook_tr(FIRST)}"
    later = {"when": "14 Aralık 2026 Pazartesi 11:40"} if outer is outlook_tr else {}
    texts, _ = clean(
        mail(FIRST),
        mail(chain, date="2026-12-14 11:40:00+03:00"),
        mail(f"{THIRD}\n\n{outer(chain, **later)}", date="2026-12-14 12:00:00+03:00"),
        mail(f"{THIRD}\n\n{outer(chain, **later)}", date="2026-12-14 12:00:00+03:00"),
    )
    assert times("fiş basmıyor", texts) == 1
    assert times("şimdi düzgün çalışıyor", texts) == 1
    assert texts[3] == ""  # the same file attached twice
    assert 1 <= times("kuru bezle silip", texts) <= 2  # a date the styles give differently


def test_04_7_only_the_last_mail_of_a_chain_is_attached():
    chain = f"{THIRD}\n\n{outlook_tr(f'{SECOND}{chr(10) * 2}{outlook_en(FIRST)}')}"
    texts, counts = clean(mail(chain))
    for phrase in ("fiş basmıyor", "kuru bezle silip", "şimdi düzgün çalışıyor"):
        assert times(phrase, texts) == 1
    assert counts == {}


def test_04_7_wrapping_and_quote_signs_do_not_matter():
    words = FIRST.split()
    wrapped = "\n".join(" ".join(words[i : i + 5]) for i in range(0, len(words), 5))
    texts, _ = clean(mail(FIRST), mail(f"{SECOND}\n\n{gmail_tr(wrapped)}"))
    assert times("fiş basmıyor", texts) == 1


def test_04_7_of_a_changed_quote_only_the_same_part_goes():
    changed = FIRST.replace("destek rica ederiz", "sunucu adı KASA-7 olarak görünüyor")
    texts, _ = clean(mail(FIRST), mail(f"{SECOND}\n\n{outlook_tr(changed)}"))
    assert times("fiş basmıyor", texts) == 1
    assert "KASA-7" in texts[1] and "Kimden:" in texts[1]


def test_04_7_answers_between_quoted_lines_stay():
    asked = "Kasanın hangi yazılım sürümünü kullandığını ve son güncelleme tarihini yazar mısınız?"
    inline = (
        "14 Ara 2026 Pzt, 10:15 tarihinde Deniz <deniz@ornek.test> şunu yazdı:\n"
        f"> {asked}\nSürüm 4.2, güncelleme geçen salı.\n> Kaç kasada görülüyor?\nÜç kasada."
    )
    texts, _ = clean(mail(asked), mail(inline, date="2026-12-14 11:00:00+03:00"))
    assert "Sürüm 4.2, güncelleme geçen salı." in texts[1]
    assert "Üç kasada." in texts[1] and "Kaç kasada görülüyor?" in texts[1]
    assert times(asked, texts) == 1


def test_04_7_the_same_alarm_of_another_hour_is_another_event():
    alarm = "Sunucu yanıt vermiyor, bağlantı denemesi üç kez başarısız oldu ve servis durdu."
    texts, counts = clean(
        mail(alarm, date="2026-12-14 10:00:00+03:00"), mail(alarm, date="2026-12-14 11:00:00+03:00")
    )
    assert times("servis durdu", texts) == 2 and counts == {}


def test_04_7_two_short_answers_are_two_peoples_words():
    chain = outlook_tr("Onaylıyorum.", when="14 Aralık 2026 11:00", who="Su <su@ornek.test>")
    texts, _ = clean(mail("Onaylıyorum."), mail(f"{SECOND}\n\n{chain}"))
    assert times("Onaylıyorum.", texts) == 2


def test_04_7_a_text_the_record_does_not_use_does_not_take_its_copy_away():
    cleaner = MailCleaner()
    cleaner.mail(mail(FIRST))  # converted, then refused by a gate: never kept
    assert "fiş basmıyor" in cleaner.mail(mail(f"{SECOND}\n\n{outlook_tr(FIRST)}")).text


# --- the record's body ---

RECORD = (
    "# DEMO-1: Yazıcı\n\n- Status: Açık\n\n## Description\n\n{}\n\n## Comment 1 (2026-12-14)\n\n{}"
)


def test_04_7_body_two_attachments_and_a_quote_keep_one_copy():
    body = RECORD.format(outlook_tr(FIRST), "Kayıt yazıcı ekibine yönlendirildi.")
    texts, _ = clean(mail(FIRST), mail(f"{SECOND}\n\n{outlook_en(FIRST)}"), body=body)
    assert times("fiş basmıyor", texts) == 1 and "fiş basmıyor" in texts[0]
    assert "Kayıt yazıcı ekibine yönlendirildi." in texts[0]
    assert "ege@ornek.test" not in texts[0] and "Gönderildi:" in texts[0]
    assert texts[1] == ""


def test_04_7_a_description_made_from_the_mail_counts_and_the_quote_keeps_its_header():
    body = RECORD.format(FIRST, "Bakılıyor.")
    texts, _ = clean(mail(f"{SECOND}\n\n{outlook_tr(FIRST)}"), body=body)
    assert texts[0] == body  # no pasted mail: not a letter changes
    assert times("fiş basmıyor", texts) == 1
    assert "Kimden: Deniz" in texts[1]  # the description does not say who wrote it and when


def test_04_7_a_mail_that_only_repeats_the_description_goes_unless_its_subject_is_new():
    body = RECORD.format(FIRST, "Bakılıyor.")
    assert clean(mail(FIRST, subject="RE: Yazıcı"), body=body)[0][1] == ""
    assert "Üçüncü kat" in clean(mail(FIRST, subject="Üçüncü kat"), body=body)[0][1]


def test_04_7_a_message_that_would_not_be_indexed_takes_no_copy_away():
    cleaner = MailCleaner()
    cleaner.keep(cleaner.mail(mail(FIRST)), usable=lambda text: False)
    assert "fiş basmıyor" in cleaner.mail(mail(f"{SECOND}\n\n{outlook_tr(FIRST)}")).text


def test_04_7_short_answers_of_masked_senders_stay():
    answer = outlook_tr("Onaylıyorum.", who="[PERSON] <[EMAIL_ADDRESS]>")
    assert clean(mail(f"{SECOND}\n\n{answer}\n\n{answer}"))[0][0].count("Onaylıyorum.") == 2


ORDINARY = {
    "closing words in a text": RECORD.format(
        f"Yazıya Saygılarımla ifadesi eklensin.\n\n{SIGN}", NOTICE
    ),
    "two header words": RECORD.format("From: 10:00\nTo: 12:00", "Tarih: 14.12.2026\nKonu: Bakım"),
    "quote signs": RECORD.format(quoted(FIRST), quoted(FIRST)),
    "header in code": RECORD.format(
        f"```\n{outlook_en('SELECT 1')}\n\n\n\n{SIGN}\n```", "Bakıldı."
    ),
    "blank runs in code": RECORD.format("```\na\n\n\n\nb\n```", "Bakıldı."),
}


@pytest.mark.parametrize("body", ORDINARY.values(), ids=ORDINARY.keys())
def test_04_7_an_ordinary_body_is_not_touched(body):
    done = MailCleaner().record(body)
    assert done.text == body and not done.counts


# --- signatures and notices ---


@pytest.mark.parametrize(
    "notice", [NOTICE, NOTICE_EN, f"YASAL UYARI\n{NOTICE}", f"______\n{NOTICE}"]
)
def test_04_7_signature_and_notice_go_at_the_end_of_every_message(notice):
    tail = f"\n\n{SIGN}\n\n{notice}"
    texts, counts = clean(mail(f"{SECOND}{tail}\n\n{outlook_tr(FIRST + tail)}"))
    text = texts[0]
    assert "Bilgi Sistemleri" not in text and "Yetkisiz" not in text and "onfidential" not in text
    assert "YASAL" not in text and "____" not in text
    assert "kuru bezle silip" in text and "fiş basmıyor" in text
    assert counts == {"signatures": 2, "notices": 2}


def test_04_7_masked_signature_goes():
    sign = "İyi çalışmalar\n[PERSON]\nTel: [TR_PHONE]\n[EMAIL_ADDRESS]"
    texts, counts = clean(mail(f"{FIRST}\n\n{sign}", sender="[PERSON] <[EMAIL_ADDRESS]>"))
    assert texts[0].endswith("destek rica ederiz.") and counts == {"signatures": 1}


def test_04_7_masked_headers_are_headers():
    chain = outlook_tr(FIRST, who="[PERSON] <[EMAIL_ADDRESS]>").replace(
        "Ege <ege@ornek.test>; Su <su@ornek.test>", "[PERSON] <[EMAIL_ADDRESS]>; [PERSON]"
    )
    texts, _ = clean(mail(FIRST), mail(f"{SECOND}\n\n{chain}"))
    assert times("fiş basmıyor", texts) == 1


@pytest.mark.parametrize(
    "sign",
    [
        "Saygılarımla,\nAli Aydın\nGenel Müdür\nÖrnek Teknoloji A.Ş.",
        "Teşekkürler,\n\nEge Yalçın | Destek Uzmanı\nÖrnek Mah. Deneme Cad. No: 5 İstanbul\n"
        "M: 0532 000 00 00",
        "Best regards\nSam Sample\nSample Ltd.",
        "--\nEge Yalçın",
    ],
)
def test_04_7_usual_signatures_go(sign):
    texts, counts = clean(mail(f"{FIRST}\n\n{sign}"))
    assert texts[0].endswith("destek rica ederiz.") and counts == {"signatures": 1}


KEPT_TAILS = {
    "content after the signature": f"{SIGN}\n\nNot: Kasa 7 de aynı durumda, seri no 4021.",
    "sentence after the closing": "Saygılarımla\nDeniz Örnek\nYedek cihaz yarın kargoya verilecek.",
    "closing inside a sentence": "Raporu saygılarımla birlikte müdürlüğe ilettim.",
    "error number": "Teşekkürler\nHata Kodu 4021",
    "steps": "Teşekkürler\n1. Cihazı Kapatın\n2. Kabloyu Çıkarın",
    "bullets": "İyi çalışmalar\n- Kasa Yedi\n- Kasa Sekiz",
    "table": "İyi çalışmalar\n| Kasa | Durum |\n|---|---|\n| Yedi | Kapalı |",
    "code": "Regards\nvalue = read()",
    "serial number": "Teşekkürler\nSeri: 0123456789",
    "record number": "Teşekkürler\n4021556",
    "title case finding": "Teşekkürler\nEkran Uyarısı Devam Ediyor",
    "no closing": "Deniz Örnek\nBilgi Sistemleri Uzmanı",
    "a message about messages": "Bu mesaj ekranda sürekli çıkıyor ve alıcı seçilince kayboluyor, "
    "gizli alanlar açıldığında gönderen bilgisi de siliniyor, tekrar deneyince düzeliyor.",
    "notice with a finding in it": f"{NOTICE} Kasa yedi hâlâ kapalı.",
    "notice with a finding in the next line": f"{NOTICE}\nKurulum yarın.",
    "peripherals": "Çevre birimi çıktı vermiyor, yazdırma kuyruğu dolu.",
}


@pytest.mark.parametrize("tail", KEPT_TAILS.values(), ids=KEPT_TAILS.keys())
def test_04_7_what_is_not_certainly_a_signature_stays(tail):
    text = mail(f"{FIRST}\n\n{tail}")
    texts, counts = clean(text)
    assert texts == [text] and counts == {}


def test_04_7_a_text_of_only_greeting_and_names_stays():
    text = mail("Selamlar,\nYazıcı Bozuk")
    assert clean(text) == ([text], {})


KEPT_LINES = {
    "sentence under the recipients": apple("x").replace(
        "\n\nx", "\nEge, lütfen destek@ornek.test adresine yazın ve kasa numarasını bildirin"
    ),
    "a finding behind a label": outlook_tr("x").replace(
        "Konu: Yazıcı\n\nx", "Konu: Yazıcı\nBilgi: sunucu yeniden başlatıldı ve düzeldi"
    ),
    "sentence above the attribution": f"Kayıt 42 açıldı, kasa numarası yedi.\n{gmail_tr(FIRST)}",
}


@pytest.mark.parametrize("chain", KEPT_LINES.values(), ids=KEPT_LINES.keys())
def test_04_7_text_beside_a_header_is_not_a_header(chain):
    texts, _ = clean(mail(FIRST), mail(f"{SECOND}\n\n{chain}"))
    line = {"adresine yazın", "yeniden başlatıldı", "Kayıt 42 açıldı"}
    assert any(phrase in texts[1] for phrase in line)


# --- dates, repetition, size ---


@pytest.mark.parametrize(
    "one,other,same",
    [
        ("2026-12-14 10:15:00+03:00", "14 Aralık 2026 Pazartesi 10:15", True),
        ("2026-12-14 07:15:00+00:00", "Monday, December 14, 2026 10:15 AM", True),
        ("Mon, 14 Dec 2026 10:15:00 +0300", "2026-12-14 07:15:00+00:00", True),
        ("2026-12-14 10:00:00+03:00", "2026-12-14 11:00:00+03:00", False),
        ("14.12.2026 10:15", "14 Aralık 2026 11:15", False),
        ("14.12.2026 10:15", "12/14/2026 10:15 AM", True),
        ("14.12.2026 22:15", "December 14, 2026 10:15 PM", True),
        ("2026-12-14 10:15:00+03:00", "16 Aralık 2026 10:15", False),
        ("14 Aralık 2026", "14.12.2026 10:15", True),
    ],
)
def test_04_7_dates_of_one_message_agree(one, other, same):
    assert read_when(one).contradicts(read_when(other)) is not same
    assert read_when(other).contradicts(read_when(one)) is not same


def test_04_7_cleaning_twice_gives_the_same():
    text = mail(f"{SECOND}\n\n{SIGN}\n\n{NOTICE}\n\n{outlook_tr(FIRST)}\n\n{outlook_en(FIRST)}")
    once = MailCleaner().mail(text).text
    assert MailCleaner().mail(once).text == once
    assert times("fiş basmıyor", [once]) == 1


def test_04_7_long_mails_stay_linear():
    lines = [f"Satır {n} için kasa kaydı açıldı ve sonuç {n} olarak yazıldı." for n in range(20000)]
    big = mail("\n\n".join(lines))
    same = mail("\n\n".join(["Kasa kaydı açıldı ve sonuç yine aynı olarak yazıldı."] * 20000))
    heads = mail("\n".join(["From: a", "14 tarihinde b"] * 20000))
    for text in (big, same, heads):
        cleaner, started = MailCleaner(), time.monotonic()
        cleaner.keep(cleaner.mail(text))
        cleaner.mail(f"{mail(SECOND)}\n\n{outlook_tr(text)}")
        assert time.monotonic() - started < 20
