"""PDF: which tool reads it, in order of how much structure it keeps (brief 04 D2).

    Docling → pymupdf4llm → PyMuPDF text layer → PaddleOCR (only without a text layer)

Adapted from PayCore `convert/pdf.py` with its measured limits: a text layer of at least
3 × 40 characters means "not a scan"; text PDFs over 150 pages skip Docling (1-3 s per page);
a result under 40 characters falls to the next tool. Rasterizing a text-layer PDF into OCR is
the failure this order exists to prevent (PayCore: four manuals held every worker nine hours).

FOLLOWUP-337: Docling and pymupdf4llm are the layout read. Each is announced to the worker
(process.layout_started/finished), which gives the two together CONVERT_LAYOUT_TIMEOUT_SECONDS; a
PDF read again after that, or one over LAYOUT_MAX_PAGES, goes straight to the text layer.
pymupdf4llm runs without its own OCR: with it, a page with a picture took 2.4 s and 8.9 CPU
seconds instead of 0.34 s and 1.4 (measured 2026-12-17, synthetic PDF), and scans have the OCR
below. On a page with only a text layer the output is the same.
"""

import importlib.metadata
from pathlib import Path

from ffcore.knowledge.convert import office, process
from ffcore.knowledge.convert.ocr import ocr_pdf
from ffcore.knowledge.convert.types import ConversionResult

OCR_MIN_CHARS = 40
TEXT_LAYER = "pymupdf-text-layer"
DOCLING_MAX_PAGES = 150
# Above this a PDF has no layout read at all, only its text layer (2-5 ms per page measured). The
# slowest pymupdf4llm read measured (PayCore, 2 CPU, layout model, no OCR) took 1.35 s per page:
# 200 pages fit the default CONVERT_LAYOUT_TIMEOUT_SECONDS (300), 300 pages would not, and a read
# that is stopped has used its time for nothing.
LAYOUT_MAX_PAGES = 200


def native_chars(path: Path) -> int:
    import fitz

    with fitz.open(path) as doc:
        return sum(len((page.get_text("text") or "").strip()) for page in doc)


def page_count(path: Path) -> int:
    import fitz

    with fitz.open(path) as doc:
        return len(doc)


def route(path: Path) -> str:
    return "text_layer" if native_chars(path) >= OCR_MIN_CHARS * 3 else "ocr"


def _markdown(path: Path) -> tuple[str, str] | None:
    import pymupdf4llm

    try:
        chunks = pymupdf4llm.to_markdown(
            str(path), page_chunks=True, show_progress=False, use_ocr=False
        )
    except Exception:  # noqa: BLE001 - the plain text layer is the next tool
        return None
    pages = []
    for index, chunk in enumerate(chunks, start=1):
        text = str(chunk.get("text") or "").strip()
        number = (chunk.get("metadata") or {}).get("page", index)
        pages.append(f"<!-- page: {number} -->\n\n{text}\n")
    return "\n".join(pages).strip(), f"pymupdf4llm@{importlib.metadata.version('pymupdf4llm')}"


def _text_layer(path: Path) -> str:
    import fitz

    with fitz.open(path) as doc:
        return "\n".join(
            f"<!-- page: {i + 1} -->\n\n{(page.get_text('text') or '').strip()}\n"
            for i, page in enumerate(doc)
        ).strip()


def convert_pdf(path: Path) -> ConversionResult:
    if route(path) == "ocr":
        return ocr_pdf(path)
    pages = page_count(path)
    warnings: list[str] = []
    if not process.layout_allowed():
        # Read again after the layout read was stopped: the worker adds why to the warnings.
        text, method = _text_layer(path), TEXT_LAYER
    elif pages > LAYOUT_MAX_PAGES:
        warnings.append(f"layout skipped: {pages} pages > {LAYOUT_MAX_PAGES}")
        text, method = _text_layer(path), TEXT_LAYER
    else:
        if pages <= DOCLING_MAX_PAGES:
            process.layout_started("docling")
            try:
                docling = office.convert_with_docling(path)
            finally:
                process.layout_finished()
            if docling.ok and len(docling.text_md) >= OCR_MIN_CHARS:
                docling.page_count = pages
                return docling
            warnings.append(f"docling: {docling.error_code or docling.status}")
        else:
            warnings.append(f"docling skipped: {pages} pages > {DOCLING_MAX_PAGES}")
        process.layout_started("pymupdf4llm")
        try:
            markdown = _markdown(path)
        finally:
            process.layout_finished()
        text, method = markdown if markdown else (_text_layer(path), TEXT_LAYER)
    if len(text) >= OCR_MIN_CHARS:
        return ConversionResult(text, method, warnings=warnings, page_count=pages)
    # A text layer this thin after every tool: the pages are images after all.
    return ocr_pdf(path)
