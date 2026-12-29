"""Who did what, when and why. Written in the same transaction as the change itself."""

from psycopg.types.json import Jsonb


def write(connection, actor, action, job_id=None, candidate_id=None, details=None, why=None):
    connection.execute(
        "insert into events (job_id, candidate_id, actor, action, details, why) values (%s, %s, %s, %s, %s, %s)",
        [job_id, candidate_id, actor, action, Jsonb(details) if details is not None else None, why],
    )
