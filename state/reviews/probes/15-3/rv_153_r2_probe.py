"""Reviewer probe 15-3 r2 (stackless): Teams endpoint order (header before body), streaming body
cap, anonymous refusal counting, decided card escape. Run inside backend/ (tools image,
--network none)."""

import asyncio
import json

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.requests import Request

from ffcore.api import channel_teams as ct
from ffcore.channels import service
from ffcore.channels.formatting import TeamsFormatter
from ffcore.channels.teams import ISSUER, BotAuth
from ffcore.core.config import Settings
from ffcore.core.errors import ApiError

APP = "11111111-2222-3333-4444-555555555555"
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def tok(aud=APP):
    return "Bearer " + jwt.encode(
        {"iss": ISSUER, "aud": aud, "exp": 4_000_000_000}, key, algorithm="RS256",
        headers={"kid": "k1"},
    )


class Body:
    """ASGI receive: n chunks of `size` bytes, counting how many were pulled."""

    def __init__(self, n, size, *, forbid=False):
        self.n, self.size, self.pulled, self.forbid = n, size, 0, forbid

    async def __call__(self):
        if self.forbid:
            raise AssertionError("body read")
        self.pulled += 1
        more = self.pulled < self.n
        return {"type": "http.request", "body": b"x" * self.size, "more_body": more}


def req(receive, header=None, length=None, ip="203.0.113.7"):
    headers = []
    if header:
        headers.append((b"authorization", header.encode()))
    if length is not None:
        headers.append((b"content-length", str(length).encode()))
    scope = {"type": "http", "method": "POST", "path": ct.PATH, "headers": headers,
             "client": (ip, 5555), "query_string": b""}
    return Request(scope, receive)


print("-- 1 streaming cap")
for label, n, size, length in (
    ("chunked 100x64KB (6.4MB), no length", 100, 65536, None),
    ("declared 10MB length", 100, 65536, 10_000_000),
    ("chunked 4x64KB = limit exactly", 4, 65536, None),
    ("chunked 5x64KB just above", 5, 65536, None),
):
    b = Body(n, size)
    try:
        raw = asyncio.run(ct._body(req(b, length=length), 262144))
        print(f"B {label}: read {len(raw)} bytes, chunks pulled {b.pulled}")
    except ct._TooLarge:
        print(f"B {label}: 413, chunks pulled {b.pulled} of {n}")

print("-- 2 order in teams_messages (fake session, counter and audit)")
rows, hits = [], {}


async def fake_record(action, **kw):
    rows.append((action, kw.get("after")))


async def fake_count(settings, bucket, limit, **kw):
    hits[bucket] = hits.get(bucket, 0) + 1
    return hits[bucket] <= limit


service.record_refusal = fake_record
service.count_hit = fake_count


class Chan:
    id = "c-1"
    project_id = "p-1"
    config = {"app_id": APP}


class Sess:
    def __init__(self, found):
        self.found = found

    async def scalar(self, q):
        return self.found

    def expunge(self, o):
        pass


fetches = []


async def fetch(url):
    fetches.append(url)
    raise OSError("no network in probe")


settings = Settings.model_construct()  # defaults only; counter and audit are faked


def call(r, found=None):
    resp = asyncio.run(ct.teams_messages(
        request=r, session=Sess(found), settings=settings, queue=None, spawn=None,
        auth=BotAuth(fetch=fetch), api_for=None))
    return resp.status_code, json.loads(resp.body)["error"]["code"]


for label, header, found in (
    ("no header", None, None),
    ("garbage token", "Bearer x.y.z", None),
    ("unknown bot", tok(aud="99999999-0000-0000-0000-000000000000"), None),
):
    b = Body(100, 65536, forbid=True)
    try:
        print(f"O {label}: {call(req(b, header=header, length=6_553_600), found)} body_read=False")
    except AssertionError:
        print(f"O {label}: body_read=True")
b = Body(100, 65536)
print(f"O known bot, 6.4MB chunked: {call(req(b, header=tok()), Chan())} chunks pulled {b.pulled}"
      f", key fetches {len(fetches)}")
print(f"O audit rows for 4 anonymous refusals from one address: {len(rows)}; "
      f"counter {hits}")
rows.clear()
hits.clear()
for i in range(3):
    call(req(Body(1, 10, forbid=True), ip=f"198.51.100.{i}"))
print(f"O three addresses: rows {len(rows)} (one per address and minute)")
rows.clear()


async def down(*a, **k):
    raise ApiError(503, "api_error", "backend_unavailable", "x")


service.count_hit = down
call(req(Body(1, 10, forbid=True)))
print(f"O counter down: rows {len(rows)} (written, not dropped)")

print("-- 3 decided card")
for name in ("[x](https://evil.example)", "**bold** <at>Everyone</at>", "a_b*c`d"):
    card = TeamsFormatter.decided_card(f"Approved by {name}.")
    print(f"T {name!r}: {card['attachments'][0]['content']['body'][0]['text']!r}")

print("-- 4 dedupe key")
import inspect  # noqa: E402

src = inspect.getsource(ct._first_time) + inspect.getsource(ct.teams_messages)
print(f"K key parts: {'conversation' in inspect.getsource(ct._first_time)} (conversation id in key)")
print(f"K call: {[ln.strip() for ln in src.splitlines() if '_first_time(settings' in ln]}")
