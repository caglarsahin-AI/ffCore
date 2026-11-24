# Directory sign-in (package 17)

FFCore opens to the organisation's users through its own directory: people sign in with their
Active Directory / LDAP account, their platform account is created at the first sign-in, and the
directory's groups decide which projects they see and with which role. Nobody opens accounts by
hand, and an account the directory disables stops working the next day.

This page covers LDAP / Active Directory (17-1), OIDC identity providers such as Keycloak
and Entra ID (17-2, "OIDC" below) and the console's screens for them (17-3, "Console
screens" below). The widget's token exchange for channels is package 15's (it uses the same
verifier and resolver, "Channels" below).

## What changes for whom

| Who | Before | With a directory |
|---|---|---|
| End user | no account | signs in with the directory account on the same login form (email, UPN or account name); sees only the chat, their own memory and channels |
| Project admin | adds members one by one | maps a directory group to a project role; members follow the group |
| Superadmin | opens every account | keeps a **local** account (the recovery account); sees provider status, tests the connection, imports local exceptions |

The `user` role (end user) is assignable from 17 on: a `user` member reaches the chat (published agents, conversations,
their own runs) and `/memories`; every console route answers 403
`insufficient_role`. `developer` stays reserved.

## Settings (`.env`)

The directory is configured in `.env` (it holds the service account's password); group mappings
live in the database and are edited on screen.

| Setting | Meaning |
|---|---|
| `LDAP_URL` | `ldaps://dc.example.com:636`. Empty: directory sign-in is off. `ldap://` is refused unless `LDAP_ALLOW_PLAINTEXT=true` (a test directory only; preflight warns) |
| `LDAP_BIND_DN`, `LDAP_BIND_PASSWORD` | a read-only service account that searches users |
| `LDAP_USER_BASE` | where users are searched, e.g. `OU=People,DC=example,DC=com` |
| `LDAP_USER_FILTER` | default `(\|(mail={login})(userPrincipalName={login})(sAMAccountName={login}))`; `{login}` is the escaped value the user typed |
| `LDAP_GROUP_ATTR` | `memberOf` |
| `LDAP_ID_ATTR` | the stable account id: `objectGUID` (Active Directory) or `entryUUID` (OpenLDAP). Chosen explicitly; never guessed |
| `LDAP_CA_FILE` | the corporate CA bundle for `ldaps`, a path **inside the backend container** (below). Empty: the system trust store |
| `LDAP_TIMEOUT_S` | seconds for the connection and for each answer (default 10) |
| `LOCAL_LOGIN` | `all` (default), `superadmin_only` or `off` (below) |
| `DEFAULT_PROJECT_FOR_NEW_USERS` | a project key every directory account joins as `user`/`read`; empty: none (the safe side) |
| `AUTO_PROVISION_FROM_CHANNELS` | `false` (default): a channel user without an account is refused politely (15) |
| `OIDC_INACTIVE_AFTER_DAYS` | OIDC accounts unused this long are deactivated (90) |

Referrals are never followed (a referred host would receive the credentials outside the
egress rules and the `ldaps` requirement). The directory host must be reachable under the
egress rules like any other destination: in
`airgap` and for an internal directory add it to `ALLOWED_INTERNAL_HOSTS`; in `llmaas` an
external host must be in `EGRESS_ALLOWLIST`. A refused host makes sign-in answer 503.

**Corporate CA.** Mount the bundle read-only into the backend and the background worker with a
compose override next to `compose.yaml`, then point `LDAP_CA_FILE` at it:

```yaml
# compose.override.yaml (the operator's file, not in the repository)
services:
  backend:
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
  agent-worker-bg:
    volumes: ["/etc/pki/corp-ca.pem:/etc/ffcore/corp-ca.pem:ro"]
```

`LDAP_CA_FILE=/etc/ffcore/corp-ca.pem`. A path that is not a file stops the start-up
(`ldap_ca_file_missing`); every other incoherent setting too (`ldap_plaintext_forbidden`,
`ldap_incomplete`, `ldap_filter_invalid`, `ldap_url_invalid`). `python scripts/compose_preflight.py
--env-file .env` reports the same before anything starts (`docs/kurulum.md`, "Preflight").

## Sign-in

The login form does not change. What happens is decided by the account, never by trying one
source after another:

1. The value typed matches a live account by email:
   - a **local** account signs in with its password (then `LOCAL_LOGIN` applies);
   - a **directory** account asks the directory.
2. No account matches and LDAP is on: the directory is asked (account name, UPN or email). On
   success the platform account is created (`auth_source=ldap`, `external_id` = the GUID, no
   password) and the group mappings are applied.
3. Then the usual session cookie (C6); the directory is not asked again until the next sign-in.

| Situation | Answer |
|---|---|
| wrong password, unknown login, empty password, several accounts match | 401 `invalid_credentials`, the same body every time; the reason is only in the audit row (`auth.login` `denied`, `after.reason`) |
| directory unreachable, timeout, service account refused, `LDAP_USER_BASE` missing, host refused by egress | 503 `identity_provider_unavailable`. **No fallback to a local password.** A local account (the superadmin) still signs in |
| directory account while `LDAP_URL` is empty | 503 `identity_provider_unavailable` (`reason: ldap_disabled`) |
| account refused by the directory for itself (locked, expired, disabled: LDAP codes 19, 50, 53 …) | 401 `invalid_credentials`, the code in the audit reason (`bind_rejected_<code>`) |
| account disabled in the directory (`userAccountControl`) or in FFCore | 403 `user_inactive` (only after a correct password) |
| directory account without an email | 403 `identity_email_missing` |
| the email belongs to another account (for example a local pilot account) | 409 `identity_conflict` until a superadmin links it (below) |
| `LOCAL_LOGIN` forbids local passwords for this account | 403 `local_login_disabled` (only after a correct password) |
| a directory account calls `POST /auth/password` | 400 `external_identity` |

**`LOCAL_LOGIN`.** `all`: every local account. `superadmin_only` (recommended with a directory):
only the superadmin signs in with a local password. `off`: the same, and the login screen no
longer advertises local accounts (`GET /auth/providers` `local: false`). The superadmin can
always sign in locally, whatever the value: it is the recovery account when the directory is
down. A superadmin is always a local account (the database refuses anything else).

**The recovery account cannot be locked out.** The installation always keeps at least one
active local superadmin with edit access. A superadmin cannot turn off, demote
(`is_superadmin: false`), downgrade to read (`superadmin_access: read`) or delete their own
account, and no `PATCH /users/{id}` or `DELETE /users/{id}` may leave zero such superadmins:
409 `last_superadmin_protected`, audited as `denied` with `reason` (`self` or
`last_edit_superadmin`) and `field`. Two superadmins demoting each other at the same moment
cannot both succeed. The CSV import and `identity_sync` never change a superadmin (the CSV has
no state columns; the sync reads directory accounts only). On the Users screen the "Turn off"
button of your own row, and of the last such superadmin, is disabled with the reason.

## OIDC (Keycloak, Entra ID)

Authorization code with PKCE. FFCore never stores the provider's tokens: it checks the id_token
once at sign-in and then uses its own session cookie (C6), so the session ends after
`SESSION_TTL_S` whatever the provider's token lifetime.

| Setting | Meaning |
|---|---|
| `OIDC_ISSUER` | the issuer exactly as the provider names itself; `https` required. Empty: OIDC is off |
| `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | the client registered for FFCore; the secret only for a confidential client |
| `OIDC_SCOPES` | `openid profile email groups` (must contain `openid`) |
| `OIDC_GROUPS_CLAIM` | the claim with the user's groups (`groups`) |
| `OIDC_REDIRECT_URL` | `https://<console>/login/callback`; its origin must be in `CONSOLE_ORIGINS` |
| `OIDC_REQUIRE_EMAIL_VERIFIED` | `true`: an email the provider does not mark verified is refused (403 `identity_email_unverified`). `false`: such an email may open a new account (audited `email_unverified: true`); linking a waiting account always needs a verified email |
| `OIDC_DISCOVERY_TTL_S` | how long the discovery document is cached (3600) |
| `OIDC_ALLOW_HTTP` | `http` issuer only for a test provider inside `ALLOWED_INTERNAL_HOSTS` |

**The flow.**

1. The button opens `GET /api/v1/auth/oidc/start`: FFCore keeps `state`, `nonce` and the PKCE
   verifier in Redis for 10 minutes and sets a short `ffcore_oidc` cookie that ties them to
   this browser, then redirects to the provider.
2. The provider sends the browser back to `OIDC_REDIRECT_URL`, the console's callback page,
   which posts `code` and `state` to `POST /api/v1/auth/oidc/callback` from the console origin.
   When the provider answers with an error instead (the user cancelled: `error=access_denied`),
   the page posts `error` and `state`: the state is used up and the refusal audited.
   The answer carries the platform's session cookie (a redirect straight to the API would lose
   the `SameSite=Strict` cookie on the way back from another site).
3. The callback uses the `state` once (a second use, another browser or an expired one is 400
   `oidc_state_invalid`), exchanges the code with the verifier, and checks the id_token:
   signature with the provider's keys (refreshed once when a key is unknown), algorithm (no
   `none`, no `HS*`), issuer, audience (and `azp` with several audiences), expiry, issue time
   and nonce.
4. Then the same account rules as for LDAP: created at the first sign-in
   (`auth_source=oidc`, `external_id` = `sub`), group mappings with provider `oidc`, a local
   account with the same email answers 409 until a superadmin links it
   (`{"auth_source": "oidc"}`). The link is made by email at the next sign-in, so it needs an
   email the provider marks verified (`email_verified: true`) whatever
   `OIDC_REQUIRE_EMAIL_VERIFIED` says; otherwise 403 `identity_email_unverified` and the
   account stays unlinked. Start and callback answers are never cached
   (`Cache-Control: no-store`).

| Situation | Answer |
|---|---|
| state unknown, used, expired or from another browser | 400 `oidc_state_invalid` |
| the provider answered with an error (`access_denied`, `login_required`, …) | 400 `oidc_idp_error`; the audit reason is the provider's error code |
| the provider refused the code | 400 `oidc_code_invalid` |
| bad signature, algorithm, a key of another type than the algorithm, issuer, issue time, empty `sub` | 400 `oidc_token_invalid` |
| wrong audience / `azp` | 400 `oidc_audience_invalid` |
| expired id_token | 400 `oidc_token_expired` |
| nonce mismatch | 400 `oidc_nonce_mismatch` |
| groups moved out of the token (Entra's `_claim_names` when a user has too many groups) | 400 `groups_claim_overflow` (no silent empty set; Graph lookups are out of scope) |
| no groups claim at all | signs in, no project; the audit row says `groups_claim_absent: true` |
| unverified email (with `OIDC_REQUIRE_EMAIL_VERIFIED=true`), or linking a waiting account with an unverified email (always) | 403 `identity_email_unverified` |
| provider unreachable, discovery refresh failed, egress refused | 503 `identity_provider_unavailable` |
| airgap and the issuer outside `ALLOWED_INTERNAL_HOSTS` | 503 `identity_provider_misconfigured`; the backend keeps running (the local superadmin signs in) and the status screen shows `oidc_issuer_external`; the preflight refuses it |

Every refusal is an `auth.login` audit row with `source: oidc` and the reason.

**Keycloak.** In the realm: Clients → Create client, type *OpenID Connect*, client ID as
`OIDC_CLIENT_ID`; *Client authentication* off (public client, PKCE) or on (then copy the
secret into `OIDC_CLIENT_SECRET`); *Standard flow* on, everything else off; *Valid redirect
URIs* = `OIDC_REDIRECT_URL`; Advanced → *Proof Key for Code Exchange Code Challenge Method* =
`S256`. Groups: Client scopes → the client's dedicated scope → Add mapper → *Group Membership*,
token claim name `groups`, *Full group path* off (the mapping compares the plain names), *Add
to ID token* on. `OIDC_ISSUER` = `https://<keycloak>/realms/<realm>`.

**Entra ID.** App registrations → New registration; Authentication → platform *Single-page
application* or *Web* with the redirect URI `OIDC_REDIRECT_URL`; for a Web platform create a
client secret (`OIDC_CLIENT_SECRET`). Token configuration → Add groups claim (security groups,
*Group ID*; the mapping then uses the group object ids). `OIDC_ISSUER` =
`https://login.microsoftonline.com/<tenant id>/v2.0`. Entra sends no `email_verified`: set
`OIDC_REQUIRE_EMAIL_VERIFIED=false` and make sure the `email` claim comes from a verified
source in your tenant. Because of that, a local account cannot be linked to an Entra identity
(linking needs `email_verified: true`): a user whose email a tenant lets them edit could
otherwise take over a waiting account and its memberships. With Entra, let the first sign-in
create the account and give its projects through group mappings. Users in more than about 200 groups get `_claim_names` instead of
`groups`: FFCore refuses them with `groups_claim_overflow`; assign groups to the application to
keep the list short.

In `llmaas` the provider's host must be in `EGRESS_ALLOWLIST` (the preflight warns); in
`airgap` it must be inside the network and in `ALLOWED_INTERNAL_HOSTS`.

## Group mappings

A mapping says: members of this group get this role in this project.

```
provider  external_group                                  project   role     access
ldap      CN=FFCore-Chat,OU=Groups,DC=example,DC=com       support   user     read
ldap      CN=FFCore-Analysts,OU=Groups,DC=example,DC=com   support   analyst  edit
```

- LDAP group DNs compare case-insensitively (stored lower-case).
- Applied at **every** sign-in: a new mapping reaches members at their next sign-in, a removed
  one (or a member who left the group) loses that membership at the next sign-in.
- Several groups for one project: the mapping with the **highest role wins with its own
  access**; `edit` beats `read` only between mappings of the same role. `(admin, read)` +
  `(user, edit)` gives `(admin, read)`, never an access no single mapping gave;
  `(analyst, read)` + `(analyst, edit)` gives `(analyst, edit)`.
- Memberships are computed at sign-in. A member who leaves a group keeps the project until
  the session ends (`SESSION_TTL_S`, 8 hours by default) or the next sign-in; deactivating
  the account (directory or `identity_sync`) ends every session at once.
- A member in no mapped group signs in but belongs to no project (unless
  `DEFAULT_PROJECT_FOR_NEW_USERS` names one, which gives `user`/`read`).
- **Manual memberships win.** A membership an admin added or changed by hand
  (`membership_source=manual`) is never touched by the sync, even where a group maps the same
  project; changing a group-given membership on the members screen makes it manual. Removing a
  group-given membership by hand lasts only until the member's next sign-in while the mapping
  stays: remove the mapping (or the member from the group) instead.

API: `GET|POST /api/v1/projects/{project_id}/identity-mappings`,
`DELETE …/identity-mappings/{mapping_id}` (project admin with edit access, superadmin), and
`GET /api/v1/identity-mappings` (all projects, superadmin). Each answer carries
`affected_members`: how many directory-given memberships the project has (a number, no names).
Allowed roles: `user`, `analyst`, `admin`.

## Linking a local account (pilot users)

Pilot users have local accounts with the same email the directory now has. Their first directory
sign-in answers 409 `identity_conflict`: FFCore never joins two identities silently. A superadmin
links the account:

```
PATCH /api/v1/users/{user_id}   {"auth_source": "ldap"}
```

The local password is **deleted** and every session ends; the next directory sign-in with the same
email binds the account (memberships, conversations and memory stay). Audit:
`user_identity_linked` (`password_deleted: true`), then `user_identity_bound` at the sign-in.
Only a local, non-superadmin account can be linked, and only to a provider configured on this
installation (otherwise 422 `identity_provider_not_configured`: a link nobody can complete
would leave the account without any sign-in).

**Taking a link back.** Until the account's first directory sign-in (it has no
`external_id` yet) a superadmin can undo the link with `{"auth_source": "local"}`: the account
gets a temporary password, returned **once** in that answer (`temporary_password`), and must
change it at the next sign-in (audit `user_identity_unlinked`, without the password). After
the first directory sign-in the directory owns the identity: there is no way back (422
`auth_source_change_invalid`).

**The email is the bridge.** A linked account waiting for its first directory sign-in binds
to the first directory entry that carries its email. In a directory where users can edit
their own `mail` attribute, link shortly before the person signs in, or ask the directory
team to lock that attribute.

## Deactivation (`identity_sync`)

A daily job on the background worker (04:15, arq cron) asks the directory about every active
directory account: one the directory no longer has or has disabled is deactivated
(`is_active=false`, `deactivated_by=identity_sync`), its open sessions end at once, and
`user_deactivated` is audited with the reason (`directory_missing`, `directory_disabled`).
OIDC accounts unused for `OIDC_INACTIVE_AFTER_DAYS` are deactivated the same way
(`oidc_inactive`).

**Protection against a wrong answer.** All answers are gathered first; the run changes
**nothing** and records `identity.sync` with `outcome=error` when:

- the directory cannot be asked: unreachable, the service account refused, `LDAP_USER_BASE`
  missing (`directory_base_missing`), one id on two entries (`directory_ambiguous`);
- more than `IDENTITY_SYNC_MAX_DEACTIVATE_RATIO` (default 0.2) of the checked accounts are
  missing, or all of them are (`identity_sync_refused`). A moved base or a service account
  that lost its read right looks exactly like everyone leaving. The alert
  `identity_sync_refused` (critical) fires for rules of that kind.

After checking the directory, an operator who really means it runs the pass once without
the ratio:

```bash
docker compose run --rm backend python -m ffcore.cli identity-sync --force
```

(`forced: true` in the audit row; directory errors are never forced.)

**Coming back.** An account `identity_sync` deactivated reopens by itself when the directory
accepts it again: at its next successful directory sign-in, or at the next sync that finds it
active (`user_reactivated`, reason `directory_sign_in` or `identity_sync`). An account a
superadmin deactivated (`deactivated_by=admin`) never reopens by itself; the superadmin turns
it back on (`PATCH /users/{id} {"is_active": true}`).

## Importing local accounts (CSV)

For people outside the directory (contractors, test accounts) a superadmin imports a CSV:

```
email,full_name,role,access,project_keys
contractor@example.com,Contractor One,user,read,support;billing
```

`POST /api/v1/users/import` (multipart field `file`, at most 1 MiB and 5,000 rows) reports first
(`dry_run=true`, the default): each line is `create`, `update` or `error` with its line number
and code (`invalid_email`, `duplicate_email`, `invalid_full_name`, `invalid_role`,
`invalid_access`, `unknown_project`, `external_identity`, `row_columns`). A bad line never stops
the file. `dry_run=false` applies the good lines: a new account gets a temporary password that
appears **once**, in that answer, and is never stored in clear or audited; at the first sign-in
`must_change_password` sends the user to the password screen; until the password is changed
every other call answers 403 `password_change_required`, and the same password again is 400
`password_unchanged`. Existing local accounts get the
name and the listed memberships (as manual). Directory accounts are refused: the directory
manages them. The audit row `user_imported` keeps the counts only.

FFCore does not e-mail the temporary passwords: a password in an e-mail outlives the first
sign-in. Hand them over the organisation's usual way.

## Provider status

`GET /api/v1/identity-providers` (superadmin): which providers are on, `ldaps` or `ldap`, the
number of accounts per source, `LOCAL_LOGIN`, the last `identity_sync`. No address, account or
password. `POST /api/v1/identity-providers/ldap/test` binds with the service account and returns
`ok`, the time taken and, on failure, a code (`service_bind_failed`, `directory_unreachable`,
`egress_*`). `POST /api/v1/identity-providers/oidc/test` reads the discovery document and the
key set the same way. The console's Identity screen shows both (below).

## Console screens

| Screen | Who | What |
|---|---|---|
| Login (`/login`) | everyone | the local form; with LDAP on its field also takes a directory user name; with OIDC on a "Sign in with your organisation account" button. When neither a local nor a directory form is announced (`LOCAL_LOGIN=off`, no LDAP), "Administrator sign-in" still opens the local superadmin's form |
| `/login/callback` | everyone | the provider sends the browser here (`OIDC_REDIRECT_URL`); the page posts `code` and `state` (or the provider's `error`) to the API and removes them from the address bar. A refusal shows its message and code, and a way back to the login |
| `/account/password` | local accounts | a temporary password (CSV import, a link taken back) holds the session here until it is changed; any local account can also change its password from the user menu. Directory and OIDC accounts have no password here |
| Users (`/users`) | superadmin | every account with its sign-in source, last sign-in and state; turn off / on; link a local account to the directory or the organisation account, or make it local again before its first sign-in (the temporary password is shown once, with a copy button); your own account and the last superadmin who can make changes cannot be turned off (the button says why); CSV import: "Check file" (dry run, line numbers) → "Apply import" (temporary passwords shown once, each with a copy button) |
| Identity (`/identity`) | superadmin | local sign-in policy, LDAP and OIDC state (accounts, host, configuration problem code), "Test connection", the last directory check, every project's group mappings (read only) |
| Project settings → Groups from the organisation (`/settings`) | project admin | the project's group mappings: source, group, role (`user`, `analyst`, `admin`), access; add, remove (edit access); the number of members who came from a group |

A `user` member (chat only) who opens a console address is sent to the chat. Screenshots:
`docs/images/17-*.png` (both themes, desktop and phone width).

**Tests.** The test stacks (`.env.test`) sign in with the organisation account against the
compose `fake-oidc` provider (test profile); the test runner does not inherit the stack's OIDC
(the `tools` service sets `OIDC_ISSUER` empty), so unit and integration tests configure OIDC
themselves. `tests/contract/test_17_3_test_stack_oidc.py` pins this.

## Channels (package 15)

`ffcore.core.oidc_auth.OidcProvider.verify_id_token(token, nonce=None)` is the one id_token
check the widget's exchange (15) uses.
`ffcore.core.identity.resolve_external_identity(email | upn | external_id)` is the one place a
channel or widget identity becomes a platform account. It returns the live, active account or
nothing; with `AUTO_PROVISION_FROM_CHANNELS=true` a user the directory knows by email gets an
account first (group mappings applied). The widget's token exchange endpoint is package 15's.

## Audit events

`auth.login` (`after.source`: local, ldap; `after.reason` on refusals), `user_provisioned`,
`user_identity_linked`, `user_identity_bound`, `membership_synced` (project ids added, removed,
changed), `user_deactivated`, `identity.sync`, `user_imported`, `create_identity_mapping`,
`delete_identity_mapping`, `test_identity_provider`. No password, bind DN password or temporary
password is ever in an audit row, a log line or an API answer other than the import's one-time
answer.

## Not included

SAML, SCIM, MFA (the identity provider's), self sign-up, a different directory per project,
nested group resolution beyond what `memberOf` returns.
