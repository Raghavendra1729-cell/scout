"""The checks of a CV. A row with status 'waiting' is the work still to do: there is no other queue."""

from psycopg.types.json import Jsonb


def add(connection, candidate_id, version_id, status, error=None):
    connection.execute(
        "insert into screenings (candidate_id, rule_version_id, status, error, warnings) values (%s, %s, %s, %s, '[]'::jsonb)",
        [candidate_id, version_id, status, error])


def add_for_job(connection, job_id, version_id):
    """New rules: a new check for every candidate. Earlier checks and their results are left as they are."""
    connection.execute(
        """insert into screenings (candidate_id, rule_version_id, status, error, warnings)
           select c.id, %s, case when c.text is null then 'needs text' else 'waiting' end,
                  case when c.text is null then 'No readable text was found. Paste the text of the CV.' end, '[]'::jsonb
           from candidates c where c.job_id = %s order by c.id""", [version_id, job_id])


def latest(connection, candidate_id, screening_id=None):
    """The newest check with its rules version, or the one asked for."""
    return connection.execute(
        """select s.*, v.number as version from screenings s join rule_versions v on v.id = s.rule_version_id
           where s.candidate_id = %s and s.id = coalesce(%s, s.id) order by s.id desc limit 1""",
        [candidate_id, screening_id]).fetchone()


def hidden_text(connection, candidate_id):
    """The CV as the AI may see it, from the last finished check."""
    return connection.execute(
        "select hidden_text from screenings where candidate_id = %s and status = 'done' order by id desc limit 1",
        [candidate_id]).fetchone()["hidden_text"]


def done(connection, candidate_id):
    """{id: rules version} of every finished check, oldest first."""
    return {row["id"]: row["version"] for row in connection.execute(
        """select s.id, v.number as version from screenings s join rule_versions v on v.id = s.rule_version_id
           where s.candidate_id = %s and s.status = 'done' order by s.id""", [candidate_id])}


def next_waiting(connection):
    row = connection.execute(
        """select s.id from screenings s join candidates c on c.id = s.candidate_id
           where s.status = 'waiting'
             -- only the newest check of a candidate matters
             and s.id = (select max(id) from screenings where candidate_id = s.candidate_id)
             -- an identical CV being checked now: wait, then reuse its result
             and not exists (
                 select 1 from screenings o join candidates oc on oc.id = o.candidate_id
                 where o.status = 'in progress' and o.rule_version_id = s.rule_version_id
                   and oc.job_id = c.job_id and oc.text = c.text)
           order by s.id limit 1""").fetchone()
    return row and row["id"]


def claim(connection, screening_id):
    """Marks a waiting check as ours. None if someone else has it."""
    return connection.execute(
        """update screenings set status = 'in progress', tries = tries + 1, error = null
           where id = %s and status = 'waiting' returning candidate_id, rule_version_id""", [screening_id]).fetchone()


def wait_again(connection, screening_id, was):
    """Back in the queue, if its status is still `was`. Says whether it was."""
    return connection.execute(
        "update screenings set status = 'waiting', tries = 0, error = null where id = %s and status = %s",
        [screening_id, was]).rowcount > 0


def give_back(connection, keep, max_tries):
    """Checks that were cut off go back in the queue, or fail after too many tries. Returns what changed."""
    return connection.execute(
        """update screenings set
               status = case when tries >= %s then 'failed' else 'waiting' end,
               error = case when tries >= %s then 'The check was cut off too many times. Try again.' end
           where status = 'in progress' and not (id = any(%s::bigint[])) returning candidate_id, status""",
        [max_tries, max_tries, list(keep)]).fetchall()


def fail(connection, screening_id, message):
    connection.execute("update screenings set status = 'failed', error = %s where id = %s", [message, screening_id])


def finish(connection, screening_id, hidden_text, hidden_hash, model, prompt_version, warnings):
    connection.execute(
        """update screenings set status = 'done', hidden_text = %s, hidden_hash = %s, model = %s,
                  provider = %s, prompt_version = %s, warnings = %s where id = %s""",
        [hidden_text, hidden_hash, model.name, model.provider, prompt_version, Jsonb(warnings), screening_id])


def finish_like(connection, screening_id, earlier_id):
    """Done with nothing new to check: the text and model come from the earlier check. Returns its warnings."""
    return connection.execute(
        """update screenings s set status = 'done', hidden_text = e.hidden_text, hidden_hash = e.hidden_hash,
                  model = e.model, provider = e.provider, prompt_version = e.prompt_version,
                  warnings = e.warnings, reused_from = e.id
           from screenings e where s.id = %s and e.id = %s returning s.warnings""",
        [screening_id, earlier_id]).fetchone()["warnings"] or []


def set_warnings(connection, screening_id, warnings):
    connection.execute("update screenings set warnings = %s where id = %s", [Jsonb(warnings), screening_id])


def same_cv(connection, candidate, candidate_id, model_name, prompt_version):
    """An earlier check of this same text, made the same way: its hidden text can be used again."""
    return connection.execute(
        """select s.*, c.name, c.contact, c.markers from screenings s join candidates c on c.id = s.candidate_id
           where c.job_id = %s and c.text = %s and s.status = 'done' and s.model = %s and s.prompt_version = %s
             -- someone who typed their own name must not be given another's hidden text
             and (s.candidate_id = %s or %s::text is null)
           order by (s.candidate_id = %s) desc, s.id desc limit 1""",
        [candidate["job_id"], candidate["text"], model_name, prompt_version, candidate_id,
         candidate["applicant_name"], candidate_id]).fetchone()


def any_warned(connection, screening_ids, warning):
    return connection.execute("select 1 from screenings where id = any(%s) and warnings ? %s limit 1",
                              [screening_ids, warning]).fetchone() is not None


def person_warned(connection, candidate_id, warning):
    return connection.execute("select 1 from screenings where candidate_id = %s and warnings ? %s limit 1",
                              [candidate_id, warning]).fetchone() is not None
