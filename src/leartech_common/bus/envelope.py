"""The wire contract — ONE envelope, byte-identical JSON in Python + Go.

Every event on the bus is an Envelope serialized to JSON. `payload` is
type-specific and opaque to the bus. `tenant_id` defaults to "system" today; the
auth work fills it from the caller's validated token later WITHOUT touching this
shape or any call site — the slot already exists.
"""

from __future__ import annotations

import dataclasses
import json
import uuid
from datetime import UTC, datetime
from typing import Any

SYSTEM_TENANT = "system"
_FIELDS = ("id", "type", "source", "ts", "tenant_id", "correlation_id", "payload")


@dataclasses.dataclass(frozen=True)
class Envelope:
    type: str  # dotted, past-tense: "initiative.fired", "run.completed"
    source: str  # emitting service: "orchestrator"
    payload: dict[str, Any]
    id: str = ""  # uuid hex — auto if empty
    ts: str = ""  # RFC3339 — auto if empty
    tenant_id: str = SYSTEM_TENANT  # the tenancy slot (system today)
    correlation_id: str = ""  # ties a causal chain (chat -> run -> done)

    def normalized(self) -> Envelope:
        return dataclasses.replace(
            self,
            id=self.id or uuid.uuid4().hex,
            ts=self.ts or datetime.now(UTC).isoformat(),
            correlation_id=self.correlation_id or uuid.uuid4().hex,
        )

    def to_json(self) -> bytes:
        return json.dumps({k: getattr(self, k) for k in _FIELDS}, separators=(",", ":")).encode()

    @staticmethod
    def from_json(raw: bytes | str) -> Envelope:
        d = json.loads(raw)
        return Envelope(**{k: d.get(k) for k in _FIELDS})
