"""Values set in the console for the whole installation (FOLLOWUP-339): today only the
converter's thread count.

One rule: a value saved in the console wins, else the environment's (CONVERT_THREADS). Only a
superadmin with write access saves or removes it (api.installation, audited). The ingest worker
reads it before every file it converts (ingest.file_settings): no restart, a file being converted
finishes with the value it started with. The CPU limit is not stored: unless
CONVERT_CPU_LIMIT_SECONDS is set it is computed from the value in effect (Settings, 337's rule).

A stored value that is not a whole number within 1..CONVERT_THREADS_MAX (a row changed by hand)
is an error, never a reason to fall back to the environment: every file fails with
installation_setting_invalid. The Installation page stays up and says it (source `invalid`), and
the console's PUT and DELETE overwrite or remove such a row (R-339-0001).
"""

import json
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ffcore.core.config import Settings
from ffcore.models.installation import InstallationSetting

CONVERT_THREADS = "convert_threads"
# The keys the console may write; the table is general, the list is not.
EDITABLE = frozenset({CONVERT_THREADS})
# Upper bound of a console value. One converter process runs one file; past 64 threads torch,
# OpenMP and onnxruntime gain nothing on one document and only contend (thread start-up, memory
# per thread). The environment's own value keeps 337's rule (any positive number).
CONVERT_THREADS_MAX = 64

Source = Literal["console", "environment"]
# `invalid`: only on the Installation page, for a stored value the worker refuses.
Shown = Literal["console", "environment", "invalid"]
INVALID = "installation_setting_invalid"


class InstallationSettingInvalid(ValueError):
    """A stored value outside what the console accepts; the file fails, the log names the key."""


@dataclass(frozen=True)
class Threads:
    value: int
    source: Shown
    environment: int
    # The stored value as JSON text, when it is invalid.
    stored: str | None = None


class ConvertThreadsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    threads: StrictInt = Field(
        ge=1,
        le=CONVERT_THREADS_MAX,
        description=f"Threads of one converter process, 1..{CONVERT_THREADS_MAX}.",
    )


class ConvertThreadsOut(BaseModel):
    threads: int = Field(description="The value in effect for the next file.")
    source: Source = Field(
        description="console: saved on the Installation page; environment: CONVERT_THREADS."
    )
    environment: int = Field(description="CONVERT_THREADS, what counts without a console value.")


def _valid(value) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= CONVERT_THREADS_MAX
    ):
        raise InstallationSettingInvalid(
            f"{INVALID}: {CONVERT_THREADS} is {value!r}, not a whole number within "
            f"1..{CONVERT_THREADS_MAX}; every file fails until a superadmin with write access "
            "saves a value or returns to the environment's value on the Installation page "
            "(PUT or DELETE /api/v1/installation/conversion/threads)"
        )
    return value


async def convert_threads(session: AsyncSession, settings: Settings) -> Threads:
    """The thread count in effect: one primary-key read, no cache."""
    environment = settings.convert_threads
    row = await session.get(InstallationSetting, CONVERT_THREADS)
    if row is None:
        return Threads(environment, "environment", environment)
    return Threads(_valid(row.value), "console", environment)


async def convert_threads_shown(session: AsyncSession, settings: Settings) -> Threads:
    """For the Installation page: an invalid stored value is said (source `invalid`, the stored
    value, the environment's for reference), so the page stays up and the value can be repaired."""
    try:
        return await convert_threads(session, settings)
    except InstallationSettingInvalid:
        row = await session.get(InstallationSetting, CONVERT_THREADS)
        environment = settings.convert_threads
        return Threads(environment, "invalid", environment, stored=json.dumps(row.value))


async def stored_raw(session: AsyncSession, settings: Settings) -> dict:
    """The audit's before state of a change: the row as stored, unvalidated, so a change can
    overwrite or remove a value the worker refuses; the old value stays visible in the audit."""
    environment = settings.convert_threads
    row = await session.get(InstallationSetting, CONVERT_THREADS)
    if row is None:
        return {"threads": environment, "source": "environment", "environment": environment}
    return {"threads": row.value, "source": "console", "environment": environment}


def applied(settings: Settings, threads: Threads) -> Settings:
    """`settings` with the thread count in effect; the CPU limit follows (Settings' properties)."""
    if threads.value == settings.convert_threads:
        return settings
    return settings.model_copy(update={"convert_threads": threads.value})


def out(threads: Threads) -> ConvertThreadsOut:
    return ConvertThreadsOut(
        threads=threads.value, source=threads.source, environment=threads.environment
    )


async def save_convert_threads(
    session: AsyncSession, settings: Settings, value: int, *, by: str
) -> Threads:
    statement = insert(InstallationSetting).values(key=CONVERT_THREADS, value=value, updated_by=by)
    statement = statement.on_conflict_do_update(
        index_elements=[InstallationSetting.key],
        set_={"value": value, "updated_by": by, "updated_at": func.now()},
    )
    await session.execute(statement)
    return Threads(value, "console", settings.convert_threads)


async def reset_convert_threads(session: AsyncSession, settings: Settings) -> Threads:
    row = await session.get(InstallationSetting, CONVERT_THREADS)
    if row is not None:
        await session.delete(row)
    return Threads(settings.convert_threads, "environment", settings.convert_threads)
