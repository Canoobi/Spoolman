"""Tests for serving the built user interface."""

import warnings
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from spoolman.client import SinglePageApplication


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    (tmp_path / "index.html").write_text('<script src="./app.js"></script>')
    (tmp_path / "app.js").write_text("start()")
    return TestClient(SinglePageApplication(directory=str(tmp_path), base_path=""))


def test_files_are_served_without_deprecated_arguments(client: TestClient) -> None:
    """An argument that Starlette announced to remove turned every file into an error 500 after an update."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        response = client.get("/app.js")

    assert response.status_code == 200
    assert response.text == "start()"


def test_an_unchanged_file_is_not_sent_again(client: TestClient) -> None:
    etag = client.get("/app.js").headers["etag"]

    assert client.get("/app.js", headers={"If-None-Match": etag}).status_code == 304


def test_unknown_paths_open_the_page_itself(client: TestClient) -> None:
    response = client.get("/spool/show/1")

    assert response.status_code == 200
    assert response.text == '<script src="/app.js"></script>'
