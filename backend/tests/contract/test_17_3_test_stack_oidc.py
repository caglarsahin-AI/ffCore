"""17-3 (K-17-0020 S2, K-17-0027): the test stacks sign in with the organisation account against
the compose fake-oidc provider (.env.test), while the tools test runner never inherits it
(unit and integration tests configure OIDC themselves). This pins that wiring."""

from pathlib import Path

import yaml

from tests.fakes import fake_oidc

REPO = Path(__file__).resolve().parents[3]
COMPOSE = (REPO / "deploy" / "docker-compose.yml").read_text(encoding="utf-8")
SERVICES = yaml.safe_load(COMPOSE)["services"]


def _env_test() -> dict[str, str]:
    values = {}
    for line in (REPO / ".env.test").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key] = value
    return values


def test_17_3_tools_runner_blanks_the_stack_oidc():
    assert SERVICES["tools"]["environment"]["OIDC_ISSUER"] == ""


def test_17_3_e2e_waits_for_fake_oidc():
    depends = SERVICES["e2e"]["depends_on"]
    assert "fake-oidc" in depends
    assert "test" in SERVICES["fake-oidc"]["profiles"]


def test_17_3_backend_takes_oidc_from_the_env_file():
    """r2 (R-17-0019 NOTE-1): the backend reads OIDC_ISSUER and OIDC_ALLOW_HTTP from the env
    file through x-app-env; a missing mapping or a fixed value would leave .env.test unread."""
    backend = SERVICES["backend"]["environment"]
    assert backend["OIDC_ISSUER"] == "${OIDC_ISSUER:-}"
    assert backend["OIDC_ALLOW_HTTP"] == "${OIDC_ALLOW_HTTP:-false}"


def test_17_3_env_test_points_at_fake_oidc():
    env = _env_test()
    assert env["OIDC_ISSUER"] == SERVICES["fake-oidc"]["environment"]["FAKE_OIDC_ISSUER"]
    assert env["OIDC_CLIENT_ID"] == fake_oidc.CLIENT_ID
    assert env["OIDC_ALLOW_HTTP"] == "true"
    assert "fake-oidc" in env["ALLOWED_INTERNAL_HOSTS"].split(",")
    origin = env["OIDC_REDIRECT_URL"].rsplit("/login/callback", 1)[0]
    assert env["OIDC_REDIRECT_URL"].endswith("/login/callback")
    assert origin in env["CONSOLE_ORIGINS"].split(",")
