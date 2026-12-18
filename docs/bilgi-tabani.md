# Knowledge base (FFCore Knowledge, packages 04a and 04b)

Documents are uploaded, converted, checked by three quality gates, chunked, embedded in process
and searched with hybrid retrieval and a reranker. Documents never leave the installation:
conversion, embedding and reranking run locally. The defaults below are measured values (taken
over from the PayCore deployment); changing one is a decision, not a tuning knob.

## Three layers

| Layer | Where | Content | Rebuilt |
|---|---|---|---|
| raw | `KNOWLEDGE_STORAGE_DIR/raw/{project}/{kb}/{source}/{document}/original.<ext>` | the uploaded or fetched file, byte for byte; the stored name is ours, never the user's | only when the source changes |
| silver | `KNOWLEDGE_STORAGE_DIR/silver/{project}/{kb}/{source}/{document}.md` (+ `.raw.md`) | converted, cleaned Markdown with a frontmatter (breadcrumb, ACL, gate decisions, converter, `normalizer_config_id`); `.raw.md` is the converter output before cleanup, followed by the attachment texts that the mail cleaning changed, as they were before it | `make reindex LAYER=silver`, from raw |
| gold | Postgres `chunks` (+ the vector store) | chunks, vectors, BM25 tsvector | `make reindex LAYER=gold`, from silver |

`make reindex PROJECT=<key> KB=<key> LAYER=silver|gold [FULL=1]` (tools container) queues the
job; the worker log shows `reused=N embedded=M`. A long rebuild works in slices of about five
minutes and lets waiting uploads in between; documents uploaded after it started are not part of it
(they are new already). A document whose embedding does not fit a slice goes on in the next one
(347, "Embedding longer than a slice"). A document that takes longer than 50 minutes is given up with the error
`item_timeout` and the rest goes on: after a silver rebuild its status is `timeout`
(`make reconvert … PRESET=timeout` tries it again), after a gold rebuild `failed` (the next gold
rebuild with `FULL=1` does). It is not found by search until then.

One document does not end a rebuild (04-8). An error nobody expected is written on the document as
`ingest_failed` with the type of the error, never its message, and the rest goes on; the worker log
counts such documents (`failed=N` for gold). Two things do end it: a database that cannot be
reached, and five documents in a row that failed because of the vector store or the embedding
service (`vector_store_error`, `vector_store_unavailable`, `embedding_failed`, …). The job then
fails with that code, and the documents after the fifth stay as they were. Repair the service and
start the **same** rebuild again: it begins from the first document, and vectors that were already
computed are reused. After a stopped silver rebuild of **All documents** do not start one without
that option: it takes only the documents that failed, and the ones that were not reached keep their
old text without a sign of it. (A data source's silver run goes on where it stopped:
[veri-kaynaklari.md](veri-kaynaklari.md).) `vector_store_rejected` is different: the store is up
and refuses this one document, so it counts as the document's own failure. A proxy in front of
your own Qdrant must accept bodies of at least 32 MB, Qdrant's own limit; FFCore sends about 7 MB.

A document whose current version could not be converted stays `failed` or `timeout`: a gold rebuild
does not bring back the text of the version before. Its old silver file stays on disk until the
document is converted again or deleted, and goes with it.

NUL characters and lone surrogates (half of a broken emoji) are removed from the text, the
attachment texts, the title and the metadata before silver and the database, because neither can
hold them. Raw keeps them, and `normalizer_config_id` does not change: such a text never reached
the index before.

**State of a rebuild (10-5).** The knowledge base keeps its latest rebuild in `last_reindex`
(`GET …/knowledge-bases/{kb_id}`), from the console, the API or the command line; the console shows
it under **Rebuild a layer**. `documents` is the number in scope when it was asked for (counted
again when it starts), `done` the number processed, `failed` the ones that did not succeed. Open
the document list or the ingest report to see which. The state is:

- `queued`: waits for the worker, which does one ingest job at a time.
- `running`: the counters move after each document, at most every 5 seconds. When nothing moved
  for 10 minutes the console says that the rebuild likely waits for its turn in the ingest queue
  or works on a long document (up to 50 minutes). Once the API no longer counts it as holding the
  lock (below), the console says it is taken as stopped; check the worker log.
- `completed`: every document had its turn. With `failed` above 0 the console does not say
  "Completed" but how many failed.
- `failed`: the rebuild itself stopped; `error` is the code. Documents done until then stay done.
- `cancelled` (FOLLOWUP-323): stopped on request. A rebuild nobody works on ends at once: a
  queued one, and one whose next slice waits in the queue. One at work sets `cancel_requested`
  and stops after the document at work, before it queues another slice. The
  documents done are rebuilt, the rest keep their earlier layer and stay searchable; nothing is
  half done. To finish the work, start the same rebuild again.

When the database is away at the moment a rebuild ends, its end cannot be written and the state
stays `running`; the console then shows the 10 minute note. The worker log has the reason. Such a
record keeps the lock until it counts as abandoned (below); **Cancel rebuild** ends it before.

**One rebuild at a time per knowledge base (FOLLOWUP-323).** While a rebuild is `queued` or
`running` and not abandoned, a new one of the same knowledge base is refused with 409
`reindex_running` (API and `make reindex`, exit 2) and the console closes **Rebuild** and says why;
`ReindexStatus.locked` says whether the lock holds. Other knowledge bases rebuild meanwhile, on the
same ingest queue: their slices, a data source's and uploads take turns, so a rebuild may wait for
hours without moving. Abandoned is measured as for a data source run:

- a rebuild nobody works on (`queued`, its next slice waits in the queue, or its worker shut down
  and the queue gives the slice to the next worker) holds the lock for 25 hours, as long as the
  queue keeps its job;
- a slice at work holds it for the job timeout (one hour, after which the worker stops the slice
  and the state becomes `failed`) and 10 minutes more; past that its worker is gone.

An abandoned record no longer holds the lock: a new request takes its place, and the older job,
if it ever runs, stops before its first document (`reindex_superseded`, a warning in the worker
log with both job ids). **Cancel rebuild** (`POST …/reindex/cancel`) ends a rebuild without waiting
for that. The 10 minute note of the console is information only; it does not open **Rebuild**.
A worker that is killed without a shutdown (out of memory, `kill -9`) writes nothing: its slice
counts as at work and the lock is given up after the job timeout and 10 minutes.

The counts cover every document of the knowledge base, also the ones a reader may not open:
`documents`, `done` and `failed` are `null` for everyone but the project admin, and the console
then says that it does not show them. The record holds no names and no content.

**Which documents a rebuild takes.** Silver: the failed, timed-out and waiting ones and
those a stopped worker left unfinished (`gated`, `chunking`, `embedding`), with `FULL=1` every
document. Gold: the indexed ones and those that wait for the rest of their
vectors (`embedding`), with `FULL=1` every document that has silver
text, also after a failure, except a failed document whose silver text is of an older version or
was refused by the gates (04-8). The answer of `POST …/reindex` gives this number.

**Document list.** `GET …/documents?limit=1-200&offset=N` gives one page, ordered by file name,
with `total`; `document_id=<id>` gives the page that holds that document. Without `limit` the
answer has every document. `total` counts only the documents the caller may read.

A silver rebuild converts a document's attachments again with it, in the order of its first ingest
(04-6). An attachment whose raw file is gone is recorded as `file_missing` and the rest goes on; a
full raw run of its data source brings the file back. The attachments of one document share 20
minutes of conversion: those not started by then are recorded as `attachment_budget` (before
0.2.6: `timeout`), and the document is indexed without them.

Deleting a document (or its knowledge base) removes its silver file and `.raw.md` at once; raw
stays on disk (it is the only copy of what the source gave, D3) and is removed by the operator's
runbook (FOLLOWUP-133).

### Targeted reconversion (04b)

`make reconvert PROJECT=<key> KB=<key> PRESET=<preset>` (or `POST …/reindex` with
`{"layer": "silver", "preset": "<preset>"}`) reconverts from raw only the documents one problem
hit, whatever their status:

| Preset | Documents |
|---|---|
| `encoding` | failed with `encoding_undecodable` |
| `timeout` | status `timeout` |
| `mhtml` | converted as MHTML (`convert_engine` `mhtml…`, or sniffed `multipart/related`) |
| `engine:<name>` | `convert_engine` exactly `<name>` (e.g. `engine:docling`) |

Any other value is refused (`preset_unknown`); a preset with `layer: gold` is
`preset_requires_silver`. The response's `documents` is the number the preset selects. The
personnel-data rule of a silver reindex applies (`prsim_requires_ner`).

## Ingest from a raw-staging tree (`ingest-raw`, package 19)

A connector or a consumer that already has the content (PayCore's raw layer) writes a
**raw-staging tree**: each document is a file with `<file>.meta.json` beside it
(`source` as `<kind>:<space>`, `source_item_id`, optional `title`, `breadcrumb`, `source_url`,
`updated_at_source`, `attachments` as file names in the same directory). Other meta fields are
ignored. Then:

```
python -m ffcore.cli ingest-raw --project <p> --kb <kb> --raw-dir <tree, read-only>   --acl <role> --sources <kind:space> ... [--limit N] [--manifest-out <file>] [--text-filter pii_ner|pii_regex] [--accept-personnel-data]
```

- Every file goes through C6 `ingest_from_raw` with a named text filter, by default `pii_ner` (08 full
  1b): e-mail, phone, national id, IBAN, card (regex) and person names (the API's NER over
  `POST /api/v1/internal/guardrails/ner`), redacted to `[CODE]` before silver is written, so
  silver, `.raw.md` and gold are masked; raw stays byte for byte; the document records
  `metadata.text_filter = "pii_ner@<version>"`. A name never overrides a regex finding. Masking
  cannot be turned off: the only other choice is `--text-filter pii_regex` (below). The NER is checked before the first file:
  unreachable or not configured stops the run (`ner_unavailable`; with a PRSIM source
  `prsim_requires_ner`, before the database), a tree is never half name-masked.
- What the NER finds is kept in Postgres (04-10, table `ner_results`), for data sources and
  `ingest-raw` alike: a silver rebuild of unchanged text does not ask the model again. A row
  holds category, offsets and score under a keyed hash (HMAC with a key derived from
  `SECRET_KEY`); no text, name, document or project. The hash covers the model, `NER_REVISION`,
  the category list, the window settings and the `transformers`, `tokenizers` and `torch`
  versions, so a change of any of them asks again. Each silver run and rebuild asks the model once
  before it uses a kept result: an API on another model (`ner_model_mismatch`, logged as
  `ner_store_check_failed`) fails the run's documents even when every text is kept. The regex
  identifiers and the rule that joins both are worked out on every run. A row that does not fit
  the text is logged (`ner_store_record_broken`) and asked again; when the table cannot be read or
  written the model answers and the document goes on. A failed NER is never kept.
- Each slice of a silver run logs `silver_ner ... stored=<n> asked=<n>`: texts taken from the table
  and texts the model was asked. Rows nobody read for 90 days go with the daily pass (03:00 UTC,
  `ner_store_purged rows=<n>`), also while `RETENTION_DRY_RUN=true`. The rows of a deleted
  document stay too until then: nothing in them leads to the document without `SECRET_KEY`.
  Emptying the table is safe and, like changing `SECRET_KEY`, only costs the time of asking again.
- `pii_ner` is the default in every profile, airgap included: without the NER weights (or an
  API that answers NER) a default `ingest-raw` stops with `ner_unavailable` whatever the source.
  `GUARDRAIL_EGRESS_NER=false` (airgap) is about egress, not ingest.
- `--text-filter pii_regex` (FOLLOWUP-174) is for sources without person data (for example a
  product documentation space) on an installation without NER: identifiers are masked as above,
  person names are not looked for, no NER is called, and documents record `pii_regex@2`. A
  personnel-data source (PRSIM, by source or path) is still refused (`prsim_requires_ner`): it
  needs `pii_ner` or the M3 flag. Choosing the filter is the operator's statement that the
  sources carry no person data: no NER runs, so names in them stay as written. The regex
  identifiers (card, IBAN, national id, e-mail, phone) are still masked; the run does not stop
  on them (stopping on customer data is the personnel-data path's rule, below).
- `--accept-personnel-data` is the M3 measurement mode: it keeps `pii_regex` (identifiers only,
  person names not masked) so the measured manifest stays as it was, and is logged as such. With
  an explicit `--text-filter pii_ner` it is refused (`text_filter_conflict`, exit 2).
  Documents ingested before 08 full 1b keep `pii_regex`; a silver reindex applies today's version
  of the filter the document records, to its text and its metadata, and updates the version.
  Version 2 (0.2.5) also finds a card number next to other digits. A run never processes a record
  written under another filter: the same bytes recorded as `pii_regex` in a `pii_ner` run (or the
  other way round, or with an older version until a silver reindex updates it) are refused as
  `text_filter_mismatch`, counted, and the record stays as it is (a PRSIM record from the M3 mode
  is never retried with names unmasked).
- Reindex is inside the same boundary: `make reindex LAYER=silver` refuses with
  `prsim_requires_ner` (exit 2, nothing queued or touched) when a personnel-data record written
  with `pii_regex` (the M3 mode) is in its scope; `python -m ffcore.cli reindex ...
  --accept-personnel-data` runs it in the M3 mode, logged with the number of such records
  (`records=N`) and audited as `reindex_personnel_data_accepted` (system actor; layer, `full`
  and the count, never a file name or content). The flag concerns the silver reconversion only:
  with `--layer gold` it is refused (`flag_not_applicable`, exit 2). A reindex requested through
  the API with such a record in scope is refused at the endpoint with 409 `prsim_requires_ner`
  before anything is queued (the API has no M3 flag; the job checks again).
- Under `INGEST_NAME_MASKING=false` (package 325, [veri-kaynaklari.md](veri-kaynaklari.md)
  "Person names off for the installation") `--text-filter pii_ner` (the default) is applied as
  `pii_regex`: no NER is asked, documents record `pii_regex@<version>` with
  `text_filter_requested: pii_ner`, and the manifest's `text_filter` is the applied one. A PRSIM
  source is accepted as with `pii_ner`. A record of the same bytes written earlier with
  `pii_ner` is not `text_filter_mismatch`: it is `unchanged` (or retried) and takes `pii_regex`
  at its next silver conversion; a silver reindex does not refuse it (`prsim_requires_ner`). The
  customer-data stop stays.
- Attachment file names are masked too: in a personnel-data source (PRSIM) the shown name
  (attachment record, silver heading, chunk breadcrumb) is `Ek <n>`; in other sources the name
  goes through the text filter with `_` and `-` read as spaces. The raw file keeps its name.
- The record key is the path inside the tree; an unchanged file (same sha256) is `unchanged`
  and not processed again. The breadcrumb from the meta file is used when given.
- Refused, counted, never silently skipped: `path_outside_base` (symlink, `..`, outside the
  tree), `too_large` (Kapı 0 limits), `meta_missing`, `meta_invalid`, `source_not_selected`,
  `prsim_requires_ner` (PRSIM while names cannot be masked). In a personnel-data source (PRSIM,
  with `pii_ner` or in the M3 mode) a card number, IBAN or national id stops the run
  (`customer_data_suspected`). The file's text and its meta fields are checked; the knowledge
  base id is not (about 1 in 430 random ids read as a valid card number, FOLLOWUP-248).
- The output is counts only. The manifest (`--manifest-out`, never under the tree) holds stage
  (`full` or `stage0-pipeline-evidence` with `--limit`), per-source documents and chunks, current
  statuses, `failed`/`timeout`, refusals, `text_filter` (the run's), `text_filters` (documents
  and chunks per filter the documents carry), `text_filter_mismatch` and `raw_manifest_sha256`.
- Deleting a document keeps raw and silver files (FOLLOWUP-133).

## Fed by a data source (package 16)

A knowledge base can also be fed by data sources (network folder; Confluence, Jira and SharePoint
follow): their items enter through the same pipeline (`ingest_from_raw`, C6), named
`<source key>/<item id>` and carrying `metadata.source`, `source_item_id` and `source_url`.
`make sync … LAYER=silver|gold` reprocesses one source's documents only; `make reindex` still
covers the whole knowledge base. A knowledge base fed by an active data source cannot be
deleted (`409 knowledge_base_has_sources`). Permissions, schedules and the safe delete rule:
docs/veri-kaynaklari.md.

## Conversion

The first bytes decide, the extension only breaks ties: an MHTML web archive saved as `.doc` is
read as HTML. Text is decoded strictly (UTF-8, then cp1254 line by line); a file that is neither
fails with `encoding_undecodable` instead of entering the index with broken letters.

| Format | Tool |
|---|---|
| PDF with a text layer | layout read (Docling, then pymupdf4llm), then the PyMuPDF text layer (never OCR); over 150 pages Docling is skipped, over 200 the layout read (see "Converter limits") |
| scanned PDF (text layer under 120 characters) | PaddleOCR `tr`, at most `OCR_PDF_MAX_PAGES` (200) pages, truncation stated |
| DOCX, PPTX, HTML | Docling |
| Markdown (`.md`, `.markdown`) | as written (decoded, not fenced), engine `markdown`; no Docling and no weights (04b-2, FOLLOWUP-87) |
| e-mail `.eml` / `.msg` | stdlib / extract-msg, HTML bodies as visible text |
| draw.io (compressed or not), `.vsdx` | stdlib XML; every label is a row of a one-column table |
| txt, log, json, xml, yaml | as text, fenced |
| old Office (`.ppt`, `.vsd`, binary `.doc`), video | skipped with `libreoffice_unavailable` / `video_disabled` (see "Video") |
| archives, spreadsheets, csv, sql, images, binaries | skipped with `out_of_scope` / `binary` |
| any format whose name carries a secret | skipped with `name_secret` (see the gates below) |

Every file converts in a worker process with `CONVERT_TIMEOUT_SECONDS` (600); past it the process
is killed, the document is `timeout` and the next file goes on. A `timeout` is not retried by a
plain reindex. The file's time starts when its worker reports ready: a fresh worker's spawn and
imports are bounded separately by `CONVERT_WORKER_START_TIMEOUT_SECONDS` (60); past it the worker
is killed and the document fails with `convert_worker_start_timeout`. Docling and PaddleOCR load
on the first file that needs them, so that load still counts against the file's timeout
(about 66 s measured in a fresh process, well inside 600).

Limits, each a recorded refusal with a code (the file's content is never in the message):

| Limit | Default | Code |
|---|---|---|
| One upload request, checked before the body is parsed | `UPLOAD_MAX_REQUEST_BYTES` (516 MiB) | HTTP 413 `request_too_large` |
| One file (Kapı 0; streamed to disk, nothing stored past it) | 5 MB plain text, 500 MB others | `too_large` |
| ZIP containers (docx, pptx, vsdx): members, expanded bytes, per-member ratio | 10 000, 512 MiB, 100x | `archive_too_many_members`, `archive_too_large`, `archive_ratio` |
| draw.io diagram payload inflated | 64 MiB | `diagram_too_large` |
| PDF pages, page size rendered at 150 dpi | 5 000, 40 M pixels | `pdf_too_many_pages`, `pdf_page_too_large` |
| Converter process address space (not its real memory) | `CONVERT_MEMORY_LIMIT_MB` (32768) | `convert_memory_limit` |
| Converter CPU per file | `CONVERT_CPU_LIMIT_SECONDS` (empty: computed, see below) | `convert_cpu_limit` |
| Layout read of a text-layer PDF (Docling and pymupdf4llm together) | `CONVERT_LAYOUT_TIMEOUT_SECONDS` (300) | `convert_layout_timeout`, then the text layer |
| Worker container memory (one converter process per document converted at once; docs/kurulum.md) | `WORKER_MEM_LIMIT` (17g) | `worker_died` |

One worker process converts many files, and the address space belongs to the process (04-9). With
Docling and PaddleOCR loaded it is several times the real memory (measured: 10 to 11 GB for 2 to
3 GB), so `CONVERT_MEMORY_LIMIT_MB` is far above `WORKER_MEM_LIMIT`, which protects the machine. A
process that has used 90 % of its address space (half of it after a failed file) is replaced. A
file that fails with `convert_memory_limit` or `worker_died`, or with any code in such a process,
is tried once more in a fresh process when the process had converted other files before; both tries
share the file's `CONVERT_TIMEOUT_SECONDS`, and when the rest is too short the code of the first
try stays. What fails there is the file's own failure. The worker log says
`convert_worker_replaced` (`after=full` when the file itself was fine); after every file
it means that the limit is too low for the models. An attachment that could not be converted has the code as its
`gate2` reason.

### Converter limits

Three settings of the installation (FOLLOWUP-337, 0.2.6), read by the ingest worker and shown on
the console's Installation page; they are changed in the environment file and take effect when the
backend and the worker start again. The thread count is the exception (FOLLOWUP-339): it can also be
set on the Installation page, see "Thread count from the console" below.

- **`CONVERT_THREADS` (4).** Threads of one converter process: torch, OpenMP, MKL, OpenBLAS,
  numexpr, Docling (`DOCLING_NUM_THREADS`), onnxruntime (pymupdf4llm's layout model, which reads
  none of the variables: every session that did not choose its size gets this number) and PaddleOCR
  (`cpu_threads`). The worker sets them before it imports a converter, so they hold from its first
  file. Measured on pymupdf4llm (40 synthetic pages, 7 cores): 1, 2 and 4 threads used 1.0, 2.4
  and 4.8 cores, unset 4.1 to 4.2 whatever OpenMP was told. An explicit number: FFCore does not pick
  it from the machine's cores. Documents converted at
  the same time × this number should stay within the cores; the Installation page shows the sum and
  warns above it; its documents at once are the largest `parallel_documents` of the active data
  sources (1 without any, 320b). The cores there are what the backend container
  sees (`sched_getaffinity`); the ingest worker's container may be limited differently.
- **`CONVERT_CPU_LIMIT_SECONDS` (empty).** CPU seconds one process may use for a file: a second
  try or the text-layer read below runs in a new process with the same limit. Empty, it is
  `CONVERT_TIMEOUT_SECONDS × CONVERT_THREADS × 1.2` (2880 with the defaults), so a file that keeps
  its threads busy meets the wall-clock timeout first. CPU seconds add up over every thread: a fixed
  3600 ran out after about three minutes on a converter that used twenty cores. An explicit value
  is used as it is; below the computed one the worker logs at start-up
  `convert_cpu_limit_below_computed explicit=… computed=… timeout=… threads=… factor=1.2`. The start-up
  line `convert_settings` names every value in effect and whether the limit is `explicit` or
  `computed`.
- **`CONVERT_LAYOUT_TIMEOUT_SECONDS` (300).** The layout read of a PDF with a text layer: Docling
  (up to 150 pages) and then, when Docling gives nothing usable, pymupdf4llm, both in this one time,
  counted from the file's start. It must be below `CONVERT_TIMEOUT_SECONDS`, or the backend and the
  worker do not start (`convert_layout_timeout_invalid`).

**Thread count from the console (FOLLOWUP-339).** One rule: a value saved on the Installation
page wins for the whole installation (no project has its own); without one `CONVERT_THREADS`
counts. The page shows the value in effect and where it comes from (from the console or from the
environment), next to the environment's value.
- *Who:* a superadmin with write access saves a value (1 to 64) or removes it ("Return to the
  environment value"). A read-only superadmin and project administrators see the value and its
  source and change nothing (403). Each save and each return is an audit event
  (`set_convert_threads` / `reset_convert_threads`) with the old and the new value and their source.
- *When:* the ingest worker reads the value before every file it converts; no restart. A file being
  converted finishes with its value. When the value differs from the running converters', those
  processes are closed after their files (an idle one at once) and new ones are started with the
  new value; each loads its models again once (about a minute). The new ones wait for places, so
  no more processes are alive than documents converted at once (docs/kurulum.md, "Ingest worker
  memory"). With the same value nothing is reloaded.
  Files converted at the same time around a change (several documents in parallel) use the value
  read last: a file that read the old value before the change converts with the new one, so the
  process is not replaced back and forth. A file whose converter process was closed meanwhile asks
  for the current one once more; closed again, the document fails with `convert_pool_closed` (a
  conversion error like any other, in its row and the run's errors).
- *CPU limit:* unless `CONVERT_CPU_LIMIT_SECONDS` is set, it is computed from the value in effect.
- *Upper bound 64:* one converter process converts one file; past 64 threads the libraries gain
  nothing on one document and only contend. Above the cores the page warns, before and after saving,
  and saves anyway.
- *Fail-loud:* the environment's value is never used in place of the console's.
  - A stored value that is not a whole number within 1..64 (a row changed by hand): the document
    ends `failed` with the code `installation_setting_invalid` (not the document's fault, the next
    run takes it again); an attachment is skipped with the same reason; the log line starts with the
    code and names the stored value. The Installation page stays up: its conversion section says
    "stored value refused" with the value and the code, and a superadmin with write access repairs
    it there, by saving a value or with "Return to the environment value" (the audit shows the old,
    refused value).
  - When the database does not answer, the file fails as before (log `convert_threads_unreadable`
    with the error's type); the job is not recorded on the document.
  - Each file's log line `convert_threads value=… source=…` says what it ran with; the start-up line
    `convert_settings` names the environment's values.

**Long PDFs have no layout read.** Over `LAYOUT_MAX_PAGES` (200, in `convert/pdf.py`) a text-layer
PDF goes straight to its text layer, with the warning `layout skipped: <n> pages > 200`. The slowest
pymupdf4llm read measured took 1.35 s per page (PayCore, 2 CPU): 200 pages fit 300 s, a longer PDF
would use its layout time and be stopped anyway, and its document's other attachments would wait
for nothing. The text layer reads 2 to 5 ms per page (a 2 100-page PDF in seconds).

**Text layer after a stopped layout read.** When the layout read is stopped, by its time
(`convert_layout_timeout`), by the CPU limit (`convert_cpu_limit`) or by the file's timeout
(`convert_timeout`), whichever tool was reading, the worker process is killed and the PDF's text
layer is read in a new process. When that text is too thin (under 40 characters), the PDF is OCR'd
as before, in the same remaining time. The file's time with the defaults:

| Step | Time |
|---|---|
| Layout read (Docling, then pymupdf4llm) | at most 300 s from the file's start |
| Text layer, new process included | the rest of 600 s, at least 300 s (measured 2 to 5 ms per page) |
| OCR when the text layer is too thin | what the text layer left of the same rest |

The file never takes longer than `CONVERT_TIMEOUT_SECONDS` in all; when the second read does not
finish either, the file is `timeout`. The result says what happened in its warnings, first line
`layout stopped: <code> in <docling or pymupdf4llm>[ after <n> s]; read from the text layer`, its
engine is `pymupdf-text-layer` (or the OCR engine), and the worker logs `convert_layout_stopped`.
Headings and tables are missing from such a text; after raising `CONVERT_LAYOUT_TIMEOUT_SECONDS`, a
reconversion (`preset=engine:pymupdf-text-layer`) reads them again. A scanned PDF never starts a
layout read, so it has no second read: it is OCR'd as before, and a stop there is the file's code.
When a worker that converted files before dies or hits its memory limit, the file is tried once
more in a fresh one, in the same time and the same layout time; a layout read stopped there is also
read from the text layer, and the earlier try's warnings follow the first line as `first try: …`.
When the text layer's new process does not start, the file says so with that process's own code
(`convert_worker_start_timeout` or `worker_died`), after the `layout stopped` line.
Office files keep Docling for their whole time.

**pymupdf4llm runs without OCR.** By default it OCRs pictures on pages that have a text layer. On a
synthetic PDF with a picture on each page that took 2.4 s and 8.9 CPU seconds per page instead of
0.34 s and 1.4 (measured 2026-12-17); on pages with only a text layer the output is the same. Text
inside such pictures is not read (Docling does not read it either, `do_ocr` off); scanned PDFs keep
their own OCR.

## Quality gates

Each gate keeps its own status (`ok`, `flagged`, `skipped`) and reason; nothing is deleted, and
the `ingest_gate_stats` view counts source × gate × reason (per gate the totals equal the
documents).

- Kapı 0 (scope, before conversion): a name that carries a secret (`name_secret`, checked first:
  the `secrets` rule's API token findings, i.e. vendor keys, 32+ hex, high-entropy and named
  short tokens; the password-keyword rule does not count here, so `password-reset-guide.md`
  passes, and an API token after a password keyword still counts, so `password-<key>.txt` is
  refused; only the file name counts, not the folders of a raw-ingest path such as
  `confluence/DEMO/2001/2001.md`, so a key in a folder name is not caught here; the value is
  not stored), binaries, out-of-scope formats, size (plain text 5 MB,
  others 500 MB). The name is shown in every SOURCES block that cites the document, so a key in
  it would leave with the answer. At egress `secrets` skips the name where it heads its source
  (docs/guardrail.md "Document names at egress"); every other rule still checks it.
- Kapı 1 (document): empty, too short (30 tokens; a short body passes when its attachments have
  text), template, duplicate of another document's text (`duplicate_of:<id>`; the first owner
  keeps it; the texts of the usable attachments count too, as they were before the mail cleaning,
  so the same body with another attachment is another document), language not in `ALLOWED_LANGUAGES` (`tr,en`; a text with
  neither Turkish nor English function words is left to Kapı 2; when the whole
  text has too few, its running text may also name the language, see "Short records"). A Turkish
  ending after an apostrophe (`ATM'in`, `POS'a`) does not count as an English word, and one chance
  hit such as `on` (ten) does not make a text in Turkish letters foreign (04-7). These rules only
  add: a text that version 0.2.4 admitted is still admitted, in any language. A record of
  Turkish mixed with technical English counts as Turkish when both function-word ratios are under
  0.05, it holds at least three different Turkish function words and a letter such as `ğ`, `ı` or
  `ş`, and no letter that Turkish does not have. Its chunks are judged one by one: Turkish in a
  chunk of its own is searched; a short Turkish text in one chunk with a log can stay out with
  it (`no_prose`), and a log chunk over 2000 characters is searched with a flag.
- Kapı 2 (text quality, document and chunk): empty, title only, too short (20 tokens),
  `boilerplate` (over 60 % link lines; a table row is one when most of its cells are links),
  `code_heavy` (over 50 % code lines; outside a
  ```` ``` ```` or `~~~` fence a Markdown heading line, `#` to `######` followed by a space and
  text, is not a code line, so an unfenced `# text` shell comment is not one either, while
  `#include`, `#!/bin/sh` and a bare `#` are; inside a fence `# text` is a code line; the fence
  lines themselves are not, since plain text arrives wrapped in one fence; after a fence that
  never closes the in-fence rule applies), `no_prose`
  (function-word ratio under 0.05, the higher of the Turkish and the English one since
  04b-2 FOLLOWUP-145: flagged from 2000 characters, skipped below).
- Tables (04-9): a text under 2000 characters of which most lines are Markdown table rows is
  `flagged` with `no_prose`, so it is searched, when it has three rows (the header counts), ten different
  words of three letters or more, more letters than digits (link addresses do not count), and not
  a time with a log level in most rows. Any other short table without prose stays out: a small
  one, one that repeats the same words, one of numbers, a log. From 2000 characters a document is
  `flagged` whatever its table holds, and these rules decide for each of its chunks: a long table
  of numbers can be an indexed document without a searched chunk. A table in a Confluence panel
  (`> | a | b |`) is judged in the same way.
- Short records (04-6): the function-word share behind `no_prose` is also measured in the running
  text alone: without headings, `- Field: value` lines, mask tokens (`[PERSON]`) and bare
  addresses, which diluted it in short tickets. A text under 2000 characters that still has too
  few is accepted when Turkish sentences hold at least half of its words. A sentence stands in one
  line and ends with a verb form (`yüklendi`, `gerekiyor`, `rica ederim`, `tanımlanması`); it has
  three words and a full stop, or five words without one. Of the lines without a full stop only
  the longest per verb counts, so a list such as `<store> … tamamlandı` stays out, as do tables,
  link lists, menus, code and other languages. The rule prefers a noisy text to a lost record.
  - Accepted although they are lists: event lines of five or more words with different verbs, and
    list lines of three or more words that end with a full stop.
  - Still left out: Turkish typed without Turkish letters, texts made of imperatives only
    (`güncelleyin`), short lines without full stops, sentences broken over several lines, and
    English without function words.

  The rule is the same for documents, chunks and attachments, and has no setting.
- Weak body, good attachment (04-6): when Kapı 2 rejects the body for any reason and at least one
  attachment passed its own Kapı 2, the document is indexed with `gate2` `flagged` and the body's
  reason. The weak body chunk still stays out of the index; the attachment's chunks are searched.
  The rule is the same for data sources and `ingest-raw` (an upload has no attachments). A Kapı 1
  rejection (template, duplicate, language) stays final.
- Mail noise (04-7): after the mask and the format cleanup, and before the gates, the text of
  `.msg` and `.eml` files loses what repeats or carries no content. In a record's body the same
  happens only to a mail that is pasted with its header block (sender, date, and a subject or a
  recipient; Turkish or English), and only when the sender or a recipient has an address (`@`,
  `[EMAIL_ADDRESS]`) or a line such as `-----Original Message-----` stands above it. A form with
  `Gönderen`, `Alıcı` and `Tarih` is no mail and stays as it is.
  - **Repeated messages:** over the body and the attachments, in that order, a message is kept
    once. Copies are compared without line breaks and `>`. Of a quote that is partly the same only
    the same paragraphs go. A message whose only copy is in a quote stays, with its sender, date
    and subject; the To and Cc lines go when the header has an address. The same text with another
    date is another message; a comment has the date of its heading. One answer that a person gives
    to two questions in the same message stays twice.
  - **Signatures:** only at the end of a message, only after a known closing (`Saygılarımla`,
    `Best regards`, `--`), and only when something above the closing is more than a greeting.
    Every line must have the form of a signature line: a label with its value (`Tel: …`), an
    e-mail address, a phone number, a site, a street, a title, a company or a name. Without a label
    a number is a phone only when it starts with `+`, `(`, `0` or is `[TR_PHONE]`. An IP address, a
    date or any other number without a label is content and keeps the whole block (`Kasa Sunucusu`,
    then `192.168.10.25`). One line must prove the signature: a labelled phone or e-mail, the
    sender's name, `[PERSON]` or a company ending such as `A.Ş.`; a phone or an e-mail address
    without a label proves it only together with a name or a title, and a site without a label
    never does. `Teşekkürler` and then `Yazıcı Bozuk` stays.
  - **Legal notices:** only at the end of a message, after a known opening (`Bu e-posta`,
    `This e-mail`), with a phrase that only a notice has (`yalnız alıcısı içindir`, `intended
    solely`), and only when every sentence is part of it. A sentence that reports something
    (`gönderilmiş`, `düşüyor`, `was rejected`) keeps the whole block, and so does a Turkish request
    for anything but what a notice asks (`kapatın`, `kaldırılmalı`; not `siliniz`).
  - **When in doubt the text stays:** a signature that stays costs less than a finding that goes.
    Messages under eight words are not compared by text alone, and a short answer that Kapı 2
    accepts only together with its quote keeps the quote.
  - **What is searched stays searched:** a copy goes only for one that Kapı 2 finds `ok`, both by
    itself and in its chunk. When a message would stand in no searched chunk after the cleaning,
    because the chunks are packed differently, the cleaning of that text is taken back. This is
    checked with the chunk size the knowledge base has at that moment; after a change of the chunk
    size run the silver layer, not only gold.
  - **What you see:** an attachment that holds nothing new has `gate2` `skipped` with
    `duplicate_in_document`. `metadata.mail_clean_counts` counts the removed `quotes`,
    `signatures` and `notices`. The removed text stays in `.raw.md`, masked like silver, and the
    file itself stays in raw.
  - **Limits:** a signature without a closing line or without a proof stays, also one whose only phone
    has no label and starts with another digit (`444 0 000`). A finding written
    like a name directly between the closing and a phone line (`Yazıcı Bozuk`, then `Tel: …`)
    cannot be told from a name and goes. When the description repeats a mail without its header,
    the mail's sender and date are only in `.raw.md`. Two undated quotes that are equal after the
    mask are one message. Mails of different records are not compared.

  The rule has no setting. Documents that exist get it with a silver run over **All documents**.
- Attachments are shown with their document in the console and in `DocumentOut.attachments`: shown
  name (`Ek <n>` for personnel data), converter, Kapı 0 and Kapı 2 with the reason. The list holds
  the attachments that reached this document. What Kapı 0 refused at the source before the
  download (images, archives, old files) is in the data source's item list.
- Data dumps (attachments): `data_dump:encoded|log|stack_trace|structured|tabular`; the owning
  document is still indexed, the attachment is not.

## Chunking

Heading-aware, greedy packing from `chunk_size` (400 tokens) up to 1.5 × that (600), no
overlap, counted with the embedding model's own tokenizer (`FAKE_EMBED=1` uses the estimate
max(words × 1.6, characters / 6)). The 600 covers the whole embedded text: the breadcrumb
(`Knowledge base › file › section`; attachments get `Ek: <file>`) plus the body. The section
part is structure only (FOLLOWUP-108): a Markdown heading of at most 60 characters, an article as
`Madde N - Title` up to the first colon (plain text writes `Madde 2 - Süre: <clause>`); a longer
heading keeps only its number (`Madde 5`, `3.2`) and one without a number stays out of the
breadcrumb, still in the body. Over-long text
is split by paragraph, sentence and word, a table between its rows with the header in every chunk
(04-9; a table is a row with its `|---|` rule below; a header over a quarter of the limit is not repeated, a row over the limit is split by word, with the header in every piece), and a word longer than the limit by the tokenizer
itself; nothing is cut. A breadcrumb taking more than half of the limit fails the document with
`chunk_breadcrumb_too_long`. On reindex a chunk
whose text and embedding model are unchanged takes its vector over; a new embedding model
re-embeds everything.

### Several documents at once (320b)

A data source's silver and gold runs, and a knowledge base rebuild, work on several documents at
the same time: as many as the document's data source says (`parallel_documents`, 1 to 8, default
3; docs/veri-kaynaklari.md); a document without a source (an upload, `ingest-raw`) goes alone. The
conversion, the masking calls and the waits for the database and the store overlap; the documents
are still counted in their order. Whether a document is a copy (`text_hash`, `duplicate_of`) is
decided in that order too: a document waits for the ones begun before it, whatever way they end,
and that wait is not part of its `ITEM_TIMEOUT_S`. With 1 and with 3 a corpus ends the same
(states, chunks, vectors, copies); only `reused` and `embedded` can split differently (a vector is
taken over from another document only once that one is written). Chunking runs in the worker's
event loop and does not get faster.

The converter pool of the ingest worker holds up to that many processes: one more starts only
when every other one is busy, and none stops while the worker runs (each keeps its models). A
process that dies (memory) fails its file with `worker_died` (or `convert_memory_limit`); the
files beside it go on, and nothing is tried again in silence beyond the one fresh-process try
described above. The removed setting `CONVERT_PARALLELISM` was never read; a worker or API that
still finds it in its environment logs `convert_parallelism_unused` once at start.

With the embedding group of 327: the group is still sent at the latest `GROUP_WAIT_S` after its
first document was put, whichever document in flight is running then. "After a failure" is in
the order of the documents: the one counted after a failed document is finished alone, even when
it ran beside it. When five errors in a row stop the run, every document in flight first ends
its conversion: one waiting for its gold is `failed` with `run_stopped`, one that ended is counted
as it ended, and none after them is begun. A stop therefore waits for the slowest document in
flight (measured: 0.8 s for a slowest of 0.8 s). That wait is not bounded by `ITEM_TIMEOUT_S`: a
document's wait for the ones begun before it is not part of its time, so in theory the chain of
documents in flight can take up to `parallel_documents` × `ITEM_TIMEOUT_S`. In practice the long
part, the conversion, runs before that wait, and a stop waits about as long as the slowest
conversion in flight (R-320b-0001). A document in flight keeps its database connection while it
converts and its gold takes another: the ingest worker opens up to 2 × 8 + 4 = 20 connections
(other processes keep SQLAlchemy's 15); Postgres needs them within its `max_connections`
(docs/kurulum.md, "Database connections").

## Embedding and search

- Embedding: `EMBED_MODEL` (`BAAI/bge-m3`, dense 1024 + sparse) in the API process only, one
  call at a time, never on the event loop. The ingest worker calls `POST /internal/embed`.
  Changing the model means a migration for `EMBED_DIM` and `make reindex LAYER=gold FULL=1`.
  The whole chunk is read (up to the model's 8192 tokens; `chunks.embed_max_tokens`). Vectors from
  before 0.2.5 hold the first 512 tokens; those of longer chunks are made again by a full gold or
  silver reindex.
- Embedding groups (327): a request holds at most `EMBED_BATCH_SIZE` texts (default 64, also the
  most `POST /internal/embed` takes; a larger value stops start-up). A gold or silver rebuild and
  a data source's silver or gold run put the chunks of several documents into one request, so
  records of two or three chunks no longer send two or three texts at a time. A text gets the
  same vector either way (same model, same weights; only its neighbours in the model's batch
  change: dense cosine ≥ 0.9999, the same sparse tokens). A gold run embeds the next documents'
  chunks first and then publishes the documents one by one, in order, as before. A silver run
  converts the documents of a group one after the other, then embeds, then publishes each: its
  counters and the progress on the screen move when a group is done (up to 64 documents, and at
  the latest one minute after the group's first document waits: a timer, also while the next
  document is still converting), one per document, in order. If the job is cut meanwhile (its
  time limit, a worker restart), the documents waiting for their group are not done: the run goes
  on with them the next time, at most a minute of waiting documents again, nothing lost; a
  document made in that run still counts as added. It goes ahead only after a success: the first
  document of a run, and each one after a document that failed, is finished alone, so an outage
  of the store or the embedding service still stops the run after five errors in a row (04-8):
  the documents not begun stay as they were, and those of an outage that began in the middle of a
  group, converted and waiting for it, are `failed` with `run_stopped`, listed in the run's
  errors, and taken again by the next run (their item is not marked done). The group call
  itself is not counted in any document's own time limit, but in the slice's (next point); each of
  its requests has the embedding client's own time limit (15 minutes). A gold run embeds ahead within the time of the group's first
  document, so it takes ahead only the documents whose texts fit what is left of the group (a
  large document waits for a group of its own). A group request that fails fails no document: each document of the group
  then asks for its own texts, and only a document whose text breaks the call gets the error
  (`embedding_failed`, as before). Reused vectors (unchanged text, same model) are not asked for.
  One uploaded document still sends its own request.
- Embedding longer than a slice (347): no embedding request starts after the first ten minutes of
  a slice. A document that still needs vectors then keeps the ones it has in `chunks`, is neither
  counted nor an error, and goes on in the next slice from its silver: it is not converted again
  and no text is embedded twice. Documents in flight beside it do the same, and no new one is
  started, so at most twice the source's `parallel_documents` less one go on this way. Every slice
  gets at least one step further (a document counted, a silver text written or a request
  answered); one that did not by then may ask once more. When the embedding service does not
  answer, that request fails its document (`embedding_failed`), and five in a row end the run
  (04-8): the slice still ends well before the worker's job limit. An uploaded document of that size goes on in further jobs at the end of the queue.
  The worker log has a line for each stop, `embedding_paused document=<id> stored= left=`.
  **Until such a document is whole, search does not find it**, also in a gold rebuild, where it
  was found before: a document of 9,000 chunks at 0.43 s a chunk takes about seven slices, and
  uploads take their turn in between. When the run ends without finishing it (cancel, an error,
  a newer rebuild in its place), it is `failed` with `run_stopped`; a silver rebuild without
  **All documents**, or the source's next silver run, finishes it with the vectors it has. In the
  end its vectors from earlier slices count as `reused`.
- Model threads (K-106-0066): `MODEL_THREADS` sets the number of torch threads the API process
  gives the embedding model, the reranker and NER; empty keeps torch's own default (as before).
  The API logs the number in effect at start-up (`model_threads=N source=MODEL_THREADS` or
  `source=torch_default`). The vectors do not depend on it. Measure on the installation's machine
  before changing it; the ingest worker loads no model and does not read it.
- Step timing (326): `INGEST_STEP_TIMING=true` writes one line per document when it is done,
  `ingest_steps document=<id> convert_ms= mask_ms= chunk_ms= embed_ms= db_ms= vector_ms= group=<id>`,
  and one line per embedding group, `ingest_embed_group group=<id> texts= requests= failed=
  embed_ms= prepare_ms= documents=<ids>`. A group's time is not divided among its documents:
  `embed_ms` of a document is its own requests only (usually 0 in a group), `group=` names the
  line with the group's time, and `prepare_ms` is what finding the group's texts took (reading
  silver and chunking ahead). Ids and numbers only, never a name or text; the log scrubber may
  mask digits of an id that look like a card number. Off by default, and off measures nothing.
- Vector store: `VECTOR_BACKEND=pgvector` (default, `chunks.embedding` + HNSW) or `qdrant`
  (dense + sparse; compose profile `qdrant`, `QDRANT_URL`, and `qdrant` in
  `ALLOWED_INTERNAL_HOSTS`). No automatic choice and no fallback between them.
- Qdrant's open files (04-8): Qdrant keeps many files open for each collection. With the common
  limit of 1024 a load of some thousand documents ends in `vector_store_error` on every later
  write. The `qdrant` service of the compose file sets 65536. If you run your own Qdrant, give it
  the same limit: `ulimits: nofile: {soft: 65536, hard: 65536}` in compose,
  `--ulimit nofile=65536:65536` with `docker run`, `LimitNOFILE=65536` in a systemd unit. Create
  the container again after the change; a restart keeps the old limit. To check, read the limit
  and the number in use:

  ```bash
  docker exec <qdrant container> grep "open files" /proc/1/limits
  docker exec <qdrant container> sh -c 'ls /proc/1/fd | wc -l'
  ```
- Postgres keeps both halves of every embedding whatever the driver: the dense vector in
  `chunks.embedding` and the bge-m3 sparse weights in `chunks.sparse` (04b). A chunk whose text
  and model did not change takes both over at a gold reindex, so Qdrant reuses vectors too.
- Search: the query passes the same normalizer as silver (format cleanup, and the Turkish
  layer when `TEXT_NORMALIZE_TR` is on); a vector leg and a lexical leg
  (Postgres BM25 for pgvector, bge-m3 sparse inside Qdrant) are fused by RRF (k = 60) into 30
  candidates; the reranker (`BAAI/bge-reranker-v2-m3`) scores them and only those at or above
  `RERANK_MIN_SCORE` (0.1) are returned. With the reranker on, the embedding score never
  pre-filters (single threshold rule); with it off, only `default_min_score` applies.
- Every search writes one `kb_queries` row: the 30 candidates with both scores, what each
  threshold removed, latency and `run_id`.
- Newest first (`by_recency`) orders by the document's source date, `updated_at_source`: an
  upload form field, `PATCH …/documents/{id}`, or a connector's metadata (`ingest_from_raw`).
  Without it the date is unknown (`null`), listed after dated sources and shown as "unknown
  date" to the model; the upload time is never used in its place (FOLLOWUP-101).
- Model weights live in the `model_cache` volume, never in the image. Keep it when closing a
  stack (`docker compose down`, not `down -v`).

## Video (04b-2)

`VIDEO_TRANSCRIPT_ENABLED` is `false` (default) and a video (`mp4 m4a mov mkv avi wav mp3`) is
recorded at Kapı 0 as `video_disabled`, counted in the ingest report, never dropped silently.
This build has no transcriber (faster-whisper is a separate change, with its own approval), so
setting it to `true` stops start-up with `video_transcriber_unavailable`. Once a transcriber is
part of the build, `make reconvert PRESET=video` (or the `video` preset of `POST …/reindex`)
converts exactly the documents that were `video_disabled`.

## Turkish normalizer layer (`TEXT_NORMALIZE_TR`, 04b-2)

Off by default. On, silver and every query get PayCore's deterministic layer A on top of format
cleanup: circumflexes are folded (`kâr` → `kar`, `hâlâ` → `hala`, `Â` → `A`, `Î` → `İ`), in
prose only; fenced and inline code and URLs keep their exact form. The known cost is that
`kâr`/`kar` become one word. PayCore's lexicon layers (B-D) are not part of it.

The form is recorded as `normalizer_config_id`: `format-v1`, or `format-v1+tr-a1` with the layer,
on the knowledge base, every document, the silver frontmatter and every `kb_queries` row. A
search while an indexed document is in another form answers 409 `normalizer_config_mismatch`
(no mixed-form results): after changing the setting, run `make reindex PROJECT=… KB=…
LAYER=silver FULL=1`, which rebuilds silver from raw under the new setting; the 409 message
names the same command. Without `FULL=1` the documents whose raw did not change are not rebuilt
and the 409 stays.

## Thresholds per embedding model (04b-2)

Only measured values; "not measured" stays empty, never a guessed number.

| Embedding model | Reranker | Rerank floor (`RERANK_MIN_SCORE`) | Embedding `min_score` |
|---|---|---|---|
| `BAAI/bge-m3` | `BAAI/bge-reranker-v2-m3` | 0.1 (PayCore's measurement) | not measured; with the reranker on it does not filter (single threshold rule) |
| `intfloat/multilingual-e5-large` | none | not measured | not measured (the Turkish embedding comparison runs on the target machine) |

`GET …/knowledge-bases/{kb_id}/query-stats?days=30` (readers, 1-365 days) gives what a screen
needs to say "X % of queries are below the threshold": number of queries, zero-result count and
ratio, per score kind (rerank, embedding) how many queries had one, how many are below the
threshold in force (`RERANK_MIN_SCORE`; the knowledge base's `default_min_score`, `null` when it
has none) and the 10/50/90th percentiles of the best score per query, plus the table row of the
knowledge base's embedding model. It only informs; no threshold is changed by it.

## Who changes a document's ACL (04b)

Only a project admin changes a document's ACL. There are two ways, and both pass the same role
check: `PATCH …/documents/{id}` with `acl_roles`, `acl_users` or `acl_open`, and an upload under
the name of an existing document.

- An upload under an existing name that sends an ACL different from the document's is 403
  `insufficient_role` for anyone but an admin; nothing is written. An upload without ACL fields
  keeps the document's ACL (the `analyst` default is for new documents only).
- An upload under the name of a document the caller cannot read is 409 `document_name_taken`;
  the document's content, version and ACL stay. The answer shows that the name exists, nothing
  more. A project admin is exempt, so a document readable by named users only (which hides it
  from the admin too) can still be replaced.
- The same exemption holds for one document: a project admin (a superadmin's grant counts as
  admin) gets, changes and deletes a document readable by named users only through
  `GET`, `PATCH` and `DELETE …/documents/{id}`. Everyone else gets 404 `document_not_found`, as
  for a missing document. The document list, search and the ingest report keep the read filter
  for the admin too: the admin knows the document's id from the upload answer.
- `ingest-raw` (CLI, the operator) is not an API caller and is not affected.

## Moving vectors between drivers (`migrate-vectors`, 04b)

```bash
docker compose run --rm tools make migrate-vectors PROJECT=<key> FROM=pgvector TO=qdrant [KB=<key>] [DRY_RUN=1] [DROP_TARGET=1]
```

- Embeddings are not recomputed. pgvector → Qdrant upserts the stored dense vector, the sparse
  weights and the document ACL as it is now; Qdrant → pgvector fills `chunks.embedding` of the
  rows that lack it from the Qdrant points.
- A chunk written before 04b has no sparse weights: the migration computes those only (through
  the API's `/internal/embed`, so the backend must be up) and prints `sparse_computed=N`. A dry
  run writes nothing and prints `sparse_missing=N`.
- Per knowledge base the line shows `source`, `target`, `written`; the run exits 1 when the
  target does not hold the source's vectors, and the line says what to do for that target. A
  Qdrant collection with points of its own (an earlier run, another installation) is never
  cleaned silently: run again with `DROP_TARGET=1` (Qdrant only; the pgvector column is the
  source of truth and is never dropped). Towards pgvector a mismatch means Qdrant holds points
  of chunks that are not searchable in Postgres (document deleted or not indexed) or misses
  some: reindex those documents (`LAYER=gold`) or rebuild the Qdrant side with
  `FROM=pgvector TO=qdrant DROP_TARGET=1`.
- Run it while no ingest is running: a document being re-embedded is not searchable and is not
  counted on the pgvector side.
- The switch is `VECTOR_BACKEND` in `.env` (the operator's); going back is setting it back.
  Dense vectors, chunk text and documents on the source side never change. The one write there
  is additive: pgvector → Qdrant stores the sparse weights a pre-04b chunk lacked in
  `chunks.sparse`, and they stay even when the run ends in a mismatch (derived data, what a gold
  reindex would write). Search ACL is applied in the query on both sides.

## Ingest report (04b)

`GET …/knowledge-bases/{kb_id}/ingest-report?limit=100` counts documents by source × gate ×
status × reason (per gate the counts add up to `documents`, the shape of the `ingest_gate_stats`
view) and lists the rejected documents (the first gate that skipped them, with its reason) and
the skipped chunks (`chunk_reason`), each list up to `limit` rows with its total. Only documents
the caller may read are counted and listed.

## Model weights (offline)

Both profiles run offline: images and Compose set `HF_HUB_OFFLINE=1` and
`TRANSFORMERS_OFFLINE=1`, every loader reads a local path from the cache, and PaddleOCR gets
explicit directories under `/models/paddleocr`. Nothing downloads at run time; a missing weight
is `model_missing` with the model name and the path it was looked for in (in `/readyz`, in the
worker log at start, on the file that needed it). The tokenizer is required for every document,
so the worker does not start without it.

Weights come from one separate step, run once per installation by an operator. It connects out
(airgap: set `HF_ENDPOINT` to the internal mirror):

```bash
docker compose run --rm tools make models
```

Every Hugging Face weight is downloaded at an exact commit, never at `main` or a tag
(FOLLOWUP-262). The commits live in one place, `REVISIONS` in `backend/ffcore/knowledge/models.py`,
and equal the ones `deploy/offline/models.txt` records with each file's SHA-256 (a unit test keeps
the two equal):

| Model | Commit |
|---|---|
| `BAAI/bge-m3` (`EMBED_MODEL`) | `5617a9f61b028005a4858fdac845db406aefb181` |
| `BAAI/bge-reranker-v2-m3` (`RERANK_MODEL`) | `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` |
| `docling-project/docling-models` | `fc0f2d45e2218ea24bce5045f58a389aed16dc23` |
| `docling-project/docling-layout-heron` | `8f39ad3c0b4c58e9c2d2c84a38465abf757272d8` |
| `akdeniz27/bert-base-turkish-cased-ner` (NER) | `99995f7d2be4b3a28c74f0d36ee97f8c04ee0571` |

PaddleOCR has no upstream revision; its files are pinned by SHA-256 in `models.txt` only. The
runtime looks the weights up at the same commits. Docling looks its own weights up by the refs it
names (`v2.3.0`, `main`): `make models` writes those refs pointing at the pinned commits, and a
ref that names another snapshot is `model_revision_mismatch`. An `EMBED_MODEL` or `RERANK_MODEL`
with no pinned commit is refused with `model_revision_unpinned` (by `make models`, before
anything is downloaded, and at start-up); changing the model means adding its commit to
`REVISIONS` and its files to `models.txt` in one reviewed change.

A volume filled at `main` before these commits were pinned reports `model_missing` until
`make models` runs again. `make models` adds the pinned snapshots and deletes nothing, so the old
snapshot directories stay; `deploy/offline/verify.sh --models` names them (every snapshot file
must be in `models.txt`). Delete only each named `snapshots/<old-commit>` directory, then run
`verify.sh --models` again:

```bash
docker compose run --rm --no-deps tools sh -c \
  'rm -rf /models/huggingface/hub/models--BAAI--bge-m3/snapshots/<commit verify.sh named>'
```

Leave `blobs/` alone: the pinned snapshot links to the same blobs for every file that did not
change between the commits, and deleting one breaks it at load time (the directory still exists,
so the check passes). Unused blobs are harmless; `save.sh` packs only the files `models.txt` lists.

A subset takes `ONLY=` with a comma list of `embed`, `rerank`, `docling`, `ner`, `paddle` (for
example when the embedding and rerank weights already come from another copy):

```bash
docker compose run --rm tools make models ONLY=docling,ner,paddle
```

Without `ONLY` every group is downloaded. Each group left out is printed as `skip` with its
models; an unknown name is refused with `model_group_unknown` and the known list. After a subset
download only the downloaded groups are checked; `make models-check` lists every weight and where
it is, offline; exit 1 when one is missing. `deploy/offline/verify.sh --models` stays the check of
the files against `models.txt` (SHA-256 and size).

## Readiness

`GET /readyz` is 503 `warming` until both models are loaded (`model_missing` when a weight is
not in the cache), then checks the `chunks.embedding`
size against `EMBED_DIM`, the vector store, and (with `INFERENCE_BACKEND=ollama`) that
`OLLAMA_CONTEXT_LENGTH` is set and not below the largest needed context
(`context_configuration_invalid`): every active Ollama model's `limits.context_window` (the
console and seed field; checked without any agent, FOLLOWUP-219) and every published agent's
`limits.context_tokens` on an Ollama model. `ollama_runtime_context` (04b-2, FOLLOWUP-31) then
asks Ollama's `/api/ps` what each loaded model really runs with (`context_length`): below the
same largest needed context is `context_configuration_invalid`, a missing field
`ollama_ps_unexpected`, no answer `ollama_unreachable`; while no model is loaded the check
is skipped and names them. **Not yet verified against the pinned ollama 0.12.6 image**
(ENV-204): written to Ollama's API documentation and tested with a stand-in answer.
`ingest_queue` reports the jobs waiting in the ingest queue (information only).
`ingest_name_masking` compares `INGEST_NAME_MASKING` of the backend, the ingest worker and the
sync worker (325); different values are `ingest_name_masking_mismatch`.

## Measured

The PR description of package 04a lists the numbers measured with the real models: indexing
time of the 10-page sample contract, the rank of "fesih bildirim süresi", and `/healthz` latency
under 10 concurrent searches. Thresholds per embedding model: "Thresholds per embedding
model" above; the Turkish embedding comparison is a measurement on the target machine
(not a package deliverable).
