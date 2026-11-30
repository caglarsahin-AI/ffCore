"""15-1: the widget's two tokens (K-15-0003 S2/S6 A, both in core/auth.py so C2 holds).

The intranet token: HS256, signed by the kurum's intranet backend with the channel's own key,
`iss` = channel id, `aud` = ffcore-widget, at most 300 s, `email` and `jti` required. The widget
session token: HS256 with SECRET_KEY, its own audience, never a console session (and back).
"""

import time
import uuid

import jwt
import pytest

from ffcore.core import auth
from ffcore.core.config import Settings
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A

CHANNEL = str(uuid.uuid4())
KEY = "dummy-not-secret-channel-signing-key-0123456789"


@pytest.fixture
def settings():
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        **SETTINGS_03A,
    )


def _intranet(**overrides):
    now = int(time.time())
    claims = {
        "iss": CHANNEL,
        "aud": auth.WIDGET_INTRANET_AUDIENCE,
        "sub": "u-1",
        "email": "ayse@example.test",
        "iat": now,
        "exp": now + 120,
        "jti": uuid.uuid4().hex,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return claims


def _sign(claims, key=KEY, alg="HS256"):
    return jwt.encode(claims, key, algorithm=alg)


def test_15_1_intranet_token_accepted():
    claims = auth.verify_widget_intranet_token(_sign(_intranet()), KEY, CHANNEL)
    assert claims.email == "ayse@example.test"
    assert claims.ttl_s > 0 and claims.jti


OTHER_KEY = "another-dummy-key-0123456789-0123456789"


# Built when the test runs (not at collection): a long suite would otherwise expire every token.
@pytest.mark.parametrize(
    ("overrides", "key", "reason"),
    [
        ({}, OTHER_KEY, "signature"),
        ({"iss": str(uuid.uuid4())}, KEY, "issuer"),
        ({"aud": "ffcore-session"}, KEY, "audience"),
        ({"exp": -60, "iat": -120}, KEY, "expired"),
        ({"exp": 3600}, KEY, "lifetime"),
        ({"email": None}, KEY, "email"),
        ({"jti": None}, KEY, "claims"),
        ({"iat": 600, "exp": 700}, KEY, "iat"),
    ],
)
def test_15_1_intranet_token_refused(overrides, key, reason):
    now = int(time.time())
    relative = {k: now + v for k, v in overrides.items() if k in ("iat", "exp")}
    claims = _intranet(**{**overrides, **relative})
    with pytest.raises(auth.WidgetTokenRefused) as refused:
        auth.verify_widget_intranet_token(_sign(claims, key), KEY, CHANNEL)
    assert refused.value.reason.startswith("widget_token_"), refused.value.reason
    assert reason in refused.value.reason


def test_15_1_intranet_token_alg_none_and_rs_refused():
    unsigned = jwt.encode(_intranet(), None, algorithm="none")
    with pytest.raises(auth.WidgetTokenRefused) as refused:
        auth.verify_widget_intranet_token(unsigned, KEY, CHANNEL)
    assert refused.value.reason == "widget_token_alg_refused"
    header_hs512 = jwt.encode(_intranet(), KEY + "x" * 40, algorithm="HS512")
    with pytest.raises(auth.WidgetTokenRefused):
        auth.verify_widget_intranet_token(header_hs512, KEY, CHANNEL)


def test_15_1_intranet_token_garbage_refused():
    with pytest.raises(auth.WidgetTokenRefused) as refused:
        auth.verify_widget_intranet_token("not-a-jwt", KEY, CHANNEL)
    assert refused.value.reason == "widget_token_malformed"


def test_15_1_session_token_roundtrip(settings):
    pid = str(uuid.uuid4())
    token = auth.issue_widget_session_token("u-1", 3, CHANNEL, pid, settings)
    claims = auth.verify_widget_session_token(token, settings)
    assert (claims.user_id, claims.token_version, claims.channel_id, claims.project_id) == (
        "u-1",
        3,
        CHANNEL,
        pid,
    )
    assert auth.WIDGET_SESSION_TTL_S == 900


def test_15_1_session_token_is_not_a_console_session(settings):
    pid = str(uuid.uuid4())
    widget = auth.issue_widget_session_token("u-1", 0, CHANNEL, pid, settings)
    assert auth.verify_session_token(widget, settings) is None
    console = auth.issue_session_token("u-1", 0, settings)
    assert auth.verify_widget_session_token(console, settings) is None


def test_15_1_intranet_token_is_not_a_session(settings):
    # A kurum's intranet token, even one signed with SECRET_KEY, is no widget session.
    forged = _sign(_intranet(), settings.secret_key.get_secret_value())
    assert auth.verify_widget_session_token(forged, settings) is None


def test_15_1_session_token_expired(settings):
    past = __import__("datetime").datetime.now(__import__("datetime").UTC).replace(
        microsecond=0
    ) - __import__("datetime").timedelta(seconds=auth.WIDGET_SESSION_TTL_S + 5)
    token = auth.issue_widget_session_token("u-1", 0, CHANNEL, CHANNEL, settings, now=past)
    assert auth.verify_widget_session_token(token, settings) is None


def test_15_1_actor_carries_channel():
    actor = auth.Actor(actor_type="user", actor_id="u", project_id="p", channel_id=CHANNEL)
    assert actor.channel_id == CHANNEL and not actor.may_impersonate
