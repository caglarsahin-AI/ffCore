"""04-9: content that went missing without a word: files after a tired converter process
(FOLLOWUP-311), tables (312) and compressed draw.io diagrams (313)."""

import asyncio
import base64
import time
import urllib.parse
import uuid
import zlib
from types import SimpleNamespace

import pytest

from ffcore.core.config import Settings
from ffcore.knowledge import gates, ingest
from ffcore.knowledge.chunking import ChunkSettings, approx_tokens, chunk_markdown
from ffcore.knowledge.convert import pipeline
from ffcore.knowledge.convert.types import CONVERTED, ERROR, TIMEOUT, ConversionResult, failed
from ffcore.knowledge.convert.workers import BoundedPool, Limits, PersistentPool

TARGET = "tests.unit._convert_targets_memory:target"
SETTINGS = ChunkSettings(400, 600)

# --- FOLLOWUP-311: the converter process ---


@pytest.fixture
def pool():
    pool = PersistentPool(60, "t049", TARGET, Limits(memory_mb=2048), start_timeout=120)
    yield pool
    pool.close()


def runs(tmp_path):
    return [line.split() for line in (tmp_path / "log").read_text().splitlines()]


@pytest.mark.parametrize("name", ["needs", "caught"])
def test_04_9_a_file_does_not_pay_for_the_files_before_it(pool, tmp_path, name):
    assert pool.convert(tmp_path / "fills").status == CONVERTED
    result = pool.convert(tmp_path / name)
    assert result.status == CONVERTED, result
    processes = [pid for _, pid in runs(tmp_path)]
    assert processes[0] != processes[-1]


def test_04_9_a_file_that_kills_a_used_process_gets_a_fresh_one(pool, tmp_path):
    assert pool.convert(tmp_path / "fine").status == CONVERTED
    assert pool.convert(tmp_path / "tired").status == CONVERTED
    assert [name for name, _ in runs(tmp_path)] == ["fine", "tired", "tired"]


@pytest.mark.parametrize(
    ("name", "code"), [("hog", "convert_memory_limit"), ("dies", "worker_died")]
)
def test_04_9_the_files_own_fault_is_tried_once_more_at_most(pool, tmp_path, name, code):
    first = pool.convert(tmp_path / name)  # the first file of a process: no second try
    assert (first.status, first.error_code) == (ERROR, code)
    assert len(runs(tmp_path)) == 1
    assert pool.convert(tmp_path / "fine").status == CONVERTED
    again = pool.convert(tmp_path / name)
    assert (again.status, again.error_code) == (ERROR, code)
    assert [n for n, _ in runs(tmp_path)] == [name, "fine", name, name]
    assert pool.convert(tmp_path / "fine").status == CONVERTED


def test_04_9_a_broken_file_is_not_tried_again_and_keeps_the_process(pool, tmp_path):
    assert pool.convert(tmp_path / "fine").status == CONVERTED
    assert pool.convert(tmp_path / "broken").error_code == "convert_failed"
    assert pool.convert(tmp_path / "fine2").status == CONVERTED
    assert len({pid for _, pid in runs(tmp_path)}) == 1 and len(runs(tmp_path)) == 3


def test_04_9_both_tries_share_the_time_of_the_file(tmp_path):
    """Else two tries of one file could pass the limit of the whole document (ITEM_TIMEOUT_S)."""
    pool = PersistentPool(5, "t049c", TARGET, Limits(memory_mb=2048), start_timeout=120)
    try:
        assert pool.convert(tmp_path / "fine").status == CONVERTED
        result = pool.convert(tmp_path / "slow-tired")  # 3 s, then 3 s again
        assert result.status == TIMEOUT, result
        assert len(runs(tmp_path)) == 3
    finally:
        pool.close()


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (failed("worker", "convert_memory_limit", "x"), "convert_memory_limit"),
        (failed("worker", "worker_died", "x"), "worker_died"),
        (ConversionResult("", "worker", status=ERROR), "error"),
        (ConversionResult("", "worker", status=TIMEOUT, error_code="convert_timeout"), "timeout"),
        (ConversionResult("", "docling", status="skipped_empty"), "skipped_empty"),
    ],
)
def test_04_9_an_attachment_says_why_it_was_not_read(tmp_path, result, reason):
    (tmp_path / "ek.txt").write_text("metin", encoding="utf-8")
    rows = []

    class Session:
        add = staticmethod(rows.append)

        async def execute(self, *args):
            return None

        async def flush(self):
            return None

    texts = asyncio.run(
        ingest._attachment_texts(
            Session(),
            SimpleNamespace(id=uuid.uuid4()),
            ["ek.txt"],
            tmp_path,
            SimpleNamespace(text_normalize_tr=False),
            lambda path, name, settings: result,
        )
    )
    assert texts == []
    assert [(r.gate2_status, r.gate2_reason) for r in rows] == [("skipped", reason)]


def test_04_9_the_command_line_pool_follows_the_same_rule(tmp_path):
    results = {}
    BoundedPool(1, 60, "t049b", TARGET, Limits(memory_mb=2048), start_timeout=120).run(
        [tmp_path / "fills", tmp_path / "needs"],
        on_start=lambda p: None,
        on_result=lambda p, r, s: results.__setitem__(p.name, r.status),
    )
    assert results == {"fills": CONVERTED, "needs": CONVERTED}


def test_04_9_the_default_leaves_room_for_the_address_space_of_the_models():
    assert Settings.model_fields["convert_memory_limit_mb"].default == 32768


# --- FOLLOWUP-312: tables ---

WORDS = (
    "bağlantı süre sınır kuyruk parola oturum sunucu yazıcı terminal rapor şube kasa fatura "
    "müşteri kayıt onay imza yedek disk ağ"
).split()


def table(rows, head="| Parametre | Açıklama | Tip |\n|---|---|---|\n"):
    return head + "\n".join(
        f"| {WORDS[n % 20]}_{n} | {WORDS[(n * 7 + 3) % 20]} {WORDS[(n * 3 + 1) % 20]} ayarı "
        f"| tamsayı |"
        for n in range(rows)
    )


def both(text):
    return (
        gates.document_quality(text, title="Sayfa", has_attachment_text=False),
        gates.text_quality(text, title=None),
    )


@pytest.mark.parametrize("rows", [6, 24, 200])
def test_04_9_a_reference_table_stays(rows):
    assert both(table(rows)) == (("flagged", "no_prose"),) * 2


def test_04_9_a_table_of_sentences_is_ordinary_text():
    row = "| Başvuru yazılı yapılır ve kayıt altına alınır. | Yanıt için {} gün beklenir. |"
    text = "| Adım | Açıklama |\n|---|---|\n" + "\n".join(row.format(n) for n in range(12))
    assert both(text) == (("ok", None),) * 2


LOG_ROWS = "\n".join(
    f"| 2026-12-01 10:00:{n:02d} | ERROR | {WORDS[n % 20]} {WORDS[(n * 3) % 20]} servisi |"
    for n in range(20)
)
STAY_OUT = {
    "links in a table": "| Sayfa |\n|---|\n"
    + "\n".join(f"| [{w} {w}lar](https://wiki.example.test/{w}) |" for w in WORDS),
    "link columns": "| Sayfa | Üst sayfa |\n|---|---|\n"
    + "\n".join(f"| [{w}](https://wiki.example.test/{w}) | https://x.test/{w} |" for w in WORDS),
    "log in a table": "| Zaman | Düzey | İleti |\n|---|---|---|\n" + LOG_ROWS,
    "numbers": "| Kasa | Tutar | Adet | Kod |\n|---|---|---|---|\n"
    + "\n".join(f"| {w} | 1{n:05d},50 | {n}00 | 4111{n:06d} |" for n, w in enumerate(WORDS)),
    "two rows": "| Ad | Telefon |\n|---|---|\n| " + " ".join(WORDS) + " | yok |",
    "the same row again": "| Kod | Durum |\n|---|---|\n" + "| yazıcı kurulumu | kapalı |\n" * 20,
}


@pytest.mark.parametrize("name", STAY_OUT)
def test_04_9_what_is_no_reference_table_stays_out(name):
    for verdict in both(STAY_OUT[name]):
        assert verdict[0] == "skipped" and verdict[1] in {"boilerplate", "no_prose"}, verdict


def test_04_9_a_page_of_links_around_a_table_is_judged_line_by_line():
    links = "\n".join(f"- [{w}](https://wiki.example.test/{w})" for w in WORDS * 3)
    assert both(f"{links}\n\n{table(8)}")[0] == ("skipped", "boilerplate")


@pytest.mark.parametrize("rows", [60, 61, 75, 200])
def test_04_9_a_long_table_is_cut_between_rows_with_its_header(rows):
    text = f"# Ayarlar\n\nParametre listesi:\n{table(rows)}"
    chunks = chunk_markdown(text, breadcrumb="Belge", settings=SETTINGS)
    assert len(chunks) > 1
    found = []
    for chunk in chunks:
        assert chunk.tokens <= SETTINGS.max_tokens
        assert "| Parametre | Açıklama | Tip |\n|---|---|---|\n" in chunk.body
        lines = [ln for ln in chunk.body.splitlines() if "_" in ln]
        assert all(ln.startswith("| ") and ln.endswith("tamsayı |") for ln in lines)
        found += lines
        assert gates.text_quality(chunk.body, title=None)[0] != "skipped", chunk.body
    assert found == table(rows).splitlines()[2:]  # every row once, in order
    assert chunks[0].body.startswith("Parametre listesi:")


def test_04_9_a_row_longer_than_a_chunk_is_still_cut():
    text = "| Alan | Metin |\n|---|---|\n| uzun | " + "sözcük " * 3000 + "|\n" + table(5, "")
    chunks = chunk_markdown(text, breadcrumb="B", settings=SETTINGS)
    assert all(c.tokens <= SETTINGS.max_tokens for c in chunks)
    assert sum(c.body.count("sözcük") for c in chunks) == 3000


def test_04_9_a_wide_header_is_not_repeated():
    head = "| " + " | ".join(f"{w} sütun başlığı {n}" for n, w in enumerate(WORDS * 3)) + " |\n"
    text = head + "|" + "---|" * 60 + "\n" + table(80, "")
    chunks = chunk_markdown(text, breadcrumb="B", settings=SETTINGS)
    assert sum("sütun başlığı 0" in c.body for c in chunks) == 1
    assert all(c.tokens <= SETTINGS.max_tokens for c in chunks)


def test_04_9_text_without_a_table_is_cut_as_before():
    long = "Cihaz kurulumu tamamlandı ve\nkayıt kapatıldı. " * 200
    pieces = [c.body for c in chunk_markdown(long, breadcrumb="B", settings=SETTINGS)]
    assert " ".join(" ".join(pieces).split()) == " ".join(long.split())
    assert all(approx_tokens(p) > 300 for p in pieces[:-1])


# --- FOLLOWUP-313: draw.io ---

LABELS = (
    "Başvuru alındı mı?;Kredi kontrolü;Müşteri Temsilcisi;Onay süreci;Red bildirimi;"
    "Sözleşme hazırlama;Arşiv;Skor servisi;POS kurulumu;Saha ekibi;Aktivasyon"
).split(";")


def drawio(tmp_path, *, encoded=True, attribute="value"):
    cells = "".join(f'<mxCell id="{n}" {attribute}="{w}"/>' for n, w in enumerate(LABELS))
    xml = f"<mxGraphModel><root>{cells}</root></mxGraphModel>"
    if encoded:  # what draw.io does: encodeURIComponent, raw deflate, base64
        xml = urllib.parse.quote(xml, safe="!~*'()")
    deflate = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = base64.b64encode(deflate.compress(xml.encode()) + deflate.flush()).decode()
    path = tmp_path / "akis.drawio"
    path.write_text(f'<mxfile><diagram name="S">{packed}</diagram></mxfile>', encoding="utf-8")
    return pipeline.convert_one(path, time.time() + 60)


@pytest.mark.parametrize("attribute", ["value", "label"])
@pytest.mark.parametrize("encoded", [True, False])
def test_04_9_a_compressed_diagram_is_read_and_searched(tmp_path, encoded, attribute):
    result = drawio(tmp_path, encoded=encoded, attribute=attribute)
    assert result.status == CONVERTED, result
    for label in LABELS:
        assert f"| {label} |" in result.text_md
    assert gates.text_quality(result.text_md, title="akis.drawio")[0] != "skipped"
    for chunk in chunk_markdown(result.text_md, breadcrumb="B", settings=SETTINGS):
        assert gates.text_quality(chunk.body, title=None)[0] != "skipped"


def test_04_9_a_label_is_one_cell(tmp_path):
    path = tmp_path / "a.drawio"
    path.write_text(
        '<mxfile><diagram><mxGraphModel><root><mxCell value="Onay&lt;br&gt;süreci"/>'
        '<mxCell value="Evet | Hayır"/><mxCell value="&lt;b&gt;Kredi&lt;/b&gt; kartı&#10;iptali"/>'
        "</root></mxGraphModel></diagram></mxfile>",
        encoding="utf-8",
    )
    text = pipeline.convert_one(path, time.time() + 60).text_md
    assert "| Onay süreci |" in text and "| Kredi kartı iptali |" in text
    assert "| Evet / Hayır |" in text
