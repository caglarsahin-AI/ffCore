"""17-3 (K-17-0020 S4, FOLLOWUP-228): a password the LDAP client refuses before it reaches the
directory (a control character such as a tab) is one 401 invalid_credentials with its own audit
reason, never 503 identity_provider_unavailable while the directory is healthy."""

# ruff: noqa: F811
import pytest

from tests.integration.conftest import audit_rows
from tests.integration.test_17_identity import INVALID, configure, fake, login  # noqa: F401


@pytest.mark.parametrize("password", ["\t", "pass\x00word", "\x07"])
def test_17_3_password_refused_by_client_is_401(configure, fake, client_factory, pg, password):
    errors_before = len(audit_rows(pg, "auth.login", "error"))
    response = login(client_factory(), fake.login("user-a"), password)
    assert response.status_code == 401, response.text
    assert response.json() == INVALID
    row = audit_rows(pg, "auth.login", "denied")[-1][2]
    assert row["reason"] == "password_unusable" and row["source"] == "ldap"
    # no false outage signal in the audit
    assert len(audit_rows(pg, "auth.login", "error")) == errors_before
