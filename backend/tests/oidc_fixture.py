"""17-2: the fake OIDC provider (tests/fakes/fake_oidc.py) in process on 127.0.0.1, settings for
it, and the browser's part of the authorization code flow.

The provider is plain http on the loopback address: allowed only because the issuer host is in
ALLOWED_INTERNAL_HOSTS and OIDC_ALLOW_HTTP is true (K-17-0006 S4).
"""

import json
import urllib.error
import urllib.parse
import urllib.request

from tests.fakes import fake_oidc

CLIENT_ID = fake_oidc.CLIENT_ID
CONSOLE = "https://testserver"
REDIRECT = f"{CONSOLE}/login/callback"


class FakeProvider:
    def __init__(self) -> None:
        self.server, self.state = fake_oidc.start()
        self.issuer = self.state.issuer

    def stop(self) -> None:
        self.server.shutdown()

    def mode(self, mode: str = "ok", **user) -> None:
        self._post("/_test/mode", {"mode": mode, "user": user})

    def rotate(self) -> None:
        self._post("/_test/rotate", {})

    def counters(self) -> dict:
        with urllib.request.urlopen(self.issuer + "/_test/counters") as response:
            return json.load(response)

    def token(self, nonce: str | None = "n1") -> str:
        """An id_token straight from the provider's signer, for verifier tests."""
        return self.state.id_token(nonce)

    def _post(self, path: str, body: dict) -> None:
        request = urllib.request.Request(
            self.issuer + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(request).close()


def oidc_settings(settings, provider: FakeProvider, **changes):
    """`settings` with the fake provider configured, validated like a real start-up."""
    from ffcore.core.config import Settings

    values = settings.model_dump()
    values.update(
        oidc_issuer=provider.issuer,
        oidc_client_id=CLIENT_ID,
        oidc_redirect_url=REDIRECT,
        oidc_allow_http=True,
        console_origins=[CONSOLE],
        allowed_internal_hosts=[*settings.allowed_internal_hosts, "127.0.0.1"],
    )
    values.update(changes)
    for name, value in list(values.items()):
        if hasattr(value, "get_secret_value"):
            values[name] = value.get_secret_value()
    return Settings(**values)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def authorize(location: str) -> dict:
    """The browser at the provider: follows the authorization URL, returns the callback query
    (code, state) without visiting the console."""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        opener.open(location)
    except urllib.error.HTTPError as redirect:
        target = redirect.headers["Location"]
    else:
        raise AssertionError("the provider did not redirect back")
    assert target.startswith(REDIRECT), target
    return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(target).query).items()}
