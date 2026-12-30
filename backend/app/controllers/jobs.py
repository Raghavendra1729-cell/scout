"""Adding a job, and agreeing on its rules. Each change needs the manager's name."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, Field

from app.controllers.shared import Manager, clean, existing_job
from app.models import db, events, jobs, rules, screenings
from app.services import advert, approval, extract, fairness, intake
from app.services.ai.client import ModelError

router = APIRouter(prefix="/api")


class NewJob(BaseModel):
    title: clean(200)
    description: clean(50_000)


def one_line(value):
    return " ".join((value or "").replace("\x00", "").split())


def _rule_text(value):
    value = one_line(value)
    if not value or len(value) > 500:
        raise ValueError("must be 1 to 500 characters")
    return value


def _question(value):
    if len(one_line(value)) > 500:
        raise ValueError("must be at most 500 characters")
    return one_line(value) or None


class Rule(BaseModel):
    kind: Literal["must", "good"]
    text: Annotated[str, AfterValidator(_rule_text)]
    question: Annotated[str | None, AfterValidator(_question)] = None
    ask: bool = False  # asked in the interview, not looked for in the CV


class Rules(BaseModel):
    rules: list[Rule] = Field(max_length=30)


class Approval(Rules):
    base_version: int


class Answers(BaseModel):
    answers: list[Annotated[str, Field(max_length=2000)]] = Field(max_length=3)


def _texts(listed):
    """Every rule and question, as the fairness checks see them."""
    return [text for rule in listed for text in (rule["text"], rule.get("question")) if text]


def refusal(state, actor, job_id, refused):
    fairness.record(state.database_url, actor, job_id, refused)
    return JSONResponse({"detail": fairness.REFUSED, "refused": refused}, status_code=422)


def _connect(request):
    return db.connect(request.app.state.database_url)


@router.post("/jobs", status_code=201)
def add_job(body: NewJob, name: Manager, request: Request):
    with _connect(request) as connection:
        # A double click: the second request waits for the first, then finds its job.
        db.one_at_a_time(connection, 2, f"{name}\n{body.title}\n{body.description}")
        if same := jobs.just_added(connection, name, body.title, body.description):
            return {"id": same["id"]}
        job_id = jobs.add(connection, body.title, body.description)
        events.write(connection, name, "job added", job_id=job_id, details={"title": body.title})
    return {"id": job_id}


@router.get("/jobs/{job_id}")
def get_job(job_id: int, name: Manager, request: Request):
    with _connect(request) as connection:
        job = existing_job(connection, job_id)
        approved = rules.versions(connection, job_id)
        draft = rules.draft(connection, job_id)
        words = advert.current(connection, job_id)
        state = jobs.state(connection, job_id)
    return job | state | {
        "advert": words,
        "draft": draft,
        "versions": approved,
        "unapproved_changes": approval.has_unapproved_changes(draft, approved),
    }


@router.post("/job-file")
def read_job_file(file: UploadFile, name: Manager):
    """The text of an uploaded job description, for the manager to look over before saving. The file is not kept."""
    try:
        return {"text": extract.read(extract.up_to_limit(file.file), file.filename or "").text}
    except extract.Refused as error:
        raise HTTPException(422, str(error))
    except extract.Unreadable as error:
        raise HTTPException(422, f"{error} Type or paste the description into the box instead.")


@router.post("/jobs/{job_id}/questions")
def ask_questions(job_id: int, name: Manager, request: Request):
    state = request.app.state
    with _connect(request) as connection:
        job = existing_job(connection, job_id)
    if job["intake"]:  # asked already: the same questions, and no new AI call
        return {"questions": job["intake"]["questions"]}

    asked = intake.questions(state.model, job)
    with _connect(request) as connection:
        job = existing_job(connection, job_id, lock=True)
        if job["intake"]:  # the page was opened twice, and the other request was faster
            return {"questions": job["intake"]["questions"]}
        jobs.save_intake(connection, job_id, {"questions": asked})
        events.write(connection, "Scout", "questions asked", job_id=job_id, details={"questions": asked})
    return {"questions": asked}


@router.post("/jobs/{job_id}/draft")
def draft_rules(job_id: int, body: Answers, name: Manager, request: Request):
    state = request.app.state
    with _connect(request) as connection:
        job = existing_job(connection, job_id)
        if rules.versions(connection, job_id):
            raise HTTPException(409, "The rules are already approved. Reload the page, then press Change rules.")
        before = rules.draft(connection, job_id)
    asked = (job["intake"] or {}).get("questions", [])

    drafted, refused, left_out = intake.draft(state.model, job, asked, body.answers)

    fairness.record(state.database_url, "Scout", job_id, refused)
    with _connect(request) as connection:
        existing_job(connection, job_id, lock=True)
        # The AI call takes a while: the manager may have written or approved rules meanwhile.
        if rules.versions(connection, job_id) or rules.draft(connection, job_id) != before:
            raise HTTPException(409, "The rules were changed while Scout was drafting. Reload the page.")
        jobs.save_intake(connection, job_id, {"questions": asked, "answers": body.answers, "refused": refused,
                                              "left_out": left_out})
        events.write(connection, name, "questions answered", job_id=job_id,
                     details={"answers": body.answers, "left_out": left_out})
        approval.save_draft(connection, job_id, drafted, "Scout")
    return {"rules": drafted, "refused": refused, "left_out": left_out}


@router.put("/jobs/{job_id}/rules")
def save_rules(job_id: int, body: Rules, name: Manager, request: Request):
    listed = [rule.model_dump() for rule in body.rules]
    with _connect(request) as connection:
        existing_job(connection, job_id)
    if refused := fairness.refused_by_code(_texts(listed)):
        return refusal(request.app.state, name, job_id, refused)

    with _connect(request) as connection:
        existing_job(connection, job_id, lock=True)
        approval.save_draft(connection, job_id, listed, name)
    return {}


@router.post("/jobs/{job_id}/approve", status_code=201)
def approve_rules(job_id: int, body: Approval, name: Manager, request: Request):
    state = request.app.state
    listed = [rule.model_dump() for rule in body.rules]
    with _connect(request) as connection:
        existing_job(connection, job_id)
        approved = approval.check_can_approve(connection, job_id, listed, body.base_version)

    refused = fairness.refused_by_code(_texts(listed))
    if not refused:
        already = set(_texts(approved[0]["rules"])) if approved else set()
        try:
            refused = fairness.refused_by_ai(state.model, [text for text in _texts(listed) if text not in already])
        except ModelError as error:
            raise HTTPException(503, f"The rules were not approved, because the fairness check could not run. {error}")
    if refused:
        return refusal(state, name, job_id, refused)

    with _connect(request) as connection:
        existing_job(connection, job_id, lock=True)  # one approval at a time for a job
        number = approval.approve(connection, job_id, listed, body.base_version, name)
        # Every candidate is checked again, in the same transaction as the new version.
        screenings.add_for_job(connection, job_id, rules.latest_version(connection, job_id)["id"])
    request.app.state.wake.set()  # after saving, so the new checks are visible to the worker
    return {"version": number}
