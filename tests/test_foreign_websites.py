"""Tests for requests that a page of another website sends from inside the network."""

import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route, WebSocketRoute
from starlette.testclient import TestClient
from starlette.websockets import WebSocket, WebSocketDisconnect

from spoolman.foreign_websites import ForeignWebsiteGuard

PUBLIC = "/api/v1/print-request/public/"
ACCEPT = "/api/v1/print-request/1/accept"
OWN = "http://192.168.1.5:7912"
LIVE = "ws://192.168.1.5:7912/api/v1/"
FOREIGN = "https://foreign.example"


def make_client(allowed_origins: list[str]) -> TestClient:
    async def answer(_request) -> PlainTextResponse:  # noqa: ANN001
        return PlainTextResponse("done")

    async def live(socket: WebSocket) -> None:
        await socket.accept()
        await socket.send_text("data")
        await socket.close()

    app = Starlette(
        routes=[
            Route("/{path:path}", answer, methods=["GET", "POST", "PATCH", "DELETE"]),
            WebSocketRoute("/api/v1/", live),
        ],
    )
    app.add_middleware(ForeignWebsiteGuard, allowed_origins=allowed_origins, unguarded_path=PUBLIC)
    return TestClient(app, base_url=OWN)


@pytest.fixture
def client() -> TestClient:
    return make_client([])


@pytest.mark.parametrize("origin", [FOREIGN, "null", "http://192.168.1.6:7912"])
def test_foreign_website_cannot_accept_a_request(client: TestClient, origin: str):
    # Needs no body and therefore no preflight: CORS alone would let it through.
    assert client.post(ACCEPT, headers={"Origin": origin}).status_code == 403


def test_own_interface_works(client: TestClient):
    assert client.post(ACCEPT, headers={"Origin": OWN}).status_code == 200


def test_own_interface_works_behind_a_proxy_that_drops_the_port(client: TestClient):
    headers = {"Origin": "https://spoolman.example:8443", "Host": "spoolman.example"}

    assert client.post(ACCEPT, headers=headers).status_code == 200


def test_own_interface_works_behind_a_proxy_that_changes_the_host(client: TestClient):
    headers = {"Origin": "https://spoolman.example", "Host": "localhost:8000", "Sec-Fetch-Site": "same-origin"}

    assert client.post(ACCEPT, headers=headers).status_code == 200


def test_programs_without_a_website_work(client: TestClient):
    assert client.post(ACCEPT).status_code == 200


def test_reading_is_left_to_cors(client: TestClient):
    assert client.get("/api/v1/spool", headers={"Origin": FOREIGN}).status_code == 200


def test_public_portal_is_left_to_its_login(client: TestClient):
    assert client.post(PUBLIC + "login", headers={"Origin": FOREIGN}).status_code == 200


@pytest.mark.parametrize("allowed", [["*"], [FOREIGN]])
def test_allowed_website_works(allowed: list[str]):
    assert make_client(allowed).post(ACCEPT, headers={"Origin": FOREIGN}).status_code == 200


def test_foreign_website_gets_no_live_updates(client: TestClient):
    # Browsers do not apply CORS to WebSockets.
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(LIVE, headers={"Origin": FOREIGN}) as socket,
    ):
        socket.receive_text()


@pytest.mark.parametrize("headers", [{}, {"Origin": OWN}])
def test_own_interface_and_programs_get_live_updates(client: TestClient, headers: dict[str, str]):
    with client.websocket_connect(LIVE, headers=headers) as socket:
        assert socket.receive_text() == "data"
