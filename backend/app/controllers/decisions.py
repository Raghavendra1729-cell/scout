"""What the manager decides about a candidate: settle a difference, say yes or no, and ask why later."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, Field

from app.controllers.shared import NO_CANDIDATE, Manager, locked
from app.models import candidates, db, decisions, events, interviews, results as saved, screenings
from app.services import fairness, mask, overview, scoring, why
from app.services.ai.client import ModelError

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
    """Only a person decides. A new decision is added; earlier ones stay."""
    state = request.app.state
    warning, record = _look_at_reason(state, candidate_id, body)
    if warning:
        response.status_code = 200
        return {"warning": warning}

    with db.connect(state.database_url) as connection:
        candidate = locked(connection, candidate_id)
        if decisions.just_saved(connection, candidate_id, body.choice, body.reason, name):  # a double click
            return {}
        screening = screenings.latest(connection, candidate_id)
        if overview.stamp(connection, candidate_id, screening) != body.seen:
            raise HTTPException(409, "There are new results or another decision since you opened this page. "
                                     "Reload it, then decide.")
        decisions.add(connection, candidate_id, screening["rule_version_id"], body.choice, body.reason, name)
        events.write(connection, name, "decided", job_id=candidate["job_id"], candidate_id=candidate_id, why=body.reason,
                     details={"choice": body.choice, "rules_version": screening["version"],
                              "screening_id": screening["id"], "check_status": screening["status"],
                              **_as_shown(connection, candidate_id, screening), **record})
    return {}


def _look_at_reason(state, candidate_id, body):
    """(a warning to show, what to record). A reason that looks unfair is pointed out once.
    The manager can change it or keep it: never blocked."""
    with db.connect(state.database_url) as connection:
        person = candidates.person(connection, candidate_id)
        if person is None:
            raise HTTPException(404, NO_CANDIDATE)
        warned = events.warned_about(connection, candidate_id, body.reason)
    if body.keep and warned:
        return None, {"warning": warned}
    try:
        warning = fairness.check_reason(state.model, body.reason, mask.mask(person, body.reason)[0])
    except ModelError:
        return None, {"fairness_check": "could not run"}
    if not warning:
        return None, {}
    if body.keep:
        return None, {"warning": warning}
    with db.connect(state.database_url) as connection:
        events.write(connection, "Scout", "reason warned", job_id=person["job_id"], candidate_id=candidate_id,
                     why=warning, details={"reason": body.reason})
    return warning, {}


def _as_shown(connection, candidate_id, screening):
    """The score and the suggestion, kept with the decision so that a later change of the points or steps cannot rewrite them."""
    found = scoring.current(connection, candidate_id, screening)
    score = scoring.score(*found)
    suggested = overview.suggestion(connection, candidate_id, interviews.latest(connection, candidate_id), *found)
    return {"score": score and score["now"], "points": score and scoring.points(*found),
            "suggested": suggested and suggested["choice"], "suggested_why": suggested and suggested["why"]}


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
        screening = screenings.latest(connection, candidate_id)
        if overview.stamp(connection, candidate_id, screening) != body.seen:
            raise HTTPException(409, "The results changed since you opened this page. Reload it, then settle it.")
        results, _ = scoring.current(connection, candidate_id, screening)
        entry = next((r for r in results if r["rule_id"] == body.rule_id), None)
        if entry is None or not (entry["conflict"] or entry["differs"]):
            raise HTTPException(409, "There is nothing to settle for that rule. Reload the page.")
        saved.add_from_manager(connection, candidate_id, screening["id"], body.rule_id, body.outcome, body.reason, name)
        events.write(connection, name, "conflict settled", job_id=candidate["job_id"], candidate_id=candidate_id,
                     why=body.reason, details={"rule": entry["rule"], "outcome": body.outcome})
    return {}


class Question(BaseModel):
    question: Annotated[str, Field(max_length=500), AfterValidator(_reason)]


@router.post("/candidates/{candidate_id}/ask")
def ask_why(candidate_id: int, body: Question, name: Manager, request: Request):
    state = request.app.state
    with db.connect(state.database_url) as connection:
        person = candidates.person(connection, candidate_id)
        if person is None:
            raise HTTPException(404, NO_CANDIDATE)
        record = why.entries(connection, candidate_id, person["job_id"])
        flagged = why.warning(connection, candidate_id)

    found = why.answer(state.model, person, body.question, record)
    with db.connect(state.database_url) as connection:
        events.write(connection, name, "asked why", job_id=person["job_id"], candidate_id=candidate_id,
                     details={"question": body.question, "answer": found["answer"],
                              "used": [entry["text"] for entry in found["entries"]]})
    return found | {"warning": flagged}
