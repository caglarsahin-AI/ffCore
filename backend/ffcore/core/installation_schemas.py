"""10-7: what is installed, as the console's Installation page shows it (read only).

Only names, versions and states: no address, connection string, key or model path.
"""

from typing import Literal

from pydantic import BaseModel, Field

Component = Literal["ffcore", "postgres", "pgvector", "qdrant", "redis", "litellm", "langfuse"]
VersionState = Literal["same", "different", "unknown", "reported"]
VersionReason = Literal[
    "not_configured", "unreachable", "timeout", "refused", "version_not_reported", "error_status"
]


class VectorStoreState(BaseModel):
    """The one store of the installation, chosen by VECTOR_BACKEND for every project."""

    backend: Literal["pgvector", "qdrant"]
    ok: bool = Field(description="The store answers.")
    code: str | None = Field(description="Why not, e.g. vector_store_unavailable.")


class ComponentVersion(BaseModel):
    component: Component
    running: str | None = Field(description="What the service reports; null when it is unknown.")
    tested: str | None = Field(description="The version this FFCore release is tested with.")
    state: VersionState = Field(
        description="same or different from the tested version; unknown: not read, see reason; "
        "reported: there is nothing to compare with (FFCore itself)."
    )
    reason: VersionReason | None = Field(description="Why the running version is unknown.")
    status_code: int | None = Field(
        default=None,
        description="The HTTP status of the service's answer; only with reason error_status.",
    )


class InstalledModel(BaseModel):
    name: str
    revision: str | None


class InstalledModels(BaseModel):
    embedding: InstalledModel
    rerank: InstalledModel
    ner: InstalledModel | None = Field(description="null: no NER model is configured.")
    stand_ins: bool = Field(
        description="FAKE_EMBED=1 (tests only): deterministic stand-ins run, not these models."
    )


class InstallationOut(BaseModel):
    vector_store: VectorStoreState
    components: list[ComponentVersion]
    models: InstalledModels
