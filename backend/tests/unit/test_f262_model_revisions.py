"""FOLLOWUP-262: `make models` downloads the exact commits models.txt pins, never `main`.

The revisions live in one place (`models.REVISIONS`) and equal deploy/offline/models.txt, so
`verify.sh --models` keeps passing when upstream `main` moves. A configured model name with no
pinned commit is refused (`model_revision_unpinned`), never fetched at `main`. The runtime
lookups (our `hf_path` and Docling's own ref lookup) find the pinned snapshot `download()`
wrote, offline. `download --only <groups>` takes an explicit subset and names what it skips.
"""

import re
import socket
import sys
import types
from pathlib import Path

import pytest

from ffcore.knowledge import models

ROOT = Path(__file__).resolve().parents[3]
EMBED = "BAAI/bge-m3"
RERANK = "BAAI/bge-reranker-v2-m3"
COMMIT = re.compile(r"^[0-9a-f]{40}$")


@pytest.fixture
def empty_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setenv("MODEL_CACHE_DIR", str(tmp_path / "models"))
    monkeypatch.delenv("EMBED_MODEL", raising=False)
    monkeypatch.delenv("RERANK_MODEL", raising=False)

    def no_network(*args, **kwargs):
        raise AssertionError(f"network request during a model step: {args}")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    return tmp_path


def _pinned_in_models_txt() -> dict[str, str]:
    pinned: dict[str, set[str]] = {}
    text = (ROOT / "deploy" / "offline" / "models.txt").read_text(encoding="utf-8")
    for line in text.splitlines():
        fields = line.split()
        if fields and fields[0] == "hf":
            pinned.setdefault(fields[1], set()).add(fields[2])
    for repo, revisions in pinned.items():
        assert len(revisions) == 1, f"models.txt names more than one commit for {repo}"
    return {repo: revisions.pop() for repo, revisions in pinned.items()}


def _repo_dir(repo: str) -> Path:
    return models.hub_cache() / ("models--" + repo.replace("/", "--"))


def _snapshot(repo: str, commit: str, ref: str | None = None) -> Path:
    """The hub cache layout huggingface_hub writes: snapshots/<commit>/..., refs/<ref>."""
    snap = _repo_dir(repo) / "snapshots" / commit
    snap.mkdir(parents=True, exist_ok=True)
    (snap / "config.json").write_text("{}", encoding="utf-8")
    if ref is not None:
        (_repo_dir(repo) / "refs").mkdir(parents=True, exist_ok=True)
        (_repo_dir(repo) / "refs" / ref).write_text(commit, encoding="utf-8")
    return snap


# -- one place, equal to models.txt -------------------------------------------------------------


def test_f262_1_code_revisions_equal_models_txt():
    pinned = _pinned_in_models_txt()
    assert models.REVISIONS == pinned
    for repo, revision in models.REVISIONS.items():
        assert COMMIT.match(revision), f"{repo} at {revision!r}: a commit, not a branch or tag"
    for repo, revision in {**models.DOCLING_REPOS, **models.NER_REVISIONS}.items():
        assert revision == pinned[repo], repo
    from ffcore.core.config import Settings

    fields = Settings.model_fields
    assert fields["embed_model"].default == EMBED and EMBED in pinned
    assert fields["rerank_model"].default == RERANK and RERANK in pinned


def test_f262_2_unpinned_model_name_is_refused_not_fetched_at_main(empty_cache):
    with pytest.raises(models.ModelRevisionUnpinned) as raised:
        models.pinned_revision("acme/other-embedder")
    assert raised.value.code == "model_revision_unpinned"
    assert "acme/other-embedder" in str(raised.value) and "models.txt" in str(raised.value)
    with pytest.raises(models.ModelRevisionUnpinned):
        models.hf_path("acme/other-embedder")
    with pytest.raises(models.ModelRevisionUnpinned):
        models.missing("acme/other-embedder", RERANK)


def test_f262_3_check_refuses_an_unpinned_configured_model(empty_cache, monkeypatch, capsys):
    monkeypatch.setenv("EMBED_MODEL", "acme/other-embedder")
    assert models.main(["check"]) == 1
    out = capsys.readouterr().out
    assert "model_revision_unpinned" in out and "acme/other-embedder" in out


def test_f262_4_download_refuses_unpinned_before_any_download(empty_cache, monkeypatch, capsys):
    calls = _fake_hub(monkeypatch, empty_cache)
    monkeypatch.setenv("RERANK_MODEL", "acme/other-reranker")
    assert models.main(["download"]) == 1
    assert calls == [], "nothing is downloaded when a configured model has no pinned commit"
    assert "model_revision_unpinned" in capsys.readouterr().out


# -- runtime lookup finds the pinned snapshot ---------------------------------------------------


def test_f262_5_hf_path_reads_the_pinned_snapshot_not_main(empty_cache):
    pinned = models.REVISIONS[EMBED]
    snap = _snapshot(EMBED, pinned)
    _snapshot(EMBED, "b" * 40, ref="main")  # upstream main moved on
    assert models.hf_path(EMBED) == snap


def test_f262_6_a_main_only_snapshot_is_missing(empty_cache):
    _snapshot(RERANK, "b" * 40, ref="main")
    with pytest.raises(models.ModelMissing) as raised:
        models.hf_path(RERANK)
    assert raised.value.name == RERANK and raised.value.code == "model_missing"


def test_f262_7_docling_ref_must_resolve_to_the_pinned_commit(empty_cache):
    repo = "docling-project/docling-models"
    ref = models.DOCLING_REFS[repo]
    _snapshot(repo, models.REVISIONS[repo])
    with pytest.raises(models.ModelMissing):  # no ref: Docling's own offline lookup would fail
        models.docling_path(repo)
    _snapshot(repo, "c" * 40, ref=ref)
    with pytest.raises(models.ModelMissing) as raised:  # the ref names another snapshot
        models.docling_path(repo)
    assert raised.value.code == "model_revision_mismatch"
    _snapshot(repo, models.REVISIONS[repo], ref=ref)
    assert models.docling_path(repo) == _repo_dir(repo) / "snapshots" / models.REVISIONS[repo]


def test_f262_8_docling_refs_are_the_ones_docling_asks_for():
    assert set(models.DOCLING_REFS) == set(models.DOCLING_REPOS)
    import docling.datamodel.layout_model_specs as specs
    import docling.models.stages.table_structure.table_structure_model as table

    heron = [
        spec
        for spec in vars(specs).values()
        if getattr(spec, "repo_id", None) == "docling-project/docling-layout-heron"
    ]
    assert heron and {spec.revision for spec in heron} == {
        models.DOCLING_REFS["docling-project/docling-layout-heron"]
    }
    source = Path(table.__file__).read_text(encoding="utf-8")
    assert f'revision="{models.DOCLING_REFS["docling-project/docling-models"]}"' in source


def test_f262_9_download_writes_what_the_runtime_finds(empty_cache, monkeypatch):
    """After `download()`, our lookup and Docling's (snapshot_download at its own ref,
    local_files_only) both land on the pinned snapshot, with the real huggingface_hub."""
    with monkeypatch.context() as patch:
        calls = _fake_hub(patch, empty_cache)
        assert models.main(["download"]) == 0
    by_repo = {repo: revision for repo, revision, _ in calls}
    assert by_repo == {**models.REVISIONS, "PaddleOCR": None}
    from huggingface_hub import snapshot_download

    for repo, commit in models.REVISIONS.items():
        assert models.hf_path(repo) == _repo_dir(repo) / "snapshots" / commit
    for repo, ref in models.DOCLING_REFS.items():
        found = snapshot_download(
            repo, revision=ref, cache_dir=models.hub_cache(), local_files_only=True
        )
        assert Path(found) == _repo_dir(repo) / "snapshots" / models.REVISIONS[repo]


# -- explicit subset -----------------------------------------------------------------------------


def _fake_hub(patch, cache) -> list:
    """snapshot_download and PaddleOCR replaced: they write the cache layout, no network."""
    import huggingface_hub
    import huggingface_hub.errors

    calls: list = []
    real = huggingface_hub.snapshot_download

    def snapshot_download(repo, revision=None, cache_dir=None, **kwargs):
        if kwargs.get("local_files_only"):  # the check after a download: the real lookup
            return real(repo, revision=revision, cache_dir=cache_dir, **kwargs)
        calls.append((repo, revision, kwargs))
        return str(_snapshot(repo, revision))

    hub = types.ModuleType("huggingface_hub")
    hub.snapshot_download = snapshot_download
    patch.setitem(sys.modules, "huggingface_hub", hub)
    patch.setitem(sys.modules, "huggingface_hub.errors", huggingface_hub.errors)

    def paddle(**kwargs):
        calls.append(("PaddleOCR", None, kwargs))
        for key, value in kwargs.items():
            if key.endswith("_model_dir"):
                Path(value).mkdir(parents=True, exist_ok=True)
                (Path(value) / "inference.pdiparams").write_bytes(b"p")

    module = types.ModuleType("paddleocr")
    module.PaddleOCR = paddle
    patch.setitem(sys.modules, "paddleocr", module)
    return calls


def test_f262_10_parse_only():
    assert models.GROUPS == ("embed", "rerank", "docling", "ner", "paddle")
    assert models.parse_only(None) == models.GROUPS
    assert models.parse_only("rerank, embed,embed") == ("embed", "rerank")
    for bad in ("", "embed,", "bge", "embed,ocr"):
        with pytest.raises(models.ModelGroupUnknown) as raised:
            models.parse_only(bad)
        assert raised.value.code == "model_group_unknown"
        assert all(group in str(raised.value) for group in models.GROUPS)


def test_f262_11_only_downloads_the_subset_and_names_the_rest(empty_cache, monkeypatch, capsys):
    calls = _fake_hub(monkeypatch, empty_cache)
    assert models.main(["download", "--only", "docling,ner,paddle"]) == 0
    downloaded = {repo for repo, _, _ in calls}
    assert downloaded == {*models.DOCLING_REPOS, *models.NER_REVISIONS, "PaddleOCR"}
    out = capsys.readouterr().out
    assert f"skip     embed ({EMBED})" in out and f"skip     rerank ({RERANK})" in out
    assert "missing" not in out, "a subset download checks the groups it downloaded"


def test_f262_12_only_embed_skips_docling_ner_and_paddle(empty_cache, monkeypatch, capsys):
    calls = _fake_hub(monkeypatch, empty_cache)
    assert models.main(["download", "--only", "embed"]) == 0
    assert [(repo, revision) for repo, revision, _ in calls] == [(EMBED, models.REVISIONS[EMBED])]
    out = capsys.readouterr().out
    for group in ("rerank", "docling", "ner", "paddle"):
        assert f"skip     {group}" in out, group


def test_f262_13_unknown_group_is_refused_with_the_known_list(empty_cache, monkeypatch, capsys):
    calls = _fake_hub(monkeypatch, empty_cache)
    assert models.main(["download", "--only", "embed,bge"]) == 2
    assert calls == []
    out = capsys.readouterr().out
    assert "model_group_unknown" in out and "bge" in out
    assert "embed, rerank, docling, ner, paddle" in out


def test_f262_14_makefile_passes_only_to_the_cli():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert (
        "models:\n\tcd backend && HF_HUB_OFFLINE=0 TRANSFORMERS_OFFLINE=0 "
        "python -m ffcore.knowledge.models download$(if $(ONLY), --only $(ONLY))\n"
    ) in makefile
