"""Tests for renaming a location, run against an in-memory database."""

from collections.abc import AsyncGenerator
from urllib.parse import quote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from spoolman.api.v1 import filament, other, spool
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
            await db.commit()

    app = FastAPI()
    app.include_router(filament.router)
    app.include_router(other.router)
    app.include_router(spool.router)
    app.dependency_overrides[get_db_session] = session
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("name", ["Shelf 1/2", "Box#2", "Was?", "50 %"])
def test_rename_reaches_the_location_with_a_special_name(client: TestClient, name: str) -> None:
    """Only the spools in this very location move."""
    filament_id = client.post("/filament", json={"name": "PLA", "density": 1.24, "diameter": 1.75}).json()["id"]
    for location in (name, "Box"):
        client.post("/spool", json={"filament_id": filament_id, "location": location})

    response = client.patch(f"/location/{quote(name, safe='')}", json={"name": "New"})

    assert response.status_code == 200
    assert sorted(client.get("/location").json()) == ["Box", "New"]
