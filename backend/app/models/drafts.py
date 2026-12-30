"""Texts a person approves: the advert, the message to send with it, and the letters."""

from psycopg.types.json import Jsonb


def add_advert(connection, job_id, words, rules_version, actor):
    """`words` is {"advert": text, "outreach": text}, already approved by `actor`."""
    for kind, text in words.items():
        connection.execute(
            """insert into drafts (job_id, kind, text, terms, approved_by, approved_at)
               values (%s, %s, %s, %s, %s, now())""",
            [job_id, kind, text.strip(), Jsonb({"rules_version": rules_version}), actor])


def advert(connection, job_id):
    """{"advert": newest row, "outreach": newest row}, or empty."""
    return {row["kind"]: row for row in connection.execute(
        """select distinct on (kind) kind, text, approved_by, terms from drafts
           where job_id = %s and kind in ('advert', 'outreach') order by kind, id desc""", [job_id])}


def add_letter(connection, job_id, candidate_id, kind, text):
    connection.execute("insert into drafts (job_id, candidate_id, kind, text) values (%s, %s, %s, %s)",
                       [job_id, candidate_id, kind, text])


def letter(connection, candidate_id):
    """The newest offer or rejection."""
    return connection.execute(
        """select id, kind, text, approved_by, approved_at, sent_by, sent_at from drafts
           where candidate_id = %s and kind in ('offer', 'rejection') order by id desc limit 1""", [candidate_id]).fetchone()


def lock_letter(connection, letter_id):
    return connection.execute(
        "select * from drafts where id = %s and kind in ('offer', 'rejection') for update", [letter_id]).fetchone()


def edit(connection, letter_id, text):
    """Changed words need approving again."""
    connection.execute("update drafts set text = %s, approved_by = null, approved_at = null where id = %s", [text, letter_id])


def approve(connection, letter_id, actor):
    connection.execute("update drafts set approved_by = %s, approved_at = now() where id = %s", [actor, letter_id])


def mark_sent(connection, letter_id, actor):
    connection.execute("update drafts set sent_by = %s, sent_at = now() where id = %s", [actor, letter_id])
