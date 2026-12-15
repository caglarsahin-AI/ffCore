"""04-6: a record whose own text is too weak is judged by its attachments' text, two records with
the same body and other attachments are not copies, and a reindex knows which attachments belong
to a document. Pure rules; the whole pipeline is in tests/integration/test_04_6_attachment_text.py.
"""

import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from ffcore.api.knowledge import _attachments_out
from ffcore.knowledge import gates, ingest, raw_staging
from ffcore.knowledge.store import current_attachments, text_hash

PROSE = (
    "Bu talep, personelin raporlama uygulamasına erişebilmesi için açıldı ve bir gün içinde "
    "değerlendirildi. Yetki rolü tanımlandı, erişim test ortamında doğrulandı ve sonuç kayda "
    "yazıldı. Talep, kullanıcı onayından sonra kapatıldı."
)
# No function word of either language: the shape of the PRSIM records the gate dropped.
NO_PROSE = "Özet Yetki Talebi Sistem Raporlama Öncelik Orta Durum Kapalı Bileşen Yetkilendirme " * 3
LINKS = "\n".join(f"[kayıt {n}](https://wiki.example.test/{n})" for n in range(40))
CODE = "\n".join(f"import modul_{n}" for n in range(40))


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (NO_PROSE, "no_prose"),
        ("kısa not", "too_short"),
        ("Başlık", "title_only"),
        ("", "empty"),
        (LINKS, "boilerplate"),
        (CODE, "code_heavy"),
    ],
)
def test_04_6_weak_body_is_flagged_with_its_reason_when_an_attachment_has_text(body, reason):
    weak = gates.document_quality(body, title="Başlık", has_attachment_text=False)
    assert weak == ("skipped", reason)  # without a usable attachment: as before
    judged = gates.document_quality(body, title="Başlık", has_attachment_text=True)
    assert judged == ("flagged", reason)
    assert gates.combine(("ok", None), judged) == ("flagged", reason)


def test_04_6_a_good_body_does_not_change_with_an_attachment():
    for has_text in (False, True):
        verdict = gates.document_quality(PROSE, title="T", has_attachment_text=has_text)
        assert verdict == ("ok", None)


def test_04_6_document_hash_sees_the_attachments_and_stays_the_same_without_them():
    assert ingest.document_text_hash(PROSE, []) == text_hash(PROSE)
    one = ingest.document_text_hash(PROSE, [("a.md", "birinci ek")])
    two = ingest.document_text_hash(PROSE, [("a.md", "ikinci ek")])
    assert len({text_hash(PROSE), one, two}) == 3
    # The name and the order are not content: the same attachments are the same record.
    pair = [("a.md", "birinci ek"), ("b.md", "ikinci ek")]
    renamed = [("Ek 1", "ikinci ek"), ("Ek 2", "birinci ek")]
    assert ingest.document_text_hash("", pair) == ingest.document_text_hash("", renamed)
    # Where one text ends and the next begins counts.
    assert ingest.document_text_hash("", [("a", "xy"), ("b", "z")]) != ingest.document_text_hash(
        "", [("a", "x"), ("b", "yz")]
    )


def test_04_6_chunks_of_an_empty_body_carry_the_attachment_breadcrumb():
    kb = SimpleNamespace(chunk_size=400, chunk_overlap=0)
    document = SimpleNamespace(breadcrumb="KB › OPS-1")
    # Over 60 characters a heading is not a breadcrumb part, the name of an attachment is.
    name = "yetki talebi ekran görüntüsü açıklaması ve onay yazışması aralık ikinci sürüm.msg"
    silver = f"\n\n# Ek: {name}\n\n{PROSE}".strip()  # read_silver strips the file's text
    chunks = ingest._chunks_for(kb, document, silver, lambda text: len(text) // 4)
    assert [c.breadcrumb for c in chunks] == [f"KB › OPS-1 › Ek: {name}"]
    assert "# Ek: " not in chunks[0].text


def _sidecar(path, **meta):
    path.write_text("gövde", encoding="utf-8")
    meta = {"source": "jira:OPS", "source_item_id": "jira:1", **meta}
    path.with_name(path.name + ".meta.json").write_text(json.dumps(meta), encoding="utf-8")


def test_04_6_the_staging_meta_gives_the_attachments_in_their_order(tmp_path):
    page = tmp_path / "1.md"
    page.write_text("gövde", encoding="utf-8")
    assert raw_staging.listed_attachments(page) is None  # no meta: the caller asks elsewhere
    _sidecar(page, attachments=["b.md", "a.md"])
    assert raw_staging.listed_attachments(page) == ["b.md", "a.md"]
    _sidecar(page)
    assert raw_staging.listed_attachments(page) == []
    for bad in (["../a.md"], ["alt/a.md"], "a.md", [1]):
        _sidecar(page, attachments=bad)
        with pytest.raises(raw_staging.StagingError) as refused:
            raw_staging.listed_attachments(page)
        assert refused.value.code == "path_outside_base"


OLD = datetime(2026, 12, 1, tzinfo=UTC)


def _row(filename, created_at=OLD, raw_path=None, **over):
    values = {
        "filename": filename,
        "created_at": created_at,
        "size": 10,
        "raw_path": raw_path or f"/data/{filename}",
        "convert_engine": "markdown",
        "gate0_status": "ok",
        "gate0_reason": None,
        "gate2_status": "ok",
        "gate2_reason": None,
    }
    return SimpleNamespace(**{**values, **over})


def test_04_6_only_the_rows_of_the_last_run_count_in_numeric_order():
    # Before 04-6 every run added its rows again: the newest transaction is the current set.
    rows = [
        _row("Ek 10"),
        _row("Ek 2"),
        _row("Ek 1"),
        _row("eski.md", created_at=OLD - timedelta(days=1)),
    ]
    assert [r.filename for r in current_attachments(rows)] == ["Ek 1", "Ek 2", "Ek 10"]
    assert current_attachments([]) == []


def _document(source="jira:OPS", filename="ops/OPS-1.md"):
    return SimpleNamespace(id=uuid.uuid4(), filename=filename, meta={"source": source})


def test_04_6_api_shows_name_converter_and_gates_never_the_path():
    row = _row(
        "mail.msg",
        raw_path="/data/storage/raw/p/k/mail.msg",
        gate2_status="skipped",
        gate2_reason="no_prose",
    )
    (out,) = _attachments_out(_document(), [row])
    assert out.model_dump(mode="json") == {
        "name": "mail.msg",
        "size": 10,
        "convert_engine": "markdown",
        "gate0": {"status": "ok", "reason": None},
        "gate2": {"status": "skipped", "reason": "no_prose"},
    }


@pytest.mark.parametrize(
    "document",
    [_document("jira:PRSIM", "prsim/PRSIM-2.md"), _document("confluence:HR", "PRSIM-ARSIV/1.md")],
)
def test_04_6_api_never_shows_a_real_name_of_personnel_data(document):
    # A row written before 08 full 1b r1 still holds the file name.
    rows = [_row("Ayşe_Demir_izin.txt"), _row("Bora_Can.msg")]
    assert [a.name for a in _attachments_out(document, rows)] == ["Ek 1", "Ek 2"]
    rows = [_row("Ek 2"), _row("Ek 10")]
    assert [a.name for a in _attachments_out(document, rows)] == ["Ek 2", "Ek 10"]
