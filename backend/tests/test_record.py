"""The record is add-only, and Postgres enforces it."""

import psycopg
import pytest
from psycopg import errors

from app import setup
from app.models import db, events

ADD_ONLY = ["events", "rule_versions", "rules", "results", "messages", "decisions", "llm_calls"]
CHANGES = ["update {t} set created_at = now()", "delete from {t}", "truncate {t} cascade"]


def add_event(url):
    with db.connect(url) as connection:
        events.write(connection, actor="Asha", action="job added", why="new role")


def read_events(url):
    with db.connect(url) as connection:
        return connection.execute("select actor, action, why, created_at from events").fetchall()


def test_app_user_can_add_and_read_an_event(database):
    add_event(database["app"])

    [event] = read_events(database["app"])

    assert (event["actor"], event["action"], event["why"]) == ("Asha", "job added", "new role")
    assert event["created_at"] is not None


@pytest.mark.parametrize("table", ADD_ONLY)
@pytest.mark.parametrize("change", CHANGES)
def test_app_user_is_refused(database, table, change):
    with psycopg.connect(database["app"]) as connection:
        with pytest.raises(errors.InsufficientPrivilege):
            connection.execute(change.format(t=table))


@pytest.mark.parametrize("table", ADD_ONLY)
@pytest.mark.parametrize("change", CHANGES)
def test_even_the_owner_is_stopped_by_a_trigger(database, table, change):
    with psycopg.connect(database["owner"]) as connection:
        with pytest.raises(errors.RaiseException, match="add-only"):
            connection.execute(change.format(t=table))


def test_an_event_is_still_there_after_every_attempt(database):
    add_event(database["app"])
    before = read_events(database["owner"])

    for url in (database["app"], database["owner"]):
        for change in CHANGES + ["truncate jobs cascade"]:
            with pytest.raises((errors.InsufficientPrivilege, errors.RaiseException)):
                with psycopg.connect(url) as connection:
                    connection.execute(change.format(t="events"))

    assert read_events(database["owner"]) == before


@pytest.mark.parametrize(
    "attempt",
    [
        "alter table events disable trigger all",
        "drop table events",
        "set session_replication_role = replica",
        "create table mine (id int)",
    ],
)
def test_app_user_cannot_switch_the_protection_off(database, attempt):
    with psycopg.connect(database["app"]) as connection:
        with pytest.raises(errors.InsufficientPrivilege):
            connection.execute(attempt)


def test_app_user_can_change_ordinary_rows_but_not_delete_them(database):
    with psycopg.connect(database["app"], autocommit=True) as connection:
        connection.execute("insert into jobs (title, description, apply_token) values ('Nurse', 'Ward', 't1')")
        connection.execute("update jobs set title = 'Staff nurse'")
        with pytest.raises(errors.InsufficientPrivilege):
            connection.execute("delete from jobs")


def test_app_user_is_not_a_superuser(database):
    with psycopg.connect(database["app"]) as connection:
        row = connection.execute(
            "select rolsuper, rolcreatedb, rolcreaterole from pg_roles where rolname = current_user"
        ).fetchone()

    assert row == (False, False, False)


def test_running_setup_again_keeps_the_data(database):
    add_event(database["app"])

    setup.run(database["owner"], "test-app-password")

    assert len(read_events(database["app"])) == 1
