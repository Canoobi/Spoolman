"""Protection against other websites that are open in a browser inside the network."""

from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

READING_METHODS = {"GET", "HEAD", "OPTIONS"}


class ForeignWebsiteGuard:
    """Reject what a page of another website sends.

    The internal API has no login, only the network separates it from the outside. A browser inside that network
    undermines this, and CORS stops only part of it: a POST without a body needs no permission in advance, and
    WebSockets are not covered at all. Browsers name the sending page in `Origin`, and a page cannot forge it.
    """

    def __init__(self, app: ASGIApp, allowed_origins: list[str], unguarded_path: str) -> None:
        """Let `allowed_origins` and everything below `unguarded_path` through."""
        self._app = app
        self._allowed_origins = allowed_origins
        self._unguarded_path = unguarded_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Handle one request or WebSocket."""
        if not self._is_refused(scope):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            response = JSONResponse({"message": "Requests from other websites are not allowed."}, status_code=403)
            await response(scope, receive, send)

    def _is_refused(self, scope: Scope) -> bool:
        if scope["type"] == "http":
            if scope["method"] in READING_METHODS or scope["path"].startswith(self._unguarded_path):
                return False
        elif scope["type"] != "websocket":
            return False
        return self._is_foreign(Headers(scope=scope))

    def _is_foreign(self, headers: Headers) -> bool:
        origin = headers.get("origin")
        # Programs like Moonraker send no origin.
        if origin is None or "*" in self._allowed_origins or origin in self._allowed_origins:
            return False
        if headers.get("sec-fetch-site") == "same-origin":
            return False
        # Without the port, a reverse proxy may have dropped it.
        return _hostname(origin) is None or _hostname(origin) != _hostname("//" + headers.get("host", ""))


def _hostname(address: str) -> str | None:
    try:
        return urlsplit(address).hostname
    except ValueError:
        return None
