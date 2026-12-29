"""Manager endpoints. Everything except login needs the session cookie."""

import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, Field

from app import auth, db, events, rules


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
    passcode: str
    name: clean(80)


class NewJob(BaseModel):
    title: clean(200)
    description: clean(50_000)


class Rule(BaseModel):
    kind: Literal["must", "good"]
    text: clean(500)


class Rules(BaseModel):
    rules: list[Rule] = Field(max_length=30)


class Approval(Rules):
    base_version: int


Manager = Annotated[str, Depends(auth.require_manager)]

router = APIRouter(prefix="/api")


def _connect(request):
    return db.connect(request.app.state.database_url)


def _job(connection, job_id, lock=False):
    row = connection.execute(
        "select id, title, description from jobs where id = %s" + (" for update" if lock else ""), [job_id]
    ).fetchone()
    if row is None:
        raise HTTPException(404, "No such job")
    return row


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    state = request.app.state
    if not state.passcode:
        raise HTTPException(503, "Login is off until MANAGER_PASSCODE is set on the server.")

    if not state.session_secret:
        raise HTTPException(503, "Login is off until SESSION_SECRET is set on the server.")

    address = auth.client_address(request)
    if state.failures.blocked(address):
        raise HTTPException(429, "Too many wrong passcodes. Wait a minute and try again.")
    if not auth.hmac.compare_digest(body.passcode.encode(), state.passcode.encode()):
        state.failures.add(address)
        raise HTTPException(401, "Wrong passcode")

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
    waiting, jobs = [], []
    with _connect(request) as connection:
        for job in connection.execute("select id, title from jobs where not archived order by id desc").fetchall():
            approved = rules.versions(connection, job["id"])
            jobs.append(job | {"version": approved[0]["number"] if approved else None})

            if not approved:
                what = "Write and approve the rules"
            elif rules.has_unapproved_changes(rules.draft(connection, job["id"]), approved):
                what = "Approve the changed rules"
            else:
                continue
            waiting.append({"job_id": job["id"], "title": job["title"], "what": what})
    return {"waiting": waiting, "jobs": jobs}


@router.post("/jobs", status_code=201)
def add_job(body: NewJob, name: Manager, request: Request):
    with _connect(request) as connection:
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
    return job | {
        "draft": draft,
        "versions": approved,
        "unapproved_changes": rules.has_unapproved_changes(draft, approved),
    }


@router.put("/jobs/{job_id}/rules")
def save_rules(job_id: int, body: Rules, name: Manager, request: Request):
    with _connect(request) as connection:
        _job(connection, job_id, lock=True)
        rules.save_draft(connection, job_id, [rule.model_dump() for rule in body.rules], name)
    return {}


@router.post("/jobs/{job_id}/approve", status_code=201)
def approve_rules(job_id: int, body: Approval, name: Manager, request: Request):
    with _connect(request) as connection:
        _job(connection, job_id, lock=True)  # one approval at a time for a job
        number = rules.approve(connection, job_id, [r.model_dump() for r in body.rules], body.base_version, name)
    return {"version": number}
