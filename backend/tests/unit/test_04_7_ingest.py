"""04-7 B: how ingest uses the mail cleaning: real converter output, the gates, the counts."""

from email.message import EmailMessage

from ffcore.knowledge import gates, ingest
from ffcore.knowledge.convert import text_formats
from ffcore.knowledge.mail_clean import MAIL_METHODS, MailCleaner
from ffcore.knowledge.normalize import clean_markdown
from tests.unit.test_04_7_mail import FIRST, NOTICE, RECORD, SECOND, SIGN, mail, outlook_tr


def quality(text):
    return gates.text_quality(text, title="posta.eml")


def use(mails, text, is_mail=True):
    return ingest._without_mail_noise(mails, text, quality, is_mail=is_mail)


def html(text):
    return "<br>".join(text.split("\n"))


def test_04_7_html_mail_is_cleaned_after_conversion(tmp_path):
    message = EmailMessage()
    message["Subject"], message["From"] = "Yazıcı", "Ege <ege@ornek.test>"
    message["Date"] = "Mon, 14 Dec 2026 11:40:00 +0300"
    message.set_content(
        f"<html><body><div>{html(SECOND)}</div><div>{html(SIGN)}</div><div>{html(NOTICE)}</div>"
        "<hr><div><b>Kimden:</b> Deniz &lt;deniz@ornek.test&gt;<br><b>Gönderildi:</b> 14 Aralık "
        "2026 Pazartesi 10:15<br><b>Kime:</b> Ege &lt;ege@ornek.test&gt;<br><b>Konu:</b> Yazıcı"
        f"</div><div>{html(FIRST)}</div></body></html>",
        subtype="html",
    )
    path = tmp_path / "posta.eml"
    path.write_bytes(message.as_bytes())
    result = text_formats.convert_eml(path)
    assert result.method in MAIL_METHODS
    converted = clean_markdown(result.text_md)

    alone = MailCleaner().mail(converted)
    assert "fiş basmıyor" in alone.text and "kuru bezle" in alone.text
    assert "Yetkisiz" not in alone.text and "Bilgi Sistemleri" not in alone.text
    assert alone.counts == {"signatures": 1, "notices": 1}

    mails = MailCleaner()
    use(mails, mail(FIRST))
    after = use(mails, converted)
    assert "fiş basmıyor" not in after and "kuru bezle" in after


def test_04_7_the_msg_converter_is_a_mail_converter():
    assert "extract-msg" in MAIL_METHODS


def test_04_7_a_repeated_mail_is_none_and_counted():
    mails = MailCleaner()
    body = RECORD.format(FIRST, "Kayıt yazıcı ekibine yönlendirildi.")
    assert use(mails, body, is_mail=False) == body
    assert use(mails, mail(FIRST)) is None
    assert dict(mails.counts) == {"quotes": 1}


def test_04_7_a_short_answer_is_not_lost_with_its_quote():
    """Without the quote the gate would refuse the answer: the quote stays."""
    mails = MailCleaner()
    use(mails, mail(FIRST))
    answer = mail(f"Onay.\n\n{outlook_tr(FIRST)}", subject="Y", sender="E", date="")
    assert quality(answer)[0] != "skipped"
    assert quality(mail("Onay.", subject="Y", sender="E", date=""))[0] == "skipped"
    cleaned = use(mails, answer)
    assert "Onay." in cleaned and FIRST in cleaned
    assert dict(mails.counts) == {}


def test_04_7_a_short_answer_keeps_its_quote_but_not_the_signature():
    mails = MailCleaner()
    use(mails, mail(FIRST))
    answer = mail(f"Onay.\n\n{SIGN}\n\n{outlook_tr(FIRST)}", subject="Y", sender="E", date="")
    cleaned = use(mails, answer)
    assert "Onay." in cleaned and "fiş basmıyor" in cleaned
    assert "Bilgi Sistemleri" not in cleaned and "ege@ornek.test" not in cleaned
    assert dict(mails.counts) == {"signatures": 1}


def test_04_7_a_refused_text_takes_no_copy_away():
    mails = MailCleaner()
    links = "\n".join(f"- [bağlantı {n}](https://ornek.test/{n})" for n in range(40))
    refused = f"{links}\n\n{outlook_tr(FIRST)}"
    assert quality(refused)[0] == "skipped"
    assert use(mails, refused, is_mail=False) == refused
    assert use(mails, mail(FIRST)) == mail(FIRST)
