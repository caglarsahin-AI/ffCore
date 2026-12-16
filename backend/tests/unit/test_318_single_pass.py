"""FOLLOWUP-318 and 319: one call into the model per batch, and no silent cut at 512 tokens.

FlagEmbedding ran every small request twice (a trial batch whose result it threw away) and cut
the text at 512 tokens, while a chunk holds up to 600. The stub model counts its calls."""

import random
from types import SimpleNamespace

import pytest
import torch

from ffcore.knowledge import embed, rerank


class Tokenizer:
    """One token per word: `w7` is token 7; 0, 1, 2, 3 are <s>, <pad>, </s>, <unk>."""

    cls_token_id, pad_token_id, eos_token_id, unk_token_id = 0, 1, 2, 3

    def __call__(self, text, add_special_tokens=True, **_):
        ids = [int(word[1:]) for word in text.split()]
        return {"input_ids": [0, *ids, 2] if add_special_tokens else ids}

    def build_inputs_with_special_tokens(self, a, b):
        return [0, *a, 2, 2, *b, 2]

    def pad(self, encoded, padding=True, return_tensors="pt"):
        rows = encoded["input_ids"]
        width = max(map(len, rows))
        return {
            "input_ids": torch.tensor([r + [1] * (width - len(r)) for r in rows]),
            "attention_mask": torch.tensor([[1] * len(r) + [0] * (width - len(r)) for r in rows]),
        }


class Model:
    def __init__(self):
        self.shapes = []

    def __call__(self, inputs=None, **kwargs):
        ids = (inputs or kwargs)["input_ids"]
        self.shapes.append(tuple(ids.shape))
        total = (ids * (ids > 3)).sum(dim=1, keepdim=True).float()
        if inputs is None:
            return SimpleNamespace(logits=total / 1000 - 1)
        return {"dense_vecs": total, "sparse_vecs": (ids.float() / 100).unsqueeze(-1)}


def words(*tokens):
    return " ".join(f"w{t}" for t in tokens)


@pytest.fixture
def embedder():
    made = embed.BgeM3Embedder("stub", 1)
    made._instance = SimpleNamespace(tokenizer=Tokenizer(), model=Model(), target_devices=["cpu"])
    return made


@pytest.fixture
def reranker():
    made = rerank.BgeReranker("stub")
    made._instance = SimpleNamespace(tokenizer=Tokenizer(), model=Model(), target_devices=["cpu"])
    return made


def test_318_one_model_call_per_request_in_the_order_asked(embedder):
    out = embedder.encode([words(5), words(6, 7, 8), words(9, 10)])
    assert embedder._instance.model.shapes == [(3, 5)]
    assert out.dense == [[5.0], [21.0], [19.0]]
    assert [sorted(s) for s in out.sparse] == [[5], [6, 7, 8], [9, 10]]
    assert out.truncated == [False] * 3


def test_318_sparse_keeps_the_highest_weight_and_no_special_token(embedder):
    (weights,) = embedder.encode([words(50, 3, 40, 50)]).sparse
    assert weights == {50: pytest.approx(0.5), 40: pytest.approx(0.4)}


def test_319_the_end_of_a_full_chunk_is_embedded(embedder):
    out = embedder.encode([words(*[5] * 600, 99)])
    assert embedder._instance.model.shapes == [(1, 603)]
    assert 99 in out.sparse[0] and out.truncated == [False]


def test_319_over_the_limit_of_the_model_is_cut_and_reported(embedder):
    out = embedder.encode([words(*[5] * 9000, 99), words(5)])
    assert embedder._instance.model.shapes == [(1, embed.MAX_TOKENS), (1, 3)]
    assert out.truncated == [True, False] and 99 not in out.sparse[0]


def test_318_batches_hold_every_row_once_within_the_budget():
    chance = random.Random(318)
    for _ in range(500):
        lengths = [chance.choice([3, 80, 600, 1024, 8192]) for _ in range(chance.randrange(0, 70))]
        made = list(embed.batches(lengths))
        assert sorted(i for batch in made for i in batch) == list(range(len(lengths)))
        for batch in made:
            longest = max(lengths[i] for i in batch)
            assert len(batch) == 1 or longest * len(batch) <= embed.BATCH_TOKENS
            assert 2 * min(lengths[i] for i in batch) >= longest


def test_318_no_text_no_call(embedder, reranker):
    assert embedder.encode([]).dense == [] and reranker.score("w5", []) == []
    assert embedder._instance.model.shapes == reranker._instance.model.shapes == []


def test_318_reranker_scores_once_and_keeps_the_order(reranker):
    scores, cut = reranker.score_with_truncation(words(5), [words(995), words(1995, 4), words(5)])
    assert reranker._instance.model.shapes == [(3, 7)]
    sigmoid = torch.sigmoid(torch.tensor([0.0, 1.004, -0.99])).tolist()
    assert scores == pytest.approx(sigmoid) and cut == [False] * 3


def test_318_reranker_cuts_the_text_and_reports_it(reranker):
    scores, cut = reranker.score_with_truncation(words(5), [words(*[4] * 1019), words(*[4] * 1020)])
    assert reranker._instance.model.shapes == [(2, rerank.MAX_LENGTH)]
    assert cut == [False, True] and scores[0] == scores[1]
