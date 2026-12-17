"""FOLLOWUP-337: converter threads, a CPU limit that follows them, a shorter time for Docling on a
PDF with a fallback without Docling, and attachments never started named for the budget.

Converter workers run the targets of this module in real spawned processes; PDFs are made here
(synthetic text, no institution data)."""

import logging
import math
import os
import sys
import time
import types
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from ffcore.core import installation
from ffcore.core.config import Settings
from ffcore.knowledge.convert import process
from ffcore.knowledge.convert.types import CONVERTED, ERROR, TIMEOUT, ConversionResult
from ffcore.knowledge.convert.workers import NO_LIMITS, Limits, PersistentPool
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A

REPO = Path(__file__).resolve().parents[3]
TARGET = "tests.unit.test_337_converter_limits:worker_target"
THREAD_VARIABLES = (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "DOCLING_NUM_THREADS",
)
FALLBACK_TEXT = "read without docling " * 5


def _settings(**over) -> Settings:
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        **{**SETTINGS_03A, **over},
    )


def _spin(seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        pass


def worker_target(path: Path, deadline: float) -> ConversionResult:
    """Stands in for pipeline.convert_one: the name says what the 'file' does."""
    name = path.name
    if name == "env":
        return ConversionResult(" ".join(os.environ.get(v, "-") for v in THREAD_VARIABLES), "env")
    if name.startswith("pdf-"):
        if not process.docling_allowed():
            if name == "pdf-fallback-hangs":
                time.sleep(120)
            return ConversionResult(FALLBACK_TEXT, "pymupdf4llm@test")
        process.docling_started()
        if name in ("pdf-docling-hangs", "pdf-fallback-hangs"):
            time.sleep(120)
        if name == "pdf-docling-spins":
            _spin(120)
        process.docling_finished()
        if name == "pdf-after-docling-hangs":
            time.sleep(120)
        return ConversionResult("docling text " * 10, "docling@test")
    if name == "scan-hangs":
        time.sleep(120)
    return ConversionResult("ok " * 10, "fine")


# --- 1, 2: settings ---------------------------------------------------------------------------


def test_337_threads_default_is_an_explicit_four_and_the_cpu_limit_is_computed_from_it():
    settings = _settings()
    assert settings.convert_threads == 4
    assert settings.convert_cpu_limit_seconds is None
    assert settings.convert_cpu_limit_source == "computed"
    assert settings.convert_cpu_limit_effective == math.ceil(600 * 4 * 1.2) == 2880


def test_337_an_empty_cpu_limit_from_compose_is_computed():
    settings = _settings(convert_cpu_limit_seconds="", convert_threads=6)
    assert settings.convert_cpu_limit_effective == math.ceil(600 * 6 * 1.2)
    assert settings.convert_cpu_limit_source == "computed"


def test_337_an_explicit_cpu_limit_is_used_as_it_is():
    settings = _settings(convert_cpu_limit_seconds=3600, convert_threads=6)
    assert settings.convert_cpu_limit_effective == 3600
    assert settings.convert_cpu_limit_source == "explicit"
    assert settings.convert_cpu_limit_computed == 4320


def test_337_docling_time_must_leave_time_for_the_fallback():
    with pytest.raises(ValidationError, match="convert_docling_timeout_invalid"):
        _settings(convert_timeout_seconds=300, convert_docling_timeout_seconds=300)
    assert _settings().convert_docling_timeout_seconds == 300


def test_337_start_up_log_names_the_values_and_warns_on_a_low_explicit_limit(caplog):
    from ffcore.knowledge import ingest

    caplog.set_level(logging.INFO, logger="ffcore.knowledge.ingest")
    ingest.log_convert_settings(_settings(convert_cpu_limit_seconds=3600, convert_threads=6))
    assert "convert_threads=6" in caplog.text
    assert "convert_cpu_limit_seconds=3600 source=explicit" in caplog.text
    assert "convert_docling_timeout_seconds=300" in caplog.text
    low = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(low) == 1
    assert low[0].getMessage() == (
        "convert_cpu_limit_below_computed explicit=3600 computed=4320 "
        "timeout=600 threads=6 factor=1.2"
    )


def test_337_no_warning_for_a_computed_or_a_larger_explicit_limit(caplog):
    from ffcore.knowledge import ingest

    caplog.set_level(logging.INFO, logger="ffcore.knowledge.ingest")
    ingest.log_convert_settings(_settings())
    ingest.log_convert_settings(_settings(convert_cpu_limit_seconds=5000))
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_337_worker_start_up_logs_the_converter_settings(monkeypatch):
    from ffcore.knowledge import ingest, worker

    seen = []
    monkeypatch.setattr(ingest, "log_convert_settings", seen.append)
    monkeypatch.setattr(worker, "get_settings", lambda: _settings(fake_embed=True))
    monkeypatch.setattr(worker, "configure_logging", lambda settings: None)
    import ffcore.knowledge.models as models

    monkeypatch.setattr(models, "missing", lambda *a: [])
    import asyncio

    asyncio.run(worker.startup({}))
    assert len(seen) == 1 and seen[0].convert_threads == 4


def test_337_compose_passes_the_settings_to_backend_and_worker_and_computes_by_default():
    compose = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text("utf-8"))
    for service in ("backend", "worker"):
        env = compose["services"][service]["environment"]
        assert env["CONVERT_THREADS"] == "${CONVERT_THREADS:-4}"
        assert env["CONVERT_DOCLING_TIMEOUT_SECONDS"] == "${CONVERT_DOCLING_TIMEOUT_SECONDS:-300}"
        assert env["CONVERT_CPU_LIMIT_SECONDS"] == "${CONVERT_CPU_LIMIT_SECONDS:-}"


def test_337_env_example_has_no_fixed_cpu_limit():
    lines = (REPO / ".env.example").read_text("utf-8").splitlines()
    assert "CONVERT_THREADS=4" in lines
    assert "CONVERT_DOCLING_TIMEOUT_SECONDS=300" in lines
    assert "CONVERT_CPU_LIMIT_SECONDS=" in lines
    assert "CONVERT_CPU_LIMIT_SECONDS=3600" not in lines


def test_337_ingest_pool_gets_threads_cpu_limit_and_docling_time(tmp_path, monkeypatch):
    from ffcore.knowledge import ingest

    created = {}

    class FakePool:
        def __init__(self, **kwargs):
            created.update(kwargs)

        def convert(self, path):
            return "converted"

    monkeypatch.setattr(ingest, "PersistentPool", FakePool)
    monkeypatch.setattr(ingest, "_pools", {})
    settings = _settings(convert_threads=6, convert_docling_timeout_seconds=200)
    assert ingest.convert_bounded(tmp_path / "x.pdf", "x.pdf", settings) == "converted"
    assert created["limits"] == Limits(
        settings.convert_memory_limit_mb, math.ceil(600 * 6 * 1.2), threads=6
    )
    assert created["docling_timeout"] == 200


# --- 1: threads in the converter process -------------------------------------------------------


def test_337_converter_process_has_its_thread_count_before_imports():
    pool = PersistentPool(30, "w337-env", TARGET, Limits(threads=3))
    try:
        result = pool.convert(Path("env"))
    finally:
        pool.close()
    assert result.text_md == " ".join(["3"] * len(THREAD_VARIABLES)), result


def test_337_paddle_gets_the_thread_count(monkeypatch):
    from ffcore.knowledge.convert import ocr

    built = {}

    class FakePaddle:
        def __init__(self, **kwargs):
            built.update(kwargs)

    monkeypatch.setitem(sys.modules, "paddleocr", types.SimpleNamespace(PaddleOCR=FakePaddle))
    monkeypatch.setattr("ffcore.knowledge.models.paddle_dirs", lambda: {})
    monkeypatch.setattr(ocr, "_local", types.SimpleNamespace())
    monkeypatch.setattr(process, "_threads", 3)
    ocr._paddle()
    assert built["cpu_threads"] == 3


# --- 3, 4: Docling's own time and the fallback without Docling --------------------------------


def _pool(timeout=30, docling=2, limits=NO_LIMITS):
    return PersistentPool(timeout, "w337", TARGET, limits, docling_timeout=docling)


def test_337_docling_past_its_time_is_read_again_without_docling():
    pool = _pool(timeout=30, docling=2)
    try:
        started = time.monotonic()
        result = pool.convert(Path("pdf-docling-hangs"))
        took = time.monotonic() - started
        assert result.status == CONVERTED and result.method == "pymupdf4llm@test", result
        assert result.text_md == FALLBACK_TEXT
        assert result.warnings[0] == (
            "docling stopped: convert_docling_timeout after 2 s; read without docling"
        )
        assert took < 20
        # The next file is read with Docling again.
        assert pool.convert(Path("pdf-fine")).method == "docling@test"
    finally:
        pool.close()


def test_337_docling_at_the_cpu_limit_is_read_again_without_docling():
    pool = _pool(timeout=60, docling=50, limits=Limits(cpu_seconds=1))
    try:
        result = pool.convert(Path("pdf-docling-spins"))
    finally:
        pool.close()
    assert result.status == CONVERTED and result.method == "pymupdf4llm@test", result
    assert result.warnings[0].startswith("docling stopped: convert_cpu_limit")


def test_337_a_fallback_never_takes_the_file_past_its_timeout():
    pool = _pool(timeout=5, docling=2)
    try:
        started = time.monotonic()
        result = pool.convert(Path("pdf-fallback-hangs"))
        took = time.monotonic() - started
    finally:
        pool.close()
    assert result.status == TIMEOUT and result.error_code == "convert_timeout", result
    assert result.warnings[0].startswith("docling stopped: convert_docling_timeout")
    # Docling 2 s + the rest of 5 s for the fallback (its new process included), not 5 more.
    assert took < 5 + 2.5, took


def test_337_a_timeout_after_docling_is_a_plain_timeout():
    pool = _pool(timeout=4, docling=2)
    try:
        result = pool.convert(Path("pdf-after-docling-hangs"))
    finally:
        pool.close()
    assert result.status == TIMEOUT and result.error_code == "convert_timeout", result
    assert not any("docling stopped" in w for w in result.warnings)


def test_337_a_file_that_never_reaches_docling_has_no_fallback():
    pool = _pool(timeout=3, docling=1)
    try:
        result = pool.convert(Path("scan-hangs"))
    finally:
        pool.close()
    assert result.status == TIMEOUT and result.error_code == "convert_timeout", result


# --- 4: pdf.py announces Docling only on a text layer, and skips it when told ----------------


def _text_pdf(path: Path) -> Path:
    import fitz

    with fitz.open() as doc:
        for n in range(2):
            page = doc.new_page()
            page.insert_text((72, 72), f"Synthetic page {n + 1}: " + "lorem ipsum dolor " * 8)
        doc.save(path)
    return path


def _scanned_pdf(path: Path) -> Path:
    import fitz

    with fitz.open() as doc:
        page = doc.new_page()
        page.draw_rect(fitz.Rect(50, 50, 300, 300), color=(0, 0, 0), fill=(0.5, 0.5, 0.5))
        doc.save(path)
    return path


def test_337_text_pdf_announces_docling_and_reads_without_it_when_told(tmp_path, monkeypatch):
    from ffcore.knowledge.convert import office, pdf

    path = _text_pdf(tmp_path / "text.pdf")
    stages = []
    monkeypatch.setattr(process, "_report", stages.append)
    monkeypatch.setattr(
        office, "convert_with_docling", lambda p: ConversionResult("docling " * 20, "docling@x")
    )
    assert pdf.convert_pdf(path).method == "docling@x"
    assert stages == [process.DOCLING_STARTED, process.DOCLING_FINISHED]
    stages.clear()
    monkeypatch.setattr(process, "_docling", False)
    result = pdf.convert_pdf(path)
    assert result.ok and result.method.startswith("pymupdf4llm@"), result
    assert "Synthetic page 2" in result.text_md
    assert stages == []


def test_337_scanned_pdf_never_announces_docling(tmp_path, monkeypatch):
    from ffcore.knowledge.convert import pdf

    path = _scanned_pdf(tmp_path / "scan.pdf")
    stages = []
    monkeypatch.setattr(process, "_report", stages.append)
    monkeypatch.setattr(
        pdf, "ocr_pdf", lambda p: ConversionResult("", "ocr", status=ERROR, error_code="x")
    )
    assert pdf.convert_pdf(path).method == "ocr"
    assert stages == []


# --- 6: Installation page ----------------------------------------------------------------------


def test_337_installation_says_the_converter_settings_and_their_sum():
    settings = _settings(convert_threads=6)
    out = installation.conversion_out(settings, cores=20)
    assert out.model_dump() == {
        "threads": 6,
        "cpu_limit_seconds": 4320,
        "cpu_limit_source": "computed",
        "docling_timeout_seconds": 300,
        "timeout_seconds": 600,
        "parallel_documents": 1,
        "threads_total": 6,
        "cores": 20,
        "over_cores": False,
    }
    over = installation.conversion_out(_settings(convert_threads=8), cores=4)
    assert (over.threads_total, over.over_cores) == (8, True)
    explicit = installation.conversion_out(_settings(convert_cpu_limit_seconds=3600), cores=4)
    assert (explicit.cpu_limit_seconds, explicit.cpu_limit_source) == (3600, "explicit")


def test_337_installation_answer_carries_the_converter_settings():
    assert "conversion" in installation.InstallationOut.model_fields
