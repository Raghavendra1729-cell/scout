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
