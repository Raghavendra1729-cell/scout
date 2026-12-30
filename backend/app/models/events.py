"""Who did what, when and why. Written in the same transaction as the change itself."""

from psycopg.types.json import Jsonb


def write(connection, actor, action, job_id=None, candidate_id=None, details=None, why=None):
    connection.execute(
        "insert into events (job_id, candidate_id, actor, action, details, why) values (%s, %s, %s, %s, %s, %s)",
        [job_id, candidate_id, actor, action, Jsonb(details) if details is not None else None, why],
    )


def of_candidate(connection, candidate_id, job_id):
    """Everything done about one person, oldest first, with what was done to the rules of their job."""
    return connection.execute(
        """select actor, action, why, details, created_at from events
           where candidate_id = %s
              or (job_id = %s and candidate_id is null and action in ('job added', 'rules approved', 'rule refused'))
           order by id""", [candidate_id, job_id]).fetchall()


def last_action(connection, candidate_id, actions, until):
    """The last of these actions that had happened at that time, or None."""
    row = connection.execute(
        """select action from events where candidate_id = %s and action = any(%s) and created_at <= %s
           order by id desc limit 1""", [candidate_id, actions, until]).fetchone()
    return row and row["action"]


def refused_rules(connection, job_id):
    return [row["text"] for row in connection.execute(
        "select details->>'text' as text from events where job_id = %s and action = 'rule refused'", [job_id])]


def candidate_questions(connection, candidate_id):
    return [row["why"] for row in connection.execute(
        "select why from events where candidate_id = %s and action = 'candidate asked a question' order by id", [candidate_id])]


def warned_about(connection, candidate_id, reason):
    """The warning already given about this very reason, or None."""
    row = connection.execute(
        """select why from events where candidate_id = %s and action = 'reason warned' and details->>'reason' = %s
           order by id desc limit 1""", [candidate_id, reason]).fetchone()
    return row and row["why"]
