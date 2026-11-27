"""fix/secrets-paths r3 (K-SEC-0009 gate red, K-SEC-0010 option A): Kapı 0 judges the file
name, not the folders above it.

Raw ingest registers a document under its path relative to the staging tree
(`confluence/DEMO/2001/2001.md`). The secret detectors read a whole path as one token, and a
single word with a run of three consonants (`confluence`, `architecture`) fails the plain-name
check, so the path fell to the entropy check and every Confluence document was refused as
`name_secret`. The source engine and attachments already pass the base name; raw ingest now gets
the same rule. A secret that sits only in a folder name passes Kapı 0 (known limit). Since r4 it
passes egress too where the name heads its source (user decision A, K-SEC-0015,
test_fsp_4_folder_secret_in_name_is_a_known_limit); `find_secrets` itself still finds it.
"""

from datetime import datetime

import pytest

from ffcore.guardrails.rules import find_secrets
from ffcore.knowledge import scope
from ffcore.sources import gate0

# `<kind>/<SPACE>/<id>/<id>.md` for every connector kind in the registry, plus the paths the
# three integration tests stage (test_08t_22b/22c, test_19_r1).
CONNECTOR_PATHS = [
    "confluence/DEMO/2001/2001.md",
    "confluence/DEMO/DOC-1/DOC-1.md",
    "confluence/ENG/12345678/architecture-overview.md",
    "jira/PRSIM/PRSIM-2/PRSIM-2.md",
    "sharepoint/DEMO/2001/2001.md",
    "sharepoint/ik-paylasim/politikalar/izin.docx",
    "fs/DEMO/2001/2001.md",
    "fs/default/2001/2001.md",
]

# Secrets in folder names only: Kapı 0 passes them (the file name is clean).
FOLDER_SECRETS = [
    "export/wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY.md",  # a key split by `/` (was r1's)
    "AKIAIOSFODNN7EXAMPLE/notes.md",
    "keys/Zx9qT4mN8vB2kL7pR3wY6hJ1/notes.md",
]


@pytest.mark.parametrize("path", CONNECTOR_PATHS)
def test_fsp_3_connector_paths_pass_gate0(path):
    assert scope.gate0_upload(path, 100) == ("ok", None), path


@pytest.mark.parametrize("path", CONNECTOR_PATHS)
def test_fsp_3_connector_paths_pass_decide(path):
    when = datetime(2026, 11, 20)
    assert gate0.decide(path, 100, when, min_date=None) == ("ok", None), path


@pytest.mark.parametrize(
    "path",
    [
        "confluence/DEMO/2001/anahtar-Zx9qT2mK7vB4nR8wL1pY6sD3h.md",
        "confluence/DEMO/2001/password-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt",  # r1 MAJOR-1 kept
        "it/password-policy/Zx9qT2mK7vB4nR8wL1pY6sD3h.md",
    ],
)
def test_fsp_3_secret_in_file_name_still_refused(path):
    assert scope.gate0_upload(path, 100) == ("skipped", "name_secret"), path


@pytest.mark.parametrize("path", FOLDER_SECRETS)
def test_fsp_3_folder_secret_is_egress_limit(path):
    # Known limit (K-SEC-0010): Kapı 0 lets it in. `find_secrets` still finds the key in the
    # header; egress skips it there since r4 (K-SEC-0015, test_fsp_4).
    assert scope.gate0_upload(path, 100) == ("ok", None), path
    block = f"SOURCES\n[1] {path} (score 0.82)\n"
    assert [f.category for f in find_secrets(block)] == ["API_TOKEN"], path
