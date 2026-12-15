"""04-7 B (FOLLOWUP-295) through the pipeline: a source's record with mails, and a masked tree.

- One message in the body, in two attachments and in a quote is searched once; a message that is
  only in a quote stays.
- A silver rebuild of all documents applies the cleaning from raw, without asking the source; the
  mask and the counts hold, and a second run gives the same.
"""

from pathlib import Path

from ffcore.knowledge import ingest_mask
from tests.integration import sources_support, test_04_6_attachment_text, test_16_1_attachments
from tests.integration.sources_support import drain, found, sync
from tests.integration.test_04_6_attachment_text import reindex, rows, source_of_issues, tree
from tests.integration.test_04a_api import create_kb, queue, settings, world
from tests.integration.test_08t_21_text_filter_mismatch import _run

__all__ = ["queue", "settings", "world"]  # fixtures used by name below

src_world = sources_support.src_world
issues = test_16_1_attachments.issues
page = test_04_6_attachment_text.page

FIRST = (
    "Merhaba,\n\nKasadaki yazıcı dün akşamdan beri fiş basmıyor ve ekranda kağıt uyarısı "
    "çıkıyor, ilkileti bu yüzden gönderildi.\n\nKağıt değiştirildi ama uyarı gitmedi, destek "
    "rica ederiz."
)
SECOND = (
    "Merhaba,\n\nYazıcı kapağının sensörü kirlenmiş olabilir, kuru bez ile silip yeniden dener "
    "misiniz? Sonuç için ikincileti bekleniyor ve kayıt o zamana kadar açık kalacak."
)
ONLY_QUOTED = (
    "Merhaba,\n\nSensör temizliği için bakım kılavuzunun dördüncü bölümü izlenmeli ve cihaz "
    "önce kapatılmalı. Yalnızalıntı olan bu ileti başka bir yerde bulunmuyor."
)
SIGN = "Saygılarımla,\nDeniz Örnek\nBilgi Sistemleri Uzmanı\nTel: +90 532 000 00 00"


def eml(body, hour, subject="Yazıcı", sender="Deniz <deniz@ornek.test>"):
    return (
        f"Subject: {subject}\nFrom: {sender}\nTo: ege@ornek.test\n"
        f"Date: Mon, 14 Dec 2026 {hour} +0300\nMIME-Version: 1.0\n"
        f'Content-Type: text/plain; charset="utf-8"\nContent-Transfer-Encoding: 8bit\n\n{body}\n'
    )


def quote(body, hour):
    return (
        f"Kimden: Deniz <deniz@ornek.test>\nGönderildi: 14 Aralık 2026 Pazartesi {hour}\n"
        f"Kime: Ege <ege@ornek.test>\nKonu: Yazıcı\n\n{body}"
    )


BODY = f"## Description\n\n{FIRST}\n\n## Comment 1 (2026-12-14)\n\nKayıt ekibe yönlendirildi."
MAILS = {
    "a-ilk.eml": eml(f"{FIRST}\n\n{SIGN}", "10:15:00"),
    "b-yanit.eml": eml(f"{SECOND}\n\n{SIGN}\n\n{quote(FIRST, '10:15')}", "11:40:00"),
    "c-son.eml": eml(
        "Temizlik yapıldı, yazıcı şimdi düzgün çalışıyor ve fiş basıyor; kayıt kapatılabilir.\n\n"
        f"{quote(ONLY_QUOTED, '12:05')}\n\n{quote(FIRST, '10:15')}",
        "13:00:00",
    ),
}


def state(pg, kb_id):
    """(chunk texts, status, counts, silver text, text before cleaning) of the one document."""
    ((doc_id, status, meta, silver),) = pg.execute(
        "SELECT id, status, metadata, silver_path FROM documents"
        " WHERE kb_id = %s AND deleted_at IS NULL",
        (kb_id,),
    ).fetchall()
    chunks = [
        text
        for (text,) in pg.execute(
            "SELECT text FROM chunks WHERE document_id = %s AND chunk_status <> 'skipped'"
            " ORDER BY ordinal",
            (doc_id,),
        ).fetchall()
    ]
    path = Path(silver)
    return (
        chunks,
        status,
        (meta.get("mail_clean_counts"), meta.get("text_filter_counts")),
        path.read_text(encoding="utf-8").split("\n---\n", 1)[1],
        path.with_suffix(".raw.md").read_text(encoding="utf-8"),
    )


def times(marker, texts):
    return sum(text.count(marker) for text in texts)


def test_04_7_2_one_message_is_indexed_once_from_a_source(src_world, issues, pg):
    w = src_world
    files = {n: (text.encode(), None, test_16_1_attachments.RECENT) for n, text in MAILS.items()}
    source = source_of_issues(w, {"OPS-1": {**page(BODY, **files), "title": "Yazıcı"}}, issues)
    first = chunks, status, (counts, _), silver, before = state(pg, w["kb"])
    assert status == "indexed"
    for marker in ("ilkileti", "ikincileti", "Yalnızalıntı"):
        assert times(marker, [silver]) == 1, marker
        assert times(marker, chunks) == 1, marker
        assert found(w, "admin", marker), marker
    assert "Bilgi Sistemleri" not in silver and "ege@ornek.test" not in silver
    assert counts == {"quotes": 3, "signatures": 1}
    # What was taken away is still beside it.
    assert times("ilkileti", [before]) >= 3 and "Bilgi Sistemleri" in before
    states = {a[0]: a[3:5] for a in next(iter(rows(pg, w["kb"]).values())).attachments}
    assert states["a-ilk.eml"] == ("skipped", "duplicate_in_document")
    assert states["b-yanit.eml"][0] == states["c-son.eml"][0] == "ok"

    # "All documents" on the silver layer: from raw, the source is not asked.
    issues.pages, issues.downloads = {}, []
    for _ in range(2):
        sync(w, source["id"], layer="silver", mode="full")
        (silver_run, *_) = drain(w)
        assert silver_run["status"] == "completed", silver_run
        assert state(pg, w["kb"]) == first
    assert issues.downloads == []


def test_04_7_5_a_masked_record_stays_masked_and_counts_stay(world, pg, settings, tmp_path):
    kb = create_kb(world, key="posta-maske")
    base = tree(tmp_path, "jira:OPS", {"OPS-1": (f"# Yazıcı\n\n{BODY}", MAILS)})
    report = _run(
        settings,
        pg,
        world,
        kb["key"],
        base,
        sources=["jira:OPS"],
        text_filter=ingest_mask.resolve("pii_regex").label.split("@", 1)[0],
    )
    assert report.statuses == {"indexed": 1}, report.lines()
    first = state(pg, kb["id"])
    chunks, _, (counts, masked), silver, before = first
    assert times("ilkileti", chunks) == times("Yalnızalıntı", chunks) == 1
    assert counts == {"quotes": 3, "signatures": 1}
    assert masked["EMAIL_ADDRESS"] > 0 and masked["TR_PHONE"] > 0
    for text in (*chunks, silver, before):
        assert "@ornek.test" not in text and "532 000" not in text
    assert "[EMAIL_ADDRESS]" in before
    for _ in range(2):
        reindex(settings, kb["id"])
        assert state(pg, kb["id"]) == first


def test_04_7_r1_the_same_mail_of_another_day_is_another_document(world, pg, settings, tmp_path):
    """The cleaning drops both mails as copies of the body; that does not make the second record
    a copy of the first one."""
    kb = create_kb(world, key="posta-kopya")
    first = MAILS["a-ilk.eml"]
    items = {
        "OPS-1": (f"# Yazıcı\n\n{BODY}", {"posta.eml": first}),
        "OPS-2": (f"# Yazıcı\n\n{BODY}", {"posta.eml": first.replace("14 Dec", "15 Dec")}),
    }
    base = tree(tmp_path, "jira:OPS", items)
    label = ingest_mask.resolve("pii_regex").label.split("@", 1)[0]
    report = _run(settings, pg, world, kb["key"], base, sources=["jira:OPS"], text_filter=label)
    assert report.statuses == {"indexed": 2}, report.lines()
    copies = pg.execute(
        "SELECT count(*) FROM documents WHERE kb_id = %s AND duplicate_of IS NOT NULL", (kb["id"],)
    ).fetchone()
    assert copies == (0,)
