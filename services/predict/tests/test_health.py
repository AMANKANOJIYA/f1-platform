from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_health_returns_200(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert "status" in body
    assert "services" in body
    assert "timestamp_ms" in body


@pytest.mark.asyncio
async def test_health_loaded_models_empty(client):
    resp = await client.get("/health")
    body = resp.json()
    assert "loaded_models" in body
    assert body["loaded_models"] == {}


@pytest.mark.asyncio
async def test_models_returns_empty_list(client):
    resp = await client.get("/models")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_model_history_returns_empty(client):
    resp = await client.get("/models/laptime/history")
    assert resp.status_code == 200
    body = resp.json()
    assert body["model_name"] == "laptime"
    assert body["versions"] == []
