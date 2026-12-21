"""Tests for the public print request form, run against an in-memory database."""

from collections.abc import AsyncGenerator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from spoolman.api.v1 import print_request_public
from spoolman.database.database import get_db_session
from spoolman.database.models import Base

PATH = "/print-request/public"
PASSWORD = "form-password"  # noqa: S105


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Return a client for the form, with an empty database behind it."""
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
    app.include_router(print_request_public.router)
    app.dependency_overrides[get_db_session] = session
    return TestClient(app, raise_server_exceptions=False)


def login(client: TestClient) -> None:
    """Log in with the shared password."""
    assert client.post(f"{PATH}/login", json={"password": PASSWORD}).status_code == 200


def request_body(**changes: object) -> dict:
    """Return a valid request that needs no filament from the database."""
    return {
        "requester_name": "Max",
        "title": "Halter",
        "description": "Ein Halter",
        "other_filament_requested": True,
        "other_filament_description": "PETG schwarz",
        **changes,
    }


def test_creates_a_request(client: TestClient):
    """A valid request is stored and can be opened again."""
    login(client)

    created = client.post(f"{PATH}/", json=request_body())

    assert created.status_code == 201
    assert client.get(f"{PATH}/{created.json()['public_id']}").json()["title"] == "Halter"


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"filament_ids": [999]}, "gibt es nicht mehr"),
        ({"other_filament_requested": False}, "mindestens ein Filament"),
        ({"other_filament_description": None}, "Filament beschreiben"),
    ],
    ids=["filament no longer exists", "no filament chosen", "other filament not described"],
)
def test_explains_an_invalid_filament_choice(client: TestClient, changes: dict, reason: str):
    """The form shows the detail text, a server error would leave the visitor without a reason."""
    login(client)

    response = client.post(f"{PATH}/", json=request_body(**changes))

    assert response.status_code == 422
    assert reason in response.json()["detail"]


def test_rejects_a_cookie_with_special_characters(client: TestClient):
    """A broken cookie means logged out, not a server error."""
    response = client.get(f"{PATH}/form-data", headers={"Cookie": "spoolman_pr_session=abc.ü".encode("latin-1")})

    assert response.status_code == 401
