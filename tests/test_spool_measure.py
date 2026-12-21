"""Tests for weighing a spool, run against an in-memory database."""

from collections.abc import AsyncGenerator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from spoolman.api.v1 import filament, spool
from spoolman.database.database import get_db_session
from spoolman.database.models import Base


@pytest.fixture
def client() -> TestClient:
    """Return a client for the routers, with an empty database behind it."""
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async def session() -> AsyncGenerator[AsyncSession, None]:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with session_maker() as db:
            yield db

    app = FastAPI()
    app.include_router(filament.router)
    app.include_router(spool.router)
    app.dependency_overrides[get_db_session] = session
    return TestClient(app, raise_server_exceptions=False)


def create_spool(client: TestClient, **filament_fields: float) -> int:
    """Create a spool with 1000 g of a new filament and return its ID."""
    fields = {"name": "PLA", "density": 1.24, "diameter": 1.75, "weight": 1000, **filament_fields}
    filament_id = client.post("/filament", json=fields).json()["id"]
    return client.post("/spool", json={"filament_id": filament_id}).json()["id"]


def test_weighing_needs_the_empty_weight(client: TestClient) -> None:
    """Without the weight of the empty spool nobody knows how much filament is left."""
    spool_id = create_spool(client)

    response = client.put(f"/spool/{spool_id}/measure", json={"weight": 700})

    assert response.status_code == 400
    assert response.json() == {"message": "Weight of the empty spool is not set."}
    assert client.get(f"/spool/{spool_id}").json()["used_weight"] == 0


def test_weighing_with_the_empty_weight_of_the_filament(client: TestClient) -> None:
    """The empty weight of the filament counts for all its spools."""
    spool_id = create_spool(client, spool_weight=200)

    response = client.put(f"/spool/{spool_id}/measure", json={"weight": 700})

    assert response.status_code == 200
    assert response.json()["used_weight"] == 500
