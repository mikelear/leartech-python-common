"""Producer side of Maestro — POST /api/event_maestro/announce_event.

Ported from leartech-maestro-service/client-libraries/python/maestro/client.py, but
rewritten to use httpx instead of uplink (we already have httpx + pydantic + fastapi
in-tree; adding uplink would be a fifth HTTP client).

Usage:

    async with httpx.AsyncClient() as http:
        client = MaestroClient(
            base_url="http://maestro:8080",
            http_client=http,
            token_provider=lambda: mint_s2s_token(),
        )
        await client.announce(AnnounceEventRequest(
            name="loan.approved", producedBy="lending-api", annotations={"loanId": "123"},
        ))
"""

from __future__ import annotations

from collections.abc import Callable

import httpx

from .schemas import AnnounceEventRequest

_ANNOUNCE_PATH = "/api/event_maestro/announce_event"


class MaestroClient:
    """Thin httpx wrapper around Maestro's announce endpoint.

    - `base_url` — Maestro root (e.g. ``http://maestro.platform.svc:8080``).
    - `http_client` — reuse an existing ``httpx.AsyncClient`` for connection pooling
      and shared telemetry; if omitted, one is created + closed with the client.
    - `token_provider` — sync callable returning a bearer token (typically the s2s mint).
      Called on every request so token rotation is transparent to callers. When ``None``
      no Authorization header is sent (useful for tests + unauthenticated dev clusters).
    """

    def __init__(
        self,
        base_url: str,
        http_client: httpx.AsyncClient | None = None,
        token_provider: Callable[[], str] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token_provider = token_provider
        self._external_client = http_client is not None
        self._http = http_client if http_client is not None else httpx.AsyncClient()

    async def announce(self, event: AnnounceEventRequest) -> None:
        """POST the event to Maestro. Raises ``httpx.HTTPStatusError`` on non-2xx."""
        headers: dict[str, str] = {}
        if self._token_provider is not None:
            headers["Authorization"] = f"Bearer {self._token_provider()}"
        response = await self._http.post(
            self._base_url + _ANNOUNCE_PATH,
            json=event.model_dump(mode="json"),
            headers=headers,
        )
        response.raise_for_status()

    async def aclose(self) -> None:
        """Close the underlying httpx client — only if we own it (see __init__)."""
        if not self._external_client:
            await self._http.aclose()

    async def __aenter__(self) -> MaestroClient:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()
