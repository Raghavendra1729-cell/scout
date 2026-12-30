"""Postgres access. Plain SQL with psycopg."""

import psycopg
from psycopg.rows import dict_row


def connect(database_url):
    """Used as `with db.connect(url) as connection:`. Saves on success, undoes everything on an error."""
    return psycopg.connect(database_url, row_factory=dict_row, connect_timeout=3)


def is_up(database_url):
    try:
        with connect(database_url) as connection:
            connection.execute("select 1")
        return True
    except psycopg.Error:
        return False


def one_at_a_time(connection, number, words):
    """Two requests with the same number and words wait for each other until the first has saved."""
    connection.execute("select pg_advisory_xact_lock(%s, hashtext(%s))", [number, words])


def now(connection):
    return connection.execute("select clock_timestamp() as now").fetchone()["now"]
