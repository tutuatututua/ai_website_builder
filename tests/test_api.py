"""Tests for the FastAPI application endpoints."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.anyio
async def test_health_check(client: AsyncClient):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert "version" in data


@pytest.mark.anyio
async def test_design_schema_endpoint(client: AsyncClient):
    resp = await client.get("/api/v1/design/schema")
    assert resp.status_code == 200
    schema = resp.json()
    assert "properties" in schema
    assert "theme" in schema["properties"]
    assert "frontend" in schema["properties"]
    assert "backend" in schema["properties"]
    assert "database" in schema["properties"]


@pytest.mark.anyio
async def test_design_rejects_empty_input(client: AsyncClient):
    resp = await client.post("/api/v1/design", json={"user_input": ""})
    assert resp.status_code == 422  # Pydantic validation error


@pytest.mark.anyio
async def test_design_rejects_short_input(client: AsyncClient):
    resp = await client.post("/api/v1/design", json={"user_input": "short"})
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_design_rejects_missing_input(client: AsyncClient):
    resp = await client.post("/api/v1/design", json={})
    assert resp.status_code == 422
