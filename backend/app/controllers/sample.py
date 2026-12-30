"""The sample job: made once, opened again after that, and reset by putting the old one out of sight."""

import io

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from app.controllers.shared import Manager
from app.models import db, drafts, events, jobs
from app.services import approval, cvs, sample

router = APIRouter(prefix="/api/sample")


def _make(state, actor, replace):
    with db.connect(state.database_url) as connection:
        db.one_at_a_time(connection, 1, "sample")  # two clicks cannot make two samples
        old = jobs.sample(connection)
        if old and not replace:
            return old["id"]
        if old and old["recent"]:
            raise HTTPException(429, "The sample was made less than a minute ago. Wait a moment before resetting it.")
        jobs.archive_samples(connection)
        job_id = jobs.add(connection, sample.TITLE, sample.DESCRIPTION, is_sample=True)
        events.write(connection, actor, "job added", job_id=job_id, details={"title": sample.TITLE, "sample": True})
        approval.approve(connection, job_id, sample.RULES, 0, actor)
        drafts.add_advert(connection, job_id, {"advert": sample.ADVERT, "outreach": sample.OUTREACH}, 1, actor)
    files = [(name, text.encode()) for name, text in sample.CVS.items()] + [(sample.SCAN, sample.SCAN_FILE.read_bytes())]
    for name, data in files:
        cvs.add(state, job_id, actor, UploadFile(io.BytesIO(data), filename=name))
    state.wake.set()
    return job_id


@router.post("", status_code=201)
def open_sample(name: Manager, request: Request):
    return {"id": _make(request.app.state, name, replace=False)}


@router.post("/reset", status_code=201)
def reset_sample(name: Manager, request: Request):
    return {"id": _make(request.app.state, name, replace=True)}


@router.get("/scan")
def scan(name: Manager):
    """The made-up scan, so that whoever tries the sample can read it and type its text."""
    return FileResponse(sample.SCAN_FILE, media_type="application/pdf")
