"""Tests for cost calculations and printers, run against an in-memory database."""

from collections.abc import AsyncGenerator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from spoolman.api.v1 import cost, filament, print_request_public, printer, vendor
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
    app.include_router(printer.router)
    app.include_router(vendor.router)
    app.include_router(filament.router)
    app.include_router(print_request_public.router)
    app.dependency_overrides[get_db_session] = session
    return TestClient(app, raise_server_exceptions=False)


def create_printer(client: TestClient, **changes: object) -> int:
    """Create a printer and return its ID."""
    response = client.post("/printer", json={"name": "X1C", **changes})
    assert response.status_code == 201
    return response.json()["id"]


def create_filament(client: TestClient, vendor_name: str) -> int:
    """Create a filament with a vendor and return its ID."""
    vendor_id = client.post("/vendor", json={"name": vendor_name}).json()["id"]
    response = client.post("/filament", json={"vendor_id": vendor_id, "density": 1.24, "diameter": 1.75})
    assert response.status_code == 200
    return response.json()["id"]


def test_saving_a_calculation_answers_with_the_vendor(client: TestClient):
    """It was stored but answered with a server error, so people saved it again and again."""
    first, second = (create_filament(client, name) for name in ("Bambu", "Prusament"))

    created = client.post("/cost", json={"filament_id": first, "final_price": 20})
    assert created.status_code == 201
    assert created.json()["filament"]["vendor"]["name"] == "Bambu"

    updated = client.patch(f"/cost/{created.json()['id']}", json={"filament_id": second})
    assert updated.status_code == 200
    assert updated.json()["filament"]["vendor"]["name"] == "Prusament"


def test_a_cost_value_can_be_cleared(client: TestClient):
    """A cleared field is sent as null and must not keep its old value next to a new price."""
    created = client.post("/cost", json={"print_time_hours": 5, "labor_time_hours": 2, "final_price": 20}).json()

    updated = client.patch(f"/cost/{created['id']}", json={"labor_time_hours": None, "final_price": 10})

    assert updated.status_code == 200
    stored = client.get(f"/cost/{created['id']}").json()
    assert "labor_time_hours" not in stored
    assert stored["final_price"] == 10


def test_a_cost_update_leaves_out_what_it_does_not_name(client: TestClient):
    """Only the fields of the request change."""
    printer_id = create_printer(client)
    created = client.post(
        "/cost",
        json={"printer_id": printer_id, "print_time_hours": 5, "paid": True, "notes": "Halter"},
    ).json()

    client.patch(f"/cost/{created['id']}", json={"print_time_hours": 6})

    stored = client.get(f"/cost/{created['id']}").json()
    assert stored["print_time_hours"] == 6
    assert stored["printer"]["id"] == printer_id
    assert stored["paid"] is True
    assert stored["notes"] == "Halter"


def test_a_print_request_is_linked_once_and_can_be_released(client: TestClient):
    """A request has one calculation, and a null gives it free for another one."""
    assert client.post("/print-request/public/login", json={"password": PASSWORD}).status_code == 200
    body = {"requester_name": "Max", "title": "Halter", "description": "Ein Halter"}
    body |= {"other_filament_requested": True, "other_filament_description": "PETG"}
    assert client.post("/print-request/public/", json=body).status_code == 201
    first, second = (client.post("/cost", json={}).json()["id"] for _ in range(2))

    assert client.patch(f"/cost/{first}", json={"print_request_id": 1}).json()["print_request_id"] == 1
    assert client.patch(f"/cost/{second}", json={"print_request_id": 1}).status_code == 400

    assert "print_request_id" not in client.patch(f"/cost/{first}", json={"print_request_id": None}).json()
    assert client.patch(f"/cost/{second}", json={"print_request_id": 1}).status_code == 200


def test_paid_is_never_empty(client: TestClient):
    """The column does not allow null, so a null keeps the value instead of failing."""
    created = client.post("/cost", json={"paid": True}).json()

    updated = client.patch(f"/cost/{created['id']}", json={"paid": None})

    assert updated.status_code == 200
    assert updated.json()["paid"] is True


def test_a_printer_value_can_be_cleared(client: TestClient):
    """Clearing the comment or the wattage in the form has to arrive."""
    printer_id = create_printer(client, power_watts=250, comment="0.6 mm nozzle")

    updated = client.patch(f"/printer/{printer_id}", json={"power_watts": None})

    assert updated.status_code == 200
    stored = client.get(f"/printer/{printer_id}").json()
    assert "power_watts" not in stored
    assert stored["comment"] == "0.6 mm nozzle"
    assert stored["name"] == "X1C"


@pytest.mark.parametrize("calculations", [0, 1, 2])
def test_a_printer_can_be_deleted(client: TestClient, calculations: int):
    """Its calculations stay, they are the record of what was charged."""
    printer_id = create_printer(client)
    for _ in range(calculations):
        assert client.post("/cost", json={"printer_id": printer_id, "final_price": 20}).status_code == 201

    assert client.delete(f"/printer/{printer_id}").status_code == 200

    assert client.get(f"/printer/{printer_id}").status_code == 404
    assert [entry["final_price"] for entry in client.get("/cost").json()] == [20] * calculations
