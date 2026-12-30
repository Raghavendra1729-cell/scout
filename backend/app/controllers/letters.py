"""Drafts after a decision. The manager edits, approves and marks as sent. Scout never sends anything."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.controllers.shared import NO_CANDIDATE, Manager
from app.models import candidates, db, decisions, drafts, events
from app.services import letters

router = APIRouter(prefix="/api")


class Terms(BaseModel):
    company: str = Field("", max_length=200)
    salary: str = Field("", max_length=200)
    start_date: str = Field("", max_length=200)
    terms: str = Field("", max_length=2000)


class Text(BaseModel):
    text: str = Field(min_length=1, max_length=10_000)


@router.post("/candidates/{candidate_id}/letter", status_code=201)
def draft(candidate_id: int, body: Terms, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        candidate = candidates.lock_for_letter(connection, candidate_id)
        if candidate is None:
            raise HTTPException(404, NO_CANDIDATE)
        kind = letters.kind_for(decisions.latest(connection, candidate_id))
        if kind is None:
            raise HTTPException(409, "Decide yes or no before drafting a letter.")

        to = candidate["applicant_name"] or candidate["name"] or "candidate"
        typed = {key: value.strip() for key, value in body.model_dump().items()}
        text = (letters.offer(candidate["title"], to, name, **typed) if kind == "offer"
                else letters.rejection(candidate["title"], to, name))
        before = letters.latest(connection, candidate_id)
        if before and not before["sent_by"] and (before["kind"], before["text"]) == (kind, text):
            return {}  # the same draft is already there, as after a double click
        drafts.add_letter(connection, candidate["job_id"], candidate_id, kind, text)
        events.write(connection, name, "letter drafted", job_id=candidate["job_id"], candidate_id=candidate_id,
                     details={"kind": kind, "text": text})
    return {}


def _open_letter(connection, letter_id):
    """The letter, if it may still be changed: the newest one, unsent, and matching the decision."""
    letter = drafts.lock_letter(connection, letter_id)
    if letter is None:
        raise HTTPException(404, "This letter no longer exists. Reload the page.")
    current = letters.latest(connection, letter["candidate_id"])
    if current["id"] != letter_id or current["out_of_date"]:
        raise HTTPException(409, "The decision or the draft has changed. Draft the letter again.")
    if letter["sent_by"]:
        raise HTTPException(409, "This letter is marked as sent and cannot be changed. Draft a new one if something must change.")
    return letter


def _record(connection, letter, actor, action, **details):
    events.write(connection, actor, action, job_id=letter["job_id"], candidate_id=letter["candidate_id"],
                 details={"kind": letter["kind"], **details})


@router.put("/letters/{letter_id}")
def edit(letter_id: int, body: Text, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        letter = _open_letter(connection, letter_id)
        if body.text != letter["text"]:
            drafts.edit(connection, letter_id, body.text)
            _record(connection, letter, name, "letter edited", text=body.text)
    return {}


@router.post("/letters/{letter_id}/approve")
def approve(letter_id: int, name: Manager, request: Request, seen: Text | None = None):
    """`seen` is the text on the manager's screen: nobody approves words they have not read."""
    with db.connect(request.app.state.database_url) as connection:
        letter = _open_letter(connection, letter_id)
        if seen and seen.text != letter["text"]:
            raise HTTPException(409, "Someone else changed this letter. Reload the page and read it again.")
        if letter["approved_by"]:
            return {}
        if letters.BLANK in letter["text"]:
            raise HTTPException(409, "Fill in each blank, or delete its line, before approving.")
        drafts.approve(connection, letter_id, name)
        _record(connection, letter, name, "letter approved", text=letter["text"])
    return {}


@router.post("/letters/{letter_id}/sent")
def sent(letter_id: int, name: Manager, request: Request):
    """The manager says they sent it. Scout itself sends nothing."""
    with db.connect(request.app.state.database_url) as connection:
        letter = _open_letter(connection, letter_id)
        if not letter["approved_by"]:
            raise HTTPException(409, "Approve the letter first.")
        drafts.mark_sent(connection, letter_id, name)
        _record(connection, letter, name, "letter marked as sent")
    return {}
