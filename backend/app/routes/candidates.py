"""Uploading a CV and seeing what was found. All need the manager's login."""

import uuid

from fastapi import APIRouter, HTTPException, Request, UploadFile
from psycopg.types.json import Jsonb

from app import db, events, extract, screen
from app.routes.manager import Manager

router = APIRouter(prefix="/api")


def _latest_screening(connection, candidate_id):
    return connection.execute(
        """select s.*, v.number as version from screenings s join rule_versions v on v.id = s.rule_version_id
           where s.candidate_id = %s order by s.id desc limit 1""", [candidate_id]).fetchone()


def _results(connection, screening):
    return connection.execute(
        """select r.kind, r.text as rule, coalesce(res.outcome, '') as outcome, res.reason, res.quote, res.flag
           from rules r join results res on res.rule_id = r.id and res.screening_id = %s order by r.id""",
        [screening["id"]]).fetchall()


@router.post("/jobs/{job_id}/cvs", status_code=201)
def upload_cv(job_id: int, file: UploadFile, name: Manager, request: Request):
    state = request.app.state
    file_name = (file.filename or "cv").replace("\x00", "")[-200:]
    data = file.file.read(extract.MAX_BYTES + 1)

    with db.connect(state.database_url) as connection:
        if connection.execute("select 1 from jobs where id = %s", [job_id]).fetchone() is None:
            raise HTTPException(404, "No such job")
        version = connection.execute(
            "select id from rule_versions where job_id = %s order by number desc limit 1", [job_id]).fetchone()
    if version is None:
        raise HTTPException(409, "Approve the rules before adding CVs.")

    text, warning, unreadable = None, None, None
    try:
        found = extract.read(data, file_name)
        text, warning = found.text, found.warning
    except extract.Refused as error:
        raise HTTPException(422, str(error))
    except extract.Unreadable as error:
        unreadable = str(error)

    # The stored name is ours: the uploaded name is never used as a path.
    state.files_dir.mkdir(parents=True, exist_ok=True)
    path = state.files_dir / f"{uuid.uuid4().hex}{extract.kind(file_name)}"
    path.write_bytes(data)

    with db.connect(state.database_url) as connection:
        candidate_id = connection.execute(
            """insert into candidates (job_id, file_path, file_name, text, text_source, read_warning)
               values (%s, %s, %s, %s, %s, %s) returning id""",
            [job_id, path.name, file_name, text, "file" if text else None, warning]).fetchone()["id"]
        screening_id = connection.execute(
            """insert into screenings (candidate_id, rule_version_id, status, error, warnings)
               values (%s, %s, %s, %s, %s) returning id""",
            [candidate_id, version["id"], "needs text" if unreadable else "waiting", unreadable, Jsonb([])],
        ).fetchone()["id"]
        events.write(connection, name, "cv uploaded", job_id=job_id, candidate_id=candidate_id,
                     details={"file_name": file_name})
        if unreadable:
            events.write(connection, "Scout", "cv unreadable", job_id=job_id, candidate_id=candidate_id,
                         why=unreadable)

    if not unreadable:
        screen.run(state.database_url, screening_id, state.model)
    return {"candidate_id": candidate_id}


@router.post("/candidates/{candidate_id}/check")
def retry(candidate_id: int, name: Manager, request: Request):
    state = request.app.state
    with db.connect(state.database_url) as connection:
        screening = _latest_screening(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, "No such candidate")
        if screening["status"] not in ("failed", "waiting"):
            raise HTTPException(409, "Only a failed check can be retried.")
        job_id = connection.execute("select job_id from candidates where id = %s", [candidate_id]).fetchone()["job_id"]
        events.write(connection, name, "retry requested", job_id=job_id, candidate_id=candidate_id)

    screen.run(state.database_url, screening["id"], state.model)
    return {}


@router.get("/candidates/{candidate_id}")
def get_candidate(candidate_id: int, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        candidate = connection.execute(
            """select c.id, c.job_id, j.title as job_title, c.name, c.file_name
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
            outcomes = [result["outcome"] for result in _results(connection, screening)]
            listed.append(candidate | {
                "status": screening["status"], "version": screening["version"], "met": outcomes.count("met"),
                "not_met": outcomes.count("not met"), "unclear": outcomes.count("unclear"),
            })
    return {"candidates": listed}
