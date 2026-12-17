"""Operator commands, run explicitly (never at startup):

    docker compose run --rm -T backend python -m ffcore.cli create-superadmin \
        --email admin@example.org --full-name "Admin" --password-stdin < password.txt
    docker compose run --rm tools make seed-models PROJECT=hastane   (01, first install)
    docker compose run --rm tools make render-litellm                 (01, reconcile LiteLLM)
    docker compose run --rm tools make seed-sql-demo                  (05a, mcp-sql demo DB)
    docker compose run --rm tools make seed-sql-context PROJECT=hastane (05a, get_schema data;
        the project's mcp-sql tool is registered first)

The password is read from stdin, never from the command line (shell history, process list).
"""

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy import func, select

from ffcore.core import db, prompts, tracing
from ffcore.core.audit import AuditEntry, write_event
from ffcore.core.config import get_settings
from ffcore.core.logging import configure_logging
from ffcore.core.passwords import MIN_LENGTH, hash_password
from ffcore.models.identity import Project, User
from ffcore.models.tools import Tool
from ffcore.runtime.runner import setup_checkpointer
from ffcore.services import (
    catalog_loader,
    litellm_reconcile,
    mcp_sql_context,
    mcp_sql_demo,
    seed_models,
)


class CliError(Exception):
    pass


async def create_superadmin(email: str, full_name: str, password: str, access: str) -> str:
    if len(password) < MIN_LENGTH:
        raise CliError(f"password must be at least {MIN_LENGTH} characters")
    async with db.session_scope() as session:
        taken = await session.scalar(
            select(User.id).where(
                func.lower(User.email) == email.lower(), User.deleted_at.is_(None)
            )
        )
        if taken is not None:
            raise CliError("a user with this email already exists")
        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            is_superadmin=True,
            superadmin_access=access,
        )
        session.add(user)
        await session.flush()
        await write_event(
            session,
            AuditEntry(
                action="user.create_superadmin",
                resource_type="user",
                outcome="success",
                actor_type="system",
                actor_id="cli",
                resource_id=str(user.id),
                after={"id": str(user.id), "is_superadmin": True, "superadmin_access": access},
            ),
        )
        await session.commit()
        return str(user.id)


async def enqueue_reindex(
    project_key: str,
    kb_key: str,
    layer: str,
    full: bool,
    accept_personnel_data: bool = False,
    preset: str | None = None,
) -> str:
    """04a: `make reindex`. Enqueues the worker job; the API process embeds (C10)."""
    from sqlalchemy import select

    from ffcore.core import db
    from ffcore.core.config import get_settings
    from ffcore.knowledge.jobs import get_queue
    from ffcore.models.identity import Project
    from ffcore.models.knowledge import KnowledgeBase

    async with db.session_scope() as session:
        kb_id = await session.scalar(
            select(KnowledgeBase.id)
            .join(Project, Project.id == KnowledgeBase.project_id)
            .where(
                Project.key == project_key,
                KnowledgeBase.key == kb_key,
                KnowledgeBase.deleted_at.is_(None),
            )
        )
    if kb_id is None:
        raise CliError(f"knowledge base {project_key}/{kb_key} not found")
    from ffcore.knowledge import ingest, reindex_status

    if accept_personnel_data and layer != "silver":
        # FOLLOWUP-172 N2: the flag concerns the silver reconversion only; with gold it would be
        # silently without effect.
        raise ingest.ReindexRefused(
            "flag_not_applicable", "--accept-personnel-data applies to --layer silver only"
        )
    async with db.session_scope() as session:
        # FOLLOWUP-323: the API's rule, one rebuild at a time per knowledge base (exit 2,
        # `reindex_running`); the row lock stays until the record of this one is committed.
        await reindex_status.claim(session, kb_id)
        if layer == "silver":
            # r2 NOTE-5: the job checks too (the API road); here the operator gets the code and
            # exit 2 before anything is queued.
            personnel = await ingest.check_reindex_silver(
                kb_id, full=full, accept_personnel_data=accept_personnel_data, preset=preset
            )
            if accept_personnel_data:
                await _audit_m3_reindex(kb_id, full, personnel)
        documents = await ingest.reindex_document_count(kb_id, layer, full, preset)
        args = [str(kb_id), layer, full, accept_personnel_data]
        if preset is not None:
            args.append(preset)
        job_id = await get_queue(get_settings()).enqueue("reindex_job", *args)
        # 10-5: the console shows this rebuild too.
        await reindex_status.queued(session, kb_id, job_id, layer, full, preset, documents)
        await session.commit()
    return job_id


async def _audit_m3_reindex(kb_id, full: bool, personnel: int) -> None:
    """FOLLOWUP-172 N2: the M3 mode of reindex is an audit event of the system actor; the
    numbers only, never a file name or content."""
    from ffcore.core import db
    from ffcore.models.knowledge import KnowledgeBase

    async with db.session_scope() as session:
        kb = await session.get(KnowledgeBase, kb_id)
        await write_event(
            session,
            AuditEntry(
                action="reindex_personnel_data_accepted",
                resource_type="knowledge_base",
                outcome="success",
                actor_type="system",
                actor_id="cli",
                project_id=str(kb.project_id),
                resource_id=str(kb_id),
                after={"layer": "silver", "full": full, "personnel_records": personnel},
            ),
        )
        await session.commit()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m ffcore.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-superadmin", help="create the first superadmin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--full-name", required=True)
    admin.add_argument("--access", choices=("edit", "read"), default="edit")
    admin.add_argument(
        "--password-stdin", action="store_true", required=True, help="read the password from stdin"
    )
    catalog = commands.add_parser("load-model-catalog", help="load the static model catalog")
    catalog.add_argument("--path", required=True, type=Path)
    seed = commands.add_parser(
        "seed-models", help="first-install providers and models from deploy/seed (01)"
    )
    seed.add_argument("--project", required=True, help="existing project key")
    seed.add_argument("--path", type=Path, help="seed file (default: models.<profile>.yaml)")
    render = commands.add_parser(
        "render-litellm", help="reconcile LiteLLM's models with the tables (01)"
    )
    render.add_argument(
        "--check", action="store_true", help="only report the difference; exit 1 if any"
    )
    reindex = commands.add_parser("reindex", help="re-run silver or gold for a knowledge base")
    reindex.add_argument("--project", required=True, help="project key")
    reindex.add_argument("--kb", required=True, help="knowledge base key")
    reindex.add_argument("--layer", choices=("silver", "gold"), required=True)
    reindex.add_argument("--full", action="store_true", help="every document, not only changed")
    reindex.add_argument(
        "--accept-personnel-data",
        action="store_true",
        help="the M3 measurement mode: reconvert personnel-data records written with pii_regex "
        "(names not masked); without it such a record refuses the reindex (prsim_requires_ner)",
    )
    reindex.add_argument(
        "--preset",
        help="targeted reconversion (silver only): encoding, timeout, mhtml or "
        "engine:<convert_engine>; only the documents that problem hit (`make reconvert`)",
    )
    migrate_vectors = commands.add_parser(
        "migrate-vectors",
        help="copy vectors between pgvector and qdrant without re-embedding (04b); exit 1 when "
        "a knowledge base's counts differ",
    )
    migrate_vectors.add_argument("--project", required=True, help="project key")
    migrate_vectors.add_argument("--kb", help="knowledge base key (default: every live one)")
    migrate_vectors.add_argument(
        "--from", dest="source", choices=("pgvector", "qdrant"), required=True
    )
    migrate_vectors.add_argument(
        "--to", dest="target", choices=("pgvector", "qdrant"), required=True
    )
    migrate_vectors.add_argument("--dry-run", action="store_true", help="count only, write nothing")
    migrate_vectors.add_argument(
        "--drop-target",
        action="store_true",
        help="drop the qdrant target collection first (it has points of its own)",
    )
    seed_prompts = commands.add_parser(
        "seed-prompts", help="first-install prompts from backend/prompts into Langfuse (02)"
    )
    seed_prompts.add_argument("--path", required=True, type=Path)
    sql_demo = commands.add_parser(
        "seed-sql-demo", help="create or refresh mcp-sql's demo database and login user (05a)"
    )
    sql_demo.add_argument("--path", required=True, type=Path, help="data/samples/schema")
    sql_context = commands.add_parser(
        "seed-sql-context", help="load table descriptions and SQL examples into a project (05a)"
    )
    sql_context.add_argument("--project", required=True, help="existing project key")
    sql_context.add_argument(
        "--tool", default="mcp-sql", help="key of the project's registered mcp-sql tool"
    )
    sql_context.add_argument("--path", required=True, type=Path, help="data/samples/schema")
    seed_eval = commands.add_parser(
        "seed-eval", help="a sample exam set into a project's Langfuse dataset and suite (09)"
    )
    seed_eval.add_argument("--project", required=True, help="existing project key")
    seed_eval.add_argument("--suite", required=True, type=Path, help="suite file (JSON)")
    seed_eval.add_argument("--items", required=True, type=Path, help="items file (JSON list)")
    seed_eval.add_argument(
        "--without", action="append", default=[], help="leave a scorer out (explicit)"
    )
    sync = commands.add_parser(
        "identity-sync",
        help="run the directory deactivation pass now (17; the daily cron runs it at 04:15)",
    )
    sync.add_argument(
        "--force",
        action="store_true",
        help="deactivate even when more than IDENTITY_SYNC_MAX_DEACTIVATE_RATIO of the accounts "
        "are missing (an operator's decision after checking the directory, docs/kimlik.md)",
    )
    commands.add_parser(
        "setup-checkpointer",
        help="create the LangGraph checkpoint tables in the checkpoints schema (06a, idempotent)",
    )
    raw = commands.add_parser(
        "ingest-raw",
        help="ingest a raw-staging tree (file + <file>.meta.json) into a knowledge base (19)",
        description="PII masking is always applied to silver and gold (pii_ner: regex "
        "identifiers and NER person names, the default; pii_regex: identifiers only, for sources "
        "without person data); raw is never written. PRSIM is ingested with name masking; "
        "--accept-personnel-data is the M3 measurement mode (regex only, as measured, KARARLAR).",
    )
    raw.add_argument("--project", required=True, help="project key")
    raw.add_argument("--kb", required=True, help="knowledge base key")
    raw.add_argument("--raw-dir", required=True, type=Path, help="staging tree, mounted read-only")
    raw.add_argument(
        "--acl", required=True, action="append", help="role that may read (repeatable)"
    )
    raw.add_argument(
        "--sources", required=True, nargs="+", help="sources to ingest, e.g. confluence:OCR"
    )
    raw.add_argument(
        "--limit",
        type=int,
        default=None,
        help="first N accepted files only (stage 0: pipeline evidence, not an acceptance corpus)",
    )
    raw.add_argument(
        "--text-filter",
        choices=("pii_ner", "pii_regex"),
        default=None,
        help="pii_ner (default): identifiers and person names; pii_regex: identifiers only, for "
        "sources without person data (no NER needed; PRSIM still needs pii_ner); both mask",
    )
    raw.add_argument(
        "--accept-personnel-data",
        action="store_true",
        default=False,
        help="M3 measurement only: accept PRSIM (staff data); stops on customer data",
    )
    raw.add_argument(
        "--manifest-out",
        type=Path,
        default=None,
        help="write the corpus manifest JSON here (outside --raw-dir)",
    )
    return parser


async def _seed_eval(args):
    from ffcore.evaluation import seed as eval_seed
    from ffcore.evaluation.langfuse_api import LangfuseApi, LangfuseApiError

    settings = get_settings()
    try:
        api = LangfuseApi(settings)
        async with db.session_scope() as session:
            return await eval_seed.seed(
                session,
                settings,
                api,
                project_key=args.project,
                suite_path=args.suite,
                items_path=args.items,
                without=set(args.without),
            )
    except LangfuseApiError as exc:
        raise CliError(f"Langfuse: {exc.code}") from None


def _raw_text_filter(args) -> str:
    """Masking cannot be named away (plan/19): both choices mask. New ingests mask names too
    (`pii_ner`, the default); `--text-filter pii_regex` masks identifiers only, for sources
    without person data (FOLLOWUP-174; PRSIM is still refused without NER); the M3 measurement
    flag keeps `pii_regex` as measured (08 tam 1b) and contradicts an explicit `pii_ner`."""
    from ffcore.knowledge import raw_ingest

    if args.accept_personnel_data:
        if args.text_filter not in (None, raw_ingest.M3_TEXT_FILTER):
            raise raw_ingest.raw_staging.StagingError(
                "text_filter_conflict",
                "--accept-personnel-data is the M3 mode (pii_regex); it cannot run with "
                f"--text-filter {args.text_filter}",
            )
        return raw_ingest.M3_TEXT_FILTER
    return args.text_filter or raw_ingest.TEXT_FILTER


def _early_refusal(args) -> str | None:
    """Refusals that need no database, settings or log: exit 2 before anything runs (04b)."""
    if args.command == "reindex" and args.preset is not None:
        from ffcore.knowledge import ingest

        if args.layer != "silver":
            return "preset_requires_silver: a preset reconverts from raw; use --layer silver"
        try:
            ingest.parse_preset(args.preset)
        except ingest.ReindexRefused as exc:
            return str(exc)
    if args.command == "migrate-vectors":
        if args.source == args.target:
            return f"migrate_same_driver: source and target are both {args.source}"
        if args.drop_target and args.target == "pgvector":
            return "drop_target_not_applicable: --drop-target applies to --to qdrant only"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "ingest-raw":
        # Before logging, database or models: a refused source list costs nothing (plan/19 S1).
        from ffcore.knowledge import raw_staging

        try:
            text_filter = _raw_text_filter(args)
            raw_staging.check_sources(
                args.sources,
                accept_personnel_data=args.accept_personnel_data,
                text_filter=text_filter,
            )
        except raw_staging.StagingError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if text_filter == "pii_ner" and any(map(raw_staging.is_prsim, args.sources)):
            # PRSIM: still before logging and the database (exit 2, as before 08 tam 1b); other
            # sources are checked by ingest_tree before the first file.
            from ffcore.knowledge import raw_ingest

            try:
                asyncio.run(raw_ingest.check_ner(args.sources))
            except raw_ingest.RawIngestError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
    early = _early_refusal(args)
    if early is not None:
        print(f"error: {early}", file=sys.stderr)
        return 2
    configure_logging(get_settings())

    try:
        if args.command == "create-superadmin":
            password = sys.stdin.readline().rstrip("\r\n")
            user_id = asyncio.run(
                create_superadmin(args.email, args.full_name, password, args.access)
            )
            print(f"superadmin created: {user_id}")
        elif args.command == "load-model-catalog":
            result = asyncio.run(catalog_loader.load(args.path))
            print(f"model catalog: {result.upserted} entries, {result.removed} removed")
        elif args.command == "seed-models":
            report = asyncio.run(_seed(args.project, args.path))
            print(f"providers created: {report.providers_created or '-'}")
            print(f"providers already present: {report.providers_existing or '-'}")
            print(f"models created: {report.models_created or '-'}")
            print(f"models already present: {report.models_existing or '-'}")
            for line in report.skipped:
                print(f"skipped: {line}")
            print("next: make render-litellm (the backend also reconciles on start)")
        elif args.command == "render-litellm":
            result = asyncio.run(_render(args.check))
            for verb in ("created", "updated", "deleted"):
                print(f"{verb}: {getattr(result, verb) or '-'}")
            for problem in result.problems:
                print(f"not written: {problem['model']} ({problem['code']}: {problem['detail']})")
            if result.problems or (args.check and result.changed):
                return 1
        elif args.command == "reindex":
            from ffcore.knowledge import ingest

            try:
                job = asyncio.run(
                    enqueue_reindex(
                        args.project,
                        args.kb,
                        args.layer,
                        args.full,
                        args.accept_personnel_data,
                        args.preset,
                    )
                )
            except ingest.ReindexRefused as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
            print(f"reindex queued: job {job} (worker log shows reused=N embedded=M)")
        elif args.command == "migrate-vectors":
            from ffcore.knowledge import migrate

            try:
                result = asyncio.run(
                    migrate.run(
                        project_key=args.project,
                        kb_key=args.kb,
                        source=args.source,
                        target=args.target,
                        dry_run=args.dry_run,
                        drop_target=args.drop_target,
                        settings=get_settings(),
                    )
                )
            except migrate.MigrateError as exc:
                raise CliError(str(exc)) from None
            for line in result.lines():
                print(line)
            if not result.ok:
                return 1
        elif args.command == "seed-prompts":
            client = tracing.init_tracing(get_settings())
            try:
                report = prompts.seed_prompts(client, args.path)
            finally:
                tracing.shutdown_tracing()
            print(f"prompts created: {report.created or '-'}")
            print(f"prompts already present: {report.existing or '-'}")
        elif args.command == "seed-sql-demo":
            database, user = _seed_sql_demo(get_settings(), args.path)
            print(f"demo database ready: {database} (read-only login user {user})")
            print("SQL_DEMO_DATABASE_URL uses this user and AGENT_DEMO_DB_PASSWORD (.env)")
        elif args.command == "seed-sql-context":
            descriptions, examples = asyncio.run(
                _seed_sql_context(args.project, args.tool, args.path)
            )
            print(f"table descriptions loaded: {descriptions}; SQL examples loaded: {examples}")
        elif args.command == "ingest-raw":
            from ffcore.knowledge import raw_ingest

            try:
                report = asyncio.run(
                    raw_ingest.ingest_tree(
                        project_key=args.project,
                        kb_key=args.kb,
                        raw_dir=args.raw_dir,
                        acl_roles=args.acl,
                        sources=args.sources,
                        limit=args.limit,
                        settings=get_settings(),
                        accept_personnel_data=args.accept_personnel_data,
                        text_filter=text_filter,
                    )
                )
            except (raw_ingest.RawIngestError, raw_ingest.raw_staging.StagingError) as exc:
                raise CliError(str(exc)) from None
            for line in report.lines():
                print(line)
            manifest = report.manifest()
            print(
                f"manifest: documents {manifest['documents']}, chunks {manifest['chunks']}, "
                f"raw_manifest_sha256 {manifest['raw_manifest_sha256']}"
            )
            if args.manifest_out is not None:
                try:
                    raw_ingest.write_manifest(report, args.manifest_out, raw_dir=args.raw_dir)
                except raw_ingest.RawIngestError as exc:
                    raise CliError(str(exc)) from None
                print(f"manifest written to {args.manifest_out}")
            if manifest["failed"] or manifest["timeout"]:
                return 1
        elif args.command == "seed-eval":
            from ffcore.evaluation import seed as eval_seed

            try:
                report = asyncio.run(_seed_eval(args))
            except eval_seed.SeedError as exc:
                raise CliError(str(exc)) from None
            print(f"dataset: {report.dataset}")
            print(f"items upserted: {report.items_upserted}; archived: {report.items_archived}")
            print(f"suite: {'created' if report.suite_created else 'already present'}")
            for note in report.notes:
                print(f"note: {note}")
        elif args.command == "identity-sync":
            from ffcore.core.identity import identity_sync

            outcome = asyncio.run(identity_sync({}, force=args.force))
            print(f"identity_sync: {outcome} (details in the audit row identity.sync)")
            if outcome != "ok":
                return 1
        elif args.command == "setup-checkpointer":
            settings = get_settings()
            if settings.database_url is None:
                raise CliError("DATABASE_URL is not set")
            asyncio.run(setup_checkpointer(settings.database_url.get_secret_value()))
            print("checkpointer tables ready in schema checkpoints")
    except (
        CliError,
        catalog_loader.CatalogFileError,
        seed_models.SeedError,
        tracing.TracingConfigError,
        prompts.PromptUnavailable,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


async def _seed(project: str, path: Path | None) -> seed_models.SeedReport:
    settings = get_settings()
    async with db.session_scope() as session:
        report = await seed_models.seed(session, project, settings, path)
        await session.commit()
    return report


DEMO_DATABASE = "agent_demo"
DEMO_LOGIN_USER = "mcp_sql"


def _seed_sql_demo(settings, path: Path) -> tuple[str, str]:
    """13a's demo database in the existing Postgres, with a read-only login user (05a S5)."""
    if settings.agent_demo_db_password is None:
        raise CliError("AGENT_DEMO_DB_PASSWORD is not set (.env)")
    if settings.database_url is None:
        raise CliError("DATABASE_URL is not set")
    from sqlalchemy.engine import make_url

    admin = make_url(settings.database_url.get_secret_value()).set(drivername="postgresql")
    mcp_sql_demo.seed_demo(
        admin.render_as_string(hide_password=False),
        database=DEMO_DATABASE,
        login_user=DEMO_LOGIN_USER,
        password=settings.agent_demo_db_password.get_secret_value(),
        schema_dir=path,
        statement_timeout_s=settings.sql_timeout_s,
    )
    return DEMO_DATABASE, DEMO_LOGIN_USER


async def _seed_sql_context(project_key: str, tool_key: str, path: Path) -> tuple[int, int]:
    settings = get_settings()
    async with db.session_scope() as session:
        project_id = await session.scalar(
            select(Project.id).where(Project.key == project_key, Project.deleted_at.is_(None))
        )
        if project_id is None:
            raise CliError(f"no project with key {project_key}")
        tool_id = await session.scalar(
            select(Tool.id).where(
                Tool.project_id == project_id, Tool.key == tool_key, Tool.deleted_at.is_(None)
            )
        )
        if tool_id is None:
            raise CliError(
                f"no tool {tool_key} in project {project_key}; register the mcp-sql tool first"
            )
        report = await mcp_sql_context.load(session, tool_id, path, settings, created_by="cli")
        await session.commit()
    return report


async def _render(check: bool) -> litellm_reconcile.ReconcileReport:
    async with db.session_scope() as session:
        return await litellm_reconcile.reconcile(session, get_settings(), dry_run=check)


if __name__ == "__main__":
    sys.exit(main())
