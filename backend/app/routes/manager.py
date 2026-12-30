"""Logging in with a name, and the home page."""

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app import auth, db, events, rules, waiting
from app.routes.shared import Manager, clean

class Login(BaseModel):
    name: clean(80)


router = APIRouter(prefix="/api")


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    state = request.app.state
    if not state.session_secret:
        raise HTTPException(503, "Login is off until SESSION_SECRET is set on the server.")

    with db.connect(request.app.state.database_url) as connection:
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
    jobs, sample_id = [], None
    with db.connect(request.app.state.database_url) as connection:
        for job in connection.execute("select id, title, is_sample from jobs where not archived order by id desc").fetchall():
            approved = rules.versions(connection, job["id"])
            sample_id = job["id"] if job["is_sample"] else sample_id
            jobs.append(job | {"version": approved[0]["number"] if approved else None})
        found, counts = waiting.items(connection)
    return {"waiting": found, "jobs": [job | counts[job["id"]] for job in jobs], "sample_id": sample_id}
