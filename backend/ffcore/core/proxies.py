"""FOLLOWUP-252: the client's address behind a trusted reverse proxy.

uvicorn's ProxyHeadersMiddleware rewrites the ASGI `client` from `X-Forwarded-For` when the peer is
one of TRUSTED_PROXIES (the rightmost address no trusted proxy added), so every reader of
`request.client.host` (audit `ip`, the widget exchange limit, API key `allowed_cidrs` and its
failure bucket) gets the same address from one place (ARCH-09). uvicorn's own implicit trust of
127.0.0.1 is off (`--no-proxy-headers` in the Dockerfile): this setting is the only source.
"""

from collections.abc import Callable

from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from ffcore.core.config import Settings


class TrustedProxyHeaders:
    """Builds the uvicorn middleware on the first request from the settings the request
    dependency uses (an override in tests applies too); empty TRUSTED_PROXIES trusts no one."""

    def __init__(self, app, settings: Callable[[], Settings]) -> None:
        self.app = app
        self.settings = settings
        self._inner = None

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if self._inner is None:
            self._inner = ProxyHeadersMiddleware(
                self.app, trusted_hosts=list(self.settings().trusted_proxies)
            )
        return await self._inner(scope, receive, send)
