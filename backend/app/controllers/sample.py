"""Opening and resetting the sample job."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from app.controllers.shared import Manager
from app.services import sample

router = APIRouter(prefix="/api/sample")


def _open(request, actor, replace):
    try:
        return {"id": sample.open_job(request.app.state, actor, replace)}
    except sample.TooSoon as error:
        raise HTTPException(429, str(error))


@router.post("", status_code=201)
def open_sample(name: Manager, request: Request):
    return _open(request, name, replace=False)


@router.post("/reset", status_code=201)
def reset_sample(name: Manager, request: Request):
    return _open(request, name, replace=True)


@router.get("/scan")
def scan(name: Manager):
    """The made-up scan, so that whoever tries the sample can read it and type its text."""
    return FileResponse(sample.SCAN_FILE, media_type="application/pdf")
