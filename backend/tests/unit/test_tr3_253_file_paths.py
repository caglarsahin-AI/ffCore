"""triage-3 FOLLOWUP-253: a compose or `.env` line that names a secret file
(`DB_PASSWORD_FILE=/run/secrets/db`) was an API_TOKEN finding: `KEY=/path` is one high-entropy
token (`=` and `/` are token characters) and a path segment such as `postgres` is not a word
(three consonants). An absolute path assigned to an upper-case setting whose name ends in
`_FILE`, `_PATH` or `_DIR` is a path, not a secret. The threshold does not move: a path segment
as long as a token (ENTROPY_MIN_CHARS) is still checked, a path without such a setting name keeps
the segment test, and a password assignment stays a finding.
"""

import pytest

from ffcore.guardrails.rules import ENTROPY_MIN_CHARS, find_api_tokens, find_secrets

RANDOM = "xK9mQ2vL8pR4tZ7wqAikkhyecgYbN3"
assert len(RANDOM) >= ENTROPY_MIN_CHARS


@pytest.mark.parametrize(
    "text",
    [
        "DB_PASSWORD_FILE=/run/secrets/db",
        "POSTGRES_PASSWORD_FILE: /run/secrets/postgres_password",
        "API_KEY_FILE=/etc/ffcore/keys/api",
        "TLS_CERT_PATH=/etc/ssl/ffcore/server.crt",
        "LITELLM_CONFIG_PATH=/app/config/litellm_config.yaml",
        "VLLM_MODELS_DIR=/srv/models/qwen3-35b",
        "environment:\n  DB_PASSWORD_FILE: /run/secrets/postgres_password\n",
        "export SECRET_KEY_FILE=/run/secrets/fernet_key",
    ],
)
def test_tr3_253_setting_file_path_is_not_a_secret(text):
    assert find_secrets(text) == []
    assert find_api_tokens(text) == []


@pytest.mark.parametrize(
    "text",
    [
        # One path segment as long as a token: still under the entropy check.
        f"KEY_FILE=/run/secrets/{RANDOM}",
        f"API_KEY_FILE=/{RANDOM}",
        # Not a path setting: the value is a key whatever it starts with.
        f"API_KEY=/{RANDOM}",
        f"SECRET=/run/{RANDOM}",
        # Lower-case or mixed names are not setting names.
        f"api_key_file=/run/secrets/{RANDOM}",
        # A relative path is not exempt.
        f"DB_PASSWORD_FILE=run/secrets/{RANDOM}",
    ],
)
def test_tr3_253_random_value_after_a_path_setting_stays_a_finding(text):
    assert [f.category for f in find_secrets(text)] == ["API_TOKEN"]
    assert [f.category for f in find_api_tokens(text)] == ["API_TOKEN"]


def test_tr3_253_password_assignment_is_still_a_finding():
    found = find_secrets("DB_PASSWORD=Zx9qW3eR7tY8uI")
    assert [(f.category, f.value) for f in found] == [("PASSWORD", "Zx9qW3eR7tY8uI")]


def test_tr3_253_key_after_the_path_on_the_same_line_is_a_finding():
    text = f"DB_PASSWORD_FILE=/run/secrets/db token={RANDOM}"
    found = find_secrets(text)
    assert len(found) == 1 and RANDOM in found[0].value
    assert found[0].start > text.index("/run/secrets/db")


def test_tr3_253_path_without_a_setting_name_keeps_the_segment_test():
    """Known limit (docs/guardrail.md): a bare absolute path is a path only when every segment is
    a word, a number or a tag; exempting every `/...` would exempt base64 that starts with `/`."""
    assert find_secrets("/run/secrets/db") == []
    assert [f.category for f in find_secrets("/home/user/projects/ffcore/backend")] == [
        "API_TOKEN"
    ]
