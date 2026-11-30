"""A widget channel's allowed origins (K-15-0001 karar 4, fail-closed).

Each entry is one exact origin: scheme, host and optional port; no path, query, user, wildcard
or CSP keyword. https only; http only for a host in ALLOWED_INTERNAL_HOSTS (the 17-2
OIDC_ALLOW_HTTP pattern). An empty list is refused: a widget with no page may load nowhere.
The list becomes the widget page's `frame-ancestors` and the iframe's postMessage check.
"""

import re
from urllib.parse import urlsplit

from ffcore.channels.kinds import MAX_ORIGINS
from ffcore.core.config import Settings

_HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$")


class OriginRefused(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _one(value: object, settings: Settings) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OriginRefused("channel_origin_invalid", "An origin is a non-empty text.")
    raw = value.strip()
    if any(c.isspace() or c in ";,'\"*" for c in raw):
        raise OriginRefused("channel_origin_invalid", f"Not an origin: {raw[:80]}")
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        raise OriginRefused("channel_origin_invalid", f"Not an origin: {raw[:80]}") from None
    host = (parts.hostname or "").lower()
    if (
        parts.scheme not in ("https", "http")
        or not host
        or not _HOST.match(host)
        or parts.username is not None
        or parts.password is not None
        or parts.path not in ("", "/")
        or parts.query
        or parts.fragment
    ):
        raise OriginRefused(
            "channel_origin_invalid",
            f"Not an origin (scheme://host[:port], no path): {raw[:80]}",
        )
    if parts.scheme == "http":
        internal = {h.rstrip(".").lower() for h in settings.allowed_internal_hosts}
        if host not in internal:
            raise OriginRefused(
                "channel_origin_http_refused",
                f"http is accepted only for a host in ALLOWED_INTERNAL_HOSTS: {host}",
            )
    return f"{parts.scheme}://{host}" + (f":{port}" if port is not None else "")


def normalize_origins(values: list, settings: Settings) -> list[str]:
    if not values:
        raise OriginRefused(
            "channel_origins_required", "A widget needs at least one allowed origin."
        )
    out: list[str] = []
    for value in values:
        origin = _one(value, settings)
        if origin not in out:
            out.append(origin)
    if len(out) > MAX_ORIGINS:
        raise OriginRefused(
            "channel_origins_too_many", f"At most {MAX_ORIGINS} origins per channel."
        )
    return out
