"""Postgres access. Plain SQL with psycopg."""

import psycopg


def is_up(database_url):
    try:
        with psycopg.connect(database_url, connect_timeout=3) as connection:
            connection.execute("select 1")
        return True
    except psycopg.Error:
        return False
