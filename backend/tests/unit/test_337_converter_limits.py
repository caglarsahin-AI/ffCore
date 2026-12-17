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
# What the converter process had when it imported this module (R-337-0001 MINOR-2): a library sizes
# its thread pool on import, so the count must be in the environment before then.
THREADS_AT_IMPORT = os.environ.get("OMP_NUM_THREADS", "-")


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
    if name == "env-at-import":
        return ConversionResult(THREADS_AT_IMPORT, "env")
    if name == "pdf-dies-then-hangs":
        # R-337-0001 MAJOR-1: the first try dies in Docling (a crash, the memory limit), the
        # second, in a fresh worker, hangs there. The second try says when its layout read began.
        if not process.layout_allowed():
            return ConversionResult(FALLBACK_TEXT, "pymupdf-text-layer")
        process.layout_started("docling")
        died = path.parent / "died"
        if not died.exists():
            died.write_text("x")
            time.sleep(5)
            os._exit(1)
        # Whole or not at all: the worker may be killed while it writes.
        (path.parent / "second-layout.part").write_text(str(time.time()))
        os.replace(path.parent / "second-layout.part", path.parent / "second-layout")
        time.sleep(120)
    if name.startswith("pdf-"):
        if not process.layout_allowed():
            if name == "pdf-fallback-hangs":
                time.sleep(120)
            return ConversionResult(FALLBACK_TEXT, "pymupdf-text-layer")
        process.layout_started("docling")
        if name in ("pdf-docling-hangs", "pdf-fallback-hangs"):
            time.sleep(120)
        if name == "pdf-docling-spins":
            _spin(120)
        process.layout_finished()
        if name.startswith("pdf-markdown-"):
            # Docling failed at once; pymupdf4llm reads in the same layout time.
            process.layout_started("pymupdf4llm")
            if name == "pdf-markdown-hangs":
                time.sleep(120)
            process.layout_finished()
            return ConversionResult("markdown text " * 10, "pymupdf4llm@test")
        if name == "pdf-after-layout-hangs":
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
    with pytest.raises(ValidationError, match="convert_layout_timeout_invalid"):
        _settings(convert_timeout_seconds=300, convert_layout_timeout_seconds=300)
    assert _settings().convert_layout_timeout_seconds == 300


def test_337_start_up_log_names_the_values_and_warns_on_a_low_explicit_limit(caplog):
    from ffcore.knowledge import ingest

    caplog.set_level(logging.INFO, logger="ffcore.knowledge.ingest")
    ingest.log_convert_settings(_settings(convert_cpu_limit_seconds=3600, convert_threads=6))
    assert "convert_threads=6" in caplog.text
    assert "convert_cpu_limit_seconds=3600 source=explicit" in caplog.text
    assert "convert_layout_timeout_seconds=300" in caplog.text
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
        assert env["CONVERT_LAYOUT_TIMEOUT_SECONDS"] == "${CONVERT_LAYOUT_TIMEOUT_SECONDS:-300}"
        assert env["CONVERT_CPU_LIMIT_SECONDS"] == "${CONVERT_CPU_LIMIT_SECONDS:-}"


def test_337_env_example_has_no_fixed_cpu_limit():
    lines = (REPO / ".env.example").read_text("utf-8").splitlines()
    assert "CONVERT_THREADS=4" in lines
    assert "CONVERT_LAYOUT_TIMEOUT_SECONDS=300" in lines
    assert "CONVERT_CPU_LIMIT_SECONDS=" in lines
    assert "CONVERT_CPU_LIMIT_SECONDS=3600" not in lines


def test_337_ingest_pool_gets_threads_cpu_limit_and_docling_time(tmp_path, monkeypatch):
    from ffcore.knowledge import ingest

    created = {}

    class FakePool:
        def __init__(self, **kwargs):
            created.update(kwargs)

        def grow(self, size):  # 320b: a new pool takes the converter size runs asked for
            created["size"] = size

        def convert(self, path):
            return "converted"

    monkeypatch.setattr(ingest, "PersistentPool", FakePool)
    monkeypatch.setattr(ingest, "_pools", {})
    settings = _settings(convert_threads=6, convert_layout_timeout_seconds=200)
    assert ingest.convert_bounded(tmp_path / "x.pdf", "x.pdf", settings) == "converted"
    assert created["limits"] == Limits(
        settings.convert_memory_limit_mb, math.ceil(600 * 6 * 1.2), threads=6
    )
    assert created["layout_timeout"] == 200


# --- 1: threads in the converter process -------------------------------------------------------


def test_337_converter_process_has_its_thread_count_before_imports():
    pool = PersistentPool(30, "w337-env", TARGET, Limits(threads=3))
    try:
        result = pool.convert(Path("env"))
    finally:
        pool.close()
    assert result.text_md == " ".join(["3"] * len(THREAD_VARIABLES)), result


def test_337_the_thread_count_is_in_the_environment_when_the_converter_is_imported():
    pool = PersistentPool(30, "w337-import", TARGET, Limits(threads=3))
    try:
        result = pool.convert(Path("env-at-import"))
    finally:
        pool.close()
    assert result.text_md == "3", result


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


def test_337_onnxruntime_sessions_get_the_thread_count(monkeypatch):
    """pymupdf4llm's layout model runs on onnxruntime, which does not read OMP_NUM_THREADS."""
    made = []

    class Options:
        def __init__(self):
            self.intra_op_num_threads = 0

    class Session:
        def __init__(self, path, sess_options=None, providers=None):
            made.append((path, sess_options, providers))

    fake = types.SimpleNamespace(SessionOptions=Options, InferenceSession=Session)
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    monkeypatch.setattr(process, "_threads", None)
    process.set_threads(3)
    fake.InferenceSession("model.onnx", providers=["cpu"])
    own = Options()
    own.intra_op_num_threads = 1
    fake.InferenceSession("ocr.onnx", own)
    assert made[0][1].intra_op_num_threads == 3 and made[0][2] == ["cpu"]
    assert made[1][1].intra_op_num_threads == 1  # a session that sized itself keeps its size


# --- 3, 4: the layout read's own time, and the text layer after it --------------------------


def _pool(timeout=30, layout=2, limits=NO_LIMITS):
    return PersistentPool(timeout, "w337", TARGET, limits, layout_timeout=layout)


def test_337_docling_past_the_layout_time_is_read_from_the_text_layer():
    pool = _pool(timeout=30, layout=2)
    try:
        # A ready worker first: a file's time starts once its worker is ready (R-337-0001 MINOR-1)
        assert pool.convert(Path("warm")).ok
        started = time.monotonic()
        result = pool.convert(Path("pdf-docling-hangs"))
        took = time.monotonic() - started
        assert result.status == CONVERTED and result.method == "pymupdf-text-layer", result
        assert result.text_md == FALLBACK_TEXT
        assert result.warnings[0] == (
            "layout stopped: convert_layout_timeout in docling after 2 s; read from the text layer"
        )
        assert took < 20
        # The next file gets its layout read again.
        assert pool.convert(Path("pdf-fine")).method == "docling@test"
    finally:
        pool.close()


def test_337_pymupdf4llm_past_the_layout_time_is_read_from_the_text_layer():
    pool = _pool(timeout=30, layout=2)
    try:
        result = pool.convert(Path("pdf-markdown-hangs"))
        assert pool.convert(Path("pdf-markdown-fine")).method == "pymupdf4llm@test"
    finally:
        pool.close()
    assert result.status == CONVERTED and result.method == "pymupdf-text-layer", result
    assert result.warnings[0] == (
        "layout stopped: convert_layout_timeout in pymupdf4llm after 2 s; read from the text layer"
    )


def test_337_layout_at_the_cpu_limit_is_read_from_the_text_layer():
    pool = _pool(timeout=60, layout=50, limits=Limits(cpu_seconds=1))
    try:
        result = pool.convert(Path("pdf-docling-spins"))
    finally:
        pool.close()
    assert result.status == CONVERTED and result.method == "pymupdf-text-layer", result
    assert result.warnings[0] == (
        "layout stopped: convert_cpu_limit in docling; read from the text layer"
    )


def test_337_the_text_layer_read_never_takes_the_file_past_its_timeout():
    pool = _pool(timeout=5, layout=2)
    try:
        # A ready worker first: a file's time starts once its worker is ready (R-337-0001 MINOR-1)
        assert pool.convert(Path("warm")).ok
        started = time.monotonic()
        result = pool.convert(Path("pdf-fallback-hangs"))
        took = time.monotonic() - started
    finally:
        pool.close()
    assert result.status == TIMEOUT and result.error_code == "convert_timeout", result
    assert result.warnings[0].startswith("layout stopped: convert_layout_timeout in docling")
    # Layout 2 s + the rest of 5 s for the text layer (its new process included), not 5 more.
    assert took < 5 + 1.5, took


def test_337_a_layout_read_stopped_on_the_second_try_is_read_from_the_text_layer(tmp_path):
    """R-337-0001 MAJOR-1: a worker that converted files before dies in Docling; the fresh worker's
    try hangs there too. Its layout time counts from the file's start, not from the second try,
    and the text layer is read after it."""
    pool = _pool(timeout=60, layout=8)
    try:
        assert pool.convert(Path("warm")).ok
        result = pool.convert(tmp_path / "pdf-dies-then-hangs")
        stopped = time.time()
    finally:
        pool.close()
    assert result.status == CONVERTED and result.method == "pymupdf-text-layer", result
    assert result.text_md == FALLBACK_TEXT
    assert result.warnings[0] == (
        "layout stopped: convert_layout_timeout in docling after 8 s; read from the text layer"
    )
    assert any(w.startswith("first try: worker died") for w in result.warnings), result.warnings
    # The first try took 5 of the 8 s: the second try's layout read has what is left, not 8 more.
    # A slow start of the fresh worker may use up the rest: then it is stopped before it says when
    # its layout read began.
    marker = tmp_path / "second-layout"
    if marker.exists():
        second = float(marker.read_text())
        assert stopped - second < 6, stopped - second


def test_337_a_text_layer_worker_that_is_not_ready_says_so():
    """R-337-0001 MINOR-3: the text-layer worker's start is not the file's timeout."""
    pool = _pool(timeout=30, layout=1)
    try:
        assert pool.convert(Path("warm")).ok
        pool.start_timeout = 0.001
        result = pool.convert(Path("pdf-docling-hangs"))
    finally:
        pool.close()
    assert result.status == ERROR and result.error_code == "convert_worker_start_timeout", result
    assert result.warnings[0].startswith("layout stopped: convert_layout_timeout in docling")
    assert not any("exceeded 30 s" in w for w in result.warnings), result.warnings


def test_337_a_text_layer_worker_that_dies_starting_says_so():
    pool = _pool(timeout=30, layout=1)
    try:
        assert pool.convert(Path("warm")).ok
        pool.target = "tests.unit.no_such_module_337:worker_target"
        result = pool.convert(Path("pdf-docling-hangs"))
    finally:
        pool.close()
    assert result.status == ERROR and result.error_code == "worker_died", result
    assert result.warnings[0].startswith("layout stopped: convert_layout_timeout in docling")
    assert not any("exceeded 30 s" in w for w in result.warnings), result.warnings


def test_337_a_timeout_after_the_layout_read_is_a_plain_timeout():
    pool = _pool(timeout=4, layout=2)
    try:
        result = pool.convert(Path("pdf-after-layout-hangs"))
    finally:
        pool.close()
    assert result.status == TIMEOUT and result.error_code == "convert_timeout", result
    assert not any("layout stopped" in w for w in result.warnings)


def test_337_a_file_that_never_starts_a_layout_read_has_no_second_read():
    pool = _pool(timeout=3, layout=1)
    try:
        result = pool.convert(Path("scan-hangs"))
    finally:
        pool.close()
    assert result.status == TIMEOUT and result.error_code == "convert_timeout", result


# --- 4: pdf.py announces each layout read, skips it when told or when the PDF is long ---------


def _text_pdf(path: Path, pages: int = 2) -> Path:
    import fitz

    with fitz.open() as doc:
        for n in range(pages):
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


def _text_and_picture_pdf(path: Path) -> Path:
    """A text layer and, below it, a picture of other text (what pymupdf4llm would OCR)."""
    import fitz

    with fitz.open() as src:
        shot = src.new_page(width=300, height=120)
        shot.insert_text((10, 60), "Picture text: invoice 4711", fontsize=14)
        pix = shot.get_pixmap(dpi=150)
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "Synthetic text layer: " + "lorem ipsum dolor " * 8)
        page.insert_image(fitz.Rect(72, 300, 372, 420), pixmap=pix)
        doc.save(path)
    return path


def _report_into(stages):
    return lambda kind, step=None: stages.append((kind, step))


def test_337_text_pdf_announces_its_layout_reads_and_reads_the_text_layer_when_told(
    tmp_path, monkeypatch
):
    from ffcore.knowledge.convert import office, pdf

    path = _text_pdf(tmp_path / "text.pdf")
    stages = []
    monkeypatch.setattr(process, "_report", _report_into(stages))
    monkeypatch.setattr(
        office, "convert_with_docling", lambda p: ConversionResult("docling " * 20, "docling@x")
    )
    assert pdf.convert_pdf(path).method == "docling@x"
    assert stages == [(process.LAYOUT_STARTED, "docling"), (process.LAYOUT_FINISHED, None)]
    stages.clear()
    monkeypatch.setattr(
        office, "convert_with_docling", lambda p: ConversionResult("", "docling@x", status=ERROR)
    )
    assert pdf.convert_pdf(path).method.startswith("pymupdf4llm@")
    assert [s for s in stages if s[0] == process.LAYOUT_STARTED] == [
        (process.LAYOUT_STARTED, "docling"),
        (process.LAYOUT_STARTED, "pymupdf4llm"),
    ]
    stages.clear()
    monkeypatch.setattr(process, "_layout", False)
    result = pdf.convert_pdf(path)
    assert result.ok and result.method == "pymupdf-text-layer", result
    assert "Synthetic page 2" in result.text_md
    assert stages == []


def test_337_scanned_pdf_never_announces_a_layout_read(tmp_path, monkeypatch):
    from ffcore.knowledge.convert import pdf

    path = _scanned_pdf(tmp_path / "scan.pdf")
    stages = []
    monkeypatch.setattr(process, "_report", _report_into(stages))
    monkeypatch.setattr(
        pdf, "ocr_pdf", lambda p: ConversionResult("", "ocr", status=ERROR, error_code="x")
    )
    assert pdf.convert_pdf(path).method == "ocr"
    assert stages == []


def test_337_a_long_pdf_skips_the_layout_read(tmp_path, monkeypatch):
    from ffcore.knowledge.convert import pdf

    monkeypatch.setattr(pdf, "LAYOUT_MAX_PAGES", 3)
    path = _text_pdf(tmp_path / "long.pdf", pages=4)
    stages = []
    monkeypatch.setattr(process, "_report", _report_into(stages))
    result = pdf.convert_pdf(path)
    assert result.ok and result.method == "pymupdf-text-layer", result
    assert result.warnings == ["layout skipped: 4 pages > 3"]
    assert "Synthetic page 4" in result.text_md
    assert stages == []


def test_337_layout_max_pages_is_measured_against_the_layout_time():
    from ffcore.knowledge.convert import pdf

    # PayCore's slowest pymupdf4llm read (2 CPU, layout model, no OCR): 1.35 s per page.
    assert pdf.DOCLING_MAX_PAGES < pdf.LAYOUT_MAX_PAGES == 200
    assert pdf.LAYOUT_MAX_PAGES * 1.35 < _settings().convert_layout_timeout_seconds


def test_337_pymupdf4llm_runs_no_ocr_and_keeps_the_text_layer(tmp_path):
    import pymupdf4llm

    from ffcore.knowledge.convert import pdf

    path = _text_and_picture_pdf(tmp_path / "picture.pdf")
    text, method = pdf._markdown(path)
    assert method.startswith("pymupdf4llm@")
    assert "Synthetic text layer" in text
    assert "4711" not in text  # the picture is not OCR'd here; scans have their own OCR
    plain = _text_pdf(tmp_path / "plain.pdf")
    default = pymupdf4llm.to_markdown(str(plain), page_chunks=True, show_progress=False)
    ours, _ = pdf._markdown(plain)
    # On a page with a text layer only, the text is what pymupdf4llm gives with its defaults.
    assert all(str(c["text"]).strip() in ours for c in default)


def test_337_a_2000_page_attachment_gives_content_and_the_next_attachment_starts(
    tmp_path, monkeypatch
):
    import asyncio
    import uuid
    from types import SimpleNamespace

    from ffcore.knowledge import ingest, jobs

    _text_pdf(tmp_path / "big.pdf", pages=2100)
    ek = "Bu ek kendi başına okunacak kadar uzun bir metin. " * 6
    (tmp_path / "ek.md").write_text(ek, "utf-8")
    monkeypatch.setattr(jobs, "ATTACHMENTS_S", 120)

    class Rows:
        def __init__(self):
            self.rows = []

        async def execute(self, statement):
            return None

        async def flush(self):
            return None

        def add(self, row):
            self.rows.append(row)

    session = Rows()
    settings = SimpleNamespace(text_normalize_tr=False, convert_timeout_seconds=600)
    started = time.monotonic()
    texts = asyncio.run(
        ingest._attachment_texts(
            session,
            SimpleNamespace(id=uuid.uuid4()),
            ["big.pdf", "ek.md"],
            tmp_path,
            settings,
            ingest.convert_inline,
        )
    )
    took = time.monotonic() - started
    big, ek = session.rows
    assert big.convert_engine == "pymupdf-text-layer", big.gate2_reason
    assert big.convert_seconds < 60, big.convert_seconds
    assert ek.gate2_reason != ingest.ATTACHMENT_BUDGET and ek.convert_engine == "markdown"
    assert took < 120
    direct = ingest.convert_inline(tmp_path / "big.pdf", "big.pdf", settings)
    assert direct.ok and "Synthetic page 2100" in direct.text_md
    assert direct.warnings == ["layout skipped: 2100 pages > 200"]
    assert texts is not None


# --- 6: Installation page ----------------------------------------------------------------------


def test_337_installation_says_the_converter_settings_and_their_sum():
    settings = _settings(convert_threads=6)
    out = installation.conversion_out(settings, cores=20, parallel_documents=1)
    assert out.model_dump() == {
        "threads": 6,
        # FOLLOWUP-339: no console value here, so the environment's.
        "threads_source": "environment",
        "threads_stored": None,
        "threads_error": None,
        "threads_environment": 6,
        "threads_max": 64,
        "cpu_limit_seconds": 4320,
        "cpu_limit_source": "computed",
        "layout_timeout_seconds": 300,
        "timeout_seconds": 600,
        "parallel_documents": 1,
        "threads_total": 6,
        "cores": 20,
        "over_cores": False,
    }
    over = installation.conversion_out(_settings(convert_threads=8), cores=4, parallel_documents=1)
    assert (over.threads_total, over.over_cores) == (8, True)
    explicit = installation.conversion_out(
        _settings(convert_cpu_limit_seconds=3600), cores=4, parallel_documents=1
    )
    assert (explicit.cpu_limit_seconds, explicit.cpu_limit_source) == (3600, "explicit")


def test_320b_installation_counts_the_widest_sources_documents_times_threads():
    """K-106-0097 (2): documents at once is the largest parallel_documents of the active sources;
    the sum and the warning follow it."""
    out = installation.conversion_out(_settings(convert_threads=6), cores=16, parallel_documents=3)
    assert (out.parallel_documents, out.threads_total, out.over_cores) == (3, 18, True)
    fits = installation.conversion_out(_settings(convert_threads=4), cores=16, parallel_documents=4)
    assert (fits.threads_total, fits.over_cores) == (16, False)


def test_337_installation_answer_carries_the_converter_settings():
    assert "conversion" in installation.InstallationOut.model_fields
