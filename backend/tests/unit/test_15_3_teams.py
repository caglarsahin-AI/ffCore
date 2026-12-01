"""15-3: Teams' parts without a stack (K-153-0001, S2 A; K-153-0002 condition 1).

Bot Framework's JWT is checked against a local key pair and a fake OpenID metadata/JWKS fetch:
signature, issuer, audience (the bot's app id), expiry and not-before with a small tolerance,
the `serviceurl` claim against the activity, the key's endorsement for `msteams`. An unknown key
id refreshes the keys once, then refuses; unreachable keys are 503 (fail-closed). The connector
over a mock transport: the service URL allowlist before any request, the client-credentials
token cached. Activities become questions or button presses; a bot's message is no question.
"""

import json
from pathlib import Path

import anyio
import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from ffcore.channels import adapters
from ffcore.channels import teams as teams_module
from ffcore.channels.dialect import Pressed
from ffcore.channels.mattermost import IncomingPost
from ffcore.channels.teams import (
    ISSUER,
    OPENID_URL,
    BotAuth,
    Connector,
    TeamsAuthError,
    TeamsCall,
    TeamsError,
    TeamsMember,
    read_activity,
    service_url_allowed,
    unverified_audience,
)

APP = "11111111-2222-3333-4444-555555555555"
TENANT = "tenant-kurum"
SERVICE = "https://smba.trafficmanager.net/emea/"
JWKS_URL = "https://login.botframework.com/v1/.well-known/keys"
NOW = 1_900_000_000


def _key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


KEY = _key()
OTHER = _key()


def _jwk(key, kid, endorsements=("msteams", "skype")) -> dict:
    jwk = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
    return {**jwk, "kid": kid, "use": "sig", "endorsements": list(endorsements)}


class Fetch:
    """OpenID metadata and JWKS as Microsoft serves them; counts fetches, can fail."""

    def __init__(self, keys: list[dict], *, fail: bool = False):
        self.keys = keys
        self.fail = fail
        self.calls: list[str] = []

    async def __call__(self, url: str) -> dict:
        self.calls.append(url)
        if self.fail:
            raise OSError("down")
        if url == OPENID_URL:
            return {"issuer": ISSUER, "jwks_uri": JWKS_URL}
        if url == JWKS_URL:
            return {"keys": self.keys}
        raise AssertionError(url)


def _token(key=KEY, kid="k1", **claims) -> str:
    body = {
        "iss": ISSUER,
        "aud": APP,
        "exp": NOW + 3600,
        "nbf": NOW - 60,
        "serviceurl": SERVICE,
        **claims,
    }
    body = {k: v for k, v in body.items() if v is not None}
    return jwt.encode(body, key, algorithm="RS256", headers={"kid": kid})


def _activity(**over) -> dict:
    activity = {
        "type": "message",
        "id": "act-1",
        "channelId": "msteams",
        "serviceUrl": SERVICE,
        "from": {"id": "29:u1", "aadObjectId": "aad-1", "name": "Ali"},
        "recipient": {"id": f"28:{APP}", "name": "Asistan"},
        "conversation": {"id": "a:personal-1", "conversationType": "personal", "tenantId": TENANT},
        "channelData": {"tenant": {"id": TENANT}},
        "text": "Fesih süresi nedir?",
    }
    activity.update(over)
    return activity


def _verify(auth: BotAuth, header, activity=None, audience=APP):
    return anyio.run(lambda: auth.verify(header, activity or _activity(), audience=audience))


def _auth(fetch) -> BotAuth:
    return BotAuth(fetch=fetch, now=lambda: NOW)


def test_15_3_teams_valid_token_passes():
    fetch = Fetch([_jwk(KEY, "k1")])
    claims = _verify(_auth(fetch), f"Bearer {_token()}")
    assert claims["aud"] == APP
    assert fetch.calls == [OPENID_URL, JWKS_URL]
    _verify(_auth(fetch), f"Bearer {_token()}")
    # keys are cached per BotAuth; a new one fetches again
    auth = _auth(fetch)
    _verify(auth, f"Bearer {_token()}")
    _verify(auth, f"Bearer {_token()}")
    assert len(fetch.calls) == 6


def test_15_3_teams_audience_is_read_before_the_channel_is_known():
    assert unverified_audience(f"Bearer {_token()}") == APP
    for header in (None, "", "Basic abc", "Bearer ", "Bearer not.a.jwt"):
        with pytest.raises(TeamsAuthError) as exc:
            unverified_audience(header)
        assert exc.value.status == 401
        assert exc.value.code in ("teams_token_missing", "teams_token_invalid")


@pytest.mark.parametrize(
    ("header", "activity", "code"),
    [
        (None, None, "teams_token_missing"),
        ("Basic abc", None, "teams_token_missing"),
        (f"Bearer {_token(key=OTHER)}", None, "teams_token_invalid"),  # wrong signature
        (f"Bearer {_token(iss='https://sts.windows.net/x/')}", None, "teams_token_invalid"),
        (f"Bearer {_token(aud='another-app')}", None, "teams_token_invalid"),
        (f"Bearer {_token(exp=NOW - 600)}", None, "teams_token_invalid"),  # beyond tolerance
        (f"Bearer {_token(nbf=NOW + 600)}", None, "teams_token_invalid"),
        (f"Bearer {_token(exp=None)}", None, "teams_token_invalid"),
        (
            f"Bearer {_token()}",
            _activity(serviceUrl="https://smba.trafficmanager.net/amer/"),
            "teams_service_url_mismatch",
        ),
        (f"Bearer {_token(serviceurl=None)}", None, "teams_service_url_mismatch"),
        (f"Bearer {_token(kid='k2')}", None, "teams_key_unknown"),
        (f"Bearer {_token(kid='k3')}", None, "teams_key_not_endorsed"),
        (
            "Bearer "
            + jwt.encode(
                {"iss": ISSUER, "aud": APP, "exp": NOW + 60},
                "s" * 32,
                algorithm="HS256",
                headers={"kid": "k1"},
            ),
            None,
            "teams_token_invalid",  # only RS256
        ),
    ],
)
def test_15_3_teams_jwt_refusals(header, activity, code):
    fetch = Fetch([_jwk(KEY, "k1"), _jwk(KEY, "k3", endorsements=("skype",))])
    with pytest.raises(TeamsAuthError) as exc:
        _verify(_auth(fetch), header, activity)
    assert exc.value.code == code and exc.value.status == 401


def test_15_3_teams_small_clock_skew_is_tolerated():
    fetch = Fetch([_jwk(KEY, "k1")])
    _verify(_auth(fetch), f"Bearer {_token(exp=NOW - 120, nbf=NOW + 120)}")


def test_15_3_teams_unknown_key_refreshes_once_then_refuses():
    fetch = Fetch([_jwk(KEY, "k1")])
    auth = _auth(fetch)
    _verify(auth, f"Bearer {_token()}")
    assert len(fetch.calls) == 2
    with pytest.raises(TeamsAuthError) as exc:
        _verify(auth, f"Bearer {_token(kid='rotated')}")
    assert exc.value.code == "teams_key_unknown"
    assert len(fetch.calls) == 4  # one refresh (metadata + keys), not a loop
    # Microsoft rotated in the meantime: the refresh finds the new key
    fetch.keys.append(_jwk(OTHER, "rotated"))
    auth2 = _auth(fetch)
    _verify(auth2, f"Bearer {_token()}")
    _verify(auth2, f"Bearer {_token(key=OTHER, kid='rotated')}")


def test_15_3_teams_unreachable_keys_fail_closed():
    with pytest.raises(TeamsAuthError) as exc:
        _verify(_auth(Fetch([], fail=True)), f"Bearer {_token()}")
    assert exc.value.code == "teams_keys_unavailable" and exc.value.status == 503


def test_15_3_teams_keys_from_elsewhere_are_refused():
    class Poisoned(Fetch):
        async def __call__(self, url):
            self.calls.append(url)
            return {"issuer": ISSUER, "jwks_uri": "https://evil.example/keys"}

    with pytest.raises(TeamsAuthError) as exc:
        _verify(_auth(Poisoned([])), f"Bearer {_token()}")
    assert exc.value.code == "teams_keys_unavailable" and exc.value.status == 503


# --- service URL (SSRF) ---


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://smba.trafficmanager.net/emea/", True),
        ("https://smba.trafficmanager.net/amer/tenant/", True),
        ("http://smba.trafficmanager.net/emea/", False),
        ("https://evil.example/", False),
        ("https://smba.trafficmanager.net.evil.example/", False),
        ("https://user@smba.trafficmanager.net/", False),
        ("https://smba.trafficmanager.net:8443/", False),
        ("https://10.0.0.5/", False),
        ("not a url", False),
    ],
)
def test_15_3_teams_service_url_allowlist(url, ok):
    assert service_url_allowed(url) is ok


# --- reading activities ---


def test_15_3_teams_personal_message_is_a_direct_question():
    post = read_activity(_activity(), APP)
    assert isinstance(post, IncomingPost)
    assert post.direct and post.text == "Fesih süresi nedir?"
    assert post.user_id == "aad-1"  # the stable Entra object id, not the Teams chat id
    assert post.channel_id == post.thread_id == "a:personal-1"


def test_15_3_teams_channel_mention_is_stripped():
    activity = _activity(
        conversation={
            "id": "19:room@thread.tacv2;messageid=1700",
            "conversationType": "channel",
            "tenantId": TENANT,
        },
        text="<at>Asistan</at> Fesih süresi nedir?",
        entities=[
            {
                "type": "mention",
                "text": "<at>Asistan</at>",
                "mentioned": {"id": f"28:{APP}", "name": "Asistan"},
            }
        ],
    )
    post = read_activity(activity, APP)
    assert not post.direct and post.text == "Fesih süresi nedir?"
    assert post.thread_id == "19:room@thread.tacv2;messageid=1700"


@pytest.mark.parametrize(
    "activity",
    [
        _activity(**{"from": {"id": f"28:{APP}", "role": "bot"}}),
        _activity(**{"from": {"id": "28:other", "aadObjectId": "x", "role": "bot"}}),
        _activity(type="conversationUpdate"),
        _activity(type="typing"),
        _activity(channelId="webchat"),
        _activity(text="   "),
        _activity(
            conversation={"id": "19:r@thread.tacv2", "conversationType": "channel"},
            text="öğle yemeği?",  # a room message that does not mention us
        ),
    ],
)
def test_15_3_teams_what_is_not_a_question(activity):
    assert read_activity(activity, APP) is None


def test_15_3_teams_card_submit_is_a_press():
    context = {"approval_id": "a", "decision": "approved", "sig": "s"}
    activity = _activity(
        text=None,
        value={"ffcore_action": context},
        replyToId="card-1",
        conversation={
            "id": "19:room@thread.tacv2;messageid=1700",
            "conversationType": "channel",
            "tenantId": TENANT,
        },
    )
    pressed = read_activity(activity, APP)
    assert isinstance(pressed, Pressed)
    assert pressed.user_id == "aad-1" and pressed.user_name == "Ali"
    assert pressed.context == context and pressed.message_ref == "card-1"
    assert pressed.channel_id == pressed.thread_id == "19:room@thread.tacv2;messageid=1700"
    assert read_activity(_activity(text=None, value={"something": 1}), APP) is None
    odd = read_activity(_activity(text=None, value={"ffcore_action": "x"}), APP)
    assert odd.context == {}  # refused as unsigned later, audited


# --- the connector ---


def _client(handler):
    return httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


def test_15_3_teams_connector_token_and_calls(settings):
    seen: list[httpx2.Request] = []

    def handler(request):
        seen.append(request)
        if request.url.host == "login.microsoftonline.com":
            return httpx2.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if request.method == "GET":
            return httpx2.Response(
                200,
                json={
                    "id": "29:u1",
                    "aadObjectId": "aad-1",
                    "email": "ali@kurum.local",
                    "userPrincipalName": "ali@kurum.onmicrosoft.com",
                    "tenantId": TENANT,
                },
            )
        return httpx2.Response(200, json={"id": "sent-1"})

    async def go():
        api = Connector(APP, "secret", TENANT, settings, client=_client(handler))
        sent = await api.send(SERVICE, "19:r@thread.tacv2;messageid=1", {"type": "message"})
        member = await api.member(SERVICE, "a:personal-1", "aad-1")
        await api.update(SERVICE, "a:personal-1", "act 1", {"type": "message"})
        await api.aclose()
        return sent, member

    sent, member = anyio.run(go)
    assert sent == "sent-1"
    assert member == TeamsMember(
        aad_object_id="aad-1",
        email="ali@kurum.local",
        upn="ali@kurum.onmicrosoft.com",
        tenant_id=TENANT,
    )
    tokens = [r for r in seen if r.url.host == "login.microsoftonline.com"]
    assert len(tokens) == 1  # cached
    assert tokens[0].url.path == f"/{TENANT}/oauth2/v2.0/token"
    form = dict(x.split("=", 1) for x in tokens[0].content.decode().split("&"))
    assert form["grant_type"] == "client_credentials" and form["client_id"] == APP
    assert "api.botframework.com" in httpx2.URL("http://x/?s=" + form["scope"]).params["s"]
    calls = [r for r in seen if r.url.host == "smba.trafficmanager.net"]
    assert calls[0].url.raw_path.decode() == (
        "/emea/v3/conversations/19%3Ar%40thread.tacv2%3Bmessageid%3D1/activities"
    )
    assert all(r.headers["Authorization"] == "Bearer tok" for r in calls)
    assert calls[2].method == "PUT" and calls[2].url.raw_path.decode().endswith(
        "/activities/act%201"
    )


def test_15_3_teams_connector_refuses_foreign_service_url_before_any_request(settings):
    seen = []

    async def go():
        api = Connector(APP, "s", TENANT, settings, client=_client(lambda r: seen.append(r)))
        try:
            await api.send("https://evil.example/", "c", {"type": "message"})
        finally:
            await api.aclose()

    with pytest.raises(TeamsError) as exc:
        anyio.run(go)
    assert exc.value.code == "teams_service_url_refused" and seen == []


@pytest.mark.parametrize(
    ("status", "code"),
    [(401, "teams_token_invalid"), (403, "teams_request_failed"), (500, "teams_request_failed")],
)
def test_15_3_teams_connector_refusals_are_coded(settings, status, code):
    def handler(request):
        if request.url.host == "login.microsoftonline.com":
            return httpx2.Response(status, json={"error": "x"})
        return httpx2.Response(200, json={})

    async def go():
        api = Connector(APP, "s", TENANT, settings, client=_client(handler))
        try:
            await api.send(SERVICE, "c", {"type": "message"})
        finally:
            await api.aclose()

    with pytest.raises(TeamsError) as exc:
        anyio.run(go)
    assert exc.value.code == code


# --- who is asking (S4 A, K-153-0002 condition 4) ---


class Members:
    def __init__(self, member: TeamsMember):
        self._member = member
        self.asked: list[tuple] = []

    async def member(self, service_url, conversation_id, member_id):
        self.asked.append((service_url, conversation_id, member_id))
        return self._member


def _channel():
    from ffcore.models.channels import ChannelRow

    return ChannelRow(
        kind="teams",
        name="Teams",
        config={"app_id": APP, "tenant_id": TENANT, "locale": "en"},
        status="active",
        created_by="t",
    )


@pytest.mark.parametrize(
    ("member", "sender_tenant", "user_id", "refusal"),
    [
        (
            TeamsMember("aad-1", "ali@kurum.local", "ali@kurum.onmicrosoft.com", TENANT),
            TENANT,
            "aad-1",
            None,
        ),
        (TeamsMember("aad-1", "", "ali@kurum.onmicrosoft.com", TENANT), TENANT, "aad-1", None),
        (
            TeamsMember("aad-1", "ali@kurum.local", "", TENANT),
            "another-tenant",
            "aad-1",
            "channel_identity_unverifiable",
        ),
        (
            TeamsMember("aad-1", "ali@kurum.local", "", "another-tenant"),
            TENANT,
            "aad-1",
            "channel_identity_unverifiable",
        ),
        (
            TeamsMember("aad-1", "ali@kurum.local", "", TENANT),
            TENANT,
            "",
            "channel_identity_unverifiable",
        ),  # no Entra object id: a guest or an anonymous user
        (
            TeamsMember("aad-2", "ali@kurum.local", "", TENANT),
            TENANT,
            "aad-1",
            "channel_identity_unverifiable",
        ),  # the directory answers about someone else
        (TeamsMember("aad-1", "", "", TENANT), TENANT, "aad-1", "email_hidden"),
    ],
)
def test_15_3_teams_identity_rules(settings, member, sender_tenant, user_id, refusal):
    members = Members(member)
    call = TeamsCall(
        api=members,
        service_url=SERVICE,
        sender_tenant=sender_tenant,
        conversation_id="a:personal-1",
    )
    adapter = adapters.adapter_for(_channel(), call, settings)
    person = anyio.run(adapter.person, user_id)
    assert person.refusal == refusal
    if refusal is None:
        assert person.sub == "teams:aad-1"
        assert person.email in ("ali@kurum.local", "ali@kurum.onmicrosoft.com")
    if user_id and sender_tenant == TENANT:
        assert members.asked == [(SERVICE, "a:personal-1", user_id)]
    else:
        assert members.asked == []  # nothing asked of Microsoft for an unverifiable sender


def test_15_3_teams_has_no_socket_only_the_recovery_sweep(settings):
    """Teams calls in (the endpoint); the listener holds its lease only to deliver answers whose
    process stopped (channels/pending.py)."""
    from ffcore.channels import listener

    assert "teams" in listener.KINDS and "slack" in listener.KINDS
    assert listener._events(_channel(), settings) is None


def test_15_3_teams_platform_tokens_cannot_pass_this_way():
    """C2 (K-153-0003): only Bot Framework's RS256 token passes here; the platform's own tokens
    (an on-behalf-of token, anything HS256-signed with a platform secret) are refused."""
    from ffcore.core import auth
    from ffcore.core.config import Settings
    from tests.dummy import SETTINGS_03A

    settings = Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token="dummy-not-secret-service-token-0123456789",
        obo_jwt_secret="dummy-not-secret-obo-jwt-secret-0123456789",
        **SETTINGS_03A,
    )
    obo = auth.sign_on_behalf_of(user_id="u", project_id="p", audience=APP, settings=settings)
    service = jwt.encode(
        {"iss": ISSUER, "aud": APP, "exp": NOW + 60, "serviceurl": SERVICE},
        settings.service_token.get_secret_value(),
        algorithm="HS256",
        headers={"kid": "k1"},
    )
    fetch = Fetch([_jwk(KEY, "k1")])
    for token in (obo, service):
        with pytest.raises(TeamsAuthError) as exc:
            _verify(_auth(fetch), f"Bearer {token}")
        assert exc.value.code == "teams_token_invalid"
    source = (Path(teams_module.__file__)).read_text(encoding="utf-8")
    assert "service_token" not in source and "obo_jwt_secret" not in source
