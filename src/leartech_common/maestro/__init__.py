"""leartech Maestro client — Tier-2 durable event broker.

Sits alongside `leartech_common.bus` (Tier-1 Redis pub/sub). Same "wire is the
contract" ethos: byte-shape of AnnounceEventRequest / ConsumeEventRequest matches
the Maestro OpenAPI spec (ported from leartech-maestro-service/client-libraries/python).

Producer:  await MaestroClient(base_url, token_provider=...).announce(AnnounceEventRequest(...))
Consumer:  app.include_router(create_maestro_router({"my.event": my_handler}))
"""

from .client import MaestroClient
from .router import create_maestro_router
from .schemas import AnnounceEventRequest, ConsumeEventRequest

__all__ = [
    "AnnounceEventRequest",
    "ConsumeEventRequest",
    "MaestroClient",
    "create_maestro_router",
]
