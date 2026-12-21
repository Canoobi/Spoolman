"""Tests for files attached to print requests, run against an in-memory database and a temporary data directory."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from spoolman import env, print_request_files
from spoolman.api.v1 import print_request, print_request_public
from spoolman.api.v1.router import itemnotfounderror_exception_handler
from spoolman.database.database import get_db_session
from spoolman.database.models import Base
from spoolman.exceptions import ItemNotFoundError

PASSWORDS = '{"Max":"max-password","Erika":"erika-password"}'
STL = b"solid part\nendsolid part\n"


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FastAPI:
    """Return an app with the print request routers, an empty database and an empty data directory."""
    monkeypatch.setenv("SPOOLMAN_DIR_DATA", str(tmp_path))
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_USER_PASSWORDS", PASSWORDS)
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_COOKIE_SECRET", "cookie-secret")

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
    app.add_exception_handler(ItemNotFoundError, itemnotfounderror_exception_handler)
    app.dependency_overrides[get_db_session] = session
    return app


def login(app: FastAPI, name: str) -> TestClient:
    """Return a client signed in to the public form."""
    client = TestClient(app)
    response = client.post("/print-request/public/login", json={"password": f"{name.lower()}-password"})
    assert response.status_code == 200
    return client


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Return a client for the requester Max."""
    return login(app, "Max")


@pytest.fixture
def public_id(client: TestClient) -> str:
    """Return the public ID of a new print request by Max."""
    response = client.post(
        "/print-request/public/",
        json={"requester_name": "Max", "title": "Halter", "description": "x", "filament_ids": [],
              "other_filament_requested": True, "other_filament_description": "egal"},
    )
    assert response.status_code == 201
    assert response.json()["files"] == []
    return response.json()["public_id"]


def upload(client: TestClient, public_id: str, name: str = "halter.stl", content: bytes = STL):
    """Attach a file to a print request."""
    return client.post(f"/print-request/public/{public_id}/files", params={"name": name}, content=content)


def stored_files(tmp_path: Path) -> list[Path]:
    """Return everything below the directory of the attached files."""
    return [path for path in (tmp_path / "print_request_files").rglob("*") if path.is_file()]


def test_attached_file_is_listed_and_downloadable(client: TestClient, public_id: str) -> None:
    response = upload(client, public_id, "Halter für Öl.stl")

    assert response.status_code == 201
    [file] = response.json()["files"]
    assert file["name"] == "Halter für Öl.stl"
    assert file["size"] == len(STL)
    assert client.get(f"/print-request/public/{public_id}").json()["files"] == [file]

    [listed] = client.get("/print-request").json()
    assert listed["files"] == [file]
    download = client.get(f"/print-request/{listed['id']}/files/{file['id']}")
    assert download.status_code == 200
    assert download.content == STL
    assert download.headers["content-disposition"].startswith("attachment;")
    assert download.headers["content-type"] == "application/octet-stream"
    assert download.headers["x-content-type-options"] == "nosniff"


def test_name_never_becomes_a_path(client: TestClient, public_id: str, tmp_path: Path) -> None:
    response = upload(client, public_id, "../../..\\evil\n.stl")

    assert response.status_code == 201
    assert response.json()["files"][0]["name"] == "evil.stl"
    [stored] = stored_files(tmp_path)
    assert "evil" not in stored.name


@pytest.mark.parametrize("name", ["part.stl", "part.3MF", "part.step", "part.STP"])
def test_printable_formats_are_accepted(client: TestClient, public_id: str, name: str) -> None:
    assert upload(client, public_id, name).status_code == 201


@pytest.mark.parametrize(
    "name",
    ["page.html", "script.svg", "halter", ".stl", "", "x" * 300 + ".stl", "parts.zip", "photo.png", "plan.pdf"],
)
def test_unsuitable_names_are_refused(client: TestClient, public_id: str, name: str, tmp_path: Path) -> None:
    assert upload(client, public_id, name).status_code == 422
    assert stored_files(tmp_path) == []


def test_empty_file_is_refused(client: TestClient, public_id: str, tmp_path: Path) -> None:
    assert upload(client, public_id, content=b"").status_code == 422
    assert stored_files(tmp_path) == []


def test_too_large_file_is_refused_and_leaves_nothing_behind(
    client: TestClient, public_id: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(print_request_files, "MAX_FILE_SIZE", 10)

    response = upload(client, public_id)

    assert response.status_code == 413
    assert stored_files(tmp_path) == []
    assert client.get(f"/print-request/public/{public_id}").json()["files"] == []


def test_total_storage_is_limited(
    client: TestClient, public_id: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_STORAGE_MB", "1")
    half = b"x" * (600 * 1024)
    [file] = upload(client, public_id, content=half).json()["files"]

    response = upload(client, public_id, content=half)

    assert response.status_code == 507
    assert "voll" in response.json()["detail"]
    assert len(stored_files(tmp_path)) == 1
    client.delete(f"/print-request/public/{public_id}/files/{file['id']}")
    assert upload(client, public_id, content=half).status_code == 201


@pytest.mark.parametrize("value", ["", "viel", "0", "-5"])
def test_unusable_storage_limit_falls_back_to_the_default(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_STORAGE_MB", value)

    assert env.get_print_request_storage_limit() == 5000 * 1024 * 1024


def test_admin_can_delete_files_of_finished_requests(client: TestClient, public_id: str, tmp_path: Path) -> None:
    [file] = upload(client, public_id).json()["files"]
    request_id = client.get("/print-request").json()[0]["id"]
    client.post(f"/print-request/{request_id}/reject", json={"rejection_reason": "x"})

    response = client.delete(f"/print-request/{request_id}/files/{file['id']}")

    assert response.status_code == 200
    assert response.json()["files"] == []
    assert stored_files(tmp_path) == []
    assert client.delete(f"/print-request/{request_id}/files/{file['id']}").status_code == 404


def test_number_of_files_is_limited(client: TestClient, public_id: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(print_request_files, "MAX_FILES", 1)

    assert upload(client, public_id).status_code == 201
    assert upload(client, public_id).status_code == 422


def test_removed_file_is_gone(client: TestClient, public_id: str, tmp_path: Path) -> None:
    [file] = upload(client, public_id).json()["files"]

    response = client.delete(f"/print-request/public/{public_id}/files/{file['id']}")

    assert response.status_code == 200
    assert response.json()["files"] == []
    assert stored_files(tmp_path) == []


def test_only_the_requester_may_change_the_files(app: FastAPI, client: TestClient, public_id: str) -> None:
    [file] = upload(client, public_id).json()["files"]
    other = login(app, "Erika")

    assert upload(other, public_id).status_code == 403
    assert other.delete(f"/print-request/public/{public_id}/files/{file['id']}").status_code == 403
    assert upload(TestClient(app), public_id).status_code == 401
    assert TestClient(app).delete(f"/print-request/public/{public_id}/files/{file['id']}").status_code == 401


def test_files_belong_to_their_request(client: TestClient, public_id: str) -> None:
    [file] = upload(client, public_id).json()["files"]
    other = client.post(
        "/print-request/public/",
        json={"requester_name": "Max", "title": "Zweiter", "description": "x", "filament_ids": [],
              "other_filament_requested": True, "other_filament_description": "egal"},
    ).json()["public_id"]
    other_id = next(item["id"] for item in client.get("/print-request").json() if item["public_id"] == other)

    assert client.delete(f"/print-request/public/{other}/files/{file['id']}").status_code == 404
    assert client.get(f"/print-request/{other_id}/files/{file['id']}").status_code == 404


def test_finished_request_accepts_no_changes(client: TestClient, public_id: str) -> None:
    [file] = upload(client, public_id).json()["files"]
    request_id = client.get("/print-request").json()[0]["id"]
    assert client.post(f"/print-request/{request_id}/reject", json={"rejection_reason": "x"}).status_code == 200

    assert upload(client, public_id).status_code == 409
    assert client.delete(f"/print-request/public/{public_id}/files/{file['id']}").status_code == 409


def test_missing_file_on_disk_is_reported(client: TestClient, public_id: str, tmp_path: Path) -> None:
    [file] = upload(client, public_id).json()["files"]
    request_id = client.get("/print-request").json()[0]["id"]
    for stored in stored_files(tmp_path):
        stored.unlink()

    assert client.get(f"/print-request/{request_id}/files/{file['id']}").status_code == 404
