"""Drafts after a decision. The manager edits, approves and marks as sent. Scout never sends anything."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app import db, events, letters
from app.routes.manager import Manager

router = APIRouter(prefix="/api")
KINDS = {"yes": "offer", "no": "rejection"}


class Terms(BaseModel):
    company: str = Field("", max_length=200)
    salary: str = Field("", max_length=200)
    start_date: str = Field("", max_length=200)
    terms: str = Field("", max_length=2000)


class Text(BaseModel):
    text: str = Field(min_length=1, max_length=10_000)


def latest(connection, candidate_id):
    """The newest offer or rejection for a candidate, and whether the decision has since changed."""
    letter = connection.execute(
        """select id, kind, text, approved_by, approved_at, sent_by, sent_at from drafts
           where candidate_id = %s and kind in ('offer', 'rejection') order by id desc limit 1""",
        [candidate_id]).fetchone()
    if letter:
        letter["out_of_date"] = not letter["sent_by"] and letter["kind"] != KINDS.get(_choice(connection, candidate_id))
    return letter


def _choice(connection, candidate_id):
    row = connection.execute(
        "select choice from decisions where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()
    return row and row["choice"]


@router.post("/candidates/{candidate_id}/letter", status_code=201)
def draft(candidate_id: int, body: Terms, name: Manager, request: Request):
    with db.connect(request.app.state.database_url) as connection:
        candidate = connection.execute(
            """select c.job_id, c.name, c.applicant_name, j.title from candidates c join jobs j on j.id = c.job_id
               where c.id = %s for update of c""", [candidate_id]).fetchone()
        if candidate is None:
            raise HTTPException(404, "This candidate does not exist. Go back to the home page.")
        choice = _choice(connection, candidate_id)
        if choice is None:
            raise HTTPException(409, "Decide yes or no before drafting a letter.")

        to = candidate["applicant_name"] or candidate["name"] or "candidate"
        kind = KINDS[choice]
        typed = {key: value.strip() for key, value in body.model_dump().items()}
        text = (letters.offer(candidate["title"], to, name, **typed) if kind == "offer"
                else letters.rejection(candidate["title"], to, name))
        before = latest(connection, candidate_id)
        if before and not before["sent_by"] and (before["kind"], before["text"]) == (kind, text):
            return {}  # the same draft is already there, as after a double click
        connection.execute(
            "insert into drafts (job_id, candidate_id, kind, text) values (%s, %s, %s, %s)",
            [candidate["job_id"], candidate_id, kind, text])
        events.write(connection, "Scout", "letter drafted", job_id=candidate["job_id"], candidate_id=candidate_id,
                     details={"kind": kind, "text": text})
    return {}


def _open_letter(connection, letter_id):
    """The letter, if it may still be changed: the newest one, unsent, and matching the decision."""
    letter = connection.execute(
        "select * from drafts where id = %s and kind in ('offer', 'rejection') for update", [letter_id]).fetchone()
    if letter is None:
        raise HTTPException(404, "This letter no longer exists. Reload the page.")
    current = latest(connection, letter["candidate_id"])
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
        if body.text != letter["text"]:  # changed words need approving again
            connection.execute("update drafts set text = %s, approved_by = null, approved_at = null where id = %s",
                               [body.text, letter_id])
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
        connection.execute("update drafts set approved_by = %s, approved_at = now() where id = %s", [name, letter_id])
        _record(connection, letter, name, "letter approved", text=letter["text"])
    return {}


@router.post("/letters/{letter_id}/sent")
def sent(letter_id: int, name: Manager, request: Request):
    """The manager says they sent it. Scout itself sends nothing."""
    with db.connect(request.app.state.database_url) as connection:
        letter = _open_letter(connection, letter_id)
        if not letter["approved_by"]:
            raise HTTPException(409, "Approve the letter first.")
        connection.execute("update drafts set sent_by = %s, sent_at = now() where id = %s", [name, letter_id])
        _record(connection, letter, name, "letter marked as sent")
    return {}
