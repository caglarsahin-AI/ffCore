"""15-3 r3 (K-153-0012, review state/reviews/15-3-r2.md NOTE-1): the Teams endpoint's body rules
proven on the stream itself, without a stack.

- `_body` reads a chunked body (no Content-Length) up to the limit and stops at the first chunk
  past it (413 path), never reading on.
- The endpoint refuses an anonymous call (no token, or a token for no channel) without touching
  the body: the request's `receive` fails the test if it is ever called. (Against the r1 code,
  which parsed the JSON body first, this test is red; against r2 it is green.)
"""

import anyio
import pytest
from starlette.requests import Request

from ffcore.api import channel_teams
from ffcore.channels import service


def _request(chunks: list[bytes], *, headers=None, explode=False) -> tuple[Request, list[int]]:
    calls: list[int] = []
    pending = list(chunks)

    async def receive():
        if explode:
            raise AssertionError("the body was read")
        calls.append(1)
        chunk = pending.pop(0) if pending else b""
        return {"type": "http.request", "body": chunk, "more_body": bool(pending)}

    scope = {
        "type": "http",
        "method": "POST",
        "path": channel_teams.PATH,
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "client": ("203.0.113.9", 4321),
        "query_string": b"",
    }
    return Request(scope, receive), calls


def test_15_3_r3_body_reads_a_chunked_stream_up_to_the_limit():
    request, calls = _request([b"a" * 4, b"b" * 4, b"c" * 2])
    assert anyio.run(channel_teams._body, request, 10) == b"aaaabbbbcc"
    assert len(calls) == 3


def test_15_3_r3_body_stops_at_the_first_chunk_past_the_limit():
    request, calls = _request([b"a" * 6, b"b" * 6, b"c" * 6, b"d" * 6])
    with pytest.raises(channel_teams._TooLarge):
        anyio.run(channel_teams._body, request, 10)
    assert len(calls) == 2  # the third and fourth chunks were never read


def test_15_3_r3_declared_length_past_the_limit_reads_nothing():
    request, calls = _request([b"a" * 20], headers={"Content-Length": "20"})
    with pytest.raises(channel_teams._TooLarge):
        anyio.run(channel_teams._body, request, 10)
    assert calls == []


class NoChannel:
    async def scalar(self, statement):
        return None


@pytest.mark.parametrize(
    ("headers", "code"),
    [
        ({}, "teams_token_missing"),
        ({"Authorization": "Bearer not.a.jwt"}, "teams_token_invalid"),
    ],
)
def test_15_3_r3_anonymous_call_is_refused_without_reading_the_body(
    settings, monkeypatch, headers, code
):
    refusals: list[str] = []

    async def count_hit(*args, **kwargs):
        return True

    async def record_refusal(action, **kwargs):
        refusals.append(action)

    monkeypatch.setattr(service, "count_hit", count_hit)
    monkeypatch.setattr(service, "record_refusal", record_refusal)
    request, _ = _request([b"{}"], headers=headers, explode=True)
    response = anyio.run(
        lambda: channel_teams.teams_messages(request, NoChannel(), settings, None, None, None, None)
    )
    assert response.status_code == 401
    assert refusals == [f"channel.{code}"]


def test_15_3_r3_unknown_bot_is_refused_without_reading_the_body(settings, monkeypatch):
    import jwt

    refusals: list[str] = []

    async def count_hit(*args, **kwargs):
        return True

    async def record_refusal(action, **kwargs):
        refusals.append(action)

    monkeypatch.setattr(service, "count_hit", count_hit)
    monkeypatch.setattr(service, "record_refusal", record_refusal)
    token = jwt.encode({"aud": "no-such-bot", "exp": 4_000_000_000}, "k" * 32, algorithm="HS256")
    request, _ = _request([b"{}"], headers={"Authorization": f"Bearer {token}"}, explode=True)
    response = anyio.run(
        lambda: channel_teams.teams_messages(request, NoChannel(), settings, None, None, None, None)
    )
    assert response.status_code == 401
    assert refusals == ["channel.teams_bot_unknown"]
