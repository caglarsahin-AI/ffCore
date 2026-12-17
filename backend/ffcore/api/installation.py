"""What is installed (10-7): read only, for administrators. FOLLOWUP-339: the converter's thread
count is the one value a superadmin with write access sets here, for the whole installation."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from ffcore.api.common import ERROR_RESPONSES, SessionDep
from ffcore.core import installation_settings
from ffcore.core.audit import audited
from ffcore.core.auth import Actor, require_role_anywhere, require_superadmin
from ffcore.core.config import Settings, get_settings
from ffcore.core.installation import read_installation
from ffcore.core.installation_schemas import InstallationOut
from ffcore.core.installation_settings import ConvertThreadsIn, ConvertThreadsOut

router = APIRouter(tags=["installation"], responses=ERROR_RESPONSES)

# Versions help an attacker too: the same people as the console page, never /readyz's callers.
Reader = Annotated[Actor, Depends(require_role_anywhere("admin"))]
# FOLLOWUP-339: a value for every project of the installation, so the platform's administrator.
Writer = Annotated[Actor, Depends(require_superadmin(write=True))]
SettingsDep = Annotated[Settings, Depends(get_settings)]
THREADS = "/installation/conversion/threads"


@router.get(
    "/installation",
    response_model=InstallationOut,
    summary="Vector store in use, versions and models",
)
async def get_installation(actor: Reader, settings: SettingsDep, session: SessionDep):
    """Superadmin, or administrator of at least one project. 200 also when a service does not
    answer: its line says so. Only the converter's thread count can be changed (PUT below). A
    stored value the worker refuses is said in the conversion section (source `invalid`, code
    installation_setting_invalid), never a failed page: the writer repairs it here."""
    threads = await installation_settings.convert_threads_shown(session, settings)
    return await read_installation(settings, threads)


async def _threads_before(session, settings, **_):
    """Unvalidated (R-339-0001): PUT and DELETE also overwrite or remove an invalid row."""
    return await installation_settings.stored_raw(session, settings)


@router.put(
    THREADS,
    response_model=ConvertThreadsOut,
    summary="Set the converter's thread count for the installation",
)
@audited("set_convert_threads", "installation_setting", load_before=_threads_before)
async def put_convert_threads(
    body: ConvertThreadsIn,
    request: Request,
    actor: Writer,
    session: SessionDep,
    settings: SettingsDep,
):
    """Superadmin with write access. The value wins over CONVERT_THREADS from the next file the
    ingest worker converts; a file being converted finishes with its value. A sum of parallel
    documents x threads above the cores is saved too: the page warns, nothing is refused."""
    threads = await installation_settings.save_convert_threads(
        session, settings, body.threads, by=actor.actor_id
    )
    return installation_settings.out(threads)


@router.delete(
    THREADS,
    response_model=ConvertThreadsOut,
    summary="Return the converter's thread count to the environment's value",
)
@audited("reset_convert_threads", "installation_setting", load_before=_threads_before)
async def delete_convert_threads(
    request: Request, actor: Writer, session: SessionDep, settings: SettingsDep
):
    """Superadmin with write access. Removes the console value; CONVERT_THREADS counts from the
    next file. Without a console value nothing changes and the answer says so."""
    threads = await installation_settings.reset_convert_threads(session, settings)
    return installation_settings.out(threads)
