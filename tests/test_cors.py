"""Tests for which other websites a browser may let access the API."""

import pytest

from spoolman import env


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SPOOLMAN_CORS_ORIGIN", raising=False)
    monkeypatch.delenv("SPOOLMAN_DEBUG_MODE", raising=False)


def test_no_other_website_is_allowed_by_default():
    # The internal API has no login. If every origin were allowed, any website
    # opened inside the network could read and delete all data.
    assert env.get_allowed_cors_origins() == []


@pytest.mark.parametrize("value", ["FALSE", "false", "0", ""])
def test_can_be_switched_off_explicitly(monkeypatch: pytest.MonkeyPatch, value: str):
    monkeypatch.setenv("SPOOLMAN_CORS_ORIGIN", value)

    assert env.get_allowed_cors_origins() == []


def test_reads_a_list_with_spaces_as_shown_in_env_example(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SPOOLMAN_CORS_ORIGIN", "http://one.example:1, http://two.example:2")

    assert env.get_allowed_cors_origins() == ["http://one.example:1", "http://two.example:2"]


def test_every_website_can_still_be_allowed_on_request(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SPOOLMAN_CORS_ORIGIN", "*")

    assert env.get_allowed_cors_origins() == ["*"]


def test_debug_mode_allows_the_local_development_server(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SPOOLMAN_DEBUG_MODE", "TRUE")

    assert env.get_allowed_cors_origins() == ["http://localhost:5173", "http://127.0.0.1:5173"]
