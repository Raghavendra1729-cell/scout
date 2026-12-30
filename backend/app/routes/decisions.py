"""What the manager decides about a candidate: settle a difference, say yes or no, and ask why later."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, Field

from app import candidates, db, events, fairness, mask, results as grouping, why
from app.ai.client import ModelError
from app.routes.shared import NO_CANDIDATE, Manager, locked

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
        if _just_saved(connection, candidate_id, body, name):  # a double click
            return {}
        screening = candidates.latest_screening(connection, candidate_id)
        if candidates.stamp(connection, candidate_id, screening) != body.seen:
            raise HTTPException(409, "There are new results or another decision since you opened this page. "
                                     "Reload it, then decide.")
        connection.execute(
            """insert into decisions (candidate_id, rule_version_id, choice, reason, decided_by)
               values (%s, %s, %s, %s, %s)""",
            [candidate_id, screening["rule_version_id"], body.choice, body.reason, name])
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
        warned = connection.execute(
            "select why from events where candidate_id = %s and action = 'reason warned' and details->>'reason' = %s"
            " order by id desc limit 1", [candidate_id, body.reason]).fetchone()
    if body.keep and warned:
        return None, {"warning": warned["why"]}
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


def _just_saved(connection, candidate_id, body, name):
    return connection.execute(
        """select 1 from (select choice, reason, decided_by, created_at from decisions
                          where candidate_id = %s order by id desc limit 1) d
           where d.choice = %s and d.reason = %s and d.decided_by = %s and d.created_at > now() - interval '30 seconds'""",
        [candidate_id, body.choice, body.reason, name]).fetchone() is not None


def _as_shown(connection, candidate_id, screening):
    """The score and the suggestion, kept with the decision so that a later change of the points or steps cannot rewrite them."""
    found = grouping.current(connection, candidate_id, screening)
    score = grouping.score(*found)
    suggested = candidates.suggestion_for(connection, candidate_id, candidates.chat_so_far(connection, candidate_id), *found)
    return {"score": score and score["now"], "points": score and grouping.points(*found),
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
        screening = candidates.latest_screening(connection, candidate_id)
        if candidates.stamp(connection, candidate_id, screening) != body.seen:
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
