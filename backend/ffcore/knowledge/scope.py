"""What never enters a knowledge base, and Kapı 0 for manual uploads (one definition).

Adapted from PayCore `ingest/scope.py` and `sync.gate0_file_rule` (measured there): archives,
spreadsheets, csv/tsv, sql, images and wsdl are out of scope; binaries have no text. 04a adds
two explicit skips for what it does not convert yet (never a silent drop, ARCH-06): video
(`video_disabled`, VIDEO_TRANSCRIPT_ENABLED in 04b) and old Office binaries
(`libreoffice_unavailable`, 04b). `.doc` is not refused here: a "single file web page" saved as
.doc is MHTML, and only content sniffing in convert can tell.

A name that carries a secret (`name_secret`, BUG-246) is refused before any format rule: the name
is shown in every SOURCES block that cites the document and would leave with it. Only API_TOKEN
findings count here (`find_api_tokens`); the password-keyword rule takes names such as
`password-reset-guide.md` for assignments (K-SEC-0002), and it does not hide a token after the
keyword (r1 MAJOR-1). Only the file name counts, not the folders of a raw-ingest path
(`confluence/DEMO/2001/2001.md`): the detectors read a path as one token and refused whole
connector spaces (r3, K-SEC-0010). At egress `secrets` skips the name where it heads its
source (r4, K-SEC-0015); every other rule still checks it.
"""

from pathlib import PurePath, PurePosixPath

from ffcore.guardrails.rules import find_api_tokens

ARCHIVE = frozenset({"zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz"})
# Tabular data belongs to text-to-SQL, not to RAG.
SPREADSHEET = frozenset({"xlsx", "xlsm", "xls", "xlsb", "ods"})
TABULAR = frozenset({"csv", "tsv"})
QUERY = frozenset({"sql"})
# PayCore measurement: 1.434 PNG produced 46 usable chunks.
IMAGE = frozenset({"png", "jpg", "jpeg", "jfif"})
SERVICE_DEFINITION = frozenset({"wsdl"})
OUT_OF_SCOPE = ARCHIVE | SPREADSHEET | TABULAR | QUERY | IMAGE | SERVICE_DEFINITION

BINARY = frozenset(
    {"apk", "jar", "aar", "bak", "exe", "dll", "so", "bin", "dmg", "msi", "iso"}
    | {"overflow", "emf", "bmpr", "mpp", "url"}
)
VIDEO = frozenset({"mp4", "m4a", "mov", "mkv", "avi", "wav", "mp3"})
OLD_OFFICE = frozenset({"ppt", "xls", "vsd"})

# Size limits (PayCore attachment_plaintext_max_mb / attachment_max_mb).
PLAINTEXT = frozenset({"log", "txt", "json", "xml", "yaml", "yml"})
PLAINTEXT_MAX_BYTES = 5 * 1024 * 1024
MAX_BYTES = 500 * 1024 * 1024

Verdict = tuple[str, str | None]


def extension(filename: str) -> str:
    return PurePath(filename).suffix.lower().lstrip(".")


def max_bytes(filename: str) -> int:
    """Kapı 0's size limit for this file; uploads stream against it (review r1 MAJOR-5)."""
    return PLAINTEXT_MAX_BYTES if extension(filename) in PLAINTEXT else MAX_BYTES


def gate0_upload(filename: str, size: int) -> Verdict:
    """Kapı 0 for a manual upload: format scope and size. No date rule (an upload has no source
    date; that part of Kapı 0 belongs to the source connectors, 16). The finding's value is not
    kept anywhere; the reason code says enough."""
    if find_api_tokens(PurePosixPath(filename).name):
        return "skipped", "name_secret"
    ext = extension(filename)
    if ext in BINARY:
        return "skipped", "binary"
    if ext in OUT_OF_SCOPE:
        return "skipped", "out_of_scope"
    if ext in VIDEO:
        return "skipped", "video_disabled"
    if ext in OLD_OFFICE:
        return "skipped", "libreoffice_unavailable"
    if size > max_bytes(filename):
        return "skipped", "too_large"
    return "ok", None
