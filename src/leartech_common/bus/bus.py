"""The API every service uses: publish(ctx, ...) / subscribe(topic, handler).
`ctx` carries identity + trace — tenant_id="system" today, the token's tenant/sub
later, and the tenant_filter on subscribe is the scoping slot (no-op now)."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any

from .envelope import SYSTEM_TENANT, Envelope
from .transport import Transport


@dataclasses.dataclass
class Context:
    tenant_id: str = SYSTEM_TENANT
    correlation_id: str = ""


EventHandler = Callable[[Context, Envelope], None]


class Bus:
    def __init__(self, transport: Transport, *, source: str) -> None:
        self._t = transport
        self._source = source

    def publish(self, ctx: Context, type: str, payload: dict[str, Any], *, topic: str) -> Envelope:
        env = Envelope(
            type=type,
            source=self._source,
            payload=payload,
            tenant_id=ctx.tenant_id,
            correlation_id=ctx.correlation_id,
        ).normalized()
        self._t.publish(topic, env.to_json())
        return env

    def subscribe(self, topic: str, handler: EventHandler, *, tenant_filter: str | None = None) -> None:
        def _raw(data: bytes) -> None:
            env = Envelope.from_json(data)
            if tenant_filter is not None and env.tenant_id != tenant_filter:
                return  # tenancy scoping slot — no-op today, enforced later
            handler(Context(tenant_id=env.tenant_id, correlation_id=env.correlation_id), env)

        self._t.subscribe(topic, _raw)

    def close(self) -> None:
        self._t.close()
