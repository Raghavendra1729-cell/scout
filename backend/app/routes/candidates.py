"""Uploading CVs and seeing what was found. All need the manager's name."""

import secrets

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app import answers, candidates, db, events, extract, hide, letters, results as grouping, waiting
from app.routes.shared import NO_CANDIDATE, Manager, locked

router = APIRouter(prefix="/api")
MAX_AT_ONCE = 30


class PastedText(BaseModel):
    text: str = Field(max_length=extract.MAX_CHARS)


@router.post("/candidates/{candidate_id}/invite", status_code=201)
def invite(candidate_id: int, name: Manager, request: Request):
    """A private chat link. The questions are the approved main questions not yet put to this person."""
    with db.connect(request.app.state.database_url) as connection:
        candidate = locked(connection, candidate_id)
        screening = candidates.latest_screening(connection, candidate_id)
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
    if latest is None or not answers.assess(state.database_url, latest["id"], state.model):
        raise HTTPException(409, "There are no answers waiting to be assessed. Reload the page.")
    return {}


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
            added.append(candidates.add(state, job_id, name, file))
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
        screening = candidates.latest_screening(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, NO_CANDIDATE)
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
        screening = candidates.latest_screening(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, NO_CANDIDATE)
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
    with db.connect(request.app.state.database_url) as connection:
        candidate = connection.execute(
            """select c.id, c.job_id, j.title as job_title, j.is_sample, coalesce(c.applicant_name, c.name) as name,
                      c.applicant_contact as applied_contact, c.file_name, c.pasted_by, c.markers
               from candidates c join jobs j on j.id = c.job_id where c.id = %s""", [candidate_id]).fetchone()
        if candidate is None:
            raise HTTPException(404, NO_CANDIDATE)
        screening = candidates.latest_screening(connection, candidate_id)
        latest = connection.execute(
            "select max(number) as number from rule_versions where job_id = %s", [candidate["job_id"]]).fetchone()
        results, to_ask = grouping.current(connection, candidate_id, screening)
        interview = candidates.chat_so_far(connection, candidate_id)
        asked = candidates.questions_asked(connection, candidate_id)
        letter = letters.latest(connection, candidate_id)
        decisions = connection.execute(
            """select d.choice, d.reason, d.decided_by, d.created_at as decided_at, v.number as version
               from decisions d join rule_versions v on v.id = d.rule_version_id
               where d.candidate_id = %s order by d.id desc""", [candidate_id]).fetchall()
        history = candidates.history(connection, candidate["job_id"], candidate_id)
        seen = candidates.stamp(connection, candidate_id, screening)
        next_step, yours = waiting.next_step(connection, candidate_id)
        suggestion = candidates.suggestion_for(connection, candidate_id, interview, results, to_ask)

    markers = candidate.pop("markers")  # holds the real values: it must never be sent
    return candidate | grouping.group_of(screening, results) | {
        "next": next_step, "next_is_yours": yours, "score": grouping.score(results, to_ask),
        "suggestion": suggestion,
        "cv_text": hide.readable(screening["hidden_text"], markers),
        "seen": seen, "status": screening["status"], "error": screening["error"], "version": screening["version"],
        "latest_version": latest["number"], "warnings": screening["warnings"] or [],
        "hidden_text": screening["hidden_text"], "model": screening["model"], "results": results, "to_ask": to_ask,
        "decisions": decisions, "history": history, "chat": interview, "asked": asked, "letter": letter,
    }


@router.get("/jobs/{job_id}/candidates")
def list_candidates(job_id: int, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        if connection.execute("select 1 from jobs where id = %s", [job_id]).fetchone() is None:
            raise HTTPException(404, "This job does not exist. Go back to the home page.")
        people = connection.execute(
            """select id, coalesce(applicant_name, name) as name, file_name from candidates
               where job_id = %s order by id""", [job_id]).fetchall()
        listed = [person | _row(connection, person["id"]) for person in people]
    statuses = [person["status"] for person in listed]
    return {
        "candidates": sorted(listed, key=grouping.sort_key),
        "progress": {"total": len(listed), "checked": statuses.count("done"),
                     "pending": statuses.count("waiting") + statuses.count("in progress"),
                     "needs_text": statuses.count("needs text"), "failed": statuses.count("failed")},
    }


def _row(connection, candidate_id):
    """One person in the job's list."""
    screening = candidates.latest_screening(connection, candidate_id)
    results, to_ask = grouping.current(connection, candidate_id, screening)
    interview = connection.execute(
        "select status from interviews where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()
    decision = connection.execute(
        "select choice from decisions where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()
    next_step, yours = waiting.next_step(connection, candidate_id)
    # Must-haves only: a missing extra must not look like a failure. Extras are counted by group().
    outcomes = [result["outcome"] for result in results if result["kind"] == "must"]
    return grouping.group_of(screening, results) | {
        "status": screening["status"], "version": screening["version"],
        "met": outcomes.count("met"), "not_met": outcomes.count("not met"), "unclear": outcomes.count("unclear"),
        "score": grouping.score(results, to_ask),
        "suggestion": candidates.suggestion_for(connection, candidate_id, interview, results, to_ask),
        "tricked": grouping.flagged(connection, candidate_id),
        "chat": interview["status"] if interview else None,
        "said_in_chat": sum(result["source"] == "chat" for result in results),
        "decision": decision["choice"] if decision else None, "next": next_step, "next_is_yours": yours,
    }
