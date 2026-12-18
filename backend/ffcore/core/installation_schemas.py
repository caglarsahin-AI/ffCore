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


class ConversionSettings(BaseModel):
    """FOLLOWUP-337: the converter values of the installation. FOLLOWUP-339: the thread count
    may be set in the console (a value saved there wins over CONVERT_THREADS); the rest is read
    only, from the environment."""

    threads: int = Field(
        description="Threads of one converter process in effect for the next file; with "
        "threads_source `invalid`, the environment's value, for reference only."
    )
    threads_source: Literal["console", "environment", "invalid"] = Field(
        description="console: saved on the Installation page; environment: CONVERT_THREADS; "
        "invalid: the stored value is refused and every file fails until it is saved again or "
        "the environment's value is restored (R-339-0001)."
    )
    threads_stored: str | None = Field(
        default=None, description="With `invalid`: the stored value as JSON text."
    )
    threads_error: Literal["installation_setting_invalid"] | None = Field(
        default=None, description="With `invalid`: the code the files fail with."
    )
    threads_environment: int = Field(
        description="CONVERT_THREADS, what counts without a console value."
    )
    threads_max: int = Field(description="The largest value the console accepts.")
    cpu_limit_seconds: int = Field(description="CPU seconds one file may use.")
    cpu_limit_source: Literal["explicit", "computed"] = Field(
        description="explicit: CONVERT_CPU_LIMIT_SECONDS is set; computed: "
        "CONVERT_TIMEOUT_SECONDS x threads x 1.2."
    )
    layout_timeout_seconds: int = Field(
        description="The layout read's time on a text-layer PDF (Docling, pymupdf4llm); past it "
        "the PDF's text layer is read."
    )
    timeout_seconds: int = Field(description="CONVERT_TIMEOUT_SECONDS: one file's whole time.")
    parallel_documents: int = Field(description="Documents converted at the same time.")
    threads_total: int = Field(description="parallel_documents x threads.")
    cores: int = Field(description="CPU cores the backend process sees; information only.")
    over_cores: bool = Field(description="threads_total is above cores.")


class InstallationOut(BaseModel):
    vector_store: VectorStoreState
    components: list[ComponentVersion]
    models: InstalledModels
    conversion: ConversionSettings
