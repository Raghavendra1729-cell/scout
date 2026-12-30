"""No password: anyone types a name and is in. The name is written in the record and is not verified."""

import pytest
from fastapi.testclient import TestClient

from app.controllers import auth
from app.models import db
from app.main import create_app


def login(client, name="Asha"):
    return client.post("/api/login", json={"name": name})


def test_a_name_is_all_it_takes(visitor):
    assert login(visitor, name="  Asha  ").status_code == 200

    assert visitor.get("/api/me").json() == {"name": "Asha"}


def test_cookie_is_protected(visitor):
    cookie = login(visitor).headers["set-cookie"].lower()

    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=strict" in cookie


def test_login_is_recorded(visitor, database):
    login(visitor)

    with db.connect(database["app"]) as connection:
        [event] = connection.execute("select actor, action from events").fetchall()
    assert event == {"actor": "Asha", "action": "logged in"}


@pytest.mark.parametrize("name", ["", "   ", "x" * 81])
def test_a_name_is_required(visitor, name):
    assert login(visitor, name=name).status_code == 422


@pytest.mark.parametrize("address", ["/api/me", "/api/home", "/api/jobs/1"])
def test_manager_pages_need_a_login(visitor, address):
    assert visitor.get(address).status_code == 401


def test_a_changed_cookie_is_refused(visitor):
    login(visitor)
    value = visitor.cookies["scout_session"]
    visitor.cookies.clear()
    visitor.cookies.set("scout_session", "x" + value[1:])

    assert visitor.get("/api/me").status_code == 401


def test_a_session_runs_out(visitor, monkeypatch):
    login(visitor)
    later = auth.time.time() + auth.SESSION_SECONDS + 1
    monkeypatch.setattr(auth.time, "time", lambda: later)

    assert visitor.get("/api/me").status_code == 401


def test_logout_ends_the_session(manager):
    manager.post("/api/logout")

    assert manager.get("/api/me").status_code == 401


@pytest.mark.parametrize(
    "method, address",
    [("post", "/api/jobs"), ("put", "/api/jobs/1/rules"), ("post", "/api/jobs/1/approve")],
)
def test_changes_need_a_login(visitor, method, address):
    assert getattr(visitor, method)(address, json={}).status_code == 401


def test_login_is_off_without_a_session_secret(database, tmp_path, monkeypatch):
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    app = create_app(database_url=database["app"], static_dir=tmp_path, session_secret="")

    response = login(TestClient(app, base_url="https://testserver"))

    assert response.status_code == 503
    assert "SESSION_SECRET" in response.json()["detail"]
