"""Endpoints that need no login."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.models import db

router = APIRouter(prefix="/api")


@router.get("/health")
def health(request: Request):
    database_up = db.is_up(request.app.state.database_url)
    body = {"app": "ok", "database": "ok" if database_up else "down"}
    return JSONResponse(body, status_code=200 if database_up else 503)
