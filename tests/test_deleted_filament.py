"""Tests for print requests and calculations whose filament is deleted, run against an in-memory database."""

from collections.abc import AsyncGenerator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from spoolman.api.v1 import cost, filament, print_request, print_request_public, spool
from spoolman.database.database import get_db_session
from spoolman.database.models import Base

PASSWORD = "form-password"  # noqa: S105


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Return a client for the routers, with an empty database behind it."""
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_PASSWORD", PASSWORD)
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_COOKIE_SECRET", "cookie-secret")
    monkeypatch.delenv("SPOOLMAN_PRINT_REQUEST_USER_PASSWORDS", raising=False)

    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async def session() -> AsyncGenerator[AsyncSession, None]:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with session_maker() as db:
            yield db

    app = FastAPI()
    app.include_router(cost.router)
    app.include_router(filament.router)
    app.include_router(spool.router)
    app.include_router(print_request_public.router)
    app.include_router(print_request.router)

    @app.post("/sql")
    async def sql(statement: str) -> None:
        async with session_maker() as db:
            await db.execute(text(statement))
            await db.commit()

    app.dependency_overrides[get_db_session] = session
    client = TestClient(app, raise_server_exceptions=False)
    assert client.post("/print-request/public/login", json={"password": PASSWORD}).status_code == 200
    return client


def create_filament(client: TestClient, name: str) -> int:
    """Create a filament and return its ID."""
    response = client.post("/filament", json={"name": name, "density": 1.24, "diameter": 1.75})
    assert response.status_code == 200
    return response.json()["id"]


def create_request(client: TestClient, *filament_ids: int) -> dict:
    """Submit a print request for the filaments."""
    response = client.post(
        "/print-request/public/",
        json={"requester_name": "Max", "title": "Halter", "description": "x", "filament_ids": list(filament_ids)},
    )
    assert response.status_code == 201
    return response.json()


def filament_names(client: TestClient, public_id: str) -> list[list[str]]:
    """Return the filaments of the request as the admin list, the admin page and the requester see them."""
    listed = client.get("/print-request")
    assert listed.status_code == 200
    page = client.get(f"/print-request/{listed.json()[0]['id']}")
    assert page.status_code == 200
    public = client.get(f"/print-request/public/{public_id}")
    assert public.status_code == 200
    return [
        [item["display_name"] for item in body["filaments"]] for body in (listed.json()[0], page.json(), public.json())
    ]


def test_requests_stay_readable_without_the_deleted_filament(client: TestClient):
    """The list of all print requests failed as soon as one of them named a deleted filament."""
    kept, deleted = create_filament(client, "Schwarz"), create_filament(client, "Rot")
    public_id = create_request(client, kept, deleted)["public_id"]

    assert client.delete(f"/filament/{deleted}").status_code == 200

    assert filament_names(client, public_id) == [["Schwarz"]] * 3


def test_a_new_filament_does_not_slip_into_old_requests(client: TestClient):
    """SQLite hands out the ID of the last deleted filament again."""
    deleted = create_filament(client, "Rot")
    public_id = create_request(client, deleted)["public_id"]
    calculation = client.post("/cost", json={"filament_id": deleted, "final_price": 5}).json()

    client.delete(f"/filament/{deleted}")
    create_filament(client, "Blau")

    assert filament_names(client, public_id) == [[]] * 3
    kept = client.get(f"/cost/{calculation['id']}").json()
    assert (kept.get("filament"), kept["final_price"]) == (None, 5)


def test_requests_that_already_point_nowhere_are_readable(client: TestClient):
    """Databases may still hold links that earlier versions left behind."""
    kept, deleted = create_filament(client, "Schwarz"), create_filament(client, "Rot")
    public_id = create_request(client, kept, deleted)["public_id"]

    client.post("/sql", params={"statement": f"DELETE FROM filament WHERE id = {deleted}"})  # noqa: S608

    assert filament_names(client, public_id) == [["Schwarz"]] * 3


def test_a_filament_with_spools_is_still_kept(client: TestClient):
    """Deleting is refused as before, and the print request keeps its filament."""
    used = create_filament(client, "Schwarz")
    public_id = create_request(client, used)["public_id"]
    assert client.post("/spool", json={"filament_id": used}).status_code == 200

    assert client.delete(f"/filament/{used}").status_code == 403

    assert filament_names(client, public_id) == [["Schwarz"]] * 3
