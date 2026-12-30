"""Makes the tables and the restricted user the app runs as. Run as the database owner:

    python -m app.setup
"""

import os
from pathlib import Path

import psycopg
from psycopg import sql

APP_USER = "scout_app"
# Rows in these may be changed. Everything else can only be added to, and nothing can be deleted.
CHANGEABLE = ["jobs", "candidates", "screenings", "interviews", "drafts"]


def run(owner_url, app_password):
    schema = (Path(__file__).parent / "models" / "schema.sql").read_text()
    user = sql.Identifier(APP_USER)

    with psycopg.connect(owner_url) as connection:
        connection.execute(schema)

        if not connection.execute("select 1 from pg_roles where rolname = %s", [APP_USER]).fetchone():
            connection.execute(sql.SQL("create role {}").format(user))
        connection.execute(
            sql.SQL("alter role {} login nosuperuser nocreatedb nocreaterole password {}").format(
                user, sql.Literal(app_password)
            )
        )

        connection.execute("revoke create on schema public from public")
        connection.execute(sql.SQL("revoke all on all tables in schema public from {}").format(user))
        connection.execute(sql.SQL("grant usage on schema public to {}").format(user))
        connection.execute(sql.SQL("grant select, insert on all tables in schema public to {}").format(user))
        connection.execute(
            sql.SQL("grant update on {} to {}").format(sql.SQL(", ").join(map(sql.Identifier, CHANGEABLE)), user)
        )


if __name__ == "__main__":
    run(os.environ["OWNER_DATABASE_URL"], os.environ["APP_DB_PASSWORD"])
    print("database ready")
