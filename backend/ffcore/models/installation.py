"""installation_settings (FOLLOWUP-339): values set in the console for the whole installation.

A key-value table so later settings need no new table; which keys may be written is decided in
code (core.installation_settings.EDITABLE), today only `convert_threads`. A row present wins over
the environment's value; no row means the environment's value counts. C3 exception: a settings
row is deleted to return to the environment, never soft-deleted; the audit trail keeps the history.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ffcore.models.base import Base


class InstallationSetting(Base):
    __tablename__ = "installation_settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    updated_by: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
