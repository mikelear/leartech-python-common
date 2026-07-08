"""Maestro wire schemas — ported from leartech-maestro-service/client-libraries/python/maestro/schemas/inputs.py.

The two DTOs are the byte-shape Maestro speaks over HTTP:

  AnnounceEventRequest  — POST body producers send to /api/event_maestro/announce_event.
  ConsumeEventRequest   — body Maestro delivers to consumer /consume_event routes.

Field names are camelCase to match the OpenAPI contract (producedBy, producedTime,
actionedBy). Pydantic v2 populates by field name; Maestro serialises/deserialises the
same shape, so no aliasing is needed as long as the field names match verbatim.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AnnounceEventRequest(BaseModel):
    """Producer -> Maestro. `annotations` is a flat str:str map (Maestro's contract)."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    producedBy: str  # noqa: N815 — wire field is camelCase (Maestro OpenAPI contract)
    annotations: dict[str, str]
    actionedBy: str | None = None  # noqa: N815 — wire field is camelCase


class ConsumeEventRequest(BaseModel):
    """Maestro -> consumer /consume_event. `producedTime` is RFC3339 (datetime on the wire)."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    producedTime: datetime  # noqa: N815 — wire field is camelCase
    annotations: dict[str, str]
    actionedBy: str | None = None  # noqa: N815 — wire field is camelCase
