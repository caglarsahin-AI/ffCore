"""What is installed (10-7): read only, for administrators."""

from typing import Annotated

from fastapi import APIRouter, Depends

from ffcore.api.common import ERROR_RESPONSES
from ffcore.core.auth import Actor, require_role_anywhere
from ffcore.core.config import Settings, get_settings
from ffcore.core.installation import read_installation
from ffcore.core.installation_schemas import InstallationOut

router = APIRouter(tags=["installation"], responses=ERROR_RESPONSES)

# Versions help an attacker too: the same people as the console page, never /readyz's callers.
Reader = Annotated[Actor, Depends(require_role_anywhere("admin"))]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get(
    "/installation",
    response_model=InstallationOut,
    summary="Vector store in use, versions and models",
)
async def get_installation(actor: Reader, settings: SettingsDep):
    """Superadmin, or administrator of at least one project. 200 also when a service does not
    answer: its line says so. Nothing can be changed here."""
    return await read_installation(settings)
