import os
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from app import setup

# A throwaway Postgres where this user may create databases and roles.
SERVER = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:54329/postgres")
APP_PASSWORD = "test-app-password"
# Tests must never reach the real model.
os.environ.pop("LLM_API_KEY", None)


def _server(sql):
    with psycopg.connect(SERVER, autocommit=True) as connection:
        connection.execute(sql)


@pytest.fixture(scope="session")
def template_database():
    """Tables are made once; each test gets its own copy, because add-only tables cannot be emptied."""
    name = f"scout_template_{uuid.uuid4().hex[:8]}"
    _server(f"create database {name}")
    setup.run(make_conninfo(SERVER, dbname=name), APP_PASSWORD)
    yield name
    _server(f"drop database {name}")


@pytest.fixture
def database(template_database):
    """Two ways in: as the owner of the tables, and as the restricted user the app runs as."""
    name = f"scout_test_{uuid.uuid4().hex[:8]}"
    _server(f"create database {name} template {template_database}")
    yield {
        "owner": make_conninfo(SERVER, dbname=name),
        "app": make_conninfo(SERVER, dbname=name, user="scout_app", password=APP_PASSWORD),
    }
    _server(f"drop database {name} with (force)")


PASSCODE = "open-sesame"


@pytest.fixture
def model():
    from fake_model import FakeModel

    return FakeModel()


@pytest.fixture
def app(database, tmp_path, model):
    from app.main import create_app

    return create_app(
        database_url=database["app"], static_dir=tmp_path / "site", passcode=PASSCODE, session_secret="test-secret",
        model=model, files_dir=tmp_path / "files",
    )


@pytest.fixture
def visitor(app):
    """Not logged in. https, because the session cookie is only sent over https."""
    return TestClient(app, base_url="https://testserver")


@pytest.fixture
def manager(app):
    client = TestClient(app, base_url="https://testserver")
    assert client.post("/api/login", json={"passcode": PASSCODE, "name": "Asha"}).status_code == 200
    return client
