# Changes

Behaviour and configuration changes that a deployment or an API client notices, newest first
(handbook/RELEASE_AND_ROLLBACK.md, CHANGE_CONTROL.md). Each entry names the package and what to do,
if anything.

## 2026-12-18 · release · Version 0.2.7 (346, 347)

- **What:** a rebuild or a data source's silver run no longer ends with `run_timeout` when large
  documents are embedded (347, an error of 0.2.6), and the compose file sets Postgres's connection
  limit (346).
- **Upgrading from 0.2.6:** no Alembic revision and no mandatory change of the environment file.
  Set `FFCORE_VERSION=0.2.7`, check out tag `0.2.7`, rebuild the two FFCore images and record
  their ids in `deploy/offline/images.txt`.
- **Postgres restarts once:** its command line changed, so `up` makes the container again (the
  data stays in its volume). `max_connections` is 200 from now on; the command line wins over a
  value set earlier with `ALTER SYSTEM`, so an installation that needs more sets
  `POSTGRES_MAX_CONNECTIONS` before `up`. A compose file of your own adds the `command` line of the
  `postgres` service itself.
- **Then:** start a rebuild that ended with `run_timeout` again, with **All documents**; without it
  the documents that were not reached keep their old text. Texts already embedded are not embedded
  again.
- **Search during a rebuild:** a very large document (from about 1,400 chunks at 0.43 s a chunk)
  is embedded over several slices and is not found until it is whole, also in a gold rebuild.
- **Going back to 0.2.6:** first let a running or waiting rebuild and data source run finish, or
  cancel it: 0.2.6 cannot read where a slice of 0.2.7 stopped. **To 0.2.5:** with a compose file of
  your own, give `CONVERT_CPU_LIMIT_SECONDS` a number (3600 was its default): 0.2.5 does not start
  with an empty value. The product's own 0.2.5 compose file is not affected.

## 2026-12-18 · 347 · A slice of a rebuild no longer meets the worker's job limit

- **What:** the embedding of a silver document's group was in no time limit. Three large documents
  in flight, or one of about 7,500 chunks, kept a slice at work past the worker's hour; the whole
  rebuild ended as `run_timeout` and the vectors of that group were lost, so it stopped at the same
  place again. A gold run gave such a document up as `item_timeout` every time, and an upload of
  that size stayed `gated`.
- **Now:** no embedding request starts after ten minutes of a slice; what is left goes on in the
  next slice, from the silver text and the vectors there are (docs/bilgi-tabani.md, "Embedding
  longer than a slice"). Cancelled or ended in between, such a document is `failed` with
  `run_stopped`, never half done without a sign.
- **Log:** `embedding_paused document=<id> stored= left=`.

## 2026-12-18 · 346 · Postgres's connection limit is a setting

- **What:** `POSTGRES_MAX_CONNECTIONS` (optional, default 200) replaces the `ALTER SYSTEM` step of
  docs/kurulum.md, "Database connections".

## 2026-12-18 · release · Version 0.2.6 (04-10, 10-7, 320b, 323, 325, 326, 327, 330, 331, 337, 339)

- **What:** a data source converts several documents at once, 3 by default (320b); several
  documents go to the embedding model in one request and step times can be logged (326, 327);
  the converter has thread, CPU and layout limits (337), and its thread count is set on the
  Installation page (339), which replaces System status and shows the store, versions and models
  (10-7); one rebuild at a time per knowledge base, and it can be cancelled (323); person names at
  ingest can be turned off for the installation (325); a silver rebuild does not look for names
  twice (04-10); long texts are chunked faster (330); outbound calls build their TLS trust once
  (331). The entries below give the detail.
- **Upgrading from 0.2.5:** three Alembic revisions (`10_0004`, `320b_0001`, `339_0001`; two new
  tables and one column with a default, the migrate service runs them). Set
  `FFCORE_VERSION=0.2.6`, check out tag `0.2.6`, rebuild the two FFCore images and record their ids
  in `deploy/offline/images.txt`. A compose file of your own passes `FFCORE_VERSION` to the backend
  (10-7).
- **Environment file, before `up`:**
  - add `INGEST_NAME_MASKING=false` (or `true` to keep the names masked as in 0.2.5); without the
    line compose stops (325);
  - new and optional: `INGEST_STEP_TIMING`, `MODEL_THREADS`, `CONVERT_THREADS` (default 4;
    PayCore 6), `CONVERT_LAYOUT_TIMEOUT_SECONDS` (default 300);
  - remove `CONVERT_CPU_LIMIT_SECONDS=3600` (empty follows the threads) and `CONVERT_PARALLELISM`
    (never read; it logs `convert_parallelism_unused`);
  - `WORKER_MEM_LIMIT` is 17g for the default 3 documents at once (was 6g). Where the machine has
    less, set each source to 1 (6g) or 2 (12g) after the migration instead.
- **Database:** the ingest worker opens up to 20 connections (was 15); the FFCore processes
  together reach about 95. Raise Postgres's `max_connections` to 200 (docs/kurulum.md,
  "Database connections").
- **Start everything together:** upgrade while no data source run and no rebuild is going, and
  replace the API, the ingest worker and the sync worker at the same time.
- **Then, once:** a silver rebuild of the knowledge bases with **All documents**. It fills the
  stored name results (the next runs are shorter), applies `INGEST_NAME_MASKING` and reads
  attachments again under the new converter limits. Text inside pictures on pages that have a
  text layer is no longer read (337). Changing a source's number of documents at once, or the
  thread count, loads the converter models again once (about a minute per process).
- **Clients:** a rebuild can end `cancelled`, and starting a second one gets 409
  `reindex_running` (323). During a silver run a document can become searchable up to 60 seconds
  later (327).
- **Known:** four end-to-end accessibility checks fail on wide tables that scroll sideways (the
  table box cannot be focused with the keyboard; from 0.2.4, fixed in 0.2.8). The end-to-end
  tests ran on the source over a `0.0.0-main` image; the release image itself was not tested
  locally.

## 2026-12-17 · 04-10 · A silver rebuild does not look for names twice

- **What:** the person names the NER model finds at ingest (`pii_ner`) are kept in Postgres as
  category, offsets and score under a keyed hash of the text. A text that did not change is not
  sent to the model again; new or changed text is. Masking rules run on every rebuild as before.
  Chat and guardrails do not use it.
- **What to do:** nothing beyond the migration (`10_0004`, a new table `ner_results`). The first
  silver run after the upgrade fills it and takes as long as before; the next ones are shorter.
  No new environment key. The log line `silver_ner ... stored=<n> asked=<n>` shows the effect.
- **Good to know:** rows hold no text, name or document id and go after 90 days without a read,
  also with `RETENTION_DRY_RUN=true`; those of a deleted document too. A new `NER_MODEL`,
  `NER_REVISION`, `SECRET_KEY` or `transformers`, `tokenizers`, `torch` version asks the model
  again for every text. Each run still asks the model once, so an API on another model stops it.

## 2026-12-17 · FOLLOWUP-339 · The converter's thread count is set on the Installation page

- **New:** a superadmin with write access sets the converter's thread count for the whole
  installation on the console's Installation page (`PUT /api/v1/installation/conversion/threads`
  `{threads}`, 1..64) and returns it to the environment's value ("Return to the environment value",
  `DELETE` on the same path). Everybody else who reads the page (a read-only superadmin, a project
  administrator) gets 403 for both. Every change and every return is an audit event
  (`set_convert_threads`, `reset_convert_threads`, resource `installation_setting`) with the old and
  the new value and their source, nothing else.
- **Rule:** a value saved in the console wins; without one `CONVERT_THREADS` counts. The page and
  `GET /api/v1/installation` say which (`conversion.threads_source`: `console` or `environment`,
  additive, with `threads_environment` and `threads_max`). The other converter values stay read only
  and come from the environment.
- **When it applies:** from the next file the ingest worker converts, without a restart. A file
  being converted finishes with the value it started with. The converter process is then started
  again with the new value and loads its models once more (about a minute, only when the value
  changed). Unless `CONVERT_CPU_LIMIT_SECONDS` is set, the CPU limit per file follows the new value
  (`CONVERT_TIMEOUT_SECONDS × threads × 1.2`).
- **Warning, not refusal:** documents converted at the same time × threads above the cores is
  saved and the page warns, before saving and after. The cores are information.
- **Fail-loud:** the worker reads the value before every file (one database read); the
  environment's value is never used instead.
  - A stored value that is not a whole number within 1..64 (a row changed by hand): the document
    ends `failed` with the code `installation_setting_invalid`, an attachment is skipped with it.
    The Installation page stays up and says it (`conversion.threads_source: invalid`, with
    `threads_stored` and `threads_error`, additive); `PUT` and `DELETE` repair the row.
  - A database that does not answer fails the file; the log says `convert_threads_unreadable`.
- **To do:** run the migration (`alembic upgrade heads`, new table `installation_settings`, no
  rows). Nothing changes until somebody saves a value. Downgrade drops the table and with it a
  saved value; `CONVERT_THREADS` counts again.

## 2026-12-17 · 320b · A data source converts several documents at once

- **Faster:** a data source's silver and gold runs and a knowledge base rebuild work on several
  documents at the same time: as many as the source's new field **Documents at once**
  (`parallel_documents`, 1 to 8, default 3) says; a document without a source goes alone.
  Conversion of the same twelve sample documents with real Docling took 415 s one at a time and
  209 s three at a time (1.99x, 6 CPUs; `state/evidence/320b-mem-speed.log`). Chunking does not
  get faster (it runs in the worker's event loop).
- **Same result:** the documents are still counted in their order, the copy decision too; with 1
  and 3 a corpus ends with the same states, chunks, vectors and copies. Only the counters
  `reused` and `embedded` can split differently: a chunk's vector is taken over from another
  document only once that one is written, so with several at once a few chunks are embedded
  instead of reused (the vectors are the same). A cancel, the end of a slice and the
  five-errors-in-a-row stop start no further document and finish the ones begun: on that stop a
  document waiting for its gold is `failed` with `run_stopped` (327), so a stop waits for the
  slowest document in flight (in practice its conversion; in theory up to `parallel_documents` ×
  `ITEM_TIMEOUT_S`, docs/bilgi-tabani.md). The ingest worker opens up to 20 database connections
  (was 15); docs/kurulum.md, "Database connections", sums them up for `max_connections`.
- **API (additive):** `parallel_documents` on `DataSourceOut`, `DataSourceCreate` (default 3)
  and `DataSourceUpdate`; outside 1..8 is 422. It changes also on a source that has read.
  Console: the data source form and page. The Installation page's `conversion.parallel_documents`
  is the largest value of the active data sources (1 without any), so its documents × threads sum
  and warning follow the sources.
- **Memory:** each document converting needs its own converter process with its models.
  `WORKER_MEM_LIMIT` is now 17g in the compose file and `.env.example` (was 6g), for the default
  3; the table in docs/kurulum.md gives it for 1 to 8. A limit too small fails the document whose
  converter is killed with `worker_died`, never in silence. The first run with more documents at
  once than any before starts that many converter processes after the running files end; each
  loads its models once. Also while processes are replaced, no more are alive than the documents
  at once, so the memory limit above holds (R-339-0004). A converter process that dies takes the
  processes it started with it (R-339-0005). With FOLLOWUP-339 a document whose converter was
  closed twice by a new thread count fails with `convert_pool_closed`.
- **Removed:** `CONVERT_PARALLELISM` (it was never read). A worker or API that still finds it in
  its environment logs `convert_parallelism_unused` once at start; take the line out.
- **Upgrading:** the migration `320b_0001` gives every existing source 3. Before starting,
  either give the worker the memory (`WORKER_MEM_LIMIT`, docs/kurulum.md) or set the sources to
  what the machine holds (1 is the behaviour of 0.2.5, with 6g). An installation whose worker
  has 6 GB today (PayCore) goes from 6 to 17 GB for the default 3; where memory is tight, set
  each source to 1 or 2 instead (1 needs 6g, 2 needs 12g). Threads too: documents at once ×
  `CONVERT_THREADS` should stay within the worker's cores (PayCore: 3 × 6 = 18); the
  Installation page warns above them. PaddleOCR was not measured again for
  this change (its weights were not on the test machine); the formula uses its 1.7 GB of
  2026-10-29, to be checked on the first installation that converts scans with several at
  once. Remove `CONVERT_PARALLELISM` from `.env`.

## 2026-12-17 · FOLLOWUP-337 · Converter threads, a CPU limit that follows them, a layout time for PDFs

- **New:** `CONVERT_THREADS` (4): threads of one converter process (torch, OpenMP/MKL/OpenBLAS,
  Docling, onnxruntime, PaddleOCR), set before the converters load. An explicit number, not the
  machine's cores.
- **Changed:** `CONVERT_CPU_LIMIT_SECONDS` is empty by default and then computed:
  `CONVERT_TIMEOUT_SECONDS × CONVERT_THREADS × 1.2` (2880). The compose file no longer passes 3600.
  An explicit value below the computed one is used and warned about at the worker's start
  (`convert_cpu_limit_below_computed`). Before, a converter using about twenty cores spent 3600 CPU
  seconds in about three minutes and the file ended `convert_cpu_limit` without content.
- **New:** `CONVERT_LAYOUT_TIMEOUT_SECONDS` (300), below `CONVERT_TIMEOUT_SECONDS` or the start
  stops with `convert_layout_timeout_invalid`: the time of a text-layer PDF's layout read, Docling
  and pymupdf4llm together. Stopped by it, by the CPU limit or by the timeout, the PDF's plain text
  layer is read in a new process in the rest of the file's time; its warnings start with
  `layout stopped: <code> in <tool>`. Scanned PDFs do not take this path.
- **Changed:** a text-layer PDF over 200 pages has no layout read: its text layer is read at once
  (`layout skipped: <n> pages > 200`). Before, PDFs over 150 pages went to pymupdf4llm, which could
  take the whole file's time; such files now give text in seconds, without headings and tables.
- **Changed:** pymupdf4llm no longer OCRs pictures on pages with a text layer (2.4 s and 8.9 CPU
  seconds per page with a picture, 0.34 s and 1.4 without). Text inside those pictures is not read;
  scanned PDFs keep their OCR.
- **Changed:** an attachment not started because its document's 20 minutes of attachments were used
  up is `attachment_budget`, not `timeout`. Reports and filters that counted those as `timeout`
  count them apart now.
- **New:** the Installation page and `GET /api/v1/installation` show the converter values
  (`conversion`, additive), the documents × threads sum against the cores and a warning above them.
  Read only.
- **To do:** delete the old `CONVERT_CPU_LIMIT_SECONDS=3600` line from .env (or leave the key empty),
  otherwise 3600 stays in effect and the worker warns. Set `CONVERT_THREADS` for the machine: the
  default 4 fits one document at a time on most servers; PayCore sets `CONVERT_THREADS=6`. If
  `CONVERT_TIMEOUT_SECONDS` is 300 or less, set `CONVERT_LAYOUT_TIMEOUT_SECONDS` below it. Start the
  backend and the ingest worker again. No migration. Attachments are converted again with their
  document: a silver rebuild of the knowledge bases whose attachments ended `convert_cpu_limit` or
  `timeout` reads them under the new limits. Know before you rebuild: text inside pictures on pages
  that have a text layer is no longer read (pymupdf4llm without OCR, like Docling); a rebuild drops
  such text from documents that had it.

## 2026-12-17 · 10-7 · Installation page: the vector store in use, versions and models

- **New:** "System status" is now "Installation" (same address). Below the readiness checks it shows
  the vector store in use and whether it answers, the running version of FFCore, Postgres, the
  store, Redis, LiteLLM and Langfuse next to the tested one, and the models. Read only, for
  administrators. A different version is a warning; `/readyz` has not changed.
- **New:** `GET /api/v1/installation` (`docs/api.md`).
- **Changed:** Providers shows the store in use and no longer offers `qdrant` and `pgvector` for a new
  provider; such a record never had an effect. Existing ones stay, with a note, and can be
  deactivated. The API still accepts both drivers.
- **Changed:** the project readiness check `vector_provider` says whether the installation's store
  answers. It needs no provider record any more.
- **To do:** nothing with FFCore's own compose file. If you run the backend from another compose file,
  pass `FFCORE_VERSION` to it; without it the page says the FFCore version is unknown.

## 2026-12-17 · 323 · One rebuild at a time per knowledge base, and it can be cancelled

- **Changed:** while a rebuild of a knowledge base is queued or running, **Rebuild** is closed and
  says why; `POST …/reindex` and `make reindex` refuse a second one (409 `reindex_running`, exit 2).
  Other knowledge bases rebuild meanwhile. A rebuild waiting in the ingest queue (also after its
  worker shut down) holds the lock for 25 hours, one at work for the job timeout and 10 minutes, as
  a data source run; `locked` (new in `ReindexStatus`, additive) says whether it holds. The
  console's 10 minute note speaks of the queue while the lock holds, and says the rebuild is taken
  as stopped once it does not.
- **New:** **Cancel rebuild** and `POST …/reindex/cancel`. A queued or waiting rebuild ends at
  once, one at work after the document at work; the state is `cancelled` (`ReindexStatus.status`,
  additive, with `cancel_requested`). Documents done stay rebuilt, the rest keep their earlier
  layer.
- **To do:** a client that reads `last_reindex.status` as a closed set learns the new value
  `cancelled`, and one that starts rebuilds handles 409 `reindex_running` (wait, or cancel). No
  migration and no new environment key.

## 2026-12-17 · 325 · Person names at ingest can be turned off for the installation (0.2.6)

- **New:** `INGEST_NAME_MASKING` (`true` | `false`, default `false`, K-106-0071). With `false`,
  `pii_ner` is applied as `pii_regex` in every source and `ingest-raw` run: identifiers are
  masked, person names are not looked for. A data-boundary decision (KARARLAR 2026-12-17,
  class D). **Warning:** with `false` person names enter the knowledge base unmasked; an
  installation whose sources carry patient or customer names sets `true`.
- **Changed:** the compose file requires the line (`INGEST_NAME_MASKING is not set` stops
  `docker compose up` when it is missing or empty); `.env.example` says `false`. With `false`
  each service logs the warning `ingest_name_masking_off` at start-up.
- **New:** data sources show `effective_text_filter` (additive, OpenAPI 16); the registered
  `text_filter` does not change. Documents record `text_filter_requested` next to the applied
  label.
- **New:** `/readyz` check `ingest_name_masking`; `ingest_name_masking_mismatch` when backend,
  worker and sync-worker read different values. Each logs its value at start-up.
- **Changed with `false` only:** `ingest-raw` asks no NER, and neither it
  (`text_filter_mismatch`) nor a silver reindex (`prsim_requires_ner`) refuses records that asked
  `pii_ner`. The registration rule for personnel data, the regex mask, `Ek <n>`, the egress mask
  and the customer-data stop stay.
- **Changed:** the value is `true` or `false` only (`1`, `yes`, `on`, `TRUE` stop the start-up).
  A process with `false` while another service says `true` does not ingest: an ingest job waits
  and is tried again, then fails with the code `ingest_name_masking_mismatch` in the run, the
  document or the rebuild; `ingest-raw` stops with the same code. The console's source
  form says when a `pii_ner` source is converted without names masked.
- **Unchanged:** with `true` nothing changes compared with 0.2.5.
- **Upgrading:** add the line to the environment file before `up`; without it compose stops.
  `INGEST_NAME_MASKING=true` keeps the behaviour of 0.2.5 (names masked) and needs nothing else.
  `false` turns names off: restart backend, worker and sync-worker together (the compose file
  passes the value to all three; another compose file must pass it to each of them). No raw data is downloaded again:
  existing documents take the value at their first silver conversion (silver run with
  **All documents**, rebuild or `make reindex LAYER=silver`), and their chunks and vectors are
  computed again then; plan that run like a full silver run. Turning `false` back to `true`
  needs the same **All documents** run (or rebuild) right after the restart: until then documents
  converted under `false` keep the names, while the API already shows
  `effective_text_filter: pii_ner`. Details:
  [veri-kaynaklari.md](veri-kaynaklari.md) "Person names off for the installation".

## 2026-12-17 · 330 · Long texts are chunked faster, with the same chunks

- **Changed:** a text without sentence ends (a log, an export, a page of codes) was chunked word by
  word, counting the whole gathered text again for every word: 100 KB took about 40 seconds. The
  end of each chunk is now searched, and the words are counted in batches; the same 129 KB text
  takes under 2 seconds instead of about 14 (measured on the development machine with the bge-m3
  tokenizer). A mail with quotes is no longer cut again for every question the mail cleaning asks
  about it: each text is cut once while its document is processed.
- **The chunks are the same,** byte for byte, as before this change; tests compare both ways on
  prose, tables, logs, mail threads, multilingual text, long words and invisible characters, with
  the real tokenizer too. No reindex is needed, and nothing is to be done.

## 2026-12-17 · 331 · Outbound calls build their TLS trust once (0.2.6)

- **Faster:** every outbound call (embedding requests of a load, Qdrant, the NER service, memory,
  model calls) built its TLS trust again, loading the whole CA bundle, about 58 ms of CPU each time,
  even for `http://` targets. The trust is now built once per process and reused. The egress checks
  are unchanged and still run for every request: the allowlist and `OFFLINE`, the DNS answer and
  the address that is dialed, every redirect hop, and the certificate check of each connection.
- **Changed:** replacing the `OUTBOUND_CA_FILE` file, changing the setting or updating the image's
  system trust store is picked up at the next call, without a restart. A CA file that is removed
  while FFCore runs makes outbound calls fail, as before; no earlier trust is used in its place.
- **Faster:** with Qdrant, loading or removing a document deleted its old points in every knowledge
  base's collection; it now deletes them in the document's own collection only. The result and the
  error codes are the same.
- **Nothing to do** when upgrading.

## 2026-12-17 · 326, 327 · Several documents in one embedding request, step times, model threads

- **Faster:** a rebuild or a data source run sends the chunks of several documents in one
  embedding request, up to `EMBED_BATCH_SIZE` texts (default 64); a ticket record of about three
  chunks sent three before. The vectors are the same (same model and weights). Measured locally
  with the real model: see `state/evidence/327-measure.log` (PR note).
- **Behaviour:** a silver run's counters and its progress on the screen move when a group of
  documents is done, not after each document: during a silver run a document can become
  searchable up to 60 seconds later (silver sırasında bir belgenin aranabilir olması en çok 60 sn
  gecikebilir). A gold run still shows each document as before. A job cut while a group waits
  (time limit, worker restart) does those documents again next time (at most a minute of waiting
  documents; a document made in that run is still counted as added). A silver run finishes its
  first document, and each one after a failure, alone; if the store or the embedding service goes
  down in the middle of a group, the run stops after five errors in a row as before, and the
  documents of that group still waiting are `failed` with the new code `run_stopped`, listed in
  the run's errors and taken again by the next run.
  A failed group request fails only the document whose text breaks it; the others are indexed.
- **New settings (`.env.example`):** `EMBED_BATCH_SIZE` was there without an entry; it is now
  limited to 64 (the request's limit) and a larger value stops start-up. `INGEST_STEP_TIMING`
  (default `false`) logs one line per document with the time of each step and one per embedding
  group, ids and numbers only.
- **New setting `MODEL_THREADS`** (K-106-0066): torch threads of the API process for the
  embedding model, the reranker and NER; empty (default) keeps torch's own number, as before. The
  number in effect is logged at start-up. The vectors do not depend on it.
- **Compose:** `EMBED_BATCH_SIZE`, `INGEST_STEP_TIMING` and `MODEL_THREADS` are passed to the
  application containers; an installation with its own compose file adds them there.
- **Upgrading:** nothing to do; no migration. Turn `INGEST_STEP_TIMING` on for the load whose
  times you want, then off.

## 2026-12-17 · release · Version 0.2.5 (04-7, 04-8, 04-9, 10-5, 10-6, 316, 318)

- **What:** mail noise is cleaned and the language rule is fairer (04-7); large loads survive an
  outage and a bad document (04-8); tables, drawings and attachments that went missing are searched
  (04-9); the document list has pages and a rebuild shows its state (10-5); a data source shows how
  far its run is (10-6); card numbers next to other digits are masked (316); the whole chunk is
  embedded, and embedding and reranking take about half the time (318). The entries below give the
  detail.
- **Upgrading from 0.2.4:** three Alembic revisions (`10_0001`, `10_0002`, `10_0003`; each adds a
  nullable column, the migrate service runs them), no new `.env.example` key and no change to the
  model list. Set `FFCORE_VERSION=0.2.5`, check out tag `0.2.5`, rebuild the two FFCore images and
  record their ids in `deploy/offline/images.txt`. If the environment file sets
  `CONVERT_MEMORY_LIMIT_MB=10240`, set it to 32768. The compose file raises Qdrant's open-file limit
  (04-8): create the `qdrant` container again, and give your own Qdrant the same limit.
- **Start everything together:** upgrade while no data source run and no rebuild is going, and
  replace the API, the ingest worker and the sync worker at the same time. A new worker that still
  asks the old API stores cut vectors as whole ones, and they are not repaired later (318).
- **Then, once:** a silver rebuild of every knowledge base with **All documents**. It brings back
  what 04-9 lost, applies the new card mask and makes the cut vectors again; **New and changed**
  does none of this. For a large knowledge base, compare the number of indexed documents and
  searched chunks before and after.
- **Exams:** the similarity score now reads an answer to its end. Scores of answers over 510 tokens
  cannot be compared with runs before this version.

## 2026-12-16 · 318 · Embedding reads whole chunks, and computes once

- **Fixed:** the embedding model read only the first 512 tokens of a chunk, while a chunk holds up to
  600 (1.5 × the chunk size of the knowledge base), and nothing reported it. What stood after that
  was shown and cited, but the vector half of the search did not know it. The whole chunk is read.
- **Fixed:** embedding and reranking computed every small request twice and threw the first result
  away. The same vectors and scores now take about half the time, when documents are loaded and in
  every search.
- **Changed:** a gold or silver reindex embeds a chunk again when its stored vector was cut; the
  vectors of shorter chunks are still taken over.
- **Changed:** recalled memories and SQL examples are looked up with the first 3000 characters of the
  message.
- **What to do:** one Alembic revision (`10_0003`, adds the nullable column
  `chunks.embed_max_tokens`); run the migration before the new API and worker start. A full silver
  run (**All documents**) also repairs the cut vectors; without one, `make reindex LAYER=gold FULL=1`
  does. Details: [bilgi-tabani.md](bilgi-tabani.md) "Embedding and search".

## 2026-12-16 · 316 · Card numbers next to other digits are masked

- **Fixed:** a card number with an expiry date, a CVV, a date or another number next to it
  (`4111 1111 1111 1111 12/26`) was not found, so it stayed readable in knowledge bases, guardrail
  results and logs. Cards are now found among other digits too.
- **Fixed:** a card number or an IBAN written with no-break spaces was not found.
- **Fixed:** a full silver run now also masks the title and the breadcrumb of a document again when
  its text filter has a new version. Before, they kept what the first run had left.
- **Fixed:** the id of a data source in a document's metadata could be taken for a card number.
- **Changed:** `ingest-raw` with a personnel-data source stops on a card number
  (`customer_data_suspected`); it now also stops on one that has other digits next to it.
- **Changed:** documents record `pii_regex@2` or `pii_ner@2`. `ingest-raw` refuses an unchanged file
  recorded with version 1 as `text_filter_mismatch` until a silver reindex has updated it.
- **What to do:** run silver once with **All documents** for every knowledge base with a text
  filter; until then, card numbers stay as they were stored. Details:
  [guardrail.md](guardrail.md) "Categories".

## 2026-12-16 · 04-9 · Attachments, tables and drawings that went missing

- **Fixed:** after one large file the converter process had no address space left, and the files
  after it failed with `convert_memory_limit` or `error` whatever their size. The process is now
  replaced, and a file that failed because of it is tried once more in a fresh one.
- **Fixed:** a text that is mostly a table was left out as `boilerplate` or `no_prose`. Tables in
  words are now searched (`flagged`); tables of links, numbers or log lines stay out.
- **Fixed:** a table longer than a chunk was cut in the middle of a row and lost its header. It is
  cut between rows and every chunk has the header.
- **Fixed:** compressed draw.io files gave no text, and labels of shapes with properties were not
  read. The labels of a drawing are now searched. In `.vsdx` files the text after a format mark was
  missing too.
- **Changed:** `CONVERT_MEMORY_LIMIT_MB` is 32768 by default (before 10240). It limits address
  space; `WORKER_MEM_LIMIT` (6g) still limits the real memory.
- **Changed:** the `gate2` reason of an attachment that could not be converted is the code
  (`convert_memory_limit`, `worker_died`, …) instead of `error`.
- **What to do:** if your environment file sets `CONVERT_MEMORY_LIMIT_MB=10240`, raise it to 32768
  and create the worker again. What went missing before comes back only with a full silver run
  (**All documents**); **New and changed** does not take these documents. Details:
  [bilgi-tabani.md](bilgi-tabani.md) "Quality gates" and "Chunking".

## 2026-12-16 · 10-6 · A data source shows how far its run is

- **Source page:** a running run shows the items done, the total and the percentage, and its
  errors so far, a few seconds old. Before, the counters of a convert or index run moved every
  five minutes and those of a read run only at its end.
- **Documents of this source:** how many are indexed, waiting, failed, timed out, skipped or not
  loaded, also when the last run ended as completed.
- **API, additive:** `total` in a run (null when not known) and
  `GET …/data-sources/{id}/document-status`.
- **What to do:** one Alembic revision (`10_0002`, adds the nullable column `sync_runs.total`);
  run the migration before the new API and worker start. Runs from before the upgrade have no
  total. Details: [veri-kaynaklari.md](veri-kaynaklari.md).

## 2026-12-16 · 04-8 · Large loads survive an outage and a bad document

- **Fixed:** when the vector store or the embedding service failed during a data source's silver
  run, the run still ended as completed, counted the documents as added and did not take them again.
  They are now errors of the run, the next silver run with **New and changed** takes them again,
  and five in a row end the run with the code of the failure. A knowledge base rebuild stops by the
  same rule.
- **Fixed:** one document with an unexpected error ended the whole rebuild. It is now `failed` with
  `ingest_failed`, and the rest goes on.
- **Fixed:** records with a NUL character or a lone surrogate in the text, an attachment, the title
  or the metadata could not be stored. These characters are removed; raw keeps them.
- **Fixed:** a full gold rebuild brought back the older text of a document whose new version could
  not be converted.
- **Fixed:** a document with more than about 1,300 chunks could not be stored in Qdrant: all its
  vectors went in one request, above Qdrant's limit. They now go in parts.
- **Changed:** a document the vector store refuses (`vector_store_rejected`: HTTP 400, 413 or 422)
  is the document's own failure. It is not tried again by every delta and does not stop a run.
- **Changed:** a full silver run of a data source that was stopped or cancelled is finished by the
  next run with **New and changed**; a rebuild without **All documents** also takes documents that
  a stopped worker left unfinished.
- **Changed:** a file that cannot be converted is now an error of the run (before: counted as
  added). It is still not converted again until it changes or a full run is started.
- **Changed:** the `qdrant` service may open 65536 files (`ulimits` in `docker-compose.yml`).
- **What to do:** create the Qdrant container again (`docker compose up -d qdrant`) before the next
  large load. If you run your own Qdrant, raise its limit: docs/bilgi-tabani.md "Qdrant's open
  files". Documents that failed under 0.2.4 are taken by a silver run with **All documents** or a
  full gold rebuild, not by **New and changed**: 0.2.4 marked them as done.
- **No change** to the database, the API schema, the `.env` keys or `normalizer_config_id`.

## 2026-12-16 · 10-5 · Document list in pages, and a rebuild that shows its state

- **Document list:** the console shows 20 or 50 documents per page. `GET …/documents` takes
  `limit`, `offset` and `document_id`, and answers with `total`, `limit` and `offset`. Without
  `limit` it still gives every document, now ordered by file name and then id.
- **Rebuild a layer:** its state stays on the knowledge base page after a reload: layer, which
  documents, how many are done and failed, start and end. It is `last_reindex` in the knowledge
  base answer, also for a rebuild from the command line. The numbers are for the project admin.
- **Fixed:** `documents` in the answer of `POST …/reindex` was the number of all documents; it is
  now the number the rebuild takes.
- **Fixed:** an upload with `updated_at_source` over the API answered with an error since 0.2.4
  and stored nothing (BUG-304).
- **What to do:** one Alembic revision (`10_0001`, adds the nullable column
  `knowledge_bases.last_reindex`); run the migration before the new API and worker start. No new
  `.env.example` key. A rebuild from before the upgrade has no state. Details:
  [bilgi-tabani.md](bilgi-tabani.md).

## 2026-12-15 · 04-7 · Mail noise and the language rule

- **What:** E-mail text (`.msg`, `.eml`, and mails pasted into a record with their header block)
  loses repeated quotes, signatures and legal notices before it is indexed. A message whose only
  copy is in a quote stays, and what was searched before the cleaning is searched after it. A
  signature or a notice that is not certain stays too. Short Turkish records with `ATM'in`,
  `POS'a` or `on`, and Turkish records mixed with technical English, are no longer refused with
  `language_not_allowed`. No text that 0.2.4 admits is refused.
- **What to do:** run the **silver** layer with **All documents** for each data source (or
  `make reindex LAYER=silver` with the full option). It reads raw, not the source. Until then
  existing documents stay as they are. Chunks whose text changes are embedded again.
- **What you see:** fewer chunks per record, `metadata.mail_clean_counts` on the document, and
  `duplicate_in_document` on an attachment that only repeats the record.
- **No change** to the database, the API schema, the `.env` keys or `normalizer_config_id`.

## 2026-12-15 · release · Version 0.2.4 (16-4, 16-5, 16-6, 04-6)

- **What:** Confluence and Jira Server/Data Center with a user name and password (16-4), a
  schedule every 5, 10, 15 or 30 minutes and the sync mode **New and changed** (16-5), attachment
  text that decides when a record's own text is weak, and short Turkish records (04-6), and long
  silver, gold and rebuild runs that work in slices instead of stopping after an hour (16-6). The
  entries below give the detail.
- **Upgrading from 0.2.3:** no Alembic revision, no new `.env.example` key and no change to
  `compose.yaml` or the model list. Set `FFCORE_VERSION=0.2.4`, check out tag `0.2.4`, rebuild the
  two FFCore images and record their ids in `deploy/offline/images.txt`. Upgrade while no data
  source run and no rebuild is going, and restart the API, the ingest worker and the sync worker
  together. Then, once: a full raw sync of each Jira and Confluence source, and a silver rebuild
  of their knowledge bases with all documents (04-6 "What to do").

## 2026-12-15 · 16-6 · Long silver and gold runs are no longer cut off after an hour

- **Fixed:** a data source's silver or gold run and `make reindex` (also the console's **Rebuild a
  layer**) were stopped after one hour, and the source was then blocked for 13 hours. They now work
  in slices of about five minutes: the rest goes to the end of the queue, so waiting uploads come
  in between, and the run goes on until everything is done.
- **Run history:** still one row per run. Its counters grow while it is `running`. New error codes:
  `run_timeout` (run) and `item_timeout` (one item took more than 50 minutes).
- **Attachments:** the attachments of one document share 20 minutes of conversion; those not
  started by then are recorded as `timeout` and the document is indexed without them. Before, a
  record with several slow attachments could use up the whole job limit.
- **Fixed (16-5):** a refused sign-in also stops the schedule when the same run had a later error.
- **What to do:** no migration and no new setting. Upgrade while no data source run and no rebuild
  is going: a run of the version before does not go on afterwards. Restart the API, the ingest
  worker and the sync worker together. A run that was cut off by the upgrade or before it is
  released after its 13 hours; then start a silver sync again, it does only the rest. Details:
  [veri-kaynaklari.md](veri-kaynaklari.md#how-a-sync-runs-three-layers).

## 2026-12-14 · 04-6 · Attachment text decides when the body is too weak; rebuilds keep attachments

- **What:** a record whose own text is rejected by Kapı 2 (for example `no_prose`) is now indexed
  when one of its attachments has usable text: `gate2` is `flagged` with the body's reason. This
  holds for data sources, `ingest-raw` and every rebuild.
- **Short records:** short tickets of plain Turkish sentences are no longer rejected as `no_prose`.
  Fields, headings and masked names around the text do not count against it any more, nor in the
  language rule (`language_not_allowed`). What is still left out:
  [bilgi-tabani.md](bilgi-tabani.md), "Short records".
- **Attachments of a data source:** every record downloads its own attachment. Before, a record
  whose attachment had the same name and size as another record's borrowed that file
  (`shared_from`): its own text was not read, even when the content differed. Expect more disk
  space and downloads where the same file is attached to many records.
- **Fixed, text after an open tag:** an angle bracket before a letter that is also an HTML tag
  (`fiyat <p ...`) removed everything up to the next `>`. Only well-formed tags are removed now.
  `normalizer_config_id` stays `format-v1`: another id would stop the search in every knowledge
  base until its full rebuild, and queries are not affected. A text that lost a part gets it back
  when it is converted again.
- **Fixed, missing attachment file:** a data source's silver run records it as `file_missing` and
  goes on. Before, the record failed and the log could hold the file's real name.
- **Fixed:** rebuilding silver for a knowledge base (console **Rebuild**, `make reindex
  LAYER=silver`, `make reconvert`) converted documents without their attachments, so the
  attachments' text left the index. It now keeps them, also for documents that lost them earlier.
  Until you run this version, do not rebuild silver that way; a full silver run of the data source
  (`make sync ... LAYER=silver MODE=full`) was and is correct.
- **Copies:** two records with the same body and different usable attachments are no longer copies.
- **API:** `DocumentOut` has a new field `attachments` (name, size, converter, `gate0`, `gate2`);
  the knowledge base's document list shows it. Audit payloads mask it.
- **What to do**, once, in this order:
  1. Run **Sync now** with everything (a full raw run, `make sync ... LAYER=raw MODE=full`) for each
     Confluence, Jira and SharePoint source. It reads the source system again; records that
     borrowed an attachment download their own and go through silver.
  2. Rebuild silver: console, knowledge base page, **Rebuild a layer**, layer `silver`, tick **All
     documents, not only changed ones**; or `make reindex PROJECT=<key> KB=<key> LAYER=silver
     FULL=1`. Prefer this to a full silver run of the data source (`make sync ... LAYER=silver
     MODE=full`): while that one runs, maybe for days, the source reads no new records, deletions
     or narrowed permissions. Nothing is read from the source system. Records skipped before are not
     judged again without it, and until it is done a new record is not recognized as a copy of an
     old one that has attachments.
  - **Time:** step 2 converts every document and attachment again, changed or not; only the
    embedding of unchanged text is reused. A long rebuild works in
    slices and no longer stops after an hour (16-6); uploads come in between.

## 2026-12-14 · 16-5 · Data sources: a schedule every few minutes; a refused sign-in stops it

- **What:** a new schedule kind `{"kind": "minutes", "every": 5 | 10 | 15 | 30}`, aligned to the
  UTC hour. In the console the sync mode "Changes only" is now called "New and changed"; it reads
  what it read before, and the API values (`delta`, `full`) are the same.
- **Every schedule kind:** a source whose raw run ended with `source_auth_failed` is no longer
  started by its schedule until a person's raw run completes. Before, each slot tried the refused
  credentials again. The console says so on the source, and the API answers it in the new read-only
  field `schedule_stopped`.
- **What to do:** no migration and no new setting. After the upgrade, look for sources marked as
  stopped: correct their credentials, then use **Sync now**. Details:
  [veri-kaynaklari.md](veri-kaynaklari.md#schedule).

## 2026-12-14 · 16-4 · Confluence and Jira Server/Data Center with a user name and password

- **What:** a `deployment: server` source takes either `{"token"}` (as before) or
  `{"username", "password"}` (HTTP Basic), for versions without personal access tokens (Confluence
  before 7.9, Jira before 8.14). A password needs an `https` `base_url`: an `http` address is
  `422 secret_invalid` at registration, on a later change of the address and in a run. The password
  is stored encrypted and returned as `***`. Cloud sources are unchanged. Not yet tried against a
  real Confluence 6.x.
- **Password sign-in:** once the source answers 401, the run sends nothing more with the password
  (the remaining items get `source_auth_failed`). Tokens and Cloud behave as before.
- **Changing the address (every method, Cloud too):** when `base_url` moves to another scheme, host
  or port, the credentials must be sent again in full; otherwise the change is `422
  secret_required`. Before, the stored credential went to the new address.
- **Bad addresses:** a port that is not 1-65535, spaces or control characters in `base_url` are
  `422 config_invalid`. A source already stored with one fails its connection test and its run with
  that code; before, the run stayed `running` and blocked the source for 13 hours. Any other
  failure to open a source ends its run with `driver_failed`.
- **API clients:** a `secret` must hold exactly one method. A `token` together with a lone `email`
  or `api_token` was accepted before (the extra field was ignored) and is now `422 secret_invalid`.
  A source stored that way still runs, and is refused at the next change of its configuration until
  the secret is sent again with one method.
- **What to do:** nothing for existing sources; no migration and no new setting. Keep a token where
  the server has them. For a password, use a dedicated read-only account, and pause every
  source that uses it before the password expires: repeated wrong passwords can lock the account.
  Details:
  [veri-kaynaklari.md](veri-kaynaklari.md#confluence).

## 2026-12-14 · 12 · `backup.sh` and `restore.sh` are executable

- **What:** `deploy/backup.sh`, `deploy/restore.sh` and `deploy/offline/wheels.sh` had no execute
  permission in git, so the commands in the guide stopped with `Permission denied` on Linux.
- **What to do:** nothing. With tag `0.2.3` or older, start them with `bash deploy/backup.sh ...`.

## 2026-12-14 · 19 · Server checks run on Python 3.8 and newer

- **What:** `scripts/m3_preflight.py` stopped with a `TypeError` on a server whose `python3` is
  older than 3.10. It and `scripts/m3_gate_check.py` now run on Python 3.8 and newer, like
  `scripts/compose_preflight.py`. The checks themselves did not change.
- **What to do:** nothing. With tag `0.2.3` on such a server, run the preflight in the backend image.

## 2026-12-14 · 19 · `verify.sh` on the containerd image store

- **What:** `deploy/offline/verify.sh --images` compared the manifest digest with the config digest
  on a Docker with the containerd image store, and failed for every image. It now reads the config
  digest from `docker save` there. The classic store is checked as before.
- **What to do:** on a containerd server, take `verify.sh` from this commit or later; the one in
  tag `0.2.3` cannot pass. The check reads every image in full and takes minutes.

## 2026-12-06 · release · Version 0.2.3 (FOLLOWUP-273, 274)

- **What:** emptying and removing a data source, and backup/restore for a stack with other
  compose service names. The two entries below give the detail.
- **Upgrading from 0.2.2:** one Alembic revision (`16_0003`, adds `sync_runs.empty`); run the
  migrations as usual. Set `FFCORE_VERSION=0.2.3`, check out tag `0.2.3` and rebuild the images.
  No change to `compose.yaml`, `.env.example` keys, `deploy/offline/images.txt` or the model
  list. `deploy/backup.sh` and `deploy/restore.sh` changed and now need the new file
  `deploy/compose-services.sh` next to them. A stack with other service names sets the
  `FFCORE_SVC_*` variables and checks them with `--dry-run`.

## 2026-12-05 · FOLLOWUP-273 · Emptying and removing a data source

- **What:** a project admin can empty a data source: `POST
  /api/v1/projects/{pid}/data-sources/{id}/empty` (console: source page → **Empty source**)
  queues an emptying run that never contacts or lists the source and deletes every item it
  brought, in the safe delete order (vector store first; a failure there touches nothing,
  `prune_failed`). It works for every kind and when the source system is unreachable or gone.
  Afterwards `DELETE` on the source is `204`. Allowed when the source is paused or its schedule is
  manual (otherwise `409 data_source_scheduled`, a new code); another queued or running run is
  `409 sync_running`. The run row has a new field `empty` (`SyncRunOut`, default `false`) and
  records `deleted` = `count_before` = the active items before it, `count_after` = 0. The
  `409 data_source_has_items` message now points to emptying instead of narrowing a filter.
  Steps, what stays and a full rollback from backup: [veri-kaynaklari.md](veri-kaynaklari.md#removing-a-source).
- **Upgrading:** one Alembic revision (`16_0003`, adds `sync_runs.empty` with default `false`);
  run the migrations as usual. API clients that ignore unknown fields need no change.

## 2026-12-05 · FOLLOWUP-274 · Backup and restore with other compose service names

- **What:** `deploy/backup.sh` and `deploy/restore.sh` read every compose service they drive
  from an environment variable: `FFCORE_SVC_POSTGRES`, `FFCORE_SVC_LANGFUSE_POSTGRES`,
  `FFCORE_SVC_BACKEND`, `FFCORE_SVC_QDRANT`, `FFCORE_SVC_LANGFUSE_WEB`,
  `FFCORE_SVC_LANGFUSE_WORKER`, `FFCORE_SVC_LANGFUSE_CLICKHOUSE`, `FFCORE_SVC_LANGFUSE_MINIO`.
  Unset, each is the `compose.yaml` name as before. A value that is not a compose service name
  (a space, a shell character, empty) stops the script with exit 2 before any command runs.
  Every run first prints the resolved compose command and names; `--dry-run` prints every
  command. `FFCORE_COMPOSE` takes several `-f`, `-p` and `--profile` options; a path with a
  space in it does not work there (use `COMPOSE_FILE`); one of spaces only is exit 2. Example
  with `ffcore-*` names in
  [kurulum.md](kurulum.md#another-compose-command-or-other-service-names).
- **What:** Qdrant is no longer skipped silently. `backup.sh` asks compose (`config --services`,
  `ps`; in `--dry-run` too) before writing anything: a running Qdrant service is backed up, one
  defined but not running stops the backup with exit 1 (`vectors would be missing`), no such
  service asks the backend's `VECTOR_BACKEND`: `qdrant` is exit 1, `pgvector` prints
  `no <name> service: pgvector, no qdrant_storage.tar`. A failing `compose
  config` or `compose ps` stops the backup instead of being ignored. `restore.sh` names each
  volume the backup does not have and why.
- **Upgrading:** nothing to do for a stack with the default names. A stack with other names sets
  the variables in the shell that runs the scripts, checks them with `--dry-run`, and needs no
  wrapper script of its own.

## 2026-12-05 · release · Version 0.2.2 (FOLLOWUP-260 to 267)

- **What:** PayCore's incremental sync moves onto FFCore data sources, plus three agent fixes.
  The entries below for 262, 265, 266 and 267 give the detail; the four without an entry of their
  own are:
  - **Corporate CA (FOLLOWUP-260):** `OUTBOUND_CA_FILE` (optional, PEM) adds a CA to the
    backend's outbound https trust, for Confluence/Jira/SharePoint Server behind a corporate CA.
    A missing file is `outbound_ca_file_missing`, a file that does not load is
    `outbound_ca_file_invalid`, both at startup. Every service with the shared app environment
    needs the file mounted ([veri-kaynaklari.md](veri-kaynaklari.md)).
  - **Preflight hosts (FOLLOWUP-261):** `scripts/m3_preflight.py --extra-internal-hosts a,b`
    accepts the in-network hosts named in `ALLOWED_INTERNAL_HOSTS`; IP addresses, stack services
    and names without a dot are refused.
  - **Text filter per data source (FOLLOWUP-263):** a data source carries a named text filter
    (`text_filter`: none, `pii_regex`, `pii_ner`). Personnel data (`prsim/` folder, `PRSIM`
    space) is read only with `pii_ner`; the filter is fixed once the source has read anything or
    a sync is queued (`text_filter_locked`, 409). A file name under `prsim/` is not masked.
  - **Monthly schedule (FOLLOWUP-264):** a data source schedule may be `monthly` with `day` 1-28
    and `at` (UTC).
- **Upgrading from 0.2.1:** two Alembic revisions (`16_0002` adds `data_sources.text_filter`,
  `05a_0002` adds `tool_actions.approve_every_call`); run the migrations as usual. Set
  `FFCORE_VERSION=0.2.2`, check out tag `0.2.2` and rebuild the images. A model volume filled at
  `main` before 262 needs `make models` again (see the 262 entry). `OUTBOUND_CA_FILE` stays empty
  unless a corporate CA is needed. API clients that ignore unknown fields need no change.
- **Masking memory:** `pii_ner` runs the name model in the backend (API) container; the ingest
  worker calls it. Measured peak about 2 GB (model loaded about 1.7 GB, int8, 200,000 characters
  in 43 s); the backend has no memory limit in the compose file.

## 2026-12-05 · 07 · Approval on every call, approved arguments bound (FOLLOWUP-267)

- **What:** a tool action has a new setting `approve_every_call` (default `false`; API
  `ToolActionOut` / `ToolActionUpdate`, console action table "Ask every call"). When on, an action
  that needs approval is asked on every call; an identical call approved earlier in the run no
  longer answers for it (`approval_reused` is not written for that action). With the default the
  behaviour is unchanged.
- **What:** an approved tool call runs only if its arguments hash to the approval's `args_hash`.
  Otherwise the tool is not called and the run fails with the new error code
  `approval_args_mismatch`. Normal runs never meet it: the approved arguments are the ones that
  run.
- **Upgrading:** one Alembic revision (`05a_0002`, adds `tool_actions.approve_every_call` with
  default `false`); run the migrations as usual. API clients that ignore unknown fields need no
  change.

## 2026-12-05 · FOLLOWUP-266 · The context budget holds as a whole

- **What:** history, RAG and memory together no longer exceed what is left of
  `limits.context_tokens` after the system prompt, tool schemas and output reserve; when their
  shares add up to more, they give way in `context_policy.trim_order` (until now the field was
  accepted but not used). Tool schemas over `context_policy.tools_schema_max_tokens` (default
  1500) end the run with `tools_schema_too_large` (until now not checked). Before every model call
  of the tool loop the prompt is checked again: the oldest history turns drop, a `budget` event
  with `phase: "loop"` says so, and a prompt that still does not fit ends the run with
  `context_budget_exceeded` instead of reaching the model too long. The planned `budget` event
  adds `left`, `trim_order` and `trimmed_shares`. A fixed part that leaves nothing now fails the
  run with `context_configuration_invalid` instead of `run_error`.
- **What to do:** agents with many or long tool descriptions may now stop at start: raise
  `tools_schema_max_tokens` (and `context_tokens` if the model allows) in the definition. Event
  readers that ignore unknown fields need no change. Guide: `docs/agentlar.md`, "The context
  budget".

## 2026-12-05 · fix/265 · A finished run carries its model cost (FOLLOWUP-265)

- **What:** `runs.cost_usd` (the run's `cost_usd` in the API) is now written when a run ends: the
  sum of its model calls priced from `models.pricing`, the same price as the usage report. Before,
  it was always empty, so an exam criterion with `max_usd` was always `not_measured`; it is now
  measured. A call on a model without a price leaves the cost empty, never 0, and says why: the
  `llm_call` event gets `cost_usd` and `cost_unknown` (additive), and the run ends with a
  `progress` event `stage: cost_unknown` (docs/agentlar.md "Run cost").
- **Upgrading:** no migration and no new configuration. Runs from before keep an empty cost.
  Event readers that ignore unknown fields and `progress` stages need no change.

## 2026-12-05 · fix · `make models` at the pinned commits, `ONLY=` subset (FOLLOWUP-262)

- **What:** `make models` downloads every Hugging Face weight at the commit
  `deploy/offline/models.txt` records, not at `main` (bge-m3, reranker, Docling layout) or the
  tag `v2.3.0` (Docling tables), so `deploy/offline/verify.sh --models` no longer fails when
  upstream moves. The runtime looks the weights up at the same commits; Docling's own refs are
  written pointing at them (`model_revision_mismatch` otherwise). An `EMBED_MODEL` or
  `RERANK_MODEL` without a pinned commit is `model_revision_unpinned`, never fetched at `main`.
  `make models ONLY=embed,rerank,docling,ner,paddle` downloads a subset and names what it skips;
  an unknown name is `model_group_unknown`.
- **Upgrading:** a `model_cache` filled from `models.txt` (offline archive, or `make models` before
  upstream moved) already holds these commits; nothing to do. A volume whose `main` snapshot
  differs from `models.txt` now reports `model_missing`: run `make models` again (only the
  missing groups with `ONLY=`). `make models` deletes nothing, so the old snapshot directories
  left by the earlier `main` download stay; `deploy/offline/verify.sh --models` names them (and
  `save.sh` stops on them). Delete only those `snapshots/<old-commit>` directories, never
  `blobs/` (the pinned snapshot shares the unchanged files' blobs), then run
  `verify.sh --models` again. See [bilgi-tabani.md](bilgi-tabani.md#model-weights-offline).

## 2026-12-04 · release · Version 0.2.1 (FOLLOWUP-259)

- **What:** a model the LLM gateway will not serve now says so. `GET/POST/PATCH
  /projects/{id}/models` return `gateway_problem` (`{code, detail}` or `null`, additive) by the same
  rules the LiteLLM reconcile applies: `egress_offline`, `egress_not_allowlisted`,
  `provider_not_assigned`, `provider_inactive`, `upstream_api_unsupported`, ... The model list shows
  the "Not in the gateway" badge for every such model, with the reason on hover. Before, for
  example, an external provider address in airgap (`OFFLINE=true`) was saved with 201 and looked
  usable; the refusal was only a backend log line (`litellm_model_not_written`). Nothing is sent
  out in either version.
- **Upgrading from 0.2.0:** no migration and no new configuration. Set `FFCORE_VERSION=0.2.1`,
  check out tag `0.2.1` and rebuild the images. API clients that ignore unknown fields need no
  change.

## 2026-12-05 · release · Version 0.2.0 (FFCore plan complete)

- **What:** git tag `0.2.0` on `main` and `FFCORE_VERSION=0.2.0` in `.env.example`. Every PLAN
  package (00-19) is in; this is the first release after `0.1.0-m3` and covers everything below
  that entry (03c, 04b, 05b, 06b, 08, 09, 10c, 11, 12, 14, 15, 16, 17, triage fixes). Image tags
  (`ffcore/backend`, `ffcore/frontend`, `ffcore/tools`) and the offline bundle use the same value.
- **Upgrading from 0.1.0-m3:** read every entry above `0.1.0-m3` in this file; in short:
  - **Database:** ten new Alembic revisions (04b chunk sparse, 05b MCP servers, 11 chat vote and
    portal, 12 app role and audit partition floor, 14 memories, 15 channels and channel threads,
    16 data sources, 17 directory identity). Back up first (`docs/kurulum.md`), then
    `alembic upgrade head`; rollback is `alembic downgrade <revision>` with the explicit id.
  - **New services:** `sync-worker` (16 data sources) and `channel-listener` (15 chat channels),
    both on the backend image; start them with the stack.
  - **Configuration:** new keys in `.env.example` (compare it with the server `.env`); egress
    hosts for the channels you enable (15-3 entry).
  - **Models:** the 08 egress NER model must be present before `GUARDRAIL_EGRESS_NER=true`
    (`make test-ner-latency` on the target hardware first).
- **Deployment:** set `FFCORE_VERSION=0.2.0` in the server `.env`; check out tag `0.2.0` before
  building the images.

## 2026-12-02 · 15-3 · Channels: Slack and Microsoft Teams (llmaas)

- **What:** a project admin can add a **Slack** channel (workspace team id, bot token, app-level
  token) and a **Microsoft Teams** channel (app id, tenant id, client secret), llmaas only. A
  question by DM or `@mention` is answered in its thread (`channel=slack|teams`), approvals come
  as Block Kit buttons / Adaptive Cards. Guide: `docs/kanallar.md` → Slack, Microsoft Teams.
- **Who is answered:** Slack: members of the channel's workspace whose e-mail Slack confirmed (no
  guests, no Slack Connect). Teams: users of the channel's tenant, e-mail from Microsoft's
  directory. Everyone else: `channel_identity_unverifiable`, told and audited. No switch.
- **Deploy:** Slack runs in the existing `channel-listener` (Socket Mode: no inbound port; with
  the egress overlay the socket goes through the forward proxy). Teams calls
  `POST /channels/teams/messages` on the TLS proxy's public listener (already forwarded since 12);
  every call's Bot Framework token is verified, 503 `teams_keys_unavailable` when Microsoft's keys
  cannot be fetched. Manifests: `deploy/channels/slack-manifest.yaml`, `teams-manifest.json`.
- **Configuration:** add the hosts to `EGRESS_ALLOWLIST`: `slack.com,*.slack.com` (Slack),
  `login.botframework.com,login.microsoftonline.com,smba.trafficmanager.net` (Teams). New
  setting `CHANNEL_TEAMS_MAX_ACTIVITY_BYTES` (262144): the largest Teams activity read (413 above
  it, before the token check).
- **Public path limits:** the TLS proxy caps `/channels/teams/messages` at 1 MB and 20 requests a
  second per address; anonymous refusals there are one audit row per address and minute.
- **Slack app check:** creating a Slack channel (or changing its bot token or team id) asks Slack
  who the app is: 422 for a refused token or another workspace, 409 `channel_slack_app_taken`
  when another channel already uses the app.
- **Behaviour (Mattermost unchanged):** the chat flow and the approval decision are now shared by
  the three chat channels (`channels/adapters.py`, `channels/decisions.py`); Mattermost answers
  and refuses exactly as before.
- **Dependencies:** none (thin clients over `httpx2`, `websockets`, `pyjwt`, `cryptography`).

## 2026-12-01 · 15-2b · Mattermost channel listener

- **What:** questions typed in Mattermost (DM to the bot, `@bot` in a room) are now picked up.
  A new service, `channel-listener` (backend image, `python -m ffcore.channels.listener`), holds
  one bot WebSocket per active Mattermost channel under a Redis lease, and delivers again an
  answer whose process stopped (backend after an approval button, or a listener). Guide:
  `docs/kanallar.md` → The channel listener.
- **Deploy:** `make up` starts `channel-listener` (no port, dials out only; `mem_limit`
  `CHANNEL_LISTENER_MEM_LIMIT`, 512m). The Mattermost host must pass the egress rules
  (`ALLOWED_INTERNAL_HOSTS` for an internal server). With the egress overlay an external
  Mattermost is refused (`mattermost_ws_via_proxy`).
- **Configuration:** `CHANNEL_LISTENER_LEASE_S` (30), `CHANNEL_LISTENER_MEM_LIMIT` (512m).
  `CHANNEL_INTERIM_AFTER_S` and `CHANNEL_MAX_SOURCES` now reach the services through compose
  (they were read from defaults).
- **Alerts:** new 03c alert kind `channel_listener_failed`: a channel's listener failed five
  times in a row (revoked token, server gone); once per channel and hour.
- **Dependencies:** `websockets==16.1.1` is now direct (it was already in the lock through
  `uvicorn[standard]`; no new wheel, the offline image set is unchanged).

## 2026-12-01 · 15-2 · Channels: Mattermost, one-reply collector, in-channel approvals

- **What:** a project admin can add a **Mattermost** channel (bot token, server address, FFCore
  address for the buttons, language) and test its connection. A question becomes a run of the
  channel's agent for the matched person (`channel=mattermost`); the answer comes as one post in
  the thread, with at most 3 sources and a tool summary; a thread keeps each person's
  conversation, and a question the run asked (`ask_user`) is answered in it. An approval shows
  Approve/Reject buttons, decided under 07's rules by a verified channel user. Guide:
  `docs/kanallar.md` → Mattermost.
- **Security:** in a room or group message the answer keeps masked values as placeholders (only
  a direct message shows its owner's values); `@channel`/`@all`/`@here`, images and links inside
  source names are defused; webhook and bot posts are not questions; Mattermost e-mail/password
  accounts are matched only when the channel's `trust_email_accounts` is on (default off).
- **API (additive):** `backend/openapi/15.yaml`: Mattermost fields on channel create/update,
  `POST /projects/{id}/channels/{channel_id}/test`, `POST /channels/{channel_id}/mattermost/actions`;
  `ChannelOut` gains `server_url`, `callback_base_url`, `locale`, `trust_email_accounts`;
  `allowed_origins` is optional on create (still required for a widget). Creating a channel with
  another kind's field is now `422 channel_field_not_for_kind`, as an update already was. A
  replaced bot token is audited as `replace_channel_bot_token`.
- **Configuration:** `CHANNEL_INTERIM_AFTER_S` (15), `CHANNEL_MAX_SOURCES` (3).
- **Console:** the Channels screen adds Mattermost; the agent wizard has a **Channels** tab.
- **Database:** migration `15_0002`: `channel_threads` (one row per thread and person) and the
  alert kind `channel_listener_failed`. Additive; the downgrade drops the table and refuses while
  alert rules of the new kind exist.
- **To do:** nothing for an existing installation. For Mattermost: the setup steps in the guide
  (bot account, Show Email Address, untrusted internal connections, `ALLOWED_INTERNAL_HOSTS`);
  people with Mattermost e-mail/password accounts are refused until the channel accepts them.

## 2026-12-01 · triage-3 · Wave 10 follow-ups (FOLLOWUP-243, 248-253)

- **Client address behind the proxy (252):** new setting `TRUSTED_PROXIES` (IP addresses or
  networks, empty by default = unchanged). With the `tls` profile, set it to the proxy's address:
  the audit log, the widget sign-in's per-address limit and API keys' `allowed_cidrs` then use the
  client's address from `X-Forwarded-For` (uvicorn's proxy-header middleware; the rightmost
  address no trusted proxy added). A host name, `*`, `0.0.0.0/0` or `::/0`, or a malformed entry stops the start.
  **Behaviour change:** the backend image starts uvicorn with `--no-proxy-headers`, so its
  implicit trust of `127.0.0.1` is gone; the setting is the only source. The `tls` proxy now
  sends `/api/` straight to the backend (before: through the console's rewrite, which never
  adds the client's address). Guide: `docs/kurulum.md`, "TLS reverse proxy".
- **vLLM tool calls (243):** the vLLM overlay starts with `--enable-auto-tool-choice` and
  `--tool-call-parser`; new required `VLLM_TOOL_CALL_PARSER` (Qwen: `hermes`). Preflight stops
  with `vllm_tool_call_parser_missing` when it is empty. Not verified on a GPU server.
- **`secrets` rule:** a `*_FILE`/`*_PATH`/`*_DIR` setting's absolute path is no longer a token
  (253); the part of an overlapping weaker secret outside the stronger one is now masked too
  under `redact`/`mask` (251); the search tool's result keeps its document-name exemption at
  `tool.post` (249). The entropy threshold is unchanged. Guide: `docs/guardrail.md`.
- **Raw ingest (248):** the knowledge base id is no longer scanned or masked as metadata; a
  random id could read as a card number and stop a PRSIM ingest with `customer_data_suspected`.
- **Console (250):** a document skipped with `name_secret` shows its reason.
- **To do:** vLLM installations set `VLLM_TOOL_CALL_PARSER` before the next `up`. `tls`
  installations may set `TRUSTED_PROXIES` (docs/kurulum.md); nothing else.

## 2026-11-30 · 15-1 · Channels: the web widget

- **What:** a project admin adds a **web widget** channel (**Operate → Channels**): an agent on
  an intranet page with one `<script>` tag, in both profiles and with no outbound traffic. The
  intranet signs a short-lived token with the channel's key (shown once); `POST
  /api/v1/auth/exchange` maps the e-mail to the platform account (17) and opens a widget session
  that reaches only that channel's chat. Answers and sources are the chat's (same run path,
  `channel=widget`). Guide: `docs/kanallar.md`.
- **API (additive):** `backend/openapi/15.yaml` (channels, channel kinds, identities, stats,
  widget embed, exchange); 06a `RunCreate.channel` accepts `widget` (only with a widget session);
  03c alert kind `channel_identity_unmatched`.
- **Console framing:** every console page now answers `Content-Security-Policy:
  frame-ancestors 'none'` and `X-Frame-Options: DENY` (before: no framing header at all). Only
  `/widget/<channel id>` may be framed, by its channel's allowed origins.
- **Database:** migration `15_0001` (branch `15`): `channels`, `channel_bindings`,
  `channel_identities` (no raw e-mail), and the alert kind in `ck_alert_rules_kind`; the
  downgrade refuses while alert rules of the new kind exist.
- **To do:** nothing for an existing installation. To use the widget: add a channel, keep the
  key on the intranet server, add the token route there (`docs/kanallar.md`). If a reverse proxy
  sets its own `X-Frame-Options`/CSP for the console, leave `/widget/` to FFCore's headers.

## 2026-11-30 · fix/247-assignment · Password keywords in prose and names (BUG-247)

- **What:** the `secrets` rule no longer takes prose or a document name after a password keyword
  for a password: `Şifre sıfırlama talepleri…`, `şifre yenileme`, `Parola politikası`,
  `password-reset-guide.md`. With `secrets` enforced, the answer of a password-reset FAQ was
  blocked. With `:`, `=` or `is` after the keyword the value is still always a finding; without a
  separator it is one when it mixes letters and digits or has other symbols (`password hunter2`),
  has a number and is not a name joined to the keyword (`password Summer.2024`,
  `password Blue-Horse-42`), or opens with a quote. Letters only without a separator are not a
  finding (`password hunter`).
  Thresholds are unchanged. Guide: `docs/guardrail.md` "Password keywords".
- **New findings (enforce users notice):** a keyword after `_` now counts, so environment and
  compose lines such as `DB_PASSWORD="…"`, `POSTGRES_PASSWORD: …` and `export DB_PASSWORD=…`
  are `PASSWORD` findings (before they passed unseen). With `secrets` enforced, a pasted `.env`
  line is blocked; code such as `user_password = x` is a finding. A keyword inside a longer name
  (`PASSWORD_MIN_LENGTH`, `password_hash`) is not.
- **Kapı 0:** unchanged (it checks names for API tokens only).
- **To do:** nothing.

## 2026-11-28 · fix/secrets-paths · Document names at egress (BUG-246)

- **What:** with `secrets` enforced at egress, an answer built on a Confluence source
  (`confluence/DEMO/2001/2001.md`, `…/architecture-overview.md`) was blocked: the name in the
  SOURCES header read as a token. Egress `secrets` now skips a document name where it heads its
  source (`[n] <name>`) for the sources that passed egress in the run (a resumed run takes them
  from its saved sources); nothing is cut, other rules
  still see the name, and chunk text, question and model text are checked in full. Known limits:
  a key in a folder name passes; a name the model writes in its own text is still checked
  (`docs/guardrail.md` "Document names at egress").
- **Kapı 0:** only the file name is checked for a secret, not the folders of a path
  (`confluence/DEMO/2001/2001.md` passes); folder-name keys pass Kapı 0 and egress.
- **To do:** nothing.

## 2026-11-27 · fix/secrets-paths · Document paths are not secrets (BUG-246)

- **What:** the `secrets` rule no longer takes data-source document names
  (`ik-paylasim/politikalar/izin.md`) for API tokens: `/` is a segment boundary of the plain
  identifier exemption. With `secrets` enforced at egress, every answer built on a data source
  was blocked (`guardrail_block`); paths and links in chat were findings too. Thresholds are
  unchanged; random parts joined by `/` are still caught. Guide: `docs/guardrail.md` "Paths".
- **Kapı 0 (additive reason):** a document or attachment whose name carries an API token is
  skipped with `name_secret` (manual upload, attachments, raw ingest, source connectors); the
  value is not stored. Password-keyword findings do not count in names (a token after
  the keyword does: `password-<key>.txt` is refused). Only the file name is checked, not the
  folders of a path (`confluence/DEMO/2001/2001.md` passes). The console shows the
  code as it is until it gets a label.
- **To do:** nothing. Documents already indexed keep their state; Kapı 0 checks a name when the
  document is next uploaded or changed at its source (`name_secret` in the ingest report).

## 2026-11-24 · 16-3-2 · Data sources screen

- **What:** the console's **Build → Data sources** screen: list, add and edit, connection test,
  sync now, forced delete past the limit (project admin, confirmed), runs with cancel, items,
  and the permission mapping editor with every reported group. Knowledge base documents name
  their source; chat and test panel source cards link to the item in its source. Guide:
  `docs/veri-kaynaklari.md` "Console: Data sources".
- **API (additive, `openapi/16.yaml`):** `GET /data-sources/{id}/acl-groups` (project admin):
  reported groups with item count, `mapped`, `unmapped`, `wildcard`.
- **Behaviour:** a refused full run (`prune_refused`) now also writes an item-less run error
  with the count, ratio, limit and source count, as a delta run already did; a delta's detail
  ends with `cursor kept`. A network folder with an empty `include_globs` is refused
  (`422 config_invalid`; left out it is every file); a source stored with one fails its run with
  `config_invalid` instead of completing with no file.
- **Review r2 (R-16-0029):** an invalid schedule is now `422 schedule_invalid` with the field
  first in the message (it was the generic `validation_error`), shown under that field in the
  form; a source item links to its source only for http(s) addresses, as the chat card does;
  `prsim_requires_ner` has a console message (en, tr).
- **Docs correction (FOLLOWUP-229):** Confluence Cloud attachments are not downloaded in this
  release (each is a coded run error, `egress_too_many_redirects`; the page is indexed; Jira and
  Confluence Server / Data Center attachments are not affected); allowing
  `api.media.atlassian.com` is no longer suggested.
- **Safety (16-3-1 review r2 NOTE-1):** SharePoint ids Graph answers with are sent as one path
  segment, so an odd id cannot point the app token at another Graph endpoint.
- **Nothing to configure.**

## 2026-11-24 · 17-3 r2 · The recovery superadmin cannot be locked out

- **Behaviour:** `PATCH /users/{id}` (`is_active: false`, `is_superadmin: false`,
  `superadmin_access: read`) and `DELETE /users/{id}` answer 409 `last_superadmin_protected`
  for your own superadmin account and for any change that would leave no active local
  superadmin with edit access (audited `denied`). Earlier a superadmin could lock the
  installation out; the only way back was the database. Guide: `docs/kimlik.md` "LOCAL_LOGIN".
- **Screens:** the Users screen disables "Turn off" for your own account with the reason;
  temporary passwords have a copy button; a wrong current password and `local_login_disabled`
  are said on their forms instead of a general error; the sign-in callback refuses a repeated
  `state`, `code` or `error`.

## 2026-11-23 · 17-3 · Identity screens and organisation sign-in in the console

- **What:** the login screen offers "Sign in with your organisation account" when OIDC is on and
  takes a directory user name when LDAP is on; new pages `/login/callback`,
  `/account/password` (a temporary password must be changed first), Users (`/users`), Identity
  (`/identity`) and the group mappings section in project settings. The `user` role can be
  given to members and mappings; a `user` member opening a console address goes to the chat.
  Guide: `docs/kimlik.md` "Console screens".
- **Behaviour:** an LDAP password the client refuses before sending it (a control character) is
  now 401 `invalid_credentials` (audit reason `password_unusable`), not 503 (FOLLOWUP-228).
- **Test only:** `.env.test` turns OIDC on against the compose `fake-oidc` provider; the `tools`
  test runner blanks `OIDC_ISSUER`. Nothing changes for an installation.

## 2026-11-23 · 17-2 · OIDC sign-in (Keycloak, Entra ID)

- **What:** organisation accounts sign in through an OIDC provider (authorization code + PKCE);
  accounts are created at the first sign-in and groups map to projects as for LDAP. The
  provider's tokens are never stored. The login screen's button and callback page come with
  17-3. Guide: `docs/kimlik.md` "OIDC".
- **Configuration:** new `.env` names `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`,
  `OIDC_SCOPES`, `OIDC_GROUPS_CLAIM`, `OIDC_REDIRECT_URL`, `OIDC_REQUIRE_EMAIL_VERIFIED` (true),
  `OIDC_ALLOW_HTTP`, `OIDC_DISCOVERY_TTL_S`; empty `OIDC_ISSUER` keeps OIDC off. Incoherent
  settings stop the start-up; the preflight adds `oidc_incomplete`, `oidc_issuer_http`,
  `oidc_redirect_origin`, `oidc_issuer_external` (airgap) and a warning for an issuer outside
  `EGRESS_ALLOWLIST`.
- **API (additive, `openapi/17.yaml`):** `GET /auth/oidc/start`, `POST /auth/oidc/callback`,
  `POST /identity-providers/oidc/test`; `GET /auth/providers` reports `oidc`;
  `/identity-providers` gains `issuer_host` and `code`. `PATCH /users/{id}` links to `oidc`
  when OIDC is configured.
- **Test only:** compose `fake-oidc` service in the `test` profile.
- **Review r2:** the provider's error answer (`POST /auth/oidc/callback` with `error` and
  `state`) is 400 `oidc_idp_error` and audited; linking a waiting account needs a verified email
  whatever `OIDC_REQUIRE_EMAIL_VERIFIED` says (no Entra linking, `docs/kimlik.md`); a key of
  another type than the token's algorithm and an empty `sub` are 400 `oidc_token_invalid`;
  an authorization endpoint with its own query works; start and callback are `no-store`.

## 2026-11-23 · 16-3-1 · Data sources: SharePoint Online / OneDrive

- **What:** a new data source kind `sharepoint` (Microsoft Graph, application identity) reads
  SharePoint Online and OneDrive document libraries; deletions at the source leave the index in
  the next delta run (same safe delete rule). Guide: `docs/veri-kaynaklari.md` "SharePoint
  Online and OneDrive". `llmaas` only; refused with `OFFLINE=true`.
- **Configuration:** nothing new; add `graph.microsoft.com`, `login.microsoftonline.com` and
  `<tenant>.sharepoint.com` to `EGRESS_ALLOWLIST` before registering a SharePoint source.
- **API (additive):** `DocumentOut` gains `source`, `source_url`, `data_source_id` (null for
  uploads). **Behaviour change:** `DELETE …/documents/{id}` on a document a live data source
  brought answers `409 document_from_source` (it used to delete it, and the source's next run
  brought it back); delete it at the source or narrow the source's filter.
- **No migration.** The sync state's cursor column holds a driver token for SharePoint.
- **Safety (review r1):** a file without a path is never taken for a deletion
  (`item_path_missing`, resolved through its folder first); the Graph token goes to the
  Graph address only; repeated next links stop with `pagination_loop`; site ids are
  checked; every permission page is read; folders and patterns ignore letter case.

## 2026-11-23 · 17-1 · Directory sign-in (LDAP / Active Directory)

- **What:** organisation users sign in with their directory account on the same login form;
  their account is created at the first sign-in and directory groups map to project roles
  (`identity_group_mappings`, edited per project). The `user` role (end user: chat, own memory)
  is assignable. A daily `identity_sync` deactivates accounts the directory removed or disabled.
  Superadmins import local exception accounts from CSV. Guide: `docs/kimlik.md`.
- **Configuration:** new `.env` names `LOCAL_LOGIN`, `LDAP_*`, `DEFAULT_PROJECT_FOR_NEW_USERS`,
  `AUTO_PROVISION_FROM_CHANNELS`, `OIDC_INACTIVE_AFTER_DAYS` (all optional; empty `LDAP_URL`
  keeps today's behaviour). Incoherent LDAP settings stop the start-up and the preflight.
- **Migration `17_0001` (additive):** `users.auth_source`, `external_id`, `last_login_at`,
  `must_change_password`; `users.password_hash` becomes nullable (directory accounts have none);
  a superadmin must be local (CHECK); `project_members.membership_source`; new table
  `identity_group_mappings`. The downgrade refuses while directory accounts exist.
- **API (additive):** `GET /auth/providers`, `…/identity-mappings`, `GET /identity-providers`,
  `POST /identity-providers/ldap/test`, `POST /users/import` (`openapi/17.yaml`);
  `CurrentUser`/`UserOut` gain `auth_source` and `must_change_password` (`UserOut` also
  `last_login_at`); `PATCH /users/{id}` accepts `auth_source` to link a local account (its
  password is deleted). New refusals: 503 `identity_provider_unavailable` (no local fallback),
  403 `user_inactive` (a disabled account used to get 401), 403 `local_login_disabled`,
  409 `identity_conflict`, 400 `external_identity`, 422 `superadmin_must_be_local`, 403
  `password_change_required` (an imported account before its first password change), 400
  `password_unchanged`, 422 `identity_provider_not_configured`. `PATCH /users/{id}` also takes
  `auth_source: local` to take a link back before the first directory sign-in (answer field
  `temporary_password`, once).
- **Deactivation guard (r2):** `identity_sync` deactivates nothing when the directory cannot
  be asked or more than `IDENTITY_SYNC_MAX_DEACTIVATE_RATIO` (0.2) of the accounts are
  missing (alert kind `identity_sync_refused`, new; `ffcore.cli identity-sync --force`). Its own
  deactivations reopen when the directory accepts the account again (`users.deactivated_by`).
  Several mappings: the highest role brings its own access. LDAP referrals are not followed.
- **Behaviour:** changing a member on the members screen marks the membership manual (group sync
  no longer moves it). Dependencies: `ldap3` 2.9.1, `pyasn1` 0.6.1 (in `uv.lock`, so in the
  offline wheel set).

## 2026-11-23 · 16-2 · Data sources: Confluence and Jira

- **What:** `kind: confluence` and `kind: jira` sources, Server/Data Center (`deployment:
  server`, personal access token) and Cloud (`deployment: cloud`, e-mail + API token; refused
  with `OFFLINE=true`). Registered by the project admin with an address, a credential and an
  optional scope (space keys, JQL); docs/veri-kaynaklari.md.
- **Search and chat (additive):** a search hit and a chat source carry `source_url` (the page
  or issue in its system; `null` for uploads). Existing clients ignore the new field.
- **Egress overlay:** `sync-worker` gets `EGRESS_PROXY_URL`; add Atlassian Cloud sites to
  `EGRESS_ALLOWLIST`, internal Confluence/Jira hosts to `ALLOWED_INTERNAL_HOSTS`.
- **Permissions:** a restricted Confluence page or a Jira issue with a security level is
  readable only through a mapping of its restriction (`group:`, `user:`,
  `security:<KEY>/<level>`); the space or project mapping does not open it. Jira comments
  restricted to a role or group and service desk internal notes are not indexed; person name
  fields and mentions are not indexed.
- **Weekly full run:** `FULL_SYNC_EVERY_DAYS` (default 7, `0` = never; sync-worker) turns a
  scheduled run into a full run when the last full is that old, so narrowed permissions and
  deletions reach the index without a person starting one. Set it in `.env` to change it.
- **Cloud attachments:** add `api.media.atlassian.com` to `EGRESS_ALLOWLIST` for Confluence
  Cloud attachments (otherwise each fails loudly in the run).
- **Nothing to migrate.**

## 2026-11-22 · 16-1 · Data sources: core and network folder

- **What:** a knowledge base can be fed from a live source on a schedule instead of uploads
  (docs/veri-kaynaklari.md). 16-1 ships the core (three layers raw/silver/gold, the safe delete
  rule, Kapı 0 for attachments before download, permission mapping) and the **network folder**
  source; Confluence/Jira come in 16-2, SharePoint and the console screen in 16-3.
- **Who registers what (r2):** a network-folder source (and its root/filters) is registered by a
  **superadmin** only (`403 fs_source_superadmin_only`): one share serves every project. A
  knowledge base fed by an active source cannot be deleted (`409 knowledge_base_has_sources`).
- **New service:** `sync-worker` (backend image, queue `sync`, C10, `SYNC_WORKER_MEM_LIMIT`
  default 2g) runs the raw layer and a minute tick for schedules. The ingest `worker` gains `source_layer_job` (silver, gold). Both
  start with the stack; no port is published.
- **Settings and volumes:** `FS_SOURCES_HOST_DIR` (host directory, mounted read-only at
  `/data/sources` in backend and sync-worker), `FS_SOURCES_BASE`, `PRUNE_MAX_RATIO` (0.2),
  `ATTACHMENT_MIN_DATE` (empty = no rule), `ARQ_QUEUE_SYNC` (`sync`). Defaults work unchanged.
- **API (additive, `backend/openapi/16.yaml`):** `…/data-sources` (register, test, sync, runs,
  items, ACL mappings). New alert kind with an emitter: `prune_refused` (rules for it can be
  created now). `make sync PROJECT= SOURCE= LAYER= MODE=` queues a run.
- **Migration:** `16_0001` adds six tables (`data_sources`, `source_items`, `source_attachments`,
  `sync_runs`, `source_sync_state`, `acl_mappings`); nothing existing changes.
- **Unchanged behaviour, one code path:** deleting a document (`DELETE …/documents/{id}`) runs
  the same removal steps as before from `knowledge/removal.py`, which a source's safe delete
  uses too.

## 2026-11-22 · 14-2 · User memory screens

- **What:** the member's **My memory** page (`/memory`: list, edit, delete, delete all, remember
  this, memory off/on), the "I took these into account" note with a one-click forget under an
  answer and the "I noted: … [Delete]" line after a turn, the agent wizard's **Memory** tab and
  **Settings → Memory** in the console (project default, the principle that administrators
  never see the text, statistics). The console's Settings item is no longer "coming soon".
  Guide: `docs/hafiza.md`.
- **API (additive):** `budget.question_truncated: true` when a question longer than a run's
  input limit was searched with its first 20,000 characters. `PUT …/memories/settings` now also
  checks the extraction model when it changes while memory stays off; turning memory off with
  the model in use always works.
- **e2e:** global setup adds a `memory` project (analyst, analyst reader, project admin and a
  `memory` account); memory specs need the NER weights in the stack's model cache and skip with
  `memory_requires_ner` otherwise (`docs/onyuz.md`).

## 2026-11-22 · 14-1 · User memory (backend)

- **What:** a member's assistant remembers lasting facts about them (role, preferences, recurring
  context, explicit decisions) inside the organisation. After a completed run a background job
  (`llm-background` queue, model slot interactive-low) asks the `memory-extract` model for 0-3
  items; each passes the memory PII check (the project's PII categories plus person names,
  action `block`), the confidence threshold and dedupe (similarity > 0.9 supersedes and archives
  the old item). At the next run `prepare` adds the user's items to the system message (profile
  always, then `recall_top_k`, within `context_policy.memory_max_tokens`) and records
  `memory_used` (ids and kinds only). Memory is **off** by default; turning it on needs the
  installation's NER model. Screens and the user guide come with 14-2.
- **Limits and recall:** a member at `max_items_per_user` keeps learning: the new item stays
  active and the least used older one is archived. Only the items that fit the memory share are
  marked used (the others are named in `budget.dropped.memory`), and recall reads only the kinds
  the settings allow now. Whether memory works for a run (setting, opt-out) is read by the agent
  worker itself: a run with memory off makes no memory call.
- **API (additive, `backend/openapi/14.yaml`):** `…/memories` (own items: list, "remember this",
  edit, delete, delete all), `…/memories/opt-out`, `…/memories/stats` and `…/memories/settings`
  (admin), and the worker's `/internal/memories/{recall,related,candidates}` (service account).
  New error codes: `memory_pii_blocked` (400), `memory_text_invalid` (400, the text holds the
  memory block's markers `[USER MEMORY]` / `[/USER MEMORY]`), `memory_not_owner` (403),
  `memory_disabled`, `memory_opted_out` (409), `memory_requires_ner` (422: turning memory on, and
  every write while the NER model is missing), `memory_unavailable` (502, a memory call of the
  worker failed, transport errors included). `PUT …/memories/settings` with `enabled: true`
  refuses an `extraction_model` that is not an active chat model of the project
  (`model_not_found`, 400). An item's `status` is `active` or `archived`.
- **Run events:** `llm_call.request_messages` shows the memory block as
  `[memory: n items <ids>]` (the text is the user's, analysts read run events; the whole block is
  replaced, whatever an item contains); `budget` gains
  `memory` (`on`, `off`, `opt_out`, `no_user`) when the run has a user; the extraction outcome is a
  `progress` event `{"memory_extraction": {...}}` with ids and counts. A refused memory text
  is recorded in `guardrail_events` (policy `memory`) with its categories and no text preview.
- **Migration:** `14_0001` creates `memories` (`embedding vector(EMBED_DIM)`), `memory_settings`
  and `memory_opt_outs` (no change to existing tables; `alembic downgrade 11_0001` removes them).
  Retention class `memory` now deletes items unused for `keep_days` (365) and expired ones.
- **Configuration:** `MEMORY_MIN_CONFIDENCE` (llmaas 0.6, airgap 0.7; `.env.example`). Langfuse
  prompt `memory_extract` (seed `backend/prompts/memory_extract.md`, `make seed-prompts`).
- **Action:** `make seed-prompts` once (adds `memory_extract`); the `migrate` service applies
  `14_0001` at `make up`. New `frontend/lib/api/schema-14.d.ts` for API clients.

## 2026-11-22 · followup-triage-2 · Readiness model window, e2e image and screenshots, hook comments

- **What:** `/readyz` `ollama_context` and `ollama_runtime_context` read each active Ollama
  model's `limits.context_window` (the field the console and the seed write) and check it even
  when no agent is published; before, they read a `context_tokens` key models never carry and
  were skipped without an agent (FOLLOWUP-219). Published agents' `limits.context_tokens` still
  count. The detail text says `largest needed context=N`.
- **Changed (tests and tooling, no API change):** the e2e service runs an image with the
  frontend's `node_modules` built in (`frontend/Dockerfile.e2e`, `ffcore/e2e:<FFCORE_VERSION>`);
  runs no longer call `npm ci` and do not reach the npm registry; a changed lock file stops the
  run with `e2e_deps_stale` (FOLLOWUP-220). Screenshots are written only when
  `E2E_SCREENSHOT_DIR` is set (FOLLOWUP-221). The agent hook reads `#` comments as comments and
  checks commands behind `timeout` (FOLLOWUP-214).
- **Action:** an install with `INFERENCE_BACKEND=ollama` whose `OLLAMA_CONTEXT_LENGTH` is below
  an active Ollama model's `context_window` now gets 503 `context_configuration_invalid` from
  `/readyz` (it was hidden before): raise `OLLAMA_CONTEXT_LENGTH` or lower the model's window in
  the console. An active Ollama model with no published agent while Ollama does not answer now
  gets 503 `ollama_unreachable` from `ollama_runtime_context` (it was `skipped`, 200 before):
  start Ollama or deactivate the model. e2e: build the image once per stack
  (`docker compose --profile e2e up --build --pull never --no-start --no-deps e2e`, docs/onyuz.md)
  and drop `npm ci &&` from `run e2e` commands.

## 2026-11-21 · 11-2 · Chat approval, question, rating and portal settings

- **What:** the chat (docs/chat.md) approves or rejects an action inline for a member with `edit`
  access and role >= the approver role, and says who approves to anyone else; it answers an
  agent's `ask_user` question; it rates an answer (helpful / not helpful, optional note). The
  console's agent screen gets a Portal tab: welcome text, up to three example questions and an
  accent colour, shown by the chat (docs/agentlar.md, "Chat portal settings").
- **API (additive):** `POST …/runs/{id}/feedback` takes `source` (`review`, the default and the
  old behaviour, or `chat`: the run's own user only, stored in `messages.user_feedback`, Langfuse
  score `user_feedback`). `PATCH …/agents/{id}` takes `portal_config`; `AgentOut`,
  `GET …/chat/agents` and the conversation messages (`user_feedback`) return the new fields.
- **Migration:** `11_0001` adds two nullable `jsonb` columns, `messages.user_feedback` and
  `agents.portal_config` (no data change; `alembic downgrade 12_0002` removes them).
- **Changed:** the console test panel's approval and answer texts moved to the shared
  `RunCards` messages; the panel looks and behaves as before.
- **Action:** none beyond the usual upgrade: the `migrate` service applies `11_0001` at `make up`. Regenerated
  `frontend/lib/api/schema-06a.d.ts` and `schema-06b.d.ts` for API clients that use them.

## 2026-11-20 · 11-1 · End user chat (`/chat`)

- **What:** the console serves `/chat` (docs/chat.md): the selected project's published agents,
  your own conversations, streamed answers with tool cards and source cards that open the cited
  passage, the "not found in the sources" badge, soft delete. A `user` member lands on `/chat`
  after sign-in. New 06a calls: `GET …/chat/agents`, `GET …/conversations`,
  `GET …/conversations/{id}/messages`, `DELETE …/conversations/{id}` (open in read-only access,
  audit `delete_conversation`), `GET …/runs/{id}/sources/{chunk_id}` (the caller's document ACL;
  `source_deleted`, `source_reindexed`, `source_not_visible`).
- **Changed:** a new conversation's title is the first 60 characters of its first message,
  whitespace collapsed (was 80). The console test panel's tool and source cards are the shared
  chat components; the panel looks and behaves as before.
- **Action:** none. Regenerated `frontend/lib/api/schema-06a.d.ts` for API clients that use it.

## 2026-11-20 · hook-egress-1 · Backend egress through the forward proxy, initdb role pair, agent guard in block mode

- **What:** with the `egress` profile the backend's own outbound calls (remote MCP servers,
  OpenAPI tools, alert webhooks, external agents) go through the forward proxy: `EGRESS_PROXY_URL` (new setting, `http://<host>:<port>` or empty; the egress
  overlay sets `http://egress-proxy:3128` for `backend`, `worker`, `agent-worker`,
  `agent-worker-bg`). The backend keeps its host rules and sends external hosts to the proxy by
  name; the proxy applies the address rules. A proxy refusal is the error code
  `egress_proxy_denied`; an invalid setting stops start-up with `egress_proxy_url_invalid`
  (FOLLOWUP-208).
- **What:** initdb (`deploy/postgres/initdb/20-app-role.sh`) also stops when `APP_DB_PASSWORD`
  is set without `APP_DB_USER`; the preflight's `db_role_owner` message asks for both settings
  (FOLLOWUP-213).
- **Not through the proxy:** SMTP alerts; under the `egress` profile they fail with a connection
  error (use a webhook alert channel).
- **What to do:** nothing for existing installations without the `egress` profile. With it,
  remove any workaround that kept the profile off for tools, webhooks or remote MCP servers
  (docs/kurulum.md "Egress").
- **Development only:** the agent guard (`.claude/settings.json`) runs in `block` mode; bare
  `docker build`/`buildx build` is refused like `compose build` (FOLLOWUP-210).

## 2026-11-20 · 12-2 · Least-privileged database role, backup and restore, vLLM overlay, installation guides

- **What:** the application can connect to Postgres as `ffcore_app`, a role without DDL
  (FOLLOWUP-46): initdb creates it from `APP_DB_PASSWORD` on a fresh volume
  (`deploy/postgres/app-role.sql` holds the grants and serves existing volumes); migration
  `12_0001` makes the audit partition functions run as the owner (SECURITY DEFINER, fixed
  `search_path`, no PUBLIC execute) and adds detach/drop functions that retention now uses;
  `12_0002` keeps partitions younger than 365 days out of their reach and leaves the role
  INSERT and SELECT only on the audit log.
  `deploy/backup.sh` and `deploy/restore.sh` (FFCore and Langfuse databases, knowledge storage,
  Qdrant volume, optional traces; counts and SHA-256 manifest; restore only onto fresh volumes).
  `deploy/docker-compose.vllm.yml` (profile `vllm`, GPU) with its image in
  `deploy/offline/images-vllm.txt`. `docs/kurulum.md` is the full `llmaas` guide,
  `docs/kurulum-kapali-ag.md` the closed-network one, `docs/donanim.md` the sizing page.
- **Changed:** application services read `DATABASE_URL` with `APP_DB_USER`/`APP_DB_PASSWORD`
  (owner when empty); `migrate` and `tools` keep the owner. `make smoke` (preflight) fails in
  `llmaas` when the application would connect as the owner (`db_role_owner`) and knows the
  `vllm` profile. The tools image has no apt layer of its own (FOLLOWUP-95; make and curl are in
  the base layer, so the runtime image carries them too); `UV_INDEX_URL`/`UV_FIND_LINKS` build
  arguments point uv at an internal mirror (`deploy/offline/wheels.sh`). `deploy/offline/save.sh`
  takes `IMAGES_TXT` like `verify.sh`.
- **Action:** `llmaas` installations: set `APP_DB_USER=ffcore_app` and `APP_DB_PASSWORD` (both or
  neither: `db_role_incomplete` otherwise, in every profile); on an existing volume run
  `deploy/postgres/app-role.sql` once and set the role's password (docs/kurulum.md, "Database
  role"), or `make smoke` fails. `airgap` installations may stay on the owner (smoke names it).
  Run the backup before updating.

## 2026-11-20 · 12-1 · Egress proxy and TLS reverse proxy overlays, compose preflight, LiteLLM schema health

- **What:** two optional overlays for `llmaas` (docs/kurulum.md): `egress` (Squid forward proxy;
  the app network becomes internal, LiteLLM's provider calls go through the proxy, which applies
  `EGRESS_ALLOWLIST` by host name and refuses private destinations) and `tls` (nginx; internal
  HTTPS listener for the console and API, public listener for `/channels/teams/messages` only).
  New `scripts/compose_preflight.py` (`make preflight`, `make egress-list`); `make smoke` runs it
  first. `docs/veri-isleme.md`, the data processing record template.
- **Changed:** LiteLLM's healthcheck and `make smoke` also ask `/key/info` with the master key; a
  half-migrated LiteLLM database (500) is now unhealthy instead of healthy (FOLLOWUP-82). `make
  smoke` fails on an incoherent `COMPOSE_PROFILES`/`COMPOSE_FILE` pair (FOLLOWUP-35) and on an
  unknown profile name. `deploy/offline/images.txt` lists the proxy and nginx images, so the
  offline archive (package 19) carries them too.
- **Review r1 (before merge):** the public listener sends the fixed Teams path to the backend,
  never the client's raw path; the proxy also refuses benchmark, reserved, unspecified and
  IPv4-mapped IPv6 destinations; `EGRESS_ALLOWED_PORTS` must be 1-65535 (preflight and proxy).
- **Known limit:** with the `egress` overlay the backend's own direct external calls (remote MCP
  servers, OpenAPI tools, alert webhooks, external agents) fail with a connection error until
  FOLLOWUP-208.
- **Action:** none for existing installations (both overlays are off unless added). An
  installation whose `COMPOSE_PROFILES` names a profile no compose file defines now fails smoke
  by name: remove the name.

## 2026-11-20 · triage-1 · Admin manages user-only documents, one audit row per refusal, no backend as provider or webhook

- **What:** a project admin (and a superadmin) gets, changes and deletes a knowledge base document
  readable by named users only through `GET`, `PATCH` and `DELETE …/documents/{id}` (it got 404
  before; FOLLOWUP-202). The document list, search and ingest report still hide it.
- **Changed:** a refusal inside a change endpoint (for example an analyst changing a document's
  ACL or renaming an external agent) writes one `denied` audit row, not two: the row of the
  change, with the resource it is about and the reason (`after.code`, `after.min_role`,
  `after.write`; FOLLOWUP-203). Refusals before the endpoint keep their `route` row. A provider
  `base_url`/`api_base`, an alert rule `webhook_url` and the default webhook URL that point at the
  backend itself (its `INTERNAL_API_URL` origin, the `backend` service name, loopback on port 8000)
  are refused with 400 `endpoint_is_platform` when saved, even when `ALLOWED_INTERNAL_HOSTS` lists
  the backend; the connection test answers `endpoint_is_platform`, LiteLLM reconcile skips such a
  model with that code and a webhook delivery fails with it (FOLLOWUP-194).
- **Action:** audit queries that counted two rows per refusal count one. A provider or webhook
  saved earlier with the backend's address stops working; give the target service's address.

## 2026-11-19 · 04b-2 · Scope filter, Turkish normalizer layer, video flag, threshold table, Ollama runtime context

- **What:** agent definitions accept `knowledge[].filter.scope` (document sources, exact match)
  and the search API takes a list as a metadata filter value (any of the values). Opt-in
  `TEXT_NORMALIZE_TR` (circumflex folding on silver and queries). `VIDEO_TRANSCRIPT_ENABLED`
  (stays `false`: this build has no transcriber) and the `video` reconversion preset. New
  `GET …/knowledge-bases/{kb_id}/query-stats` and the threshold table (docs/bilgi-tabani.md).
  `/readyz` adds `ollama_runtime_context` (Ollama `/api/ps`, not yet verified against the pinned
  image, ENV-204) and `ingest_queue`.
- **Changed:** Markdown uploads are read as written instead of through Docling (engine
  `markdown`, no weights needed; FOLLOWUP-87). Kapı 2 counts English function words too, so
  short English prose is no longer `no_prose` (FOLLOWUP-145). A search answers 409
  `normalizer_config_mismatch` while indexed documents are in another normalizer form than the
  setting gives. The internal key search applies `filters` (it ignored them before).
- **Action:** none by default. Switching `TEXT_NORMALIZE_TR` on needs `make reindex LAYER=silver
  FULL=1` per knowledge base; until then its searches answer 409. Do not set
  `VIDEO_TRANSCRIPT_ENABLED=true` (start-up stops with `video_transcriber_unavailable`). Markdown
  documents indexed before keep their Docling silver until a silver reindex.

## 2026-11-19 · 10c-3 · MCP servers screen and monitoring; exam summary fix

- **What:** the console gets the MCP servers screen (`/mcp-servers`, Build menu, developer and up;
  changes are a project admin's): publish an OpenAPI document or a remote MCP server, choose and
  rename its operations, publish or stop it, test the upstream, add it as a tool, and a
  Monitoring tab with the last 24 hours and the last calls (docs/onyuz.md "MCP servers").
- **Changed:** the tool form no longer offers the OpenAPI kind (the backend already refused it
  with `422 openapi_tool_via_mcp_server`); OpenAPI services go through MCP servers.
- **Fixed (09, FOLLOWUP-197):** a stored exam summary that is not an object at all (a bare number
  or `true`) made `GET /eval-runs/{id}` and the suite's exam list answer 500; it is now
  `summary: null` with the `eval_summary_invalid` warning, like any other summary that does not
  fit the contract.
- **Action:** none.

## 2026-11-19 · 04b-1 · migrate-vectors, ingest report, document ACL edit, reconversion presets

- **What:** `make migrate-vectors` copies a knowledge base's vectors between pgvector and Qdrant
  without re-embedding and exits 1 when the counts differ (docs/bilgi-tabani.md "Moving vectors
  between drivers"). New `GET …/knowledge-bases/{kb_id}/ingest-report`; `PATCH
  …/documents/{id}` takes `acl_roles`, `acl_users`, `acl_open` (project admin only); `POST …/reindex` takes `preset`
  (`make reconvert`); the search response adds `filtered` and `rerank_truncated` (additive).
- **Changed:** uploading identical bytes under the same name keeps the version (was version + 1;
  outcome `unchanged` as before, FOLLOWUP-157). Deleting a document or a knowledge base removes
  its silver and `.raw.md` files; raw stays (FOLLOWUP-133). Re-uploading under an existing
  name keeps the document's ACL when no ACL is sent (was reset to `analyst`); a different
  ACL is admin only (403), and a name whose document the caller cannot read is 409
  `document_name_taken` (admins exempt).
- **Schema:** migration `04b_0001` adds `chunks.sparse` (jsonb, nullable); the bge-m3 sparse
  weights are stored with every new chunk, so Qdrant reuses unchanged vectors at a gold reindex.
  Rows written before stay `NULL` until a gold reindex or `migrate-vectors … TO=qdrant`.
- **Action:** run the migration (`migrate` service, on every `up`). Nothing else; the vector
  driver changes only when the operator changes `VECTOR_BACKEND`.

## 2026-11-17 · 05b · Published MCP servers at /mcp/{key}/

- **What:** an OpenAPI 3 document or a remote MCP server can be published as an MCP server of
  FFCore at `/mcp/<key>/` (new API `/api/v1/projects/{project_id}/mcp-servers`, tables
  `mcp_servers` and `mcp_server_calls`, migration `05b_0001`). Callers: the platform runtime,
  and with `access: token` API keys with the `tools_invoke` scope. Each call passes the request
  quota and the guardrail (`tool.pre`, `tool.post`) and is logged (docs/araclar.md "Publish an
  MCP server").
- **Changed:** registering a tool with `kind: openapi` is `422 openapi_tool_via_mcp_server` (was
  `201`, not callable): publish the document and add the server to the tools instead. A tool
  endpoint on the backend itself is `400 endpoint_is_platform` unless it is a published server's
  own `<INTERNAL_API_URL>/mcp/<key>/` with `forward_user` (FOLLOWUP-159).
- **Upstream safety (05b review r1):** OpenAPI path keys must start with one `/` and stay in the
  base path (`422 openapi_path_invalid` at upload); every call keeps the registered scheme, host
  and port (`upstream_origin_mismatch`) and refusals before a request are logged as `denied`.
- **New setting:** `MCP_UPSTREAM_MAX_BYTES` (default 1048576): the largest upstream answer a
  published OpenAPI server accepts.
- **Action:** run the migration (`migrate` service, on every `up`). Existing tools keep working.

## 2026-11-17 · 10c-2 · Governance screens; exam items endpoint; typed exam summary

- **What:** the console gets Overview, Usage, API keys, Quotas, Alerts (new menu item, with a
  header badge of open alerts) and Data retention screens on the existing 03c API. The exam API
  gets `GET /projects/{pid}/eval-runs/{id}/items` (paged item results, status filter) and
  `EvalRunOut.summary` is the typed `EvalSummary` in 09.yaml (same JSON as before). The run page
  keeps reading a run it could not read and says why; a run that is gone (404/410) stops it.
- **Why:** brief 10 (10c-2), FOLLOWUP-185 (the console showed only the 10 worst exam items),
  FOLLOWUP-192, FOLLOWUP-130 (the retention screen says the real run ignores `RETENTION_DRY_RUN`).
- **Action:** none. Data retention is in the menu only for superadmins (the API serves it only to
  them); API keys stay admin-only.

## 2026-11-17 · fix/10b-sse-bekci · A silent run stream reconnects

- **What:** the console ends a run event stream (agent test panel) that sends nothing for 30 s,
  three backend keepalive intervals, and reconnects with `Last-Event-ID`; a failed read is
  treated the same way. While the stream reconnects, or after it is reported lost, the test panel
  reads the run with `GET /runs/{id}` every few seconds and shows the server status; a failed read
  is shown with its code and retried until the server answers or the run has ended. A start
  request that hangs for 30 s ends as lost without a run id (the run may exist: open it in Runs).
- **Why:** a half-open connection (backend restarted, a proxy dropping an idle socket) never
  closes, so the panel kept showing the run as live with no update (FOLLOWUP-188; the exam
  stream got the same watchdog in 10c-1).
- **Action:** none with the default `sse_keepalive_s` (10 s). The console expects a keepalive at
  least every 30 s: raising `SSE_KEEPALIVE_S` to 30 s or more makes quiet runs reconnect needlessly.

## 2026-11-16 · release · Version 0.1.0-m3 (M3 server rollout)

- **What:** the first named FFCore release is `0.1.0-m3`: git tag `0.1.0-m3` on `main` and
  `FFCORE_VERSION=0.1.0-m3` in `.env.example`. Image tags (`ffcore/backend`, `ffcore/frontend`,
  `ffcore/tools`) and the offline bundle (`deploy/offline/save.sh`) use the same value.
- **Why:** the PayCore M3 server runbook and Jenkins/Nexus plan need one version string for
  checkout, image build and `.env`; `0.0.0` was a placeholder.
- **Deployment:** set `FFCORE_VERSION=0.1.0-m3` in the server `.env`; check out tag `0.1.0-m3`
  before `docker compose build backend frontend`.

## 2026-11-16 · 10c-1 r2 · Event streams are not compressed or buffered

- **What:** every event stream (`text/event-stream`: 06a `POST /agents/{key}/runs`,
  `GET /runs/{id}/stream`, `POST /runs/{id}/resume`; 09 `GET /eval-runs/{id}/stream`) is sent
  with `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no`. Before, the exam
  stream had only `no-cache` and the run streams `no-cache` + `X-Accel-Buffering: no`.
- **Why:** the console reaches the API through its Next.js proxy, which gzip-compresses
  responses and so held a live stream back until it ended: the exam page showed no progress
  until the exam was over. `no-transform` tells any proxy not to compress the stream.
- **Action:** none. A reverse proxy in front of the console that compresses or buffers responses
  must leave `text/event-stream` alone; if progress arrives in one piece at the end, check its
  compression and buffering settings for these paths.
