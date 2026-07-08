"""Consumer side of Maestro — the FastAPI router mounted at ``POST /consume_event``.

Ported from leartech-maestro-service/client-libraries/python/maestro/router.py: same
shape, no uplink / no dependency-manager class. Handlers are a plain
``dict[event_name, async_handler]`` — one dispatch, no framework magic.

Semantics:

- 200 → the handler ran and returned. Maestro considers the event delivered.
- 404 → we don't know that event name. Maestro will NOT retry (misconfiguration,
  not transient). Return early so a subscriber typo doesn't get retried forever.
- 500 → the handler raised. Maestro WILL retry — that's the point of the durable
  tier; transient handler failures (DB blip, downstream slow) become another attempt.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, HTTPException, status

from .schemas import ConsumeEventRequest

EventHandler = Callable[[ConsumeEventRequest], Awaitable[None]]

_log = logging.getLogger(__name__)


def create_maestro_router(handlers: dict[str, EventHandler]) -> APIRouter:
    """Return a FastAPI router exposing POST /consume_event dispatching to `handlers`.

    `handlers` maps ``event.name`` -> async callable. The map is captured by reference,
    so callers can mutate it at runtime if a service wants to register new handlers
    after startup (matches the reference's dependency-manager pattern without imposing one).
    """
    router = APIRouter()

    @router.post("/consume_event", status_code=status.HTTP_200_OK)
    async def consume_event(body: ConsumeEventRequest) -> dict[str, str]:
        handler = handlers.get(body.name)
        if handler is None:
            # 404 = misconfigured subscriber. Maestro will not retry unknown events.
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"no handler registered for event '{body.name}'",
            )
        try:
            await handler(body)
        except Exception as exc:  # noqa: BLE001 — handler owns its exception surface
            # 500 makes Maestro retry — the whole point of the durable tier.
            _log.exception("maestro handler for %s failed", body.name)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"handler for '{body.name}' failed: {exc}",
            ) from exc
        return {"status": "ok"}

    return router
