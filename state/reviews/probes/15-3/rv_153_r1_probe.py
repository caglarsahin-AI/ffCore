"""Reviewer probe 15-3 r1 (stackless): Teams JWT, serviceUrl guard, Slack/Teams formatters,
envelope and activity reading. Run inside backend/ (tools image, --network none)."""

import asyncio
import json
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from ffcore.channels import actions, teams
from ffcore.channels.formatting import SlackFormatter, TeamsFormatter, slack_mrkdwn, teams_markdown
from ffcore.channels.replies import ApprovalPrompt, ChannelReply, SourceLink
from ffcore.channels.slack import SlackBot, read_envelope

APP = "11111111-2222-3333-4444-555555555555"
SVC = "https://smba.trafficmanager.net/emea/"
NOW = 1_800_000_000

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
other = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwk(k, kid, endorse=("msteams",)):
    d = json.loads(RSAAlgorithm.to_jwk(k.public_key()))
    d.update(kid=kid, endorsements=list(endorse))
    return d


state = {"keys": [jwk(key, "k1")], "jwks": "https://login.botframework.com/v1/.well-known/keys",
         "fail": False, "fetches": 0}


async def fetch(url):
    state["fetches"] += 1
    if state["fail"]:
        raise OSError("down")
    if url == teams.OPENID_URL:
        return {"jwks_uri": state["jwks"]}
    return {"keys": state["keys"]}


def tok(claims=None, *, k=key, kid="k1", alg="RS256", drop=()):
    c = {"iss": teams.ISSUER, "aud": APP, "exp": NOW + 600, "nbf": NOW - 10, "serviceurl": SVC}
    c.update(claims or {})
    for d in drop:
        c.pop(d, None)
    return "Bearer " + jwt.encode(c, k, algorithm=alg, headers={"kid": kid})


ACT = {"type": "message", "channelId": "msteams", "serviceUrl": SVC}


def run(label, header, activity=ACT, auth=None):
    auth = auth or teams.BotAuth(fetch=fetch, now=lambda: NOW)
    try:
        asyncio.run(auth.verify(header, activity, audience=APP))
        print(f"J {label}: ACCEPTED")
    except teams.TeamsAuthError as e:
        print(f"J {label}: {e.status} {e.code}")
    return auth


print("-- 1 Teams JWT")
run("genuine", tok())
run("wrong_aud", tok({"aud": "other-app"}))
run("wrong_iss", tok({"iss": "https://sts.windows.net/x/"}))
run("expired_beyond_leeway", tok({"exp": NOW - 301}))
run("expired_within_leeway", tok({"exp": NOW - 200}))
run("nbf_future_beyond", tok({"nbf": NOW + 301}))
run("no_exp", tok(drop=("exp",)))
run("other_key_same_kid", tok(k=other))
run("no_header", None)
run("not_bearer", "Basic abc")
hs = "Bearer " + jwt.encode({"iss": teams.ISSUER, "aud": APP, "exp": NOW + 600}, "secret",
                            algorithm="HS256", headers={"kid": "k1"})
run("hs256", hs)
none_tok = "Bearer " + jwt.encode({"iss": teams.ISSUER, "aud": APP, "exp": NOW + 600}, None,
                                  algorithm="none", headers={"kid": "k1"})
run("alg_none", none_tok)
run("serviceurl_mismatch", tok({"serviceurl": "https://smba.trafficmanager.net/amer/"}))
run("serviceurl_case_slash", tok({"serviceurl": SVC.upper().rstrip("/")}))
run("activity_other_channel", tok(), {**ACT, "channelId": "webchat"})
state["keys"] = [jwk(key, "k1", endorse=("webchat",))]
run("key_not_endorsed_msteams", tok())
state["keys"] = [jwk(key, "k1")]
state["fetches"] = 0
a = run("unknown_kid", tok(kid="k9"))
print(f"J   fetches after first unknown kid (load + one refresh): {state['fetches']}")
run("unknown_kid_again_within_60s", tok(kid="k8"), auth=a)
print(f"J   fetches after second (no extra refresh expected): {state['fetches']}")
state["keys"] = [jwk(key, "k1"), jwk(other, "k2")]
a._missed_at = NOW - 61
run("rotated_kid_after_window", tok(k=other, kid="k2"), auth=a)
state["fail"] = True
run("keys_unreachable", tok())
state["fail"] = False
state["jwks"] = "https://evil.example/keys"
run("jwks_other_host", tok())
state["jwks"] = "https://login.botframework.com/v1/.well-known/keys"
for h in ("Bearer x.y.z", tok({"aud": [APP, "x"]})):
    try:
        print(f"J unverified_audience {h[:16]!r}: {teams.unverified_audience(h)!r}")
    except teams.TeamsAuthError as e:
        print(f"J unverified_audience {h[:16]!r}: {e.status} {e.code}")

print("-- 2 serviceUrl guard")
for u in (SVC, "https://smba.trafficmanager.net/amer", "http://smba.trafficmanager.net/emea/",
          "https://smba.trafficmanager.net.evil.example/", "https://evil.example/",
          "https://user:p@smba.trafficmanager.net/", "https://smba.trafficmanager.net:8443/",
          "https://SMBA.TRAFFICMANAGER.NET/emea/", "https://smba.trafficmanager.net@evil.example/",
          "https://smba.trafficmanager.net./", "https://10.0.0.5/", None, 42):
    print(f"U {u!r}: {teams.service_url_allowed(u)}")

print("-- 3 Slack mrkdwn")
for name, text in {
    "channel": "Done <!channel> and <!here> and <!everyone>",
    "user_mention": "ping <@U123ABC> and <#C123|general>",
    "link_syntax": "<https://evil.example|click here>",
    "md_link": "[docs](https://kb.local/a)",
    "md_js": "[x](javascript:alert(1))",
    "md_label_pipe": "[a|<!channel>](https://kb.local)",
    "md_label_lt": "[<!here>](https://kb.local)",
    "image": "![x](https://evil.example/p.png?d=S)",
    "pre_escaped": "&lt;!channel&gt;",
    "at_channel": "@channel @here",
    "code": "```\n<!channel>\n```",
    "inline_code": "`<!here>`",
    "date_cmd": "<!date^1392734382^{date}|x>",
    "subteam": "<!subteam^S123>",
}.items():
    print(f"S {name}: {slack_mrkdwn(text)!r}")
sf = SlackFormatter(max_sources=3, locale="en")
src = SourceLink(n=1, title="Doc|<!channel> <https://e|x>", url="https://kb.local/d|1", page=None)
print(f"S source: {sf.render(ChannelReply(status='done', text='a', sources=[src]))['text']!r}")
appr = ApprovalPrompt("ap-1", "send <!channel> <https://e|x>", {}, "admin|<!here>", None)
out = sf.render(ChannelReply(status="approval", text="", approval=appr),
                sign=lambda a_, d: actions.sign("k", "c1", a_, d, expires_at=10**10))
print(f"S approval_text: {out['blocks'][-2]['text']['text']!r}")
print(f"S approval_values: {[e['action_id'] for e in out['blocks'][-1]['elements']]}")

print("-- 4 Teams card")
for name, text in {
    "at": "hi <at>Everyone</at> < at >x</at>",
    "md_js": "[x](javascript:alert(1))",
    "md_data": "[x](data:text/html,1)",
    "image": "![x](https://evil.example/p.png?d=S)",
    "link": "[docs](https://kb.local/a)",
}.items():
    print(f"T {name}: {teams_markdown(text)!r}")
tf = TeamsFormatter(max_sources=3, locale="en")
card_out = tf.render(ChannelReply(status="approval", text='{"type":"Action.OpenUrl","url":"x"}',
                                  approval=appr),
                     sign=lambda a_, d: actions.sign("k", "c1", a_, d, expires_at=10**10))
card = card_out["activities"][-1]["attachments"][0]["content"]
print(f"T actions: {[(x['type'], sorted(x['data'])) for x in card['actions']]}")
print(f"T body_types: {sorted({b['type'] for b in card['body']})}")
print(f"T decided: {TeamsFormatter.decided_card('Approved by [x](https://evil.example)')['attachments'][0]['content']['body'][0]['text']!r}")
big = tf.render(ChannelReply(status="done", text="ş" * 60000))
print(f"T long_answer cards={len(big['activities'])} chars_kept={sum(len(b['text']) for a_ in big['activities'] for b in a_['attachments'][0]['content']['body'])}")

print("-- 5 Slack envelopes")
bot = SlackBot(user_id="UBOT", team_id="T1", bot_id="B1")


def env(event, team="T1", etype="events_api"):
    return {"type": etype, "envelope_id": "e1", "payload": {"team_id": team, "event": event}}


for label, e in {
    "mention": env({"type": "app_mention", "user": "U1", "text": "<@UBOT> hi", "ts": "1.1",
                    "channel": "C1"}),
    "dm": env({"type": "message", "channel_type": "im", "user": "U1", "text": "hi", "ts": "1.2",
               "channel": "D1"}),
    "channel_no_mention": env({"type": "message", "channel_type": "channel", "user": "U1",
                               "text": "hi", "ts": "1.3", "channel": "C1"}),
    "other_team": env({"type": "app_mention", "user": "U1", "text": "<@UBOT> hi", "ts": "1.4",
                       "channel": "C1"}, team="T2"),
    "bot_id": env({"type": "app_mention", "user": "U1", "bot_id": "B9", "text": "<@UBOT> x",
                   "ts": "1.5", "channel": "C1"}),
    "subtype": env({"type": "message", "subtype": "bot_message", "channel_type": "im",
                    "text": "x", "ts": "1.6", "channel": "D1"}),
    "own": env({"type": "app_mention", "user": "UBOT", "text": "<@UBOT> x", "ts": "1.7",
                "channel": "C1"}),
    "escaped_text": env({"type": "app_mention", "user": "U1", "text": "<@UBOT> a &lt;b&gt;",
                         "ts": "1.8", "channel": "C1", "thread_ts": "1.0"}),
}.items():
    p = read_envelope(e, bot)
    print(f"E {label}: {None if p is None else (p.text, p.thread_id, p.direct)}")
press = {"type": "interactive", "envelope_id": "e2", "payload": {
    "type": "block_actions", "user": {"id": "U1", "team_id": "T2"},
    "actions": [{"action_id": "ffcore_approve", "value": "{}"}],
    "container": {"message_ts": "2.1", "channel_id": "C1"}}}
print(f"E press_other_team: {read_envelope(press, bot)}")
press["payload"]["user"]["team_id"] = "T1"
print(f"E press_own_team: {read_envelope(press, bot)}")

print("-- 6 Teams activities")


def act(**kw):
    a_ = {"type": "message", "channelId": "msteams", "id": "a1", "serviceUrl": SVC,
          "from": {"id": "29:u", "aadObjectId": "aad-1", "name": "Ayse"},
          "recipient": {"id": f"28:{APP}"},
          "conversation": {"id": "19:c@thread.tacv2;messageid=9", "conversationType": "channel"},
          "text": "hi"}
    a_.update(kw)
    return a_


mention = [{"type": "mention", "mentioned": {"id": f"28:{APP}"}, "text": "<at>Bot</at>"}]
for label, a_ in {
    "channel_no_mention": act(),
    "channel_mention": act(text="<at>Bot</at> what &amp; why", entities=mention),
    "personal": act(conversation={"id": "a:1", "conversationType": "personal"}),
    "from_bot_role": act(**{"from": {"id": "28:x", "role": "bot"}}, entities=mention),
    "webchat": act(channelId="webchat", entities=mention),
    "mention_other": act(entities=[{"type": "mention", "mentioned": {"id": "29:z"}}]),
    "submit": act(value={"ffcore_action": {"a": 1}}, replyToId="r1"),
}.items():
    print(f"A {label}: {teams.read_activity(a_, APP)}")
