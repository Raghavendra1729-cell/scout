"""Manager endpoints. Everything except login needs the cookie that holds the typed name."""

import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from pydantic import AfterValidator, BaseModel, Field

from app import auth, db, events, extract, fairness, intake, rules, screen
from app.ai.client import ModelError


def clean(max_length):
    """Trimmed, not empty, not too long, and without the NUL characters Postgres cannot store."""

    def check(value):
        value = value.replace("\x00", "").strip()
        if not value:
            raise ValueError("must not be empty")
        if len(value) > max_length:
            raise ValueError(f"must be at most {max_length} characters")
        return value

    return Annotated[str, AfterValidator(check)]


class Login(BaseModel):
    name: clean(80)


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


def _refusal(state, actor, job_id, refused):
    fairness.record(state.database_url, actor, job_id, refused)
    message = "Scout will not use some of this wording. Change it and try again."
    return JSONResponse({"detail": message, "refused": refused}, status_code=422)


Manager = Annotated[str, Depends(auth.require_manager)]

router = APIRouter(prefix="/api")


def _connect(request):
    return db.connect(request.app.state.database_url)


def _job(connection, job_id, lock=False):
    row = connection.execute(
        "select id, title, description, intake from jobs where id = %s" + (" for update" if lock else ""), [job_id]
    ).fetchone()
    if row is None:
        raise HTTPException(404, "This job does not exist. Go back to the home page.")
    return row


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    state = request.app.state
    if not state.session_secret:
        raise HTTPException(503, "Login is off until SESSION_SECRET is set on the server.")

    with _connect(request) as connection:
        events.write(connection, body.name, "logged in")
    response.set_cookie(
        auth.COOKIE,
        auth.make_session(body.name, state.session_secret),
        max_age=auth.SESSION_SECONDS,
        httponly=True,
        secure=True,
        samesite="strict",
    )
    return {"name": body.name}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(auth.COOKIE)
    return {}


@router.get("/me")
def me(name: Manager):
    return {"name": name}


@router.get("/home")
def home(name: Manager, request: Request):
    from app import waiting  # imported here: it builds on the other route modules

    jobs, sample_id = [], None
    with _connect(request) as connection:
        for job in connection.execute("select id, title, is_sample from jobs where not archived order by id desc").fetchall():
            approved = rules.versions(connection, job["id"])
            sample_id = job["id"] if job["is_sample"] else sample_id
            jobs.append(job | {"version": approved[0]["number"] if approved else None})
        found, counts = waiting.items(connection)
    return {"waiting": found, "jobs": [job | counts[job["id"]] for job in jobs], "sample_id": sample_id}


@router.post("/jobs", status_code=201)
def add_job(body: NewJob, name: Manager, request: Request):
    with _connect(request) as connection:
        # A double click: the second request waits for the first, then finds its job.
        connection.execute("select pg_advisory_xact_lock(2, hashtext(%s))", [f"{name}\n{body.title}\n{body.description}"])
        same = connection.execute(
            """select j.id from jobs j join events e on e.job_id = j.id and e.action = 'job added'
               where e.actor = %s and j.title = %s and j.description = %s and j.created_at > now() - interval '10 seconds'
                 and not exists (select 1 from rule_versions v where v.job_id = j.id)
               order by j.id desc limit 1""", [name, body.title, body.description]).fetchone()
        if same:
            return {"id": same["id"]}
        job_id = connection.execute(
            "insert into jobs (title, description, apply_token) values (%s, %s, %s) returning id",
            [body.title, body.description, secrets.token_urlsafe(24)],
        ).fetchone()["id"]
        events.write(connection, name, "job added", job_id=job_id, details={"title": body.title})
    return {"id": job_id}


@router.get("/jobs/{job_id}")
def get_job(job_id: int, name: Manager, request: Request):
    with _connect(request) as connection:
        job = _job(connection, job_id)
        approved = rules.versions(connection, job_id)
        draft = rules.draft(connection, job_id)
        from app.routes.advert import current  # imported here: advert.py builds on this module
        advert = current(connection, job_id)
        state = connection.execute("select closed_at, is_sample from jobs where id = %s", [job_id]).fetchone()
        closed = state["closed_at"] is not None
    return job | {
        "is_sample": state["is_sample"],
        "advert": advert, "closed": closed,
        "draft": draft,
        "versions": approved,
        "unapproved_changes": rules.has_unapproved_changes(draft, approved),
    }


@router.post("/job-file")
def read_job_file(file: UploadFile, name: Manager):
    """The text of an uploaded job description, for the manager to look over before saving. The file is not kept."""
    try:
        return {"text": extract.read(file.file.read(extract.MAX_BYTES + 1), file.filename or "").text}
    except extract.Refused as error:
        raise HTTPException(422, str(error))
    except extract.Unreadable as error:
        raise HTTPException(422, f"{error} Type or paste the description into the box instead.")


@router.post("/jobs/{job_id}/questions")
def ask_questions(job_id: int, name: Manager, request: Request):
    state = request.app.state
    with _connect(request) as connection:
        job = _job(connection, job_id)
    if job["intake"]:  # asked already: the same questions, and no new AI call
        return {"questions": job["intake"]["questions"]}

    asked = intake.questions(state.model, job)
    with _connect(request) as connection:
        connection.execute("update jobs set intake = %s where id = %s", [Jsonb({"questions": asked}), job_id])
        events.write(connection, "Scout", "questions asked", job_id=job_id, details={"questions": asked})
    return {"questions": asked}


@router.post("/jobs/{job_id}/draft")
def draft_rules(job_id: int, body: Answers, name: Manager, request: Request):
    state = request.app.state
    with _connect(request) as connection:
        job = _job(connection, job_id)
        if rules.versions(connection, job_id):
            raise HTTPException(409, "The rules are already approved. Reload the page, then press Change rules.")
    asked = (job["intake"] or {}).get("questions", [])
    with _connect(request) as connection:
        before = rules.draft(connection, job_id)

    drafted, refused, left_out = intake.draft(state.model, job, asked, body.answers)

    fairness.record(state.database_url, "Scout", job_id, refused)
    with _connect(request) as connection:
        _job(connection, job_id, lock=True)
        # The AI call takes a while: the manager may have written or approved rules meanwhile.
        if rules.versions(connection, job_id) or rules.draft(connection, job_id) != before:
            raise HTTPException(409, "The rules were changed while Scout was drafting. Reload the page.")
        saved = {"questions": asked, "answers": body.answers, "refused": refused, "left_out": left_out}
        connection.execute("update jobs set intake = %s where id = %s", [Jsonb(saved), job_id])
        events.write(connection, name, "questions answered", job_id=job_id,
                     details={"answers": body.answers, "left_out": left_out})
        rules.save_draft(connection, job_id, drafted, "Scout")
    return {"rules": drafted, "refused": refused, "left_out": left_out}


@router.put("/jobs/{job_id}/rules")
def save_rules(job_id: int, body: Rules, name: Manager, request: Request):
    listed = [rule.model_dump() for rule in body.rules]
    with _connect(request) as connection:
        _job(connection, job_id)
    if refused := fairness.refused_by_code(_texts(listed)):
        return _refusal(request.app.state, name, job_id, refused)

    with _connect(request) as connection:
        _job(connection, job_id, lock=True)
        rules.save_draft(connection, job_id, listed, name)
    return {}


@router.post("/jobs/{job_id}/approve", status_code=201)
def approve_rules(job_id: int, body: Approval, name: Manager, request: Request):
    state = request.app.state
    listed = [rule.model_dump() for rule in body.rules]
    with _connect(request) as connection:
        _job(connection, job_id)
        approved = rules.check_can_approve(connection, job_id, listed, body.base_version)

    refused = fairness.refused_by_code(_texts(listed))
    if not refused:
        already = set(_texts(approved[0]["rules"])) if approved else set()
        try:
            refused = fairness.refused_by_ai(state.model, [text for text in _texts(listed) if text not in already])
        except ModelError as error:
            raise HTTPException(503, f"The rules were not approved, because the fairness check could not run. {error}")
    if refused:
        return _refusal(state, name, job_id, refused)

    with _connect(request) as connection:
        _job(connection, job_id, lock=True)  # one approval at a time for a job
        number = rules.approve(connection, job_id, listed, body.base_version, name)
        version_id = connection.execute(
            "select id from rule_versions where job_id = %s and number = %s", [job_id, number]).fetchone()["id"]
        screen.queue_again(connection, job_id, version_id)  # in the same transaction as the new version
    request.app.state.wake.set()  # after saving, so the new checks are visible to the worker
    return {"version": number}
