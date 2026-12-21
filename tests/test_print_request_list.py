"""Tests for the list of print requests and the title on their labels."""

from collections.abc import AsyncGenerator
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import StaticPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from spoolman.api.v1 import print_request
from spoolman.api.v1.label import _wrap_title
from spoolman.database.database import get_db_session
from spoolman.database.models import Base, PrintRequest

STATUSES = ["Angefragt", "In Klärung", "Offen", "Abgeschlossen", "Offen"]


@pytest.fixture
def client() -> TestClient:
    """Return a client for five print requests, created one day after the other."""
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async def session() -> AsyncGenerator[AsyncSession, None]:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with session_maker() as db:
            if await db.get(PrintRequest, 1) is None:
                for number, status in enumerate(STATUSES, start=1):
                    db.add(
                        PrintRequest(
                            id=number,
                            public_id=f"public-{number}",
                            created_at=datetime(2026, 12, number),  # noqa: DTZ001
                            requester_name="Kim",
                            title=f"Order {number}",
                            description="Description",
                            other_filament_requested=False,
                            status=status,
                        ),
                    )
                await db.commit()
            yield db

    app = FastAPI()
    app.include_router(print_request.router)
    app.dependency_overrides[get_db_session] = session
    return TestClient(app, raise_server_exceptions=False)


def ids(client: TestClient, **params: object) -> tuple[list[int], str]:
    """Return the IDs on the requested page and the total number of matches."""
    response = client.get("/print-request", params=params)
    assert response.status_code == 200
    return [item["id"] for item in response.json()], response.headers["x-total-count"]


def test_second_page_continues_after_the_first(client: TestClient):
    """The page number of the list had no effect, older orders could not be reached."""
    assert ids(client, limit=2, offset=0) == ([5, 4], "5")
    assert ids(client, limit=2, offset=2) == ([3, 2], "5")
    assert ids(client, limit=2, offset=4) == ([1], "5")


def test_skip_still_works(client: TestClient):
    """Other programs may use the name the parameter had so far."""
    assert ids(client, limit=2, skip=2) == ([3, 2], "5")


def test_status_filter_covers_all_pages(client: TestClient):
    """The total has to match the filter, otherwise the list offers empty pages."""
    assert ids(client, limit=1, status="Offen") == ([5], "2")
    assert ids(client, status="Offen,In Klärung") == ([5, 3, 2], "3")


def test_sorting_covers_all_pages(client: TestClient):
    """The oldest order comes first, not the oldest one of the newest page."""
    assert ids(client, limit=2, sort="created_at:asc") == ([1, 2], "5")
    assert ids(client, limit=2, sort="created_at:desc") == ([5, 4], "5")
    assert ids(client, sort="status:asc") == ([4, 1, 2, 5, 3], "5")


@pytest.mark.parametrize("sort", ["created_at", "created_at:up", "secret:asc"])
def test_unknown_sorting_is_rejected(client: TestClient, sort: str):
    """A typing error is the caller's mistake, not a server error."""
    assert client.get("/print-request", params={"sort": sort}).status_code == 422


def wrap(title: str, max_width: int) -> list[str]:
    """Wrap a title with a font whose letters are all measured the same way as on the label."""
    draw = ImageDraw.Draw(Image.new("1", (400, 200), 1))
    return _wrap_title(title, max_width, ImageFont.load_default(size=20), draw)


def test_label_title_keeps_hyphens_as_they_are():
    """The title was printed as 'LED- Halter'."""
    assert wrap("LED-Halter", 1000) == ["LED-Halter"]
    assert wrap("LED - Halter", 1000) == ["LED - Halter"]


def test_label_title_breaks_at_hyphens():
    """A hyphen remains a place for a line break."""
    assert wrap("Wandhalterung-Fernbedienung", 180) == ["Wandhalterung-", "Fernbedienung"]


def test_label_title_shows_that_it_was_cut():
    """Without a mark nobody notices that the end of the title is missing."""
    lines = wrap(" ".join(["Halterung"] * 9), 120)
    assert len(lines) == 5
    assert all(line == "Halterung" for line in lines[:4])
    assert lines[4].endswith("…")


def test_label_title_that_just_fits_is_not_marked():
    """Five full lines are complete."""
    assert wrap(" ".join(["Halterung"] * 5), 120) == ["Halterung"] * 5
