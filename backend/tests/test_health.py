import os

from fastapi.testclient import TestClient

from app.main import create_app

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:54329/postgres")
# Port 1 has no database behind it.
NO_DB = "postgresql://postgres:s3cret-pw@127.0.0.1:1/postgres"


def test_health_says_app_and_database_are_up(tmp_path):
    client = TestClient(create_app(database_url=TEST_DB, static_dir=tmp_path))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"app": "ok", "database": "ok"}


def test_health_fails_when_database_is_down_without_leaking_details(tmp_path):
    client = TestClient(create_app(database_url=NO_DB, static_dir=tmp_path))

    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"app": "ok", "database": "down"}
    assert "s3cret-pw" not in response.text
