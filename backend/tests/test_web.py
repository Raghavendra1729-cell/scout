import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    """A stand-in for the React build: a start page and one asset."""
    (tmp_path / "site" / "assets").mkdir(parents=True)
    (tmp_path / "site" / "index.html").write_text("<title>Scout</title>")
    (tmp_path / "site" / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("not for visitors")
    return TestClient(create_app(database_url="unused", static_dir=tmp_path / "site"))


def test_start_page_is_served(client):
    assert "<title>Scout</title>" in client.get("/").text


def test_a_page_address_returns_the_start_page(client):
    response = client.get("/jobs/5")

    assert response.status_code == 200
    assert "<title>Scout</title>" in response.text


def test_built_files_are_served(client):
    assert client.get("/assets/app.js").text == "console.log(1)"


def test_unknown_api_address_is_not_found(client):
    response = client.get("/api/nope")

    assert response.status_code == 404
    assert "<title>" not in response.text


def test_files_outside_the_site_are_not_served(client):
    response = client.get("/%2e%2e/secret.txt")

    assert "not for visitors" not in response.text
