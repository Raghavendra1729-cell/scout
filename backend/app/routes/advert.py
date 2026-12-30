"""The job advert and outreach message, the apply link, and closing a job."""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from app import advert, db, events, extract, fairness, rules
from app.routes.candidates import add_cv
from app.routes.manager import Manager

router = APIRouter(prefix="/api")
REFUSED = "Scout will not use some of this wording. Change it and try again."


class Words(BaseModel):
    advert: str = Field(min_length=1, max_length=5000)
    outreach: str = Field(min_length=1, max_length=2000)


class Closed(BaseModel):
    closed: bool


def current(connection, job_id):
    """The approved advert and outreach message, or None."""
    found = {row["kind"]: row for row in connection.execute(
        """select distinct on (kind) kind, text, approved_by, terms from drafts
           where job_id = %s and kind in ('advert', 'outreach') order by kind, id desc""", [job_id])}
    if "advert" not in found:
        return None
    token = connection.execute("select apply_token from jobs where id = %s", [job_id]).fetchone()["apply_token"]
    return {"advert": found["advert"]["text"], "outreach": found["outreach"]["text"],
            "approved_by": found["advert"]["approved_by"], "rules_version": found["advert"]["terms"]["rules_version"],
            "apply_path": f"/apply/{token}"}


def _job_and_rules(request, job_id):
    with db.connect(request.app.state.database_url) as connection:
        job = connection.execute("select title, description, intake from jobs where id = %s", [job_id]).fetchone()
        if job is None:
            raise HTTPException(404, "This job does not exist. Go back to the home page.")
        approved = rules.versions(connection, job_id)
    if not approved:
        raise HTTPException(409, "Approve the rules first: the advert is written from them.")
    return job, approved[0]


def _unfair(state, job_id, actor, words):
    """Code patterns first, then the AI. What is refused is recorded."""
    texts = [" ".join(text.split()) for text in words]
    refused = fairness.refused_by_code(texts) or fairness.refused_by_ai(state.model, texts)
    if refused:
        with db.connect(state.database_url) as connection:
            events.write(connection, actor, "advert refused", job_id=job_id, details={"refused": refused})
        return JSONResponse({"detail": REFUSED, "refused": refused}, status_code=422)
    return None


@router.post("/jobs/{job_id}/advert")
def draft(job_id: int, name: Manager, request: Request):
    """Scout writes both texts from the approved rules and the job's facts. Nothing is public until the manager approves."""
    state = request.app.state
    job, version = _job_and_rules(request, job_id)
    with db.connect(state.database_url) as connection:
        refused = [row["text"] for row in connection.execute(
            "select details->>'text' as text from events where job_id = %s and action = 'rule refused'", [job_id])]
    words = advert.write(state.model, job, version["rules"], refused)
    return _unfair(state, job_id, "Scout", words.values()) or words


@router.post("/jobs/{job_id}/advert/approve", status_code=201)
def approve(job_id: int, body: Words, name: Manager, request: Request):
    state = request.app.state
    _, version = _job_and_rules(request, job_id)
    refused = _unfair(state, job_id, name, [body.advert, body.outreach])
    if refused:
        return refused
    with db.connect(state.database_url) as connection:
        connection.execute("select 1 from jobs where id = %s for update", [job_id])
        now = current(connection, job_id)
        if now and (now["advert"], now["outreach"], now["rules_version"]) == (body.advert, body.outreach, version["number"]):
            return {}  # already approved, as after a double click
        for kind, text in (("advert", body.advert), ("outreach", body.outreach)):
            connection.execute(
                """insert into drafts (job_id, kind, text, terms, approved_by, approved_at)
                   values (%s, %s, %s, %s, %s, now())""",
                [job_id, kind, text.strip(), Jsonb({"rules_version": version["number"]}), name])
        events.write(connection, name, "advert approved", job_id=job_id,
                     details={"advert": body.advert, "outreach": body.outreach, "rules_version": version["number"]})
    return {}


@router.post("/jobs/{job_id}/close")
def close(job_id: int, body: Closed, name: Manager, request: Request):
    """A closed job takes no applications. Candidates already there can still be handled."""
    with db.connect(request.app.state.database_url) as connection:
        job = connection.execute("select closed_at from jobs where id = %s for update", [job_id]).fetchone()
        if job is None:
            raise HTTPException(404, "This job does not exist. Go back to the home page.")
        if (job["closed_at"] is not None) == body.closed:
            return {}  # already so
        connection.execute(
            "update jobs set closed_at = case when %s then now() end where id = %s", [body.closed, job_id])
        events.write(connection, name, "job closed" if body.closed else "job reopened", job_id=job_id)
    return {}


def _open_page(connection, token):
    job = connection.execute(
        "select id, title, closed_at is null and not archived as open from jobs where apply_token = %s",
        [token]).fetchone()
    words = job and current(connection, job["id"])
    if not words:
        raise HTTPException(404, "This link does not work, or the job is not open yet. Ask the hiring team for a new link.")
    return job, words


@router.get("/apply/{token}")
def page(token: str, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        job, words = _open_page(connection, token)
    return {"title": job["title"], "advert": words["advert"], "open": job["open"]}


Short = Annotated[str, Form(max_length=200)]
Name = Annotated[str, Form(max_length=80)]  # as long as the hiding handles


def _already_sent(connection, files_dir, job_id, name, contact, data):
    """The same person sending the same file again within a minute."""
    recent = connection.execute(
        """select file_path from candidates where job_id = %s and applicant_name = %s and applicant_contact = %s
             and created_at > now() - interval '1 minute'""", [job_id, name, contact]).fetchall()
    return any((files_dir / row["file_path"]).read_bytes() == data for row in recent)


@router.post("/apply/{token}", status_code=201)
def apply(token: str, name: Name, contact: Short, file: UploadFile, request: Request):
    """No login. The applicant learns nothing about the result, only whether their file could be read."""
    name, contact = " ".join(name.replace("\x00", "").split()), contact.replace("\x00", "").strip()
    if not name or not contact:
        raise HTTPException(422, "Give your name and an email or phone number.")
    state = request.app.state
    with db.connect(state.database_url) as connection:
        job, _ = _open_page(connection, token)
    if not job["open"]:
        raise HTTPException(409, "This job is no longer taking applications, so nothing was sent.")
    data = file.file.read(extract.MAX_BYTES + 1)
    file.file.seek(0)
    with db.connect(state.database_url) as connection:
        # A double click: the second request waits for the first, then finds the application.
        connection.execute("select pg_advisory_xact_lock(3, hashtext(%s))", [f"{job['id']}/{name}/{contact}"])
        if _already_sent(connection, state.files_dir, job["id"], name, contact, data):
            return {}
        try:
            added = add_cv(state, job["id"], "Applicant", file, applicant=(name, contact))
        except extract.Refused as error:
            raise HTTPException(422, str(error))
    state.wake.set()
    return {"unreadable": True} if added.get("unreadable") else {}
