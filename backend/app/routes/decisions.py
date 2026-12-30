"""What the manager decides about a candidate: settle a difference, say yes or no, and ask why later."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, Field

from app import chat, db, events, fairness, results as grouping, why
from app.ai.client import ModelError
from app.routes.candidates import chat_so_far, latest_screening, locked, stamp, suggestion_for
from app.routes.manager import Manager

router = APIRouter(prefix="/api")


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
        if stamp(connection, candidate_id, screening) != body.seen:
            raise HTTPException(409, "There are new results or another decision since you opened this page. "
                                     "Reload it, then decide.")
        found_now = grouping.current(connection, candidate_id, screening)
        score = grouping.score(*found_now)
        suggested = suggestion_for(connection, candidate_id, chat_so_far(connection, candidate_id), *found_now)
        connection.execute(
            """insert into decisions (candidate_id, rule_version_id, choice, reason, decided_by)
               values (%s, %s, %s, %s, %s)""",
            [candidate_id, screening["rule_version_id"], body.choice, body.reason, name])
        events.write(connection, name, "decided", job_id=job_id, candidate_id=candidate_id, why=body.reason,
                     details={"choice": body.choice, "rules_version": screening["version"],
                              "screening_id": screening["id"], "check_status": screening["status"],
                              # Kept as they were shown, so that a later change of the points or steps cannot rewrite them.
                              "score": score and score["now"], "points": score and grouping.points(*found_now),
                              "suggested": suggested and suggested["choice"],
                              "suggested_why": suggested and suggested["why"], **record})
    return {}


class Resolution(BaseModel):
    rule_id: int
    outcome: Literal["met", "not met"]
    reason: Annotated[str, Field(max_length=2000), AfterValidator(_reason)]
    seen: str


@router.post("/candidates/{candidate_id}/resolve", status_code=201)
def resolve(candidate_id: int, body: Resolution, name: Manager, request: Request):
    """The CV and the chat disagree, or give different details: the manager says what is right. Both stay on record."""
    with db.connect(request.app.state.database_url) as connection:
        candidate = locked(connection, candidate_id)
        screening = latest_screening(connection, candidate_id)
        if stamp(connection, candidate_id, screening) != body.seen:
            raise HTTPException(409, "The results changed since you opened this page. Reload it, then settle it.")
        results, _ = grouping.current(connection, candidate_id, screening)
        entry = next((r for r in results if r["rule_id"] == body.rule_id), None)
        if entry is None or not (entry["conflict"] or entry["differs"]):
            raise HTTPException(409, "There is nothing to settle for that rule. Reload the page.")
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
