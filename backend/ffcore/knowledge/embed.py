"""bge-m3 dense + sparse embeddings, in process (C10 reversed, PLAN 2d); only the API loads it.

Adapted from PayCore `rag/embed.py` and the 00i fix: one call into the model at a time
(model lock), always from a worker thread (`asyncio.to_thread`) so the event loop stays free
(brief D6). A text longer than the model's 8192-token limit is reported in `truncated`; the
ingest marks that chunk `flagged/embedding_truncated` instead of pretending it was embedded
whole. FAKE_EMBED=1 selects a deterministic hashing embedder for tests: an explicit setting,
never a fallback when the real model fails.
"""

import asyncio
import hashlib
import logging
import math
import re
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from ffcore.core.config import Settings

log = logging.getLogger("ffcore.knowledge.embed")

MAX_TOKENS = 8192
# Texts in one `POST /internal/embed` request (EmbedRequest); EMBED_BATCH_SIZE may not exceed it.
EMBED_REQUEST_TEXTS = 64
# Padded tokens in one call into the model: 64 texts of 512 tokens, as one request had before.
BATCH_TOKENS = 32_768
# A message or question that only looks up stored texts is searched by its start: a pasted long
# document would hold the model for everybody. The search API has its own, lower limit.
QUERY_CHARS = 3000


@dataclass(frozen=True)
class Embeddings:
    dense: list[list[float]]
    sparse: list[dict[int, float]]
    truncated: list[bool]


class Embedder(Protocol):
    model: str
    dim: int

    def encode(self, texts: list[str]) -> Embeddings: ...


class BgeM3Embedder:
    def __init__(self, model: str, dim: int):
        self.model = model
        self.dim = dim
        self._lock = threading.Lock()
        self._instance: Any = None

    def _load(self) -> Any:
        if self._instance is None:
            from FlagEmbedding import BGEM3FlagModel

            from ffcore.knowledge.models import hf_path

            # A local path, never a hub name: missing weights are ModelMissing (r1 MAJOR-6).
            self._instance = ready(BGEM3FlagModel(str(hf_path(self.model)), use_fp16=False))
        return self._instance

    def load(self) -> None:
        with self._lock:
            self._load()

    def encode(self, texts: list[str]) -> Embeddings:
        """One call into the model per batch. FlagEmbedding's own `encode` runs the first batch
        twice (a trial whose result it throws away, so every small request cost double,
        FOLLOWUP-318) and cuts at 512 tokens unless told otherwise (FOLLOWUP-319)."""
        if not texts:
            return Embeddings([], [], [])
        import torch

        with self._lock, torch.no_grad():
            model = self._load()
            tokenizer = model.tokenizer
            rows = [tokenizer(text)["input_ids"] for text in texts]
            truncated = [len(row) > MAX_TOKENS for row in rows]
            rows = [
                [*row[: MAX_TOKENS - 1], row[-1]] if cut else row
                for row, cut in zip(rows, truncated, strict=True)
            ]
            special = {
                tokenizer.cls_token_id,
                tokenizer.eos_token_id,
                tokenizer.pad_token_id,
                tokenizer.unk_token_id,
            }
            dense: list[list[float]] = [[] for _ in rows]
            sparse: list[dict[int, float]] = [{} for _ in rows]
            for batch in batches([len(row) for row in rows]):
                out = model.model(
                    padded(model, [rows[i] for i in batch]), return_dense=True, return_sparse=True
                )
                vectors = out["dense_vecs"].float().cpu().tolist()
                token_weights = out["sparse_vecs"].squeeze(-1).float().cpu().tolist()
                for i, vector, weights in zip(batch, vectors, token_weights, strict=True):
                    dense[i] = vector
                    # The padding stands after the row's own tokens.
                    for token, weight in zip(rows[i], weights, strict=False):
                        if token not in special and weight > sparse[i].get(token, 0.0):
                            sparse[i][token] = weight
        if len(dense[0]) != self.dim:
            raise RuntimeError(f"{self.model} returned {len(dense[0])} dimensions, not {self.dim}")
        return Embeddings(dense, sparse, truncated)


def apply_model_threads(settings: Settings) -> int:
    """K-106-0066: MODEL_THREADS sets torch's threads for this process (the API's embedding,
    reranker and NER calls, also from worker threads); unset keeps torch's own default. Returns
    the number in effect, which is logged: never a silent guess of what the machine uses."""
    import torch

    if settings.model_threads is not None:
        torch.set_num_threads(settings.model_threads)
    effective = torch.get_num_threads()
    source = "MODEL_THREADS" if settings.model_threads is not None else "torch_default"
    log.info("model_threads=%d source=%s", effective, source)
    return effective


def ready(model: Any) -> Any:
    """On its device and in inference mode; FlagEmbedding does both inside its own `encode`."""
    model.model.to(model.target_devices[0]).eval()
    return model


def batches(lengths: list[int]) -> Iterator[list[int]]:
    """Row numbers, longest first (less padding), at most BATCH_TOKENS padded tokens a batch; a
    longer row stands alone. A row under half of the longest starts a new batch: padded to that
    length it would cost as much as the longest."""
    batch: list[int] = []
    for i in sorted(range(len(lengths)), key=lambda i: -lengths[i]):
        longest = lengths[batch[0]] if batch else 0
        if (len(batch) + 1) * longest > BATCH_TOKENS or 2 * lengths[i] < longest:
            yield batch
            batch = []
        batch.append(i)
    if batch:
        yield batch


def padded(model: Any, rows: list[list[int]]) -> dict[str, Any]:
    """The rows as one tensor with its attention mask, on the model's device."""
    made = model.tokenizer.pad({"input_ids": rows}, padding=True, return_tensors="pt")
    return {k: made[k].to(model.target_devices[0]) for k in ("input_ids", "attention_mask")}


_WORD = re.compile(r"\w+", re.U)


class FakeEmbedder:
    """Deterministic: each lower-cased word adds to a hashed dimension (dense, L2-normalized)
    and gets a hashed sparse id. Texts sharing words are close; identical texts are equal."""

    def __init__(self, model: str, dim: int):
        self.model = model
        self.dim = dim

    @staticmethod
    def _bucket(word: str, size: int) -> int:
        return int.from_bytes(hashlib.sha256(word.encode()).digest()[:8], "big") % size

    def encode(self, texts: list[str]) -> Embeddings:
        dense, sparse = [], []
        for text in texts:
            vector = [0.0] * self.dim
            weights: dict[int, float] = {}
            for word in _WORD.findall(text.lower()):
                vector[self._bucket(word, self.dim)] += 1.0
                token = self._bucket(word, 250_000)
                weights[token] = weights.get(token, 0.0) + 0.1
            norm = math.sqrt(sum(x * x for x in vector)) or 1.0
            dense.append([x / norm for x in vector])
            sparse.append(weights)
        return Embeddings(dense, sparse, [len(t) > MAX_TOKENS * 6 for t in texts])


@lru_cache
def _embedder(fake: bool, model: str, dim: int) -> Embedder:
    return FakeEmbedder(model, dim) if fake else BgeM3Embedder(model, dim)


def get_embedder(settings: Settings) -> Embedder:
    return _embedder(settings.fake_embed, settings.embed_model, settings.embed_dim)


async def embed(settings: Settings, texts: list[str]) -> Embeddings:
    """Never on the event loop: CPU-bound model call in a worker thread (D6)."""
    return await asyncio.to_thread(get_embedder(settings).encode, texts)


async def probe_dimension(config: dict[str, str], model_id: str, settings: Settings) -> int:
    """03a embedding probe for the `local_flagembedding` driver: the measured vector length.
    Only the installation's model can be measured in process (one model per installation)."""
    if model_id != settings.embed_model:
        from ffcore.core.errors import ApiError

        raise ApiError(
            400,
            "invalid_request_error",
            "embed_model_mismatch",
            f"Only the installation's embedding model {settings.embed_model} runs in process.",
        )
    result = await embed(settings, ["dimension probe"])
    return len(result.dense[0])


@lru_cache
def _tokenizer(model: str) -> Any:
    from transformers import AutoTokenizer

    from ffcore.knowledge.models import hf_path

    return AutoTokenizer.from_pretrained(str(hf_path(model)))


# Texts per tokenizer call when chunking counts words (330); bounds the batch's memory.
COUNT_BATCH = 2048


def token_counter(settings: Settings):
    """Chunk limits in the embedding model's own tokens (K-04a-0010). The tokenizer alone loads
    in the worker (no model weights); FAKE_EMBED=1 uses the estimate, explicitly."""
    from ffcore.knowledge.chunking import approx_tokens

    if settings.fake_embed:
        return approx_tokens
    tokenizer = _tokenizer(settings.embed_model)

    def count(text: str) -> int:
        return len(tokenizer(text, add_special_tokens=False)["input_ids"])

    def many(texts: list[str]) -> list[int]:
        """`count` of each text, a batch per call (330): the same numbers without the cost of a
        call per word."""
        out: list[int] = []
        for start in range(0, len(texts), COUNT_BATCH):
            batch = texts[start : start + COUNT_BATCH]
            out += [len(ids) for ids in tokenizer(batch, add_special_tokens=False)["input_ids"]]
        return out

    count.many = many
    return count
