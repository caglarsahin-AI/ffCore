"""04-7 B: how ingest uses the mail cleaning: real converter output, the gates, the counts."""

import asyncio
import threading
import uuid
from email.message import EmailMessage
from types import SimpleNamespace

import pytest

from ffcore.knowledge import chunking, gates, ingest
from ffcore.knowledge.convert import text_formats
from ffcore.knowledge.convert.types import ConversionResult
from ffcore.knowledge.mail_clean import MAIL_METHODS, MailCleaner
from ffcore.knowledge.normalize import clean_markdown
from tests.unit.test_04_7_language import TURKISH_PROSE, log, mixed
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


# --- A.3: what is searched of a record that Kapı 1 takes though it is mixed with a log ---


def chunks_of(text, size):
    kb = SimpleNamespace(chunk_size=size, chunk_overlap=0)
    document = SimpleNamespace(breadcrumb="KB › Kayıt")
    return ingest._chunks_for(kb, document, text, chunking.approx_tokens)


def verdicts(chunks, phrase):
    return {(c.chunk_status, c.chunk_reason) for c in chunks if phrase in c.text}


@pytest.mark.parametrize("size", [256, 512])
@pytest.mark.parametrize("turkish", TURKISH_PROSE)
def test_04_7_the_turkish_chunk_of_a_mixed_record_is_searched(turkish, size):
    chunks = chunks_of(mixed(turkish), size)
    for sentence in TURKISH_PROSE[turkish].split(". "):
        assert verdicts(chunks, sentence) == {("ok", None)}


@pytest.mark.parametrize("turkish", TURKISH_PROSE)
def test_04_7_log_chunks_under_2000_characters_stay_out(turkish):
    chunks = chunks_of(mixed(turkish), 256)
    found = verdicts(chunks, "Worker thread")
    assert ("skipped", "no_prose") in found and {status for status, _ in found} == {"skipped"}


def test_04_7_limits_of_the_chunk_gate_that_this_rule_does_not_change():
    """Kapı 2 as it is: a log chunk over 2000 characters is searched with a flag, and a short
    Turkish text packed into one chunk with a log goes with it."""
    assert ("flagged", "no_prose") in verdicts(chunks_of(mixed(3), 512), "Worker thread")
    packed = f"## Açıklama\n\n{TURKISH_PROSE[3]}\n\n## Ek bilgi\n\n{log(12)}"
    assert verdicts(chunks_of(packed, 256), "servis açılmadı") == {("skipped", "no_prose")}


# --- r1 MAJOR-1: a message that is searched before the cleaning is searched after it ---

ONE = FIRST.replace("\n\n", " ")


def record_of(body, mails, size, *, clean=True):
    """The chunks of a record as gold makes them, with or without the cleaning."""
    kb = SimpleNamespace(chunk_size=size, chunk_overlap=0)
    document = SimpleNamespace(breadcrumb="KB › Kayıt")
    cleaner, texts = MailCleaner(), []
    for n, text in enumerate([body, *mails]):
        if clean:
            text = ingest._without_mail_noise(
                cleaner,
                text,
                quality,
                is_mail=n > 0,
                searched=lambda t, **which: ingest._searched_texts(
                    kb, document, t, chunking.approx_tokens, **which
                ),
            )
        if text is not None:
            texts.append(text)
    return [c for t in texts for c in ingest._chunks_for(kb, document, t, chunking.approx_tokens)]


def is_searched(chunks, phrase):
    return any(c.chunk_status != "skipped" and phrase in c.text for c in chunks)


@pytest.mark.parametrize("size", [256, 512])
def test_04_7_r1_a_searched_message_stays_searched(size):
    """The review's 112 records: the message inside a log in the description, and attached."""
    lost, dropped = [], 0
    for before in (0, 5, 10, 15, 20, 30, 40):
        for after in (0, 10, 20, 40):
            for sep in ("\n", "\n\n"):
                head = f"{log(before)}{sep}" if before else ""
                body = RECORD.format(f"{head}{ONE}{sep}{log(after)}", "Bakılıyor.")
                was = is_searched(record_of(body, [mail(FIRST)], size, clean=False), "fiş basmıyor")
                now = record_of(body, [mail(FIRST)], size)
                assert was
                if not is_searched(now, "fiş basmıyor"):
                    lost.append((before, after, sep))
                dropped += not any("deniz@ornek.test" in c.text for c in now)
    assert lost == []
    assert dropped > 0  # a copy in a chunk that is searched still takes the attachment away


def test_04_7_r1_a_comment_packed_with_a_log_takes_no_copy_away():
    """The comment alone is fine text; its chunk is not, because the log is packed with it."""
    body = RECORD.format(log(22), ONE)
    assert gates.text_quality(ONE, title=None) == ("ok", None)
    assert not is_searched(record_of(body, [], 512), "fiş basmıyor")
    assert is_searched(record_of(body, [mail(FIRST)], 512), "fiş basmıyor")


def test_04_7_r1_a_removal_does_not_pack_a_message_with_a_log():
    """Without the quote between them the answer and the log are one chunk, which is not searched:
    the mail stays as it is."""
    answer = "Sensör silindi ve yazıcı bugün açıldı ama uyarı bir kez daha görüldü."
    filler = " ".join([SECOND.replace("\n\n", " ")] * 3)
    text = mail(f"{answer}\n\n{outlook_tr(filler)}\n\n{quoted_log()}", subject="Y", sender="E")
    for size in (64, 128, 256):
        was = is_searched(record_of(RECORD.format(filler, "x"), [text], size, clean=False), answer)
        now = is_searched(record_of(RECORD.format(filler, "x"), [text], size), answer)
        assert now or not was, size


def test_04_7_r1_a_flagged_chunk_does_not_shrink_out_of_the_search():
    """A log chunk over 2000 characters is searched with a flag. Without the signature it would be
    under that limit and refused, with the message in it."""
    prose = " ".join([SECOND.replace("\n\n", " ")] * 16)
    lines, body = log(60).split("\n"), RECORD.format("x", "y")
    for n in range(60):
        long = f"{prose}\n\n## Günlük\n\n{ONE}\n" + "\n".join(lines[:n]) + f"\n\n{SIGN}"
        was = verdicts(record_of(body, [mail(long)], 512, clean=False), "fiş basmıyor")
        if was == {("flagged", "no_prose")}:
            break
    assert was == {("flagged", "no_prose")}
    assert is_searched(record_of(body, [mail(long)], 512), "fiş basmıyor")


def test_04_7_r1_a_flagged_copy_takes_no_copy_away():
    """The log around the message is long enough to be searched, but only with a flag."""
    mails, body = MailCleaner(), RECORD.format(f"{ONE}\n{log(40)}", "Bakılıyor.")
    assert use(mails, body, is_mail=False) == body
    assert use(mails, mail(FIRST)) == mail(FIRST)
    # The same in one chunk of a text that is fine as a whole.
    prose = "\n\n".join([SECOND.replace("\n\n", " ")] * 16)
    body = RECORD.format(f"{prose}\n\n{ONE}\n{log(30)}", "Bakılıyor.")
    assert verdicts(record_of(body, [], 512), "fiş basmıyor") == {("flagged", "no_prose")}
    assert ("ok", None) in verdicts(record_of(body, [mail(FIRST)], 512), "fiş basmıyor")


def quoted_log():
    return "\n".join(f"> {line}" for line in log(12).split("\n"))


# --- r1: the wiring of the attachments ---


class FakeSession:
    async def execute(self, *_):
        pass

    async def flush(self):
        pass

    def add(self, row):
        self.rows = [*getattr(self, "rows", []), row]


def attached(tmp_path, monkeypatch, mails):
    """`_attachment_texts` over made-up mails: (texts, the texts before the cleaning, rows,
    threads the cleaning ran in)."""
    for n, text in enumerate(mails):
        (tmp_path / f"{n}.eml").write_text(text, encoding="utf-8")
    threads, real = [], ingest._without_mail_noise

    def spy(*args, **kwargs):
        threads.append(threading.current_thread())
        return real(*args, **kwargs)

    def convert(path, name, settings):
        return ConversionResult(path.read_text(encoding="utf-8"), "email-stdlib")

    monkeypatch.setattr(ingest, "_without_mail_noise", spy)
    session, originals = FakeSession(), []
    wired = ingest._attachment_texts(
        session,
        SimpleNamespace(id=uuid.uuid4()),
        [f"{n}.eml" for n in range(len(mails))],
        tmp_path,
        SimpleNamespace(text_normalize_tr=True),
        convert,
        mails=MailCleaner(),
        originals=originals,
    )
    return asyncio.run(wired), originals, session.rows, threads


def test_04_7_r1_the_cleaning_runs_outside_the_event_loop(tmp_path, monkeypatch):
    *_, threads = attached(tmp_path, monkeypatch, [mail(FIRST), mail(SECOND)])
    assert len(threads) == 2 and threading.main_thread() not in threads


def test_04_7_r1_copies_are_found_by_the_text_before_the_cleaning(tmp_path, monkeypatch):
    """MINOR-3: the same body with the same mail of another day is another document."""
    hashes = set()
    for day in ("14", "20"):
        texts, originals, rows, _ = attached(
            tmp_path,
            monkeypatch,
            [mail(FIRST), mail(f"{SECOND}\n\n{outlook_tr(FIRST)}", date=f"2026-12-{day} 12:00")],
        )
        assert [name for name, _ in originals] == ["0.eml", "1.eml"]
        assert "fiş basmıyor" in originals[1][1] and "fiş basmıyor" not in texts[1][1]
        hashes.add(ingest.document_text_hash("gövde", originals))
    assert len(hashes) == 2


def test_04_7_r1_a_dropped_mail_is_in_the_originals(tmp_path, monkeypatch):
    texts, originals, rows, _ = attached(tmp_path, monkeypatch, [mail(FIRST)] * 2)
    assert [name for name, _ in texts] == ["0.eml"]
    assert [name for name, _ in originals] == ["0.eml", "1.eml"]
    assert (rows[1].gate2_status, rows[1].gate2_reason) == ("skipped", "duplicate_in_document")
