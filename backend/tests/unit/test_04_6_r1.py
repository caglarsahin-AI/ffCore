"""04-6 r1: every record downloads its own attachment file, a missing file is recorded without
its name, the short-record rule is linear, and cleanup does not eat text after an open tag."""

import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from ffcore.knowledge import gates, ingest
from ffcore.knowledge.normalize import NORMALIZER_CONFIG_ID, clean_markdown
from ffcore.models.sources import SourceAttachment
from ffcore.sources import engine
from ffcore.sources.base import AttachmentRef


class LedgerSession:
    """The engine's ledger without a database: one item's rows, and the row an owner would be."""

    def __init__(self, rows=(), owner=None):
        self.rows, self.owner, self.added = list(rows), owner, []

    async def scalars(self, statement):
        return SimpleNamespace(all=lambda: self.rows)

    async def scalar(self, statement):
        return self.owner

    def add(self, row):
        self.added.append(row)


class OneFile:
    def __init__(self, content):
        self.content = content

    async def list_attachments(self, item, raw):
        yield AttachmentRef(
            name="form.md", size=len(self.content), modified_at=None, ref="2/form.md"
        )

    @asynccontextmanager
    async def fetch_attachment(self, item, attachment):
        async def chunks():
            yield self.content

        yield chunks()


def _sync_attachments(tmp_path, session, content):
    row = SimpleNamespace(id=uuid.uuid4(), silver_hash="eski")
    ctx = SimpleNamespace(
        settings=SimpleNamespace(attachment_min_date=None),
        driver=OneFile(content),
        source=SimpleNamespace(id=uuid.uuid4()),
        run=SimpleNamespace(mode="delta"),
    )
    names = asyncio.run(
        engine._attachments(ctx, session, row, SimpleNamespace(external_id="2"), None, tmp_path)
    )
    return names, row


def test_04_6_r1_a_same_named_file_of_another_record_is_not_borrowed(tmp_path):
    other = SourceAttachment(
        id=uuid.uuid4(), name="form.md", size=7, gate0_status="ok", raw_path="/raw/1/doc/form.md"
    )
    session = LedgerSession(owner=other)
    names, row = _sync_attachments(tmp_path, session, b"kendi 1")
    (ledger,) = session.added
    assert names == ["form.md"]  # handed to silver
    assert (ledger.shared_from, ledger.gate0_status, ledger.gate0_reason) == (None, "ok", None)
    assert (tmp_path / "doc" / "form.md").read_bytes() == b"kendi 1"
    assert ledger.raw_path == str(tmp_path / "doc" / "form.md")


def test_04_6_r1_a_borrowed_row_of_before_gets_its_own_file(tmp_path):
    owner = uuid.uuid4()
    old = SourceAttachment(
        id=uuid.uuid4(),
        name="form.md",
        size=7,
        shared_from=owner,
        raw_path="/raw/1/doc/form.md",
        gate0_status="ok",
        gate0_reason="shared_from",
    )
    names, row = _sync_attachments(tmp_path, LedgerSession([old]), b"kendi 2")
    assert names == ["form.md"] and old.shared_from is None and old.gate0_reason is None
    assert old.raw_path == str(tmp_path / "doc" / "form.md")
    assert row.silver_hash is None  # a new file under the same page bytes: silver runs again


class RowSession:
    def __init__(self):
        self.rows = []

    async def execute(self, statement):
        return None

    async def flush(self):
        return None

    def add(self, row):
        self.rows.append(row)


def test_04_6_r1_a_missing_file_is_recorded_and_its_name_is_not_logged(tmp_path, caplog):
    (tmp_path / "ikinci.md").write_text("Bu belge için bir deneme metni yazıldı.", "utf-8")
    session = RowSession()
    document = SimpleNamespace(id=uuid.uuid4())
    settings = SimpleNamespace(text_normalize_tr=False, convert_timeout_seconds=30)
    with caplog.at_level(logging.INFO):
        asyncio.run(
            ingest._attachment_texts(
                session,
                document,
                ["Zehra_Ak_izin.md", "ikinci.md"],
                tmp_path,
                settings,
                ingest.convert_inline,
                personnel_data=True,
            )
        )
    assert [(r.filename, r.gate0_status, r.gate0_reason) for r in session.rows] == [
        ("Ek 1", "skipped", "file_missing"),
        ("Ek 2", "ok", None),
    ]
    assert "file_missing" in caplog.text
    assert "Zehra" not in caplog.text and str(tmp_path) not in caplog.text


def test_04_6_r1_the_gates_stay_linear_on_a_long_text_of_short_lines():
    # No function word and no verb: every line is looked at by both gates (5 MB).
    text = "Terminal Mağaza Çankaya\n" * 210_000
    assert len(text.encode()) > 5_000_000
    started = time.process_time()
    gates.gate1(text, title="T")
    gates.document_quality(text, title="T", has_attachment_text=False)
    assert time.process_time() - started < 30


@pytest.mark.parametrize(
    "text",
    [
        "fiyat <p sonra gelen metin 5 > 3 ve devamı",
        "eşik <a ile\nikinci satır\nüçüncü satır > son",
        'bozuk <a href="x metin devam ediyor > son',
        "a <s b> c",
        # r2: a valid attribute before the open end does not make the rest a tag.
        'bağlantı <a href="x" sonra gelen metin 5 > 3',
        'bağlantı <a href="x metin "alıntı" devam ediyor > son',
        'bağlantı <a title="x < 5\nikinci satır" > son',
    ],
)
def test_04_6_r1_an_open_tag_does_not_remove_the_text_after_it(text):
    assert clean_markdown(text) == text


def test_04_6_r1_real_tags_are_still_removed():
    html = (
        "<div class=\"a\" style='width:4px'>bir</div><br/><br clear=all>"
        '<td nowrap width=40>iki</td><input type="checkbox" checked disabled>'
        '<a\n  href="https://x.example.test/?a=1&b=2"\n>üç</a ><p>dört</P><hr />'
    )
    assert clean_markdown(html).split() == ["bir", "iki", "üç", "dört"]
    # The id stays: another one would stop search in every knowledge base until a full rebuild.
    assert NORMALIZER_CONFIG_ID == "format-v1"


@pytest.mark.parametrize(
    "tag",
    [
        "<table border>",
        '<a href="https://x.example.test/f.pdf" download>',
        "<span data-x>",
        '<span aria-hidden data-row-id class="a">',
        '<script async src="https://x.example.test/a.js">',
        '<img alt="a < b" src="b.png">',
        "<img alt='a > b' src=b.png />",
        '<div style="width: 4px;\n  color: red">',
        '<iframe allowfullscreen loading="lazy">',
    ],
)
def test_04_6_r2_valid_tags_with_bare_or_quoted_attributes_are_removed(tag):
    assert clean_markdown(f"bir {tag} iki").split() == ["bir", "iki"]


def test_04_6_r1_cleanup_is_linear_on_open_tags():
    started = time.process_time()
    clean_markdown("<p " * 200_000)
    clean_markdown("<p" + " " * 200_000)
    clean_markdown("<a " + "x=y" * 200_000)
    clean_markdown("<a " + "x=y " * 200_000)
    # r2: brackets inside quotes, quotes that never close, bare names
    clean_markdown('<a x="<' * 100_000)
    clean_markdown("<a x='<\" " * 100_000)
    clean_markdown("<a " + 'x="<>" ' * 100_000)
    clean_markdown("<a " + "data-x " * 100_000)
    clean_markdown("<a " + "data-" * 100_000)
    clean_markdown('<a x="' + "< " * 200_000)
    assert time.process_time() - started < 20
