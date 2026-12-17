"""K-106-0066 (in 327): MODEL_THREADS sets torch's thread count in the API process, which runs the
embedding model, the reranker and NER. Empty keeps torch's own default (the behaviour before);
the number in effect is logged at start-up. And the 326/327 settings reach the containers: compose
passes the application's variables by name (x-app-env), so a name missing there is never read."""

import asyncio
import inspect
import logging
from pathlib import Path

import pytest
import torch
import yaml
from pydantic import ValidationError

from ffcore import main
from ffcore.core.config import Settings
from ffcore.knowledge import embed

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def threads():
    before = torch.get_num_threads()
    yield before
    torch.set_num_threads(before)


def with_threads(settings, value):
    return Settings(**{**settings.model_dump(), "model_threads": value})


def test_327_model_threads_is_unset_by_default_and_empty_means_unset(settings, monkeypatch):
    assert Settings.model_fields["model_threads"].default is None
    assert with_threads(settings, "").model_threads is None
    assert with_threads(settings, "6").model_threads == 6
    with pytest.raises(ValidationError, match="model_threads"):
        with_threads(settings, 0)


def test_327_unset_keeps_the_torch_default_and_logs_it(settings, threads, caplog):
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge.embed"):
        assert embed.apply_model_threads(settings) == threads
    assert torch.get_num_threads() == threads
    (line,) = [r.getMessage() for r in caplog.records]
    assert line == f"model_threads={threads} source=torch_default"


def test_327_a_value_sets_the_threads_of_the_model_calls(settings, threads, caplog):
    wanted = 1 if threads != 1 else 2
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge.embed"):
        assert embed.apply_model_threads(with_threads(settings, wanted)) == wanted
    # The model is called from worker threads (asyncio.to_thread): they see the same number.
    assert asyncio.run(asyncio.to_thread(torch.get_num_threads)) == wanted
    (line,) = [r.getMessage() for r in caplog.records]
    assert line == f"model_threads={wanted} source=MODEL_THREADS"


def test_327_the_api_start_applies_it():
    assert "apply_model_threads(" in inspect.getsource(main.lifespan)


def test_327_compose_passes_the_new_settings_to_the_application():
    compose = yaml.safe_load((ROOT / "deploy" / "docker-compose.yml").read_text(encoding="utf-8"))
    app_env = compose["x-app-env"]
    for name in ("EMBED_BATCH_SIZE", "INGEST_STEP_TIMING", "MODEL_THREADS"):
        assert name in app_env, name
        assert name in (ROOT / ".env.example").read_text(encoding="utf-8")
