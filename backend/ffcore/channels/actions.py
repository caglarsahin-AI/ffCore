"""Signed approval buttons in a chat channel (15-2, S4 A).

Mattermost sends a pressed button back to the integration URL unsigned, with the `context` the
button was posted with. The context therefore carries its own HMAC-SHA256 under the channel's
signing key (Fernet-encrypted in `channels.secret_encrypted`, 15-1) over the channel, the
approval, the decision and an expiry: a forged or altered button, one from another channel and
an expired one are refused (401, audited). Who pressed it is Mattermost's `user_id`, accepted
only through a verified channel identity (channel_identities.verified_at); the trust boundary is
the Mattermost server itself (known limit, docs/kanallar.md).
"""

import hashlib
import hmac

DECISIONS = ("approved", "rejected")


class ActionRefused(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _mac(key: str, channel_id: str, approval_id: str, decision: str, expires_at: int) -> str:
    message = f"mattermost-action|{channel_id}|{approval_id}|{decision}|{expires_at}"
    return hmac.new(key.encode(), message.encode(), hashlib.sha256).hexdigest()


def sign(key: str, channel_id: str, approval_id: str, decision: str, *, expires_at: int) -> dict:
    if decision not in DECISIONS:
        raise ActionRefused("action_decision_invalid")
    return {
        "approval_id": approval_id,
        "decision": decision,
        "exp": int(expires_at),
        "sig": _mac(key, channel_id, approval_id, decision, int(expires_at)),
    }


def verify(key: str, channel_id: str, context: dict, *, now: float) -> tuple[str, str]:
    """(approval_id, decision) of a genuine, unexpired button of this channel."""
    if not isinstance(context, dict) or not context.get("sig") or context.get("exp") is None:
        raise ActionRefused("action_signature_missing")
    approval_id = str(context.get("approval_id", ""))
    decision = str(context.get("decision", ""))
    try:
        expires_at = int(context["exp"])
    except (TypeError, ValueError):
        raise ActionRefused("action_signature_invalid") from None
    expected = _mac(key, channel_id, approval_id, decision, expires_at)
    if not hmac.compare_digest(expected, str(context["sig"])):
        raise ActionRefused("action_signature_invalid")
    if decision not in DECISIONS:
        raise ActionRefused("action_decision_invalid")
    if now > expires_at:
        raise ActionRefused("action_expired")
    return approval_id, decision
