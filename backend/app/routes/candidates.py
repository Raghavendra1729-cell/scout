"""Uploading CVs and seeing what was found. All need the manager's name."""

import uuid

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from app import db, events, extract, results as grouping
from app.routes.manager import Manager

router = APIRouter(prefix="/api")
MAX_AT_ONCE = 30


class PastedText(BaseModel):
    text: str = Field(max_length=extract.MAX_CHARS)


def _latest_screening(connection, candidate_id):
    return connection.execute(
        """select s.*, v.number as version from screenings s join rule_versions v on v.id = s.rule_version_id
           where s.candidate_id = %s order by s.id desc limit 1""", [candidate_id]).fetchone()


def _results(connection, screening):
    return connection.execute(
        """select r.kind, r.text as rule, coalesce(res.outcome, '') as outcome, res.reason, res.quote, res.flag
           from rules r join results res on res.rule_id = r.id and res.screening_id = %s order by r.id""",
        [screening["id"]]).fetchall()


def _add(state, job_id, actor, file):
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
            """insert into candidates (job_id, file_path, file_name, text, text_source, read_warning)
               values (%s, %s, %s, %s, %s, %s) returning id""",
            [job_id, path.name, file_name, text, "file" if text else None, warning]).fetchone()["id"]
        connection.execute(
            """insert into screenings (candidate_id, rule_version_id, status, error, warnings)
               values (%s, %s, %s, %s, %s)""",
            [candidate_id, version_id, "needs text" if unreadable else "waiting", unreadable, Jsonb([])])
        events.write(connection, actor, "cv uploaded", job_id=job_id, candidate_id=candidate_id,
                     details={"file_name": file_name})
        if unreadable:
            events.write(connection, "Scout", "cv unreadable", job_id=job_id, candidate_id=candidate_id,
                         why=unreadable)
    return {"id": candidate_id, "file_name": file_name}


@router.post("/jobs/{job_id}/cvs", status_code=201)
def upload_cvs(job_id: int, files: list[UploadFile], name: Manager, request: Request):
    """Saves up to 30 files and returns at once. The background worker checks them."""
    state = request.app.state
    if len(files) > MAX_AT_ONCE:
        raise HTTPException(422, f"Upload at most {MAX_AT_ONCE} CVs at a time.")
    with db.connect(state.database_url) as connection:
        if connection.execute("select 1 from jobs where id = %s", [job_id]).fetchone() is None:
            raise HTTPException(404, "No such job")
        if connection.execute("select 1 from rule_versions where job_id = %s", [job_id]).fetchone() is None:
            raise HTTPException(409, "Approve the rules before adding CVs.")

    added, refused = [], []
    for file in files:
        try:
            added.append(_add(state, job_id, name, file))
        except extract.Refused as error:  # one bad file does not stop the others
            refused.append({"file_name": file.filename, "why": str(error)})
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
        screening = _latest_screening(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, "No such candidate")
        updated = connection.execute(
            "update screenings set status = 'waiting', error = null where id = %s and status = 'needs text'",
            [screening["id"]])
        if not updated.rowcount:
            raise HTTPException(409, "Text can only be pasted for a CV that could not be read.")
        job_id = connection.execute(
            """update candidates set text = %s, text_source = 'pasted', pasted_by = %s, read_warning = null
               where id = %s returning job_id""", [text, name, candidate_id]).fetchone()["job_id"]
        events.write(connection, name, "text pasted", job_id=job_id, candidate_id=candidate_id,
                     details={"characters": len(text)})
    return {}


@router.post("/candidates/{candidate_id}/check")
def retry(candidate_id: int, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        screening = _latest_screening(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, "No such candidate")
        updated = connection.execute(
            "update screenings set status = 'waiting', tries = 0, error = null where id = %s and status = 'failed'",
            [screening["id"]])
        if not updated.rowcount:
            raise HTTPException(409, "Only a failed check can be retried.")
        job_id = connection.execute("select job_id from candidates where id = %s", [candidate_id]).fetchone()["job_id"]
        events.write(connection, name, "retry requested", job_id=job_id, candidate_id=candidate_id)
    return {}


@router.get("/candidates/{candidate_id}")
def get_candidate(candidate_id: int, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        candidate = connection.execute(
            """select c.id, c.job_id, j.title as job_title, c.name, c.file_name, c.pasted_by
               from candidates c join jobs j on j.id = c.job_id where c.id = %s""", [candidate_id]).fetchone()
        if candidate is None:
            raise HTTPException(404, "No such candidate")
        screening = _latest_screening(connection, candidate_id)
        latest = connection.execute(
            "select max(number) as number from rule_versions where job_id = %s", [candidate["job_id"]]).fetchone()
        results = _results(connection, screening)
        to_ask = connection.execute(
            """select r.kind, r.text as rule, r.main_question as question from rules r
               join screenings s on s.rule_version_id = r.rule_version_id
               where s.id = %s and r.ask_only order by r.id""", [screening["id"]]).fetchall()

    return candidate | {
        "status": screening["status"], "error": screening["error"], "version": screening["version"],
        "latest_version": latest["number"], "warnings": screening["warnings"] or [],
        "hidden_text": screening["hidden_text"], "model": screening["model"], "results": results, "to_ask": to_ask,
    }


@router.get("/jobs/{job_id}/candidates")
def list_candidates(job_id: int, name: Manager, request: Request):
    listed = []
    with db.connect(request.app.state.database_url) as connection:
        for candidate in connection.execute(
                "select id, name, file_name from candidates where job_id = %s order by id", [job_id]).fetchall():
            screening = _latest_screening(connection, candidate["id"])
            found = _results(connection, screening)
            outcomes = [result["outcome"] for result in found]
            grouped = grouping.group(found) if screening["status"] == "done" else {"group": None, "good_met": 0, "good_total": 0}
            listed.append(candidate | grouped | {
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
