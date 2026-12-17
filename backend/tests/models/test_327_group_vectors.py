"""327 with the real bge-m3: a chunk embedded in a cross-document group gets the vector it gets in
its own document's request (FOLLOWUP-319's whole-chunk reading included).

The only difference of a group is the neighbours of a text in the model's batch: other lengths,
so other padding under the attention mask. Dense: cosine >= 0.9999; sparse: the same tokens with
the same weights (to float32 rounding)."""

import math
import random

import pytest

from ffcore.knowledge.embed import BgeM3Embedder
from tests.models.test_04a_embed_models import SETTINGS

pytestmark = pytest.mark.models

SENTENCES = [
    "Müşteri kart başvurusunun durumunu sordu, başvuru numarası kayda eklendi.",
    "Pos cihazında bağlantı hatası alınıyor, terminal yeniden başlatıldı.",
    "İade işlemi provizyon kapatıldıktan sonra üç iş günü içinde yansır.",
    "Taksitli satış raporunda tutar farkı görüldü, mutabakat ekibine iletildi.",
    "Kullanıcı şifresini sıfırladı fakat yeni şifre ile giriş yapamadı.",
    "Uç birimde sertifika süresi doldu, yenileme talebi açıldı.",
    "Batch dosyası gece işlenmedi, zamanlayıcı kaydı incelendi.",
    "Kampanya tanımında bitiş tarihi yanlış girilmiş, düzeltme yapıldı.",
]


def documents(count: int, seed: int = 327) -> list[list[str]]:
    """Ticket-like records: one to four chunks of 1 to 60 sentences (a few over 510 tokens)."""
    pick = random.Random(seed)
    return [
        [
            " ".join(pick.choice(SENTENCES) for _ in range(pick.choice([1, 2, 4, 8, 15, 30, 60])))
            for _ in range(pick.randint(1, 4))
        ]
        for _ in range(count)
    ]


def cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))


def test_327_a_group_gives_each_chunk_the_vector_of_its_own_request():
    embedder = BgeM3Embedder(SETTINGS.embed_model, SETTINGS.embed_dim)
    records = documents(40)
    alone = [embedder.encode(texts) for texts in records]
    texts = [t for record in records for t in record]
    grouped = [embedder.encode(texts[i : i + 64]) for i in range(0, len(texts), 64)]
    dense = [v for g in grouped for v in g.dense]
    sparse = [w for g in grouped for w in g.sparse]
    cut = [c for g in grouped for c in g.truncated]
    own = [(d, s, c) for a in alone for d, s, c in zip(a.dense, a.sparse, a.truncated, strict=True)]
    assert len(own) == len(dense) > 64
    for (d, s, c), d2, s2, c2 in zip(own, dense, sparse, cut, strict=True):
        assert cosine(d, d2) >= 0.9999
        assert set(s) == set(s2)
        assert s2 == pytest.approx(s, abs=1e-4)
        assert c == c2


def test_327_model_threads_do_not_change_the_vectors():
    """K-106-0066: MODEL_THREADS changes how the work is split, not the result."""
    import torch

    embedder = BgeM3Embedder(SETTINGS.embed_model, SETTINGS.embed_dim)
    texts = [t for record in documents(6) for t in record]
    before = torch.get_num_threads()
    try:
        default = embedder.encode(texts)
        torch.set_num_threads(1 if before != 1 else 2)
        other = embedder.encode(texts)
    finally:
        torch.set_num_threads(before)
    for d, d2, s, s2 in zip(default.dense, other.dense, default.sparse, other.sparse, strict=True):
        assert cosine(d, d2) >= 0.9999
        assert set(s) == set(s2) and s2 == pytest.approx(s, abs=1e-4)
