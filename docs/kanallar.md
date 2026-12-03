# Channels (package 15)

A channel is a place where people reach an agent outside the console: an intranet page,
Mattermost, Slack and Microsoft Teams. A channel is a **user surface**, not a tool (handbook
TERMINOLOGY): it takes a question, maps the person to their platform account, starts an ordinary
run of the agent and shows the answer. The person's role and access mode come from their project
membership, exactly as in the chat (`docs/chat.md`).

| Slice | What | Profiles |
|---|---|---|
| 15-1 | shared tables, **web widget**, its token exchange, Channels screen | `llmaas`, `airgap` |
| 15-2 | **Mattermost**, the reply collector, the format translator, in-channel approval buttons, `channel_threads`, the agent wizard's Channels tab | `llmaas`, `airgap` |
| 15-3 | **Slack** (Socket Mode) and **Microsoft Teams** (Bot Framework), one flow for every chat channel (adapters), mrkdwn and Adaptive Card translators | `llmaas` only |

In `airgap` Slack and Teams stay unavailable (the screen lists them disabled with the reason).

## Web widget

One `<script>` tag on an intranet page adds a chat button. The chat opens in an iframe served
by FFCore itself, so the page loads nothing from any other address (no CDN; works in `airgap`
with no outbound traffic). The widget uses the same run path as the chat: the same answer, the
same source cards, tool cards, approvals and questions (plan/15 acceptance 1). Its runs carry
`channel=widget` (runs list filter, audit, the channel's last-24-hours count).

### Set it up

1. **Console → Operate → Channels → Add channel** (project admin). Kind *Web widget*, a name,
   the answering agent (a published, non-external agent of the project), the **allowed
   origins** (the exact addresses of the pages that embed it), an optional greeting and the
   per-minute limit.
2. Copy the **signing key** shown after saving. It is shown **once**; the screen never shows it
   again (rotate it to get a new one). Keep it as a secret on the intranet server only.
3. Put the embed code from the channel's *Details* on the intranet page:

   ```html
   <script src="https://ffcore.example.internal/widget/ffcore-widget.js"
           data-channel="<channel id>" data-lang="tr" async></script>
   <script>
     window.FFCoreWidget = {
       getToken: () => fetch("/ffcore-widget-token", { credentials: "include" }).then((r) => r.text()),
     };
   </script>
   ```

   `data-lang` is `en` or `tr`; `data-theme` (`light`, `dark`, `system`) is optional.
4. Give the intranet backend one route (`/ffcore-widget-token` above) that signs a token for the
   person signed in to the intranet (next section).

### The intranet token

The widget never sees a password. The intranet, which already knows who is signed in, signs a
short-lived token with the channel's key; FFCore checks it and opens a widget session.

| Claim | Value |
|---|---|
| header `alg` | `HS256` only (`none`, `RS*`, `HS384/512` are refused) |
| `iss` | the channel id |
| `aud` | `ffcore-widget` |
| `email` | the person's e-mail address (mapped to the platform account) |
| `sub` | optional: the intranet's own user id |
| `iat`, `exp` | `exp - iat` at most **300 s** (30 s clock allowance) |
| `jti` | unique per token: a token is accepted **once** |

Python (PyJWT), placeholders only:

```python
import time, uuid, jwt

def ffcore_widget_token(email: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {"iss": "<channel id>", "aud": "ffcore-widget", "email": email,
         "iat": now, "exp": now + 120, "jti": uuid.uuid4().hex},
        "<signing key from the Channels screen>",
        algorithm="HS256",
    )
```

Node (`jsonwebtoken`), placeholders only:

```js
const jwt = require("jsonwebtoken");
const { randomUUID } = require("node:crypto");

function ffcoreWidgetToken(email) {
  return jwt.sign({ email, jti: randomUUID() }, "<signing key from the Channels screen>", {
    algorithm: "HS256", issuer: "<channel id>", audience: "ffcore-widget", expiresIn: 120,
  });
}
```

Read the key from the intranet's own secret store, never from the page. A token must be made
per request (the `jti` is single use).

### What happens when the widget opens

1. The iframe asks its page for a token (`postMessage`, to the allowed origins only); the embed
   script calls `window.FFCoreWidget.getToken()`.
2. `POST /api/v1/auth/exchange {channel_id, token}` checks the token, finds the platform account
   by e-mail (package 17's resolver; with `AUTO_PROVISION_FROM_CHANNELS=true` and a directory it
   may create the account, never otherwise), checks the project membership and answers a
   **widget session** (bearer, 15 minutes, kept in the iframe's memory only: no cookie, no
   storage). A minute before it ends the iframe asks for a new token.
3. The widget session reaches **only this channel's chat**: starting runs of the channel's agent
   (`channel=widget`), following them (stream, events, sources), answering a question, the
   feedback thumbs and approving or rejecting. Every other route answers 403 `widget_scope`
   (audited as `channel.scope_denied`). Roles still apply: a read-only member chats but cannot
   approve (07).
4. The run, approval or conversation itself must belong to the channel: a run only when it is a
   widget run of the channel's agent by the same person; an approval only through such a run;
   a conversation (read, or continued with a new question) only when it is the person's, with
   the channel's agent and at least one widget run in it. The same person's console chats, other
   agents' runs and other people's runs answer 403 `widget_scope` (audit reason
   `resource_not_in_channel`), so a leaked signing key does not open the project's runs or
   approvals.

### Allowed origins and framing

- Each origin is exact: `https://host[:port]`, no path, no wildcard. `http` is accepted only
  for a host in `ALLOWED_INTERNAL_HOSTS`. An empty list is refused.
- The widget page `/widget/<channel id>` answers `Content-Security-Policy: frame-ancestors
  <allowed origins>`; a disabled, deleted or unknown channel answers `frame-ancestors 'none'`.
  The iframe reads messages only from its parent window at an allowed origin.
- Every other console page answers `frame-ancestors 'none'` and `X-Frame-Options: DENY`: the
  console cannot be framed by any site.
- No CORS is opened: the iframe calls the API on its own origin.

### Refusals

Every refusal is an audit row (`channel.exchange`, `channel.rate_limited`,
`channel.scope_denied`) with its reason; the answer carries only the code.

| Code | Status | When |
|---|---|---|
| `widget_token_invalid` | 401 | bad signature, wrong `iss`/`aud`, expired, too long, no e-mail, other algorithm, reused `jti`, unknown channel (the reason is in the audit row) |
| `channel_identity_unmatched` | 403 | no platform account for the e-mail: the person is told, the channel lists them as unmatched, the project's admins get the `channel_identity_unmatched` alert (once per channel and hour) |
| `channel_not_member` | 403 | the account is not a member of the channel's project |
| `password_change_required` | 403 | an imported account that has not changed its temporary password (17) |
| `channel_disabled` | 403 | the channel is turned off (or has no agent) |
| `channel_rate_limited` | 429 | the channel's per-minute limit (signed sign-ins and questions together; a token the key did not sign does not count), or the exchange's per-address limit |
| `channel_backend_unavailable` | 503 | Redis is unreachable: limits and the one-time `jti` cannot be checked, so nothing is accepted |
| `widget_scope` | 403 | a widget session called a route outside its chat, or a run, approval or conversation that is not this channel's (see step 4) |
| `widget_channel_forced` | 403 | a widget session asked for a run with another channel |
| `widget_channel_needs_widget_session` | 403 | `channel=widget` without a widget session (a console user cannot pass a run off as a widget's) |

### What is stored

- `channels`: the screen's values in `config`; the signing key Fernet-encrypted (`FERNET_KEY`),
  never returned after creation or rotation, `***` in the audit row.
- `channel_bindings`: the answering agent.
- `channel_identities`: one row per channel user: HMAC values (`external_user_id`,
  `email_hash`, keyed with `SECRET_KEY`), a masked hint (`a***@example.com`) and the matched
  account. **No raw e-mail** is stored or logged.

### Outbound traffic

The widget makes none. `airgap` needs no egress entry for it.

### Known limits

- **Per-address limit and the client's address (FOLLOWUP-252):** with the `tls` profile and
  `TRUSTED_PROXIES` set to the proxy's address (docs/kurulum.md, "TLS reverse proxy"), the
  exchange's per-address bucket (300 per minute) counts each browser: one source's unsigned
  requests fill only its own bucket. Without them (the default, and any installation where
  the browser reaches the API through the console's `/api/v1` rewrite) the backend sees the
  frontend's address, the bucket is per console instance, and unsigned requests from anywhere
  can hold every widget sign-in at 429 for the rest of the minute; they never touch a
  channel's own bucket, which stays the real bound.
- **The intranet vouches for the e-mail.** Whoever holds the signing key can open a session for
  any member of the project; that is why only a project admin makes or rotates it. Rotate it if
  it may have leaked; the old key stops at once.
- A widget session has the member's own powers inside the chat (for example an analyst with
  edit access approves there as in the console).
- **Browser local-network check:** Chromium-based browsers refuse a page on a public address
  that loads a script from a private or loopback address unless the user or a browser policy
  allows local network access. An intranet page and FFCore on the same private network are not
  affected; an intranet page published on a public address needs that permission (the browser
  console shows "Permission was denied ... address space" and no chat button appears).

## Mattermost

People ask the agent in Mattermost, by direct message to the bot or with an `@bot` mention in a
room, and get one answer in the post's thread. Both profiles: the kurum's Mattermost is an
internal server and nothing goes outside.

Questions are picked up by the **channel listener**, its own service (`channel-listener`, the
backend image, `python -m ffcore.channels.listener`); answers and buttons go back over the
Mattermost REST API.

### Set it up

1. In Mattermost, **System Console → Integrations → Bot Accounts**: create a bot (e.g.
   `asistan`), give it a personal access token, add it to the teams and rooms where it should
   answer.
2. **System Console → Site Configuration → Users and Teams → Show Email Address: true**, or the
   bot sees no e-mail and nobody can be matched to a platform account (the person is told so;
   see Refusals).
3. **System Console → Environment → Developer → Allow untrusted internal connections**: add the
   FFCore host, so the Mattermost server may call FFCore when a button is pressed.
4. On FFCore, the Mattermost host must be in `ALLOWED_INTERNAL_HOSTS` when it has a private
   address (outbound calls go through the platform's egress policy, as every tool call does).
5. **Operate → Channels → Add channel**, kind *Mattermost*: name, answering agent, *Mattermost
   address* (`https://mattermost.kurum.local`), *Bot access token*, *FFCore address for
   Mattermost* (the address the Mattermost server reaches FFCore at; the console's own address by
   default), *Language in the channel* (`en` or `tr`, the lines FFCore itself writes), rate limit,
   and *Accept e-mail/password accounts* (off; see What happens with a question, step 2).
   The token is stored encrypted and never shown again; replacing it later is its own audit row
   (`replace_channel_bot_token`, without the token). *Details → Test the connection* checks
   the server and the token (`mattermost_unreachable`, `mattermost_token_invalid`,
   `mattermost_request_failed`).
6. Start the listener with the rest of the stack (`make up` starts `channel-listener`); a new or
   changed channel is picked up within `CHANNEL_LISTENER_LEASE_S / 3` seconds (10 s), without a
   restart.

### The channel listener

- For every active Mattermost channel it opens the bot's WebSocket
  (`wss://<server>/api/v4/websocket`, the bot token in the `Authorization` header). The address
  passes the platform's egress rules first (OFFLINE, allowlist or `ALLOWED_INTERNAL_HOSTS`,
  every resolved address) and the socket dials the checked address; no proxy, no redirect.
- **One socket per channel**: the listener holds the channel's Redis lease
  (`CHANNEL_LISTENER_LEASE_S`, 30 s, renewed every third). A second replica waits and takes over
  when the first stops; two replicas never answer the same question twice.
- A channel turned off or deleted is let go; a changed one (token, address, language, key
  rotation) is reopened. A broken socket is logged with its code and reopened after 1, 2, 5, 10,
  then 30 s. From the fifth failure in a row (a revoked token, a server gone) the project's
  admins get the `channel_listener_failed` alert (channel name and code; once per channel and
  hour), so silence in the channel does not go unnoticed.
- **Answers whose process stopped are not lost.** Every answer segment (a question, or the part
  after an approval button) is listed in Redis until its post is in the thread, with a heartbeat
  while it waits. A segment whose heartbeat is older than twice the lease (the backend or a
  listener stopped on the way) is claimed by the channel's listener and answered in its thread
  from the same point. A recovered answer is tried once; if it fails again it is logged
  (`channel_answer_recovery_failed`) and dropped, never retried forever. The list expires a day
  after its last write; a channel turned off or deleted with answers still on their way logs
  `channel_pending_left` with their number (nobody delivers them any more).
- With the egress overlay (`docker-compose.egress.yml`) an external Mattermost (not in
  `ALLOWED_INTERNAL_HOSTS`) is refused with `mattermost_ws_via_proxy`: the socket is not tunneled
  through the forward proxy. An internal server stays direct.

### What happens with a question

0. Posts that are not a person typing are not questions: an incoming webhook's post (it carries
   its creator's user id, so anyone with the webhook URL would ask in their name), a bot's or
   integration's post, and a post with an overridden display name. They are logged
   (`channel_post_ignored`, with the code) and left alone.
1. The per-channel limit (`rate_limit_per_min`) counts the message.
2. The person: Mattermost user → e-mail → platform account (17 resolver; JIT only with
   `AUTO_PROVISION_FROM_CHANNELS`) → member of the channel's project. Only accounts that sign in
   through the kurum's directory (SSO, LDAP, SAML: Mattermost's `auth_service`) are matched by
   default. A Mattermost e-mail/password account can change its own e-mail address, so it could
   claim another person's platform account; it is refused (`channel_identity_unverifiable`)
   unless the channel's *Accept e-mail/password accounts* (`trust_email_accounts`) is on. Turn it
   on only when your Mattermost server does not let users change their e-mail. The identity is
   kept by the Mattermost user id (HMAC) with a masked e-mail hint; it is *verified* once matched.
3. The thread: the root post is the thread; a person's first question in it starts their
   conversation and `channel_threads` remembers it for them, so their next question in the same
   thread keeps the context. In a room thread everyone has their own conversation. A remembered
   conversation that can no longer go on (deleted in the console, or the channel now answers with
   another agent) is replaced by a new one.
4. If the run asked this person a question in this conversation (`ask_user`, "The assistant
   asks: …"), the post is the answer: the waiting run goes on from its checkpoint (as
   `POST …/runs/{id}/resume`, audited `answer_run_question`). Otherwise a run of the channel's
   agent (published version) for that person, `channel=mattermost`, audited with the channel id.
   Their role, access and memory apply, as in the chat.
5. The reply collector reads the run's own event stream (the same as the chat, with the same
   masks): Mattermost shows *typing*, and once, if no answer has come after
   `CHANNEL_INTERIM_AFTER_S` (15 s), "Preparing your answer…". Then **one** post in the thread:
   the answer (Markdown as written, tables included), at most `CHANNEL_MAX_SOURCES` (3) sources
   as links, the tools used as one line. A cut stream is an error post with its code, never an
   empty answer.
6. **Who reads it.** In a direct message the answer shows the owner's masked values (PII) the
   way the console chat does (`reveal`, unless the guardrail policy keeps them). In a room or a
   group message the room's members read it too, so the placeholders stay (`<<PII_1>>`), as for
   any other reader. The same holds for the part after an approval button (the thread remembers
   whether it is a direct message).
7. **What the room cannot be made to do.** The answer comes from the model, which reads
   documents and tool results anyone could have written, so FFCore defuses what Mattermost would
   act on: `@channel`, `@all` and `@here` get a zero-width space (no notification), an image
   (`![…](…)`) becomes its text and its address in code (no client fetches it), and source
   names, actions and tool names are escaped (no forged links). Ordinary links and Markdown
   stay.

### Approvals in the channel

A tool call that needs approval (07) ends the reply with **Approve** / **Reject** buttons and who
may decide. When a button is pressed, the Mattermost server calls
`POST /api/v1/channels/{channel_id}/mattermost/actions`:

- The button's context is signed with the channel's key (HMAC, with an expiry): an altered,
  foreign or expired button is `401 action_signature_invalid` / `action_expired`, audited.
- The presser is accepted only through a **verified** channel identity (they asked something in
  this channel before): otherwise `403 channel_identity_unverified`, and they see "You have no
  account on the platform" (an ephemeral message).
- Then 07's own rules: project membership, role at least the assigned one, `access=edit`, still
  pending and in time. A refusal keeps 07's code and the presser sees it ephemerally.
- On success the buttons are replaced by who decided, and the run's next part is answered in
  the same thread. A note cannot be added from Mattermost; decide in the console to add one.

Rotating the channel's key makes earlier buttons invalid (they are refused, not obeyed).

### Refusals

| Situation | The person sees | Audit action |
|---|---|---|
| No platform account for the e-mail | "You have no account on the platform…" (listed as unmatched; admins get the `channel_identity_unmatched` alert) | `channel.channel_identity_unmatched` |
| Account, but not a project member | "You are not a member of this assistant's project." | `channel.channel_not_member` |
| E-mail hidden by Mattermost's privacy setting | "Your e-mail address is not visible to the assistant…" | `channel.email_hidden` |
| E-mail/password account, the channel does not accept them | "Your Mattermost account signs in with an e-mail address and password…" | `channel.channel_identity_unverifiable` |
| Channel limit reached | "Too many messages right now…" | `channel.rate_limited` |
| Channel turned off, agent not published, Redis down | "The assistant is not available right now (code)." | `channel.<code>` |

### Known limits

- The trust boundary for a pressed button is the Mattermost server: it says who pressed. A
  compromised Mattermost server could press buttons as a verified user (Mattermost does not sign
  its calls; FFCore signs its own buttons).
- No streaming: one answer per question (brief 15).
- Mattermost served under a path prefix (`https://host/mattermost`) is not supported: the
  address is an origin.
- Messages posted while no listener runs are not read later: the WebSocket has no backlog.
- An approval of a run started elsewhere (console, widget) may be decided from a Mattermost
  button only if it was posted there; its answer stays where the question was asked.
- **In a room, the answer is written with the asker's document access to the whole room.**
  Masked values stay masked there, but what the asker may read (03 ACL) is in the answer, and
  Mattermost room membership is not project membership. Ask about sensitive work by direct
  message.
- A mention right next to punctuation (`@asistan,`) is not read as a mention; Mattermost's
  autocomplete adds the space.
- A listener that stops renewing its heartbeat for twice the lease while still alive (very heavy
  load), or a heartbeat racing the claim, can answer a question twice; the lease and the claim
  keep this to those windows.

## Slack

People ask the agent in Slack by direct message to the app or with an `@app` mention in a channel,
and get one answer in the message's thread. **llmaas only** (slack.com is outside the
institution).

The app runs in **Socket Mode**: the channel listener (`channel-listener`, the same service as
Mattermost) dials out to Slack; no inbound port, no public address. A pressed approval button
comes back over the same socket, so there is no request URL and no signing secret to configure.

### Set it up

1. In Slack, **api.slack.com/apps → Create New App → From an app manifest**, choose your
   workspace and paste `deploy/channels/slack-manifest.yaml` (change `display_information.name`
   and `bot_user.display_name` if you like). It turns on Socket Mode and interactivity, subscribes
   to `app_mention` and `message.im`, and asks for the bot scopes `app_mentions:read`,
   `chat:write`, `im:history`, `users:read`, `users:read.email`.
2. **Basic Information → App-Level Tokens → Generate**: scope `connections:write`. This is the
   *app-level token* (`xapp-…`); it only opens the socket.
3. **Install App** to the workspace; copy the *Bot User OAuth Token* (`xoxb-…`).
4. Note the workspace's **team id** (`T0123ABCD`: workspace settings, or any Slack URL
   `app.slack.com/client/T…/`).
5. On FFCore, the egress allowlist needs Slack's hosts (see Outbound traffic below).
6. **Operate → Channels → Add channel**, kind *Slack*: name, answering agent, *Slack workspace
   (team id)*, *Bot access token*, *App-level token*, *Language in the channel*, rate limit. Both
   tokens are stored encrypted and never shown again; replacing one later is its own audit row
   (`replace_channel_bot_token`, without the token). On creation and when the bot token or team
   id changes, FFCore asks Slack who the app is (`auth.test`): a refused token is 422 with
   Slack's code, a bot of another workspace than the team id is 422
   `channel_slack_team_mismatch`, and an app already used by another Slack channel is 409
   `channel_slack_app_taken` (Slack hands an app's events to one of its sockets, so one app
   answers in one channel). *Details → Test the connection* calls `auth.test`
   (`slack_unreachable`, `slack_token_invalid`, `slack_rate_limited`, `slack_request_failed`).
7. Invite the app to the channels where it should answer (`/invite @asistan`). The listener picks
   up a new channel within 10 s.

### What happens with a question

The same flow as Mattermost (What happens with a question, above): rate limit, the person, their
conversation in the thread, the run (`channel=slack`), one answer in the thread. What differs:

- **Who is asked about:** Slack's `users.info` for the sender. The person is matched by e-mail
  only if Slack **confirmed** the address (`is_email_confirmed`), they are a member of the
  channel's workspace (`team_id`), and they are not a guest (`is_restricted`,
  `is_ultra_restricted`), not from another organisation (Slack Connect, `is_stranger`), not a bot,
  not deactivated. Anyone else is refused with `channel_identity_unverifiable` and told why. No
  setting relaxes this (KARARLAR 2 December 2026, S4 A).
- **Not a question:** a message with `bot_id` or any `subtype` (bots, integrations, edits,
  joins), the app's own messages, another workspace's events (a shared channel), a channel message
  without our mention (we subscribe to `app_mention` only).
- **Redelivery:** every envelope is acknowledged at once, before it is handled (Slack waits three
  seconds, then sends it again). An envelope seen before (same `envelope_id`, or the same
  `event_id`) is not answered twice.
- **"Typing":** Slack has no typing indicator for apps; the one "preparing your answer…" message
  after `CHANNEL_INTERIM_AFTER_S` is the sign of life.
- **Format:** Markdown becomes Slack mrkdwn (`*bold*`, `_italic_`, `<url|text>`; a table or a code
  block becomes a code block). The model's text is escaped (`&`, `<`, `>`), so `<!channel>`,
  `<!here>`, `<@U…>` or `<https://…|…>` written by the model (or by a document it read) does
  nothing. Link previews are off. A long answer is split into sections, never cut.

### Approvals in the channel

An approval comes as Block Kit buttons (*Approve*, *Reject*); their value is signed with the
channel's key (15-2's rule). A press is checked the same way as in Mattermost: a valid signature
(else 401 `action_signature_*`, audited, the presser is told), a **verified** channel identity
(else `channel_identity_unverified`, "you have no account"), then 07's own decision (role,
`access=edit`). The presser is told a refusal privately (an ephemeral message); on a decision the
buttons are replaced by who decided and the run goes on in the thread.

### Known limits

- Socket Mode keeps a long-lived WebSocket per Slack channel; Slack allows up to ten connections
  per app, the listener uses one.
- With the egress overlay the socket goes through the forward proxy (HTTP CONNECT to
  `*.slack.com:443`); if the proxy cannot be reached the listener retries and alerts, it never
  dials Slack directly.
- One workspace per channel (Enterprise Grid org-wide apps are not supported).
- The bot token and the app-level token must come from the **same** Slack app. `auth.test` knows
  the bot token only: a bot token of app A with an app-level token of app B creates a channel
  whose socket receives app B's events. FFCore does not compare the socket's
  `connection_info.app_id` with the bot's app yet (follow-up before the PayCore live test).
- A message sent while no listener runs is redelivered by Slack only for a short time; after that
  it is not answered.
- In a channel, as in Mattermost, the answer is written with the asker's document access to the
  whole channel; masked values stay masked.

## Microsoft Teams

People ask the agent in Teams in a personal chat with the bot or with an `@bot` mention in a team
channel or group chat. **llmaas only** (Microsoft's cloud).

Teams calls in: Bot Framework posts each message to **`POST /channels/teams/messages`**, the one
path the TLS proxy's public listener forwards (`deploy/tls/nginx.conf`, port 9443; package 12).
Answers go out to the Bot Connector API.

### Set it up

1. **Azure portal → Create a resource → Azure Bot**: *Type of App* **Single Tenant**, your
   tenant. Note the **Microsoft App ID** and the **tenant id**; under the app registration,
   **Certificates & secrets → New client secret** (the *client secret*).
2. In the bot's **Configuration**, *Messaging endpoint*:
   `https://<public address>:9443/channels/teams/messages` (the TLS proxy's public listener; your
   firewall forwards it). **Channels → Microsoft Teams**: enable.
3. Edit `deploy/channels/teams-manifest.json`: replace the placeholders (`id`, `botId` = the App
   ID, names, `validDomains`), zip it with two icons (`color.png` 192×192, `outline.png` 32×32)
   and upload it in Teams (**Apps → Manage your apps → Upload an app**, or your Teams admin
   centre).
4. On FFCore, the egress allowlist needs Microsoft's hosts (see Outbound traffic below).
5. **Operate → Channels → Add channel**, kind *Microsoft Teams*: name, answering agent,
   *Microsoft app id*, *Microsoft tenant id*, *Client secret*, *Language in the channel*, rate
   limit. The secret is stored encrypted and never shown again. One Teams channel per app id
   (409 `channel_teams_app_taken`). *Details → Test the connection* gets the bot's token
   (`teams_unreachable`, `teams_token_invalid`, `teams_request_failed`).

### Every request is checked first

Before anything else, only the `Authorization` header is read: no or an unreadable token, or a
token for no active Teams channel, is refused without reading the body. The body is then read up
to `CHANNEL_TEAMS_MAX_ACTIVITY_BYTES` (256 KB; Bot Framework's activities are a few KB): larger is
413 `teams_activity_too_large`, before any token check. The TLS proxy also caps this path at 1 MB
and 20 requests a second per address (burst 40).

Nothing in a request is used before its token is verified (Bot Framework's JWT, the way Microsoft
documents it): RS256 only; the key from Bot Framework's OpenID metadata and keys
(`login.botframework.com`, fetched through the egress client, kept a day, refreshed once when an
unknown key id appears); issuer `https://api.botframework.com`; audience = the channel's app id
(the audience is also how the request finds its channel); expiry and not-before with five minutes
of clock skew; the token's `serviceurl` equal to the activity's `serviceUrl`; the key endorsed for
`msteams`.

| Answer | When |
|---|---|
| 401 `teams_token_missing` | no `Authorization: Bearer` |
| 401 `teams_token_invalid` | bad signature, issuer, audience, expired, not RS256 |
| 401 `teams_bot_unknown` | no active Teams channel with that app id (also a turned-off one) |
| 401 `teams_service_url_mismatch`, `teams_key_unknown`, `teams_key_not_endorsed` | as named |
| 503 `teams_keys_unavailable` | Microsoft's keys cannot be fetched: every request is refused (fail-closed) |
| 403 `teams_service_url_refused` | the activity's `serviceUrl` is not a Bot Connector host (`smba.trafficmanager.net`) |
| 413 `teams_activity_too_large` | the body is larger than `CHANNEL_TEAMS_MAX_ACTIVITY_BYTES` |

Each refusal is an audit row with its code. Refusals before the caller is known (no or an
unreadable token, an unknown bot, an oversized body) are anonymous internet traffic: per client
address and minute only the first is an audit row (with `window_s`), the rest are counted and
logged (`teams_refusal_counted`), so they cannot fill the audit table. A token for a known bot
that fails its check is an audit row every time. An activity seen before (the same `id` in the
same conversation, within ten minutes: Bot Framework redelivers) is answered 200 and not handled
twice; the same `id` in another conversation is another question. Then the request is answered with 200 at once: the
answer is written in the background (Bot Framework expects an answer within seconds) and is in the
pending list, so the listener delivers it if the backend stops on the way.

### What happens with a question

The same flow as Mattermost; `channel=teams`. What differs:

- **Who is asked about:** the sender must come from the channel's tenant (the activity's tenant)
  and have an Entra object id; the e-mail address (or the UPN when there is no e-mail) comes from
  the Bot Connector's member lookup for that object (`GET …/conversations/{id}/members/{aadObjectId}`),
  never from the message: a Teams message carries no e-mail (brief 15, U7). The answer must be
  about the same object in the same tenant. Anyone else is refused with
  `channel_identity_unverifiable`. No setting relaxes this.
- **Not a question:** a bot's message (`from.role = bot`), our own, a channel or group message
  that does not mention the bot.
- **Thread:** in a team channel the reply thread is the conversation; in a personal or group
  chat the whole chat is one conversation per person.
- **Format:** an Adaptive Card (1.4). The text sits in text blocks, so the model cannot add an
  element or an action: the only actions on a card are the two approval buttons. `<at>` written by
  the model is defused (a mention needs an entity, which is never built from model text). Code and
  tables go to monospace blocks; a long answer becomes several cards, never cut.

### Approvals in the channel

An approval card has *Approve* and *Reject* (`Action.Submit`, data signed with the channel's key).
A submit comes back to the same endpoint, token-checked; an unsigned or altered card is 401
`action_signature_*`, an unverified presser 403 `channel_identity_unverified`, an unauthorised one
07's 403. Teams has no private message for bots: the presser's refusal is written in the
conversation. On a decision the card is replaced by who decided and the run goes on.

### Known limits

- The public cloud only: the Bot Connector host is `smba.trafficmanager.net` (GCC, sovereign
  clouds are not supported).
- A personal chat is one long conversation per person (Teams has no threads there).
- **Refusals are written into the conversation.** Teams has no ephemeral message for bots, so
  "you have no account" or "you are not allowed" for a question or a pressed button is seen by
  everyone in a channel or group chat. Ask about sensitive work in the personal chat.
- Bot Framework's token is not bound to the request body (Microsoft's design): a stolen token
  could be replayed with another body until it expires (about an hour). The token still names the
  bot and the service URL, and the person is still looked up in the tenant's directory.

## Outbound traffic (Slack and Teams)

With the egress allowlist (`EGRESS_ALLOWLIST`; with the egress overlay the forward proxy applies
it too):

| Host | Why |
|---|---|
| `slack.com` | Web API (`auth.test`, `users.info`, `chat.*`, `apps.connections.open`) |
| `*.slack.com` | the Socket Mode WebSocket (`wss-primary.slack.com`, `wss-backup.slack.com`) |
| `login.botframework.com` | Bot Framework's OpenID metadata and token keys |
| `login.microsoftonline.com` | the bot's client-credentials token |
| `smba.trafficmanager.net` | the Bot Connector (answers, member lookups, card updates) |

Inbound, only Teams: `POST /channels/teams/messages` on the TLS proxy's public listener.

## Channels screen

**Operate → Channels** (developer and up read; project admin changes): the list with each
channel's kind, state, agent, origins, limit and unmatched users; *Details* shows the embed code,
the last 24 hours (questions, failed) and the channel users (masked hint, matched account,
last seen). A Mattermost channel shows its server, FFCore address and language instead of
origins (Slack: its workspace; Teams: its app and tenant), and *Details* has *Test the
connection* instead of the embed code. The Slack and Teams forms say whom the channel answers. Turn off / on, rotate
key and delete ask for confirmation. Deleting is a soft delete; open widget sessions end at once.

The agent wizard's **Channels** tab lists the channels the agent answers in (read-only) with a
link to this screen.

## API

`backend/openapi/15.yaml`: `GET /channel-kinds`, `/projects/{id}/channels` (list, create, get,
update, delete), `…/{channel_id}/rotate-key`, `…/identities`, `…/stats`,
`GET /widget/{channel_id}/embed` (public: origins, agent name, greeting) and
`POST /auth/exchange`. 06a: `RunCreate.channel` accepts `widget` (additive).
15-2 (additive): Mattermost fields on create/update (`server_url`, `bot_token` write-only,
`callback_base_url`, `locale`, `trust_email_accounts`; another kind's field is 422
`channel_field_not_for_kind` on create and update), `POST …/{channel_id}/test`, and
`POST /channels/{channel_id}/mattermost/actions` (called by the Mattermost server).
15-3 (additive): Slack fields (`team_id`, `bot_token` and `app_token` write-only) and Teams
fields (`app_id`, `tenant_id`, `app_password` write-only) on create/update; `…/test` for both;
`POST /channels/teams/messages` (called by Bot Framework, outside `/api/v1`). No new setting.

Settings (15-2): `CHANNEL_INTERIM_AFTER_S` (default 15, seconds before the one "preparing"
message), `CHANNEL_MAX_SOURCES` (default 3, 1-10).
