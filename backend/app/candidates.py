"""What is saved about one candidate: adding a CV, and reading back the check, the chat and the history."""

import uuid

from psycopg.types.json import Jsonb

from app import db, events, extract, results as grouping


def add(state, job_id, actor, file, applicant=(None, None)):
    """Saves one file as a candidate waiting to be checked. Raises extract.Refused if it is outside the limits."""
    file_name = (file.filename or "cv").replace("\x00", "")[-200:]
    data = file.file.read(extract.MAX_BYTES + 1)

    text, warning, unreadable = None, None, None
    try:
        found = extract.read(data, file_name)
        text, warning = found.text, found.warning
    except extract.Unreadable as error:
        unreadable = str(error)

    # The stored name is ours: the uploaded name is never used as a path.
    state.files_dir.mkdir(parents=True, exist_ok=True)
    path = state.files_dir / f"{uuid.uuid4().hex}{extract.kind(file_name)}"
    path.write_bytes(data)

    with db.connect(state.database_url) as connection:
        # Locked, so new rules cannot be approved between reading the version and adding the candidate.
        connection.execute("select 1 from jobs where id = %s for update", [job_id])
        version_id = connection.execute(
            "select id from rule_versions where job_id = %s order by number desc limit 1", [job_id]).fetchone()["id"]
        candidate_id = connection.execute(
            """insert into candidates (job_id, file_path, file_name, text, text_source, read_warning,
                                       applicant_name, applicant_contact)
               values (%s, %s, %s, %s, %s, %s, %s, %s) returning id""",
            [job_id, path.name, file_name, text, "file" if text else None, warning, *applicant]).fetchone()["id"]
        connection.execute(
            """insert into screenings (candidate_id, rule_version_id, status, error, warnings)
               values (%s, %s, %s, %s, %s)""",
            [candidate_id, version_id, "needs text" if unreadable else "waiting", unreadable, Jsonb([])])
        events.write(connection, actor, "applied" if applicant[0] else "cv uploaded", job_id=job_id, candidate_id=candidate_id,
                     details={"file_name": file_name})
        if unreadable:
            events.write(connection, "Scout", "cv unreadable", job_id=job_id, candidate_id=candidate_id,
                         why=unreadable)
    return {"id": candidate_id, "file_name": file_name} | ({"unreadable": True} if unreadable else {})


def person(connection, candidate_id):
    """What mask.py needs to hide this person's details."""
    return connection.execute(
        "select job_id, name, markers, applicant_name, applicant_contact from candidates where id = %s",
        [candidate_id]).fetchone()


def latest_screening(connection, candidate_id):
    return connection.execute(
        """select s.*, v.number as version from screenings s join rule_versions v on v.id = s.rule_version_id
           where s.candidate_id = %s order by s.id desc limit 1""", [candidate_id]).fetchone()


def chat_so_far(connection, candidate_id):
    """The latest invitation's state, with every message of every chat with this candidate."""
    latest = connection.execute(
        """select i.id, i.status, i.warning, c.invite_token from interviews i
           join candidates c on c.id = i.candidate_id where i.candidate_id = %s order by i.id desc limit 1""",
        [candidate_id]).fetchone()
    if latest is None:
        return None
    said = connection.execute(
        """select m.id, m.sender as "from", m.text, m.follow_up_reason as reason, m.created_at as at
           from messages m join interviews i on i.id = m.interview_id where i.candidate_id = %s order by m.id""",
        [candidate_id]).fetchall()
    return {"status": latest["status"], "warning": latest["warning"],
            "path": f"/chat/{latest['invite_token']}", "messages": said}


def questions_asked(connection, candidate_id):
    """What the candidate asked in the chat. Scout does not answer, so the manager must see it."""
    said = [row["why"] for row in connection.execute(
        "select why from events where candidate_id = %s and action = 'candidate asked a question' order by id", [candidate_id])]
    return list(dict.fromkeys(said))  # asked twice in the same words, shown once


def suggestion_for(connection, candidate_id, interview, results, to_ask):
    """Only after a chat whose answers were read. Before that there is nothing to suggest."""
    if not (results and interview and interview["status"] == "assessed"):
        return None
    return grouping.suggest(connection, candidate_id, results, to_ask)


def stamp(connection, candidate_id, screening):
    """Changes whenever the results or the decisions on the candidate's page change."""
    last = connection.execute(
        """select (select max(id) from results where candidate_id = %(id)s) as result,
                  (select max(id) from decisions where candidate_id = %(id)s) as decision""", {"id": candidate_id}).fetchone()
    return f"{screening['id']}-{last['result'] or 0}-{last['decision'] or 0}"


def history(connection, job_id, candidate_id):
    """Everything about one candidate, oldest first, with each check's own results."""
    entries = connection.execute(
        """select actor, action, why, details, created_at as at from events
           where candidate_id = %s
              or (job_id = %s and candidate_id is null and action in ('job added', 'rules approved'))
           order by id""", [candidate_id, job_id]).fetchall()
    checks = connection.execute(
        """select s.id, v.number as version from screenings s join rule_versions v on v.id = s.rule_version_id
           where s.candidate_id = %s and s.status = 'done' order by s.id""", [candidate_id]).fetchall()
    versions = {check["id"]: check["version"] for check in checks}

    history = []
    for entry in entries:
        details = entry.pop("details") or {}
        entry.update(version=details.get("version") or details.get("rules_version"), choice=details.get("choice"),
                     score=details.get("score"), suggested=details.get("suggested"),
                     file_name=details.get("file_name"), question=details.get("question"),
                     answer=details.get("answer") if entry["action"] == "asked why" else None, results=None)
        if entry["action"] == "cv checked":
            # Records made before the id was saved: a candidate had only one check then.
            screening_id = details.get("screening_id") or (checks[0]["id"] if len(checks) == 1 else None)
            if screening_id in versions:
                entry.update(version=versions[screening_id], results=_found(connection, screening_id))
        elif entry["action"] == "chat assessed":
            entry.update(results=_said(connection, details["interview_id"]))
        history.append(entry)
    return history


def _found(connection, screening_id):
    """What one CV check found, as shown in the history."""
    return [{key: row[key] for key in ("kind", "rule", "outcome", "reason", "quote", "flag", "kept_from")}
            for row in grouping.cv_results(connection, screening_id)]


def _said(connection, interview_id):
    """What one assessed chat found."""
    return connection.execute(
        """select r.kind, r.text as rule, res.outcome, res.reason, res.quote, res.flag
           from messages m join results res on res.message_id = m.id or (res.message_id is null and res.rule_id = m.rule_id
                and res.candidate_id = (select candidate_id from interviews where id = m.interview_id))
           join rules r on r.id = res.rule_id
           where m.interview_id = %s and res.source = 'chat'
           group by res.id, r.id order by r.id""", [interview_id]).fetchall()
