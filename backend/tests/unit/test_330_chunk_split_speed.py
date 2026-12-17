"""FOLLOWUP-330: `_split_words` finds each cut by a search instead of counting the whole gathered
text again for every word, and a document's texts are cut once per text and breadcrumb while the
document is processed. The chunks stay exactly the ones the old code made: the old `_split_words`
is kept here as the reference and both run on real-like and made-up texts under several counters.
The real bge-m3 tokenizer runs the same comparison in tests/models/test_330_chunk_split_models.py.
"""

import random
from types import SimpleNamespace

import pytest

from ffcore.knowledge import chunking
from ffcore.knowledge.chunking import (
    ChunkingError,
    ChunkMemo,
    ChunkSettings,
    _split_word,
    approx_tokens,
    chunk_markdown,
)


def reference_split_words(text: str, max_tokens: int, count=approx_tokens) -> list[str]:
    """`_split_words` as it was before FOLLOWUP-330, word for word."""
    if count(text) <= max_tokens:
        return [text]
    out: list[str] = []
    current: list[str] = []
    for word in text.split():
        for piece in _split_word(word, max_tokens, count):
            if current and count(" ".join([*current, piece])) > max_tokens:
                out.append(" ".join(current))
                current = []
            current.append(piece)
    if current:
        out.append(" ".join(current))
    return out


def per_char(text: str) -> int:
    return len(text)


def per_byte_pair(text: str) -> int:
    return len(text.encode("utf-8")) // 2


def bpe_like(text: str) -> int:
    """Nonlinear but never smaller for a longer text: bytes and words both weigh."""
    data = text.encode("utf-8")
    return len(data) * 10 // 37 + len(text.split()) // 3 + data.count(b"\xe2")


COUNTERS = {
    "approx": approx_tokens,
    "per_char": per_char,
    "per_byte_pair": per_byte_pair,
    "bpe_like": bpe_like,
}

TR = (
    "Müşteri ödeme talimatını şubeye iletti ve işlem aynı gün içinde onaylandı. "
    "Kart limitinin artırılması için gelir belgesi istenir; belge eksikse başvuru bekletilir. "
    "Sözleşmenin feshi halinde taraflar otuz gün önceden yazılı bildirim yapar! "
    "Uzlaşma dosyası gün sonunda üretilir mi? Evet, saat 23:00'te çalışan iş üretir… "
)
EN = (
    "The settlement file is produced at the end of the day. A failed batch is retried twice, "
    "then the operations team is paged. Card tokens never leave the vault; the gateway sees "
    "only a reference. Does the report include refunds? Yes, as negative lines. "
)


def _words(rng: random.Random, n: int, alphabet: str, low: int = 1, high: int = 12) -> str:
    return " ".join(
        "".join(rng.choice(alphabet) for _ in range(rng.randint(low, high))) for _ in range(n)
    )


def samples() -> dict[str, str]:
    rng = random.Random(330)
    letters = "abcçdefgğhıijklmnoöprsştuüvyz"
    prose = "\n\n".join(
        f"## Bölüm {n}\n\n" + " ".join(rng.choice([TR, EN]) for _ in range(rng.randint(1, 9)))
        for n in range(1, 40)
    )
    header = "| Kod | Açıklama | Tutar | Durum |\n|-----|----------|------:|-------|"
    rows = "\n".join(
        f"| K{n:04d} | {_words(rng, rng.randint(2, 30), letters)} | {rng.randint(1, 99999)},00 "
        f"| {rng.choice(['açık', 'kapalı', 'iptal'])} |"
        for n in range(600)
    )
    table = f"Ücret tablosu:\n{header}\n{rows}\nNot: tutarlar TL'dir."
    log = "\n".join(
        f"2026-12-17 10:{n // 60 % 60:02d}:{n % 60:02d},{n % 1000:03d} "
        f"{rng.choice(['INFO', 'WARN', 'ERROR'])} worker.ingest job={rng.getrandbits(64):x} "
        f"document={rng.getrandbits(128):032x} step={rng.choice(['convert', 'embed'])} "
        f"seconds={rng.random() * 9:.3f}"
        for n in range(1500)
    )
    no_punctuation = _words(rng, 16000, letters, 2, 10)
    mail = "\n\n".join(
        f"From: Ayşe Yılmaz <ayse{n}@ornek.com.tr>\nSent: 17 Aralık 2026 10:{n:02d}\n"
        f"To: Operasyon <ops@ornek.com.tr>\nSubject: RE: Uzlaşma farkı #{n}\n\n"
        + rng.choice([TR, EN])
        + "\n\n"
        + "\n".join("> " + line for line in (TR + EN).split(". "))
        + "\n\nSaygılarımla,\nAyşe\n\u200b\u00ad"
        for n in range(60)
    )
    multilingual = " ".join(
        rng.choice(
            [
                "支付结算文件在日终生成，失败的批次会重试两次。",
                "決済ファイルは日次で生成されます。",
                "تتم تسوية الملف في نهاية اليوم",
                "Η πληρωμή εγκρίθηκε σήμερα",
                "Платёж подтверждён сегодня",
                "결제 파일은 하루가 끝날 때 생성됩니다",
                "😀🚀💳✅",
                TR,
            ]
        )
        for _ in range(900)
    )
    long_words = " ".join(
        rng.choice(
            [
                "".join(
                    rng.choice("ABCDEFabcdef0123456789+/") for _ in range(rng.randint(50, 9000))
                ),
                "https://ornek.com.tr/" + "/".join(_words(rng, 40, letters).split()),
                "中" * rng.randint(100, 3000),
                "😀" * rng.randint(10, 900),
                _words(rng, 30, letters),
            ]
        )
        for _ in range(120)
    )
    exotic = _words(rng, 9000, letters + "\u200b\u200c\u200d\u00ad\ufeff\u0301\u00b4.,!?", 1, 9)
    articles = "\n\n".join(
        f"Madde {n} - Başlık {n} {n}.1 " + " ".join(TR for _ in range(rng.randint(1, 6)))
        for n in range(1, 30)
    )
    pages = "\n\n".join(f"<!-- page: {n} -->\n\n{EN * rng.randint(1, 12)}" for n in range(1, 30))
    return {
        "prose": prose,
        "table": table,
        "log": log,
        "no_punctuation": no_punctuation,
        "mail_thread": mail,
        "multilingual": multilingual,
        "long_words": long_words,
        "exotic_characters": exotic,
        "articles": articles,
        "pages": pages,
    }


SAMPLES = samples()


def _chunks(body, breadcrumb, settings):
    try:
        return [
            (c.ordinal, c.breadcrumb, c.body, c.page, c.section_path, c.tokens)
            for c in chunk_markdown(body, breadcrumb=breadcrumb, settings=settings)
        ]
    except ChunkingError as exc:
        return ("error", exc.code, str(exc))


@pytest.mark.parametrize("name", sorted(SAMPLES))
@pytest.mark.parametrize("counter", sorted(COUNTERS))
@pytest.mark.parametrize("size", [400, 60, 12])
def test_330_chunks_equal_the_old_split(monkeypatch, name, counter, size):
    settings = ChunkSettings.from_kb(size, 0, COUNTERS[counter])
    crumb = "Kılavuz › Ödemeler"
    new = _chunks(SAMPLES[name], crumb, settings)
    monkeypatch.setattr(chunking, "_split_words", reference_split_words)
    old = _chunks(SAMPLES[name], crumb, settings)
    assert new == old


@pytest.mark.parametrize("counter", sorted(COUNTERS))
def test_330_split_words_equals_the_old_one_on_random_texts(counter):
    count = COUNTERS[counter]
    rng = random.Random(f"330-{counter}")
    alphabet = "abcçğıöşü XYZ0123456789.,;中😀\u200b\u00ad\u0301\n\t"
    for _ in range(300):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 3000)))
        max_tokens = rng.choice([1, 2, 3, 5, 8, 20, 50, 200, 600])
        try:
            old = reference_split_words(text, max_tokens, count)
        except ChunkingError as exc:
            with pytest.raises(ChunkingError) as raised:
                chunking._split_words(text, max_tokens, count)
            assert raised.value.code == exc.code
            continue
        assert chunking._split_words(text, max_tokens, count) == old, (text[:60], max_tokens)


def test_330_long_text_without_punctuation_counts_a_few_times_per_chunk():
    """The old split counted the gathered text again for every word: 16 000 words, each with a
    count of up to a chunk's length, some 400 times the text. The search counts a few chunk
    lengths per chunk, and each word once by itself (`_split_word`)."""
    counted_chars = 0

    def counted(text: str) -> int:
        nonlocal counted_chars
        counted_chars += len(text)
        return approx_tokens(text)

    text = SAMPLES["no_punctuation"]
    pieces = chunking._split_words(text, 600, counted)
    assert pieces == reference_split_words(text, 600, approx_tokens)
    assert counted_chars < 8 * len(text), (counted_chars / len(text), len(pieces))


def test_330_memo_cuts_the_same_text_and_breadcrumb_once():
    calls = 0

    def counted(text: str) -> int:
        nonlocal calls
        calls += 1
        return approx_tokens(text)

    settings = ChunkSettings.from_kb(60, 0, counted)
    memo = ChunkMemo(settings)
    body = SAMPLES["mail_thread"]
    first = memo.chunks(body, "Posta")
    assert first == chunk_markdown(body, breadcrumb="Posta", settings=settings)
    calls = 0
    assert memo.chunks(body, "Posta") == first
    assert calls == 0
    # Another breadcrumb is another cut (the limit holds breadcrumb and body together).
    assert memo.chunks(body, "Posta › Ek: a.pdf") == chunk_markdown(
        body, breadcrumb="Posta › Ek: a.pdf", settings=settings
    )
    assert calls > 0


def test_330_memo_keeps_no_chunks_of_a_text_that_cannot_be_cut():
    settings = ChunkSettings.from_kb(400, 0, approx_tokens)
    memo = ChunkMemo(settings)
    crumb = "x" * 4000
    for _ in range(2):
        with pytest.raises(ChunkingError) as raised:
            memo.chunks("body " * 2000, crumb)
        assert raised.value.code == "chunk_breadcrumb_too_long"


def test_330_searched_texts_of_one_document_are_cut_once():
    """The mail cleaning asks for the searched chunks of the same text several times (04-7 r1);
    with the document's memo the text is cut once, and the chunks are the ones without it."""
    from ffcore.knowledge import ingest

    calls = 0

    def counted(text: str) -> int:
        nonlocal calls
        calls += 1
        return approx_tokens(text)

    kb = SimpleNamespace(chunk_size=60, chunk_overlap=0)
    document = SimpleNamespace(breadcrumb="Kutu › Uzlaşma")
    memo = ChunkMemo(ChunkSettings.from_kb(kb.chunk_size, kb.chunk_overlap, counted))
    text = SAMPLES["mail_thread"]
    plain = ingest._searched_texts(kb, document, text, counted)
    attached = ingest._searched_texts(kb, document, text, counted, attachment="a.eml")
    assert ingest._searched_texts(kb, document, text, counted, memo=memo) == plain
    assert ingest._searched_texts(kb, document, text, counted, attachment="a.eml", memo=memo) == (
        attached
    )
    calls = 0
    assert ingest._searched_texts(kb, document, text, counted, memo=memo) == plain
    assert ingest._searched_texts(kb, document, text, counted, good=True, memo=memo) == (
        ingest._searched_texts(kb, document, text, approx_tokens, good=True)
    )
    assert ingest._searched_texts(kb, document, text, counted, attachment="a.eml", memo=memo) == (
        attached
    )
    assert calls == 0


def test_330_a_counter_with_many_counts_the_words_in_one_call(monkeypatch):
    """The tokenizer has a fixed cost per call; `count.many` counts a list in one call with the
    same numbers. The words of a split are counted so, and the chunks stay the same."""
    singles = batches = 0

    def counted(text: str) -> int:
        nonlocal singles
        singles += 1
        return bpe_like(text)

    def many(texts: list[str]) -> list[int]:
        nonlocal batches
        batches += 1
        return [bpe_like(t) for t in texts]

    counted.many = many
    text = SAMPLES["no_punctuation"]
    assert chunking._split_words(text, 600, counted) == reference_split_words(text, 600, bpe_like)
    assert batches == 1
    assert singles < len(text.split()) / 20, singles
    settings = ChunkSettings.from_kb(60, 0, counted)
    for name in ("long_words", "exotic_characters", "log"):
        new = _chunks(SAMPLES[name], "Kılavuz", settings)
        monkeypatch.setattr(chunking, "_split_words", reference_split_words)
        assert new == _chunks(SAMPLES[name], "Kılavuz", ChunkSettings.from_kb(60, 0, bpe_like))
        monkeypatch.undo()
