"""Reviewer probe 15-2 r1 (stackless): formatter output, signed buttons, post reading, WS TLS name.

Run inside backend/ (tools image, --network none). One line per case.
"""

import inspect
import json

from ffcore.channels import actions
from ffcore.channels.formatting import MattermostFormatter
from ffcore.channels.mattermost import BotIdentity, read_post
from ffcore.channels.replies import ApprovalPrompt, ChannelReply, SourceLink

print("-- 1 formatter: model text and names go into Mattermost Markdown as written")
f = MattermostFormatter(max_sources=3, locale="en")
cases = {
    "channel_mention": "Done. @channel please look",
    "all_here": "@all @here urgent",
    "image": "Summary ![x](https://attacker.example/p.png?d=SECRET-ROW)",
    "link": "[click](https://attacker.example/login)",
}
for name, text in cases.items():
    out = f.render(ChannelReply(status="done", text=text))
    print(f"F {name}: {out['message']!r}")
src = SourceLink(n=1, title="Doc](https://attacker.example) x [", url="https://kb.local/d/1", page=None)
print(f"F source_title: {f.render(ChannelReply(status='done', text='a', sources=[src]))['message']!r}")
many = [SourceLink(n=i, title=f"d{i}", url=None, page=None) for i in range(1, 7)]
msg = f.render(ChannelReply(status="done", text="a", sources=many))["message"]
print(f"F sources_shown: {msg.count(chr(10) + '4.') == 0 and msg.count('d3') == 1}")
appr = ApprovalPrompt("ap-1", "send_mail @channel", {"to": "x"}, "admin", None)
out = f.render(
    ChannelReply(status="approval", text="", approval=appr),
    action_url="https://ff.local/api/v1/channels/c1/mattermost/actions",
    sign=lambda a, d: actions.sign("k", "c1", a, d, expires_at=10**10),
)
att = out["props"]["attachments"][0]
print(f"F approval_title: {att['title']!r}; buttons={[a['integration']['context']['decision'] for a in att['actions']]}")

print("-- 2 signed buttons")
key, ch = "dummy-not-secret-key", "chan-1"
good = actions.sign(key, ch, "ap-1", "approved", expires_at=2000)


def v(label, ctx, *, k=key, c=ch, now=1000):
    try:
        print(f"S {label}: OK {actions.verify(k, c, ctx, now=now)}")
    except actions.ActionRefused as e:
        print(f"S {label}: REFUSED {e.code}")


v("genuine", good)
v("decision_flipped", {**good, "decision": "rejected"})
v("approval_swapped", {**good, "approval_id": "ap-2"})
v("exp_extended", {**good, "exp": 9999})
v("other_channel", good, c="chan-2")
v("rotated_key", good, k="other-key")
v("expired", good, now=2001)
v("no_sig", {k_: v_ for k_, v_ in good.items() if k_ != "sig"})
v("not_dict", "x")
v("exp_text", {**good, "exp": "abc"})
v("sig_upper", {**good, "sig": good["sig"].upper()})
try:
    actions.sign(key, ch, "ap-1", "maybe", expires_at=1)
except actions.ActionRefused as e:
    print(f"S sign_bad_decision: REFUSED {e.code}")

print("-- 3 reading posts")
bot = BotIdentity(user_id="bot1", username="asistan")


def ev(message, *, ctype="O", user="u1", root="", ptype="", props=None):
    post = {"id": "p1", "user_id": user, "channel_id": "c1", "root_id": root, "message": message,
            "type": ptype, "props": props or {}}
    return {"event": "posted", "data": {"post": json.dumps(post), "channel_type": ctype}}


for label, e in {
    "dm": ev("hello", ctype="D"),
    "mention": ev("@asistan what is X"),
    "mention_comma": ev("@asistan, what is X"),
    "mention_colon": ev("hey @asistan: X?"),
    "no_mention": ev("what is X"),
    "own_post": ev("@asistan x", user="bot1"),
    "system_post": ev("@asistan x", ptype="system_join_channel"),
    "webhook_post": ev("@asistan x", props={"from_webhook": "true"}),
    "other_bot": ev("@asistan x", props={"from_bot": "true"}),
    "reply_in_thread": ev("@asistan more", root="r9"),
    "group_dm_no_mention": ev("hi", ctype="G"),
}.items():
    p = read_post(e, bot)
    print(f"P {label}: {None if p is None else (p.text, p.thread_id, p.direct)}")

print("-- 4 websockets: TLS name when the socket dials the checked address")
import websockets.asyncio.client as wc  # noqa: E402

src = inspect.getsource(wc)
print(f"W server_hostname set from the URI: {'server_hostname' in src}")
for line in src.splitlines():
    if "server_hostname" in line:
        print(f"W   {line.strip()[:120]}")
