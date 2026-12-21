"""Tests for filtering by names that contain a comma, run against an in-memory database."""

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
    """Return a client with spools at the locations "Shelf, top", "Box" and nowhere."""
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
    app.include_router(spool.router)
    app.dependency_overrides[get_db_session] = session
    client = TestClient(app, raise_server_exceptions=False)
    filament_id = client.post("/filament", json={"name": "Red, matt", "density": 1.24, "diameter": 1.75}).json()["id"]
    client.post("/spool", json={"filament_id": filament_id, "location": "Shelf, top"})
    client.post("/spool", json={"filament_id": filament_id, "location": "Box"})
    client.post("/spool", json={"filament_id": filament_id})
    return client


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ('"Shelf, top"', ["Shelf, top"]),
        ('"Shelf, top","Box"', ["Shelf, top", "Box"]),
        ('"Shelf, top",', ["Shelf, top", None]),
        ("top,Box", ["Shelf, top", "Box"]),
        ('"Box', []),
        ('"', []),
        ("", [None]),
    ],
)
def test_spools_by_location(client: TestClient, location: str, expected: list[str]) -> None:
    """A comma inside quotes belongs to the name, any other comma separates terms."""
    spools = client.get("/spool", params={"location": location}).json()

    assert [item.get("location") for item in spools] == expected


def test_filaments_by_name(client: TestClient) -> None:
    """The filament list understands the same quoted names."""
    filaments = client.get("/filament", params={"name": '"Red, matt"'}).json()

    assert [item["name"] for item in filaments] == ["Red, matt"]
