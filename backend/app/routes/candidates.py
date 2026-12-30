"""Uploading CVs and seeing what was found. All need the manager's name."""

import secrets
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from pydantic import AfterValidator, BaseModel, Field
from psycopg.types.json import Jsonb

from app import chat, db, events, extract, fairness, hide, results as grouping, why
from app.ai.client import ModelError
from app.routes.letters import latest as latest_letter
from app.routes.manager import Manager

router = APIRouter(prefix="/api")
MAX_AT_ONCE = 30


class PastedText(BaseModel):
    text: str = Field(max_length=extract.MAX_CHARS)


def latest_screening(connection, candidate_id):
    return connection.execute(
        """select s.*, v.number as version from screenings s join rule_versions v on v.id = s.rule_version_id
           where s.candidate_id = %s order by s.id desc limit 1""", [candidate_id]).fetchone()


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


def _readable(hidden_text, markers):
    """The CV for checking a quoted line: names and pronouns put back. Contact details, address, age and
    gender stay hidden, because there is no login and anyone with the site can open this page."""
    back = ("[NAME_", "[TITLE_", "[PRONOUN_")
    return hidden_text and hide.restore(hidden_text, {m: v for m, v in (markers or {}).items() if m.startswith(back)})


def add_cv(state, job_id, actor, file, applicant=(None, None)):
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


def _reason(value):
    value = value.strip()
    if not value:
        raise ValueError("A reason is required.")
    return value


class Decision(BaseModel):
    choice: Literal["yes", "no"]
    reason: Annotated[str, Field(max_length=2000), AfterValidator(_reason)]
    seen: str  # what the manager had on screen, as given by GET /candidates/{id}
    keep: bool = False  # save the reason although Scout warned about it


def _seen(connection, candidate_id, screening):
    """Changes whenever the results or the decisions on the candidate's page change."""
    last = connection.execute(
        """select (select max(id) from results where candidate_id = %(id)s) as result,
                  (select max(id) from decisions where candidate_id = %(id)s) as decision""", {"id": candidate_id}).fetchone()
    return f"{screening['id']}-{last['result'] or 0}-{last['decision'] or 0}"


def _suggestion(connection, candidate_id, interview, results, to_ask):
    """Only after a chat whose answers were read. Before that there is nothing to suggest."""
    if not (results and interview and interview["status"] == "assessed"):
        return None
    return grouping.suggestion(results, to_ask, grouping.flagged(connection, candidate_id))


@router.post("/candidates/{candidate_id}/decision", status_code=201)
def decide(candidate_id: int, body: Decision, name: Manager, request: Request, response: Response):
    """Only a person decides. A new decision is added; earlier ones stay.

    A reason that looks unfair is pointed out once. The manager can change it or keep it: never blocked."""
    state = request.app.state
    with db.connect(state.database_url) as connection:
        found = connection.execute(
            "select job_id, name, markers, applicant_name, applicant_contact from candidates where id = %s",
            [candidate_id]).fetchone()
        if found is None:
            raise HTTPException(404, "This candidate does not exist. Go back to the home page.")
        warned = connection.execute(
            "select why from events where candidate_id = %s and action = 'reason warned' and details->>'reason' = %s"
            " order by id desc limit 1", [candidate_id, body.reason]).fetchone()

    record = {}
    warning = warned["why"] if warned else None
    if not (body.keep and warned):
        try:
            warning = fairness.check_reason(state.model, body.reason, chat.mask(found, body.reason)[0])
        except ModelError:
            warning, record = None, {"fairness_check": "could not run"}
    if warning and not body.keep:
        with db.connect(state.database_url) as connection:
            events.write(connection, "Scout", "reason warned", job_id=found["job_id"], candidate_id=candidate_id,
                         why=warning, details={"reason": body.reason})
        response.status_code = 200
        return {"warning": warning}
    if warning:
        record = {"warning": warning}

    with db.connect(state.database_url) as connection:
        # The job is locked, so new rules cannot be approved between looking and saving.
        job = connection.execute(
            "select j.id from jobs j join candidates c on c.job_id = j.id where c.id = %s for update of j",
            [candidate_id]).fetchone()
        if job is None:
            raise HTTPException(404, "This candidate does not exist. Go back to the home page.")
        job_id, screening = job["id"], latest_screening(connection, candidate_id)
        repeated = connection.execute(
            """select 1 from (select choice, reason, decided_by, created_at from decisions
                              where candidate_id = %s order by id desc limit 1) d
               where d.choice = %s and d.reason = %s and d.decided_by = %s and d.created_at > now() - interval '30 seconds'""",
            [candidate_id, body.choice, body.reason, name]).fetchone()
        if repeated:  # a double click: it is already saved
            return {}
        if _seen(connection, candidate_id, screening) != body.seen:
            raise HTTPException(409, "There are new results or another decision since you opened this page. "
                                     "Reload it, then decide.")
        found_now = grouping.current(connection, candidate_id, screening)
        score = grouping.score(*found_now)
        suggested = _suggestion(connection, candidate_id, _chat(connection, candidate_id), *found_now)
        connection.execute(
            """insert into decisions (candidate_id, rule_version_id, choice, reason, decided_by)
               values (%s, %s, %s, %s, %s)""",
            [candidate_id, screening["rule_version_id"], body.choice, body.reason, name])
        events.write(connection, name, "decided", job_id=job_id, candidate_id=candidate_id, why=body.reason,
                     details={"choice": body.choice, "rules_version": screening["version"],
                              "screening_id": screening["id"], "check_status": screening["status"],
                              "score": score and score["now"],
                              "suggested": suggested and suggested["choice"], **record})
    return {}


def _history(connection, job_id, candidate_id):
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


def _asked(connection, candidate_id):
    """What the candidate asked in the chat. Scout does not answer, so the manager must see it."""
    said = [row["why"] for row in connection.execute(
        "select why from events where candidate_id = %s and action = 'candidate asked a question' order by id", [candidate_id])]
    return list(dict.fromkeys(said))  # asked twice in the same words, shown once


def _chat(connection, candidate_id):
    """The latest invitation's state, with every message of every chat with this candidate."""
    latest = connection.execute(
        """select i.id, i.status, i.warning, c.invite_token from interviews i
           join candidates c on c.id = i.candidate_id where i.candidate_id = %s order by i.id desc limit 1""",
        [candidate_id]).fetchone()
    if latest is None:
        return None
    said = connection.execute(
        """select m.sender as "from", m.text, m.follow_up_reason as reason, m.created_at as at
           from messages m join interviews i on i.id = m.interview_id where i.candidate_id = %s order by m.id""",
        [candidate_id]).fetchall()
    return {"status": latest["status"], "warning": latest["warning"],
            "path": f"/chat/{latest['invite_token']}", "messages": said}


def _locked(connection, candidate_id):
    """The candidate with their job locked, so rules cannot be approved while we look and save."""
    found = connection.execute(
        """select c.id, c.job_id, c.invite_token from candidates c join jobs j on j.id = c.job_id
           where c.id = %s for update of j""", [candidate_id]).fetchone()
    if found is None:
        raise HTTPException(404, "This candidate does not exist. Go back to the home page.")
    return found


@router.post("/candidates/{candidate_id}/invite", status_code=201)
def invite(candidate_id: int, name: Manager, request: Request):
    """A private chat link. The questions are the approved main questions not yet put to this person."""
    with db.connect(request.app.state.database_url) as connection:
        candidate = _locked(connection, candidate_id)
        screening = latest_screening(connection, candidate_id)
        if screening["status"] != "done":
            raise HTTPException(409, "Wait until the CV has been checked, then invite.")
        latest = connection.execute(
            "select status from interviews where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()
        if latest and latest["status"] in ("invited", "started"):
            return {"path": f"/chat/{candidate['invite_token']}"}
        if latest and latest["status"] == "finished":
            raise HTTPException(409, "Assess the answers from the last chat first.")

        rule_ids = [row["id"] for row in connection.execute(
            """select r.id from rules r where r.rule_version_id = %s and r.main_question is not null
                 and not exists (select 1 from results res join rules asked on asked.id = res.rule_id
                                 where res.candidate_id = %s and res.source = 'chat' and asked.text = r.text)
               order by r.id""", [screening["rule_version_id"], candidate_id])]
        if not rule_ids:
            raise HTTPException(409, "There is nothing to ask. Add interview questions to the rules.")

        token = candidate["invite_token"] or secrets.token_urlsafe(24)
        connection.execute("update candidates set invite_token = %s where id = %s", [token, candidate_id])
        connection.execute(
            """insert into interviews (candidate_id, rule_version_id, status, rule_ids, is_test)
               select %s, %s, 'invited', %s, is_sample from jobs where id = %s""",
            [candidate_id, screening["rule_version_id"], rule_ids, candidate["job_id"]])
        events.write(connection, name, "invited to chat", job_id=candidate["job_id"], candidate_id=candidate_id,
                     details={"questions": len(rule_ids)})
    return {"path": f"/chat/{token}"}


@router.post("/candidates/{candidate_id}/assess")
def assess(candidate_id: int, name: Manager, request: Request):
    """For a finished chat whose answers could not be assessed at the time."""
    state = request.app.state
    with db.connect(state.database_url) as connection:
        latest = connection.execute(
            "select id from interviews where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()
    if latest is None or not chat.assess(state.database_url, latest["id"], state.model):
        raise HTTPException(409, "There are no answers waiting to be assessed. Reload the page.")
    return {}


class Resolution(BaseModel):
    rule_id: int
    outcome: Literal["met", "not met"]
    reason: Annotated[str, Field(max_length=2000), AfterValidator(_reason)]
    seen: str


@router.post("/candidates/{candidate_id}/resolve", status_code=201)
def resolve(candidate_id: int, body: Resolution, name: Manager, request: Request):
    """The CV and the chat disagree: the manager says which is right. Both stay on record."""
    with db.connect(request.app.state.database_url) as connection:
        candidate = _locked(connection, candidate_id)
        screening = latest_screening(connection, candidate_id)
        if _seen(connection, candidate_id, screening) != body.seen:
            raise HTTPException(409, "The results changed since you opened this page. Reload it, then settle it.")
        results, _ = grouping.current(connection, candidate_id, screening)
        entry = next((r for r in results if r["rule_id"] == body.rule_id), None)
        if entry is None or not entry["conflict"]:
            raise HTTPException(409, "There is no conflict to settle for that rule. Reload the page.")
        connection.execute(
            """insert into results (candidate_id, rule_id, outcome, reason, source, screening_id, set_by)
               values (%s, %s, %s, %s, 'manager', %s, %s)""",
            [candidate_id, body.rule_id, body.outcome, body.reason, screening["id"], name])
        events.write(connection, name, "conflict settled", job_id=candidate["job_id"], candidate_id=candidate_id,
                     why=body.reason, details={"rule": entry["rule"], "outcome": body.outcome})
    return {}


class Question(BaseModel):
    question: Annotated[str, Field(max_length=500), AfterValidator(_reason)]


@router.post("/candidates/{candidate_id}/ask")
def ask_why(candidate_id: int, body: Question, name: Manager, request: Request):
    state = request.app.state
    with db.connect(state.database_url) as connection:
        person = connection.execute(
            "select job_id, name, markers, applicant_name, applicant_contact from candidates where id = %s",
            [candidate_id]).fetchone()
        if person is None:
            raise HTTPException(404, "This candidate does not exist. Go back to the home page.")
        record = why.entries(connection, candidate_id, person["job_id"])
        flagged = why.warning(connection, candidate_id)

    found = why.answer(state.model, person, body.question, record)
    with db.connect(state.database_url) as connection:
        events.write(connection, name, "asked why", job_id=person["job_id"], candidate_id=candidate_id,
                     details={"question": body.question, "answer": found["answer"],
                              "used": [entry["text"] for entry in found["entries"]]})
    return found | {"warning": flagged}


@router.post("/jobs/{job_id}/cvs", status_code=201)
def upload_cvs(job_id: int, files: list[UploadFile], name: Manager, request: Request):
    """Saves up to 30 files and returns at once. The background worker checks them."""
    state = request.app.state
    if len(files) > MAX_AT_ONCE:
        raise HTTPException(422, f"Upload at most {MAX_AT_ONCE} CVs at a time.")
    with db.connect(state.database_url) as connection:
        if connection.execute("select 1 from jobs where id = %s", [job_id]).fetchone() is None:
            raise HTTPException(404, "This job does not exist. Go back to the home page.")
        if connection.execute("select 1 from rule_versions where job_id = %s", [job_id]).fetchone() is None:
            raise HTTPException(409, "Approve the rules before adding CVs.")

    added, refused = [], []
    for file in files:
        try:
            added.append(add_cv(state, job_id, name, file))
        except extract.Refused as error:  # one bad file does not stop the others
            refused.append({"file_name": file.filename, "why": str(error)})
    state.wake.set()
    return {"added": added, "refused": refused}


@router.put("/candidates/{candidate_id}/text")
def paste_text(candidate_id: int, body: PastedText, name: Manager, request: Request):
    """For a CV that could not be read, such as a scan. Who pasted it is recorded."""
    state = request.app.state
    try:
        text = extract.read(body.text.encode("utf-8", "replace"), "pasted.txt").text
    except extract.Unreadable:
        raise HTTPException(422, "That is too little text to check. Paste the whole CV.")
    except extract.Refused as error:
        raise HTTPException(422, str(error))

    with db.connect(state.database_url) as connection:
        screening = latest_screening(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, "This candidate does not exist. Go back to the home page.")
        updated = connection.execute(
            "update screenings set status = 'waiting', error = null where id = %s and status = 'needs text'",
            [screening["id"]])
        if not updated.rowcount:
            raise HTTPException(409, "Text can only be pasted for a CV that could not be read. Reload the page.")
        job_id = connection.execute(
            """update candidates set text = %s, text_source = 'pasted', pasted_by = %s, read_warning = null
               where id = %s returning job_id""", [text, name, candidate_id]).fetchone()["job_id"]
        events.write(connection, name, "text pasted", job_id=job_id, candidate_id=candidate_id,
                     details={"characters": len(text)})
    state.wake.set()
    return {}


@router.post("/candidates/{candidate_id}/check")
def retry(candidate_id: int, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        screening = latest_screening(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, "This candidate does not exist. Go back to the home page.")
        updated = connection.execute(
            "update screenings set status = 'waiting', tries = 0, error = null where id = %s and status = 'failed'",
            [screening["id"]])
        if not updated.rowcount:
            raise HTTPException(409, "Only a failed check can be retried. Reload the page.")
        job_id = connection.execute("select job_id from candidates where id = %s", [candidate_id]).fetchone()["job_id"]
        events.write(connection, name, "retry requested", job_id=job_id, candidate_id=candidate_id)
    request.app.state.wake.set()
    return {}


@router.get("/candidates/{candidate_id}")
def get_candidate(candidate_id: int, name: Manager, request: Request):
    from app import waiting  # imported here: it builds on this module

    with db.connect(request.app.state.database_url) as connection:
        candidate = connection.execute(
            """select c.id, c.job_id, j.title as job_title, j.is_sample, coalesce(c.applicant_name, c.name) as name,
                      c.applicant_contact as applied_contact, c.file_name, c.pasted_by, c.markers
               from candidates c join jobs j on j.id = c.job_id where c.id = %s""", [candidate_id]).fetchone()
        if candidate is None:
            raise HTTPException(404, "This candidate does not exist. Go back to the home page.")
        screening = latest_screening(connection, candidate_id)
        latest = connection.execute(
            "select max(number) as number from rule_versions where job_id = %s", [candidate["job_id"]]).fetchone()
        results, to_ask = grouping.current(connection, candidate_id, screening)
        interview = _chat(connection, candidate_id)
        asked = _asked(connection, candidate_id)
        letter = latest_letter(connection, candidate_id)
        decisions = connection.execute(
            """select d.choice, d.reason, d.decided_by, d.created_at as decided_at, v.number as version
               from decisions d join rule_versions v on v.id = d.rule_version_id
               where d.candidate_id = %s order by d.id desc""", [candidate_id]).fetchall()
        history = _history(connection, candidate["job_id"], candidate_id)
        seen = _seen(connection, candidate_id, screening)
        next_step, yours = waiting.next_step(connection, candidate_id)
        suggestion = _suggestion(connection, candidate_id, interview, results, to_ask)

    markers = candidate.pop("markers")  # holds the real values: it must never be sent
    grouped = grouping.group(results) if screening["status"] == "done" else {"group": None, "good_met": 0, "good_total": 0}
    return candidate | grouped | {
        "next": next_step, "next_is_yours": yours, "score": grouping.score(results, to_ask),
        "suggestion": suggestion,
        "cv_text": _readable(screening["hidden_text"], markers),
        "seen": seen, "status": screening["status"], "error": screening["error"], "version": screening["version"],
        "latest_version": latest["number"], "warnings": screening["warnings"] or [],
        "hidden_text": screening["hidden_text"], "model": screening["model"], "results": results, "to_ask": to_ask,
        "decisions": decisions, "history": history, "chat": interview, "asked": asked, "letter": letter,
    }


@router.get("/jobs/{job_id}/candidates")
def list_candidates(job_id: int, name: Manager, request: Request):
    from app import waiting  # imported here: it builds on this module

    listed = []
    with db.connect(request.app.state.database_url) as connection:
        if connection.execute("select 1 from jobs where id = %s", [job_id]).fetchone() is None:
            raise HTTPException(404, "This job does not exist. Go back to the home page.")
        for candidate in connection.execute(
                "select id, coalesce(applicant_name, name) as name, file_name from candidates where job_id = %s order by id", [job_id]).fetchall():
            screening = latest_screening(connection, candidate["id"])
            found, to_ask = grouping.current(connection, candidate["id"], screening)
            interview = connection.execute(
                "select status from interviews where candidate_id = %s order by id desc limit 1",
                [candidate["id"]]).fetchone()
            # Must-haves only: a missing extra must not look like a failure. Extras are counted by group().
            outcomes = [result["outcome"] for result in found if result["kind"] == "must"]
            grouped = grouping.group(found) if screening["status"] == "done" else {"group": None, "good_met": 0, "good_total": 0}
            decision = connection.execute(
                "select choice from decisions where candidate_id = %s order by id desc limit 1",
                [candidate["id"]]).fetchone()
            next_step, yours = waiting.next_step(connection, candidate["id"])
            listed.append(candidate | grouped | {
                "next": next_step, "next_is_yours": yours, "score": grouping.score(found, to_ask),
                "suggestion": _suggestion(connection, candidate["id"], interview, found, to_ask),
                "decision": decision["choice"] if decision else None,
                "chat": interview["status"] if interview else None,
                "said_in_chat": sum(result["source"] == "chat" for result in found),
                "status": screening["status"], "version": screening["version"], "met": outcomes.count("met"),
                "not_met": outcomes.count("not met"), "unclear": outcomes.count("unclear"),
            })
    statuses = [candidate["status"] for candidate in listed]
    return {
        "candidates": sorted(listed, key=grouping.sort_key),
        "progress": {"total": len(listed), "checked": statuses.count("done"),
                     "pending": statuses.count("waiting") + statuses.count("in progress"),
                     "needs_text": statuses.count("needs text"), "failed": statuses.count("failed")},
    }
