"""FOLLOWUP-330 with the real bge-m3 tokenizer (the counter gold uses): the chunks equal the ones
of the old `_split_words` on the same real-like and made-up texts, and its count never falls when
a word is appended, which the search in `_split_words` relies on.

make test-models (RUN_MODEL_TESTS=1); the tokenizer comes from the model_cache volume.
"""

import random
from types import SimpleNamespace

import pytest

from ffcore.knowledge import chunking
from ffcore.knowledge.chunking import ChunkSettings
from ffcore.knowledge.embed import token_counter
from tests.unit.test_330_chunk_split_speed import SAMPLES, _chunks, reference_split_words

pytestmark = pytest.mark.models


@pytest.fixture(scope="module")
def count():
    return token_counter(SimpleNamespace(fake_embed=False, embed_model="BAAI/bge-m3"))


@pytest.mark.parametrize("name", sorted(SAMPLES))
@pytest.mark.parametrize("size", [400, 60])
def test_330_real_tokenizer_chunks_equal_the_old_split(monkeypatch, count, name, size):
    settings = ChunkSettings.from_kb(size, 0, count)
    new = _chunks(SAMPLES[name], "Kılavuz › Ödemeler", settings)
    monkeypatch.setattr(chunking, "_split_words", reference_split_words)
    assert new == _chunks(SAMPLES[name], "Kılavuz › Ödemeler", settings)


def test_330_real_tokenizer_count_never_falls_when_a_word_is_appended(count):
    rng = random.Random(330)
    alphabet = (
        "abcçdefgğhıijklmnoöprsştuüvyz0123456789.,;:!?()|-_/'\"@#中文한😀"
        + "\u200b\u200c\u200d\u00ad\ufeff\u0301\u0308\u00b4\u00a8\u2060\ufb01" * 3
    )
    for _ in range(1500):
        words = " ".join(
            "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 8))) for _ in range(40)
        ).split()
        values = [count(" ".join(words[:j])) for j in range(1, len(words) + 1)]
        assert values == sorted(values), words


def test_330_real_tokenizer_many_equals_one_by_one(count):
    for name, text in sorted(SAMPLES.items()):
        words = text.split()
        assert count.many(words) == [count(w) for w in words], name
    assert count.many([]) == []
