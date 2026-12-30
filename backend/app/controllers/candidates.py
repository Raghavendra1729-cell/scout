"""Uploading CVs and seeing what was found. All need the manager's name."""

import secrets

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app.controllers.shared import NO_CANDIDATE, Manager, existing_job, locked
from app.models import candidates, db, events, interviews, rules, screenings
from app.services import answers, cvs, extract, overview

router = APIRouter(prefix="/api")
MAX_AT_ONCE = 30


class PastedText(BaseModel):
    text: str = Field(max_length=extract.MAX_CHARS)


@router.post("/candidates/{candidate_id}/invite", status_code=201)
def invite(candidate_id: int, name: Manager, request: Request):
    """A private chat link. The questions are the approved main questions not yet put to this person."""
    with db.connect(request.app.state.database_url) as connection:
        candidate = locked(connection, candidate_id)
        screening = screenings.latest(connection, candidate_id)
        if screening["status"] != "done":
            raise HTTPException(409, "Wait until the CV has been checked, then invite.")
        latest = interviews.latest(connection, candidate_id)
        if latest and latest["status"] in ("invited", "started"):
            return {"path": f"/chat/{candidate['invite_token']}"}
        if latest and latest["status"] == "finished":
            raise HTTPException(409, "Assess the answers from the last chat first.")

        rule_ids = rules.not_asked_yet(connection, screening["rule_version_id"], candidate_id)
        if not rule_ids:
            raise HTTPException(409, "There is nothing to ask. Add interview questions to the rules.")

        token = candidate["invite_token"] or secrets.token_urlsafe(24)
        candidates.set_invite_token(connection, candidate_id, token)
        interviews.add(connection, candidate_id, screening["rule_version_id"], rule_ids, candidate["job_id"])
        events.write(connection, name, "invited to chat", job_id=candidate["job_id"], candidate_id=candidate_id,
                     details={"questions": len(rule_ids)})
    return {"path": f"/chat/{token}"}


@router.post("/candidates/{candidate_id}/assess")
def assess(candidate_id: int, name: Manager, request: Request):
    """For a finished chat whose answers could not be assessed at the time."""
    state = request.app.state
    with db.connect(state.database_url) as connection:
        latest = interviews.latest(connection, candidate_id)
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
        existing_job(connection, job_id)
        if rules.latest_version(connection, job_id) is None:
            raise HTTPException(409, "Approve the rules before adding CVs.")

    added, refused = [], []
    for file in files:
        try:
            added.append(cvs.add(state, job_id, name, file))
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
        screening = screenings.latest(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, NO_CANDIDATE)
        if not screenings.wait_again(connection, screening["id"], was="needs text"):
            raise HTTPException(409, "Text can only be pasted for a CV that could not be read. Reload the page.")
        candidates.set_pasted_text(connection, candidate_id, text, name)
        events.write(connection, name, "text pasted", job_id=candidates.job_of(connection, candidate_id),
                     candidate_id=candidate_id, details={"characters": len(text)})
    state.wake.set()
    return {}


@router.post("/candidates/{candidate_id}/check")
def retry(candidate_id: int, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        screening = screenings.latest(connection, candidate_id)
        if screening is None:
            raise HTTPException(404, NO_CANDIDATE)
        if not screenings.wait_again(connection, screening["id"], was="failed"):
            raise HTTPException(409, "Only a failed check can be retried. Reload the page.")
        events.write(connection, name, "retry requested", job_id=candidates.job_of(connection, candidate_id),
                     candidate_id=candidate_id)
    request.app.state.wake.set()
    return {}


@router.get("/candidates/{candidate_id}")
def get_candidate(candidate_id: int, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        found = overview.page(connection, candidate_id)
    if found is None:
        raise HTTPException(404, NO_CANDIDATE)
    return found


@router.get("/jobs/{job_id}/candidates")
def list_candidates(job_id: int, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        existing_job(connection, job_id)
        return overview.in_job(connection, job_id)
