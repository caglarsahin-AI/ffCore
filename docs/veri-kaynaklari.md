# Data sources (FFCore Knowledge, package 16)

A data source feeds one knowledge base from a live system on a schedule, instead of manual
uploads: what is added or changed at the source is indexed, what is really deleted there leaves
the index, and the source's permissions are carried to the documents. 16-1 ships the core and
the **network folder** source, 16-2 **Confluence** and **Jira** (Server/Data Center and Cloud);
16-3 **SharePoint Online/OneDrive**, 16-3-2 the **Data sources** console screen. The word "connector" is not used
(TERMINOLOGY): a source is a *data source*, its code a *driver*.

| Source | Profiles | Package |
|---|---|---|
| Network folder (SMB/NFS mount) | llmaas, airgap | 16-1 |
| Confluence, Jira Server/Data Center | llmaas, airgap (internal host) | 16-2 |
| Atlassian Cloud, SharePoint Online | llmaas only (internet; refused with `OFFLINE=true`) | 16-2, 16-3 |

## How a sync runs: three layers

Every run is one row in `sync_runs` and one layer. A source has at most one active (queued or
running) run; a second request is `409 sync_running`.

- **raw** (sync worker, queue `sync`): the only layer that talks to the source. It takes the
  source's own item count before and after listing, stores each item's bytes as given
  (`raw/<project>/<kb>/<kind>/<space>/<item>/payload.<ext>`), decides attachments from the
  listing before downloading anything (Kapı 0, below) and maps permissions. An item whose bytes
  did not change is `unchanged`. A **full** run then applies the safe delete rule; a **delta**
  run never deletes on a source without deletion records (network folder, Confluence, Jira).
  Changed items are handed to silver automatically.
- **silver** (ingest worker): the driver renders the stored payload into the converter's input
  (no network) and the knowledge-base pipeline converts, gates, chunks and embeds it
  (docs/bilgi-tabani.md). Delta: only the items silver has not finished in their current version.
  Full: every item again from raw (after a converter or gate change).
- **gold** (ingest worker): rechunk and re-embed the source's documents from silver (after a
  chunking change); chunks whose text did not change keep their vector (`reused`).

Neither silver nor gold sends a request to the source. The raw layer's cursor (`source_sync_state`)
moves to the run's start time only when the listing finished and no item failed, so the next
delta looks at a failed item again.

```bash
make sync PROJECT=<project key> SOURCE=<source key> LAYER=raw MODE=full
make sync PROJECT=<project key> SOURCE=<source key> LAYER=gold MODE=full
```

`make sync` queues the run like the screen's "Sync now" and prints its id. A queued run can be
cancelled; a running raw run stops between two items (no deletion, no cursor move), a silver run
after the document it is working on, a gold run after its current slice; a run that waits for its
next slice is cancelled at once. What was finished stays;
the next silver delta does the rest. A new **full** run starts from the beginning.

**Documents at once (`parallel_documents`, 320b).** A source works on 1 to 8 of its documents at
the same time in a silver or gold run (default 3, also for the sources that existed before 0.2.6;
1 is one at a time, as before). It is how a run works, not what it writes, so it can change at any
time, also on a source that has read (unlike the text filter), and takes effect from the next run
or slice. The run still counts its documents in their order: the counters, the place a stopped run
goes on from, the five errors in a row and the timing lines are those of one at a time, and the
same corpus ends with the same document states, chunks, vectors and copy decisions with 1 and 3
(a document that repeats another's text is the copy of the one before it in the run, whichever
finished converting first). Only the split between `reused` and `embedded` can differ: a chunk's
vector is taken over from another document only once that one is written, so with several at once
a few chunks are embedded instead of reused; the vectors are the same. A cancel, the end of a
slice or the five-in-a-row stop starts no further document; those already begun end their
conversion and are counted as they end. On the five-in-a-row stop, one still waiting for its
embedding group is `failed` with `run_stopped` instead, and the next silver delta takes it again
(the table below; docs/bilgi-tabani.md, "Several documents at once"). Each document converting needs its
own converter process with its models: the worker's memory grows with the largest value of the
installation's sources (docs/kurulum.md, "Ingest worker memory"). The first run that asks for more
documents at once than any before replaces the worker's converter processes with that many, after
the files they are converting; the new ones load their models once (about a minute each) and never
add to the old ones beyond that many. A smaller value later keeps the larger set.

**Items that fail in silver or gold (04-8).** A document that did not get into the search is an
error of the run with its code, and is not counted as added or updated. What happens next depends
on the reason:

| Reason | Codes | Next silver delta |
|---|---|---|
| The vector store or the embedding service | `vector_store_error`, `vector_store_unavailable`, `embed_dim_mismatch`, `embedding_failed`, … | takes the item again |
| The document itself (broken, too slow, too large for the converter, refused by the store) | the converter's code, for example `docling_failed` or `timeout` (an attachment never started: `attachment_budget`); `vector_store_rejected` | leaves it; a new version, a full run or `make reconvert` tries it again |
| Anything else | `ingest_failed`, `item_timeout` | takes the item again |
| Converted, waiting for its embedding group when five errors in a row stopped the run (327) | `run_stopped` | takes the item again |
| Some of its vectors made, the rest left for the next slice when the run was cancelled or ended with an error (347) | `run_stopped` | takes the item again, with the vectors it has |

Five documents in a row that fail for the first reason end the run as `failed` with that code, so
an outage does not go through the whole source. One success in between starts the count again; a
broken file neither counts nor starts it again. The items after the fifth are not touched. Repair
the service and start a silver run with **New and changed**: it takes the failed items and the
rest, also after a full run (**All documents**), which opens every item before its first one. A
schedule does the same at its next run, also after a full run that you cancelled: set the schedule
to manual first when the rest must not run. After a gold run start a full gold run.

Do not restart the backend or the vector store during a long silver run: the backend computes the
embeddings, and an outage of a few documents' length stops the run.

**Long silver and gold runs.** The ingest worker does one job at a time. A silver or gold run works
for about five minutes, then goes to the end of the queue and continues when its turn comes again,
so uploaded documents are not held up for hours. It stays one run in the history: status `running`,
with counters and errors that grow while it works, and it ends only after the last one. It may
take days. A document whose embedding does not fit a slice goes on in the next one and is found by
search again when it is whole (347; docs/bilgi-tabani.md, "Embedding longer than a slice"). One item may take up to 50 minutes in a slice; above that it is recorded as `item_timeout` and the
run goes on. The next silver run tries the item again; after a gold run start a full gold run. The
attachments of one document share 20 minutes: those not started by then are recorded as `timeout`
on the document, which is indexed without them. A run that still meets the worker's limit of one
hour ends as `run_timeout`. When the worker is restarted the normal way, the same run goes on
afterwards. If the database is away when a slice starts, the worker tries again for about ten
minutes; if it goes away while a slice is at work, or for longer, the run stays `running` until it
is given up (see Schedule).

While a silver or gold run is active, also between its slices, the source starts no raw run: new
records, deletions and narrowed permissions wait until it ends. For a rebuild that takes hours or
days use the knowledge base instead of the source: **Rebuild a layer** or `make reindex` work in
slices too and do not block any source. They have no run in the history; the worker log shows their
progress (`reindex_slice`) and a document given up after 50 minutes (`item_timeout`), which is also
in the document's status.

An attachment whose raw file is gone is `file_missing` on the document; it is not an error of the
run, so no later delta fetches it again. A full raw run (`LAYER=raw MODE=full`) downloads it.

## Schedule

A source syncs on one of six fixed choices (no cron strings): `manual`, `minutes` (`every` 5, 10,
15 or 30; for example `{"kind": "minutes", "every": 15}` runs at :00, :15, :30 and :45),
`hourly` (minute), `daily` (`HH:MM`), `weekly` (weekday 0 = Monday, `HH:MM`), `monthly` (day 1-28, `HH:MM`; for
example `{"kind": "monthly", "day": 1, "at": "02:00"}`). Days 29-31 are not offered because not
every month has them. Times are **UTC**. An invalid schedule (`25:00`, `2am`, an unknown kind, a
missing or extra field, `every` other than 5, 10, 15 or 30, minute outside 0-59, day outside
1-28) is `422 schedule_invalid`; the message starts with the field (`schedule.at: …`, `schedule.day: day must be 1-28`) and the console
shows it under that field. A monthly source's slot is that day of each month; before this month's
slot has come, the last slot is last month's. The default for a
new source is `daily` at `02:00` UTC (out of office hours; ingest slows chat on CPU). A scheduled
run is a raw **delta**, except when the source's last completed full run is
`FULL_SYNC_EVERY_DAYS` old (default 7; `0` = never): then that scheduled run is a **full** run
under the safe delete rule. A full run is what sees deletions without tombstones and permissions
narrowed at the source, so they reach the index within a week without anyone starting one;
otherwise a full run is started by a person. A source
that has never synced is not started by the schedule: run the first full sync yourself, before
users rely on the knowledge base. The sync worker checks schedules once a minute; a slot missed
while it was down runs once. A run left `running` longer than the job limit (13 hours) is failed
`run_abandoned` so the source can sync again; for a silver or gold run the 13 hours count from its
last slice, not from its start. While such a run waits in the queue behind other work the limit is
25 hours, because the queue drops a message after 24.

**Every few minutes.** No run starts while the source's previous one is still going; the slots
missed meanwhile become one run. Each run sends requests to the source even when nothing is new,
and on a CPU installation converting and indexing new records slows chat: choose the longest
interval that is fresh enough, and keep `jql`, space keys or folders narrow. An item that fails
keeps the cursor where it is, so nothing is lost; but while the failure lasts (for example a broken
attachment), every run reads the same period from the source again. Look at the errors in the run
history and correct or exclude such an item. A run is one row per
layer in the source's run history (up to 288 raw runs a day at 5 minutes), and these rows are not
cleaned up automatically.

**A refused sign-in stops the schedule.** When a raw run ends with `source_auth_failed` (the
source refused the credentials), the schedule starts no more runs of that source, whatever its
kind: an expired password tried every few minutes would lock the account. The source's row and its
page say so (`schedule_stopped` in the API), and the sync worker logs `source_schedule_stopped`.
To go on, correct the credentials with **Edit**, then use **Sync now**: once a raw run completes,
the schedule continues. A **Sync now** that fails for another reason does not end the stop; a
completed one is needed. Saving the credentials or testing the connection does not end the stop.
Other errors (the source is unreachable, a rate limit) do not stop the schedule.

## Safe delete (full runs)

A full run deletes the items the source no longer lists only when **all** of these hold:

1. the listing finished without an error (`listing_failed` otherwise);
2. the source's count before and after the listing are known, equal, and equal to the items
   seen (`count_mismatch` otherwise; this is never forced: a listing cut in the middle must not
   look like a mass deletion);
3. the share to delete, over what the source holds now, is not above the limit
   (`PRUNE_MAX_RATIO`, default 0.2; a source can set its own). Above it the run is
   `prune_refused`: nothing is deleted, the run row and the log say so, and a `prune_refused`
   alert fires **when the project has an alert rule for it** (03c: alerts are rule driven; create
   one with `POST /api/v1/projects/{id}/alert-rules {"kind": "prune_refused", "channel": "ui"}`
   or e-mail/webhook). A project admin can repeat the full run with `force_prune` (audited) when
   the disappearance is real.

Deletion order: the vector store first (if it fails nothing else is touched, `prune_failed`),
then the document rows, the runs that showed them (`source_deleted`) and their retained text,
then silver and raw files. Every item has its own attachment files. Only a row from before
0.2.4 can still borrow another item's file (`shared_from`); that file moves to the borrower
instead of being removed.

Why: when the service account loses a permission or the mount drops, a naive full scan would
count the whole knowledge base as "deleted at the source" (PayCore measurement, D4).

## Removing a source

A source is removed in two steps: an **emptying run** deletes everything it brought into the
knowledge base, then the source itself is deleted. This is the rollback path after a first full
run, and the way to retire a source. The emptying run never contacts or lists the source system,
so it works for every kind (network folder, Confluence, Jira, SharePoint) and also when the
source is unreachable, its credentials have expired or it no longer exists. It does not depend
on narrowing a filter to zero results (Confluence has no such filter: empty `space_keys` means
every space).

Steps (project admin; each step is audited):

1. **Stop new runs:** to retire the source, **pause** it (`PATCH` with `status=paused`): a paused
   source accepts no sync at all (`409 data_source_paused`). Set the schedule to **Manual**
   instead only when you will empty the source and reopen it: an active manual source has no
   scheduled run, but any developer can still start **Sync now**, which reads everything again
   (the cursors are cleared) and refills the source before you delete it. An active source with
   a schedule is refused (`409 data_source_scheduled`): the next scheduled run would read
   everything again.
2. **Empty:** source page → **Empty source**; the confirmation names how many items go. API:
   `POST /api/v1/projects/{pid}/data-sources/{id}/empty` → `202` with the queued run
   (`empty: true`). Another queued or running run of the source is refused (`409
   sync_running`); wait for it or cancel it.
3. **Check the counts:** the run (Runs tab, marked **Emptied**; `GET …/runs/{run_id}`) ends
   `completed` with `deleted` = `count_before` = the active items before it and
   `count_after` = 0; the source's **Items** is 0 and the knowledge base has none of its
   documents.
4. **Delete:** source page → **Delete**, or `DELETE /api/v1/projects/{pid}/data-sources/{id}` →
   `204`.

The emptying run deletes in the safe delete order: the vector store first (if it fails,
nothing else is touched: the run is `failed` with `prune_failed`, every document stays, and the
same request can be repeated once the store is back), then the document rows, the runs that
showed them and their retained text, then silver and raw files. Its cursors are cleared, so a
sync started afterwards reads the source from the beginning.

What stays: the run rows (the emptying run with its counts included), the audit trail
(`empty_data_source`, `delete_data_source`), and the item ledger, every row marked `deleted`
(the Items tab, filter deleted). Nothing of the documents' content stays. The
`empty_data_source` audit row is written when the run is queued and links it (`after.id` is the
run's id); the number of items deleted is on that run row, not in the audit row.

**Full rollback independent of FFCore logic:** restore the Postgres dump, the Qdrant snapshot
(when `VECTOR_BACKEND=qdrant`; with pgvector the vectors are in the Postgres dump) and the
raw/silver storage, all from the same moment. Take that backup before the first full run with
`worker` and `sync-worker` stopped and no upload in progress, so the three agree; `backup.sh`
needs `backend` running (`deploy/backup.sh`,
`deploy/restore.sh`; [kurulum.md](kurulum.md#backup)). A restore puts back the whole installation
as it was at that moment, every other source and upload included.

## Kapı 0 for attachments (before download)

Decided from the listing (name, size, date, type), recorded per attachment in
`source_attachments`, never silently dropped:

| Reason | When |
|---|---|
| `name_secret` | the name carries a secret (an API token finding of the `secrets` rule; checked first, value not stored) |
| `binary`, `out_of_scope` | executables; archives, spreadsheets, csv/tsv, sql, images, wsdl |
| `too_large` | over 500 MB (5 MB for plain text/log/json/xml/yaml); also checked while streaming |
| `stale` | older than `ATTACHMENT_MIN_DATE` (unset = no date rule) |
| `shared_from` | only rows from before 0.2.4, which borrowed the file of another item with the same name and size; the next full raw run downloads the item's own file |
| `gone` | the source answered 404 for the file |

Every item downloads its own attachments, also when another item has one with the same name and
size: that does not prove the same content, and the two items can have different readers. A source
with many copied attachments therefore takes more disk space and one download per copy.

A downloaded attachment is converted with its page and joins the page's text under
`Ek: <file name>`; a data dump (log, stack trace, JSON) is recorded `data_dump:<kind>` and not
indexed, while the page still is.

## Text filter

A source may carry a named **text filter** (`text_filter`, FOLLOWUP-263), the same filters as
`ingest-raw`: `pii_regex` masks e-mail addresses, phone numbers, national ids, IBANs and card
numbers; `pii_ner` masks those and person names (the name recognition model runs in the backend
API container; the ingest worker calls it) while `INGEST_NAME_MASKING=true`; the default is
`false`, which applies `pii_ner` as `pii_regex` (below). Silver, chunks and the document metadata (title, breadcrumb, attachment names) are
masked; the raw layer keeps what the source returned. The default is none.

- A personnel-data source (a PRSIM Jira project or Confluence space, a `prsim…` folder) is read
  only with `pii_ner`. For a `fs` source whose root is a personnel-data folder, registration
  with another filter is `422 prsim_requires_ner`. For Jira and Confluence the space is known
  only per item, so the source registers and each personnel-data item is refused in the run
  (`prsim_requires_ner` on the item; nothing reaches silver). Choose `pii_ner` when you register
  a source that can see a PRSIM project or space. This rule is on the registered filter and
  holds whatever `INGEST_NAME_MASKING` says (below).
- The filter is fixed once the source has read anything or while a sync is queued or running
  (`409 text_filter_locked`; the source shows it as `text_filter_locked`): changing it would
  leave the earlier documents under the old filter without saying so. Register a new source for
  another filter. Each run checks the filter again: a personnel-data item reaches silver only
  while the source's filter is `pii_ner` (`prsim_requires_ner` otherwise), and a reindex refuses
  a personnel-data document written without a filter.
- Raw and the item ledger keep the source's titles and attachment names; the item list
  (`GET …/items`) shows a personnel-data item with its masked title (or its id) and its
  attachments as `Ek <n>`, numbered as in silver.
- A file name is not masked: for a `fs` source the path under the root
  (`prsim/<file name>`) becomes the document name and shows in search results, chat sources
  and the item list. Name files in a personnel-data folder without person names.
- Choosing or clearing it needs the kind's registrar, like a change of what the source reads.

### Person names off for the installation (`INGEST_NAME_MASKING`)

One installation setting (`.env`, package 325, KARARLAR 2026-12-17) says whether `pii_ner` looks
for person names: `true` or `false`, nothing else (`1`, `yes`, `on`, `TRUE` and the like stop the
start-up too, so the value written is the value compared). `false` is the default (K-106-0071): the code
and `.env.example` say `false`. The compose file has no default: an environment file without the
line, or with an empty value, stops `docker compose up` with `INGEST_NAME_MASKING is not set`, so
an upgraded installation chooses instead of changing without saying so.

> **Warning.** With `false` person names enter the knowledge base unmasked: silver text, chunks,
> vectors, titles and breadcrumbs. An installation whose sources carry patient or customer names
> must set `INGEST_NAME_MASKING=true`.

- `true`: everything above holds as written.
- `false`: wherever `pii_ner` is asked, in every source (PRSIM, Confluence, network folders) and
  in `ingest-raw --text-filter pii_ner`, `pii_regex` is applied: e-mail, phone, national id, IBAN
  and card are masked, person names are not looked for and no name recognition is asked. A
  source with no filter or with `pii_regex` is not touched.
- The source's registered `text_filter` does not change (it stays `pii_ner`, locked as before);
  the source shows the filter applied as `effective_text_filter` (`pii_regex`), and the console's
  source form says that person names are not masked in this installation. The registration
  rule above is unchanged: a personnel-data source still registers only with `pii_ner`.
- A document records what was applied (`metadata.text_filter = "pii_regex@<version>"`) and what
  was asked (`metadata.text_filter_requested = "pii_ner"`). A reindex does not refuse such a
  personnel-data record (`prsim_requires_ner` is for the M3 mode, which asked `pii_regex`), and
  `ingest-raw` does not refuse it as `text_filter_mismatch`.
- No download again. Documents written earlier with `pii_ner` are converted with `pii_regex` at
  their next silver conversion (the source's silver run with **All documents**, a knowledge-base
  rebuild or `make reindex LAYER=silver`); their chunks and vectors are computed again then.
  **New and changed** converts only what changed. Metadata (title, breadcrumb) masked at
  registration stays masked.
- Turned back to `true`: documents already converted keep their names until they are converted
  again. Run the source's silver run with **All documents** (or a knowledge-base rebuild, or
  `make reindex LAYER=silver`) right after the restart: **New and changed** leaves them as they
  are, while the API already shows `effective_text_filter: pii_ner`. That conversion masks names
  again, in the text and in the metadata registered while it was `false`; `ingest-raw` converts
  such records again instead of counting them `unchanged`.
- What stays: the regex mask, the attachment names `Ek <n>` in personnel data, the egress mask
  (`GUARDRAIL_EGRESS_*`, a separate setting) and the stop on customer data in `ingest-raw`
  (`customer_data_suspected`).
- **Same value in three services.** `backend` (`ingest-raw`, the API's
  `effective_text_filter`) and `worker` (registration and silver conversion of data-source items,
  uploads, reindex) apply it; `sync-worker` (raw runs) applies nothing but reads and publishes it,
  so a wrong value there shows. All three must read the same value; FFCore's compose file passes
  one `INGEST_NAME_MASKING` to all three. Each logs it when it starts (`ingest_name_masking=… service=…`; with `false` a
  warning with the code `ingest_name_masking_off`, the value and the service, no content) and
  publishes it in Redis. `/readyz` reports the check `ingest_name_masking`
  (`api=…, ingest-worker=…, sync-worker=…`); different values fail it with
  `ingest_name_masking_mismatch` (503), and every ingest job and data-source run logs the same
  code as an error. A process with `false` while another says `true` would let names in that the
  installation masks: its work stops before it starts. An ingest job waits a minute and is
  tried again, five tries in all, then fails with the code `ingest_name_masking_mismatch`: the
  data-source run, the document or the knowledge base's rebuild shows `failed` with that code,
  so the source is not left locked by a run that waits. `ingest-raw` stops with the same code at
  once. The other way (`true` among `false`) masks more than asked and is only logged. Restart
  the service with the wrong value, then start the failed run, upload or rebuild again.
- The published values stay in Redis (append-only) and are written only when a service starts.
  While the services restart with a new value, the first one up may log
  `ingest_name_masking_mismatch` once against the others' old value (and a `false` job waits
  until they are up); this passes when all three have started. If Redis loses its data, the check
  compares only the services started since then until the others restart.
- Each document records the filter it was written with (`metadata.text_filter`,
  `<name>@<version>`); a reindex from raw applies the same one, with `INGEST_NAME_MASKING`
  applied at that time.

## Permissions (ACL)

The source reports groups for each item; `acl_mappings` maps a group to one platform role or one
project member. The platform has no groups: they are expanded at sync time into
`documents.acl_roles` / `acl_users`, and every raw run maps the stored groups again (a mapping
change reaches all documents at the next run, without asking the source).

- A group without a mapping gives **admin only**; an item none of whose groups is mapped is
  readable by admins only. Open a source on purpose with a `*` row (every item).
- Confluence and Jira groups are a **union** (each group the source lists may read the
  item), so a restriction is reported **instead of** the broad group, never beside it: see
  the Confluence and Jira sections.
- Network folders report their folder chain (`folder:/`, `folder:/a`, `folder:/a/b`); the
  **deepest mapped folder wins**, so `folder:/contracts/board` → `admin` closes that subtree even
  when `folder:/` → `analyst`.
- Source members are matched to platform users by e-mail; an address without a user gives no
  access and is counted (`acl_user_unmatched`).

Mappings are changed by project admins (`PUT …/data-sources/{id}/acl-mappings`).

## Network folder

**Who registers it.** One share (`FS_SOURCES_BASE`) serves the whole installation, so a network-
folder source is registered, and its root or filters changed, **only by a superadmin**
(`403 fs_source_superadmin_only` for project roles). The superadmin knows the share and decides
which folder each project may index; otherwise any project's developer or admin could register
`.` and index every department's files. Project roles then sync it, map its permissions, watch
its runs and read it. Confluence, Jira and SharePoint sources bring the project's own service
account and are registered by the project admin (16-2, 16-3).

**Writing to the share decides content.** Whoever may write into the mounted share decides what
gets indexed: a symlink out of the base is refused, but a hard link to a file elsewhere on the
same file system cannot be told apart from a regular file. Mount only shares whose writers you
would let choose indexed content, and keep the base on its own file system.

Mount the share on the host and point `FS_SOURCES_HOST_DIR` at it; it is mounted read-only at
`/data/sources` (`FS_SOURCES_BASE`) in the backend and the sync worker. A source's `root` is a
path **relative** to that directory; an absolute path, `..` or a symlink out is refused at
registration (`400 path_outside_base`) and again for every file at sync time (the file is
skipped and listed with `path_outside_base`; a symlink inside the base is `symlink_refused`).
So `.env`, the application and the storage tree cannot be indexed. `include_globs` /
`exclude_globs` select files by their relative path (shell patterns, `*` crosses `/`). Left
out, `include_globs` is `["*"]` (every file); an empty list would select nothing and is refused
(`422 config_invalid`); a source stored with one fails its run and its test with `config_invalid`.

A delta lists files whose modification time is newer than the cursor and compares their bytes.
A file that keeps an old modification time (moved, renamed, copied with its original date, e.g.
`cp -p`, `robocopy /COPY:DAT`) is not seen by a delta; scheduled runs are deltas, so run a
**full** sync after such a change (it also finds deleted files). A folder named like a personnel-data source
(`prsim…`) is refused (`prsim_requires_ner`) unless the source's text filter is `pii_ner`
("Text filter" above).

## Confluence

Set up with three things (K-16-0003): the address, a service account credential and an
optional scope.

| Field | Server/Data Center (`deployment: server`) | Cloud (`deployment: cloud`) |
|---|---|---|
| `config.base_url` | `https://wiki.example.org[/context]` | `https://<site>.atlassian.net` |
| `secret` | `{"token": "<personal access token>"}` or `{"username": "...", "password": "..."}` | `{"email": "...", "api_token": "..."}` |
| `config.space_keys` | empty = every space the account sees | same |
| `config.attachments_enabled` | `true` | same |

A credential that does not fit the deployment is refused (`422 secret_invalid`); a base URL
that points at the platform itself is `400 endpoint_is_platform`. Cloud needs outbound HTTP:
refused with `OFFLINE=true` (`source_kind_unavailable`); with the egress overlay the sync
worker goes through the forward proxy (add the site to `EGRESS_ALLOWLIST`). A Server/Data
Center host inside the network goes into `ALLOWED_INTERNAL_HOSTS`. On the PayCore server the M3
preflight then needs the same hosts: `scripts/m3_preflight.py --extra-internal-hosts <the hosts>`.

**Token or password (Server/Data Center).** A source signs in with one method, the one its
`secret` holds; FFCore never tries the other after a refusal. Half a pair, both methods together,
or a field of the other deployment is `422 secret_invalid`.

- **Personal access token:** use it where the server has them (Confluence 7.9, Jira 8.14 and
  newer). A token can be revoked alone, can have its own end date, and is not the account's
  password.
- **User name and password** (16-4, HTTP Basic): for older versions, which have no tokens. The
  password is kept exactly as typed, spaces at its ends included. A user name with a colon, and
  control characters in either field, are refused. The server must allow Basic sign-in on its REST
  API; an installation that only lets people in through single sign-on may not.
- **A password needs https.** Basic sends the password with every request, so `base_url` must be
  `https`, with no exception. An `http` address is `422 secret_invalid` when the source is
  registered and when its address is changed later; a run checks again before it sends anything. A
  server with only `http` needs TLS in front of it first. For a certificate from a corporate CA see
  the next paragraph.
- **The credentials stay with their server.** When `base_url` moves to another origin (scheme, host
  or port), the credentials must be given again in full, whatever the method: left out or sent
  back as `***` is `422 secret_required` and nothing is changed. A change of the path keeps them.
- **Use a dedicated, read-only account** that sees only the spaces or projects the source should
  read: not a person's account, and never an administrator's. Do not use it anywhere else.
- **A wrong password can lock the account.** After a few failed sign-ins Confluence and Jira ask
  for a CAPTCHA, which FFCore cannot answer, and a directory (AD/LDAP) may lock the account. A
  refused request (401, 403) is not repeated, and after a 401 a run that signs in with a password
  sends nothing more with it. This holds when the password changes in the middle of a run too: the
  pages not yet read get `source_auth_failed`, no document is deleted, and the next run with the
  right password reads them. One exception: when the 401 answers the download of an attachment
  that had changed, the page is indexed without that attachment's text until the next good run.
  (A 403 on one page does not stop the others. With a token or on Cloud nothing gets locked, so a
  401 ends only its own request.) A run refused at sign-in also [stops the source's
  schedule](#schedule), but every other source that uses the account, every **Sync now** and every
  connection test is one more failed sign-in. So when the password expires or is about to change,
  **pause every source that uses this account, or set their schedules to manual, first**, change
  the password, save it in each of them, test the connection once, then turn the schedules on
  again. If a sync is running, let it end or cancel it before the change; otherwise it stops
  reading at its next request. If the right password is still refused, sign in once in a browser
  with that account to clear the CAPTCHA, or
  ask the directory's administrator to unlock it.

Sign-in with a password has been tested against a simulated server only; it has not yet been tried
against a real Confluence 6.x.

**Corporate CA (https).** Outbound calls trust the image's system trust store only; the
environment's `SSL_CERT_FILE` is not read. A Data Center host whose certificate a corporate CA
signed fails the TLS check until the CA bundle is given with `OUTBOUND_CA_FILE` (FOLLOWUP-260).
The bundle is added to the system store, not used instead of it. A replaced file is read again
at the next call, without a restart (FOLLOWUP-331). Every service that takes the
shared app environment (`x-app-env` in `deploy/docker-compose.yml`) reads the setting and needs
the mount: mount it read-only into each one listed below, then set
`OUTBOUND_CA_FILE=/etc/ffcore/corp-ca.pem`:

```yaml
# compose.override.yaml (the operator's file, not in the repository)
services:
  backend:          # connection test, the console's counts
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
  sync-worker:      # the sync runs
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
  agent-worker:     # tools that call the same host (the Jira tool, an MCP server)
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
  agent-worker-bg:
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
  worker:
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
  channel-listener: # when it runs (channels, 15)
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
  migrate:          # runs before the backend starts; without the mount the stack does not start
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
  tools:            # docker compose run --rm tools ... (dev and ops commands)
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
```

The setting is shared by every service, so a container without the mount stops at start-up
(`outbound_ca_file_missing`) instead of failing later in a call; a file that is not a PEM bundle
(empty, DER, the wrong file) stops it the same way (`outbound_ca_file_invalid`). The same applies
to Jira. `OUTBOUND_CA_FILE` covers the backend's outbound https calls only: the SMTP
notification (`services/notify.py`) and LiteLLM's calls to model providers do not use it.

**Cloud attachments.** Confluence Cloud attachments are **not downloaded in this release**.
Confluence Cloud answers an attachment download with a redirect to its media host, and no source
follows redirects (`max_redirects=0`), so allowing `api.media.atlassian.com` does not help: each
Confluence Cloud attachment is an item error with the code `egress_too_many_redirects` in the run,
and the page itself is indexed. Confluence Server / Data Center attachments are not affected.
Jira (Server / Data Center and Cloud) asks for attachments with `redirect=false` and gets the
bytes directly, so Jira attachments are downloaded. Any other answer than a 2xx to a
download is `attachment_download_failed` (a 404 is `attachment_gone`), never a file.

- **What is read:** pages (`type=page`) with their storage-format body; Server/Data Center
  lists bodies with the listing (one request per 50 pages), Cloud lists with the v1 CQL search
  and reads each changed page's body from the v2 API. The count is the search's `totalSize`.
- **Delta:** only pages modified since the last run, `lastmodified >= now("-Nm")` with N =
  minutes since the cursor + 10 (no time zone in the query; the 10 minutes cover clock skew).
  A delta never deletes; a page deleted, archived or out of scope leaves in a **full** run under
  the safe delete rule. Adding a read restriction does not change the page's version, so a
  delta does not see it: **a narrowed permission reaches the index with a full run** (the
  weekly scheduled full, `FULL_SYNC_EVERY_DAYS`, or one you start). Space keys are quoted in
  the query (personal spaces `~user` work).
- **Document:** the body is turned into Markdown (headings, lists, tables, code blocks kept;
  `toc`, `children`, `pagetree`, attachment galleries removed; `include`d pages are not expanded
  because they are indexed themselves; an unknown macro keeps its rich body or is dropped and
  counted; `script`/`style` bodies are dropped). User mentions are dropped (the person's name
  is not indexed). The breadcrumb is `space › parent pages › page`; the search hit's
  `source_url` is the page in Confluence.
- **Attachments:** listing metadata first (newest version per title), Kapı 0 before any
  download; the same name and size on two pages is downloaded and indexed once.
- **Permissions:** a page with no read restriction (on itself or any parent page) reports
  `space:<KEY>`; map it to open the space. A restricted page reports only the restriction's
  `group:<name>` and `user:<name>`; restrictions on several levels report who is named on every
  level, and none in common means admins only.

## Jira

| Field | Value |
|---|---|
| `config.base_url`, `secret` | as Confluence (a token, or a user name and password over https) |
| `config.jql` | empty = every issue the account sees; otherwise a filter such as `project = OPS`. Leave `ORDER BY` out (`422 config_invalid` `jql_order_by`): the sync orders by `updated` |
| `config.attachments_enabled` | `true` |

- **Document:** one per issue, `# KEY: summary`, a metadata block (project, type, status,
  priority, resolution, labels, created, updated), `## Description`, `## Resolution` and one
  `## Comment <n> (<date>)` per comment, so chunks break at comment boundaries. Jira wiki code
  blocks and headings become Markdown. **Person name fields and mentions are not indexed**
  (assignee, reporter, comment authors, `[~user]` mentions; in Confluence `ri:user` mentions):
  the issue's knowledge is the problem and its solution, not who said it. Names written as
  plain text in a description or comment are not recognised here; that is 08's name masking
  (NER), when the knowledge base uses it. `source_url` is `<base_url>/browse/<KEY>`.
- **Restricted comments stay out:** a comment visible only to a role or a group
  (`visibility`) and a service desk internal note (`jsdPublic: false`) are not in the document
  (the issue's permission is wider than theirs); they stay in the raw layer as the API answered.
  Comment numbers count the comments in the document.
- **Count:** Server/Data Center asks the search for `total`; Jira Cloud has only an approximate
  count, so the driver counts by a key-only listing (two light scans per full run) to keep the
  safe delete rule exact.
- **Delta:** `updated >= "-Nm"` (as Confluence). Deleted issues leave in a full run; a
  security level added to an issue updates it, so the next delta carries the new permission.
- **Permissions:** `project:<KEY>`; an issue with a security level reports only
  `security:<KEY>/<level>` (map it to the role that may see that level; named per project
  because level names repeat across security schemes).

Requests are paced (0.5 s between reads, 0.1 s between downloads, two at a time per source);
`429` and `503` wait for `Retry-After` (at most 30 s) or back off exponentially, four tries,
then a coded error (`rate_limited`, `source_unavailable`); a `Retry-After` that is not a
finite number of seconds falls back to the exponential wait. A link the source returns that
points to another host is not followed (`foreign_url`); a next link or page token seen before
is `pagination_loop`. Wrong credentials are `source_auth_failed` on the connection test and in
the run; a refused request is not repeated, and after a 401 a run that signs in with a
user name and password asks the source nothing more.

The Jira sample `data/samples/openapi/jira.yaml` (search, get, create, comment) can be published
as agent tools through the OpenAPI → MCP road (05b); publish create and comment with approval.

## SharePoint Online and OneDrive

Document libraries of SharePoint Online sites (OneDrive for Business libraries are sites too),
through Microsoft Graph v1.0. `llmaas` only: the kind is refused with `OFFLINE=true`
(`422 source_kind_unavailable`); SharePoint Server on premises is not supported.

| Field | Value |
|---|---|
| `deployment` | `cloud` (the only one) |
| `secret` | `{tenant_id, client_id, client_secret}` of an Entra ID application registration |
| `config.site_ids` | Graph site ids, at least one (`GET /sites/{host}:/sites/{path}` gives one, `host,guid,guid`); a path, query, `..` or space is refused (`422 config_invalid`) |
| `config.drive_names` | library names to read; empty = every library of the sites |
| `config.folder_paths` | folders inside a library (`/Policies`); empty = the whole library; letter case does not matter (as in SharePoint) |
| `config.include_globs`, `exclude_globs` | shell patterns on the path inside the library (`*` crosses `/`), as the network folder; letter case does not matter |
| `config.graph_url`, `authority_url` | `https://graph.microsoft.com/v1.0`, `https://login.microsoftonline.com`; change only for a national cloud |

- **Application permission:** grant the application `Sites.Selected` and give it read access to
  the chosen sites (least privilege), or `Files.Read.All` for every site. The token comes from
  the client credentials flow, is renewed once when Graph answers 401, and is never logged.
  It is sent only to the Graph address: a link Graph gives to another host is not followed
  (`foreign_url`), and the SharePoint host gets only the token-free downloads.
- **Network:** add `graph.microsoft.com`, `login.microsoftonline.com` and the tenant's
  SharePoint host (`<tenant>.sharepoint.com`: file downloads come from there) to
  `EGRESS_ALLOWLIST`.
- **Document:** each file is one document (converted like an upload; no attachments).
  The breadcrumb is site › library › folders › file, `source_url` the file's web address.
  Files are downloaded from Graph's pre-authenticated download address on the SharePoint host,
  **without** the Graph token.
- **Delta:** Graph's own change list (`root/delta`): a full run lists every file and keeps a
  delta link per library; a delta run asks only for the changes since that link. A file deleted
  at the source, or moved out of the configured folders or patterns, leaves the index in the
  same delta run, under the same safe delete rule as a full run (over the ratio:
  `prune_refused` and an alert). The link moves only when the run had no error. A delta run
  whose deletions are refused keeps its link and records a `prune_refused` error, so the next
  delta reports the same deletions again: they leave once the ratio is back under the limit
  or the project admin runs a full sync with `force_prune`.
- **Path:** a file's place in the library comes from Graph's `parentReference.path`. Graph's
  delta may leave it out for SharePoint and OneDrive for Business; the parent folder is then
  read by its id (once per folder per run). A file whose path still cannot be told is
  **not** deleted and not indexed: it is reported as `item_path_missing` on the item and in
  the run's errors, and the link stays, so the next delta asks again. The connection test
  names how many files came without a path.
- **Count:** Graph has no file total for a library, so the driver counts by a metadata-only
  listing, before and after a full run (as Jira Cloud).
- **Permissions:** the file's effective permissions (inherited included): Entra ID groups →
  `group:<name>`, SharePoint groups → `sitegroup:<name>`, people → their e-mail (matched to
  platform users). **Sharing links** with scope `organization` or `anonymous` are reported as
  `link_scope:organization` / `link_scope:anonymous` and open nothing by themselves: map them
  only if everyone in the project may read what such a link shares. A file with no permission
  is for project admins only.

## Console: Data sources

**Build → Data sources** (developers and above) lists the project's sources: kind (and Server /
Data Center or Cloud), state (syncing, paused, last sync failed, active), schedule in UTC, last
sync, items and last error. A running sync refreshes every few seconds.

- **Add a source** (project admin; a network folder only for the superadmin, the option is
  shown disabled with the reason otherwise): one page with the knowledge base, kind, what to read
  (one folder, pattern, space key or site id per line), credentials, schedule, sync mode and
  the deletion limit (empty keeps the installation default) and **Documents at once**
  (1 to 8, default 3; editable also after the source has read). Saving does not start a run.
  Credentials are never shown again; when editing, they are sent only if typed anew.
- **Source page:** test the connection (the item count, or a coded error such as
  `item_path_missing` with the number of files), pause or resume, edit, **Empty source** and
  delete (admin; delete is refused while documents still come from the source; see
  [Removing a source](#removing-a-source)).
- **Sync now** (developers and above): new and changed, or full. On a full run a project admin can
  tick **Delete past the limit**; a confirmation names the limit and the last refused run's own
  entry (`N deletions over the limit: ratio r > limit; count c`), and the run is audited.
- **Progress (10-6):** while a run works, how many items are done, out of how many and in percent,
  and its errors so far; a few seconds old, read again by itself. The total is what this run will
  do: a convert run with **new and changed** counts only the items that wait. A read of **new and
  changed** has no total, because the source does not say how many changed.
- **Documents of this source (10-6):** how many are indexed, waiting or in progress, failed, timed
  out, skipped by a check, or not loaded (skipped or not readable at the source, or deleted by
  hand). Failed documents stay here also when the run ended as completed. A document that
  changed at the source, or waits in a full convert run, keeps its old state until its turn comes:
  its old version is still searched. The same numbers:
  `GET …/data-sources/{id}/document-status` (developers and above, as the item list).
- **Runs:** per layer (read, convert, index) the processed, added, updated, unchanged, deleted and skipped
  counts, the deletion decision (refused, counts differ and failed stand out), and every error
  with its code; a queued or running run can be cancelled.
- **Items:** active, with errors, skipped by Kapı 0 or deleted, a page at a time; each links to
  the item in its source and to its document row in the knowledge base. An item no mapping
  reaches is marked **Admins only**.
- **Permissions:** the groups the source reported on live items with their item count and
  whether a mapping names them (`GET …/acl-groups`, project admin), a warning with the number of
  unmapped groups, a note on SharePoint sharing links (`link_scope:`), and a red warning while a
  `*` row exists. Mapping rows name one role or one member; a network folder's `folder:/path`
  may be typed before that folder has synced. Saving replaces the whole list.

In the knowledge base, the document table names each synced document's source (a link to the
source page) and its delete button is disabled with the reason. In the console test panel and
the chat, a cited source synced from Confluence, Jira or SharePoint links to the item in its
source. On the Items tab and in the chat the same rule applies: only an absolute `http:`/`https:`
address the source gave becomes a link (opened in a new tab, `noopener noreferrer`); any other
address (`javascript:`, `data:`, a scheme-relative `//host`) is shown without a link.

| Screen | Light | Dark |
|---|---|---|
| List | ![](images/16-3-2-list-light-desktop.png) | ![](images/16-3-2-list-dark-desktop.png) |
| Add a source | ![](images/16-3-2-form-light.png) | ![](images/16-3-2-form-dark.png) |
| Source, runs | ![](images/16-3-2-detail-light-desktop.png) | ![](images/16-3-2-detail-dark-desktop.png) |
| Source, running | ![](images/10-6-progress-light-1280.png) | ![](images/10-6-progress-dark-1280.png) |
| Permissions | ![](images/16-3-2-permissions-light-desktop.png) | ![](images/16-3-2-permissions-dark-desktop.png) |
| Phone: list, source, permissions | ![](images/16-3-2-list-light-mobile.png) ![](images/16-3-2-detail-light-mobile.png) ![](images/16-3-2-permissions-light-mobile.png) | ![](images/16-3-2-list-dark-mobile.png) ![](images/16-3-2-detail-dark-mobile.png) ![](images/16-3-2-permissions-dark-mobile.png) |

## API

`/api/v1/projects/{project_id}/data-sources` (OpenAPI `backend/openapi/16.yaml`). Developers and
above list, test and sync; a network-folder source is registered (and its root/filters
changed) by a superadmin, the other kinds by the project admin; deleting a source, mapping
permissions and `force_prune` are the project admin's. A knowledge base fed by an active source
cannot be deleted (`409 knowledge_base_has_sources`: pause or delete the source first); a
document a source brought cannot be deleted by hand (`409 document_from_source`: delete
it at the source or narrow the source's filter, and the next run removes it; the
knowledge base document API shows `source`, `source_url` and `data_source_id`); a run
of a source whose knowledge base is gone fails `kb_deleted` and writes nothing.

| Method and path | Purpose |
|---|---|
| `GET`, `POST /data-sources` | list, register (`kind`, `config`, `secret`, `schedule`, `sync_mode`, `prune_max_ratio`, `text_filter`, `parallel_documents`) |
| `GET`, `PATCH`, `DELETE /data-sources/{id}` | read, change (kind, deployment and knowledge base are fixed), delete |
| `POST /{id}/test` | reach the source, return its item count or an error code |
| `POST /{id}/sync` | `{layer, mode, force_prune}` → 202 with the queued run |
| `POST /{id}/empty` | project admin: queue an emptying run (no request to the source) → 202 with the run (`empty: true`) |
| `GET /{id}/runs`, `GET /{id}/runs/{run_id}`, `POST …/cancel` | history, one run, cancel |
| `GET /{id}/items?state=&errors=&skipped=` | items, their document, Kapı 0 and last error |
| `GET /{id}/document-status` | how many active items have their document indexed, skipped, failed, timed out, in progress or not loaded |
| `GET`, `PUT /{id}/acl-mappings` | permission mappings (PUT replaces the list) |
| `GET /{id}/acl-groups` | groups the source reported on live items, item count, mapped (project admin) |

Credentials are stored encrypted and returned as `***`; a field sent back as `***` keeps its
stored value; they never reach logs or audit rows. A source still feeding documents cannot be
deleted (`409 data_source_has_items`): empty it first ([Removing a source](#removing-a-source)).

Error codes: `path_outside_base` (400), `fs_source_superadmin_only` (403),
`source_kind_unavailable`, `deployment_invalid`,
`config_invalid`, `secret_required`, `secret_unexpected`, `secret_invalid`, `schedule_invalid`,
`fs_root_missing`, `prsim_requires_ner`, `force_prune_requires_full`, `acl_mapping_target`,
`acl_mapping_duplicate`, `acl_mapping_user_not_member` (422), `data_source_key_taken`,
`text_filter_locked`, `data_source_paused`, `data_source_scheduled`, `data_source_has_items`,
`sync_running`, `sync_run_finished`,
`knowledge_base_has_sources` (409), `queue_unavailable` (503). Run errors (in the run row):
`prune_refused` (with the count, ratio, limit and source count; a delta adds `cursor kept`),
`kb_deleted`, `driver_failed` (the source could not be opened with what is stored, for example
after a change of `FERNET_KEY`; the connection test answers it too), `count_failed`,
`listing_failed`, `prune_failed`, `raw_failed`, `empty_failed`, `run_abandoned`,
`run_timeout`, `enqueue_failed` (the queue refused the next slice), `vector_store_error`,
`vector_store_unavailable`, `embedding_failed` (five documents in a row, 04-8); `item_timeout`,
`ingest_failed` and `run_stopped` (327) per item.
Confluence/Jira (16-2): `source_auth_failed`, `source_not_found`, `source_query_refused`,
`source_unavailable`, `source_bad_response`, `rate_limited`, `foreign_url`, `attachment_gone`,
`attachment_download_failed`, `pagination_loop`, `endpoint_is_platform` (400 at registration).
SharePoint (16-3): the same codes; `item_not_listed`, `too_large`, `item_path_missing`,
`item_malformed` (Graph answered an item or permission entry the driver cannot read) per
file; `cursor_malformed` (the kept delta links are not readable: the next full run
writes new ones), `pagination_loop`, `foreign_url` for the run.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `FS_SOURCES_HOST_DIR` | `./data/sources` | host directory mounted read-only at `/data/sources` |
| `FS_SOURCES_BASE` | `/data/sources` | the only directory network-folder sources read |
| `PRUNE_MAX_RATIO` | `0.2` | largest share one full run may delete without `force_prune` |
| `ATTACHMENT_MIN_DATE` | empty | Kapı 0 date rule for attachments (`YYYY-MM-DD`) |
| `FULL_SYNC_EVERY_DAYS` | `7` | a scheduled run is full when the last full is this old; `0` = never |
| `ARQ_QUEUE_SYNC` | `sync` | the sync worker's queue (test runs use another) |
| `OUTBOUND_CA_FILE` | empty | corporate CA bundle (PEM) outbound https trusts on top of the system store; a missing file stops the start |
| `SYNC_WORKER_MEM_LIMIT` | `2g` | sync-worker container memory (a file is read whole, up to 500 MB) |

## Services

`sync-worker` (`arq ffcore.sources.worker.SyncWorkerSettings`, backend image) runs raw runs and
the minute tick; it loads no model and converts nothing. With the egress overlay it gets
`EGRESS_PROXY_URL` like the other application services (Cloud sources). Silver and gold run on the ingest
`worker` (`source_layer_job`). Neither publishes a port.
