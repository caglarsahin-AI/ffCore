"""15-3 r2: the review's findings on the real app (K-153-0008; review state/reviews/15-3-r1.md).

MAJOR-1: the internet-facing Teams endpoint checks the Authorization header and its audience
before it reads the body, reads at most CHANNEL_TEAMS_MAX_ACTIVITY_BYTES of it (413 before any
token check), and an anonymous caller's refusals are counted per address and window: one audit
row per window, not one per request. NOTE-4: a redelivered Teams activity is answered once.
MINOR-1: a Slack app (its bot) belongs to one channel, and the team id typed in must be the
app's own (auth.test). NOTE-5: two simultaneous creations of the same app: one wins, one 409.
"""

import threading
import uuid

from ffcore.api import channel_teams
from ffcore.channels import slack
from ffcore.channels.slack import SlackBot, SlackError
from ffcore.channels.teams import BotAuth
from tests.integration.runs_fixtures import *  # noqa: F403 - fixtures
from tests.integration.test_15_3_slack import (  # noqa: F401 - fixtures
    APP_TOKEN,
    BOT_TOKEN,
    TEAM,
    sl,
)
from tests.integration.test_15_3_slack import _clean_counters as _clean  # noqa: F401
from tests.integration.test_15_3_teams import (  # noqa: F401 - fixtures
    TENANT,
    _activity,
    _fetch,
    _p,
    _send,
    _token,
    tm,
)


def _audit_count(pg, action: str) -> int:
    return pg.execute("SELECT count(*) FROM audit_events WHERE action = %s", (action,)).fetchone()[
        0
    ]


# --- MAJOR-1: the Teams endpoint before the body ----------------------------------------------


class CountingFetch:
    def __init__(self):
        self.calls: list[str] = []

    async def __call__(self, url):
        self.calls.append(url)
        return await _fetch(url)


def test_15_3_r2_large_activity_is_413_before_any_token_check(tm, app):  # noqa: F811 - the imported fixture
    t = tm
    fetch = CountingFetch()
    app.dependency_overrides[channel_teams.bot_auth_dependency] = lambda: BotAuth(fetch=fetch)
    big = _activity(t["app_id"], t["asker"], "x" * 300_000)
    response = _send(t, big)
    assert response.status_code == 413, response.text
    assert response.json()["error"]["code"] == "teams_activity_too_large"
    assert fetch.calls == []  # Microsoft's keys were not even fetched
    assert not t["spawned"] and not t["fake"].sent


def test_15_3_r2_header_is_checked_before_the_body(tm, app):  # noqa: F811 - the imported fixture
    t = tm
    fetch = CountingFetch()
    app.dependency_overrides[channel_teams.bot_auth_dependency] = lambda: BotAuth(fetch=fetch)
    big = _activity(t["app_id"], t["asker"], "x" * 300_000)
    response = _send(t, big, headers={})
    assert response.status_code == 401  # not 413: nothing of the body was read
    assert response.json()["error"]["code"] == "teams_token_missing"
    response = _send(t, big, token=_token(str(uuid.uuid4())))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "teams_bot_unknown"
    assert fetch.calls == []


def test_15_3_r2_anonymous_refusals_are_counted_not_one_row_each(tm):  # noqa: F811 - the imported fixture
    t = tm
    actions = ("channel.teams_token_missing", "channel.teams_bot_unknown")
    before = sum(_audit_count(t["pg"], a) for a in actions)
    for _ in range(4):
        assert _send(t, _activity(t["app_id"], t["asker"], "x"), headers={}).status_code == 401
    for _ in range(4):
        response = _send(
            t, _activity(t["app_id"], t["asker"], "x"), token=_token(str(uuid.uuid4()))
        )
        assert response.status_code == 401
    after = sum(_audit_count(t["pg"], a) for a in actions)
    assert after - before == 1  # one row for the address's window; the rest only counted
    row = (
        t["pg"]
        .execute(
            "SELECT after FROM audit_events WHERE action = ANY(%s) ORDER BY ts DESC LIMIT 1",
            (list(actions),),
        )
        .fetchone()
    )
    assert row[0]["kind"] == "teams" and row[0]["window_s"] > 0


def test_15_3_r2_refusals_of_a_known_channel_stay_one_row_each(tm):  # noqa: F811 - the imported fixture
    """A token for an existing bot that fails its check is not anonymous noise: each is a row."""
    t = tm
    before = _audit_count(t["pg"], "channel.teams_token_invalid")
    for _ in range(3):
        stale = _token(t["app_id"], exp=1)
        assert _send(t, _activity(t["app_id"], t["asker"], "x"), token=stale).status_code == 401
    assert _audit_count(t["pg"], "channel.teams_token_invalid") - before == 3


# --- NOTE-4: a redelivered activity -----------------------------------------------------------


def test_15_3_r2_redelivered_activity_is_answered_once(tm):  # noqa: F811 - the imported fixture
    t = tm
    activity = _activity(t["app_id"], t["asker"], "Fesih süresi nedir?")
    first = _send(t, activity)
    second = _send(t, activity)
    assert first.status_code == 200 and second.status_code == 200
    assert len(t["spawned"]) == 1
    for work in t["spawned"]:
        work.close()  # not run: only the count matters here
    t["spawned"].clear()


def test_15_3_r3_same_activity_id_in_two_conversations_is_answered_twice(tm):  # noqa: F811 - the imported fixture
    """r3 (r2 review MINOR-1): an activity id is unique only within its conversation; two
    questions from two chats with the same id are both questions, not one redelivery."""
    t = tm
    first = _activity(t["app_id"], t["asker"], "Fesih süresi nedir?", conversation="a:chat-1")
    second = _activity(t["app_id"], t["analyst"], "İhbar süresi?", conversation="a:chat-2")
    second["id"] = first["id"]
    assert _send(t, first).status_code == 200
    assert _send(t, second).status_code == 200
    assert len(t["spawned"]) == 2
    for work in t["spawned"]:
        work.close()
    t["spawned"].clear()


# --- MINOR-1: one Slack app, its own team -----------------------------------------------------


def _slack_body(**over):
    body = {
        "kind": "slack",
        "name": f"sl-{uuid.uuid4().hex[:6]}",
        "agent_key": "asistan",
        "team_id": TEAM,
        "bot_token": BOT_TOKEN,
        "app_token": APP_TOKEN,
    }
    body.update(over)
    return body


def test_15_3_r2_slack_app_belongs_to_one_channel(sl):  # noqa: F811 - the imported fixture
    s = sl
    stored = (
        s["pg"]
        .execute("SELECT config->>'bot_id' FROM channels WHERE id = %s", (s["channel_id"],))
        .fetchone()
    )
    assert stored[0] == s["bot_id"]
    again = s["admin"].post(_p(s["project_id"], "/channels"), json=_slack_body())
    assert again.status_code == 409, again.text
    assert again.json()["error"]["code"] == "channel_slack_app_taken"


def test_15_3_r2_slack_team_must_be_the_apps_own(sl, monkeypatch):  # noqa: F811 - the imported fixture
    s = sl

    async def elsewhere(self):
        return SlackBot(user_id="UOTHER", team_id="T0OTHER", bot_id="BOTHER")

    monkeypatch.setattr(slack.WebApi, "me", elsewhere)
    created = s["admin"].post(_p(s["project_id"], "/channels"), json=_slack_body())
    assert created.status_code == 422, created.text
    assert created.json()["error"]["code"] == "channel_slack_team_mismatch"
    patched = s["admin"].patch(
        _p(s["project_id"], f"/channels/{s['channel_id']}"), json={"bot_token": "dummy-other"}
    )
    assert patched.status_code == 422
    assert patched.json()["error"]["code"] == "channel_slack_team_mismatch"


def test_15_3_r2_slack_tokens_that_slack_refuses_are_refused(sl, monkeypatch):  # noqa: F811 - the imported fixture
    s = sl

    async def refused(self):
        raise SlackError("slack_token_invalid")

    monkeypatch.setattr(slack.WebApi, "me", refused)
    created = s["admin"].post(_p(s["project_id"], "/channels"), json=_slack_body())
    assert created.status_code == 422
    assert created.json()["error"]["code"] == "slack_token_invalid"


# --- NOTE-5: two creations at once ------------------------------------------------------------


def test_15_3_r2_same_teams_app_created_twice_at_once(tm):  # noqa: F811 - the imported fixture
    t = tm
    app_id = str(uuid.uuid4())
    statuses: list[int] = []
    gate = threading.Barrier(2)

    clients = [t["client_factory"](t["admin_email"]) for _ in range(2)]

    def create(n):
        client = clients[n]
        gate.wait()
        response = client.post(
            _p(t["project_id"], "/channels"),
            json={
                "kind": "teams",
                "name": f"Teams-{n}-{uuid.uuid4().hex[:4]}",
                "agent_key": "asistan",
                "app_id": app_id,
                "tenant_id": TENANT,
                "app_password": "dummy-teams-app-password",
            },
        )
        statuses.append(response.status_code)

    threads = [threading.Thread(target=create, args=(n,)) for n in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(statuses) == [201, 409]
    count = (
        t["pg"]
        .execute(
            "SELECT count(*) FROM channels WHERE kind = 'teams' AND deleted_at IS NULL "
            "AND config->>'app_id' = %s",
            (app_id,),
        )
        .fetchone()[0]
    )
    assert count == 1
