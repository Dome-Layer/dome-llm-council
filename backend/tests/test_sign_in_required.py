"""Both deliberation routes refuse callers who are not signed in or not a known service."""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import main

QUESTION = {"question": "Should we renew the supplier contract?"}
SERVICE_KEY = "test-service-key"


@pytest.fixture
def council(monkeypatch):
    """A client plus the list of deliberations that really started."""
    started: list[str] = []

    async def _fake_deliberation(body, **_kwargs):
        started.append(body.question)
        yield json.dumps({"type": "verdict", "summary": "ok"})

    monkeypatch.delenv("AGENT_FLOW_SERVICE_KEY", raising=False)
    main.limiter.reset()
    with (
        patch.object(main, "run_deliberation", _fake_deliberation),
        TestClient(main.app) as client,
    ):
        yield client, started


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-jwt"}])
def test_deliberate_needs_a_signed_in_user(council, headers):
    client, started = council
    assert client.post("/deliberate", json=QUESTION, headers=headers).status_code == 401
    assert started == []


def test_sign_in_is_checked_before_the_question(council):
    client, _ = council
    assert client.post("/deliberate", json={}).status_code == 401


@pytest.mark.parametrize("headers", [{}, {"X-Service-Key": ""}, {"X-Service-Key": "wrong"}])
@pytest.mark.parametrize("configured", ["", SERVICE_KEY])
def test_sync_needs_the_service_key(council, monkeypatch, configured, headers):
    client, started = council
    monkeypatch.setenv("AGENT_FLOW_SERVICE_KEY", configured)
    assert client.post("/deliberate/sync", json=QUESTION, headers=headers).status_code == 401
    assert started == []


def test_sync_accepts_the_service_key_without_a_user(council, monkeypatch):
    client, started = council
    monkeypatch.setenv("AGENT_FLOW_SERVICE_KEY", SERVICE_KEY)
    response = client.post(
        "/deliberate/sync", json=QUESTION, headers={"X-Service-Key": SERVICE_KEY}
    )
    assert response.status_code == 200
    assert response.json() == {"summary": "ok"}
    assert len(started) == 1
