"""Tests for the dates a print request collects on its way, run against an in-memory database."""

from collections.abc import AsyncGenerator
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from spoolman.api.v1 import print_request, print_request_public
from spoolman.database import print_request as print_request_db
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
    app.include_router(print_request_public.router)
    app.include_router(print_request.router)
    app.dependency_overrides[get_db_session] = session
    client = TestClient(app, raise_server_exceptions=False)
    assert client.post("/print-request/public/login", json={"password": PASSWORD}).status_code == 200
    return client


def create_request(client: TestClient) -> tuple[str, str]:
    """Submit a print request and return its admin URL and the URL of the requester."""
    response = client.post(
        "/print-request/public/",
        json={
            "requester_name": "Max",
            "title": "Halter",
            "description": "x",
            "other_filament_requested": True,
            "other_filament_description": "PETG",
        },
    )
    assert response.status_code == 201
    internal_id = client.get("/print-request").json()[0]["id"]
    return f"/print-request/{internal_id}", f"/print-request/public/{response.json()['public_id']}"


def set_status(client: TestClient, url: str, status: str) -> dict:
    """Pick a status in the admin form."""
    response = client.patch(url, json={"status": status})
    assert response.status_code == 200
    return response.json()


def test_an_accepted_request_no_longer_looks_rejected(client: TestClient):
    """The requester still read the date and the reason of the withdrawn rejection."""
    admin, public = create_request(client)
    client.post(f"{admin}/reject", json={"rejection_reason": "Kein Material"})
    rejected = client.get(public).json()
    assert rejected["rejected_at"] is not None
    assert rejected["rejection_reason"] == "Kein Material"

    client.post(f"{admin}/accept")

    accepted = client.get(public).json()
    assert (accepted["status"], accepted["rejected_at"], accepted["rejection_reason"]) == ("Offen", None, None)
    assert client.get(admin).json()["rejection_reason"] == "Kein Material"


def test_a_reopened_request_no_longer_looks_completed(client: TestClient):
    """A request that goes back to work has no completion date for the requester."""
    admin, public = create_request(client)
    set_status(client, admin, "Abgeschlossen")
    assert client.get(public).json()["completed_at"] is not None

    set_status(client, admin, "In Bearbeitung")

    assert client.get(public).json()["completed_at"] is None


def test_the_status_field_sets_the_same_dates_as_the_buttons(client: TestClient):
    """Accepting or rejecting through the form left the dates empty."""
    admin, _public = create_request(client)

    rejected = set_status(client, admin, "Abgelehnt")
    assert rejected["rejected_at"] is not None
    assert rejected["accepted_at"] is None

    assert set_status(client, admin, "In Bearbeitung")["accepted_at"] is not None


def test_a_question_does_not_count_as_accepted(client: TestClient):
    """Only a request that is being worked on has been accepted."""
    admin, _public = create_request(client)

    assert set_status(client, admin, "In Klärung")["accepted_at"] is None


def test_saving_without_a_new_status_keeps_the_dates(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    """The form always sends the status, even if only the notes changed. Rejecting again counts anew."""
    admin, _public = create_request(client)
    days = iter(range(1, 20))
    monkeypatch.setattr(print_request_db, "now_for_print_requests", lambda: datetime(2026, 1, next(days)))  # noqa: DTZ001

    first = set_status(client, admin, "Abgelehnt")["rejected_at"]
    assert set_status(client, admin, "Abgelehnt")["rejected_at"] == first
    set_status(client, admin, "Offen")
    assert set_status(client, admin, "Abgelehnt")["rejected_at"] > first
