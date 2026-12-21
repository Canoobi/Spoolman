"""Tests for how often a wrong password may be tried at the public print request portal."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from spoolman.api.v1 import print_request_public
from spoolman.login_limit import LoginLimiter, client_key

LOGIN = "/print-request/public/login"
VISITOR = {"X-Forwarded-For": "203.0.113.7, 172.18.0.1"}


class Clock:
    """A clock the tests can move."""

    def __init__(self) -> None:
        """Start at zero."""
        self.now = 0.0

    def __call__(self) -> float:
        """Return the current time."""
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> TestClient:
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_PASSWORD", "gemeinsam")
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_USER_PASSWORDS", '{"Alex": "geheimnis-ä"}')
    monkeypatch.setenv("SPOOLMAN_PRINT_REQUEST_COOKIE_SECRET", "nur-fuer-tests")
    monkeypatch.setattr(print_request_public, "login_limiter", LoginLimiter(attempts=3, window=60, clock=clock))
    app = FastAPI()
    app.include_router(print_request_public.router)
    return TestClient(app, client=("172.18.0.5", 50000))


def _login(client: TestClient, password: str, headers: dict[str, str] = VISITOR) -> int:
    return client.post(LOGIN, json={"password": password}, headers=headers).status_code


def test_accepts_the_shared_and_the_personal_password(client: TestClient):
    assert _login(client, "gemeinsam") == 200
    assert _login(client, "geheimnis-ä") == 200


def test_blocks_after_too_many_wrong_passwords(client: TestClient):
    assert [_login(client, "falsch") for _ in range(4)] == [401, 401, 401, 429]


def test_a_blocked_visitor_learns_nothing_from_the_right_password(client: TestClient):
    for _ in range(3):
        _login(client, "falsch")

    response = client.post(LOGIN, json={"password": "gemeinsam"}, headers=VISITOR)

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert "set-cookie" not in response.headers


def test_the_block_ends_by_itself(client: TestClient, clock: Clock):
    for _ in range(3):
        _login(client, "falsch")

    clock.now = 59.5
    assert _login(client, "gemeinsam") == 429
    clock.now = 60.5
    assert _login(client, "gemeinsam") == 200


def test_right_passwords_never_block(client: TestClient):
    assert {_login(client, "gemeinsam") for _ in range(10)} == {200}


def test_a_right_password_forgives_earlier_typos(client: TestClient):
    codes = [
        _login(client, password) for password in ["falsch", "falsch", "gemeinsam", "falsch", "falsch", "gemeinsam"]
    ]

    assert codes == [401, 401, 200, 401, 401, 200]


def test_other_visitors_can_still_log_in(client: TestClient):
    for _ in range(4):
        _login(client, "falsch")

    assert _login(client, "gemeinsam", {"X-Forwarded-For": "198.51.100.4, 172.18.0.1"}) == 200


def test_an_invented_address_does_not_help(client: TestClient):
    # A visitor can send the header too. The proxies append the real address behind it.
    codes = [
        _login(client, "falsch", {"X-Forwarded-For": f"192.0.2.{number}, 203.0.113.7, 172.18.0.1"})
        for number in range(4)
    ]

    assert codes == [401, 401, 401, 429]


@pytest.mark.parametrize(
    ("forwarded_for", "peer", "expected"),
    [
        (None, "172.18.0.5", "172.18.0.5"),
        ("203.0.113.7, 172.18.0.1", "172.18.0.5", "203.0.113.7"),
        ("192.168.10.20, 172.18.0.1", "172.18.0.5", "192.168.10.20"),
        ("unsinn, 172.18.0.1", "172.18.0.5", "172.18.0.1"),
        ("2001:db8:1:2:aaaa::1, 172.18.0.1", "172.18.0.5", "2001:db8:1:2::/64"),
        ("203.0.113.7", "198.51.100.9", "198.51.100.9"),
        (None, None, "unknown"),
    ],
)
def test_names_the_visitor_behind_the_proxies(forwarded_for: str | None, peer: str | None, expected: str):
    assert client_key(forwarded_for, peer) == expected


def test_forgets_visitors_whose_attempts_are_over(clock: Clock):
    limiter = LoginLimiter(attempts=3, window=60, clock=clock)
    for number in range(50):
        limiter.record_failure(f"visitor-{number}")
    clock.now = 61
    limiter.record_failure("last")

    assert limiter.tracked == 1
