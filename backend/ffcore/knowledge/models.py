"""Model weights: read only from the model cache at run time, downloaded only by `make models`.

Review r1 MAJOR-6 / K-04a-0016 / K-04a-0020: both profiles run offline by default. Runtime
loaders take a local path from here and never a hub name, so a missing file is a ModelMissing
error naming the model and the path it was looked for in, never a download; the images and
Compose also set HF_HUB_OFFLINE=1 / TRANSFORMERS_OFFLINE=1 for what Docling loads itself.
PaddleOCR gets explicit model directories under MODEL_CACHE_DIR (its default ~/.paddleocr
downloads on first use) and is not constructed when they are missing.

`python -m ffcore.knowledge.models check` lists every weight and where it is;
`python -m ffcore.knowledge.models download [--only embed,rerank,docling,ner,paddle]` is the one
step that connects out (`make models [ONLY=...]`, run by the user; airgap points HF_ENDPOINT at
the internal mirror, PLAN 12).

FOLLOWUP-262: every Hugging Face weight is downloaded and looked up at the exact commit
deploy/offline/models.txt records (REVISIONS), never at `main` or a tag, so the cache always
matches the SHA-256 list `deploy/offline/verify.sh --models` checks.
"""

import argparse
import os
import sys
from collections.abc import Callable
from pathlib import Path

# FOLLOWUP-262: the one place for Hugging Face revisions, the commits deploy/offline/models.txt
# records (a unit test keeps them equal). A changed commit is a reviewed change to both, together
# with the SHA-256 rows; a model name without a commit here is refused (model_revision_unpinned).
REVISIONS = {
    "BAAI/bge-m3": "5617a9f61b028005a4858fdac845db406aefb181",
    "BAAI/bge-reranker-v2-m3": "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
    "docling-project/docling-models": "fc0f2d45e2218ea24bce5045f58a389aed16dc23",
    "docling-project/docling-layout-heron": "8f39ad3c0b4c58e9c2d2c84a38465abf757272d8",
    "akdeniz27/bert-base-turkish-cased-ner": "99995f7d2be4b3a28c74f0d36ee97f8c04ee0571",
}
# `make models ONLY=` groups, in download order.
GROUPS = ("embed", "rerank", "docling", "ner", "paddle")
# Docling's own weights (table structure, layout). Docling 2.125.0 looks them up itself, offline,
# at the refs it names (table_structure_model.py, layout_model_specs.py): `download()` writes
# those refs pointing at the pinned commit, and `docling_path` checks they still do. After a
# Docling upgrade `make models-check` fails loud until these follow.
DOCLING_REFS = {
    "docling-project/docling-models": "v2.3.0",
    "docling-project/docling-layout-heron": "main",
}
DOCLING_REPOS = {repo: REVISIONS[repo] for repo in DOCLING_REFS}
# PaddleOCR `tr`: multilingual detection, Latin recognition, angle classifier.
PADDLE_PARTS = ("det", "rec", "cls")
# 08 tam 1b (K-08T1B-0002): the Turkish NER model, at the commit measured on data/samples/pii in
# 08 tam 1c-b (docs/guardrail.md; the other candidate, savasy/bert-base-turkish-ner-cased, had
# no licence on its card and left the list). Downloaded at that commit, not `main`, so the
# volume always holds the snapshot NER_REVISION names. Only the model card (licence, labels),
# config, tokenizer and safetensors weights: no pickle, TF/Flax/ONNX copies. The worker never
# needs it (the model lives in the API process only).
NER_REVISIONS = {repo: REVISIONS[repo] for repo in ("akdeniz27/bert-base-turkish-cased-ner",)}
NER_CANDIDATES = tuple(NER_REVISIONS)
NER_ALLOW_PATTERNS = (
    "README.md",
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "vocab.txt",
    "*.safetensors",
)


class ModelMissing(RuntimeError):
    code = "model_missing"

    def __init__(self, name: str, path: Path):
        super().__init__(f"{name} is not in {path}; run `make models` (offline by default)")
        self.name = name
        self.path = path


class ModelRevisionMismatch(ModelMissing):
    """Docling's ref names another snapshot than the pinned one: the pinned weights would not be
    the ones it loads."""

    code = "model_revision_mismatch"

    def __init__(self, name: str, path: Path, ref: str, found: str, pinned: str):
        RuntimeError.__init__(
            self,
            f"{name}: refs/{ref} in {path} names {found}, not the pinned {pinned}; "
            "run `make models` (offline by default)",
        )
        self.name = name
        self.path = path


class ModelRevisionUnpinned(RuntimeError):
    code = "model_revision_unpinned"

    def __init__(self, name: str):
        super().__init__(
            f"{name} has no pinned commit (ffcore.knowledge.models.REVISIONS, "
            "deploy/offline/models.txt); it is never fetched at `main`"
        )
        self.name = name


class ModelGroupUnknown(ValueError):
    code = "model_group_unknown"

    def __init__(self, value: str):
        super().__init__(f"unknown model group(s) in {value!r}; known: {', '.join(GROUPS)}")


def pinned_revision(repo: str) -> str:
    try:
        return REVISIONS[repo]
    except KeyError:
        raise ModelRevisionUnpinned(repo) from None


def parse_only(value: str | None) -> tuple[str, ...]:
    """The groups `--only` names, in GROUPS order; None is every group."""
    if value is None:
        return GROUPS
    names = [name.strip() for name in value.split(",")]
    if not all(names) or not set(names) <= set(GROUPS):
        raise ModelGroupUnknown(value)
    return tuple(group for group in GROUPS if group in names)


def hub_cache() -> Path:
    home = os.environ.get("HF_HOME") or str(Path.home() / ".cache" / "huggingface")
    return Path(home) / "hub"


def model_cache() -> Path:
    return Path(os.environ.get("MODEL_CACHE_DIR", "/models"))


def _repo_dir(repo: str) -> Path:
    return hub_cache() / ("models--" + repo.replace("/", "--"))


def hf_path(repo: str, revision: str | None = None) -> Path:
    """The local snapshot of `repo` at `revision` (default: its pinned commit); ModelMissing
    without any network request, ModelRevisionUnpinned for a repo without a pinned commit."""
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    if revision is None:
        revision = pinned_revision(repo)
    cache = hub_cache()
    try:
        return Path(
            snapshot_download(repo, revision=revision, cache_dir=cache, local_files_only=True)
        )
    except LocalEntryNotFoundError:
        raise ModelMissing(repo, cache) from None


def docling_path(repo: str) -> Path:
    """The pinned snapshot, reached the way Docling reaches it (its own ref, offline)."""
    pinned = hf_path(repo)
    ref = DOCLING_REFS[repo]
    found = hf_path(repo, ref)
    if found != pinned:
        raise ModelRevisionMismatch(repo, _repo_dir(repo), ref, found.name, pinned.name)
    return pinned


def paddle_dirs() -> dict[str, str]:
    base = model_cache() / "paddleocr"
    dirs = {part: base / part for part in PADDLE_PARTS}
    for part, path in dirs.items():
        if not (path / "inference.pdiparams").is_file():
            raise ModelMissing(f"PaddleOCR tr {part}", path)
    return {f"{part}_model_dir": str(path) for part, path in dirs.items()}


def _probes(group: str, embed_model: str, rerank_model: str) -> list[tuple[str, Callable]]:
    if group in ("embed", "rerank"):
        repo = embed_model if group == "embed" else rerank_model
        pinned_revision(repo)  # refused before any lookup
        return [(repo, lambda: hf_path(repo))]
    if group == "docling":
        return [(repo, lambda r=repo: docling_path(r)) for repo in DOCLING_REPOS]
    if group == "ner":
        return [(repo, lambda r=repo, v=rev: hf_path(r, v)) for repo, rev in NER_REVISIONS.items()]
    return [("PaddleOCR tr", paddle_dirs)]


# What the ingest worker needs (the NER model lives in the API process only).
WORKER_GROUPS = ("embed", "rerank", "docling", "paddle")


def required(
    embed_model: str, rerank_model: str, groups: tuple[str, ...] = WORKER_GROUPS
) -> list[tuple[str, Callable]]:
    return [check for group in groups for check in _probes(group, embed_model, rerank_model)]


def missing(
    embed_model: str, rerank_model: str, groups: tuple[str, ...] = WORKER_GROUPS
) -> list[ModelMissing]:
    out = []
    for _, probe in required(embed_model, rerank_model, groups):
        try:
            probe()
        except ModelMissing as exc:
            out.append(exc)
    return out


def ner_missing() -> list[ModelMissing]:
    """The NER model not in the cache (models-check only; not the worker's startup)."""
    out = []
    for repo, revision in NER_REVISIONS.items():
        try:
            hf_path(repo, revision)
        except ModelMissing as exc:
            out.append(exc)
    return out


def download(embed_model: str, rerank_model: str, groups: tuple[str, ...] = GROUPS) -> None:
    """The preparation step (connects out). Not called by any runtime path. Every Hugging Face
    weight at its pinned commit; a group left out of `groups` is named, never skipped silently."""
    names = {
        "embed": embed_model,
        "rerank": rerank_model,
        "docling": ", ".join(DOCLING_REPOS),
        "ner": ", ".join(NER_REVISIONS),
        "paddle": "PaddleOCR tr",
    }
    # Refused before anything is downloaded.
    revisions = {
        model: pinned_revision(model)
        for group, model in (("embed", embed_model), ("rerank", rerank_model))
        if group in groups
    }
    for group in GROUPS:
        if group not in groups:
            print(f"skip     {group} ({names[group]})", flush=True)
    from huggingface_hub import snapshot_download

    if "docling" in groups:
        revisions.update(DOCLING_REPOS)
    for repo, revision in revisions.items():
        print(f"download {repo}@{revision} -> {hub_cache()}", flush=True)
        snapshot_download(repo, revision=revision, cache_dir=hub_cache())
    if "docling" in groups:
        for repo, ref in DOCLING_REFS.items():
            # A download by commit writes no ref; Docling looks its weights up by this one.
            refs = _repo_dir(repo) / "refs"
            refs.mkdir(parents=True, exist_ok=True)
            with open(refs / ref, "w", encoding="utf-8", newline="") as handle:
                handle.write(DOCLING_REPOS[repo])
            print(f"ref      {repo} {ref} -> {DOCLING_REPOS[repo]}", flush=True)
    if "ner" in groups:
        for repo, revision in NER_REVISIONS.items():
            print(f"download {repo}@{revision} (NER) -> {hub_cache()}", flush=True)
            snapshot_download(
                repo,
                revision=revision,
                cache_dir=hub_cache(),
                allow_patterns=list(NER_ALLOW_PATTERNS),
            )
    if "paddle" not in groups:
        return
    from paddleocr import PaddleOCR

    base = model_cache() / "paddleocr"
    print(f"download PaddleOCR tr -> {base}", flush=True)
    # With explicit, still empty directories PaddleOCR downloads into them (maybe_download).
    PaddleOCR(
        lang="tr",
        use_angle_cls=True,
        show_log=False,
        **{f"{part}_model_dir": str(base / part) for part in PADDLE_PARTS},
    )


def main(argv: list[str]) -> int:
    from ffcore.core.config import Settings

    parser = argparse.ArgumentParser(prog="python -m ffcore.knowledge.models")
    parser.add_argument("command", choices=("check", "download"))
    parser.add_argument("--only", help=f"comma list of {', '.join(GROUPS)}; default all")
    args = parser.parse_args(argv)
    # Only the model names: the check needs no database or secrets (Settings' own defaults).
    fields = Settings.model_fields
    embed_model = os.environ.get("EMBED_MODEL") or fields["embed_model"].default
    rerank_model = os.environ.get("RERANK_MODEL") or fields["rerank_model"].default
    try:
        groups = parse_only(args.only)
    except ModelGroupUnknown as exc:
        print(f"refused  {exc.code}: {exc}")
        return 2
    try:
        if args.command == "download":
            download(embed_model, rerank_model, groups)
        # A subset download checks what it downloaded; `make models-check` checks everything.
        gaps = missing(embed_model, rerank_model, groups)
    except ModelRevisionUnpinned as exc:
        print(f"refused  {exc.code}: {exc}")
        return 1
    for gap in gaps:
        print(f"missing  {gap.name}  ({gap.path})")
    if not gaps:
        what = "all model weights" if groups == GROUPS else f"the weights of {', '.join(groups)}"
        print(f"ok       {what} are in the cache")
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
