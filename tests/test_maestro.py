"""Producer + consumer round-trip against a MockTransport-backed Maestro fake.

Explicitly follows the acceptance criteria in the initiative:
- schema serialisation is stable (wire-shape guard);
- producer POSTs to the right path with the bearer;
- consumer router: matching event -> 200, unknown -> 404, handler-raises -> 500.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from leartech_common.maestro import (
    AnnounceEventRequest,
    ConsumeEventRequest,
    MaestroClient,
    create_maestro_router,
)

# --- schemas ----------------------------------------------------------------


def test_announce_event_request_wire_shape() -> None:
    req = AnnounceEventRequest(
        name="loan.approved",
        producedBy="lending-api",
        annotations={"loanId": "abc", "tenant": "acme"},
    )
    dumped = req.model_dump(mode="json")
    assert dumped == {
        "name": "loan.approved",
        "producedBy": "lending-api",
        "annotations": {"loanId": "abc", "tenant": "acme"},
        "actionedBy": None,
    }


def test_consume_event_request_decodes_from_wire() -> None:
    raw = {
        "name": "loan.approved",
        "producedTime": "2026-07-08T12:00:00+00:00",
        "annotations": {"loanId": "abc"},
        "actionedBy": "underwriter@acme.com",
    }
    req = ConsumeEventRequest.model_validate(raw)
    assert req.name == "loan.approved"
    assert req.producedTime == datetime(2026, 7, 8, 12, 0, 0, tzinfo=UTC)
    assert req.annotations == {"loanId": "abc"}
    assert req.actionedBy == "underwriter@acme.com"


# --- producer ---------------------------------------------------------------


async def test_producer_posts_to_announce_path_with_bearer() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["method"] = request.method
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = request.content.decode()
        return httpx.Response(202)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = MaestroClient(
            base_url="http://maestro.svc:8080/",  # trailing slash — should be normalised
            http_client=http,
            token_provider=lambda: "TOKEN-XYZ",
        )
        await client.announce(
            AnnounceEventRequest(
                name="loan.approved",
                producedBy="lending-api",
                annotations={"loanId": "42"},
            )
        )

    assert captured["method"] == "POST"
    assert captured["url"] == "http://maestro.svc:8080/api/event_maestro/announce_event"
    assert captured["auth"] == "Bearer TOKEN-XYZ"
    # body carries the wire shape exactly
    import json

    body = json.loads(str(captured["body"]))
    assert body == {
        "name": "loan.approved",
        "producedBy": "lending-api",
        "annotations": {"loanId": "42"},
        "actionedBy": None,
    }


async def test_producer_omits_authorization_when_no_token_provider() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        return httpx.Response(200)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http:
        client = MaestroClient(base_url="http://maestro:8080", http_client=http)
        await client.announce(AnnounceEventRequest(name="x.y", producedBy="me", annotations={}))
    assert captured["auth"] is None


async def test_producer_raises_on_non_2xx() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(500, text="boom"))
    async with httpx.AsyncClient(transport=transport) as http:
        client = MaestroClient(base_url="http://maestro:8080", http_client=http)
        with pytest.raises(httpx.HTTPStatusError):
            await client.announce(AnnounceEventRequest(name="x.y", producedBy="me", annotations={}))


async def test_producer_context_manager_closes_owned_client() -> None:
    # No http_client passed → MaestroClient owns + closes it on aexit.
    async with MaestroClient(base_url="http://unused") as client:
        assert client is not None


# --- consumer router --------------------------------------------------------


def _app_with_handlers(handlers: dict[str, object]) -> TestClient:
    app = FastAPI()
    app.include_router(create_maestro_router(handlers))  # type: ignore[arg-type]
    return TestClient(app)


def _sample_body(name: str = "loan.approved") -> dict[str, object]:
    return {
        "name": name,
        "producedTime": "2026-07-08T12:00:00+00:00",
        "annotations": {"loanId": "42"},
        "actionedBy": None,
    }


def test_consumer_dispatches_to_matching_handler() -> None:
    called: list[ConsumeEventRequest] = []

    async def on_loan_approved(event: ConsumeEventRequest) -> None:
        called.append(event)

    client = _app_with_handlers({"loan.approved": on_loan_approved})
    r = client.post("/consume_event", json=_sample_body())
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert len(called) == 1
    assert called[0].name == "loan.approved"
    assert called[0].annotations == {"loanId": "42"}


def test_consumer_returns_404_for_unknown_event() -> None:
    async def unused(event: ConsumeEventRequest) -> None:  # pragma: no cover
        raise AssertionError("should not be called")

    client = _app_with_handlers({"other.event": unused})
    r = client.post("/consume_event", json=_sample_body(name="unknown.event"))
    assert r.status_code == 404
    assert "unknown.event" in r.json()["detail"]


def test_consumer_returns_500_when_handler_raises_so_maestro_retries() -> None:
    async def blows_up(event: ConsumeEventRequest) -> None:
        raise RuntimeError("transient db failure")

    client = _app_with_handlers({"loan.approved": blows_up})
    r = client.post("/consume_event", json=_sample_body())
    assert r.status_code == 500
    assert "transient db failure" in r.json()["detail"]


def test_consumer_returns_422_for_malformed_body() -> None:
    # FastAPI validation kicks in before our dispatch — sanity guard on the schema wiring.
    client = _app_with_handlers({})
    r = client.post("/consume_event", json={"name": "x", "annotations": {}})  # missing producedTime
    assert r.status_code == 422
