import pytest

from ffcore.core.config import Settings
from tests.dummy import SETTINGS_03A

SERVICE_TOKEN = "dummy-not-secret-service-token-0123456789"
OBO_SECRET = "dummy-not-secret-obo-jwt-secret-0123456789"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        egress_allowlist=[],
        allowed_internal_hosts=[],
        # 0.2.6 (R-339-0004): .env.test points the stack at the fake OIDC provider over http; with
        # no internal hosts that is refused, so the unit settings take no issuer of their own.
        oidc_issuer=None,
        **SETTINGS_03A,
    )
