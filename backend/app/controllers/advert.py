"""The job advert and outreach message, the apply link, and closing a job."""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.controllers.shared import Manager, existing_job
from app.models import candidates, db, drafts, events, jobs, rules
from app.services import advert, cvs, extract, fairness

router = APIRouter(prefix="/api")


class Words(BaseModel):
    advert: str = Field(min_length=1, max_length=5000)
    outreach: str = Field(min_length=1, max_length=2000)


class Closed(BaseModel):
    closed: bool


def _job_and_rules(request, job_id):
    with db.connect(request.app.state.database_url) as connection:
        job = existing_job(connection, job_id)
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
        return JSONResponse({"detail": fairness.REFUSED, "refused": refused}, status_code=422)
    return None


@router.post("/jobs/{job_id}/advert")
def draft(job_id: int, name: Manager, request: Request):
    """Scout writes both texts from the approved rules and the job's facts. Nothing is public until the manager approves."""
    state = request.app.state
    job, version = _job_and_rules(request, job_id)
    with db.connect(state.database_url) as connection:
        refused = events.refused_rules(connection, job_id)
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
        existing_job(connection, job_id, lock=True)
        now = advert.current(connection, job_id)
        if now and (now["advert"], now["outreach"], now["rules_version"]) == (body.advert, body.outreach, version["number"]):
            return {}  # already approved, as after a double click
        drafts.add_advert(connection, job_id, body.model_dump(), version["number"], name)
        events.write(connection, name, "advert approved", job_id=job_id,
                     details=body.model_dump() | {"rules_version": version["number"]})
    return {}


@router.post("/jobs/{job_id}/close")
def close(job_id: int, body: Closed, name: Manager, request: Request):
    """A closed job takes no applications. Candidates already there can still be handled."""
    with db.connect(request.app.state.database_url) as connection:
        existing_job(connection, job_id, lock=True)
        if jobs.state(connection, job_id)["closed"] == body.closed:
            return {}  # already so
        jobs.set_closed(connection, job_id, body.closed)
        events.write(connection, name, "job closed" if body.closed else "job reopened", job_id=job_id)
    return {}


def _open_page(connection, token):
    job = jobs.by_apply_link(connection, token)
    words = job and advert.current(connection, job["id"])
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
    return any((files_dir / path).read_bytes() == data for path in candidates.recent_files(connection, job_id, name, contact))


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
        db.one_at_a_time(connection, 3, f"{job['id']}/{name}/{contact}")
        if _already_sent(connection, state.files_dir, job["id"], name, contact, data):
            return {}
        try:
            added = cvs.add(state, job["id"], "Applicant", file, applicant=(name, contact))
        except extract.Refused as error:
            raise HTTPException(422, str(error))
    state.wake.set()
    return {"unreadable": True} if added.get("unreadable") else {}
