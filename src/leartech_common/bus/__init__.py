"""leartech event-bus client — see ~/leartech/Hub/status/event-bus-contract.md.

The wire contract (Envelope) is byte-identical to leartech-bus-common (Go), verified
cross-language in the spike. tenant_id defaults to "system"; the tenancy work fills it
from the caller's token later without changing any call site.
"""

from .bus import Bus, Context, EventHandler
from .envelope import SYSTEM_TENANT, Envelope
from .transport import InMemoryTransport, RedisTransport, Transport

__all__ = [
    "Bus",
    "Context",
    "EventHandler",
    "Envelope",
    "SYSTEM_TENANT",
    "InMemoryTransport",
    "RedisTransport",
    "Transport",
]
