"""Jobs."""

import secrets

from psycopg.types.json import Jsonb


def get(connection, job_id, lock=False):
    """`lock`: nobody else can change this job, or approve rules for it, until we have saved."""
    return connection.execute(
        "select id, title, description, intake from jobs where id = %s" + (" for update" if lock else ""), [job_id]).fetchone()


def state(connection, job_id):
    return connection.execute(
        "select closed_at is not null as closed, is_sample from jobs where id = %s", [job_id]).fetchone()


def shown(connection):
    """Every job on the home page, newest first."""
    return connection.execute("select id, title, is_sample from jobs where not archived order by id desc").fetchall()


def add(connection, title, description, is_sample=False):
    return connection.execute(
        "insert into jobs (title, description, apply_token, is_sample) values (%s, %s, %s, %s) returning id",
        [title, description, secrets.token_urlsafe(24), is_sample]).fetchone()["id"]


def just_added(connection, actor, title, description):
    """The same job, added by the same person a moment ago: a double click."""
    return connection.execute(
        """select j.id from jobs j join events e on e.job_id = j.id and e.action = 'job added'
           where e.actor = %s and j.title = %s and j.description = %s and j.created_at > now() - interval '10 seconds'
             and not exists (select 1 from rule_versions v where v.job_id = j.id)
           order by j.id desc limit 1""", [actor, title, description]).fetchone()


def save_intake(connection, job_id, intake):
    """Scout's questions about the job, the answers, and the lines that became no rule."""
    connection.execute("update jobs set intake = %s where id = %s", [Jsonb(intake), job_id])


def set_closed(connection, job_id, closed):
    connection.execute("update jobs set closed_at = case when %s then now() end where id = %s", [closed, job_id])


def by_apply_link(connection, token):
    return connection.execute(
        "select id, title, closed_at is null and not archived as open from jobs where apply_token = %s", [token]).fetchone()


def apply_token(connection, job_id):
    return connection.execute("select apply_token from jobs where id = %s", [job_id]).fetchone()["apply_token"]


def sample(connection):
    """The sample job in use, and whether it was made in the last minute."""
    return connection.execute(
        """select id, created_at > now() - interval '1 minute' as recent from jobs
           where is_sample and not archived order by id desc limit 1""").fetchone()


def archive_samples(connection):
    connection.execute("update jobs set archived = true where is_sample")
