"""The sample job: made once, opened again after that, and reset by putting the old one out of sight."""

import io

from fastapi import APIRouter, HTTPException, Request, UploadFile
from psycopg.types.json import Jsonb

from app import db, events, rules, sample
from app.routes.candidates import add_cv
from app.routes.manager import Manager

router = APIRouter(prefix="/api/sample")
# A blank one-page PDF, standing in for a scan. Each object starts its own line, or the reader cannot find them.
BLANK_PDF = (b"%PDF-1.4\n1 0 obj\n<</Type/Catalog/Pages 2 0 R>>\nendobj\n2 0 obj\n<</Type/Pages/Kids[3 0 R]/Count 1>>\nendobj\n"
             b"3 0 obj\n<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>\nendobj\ntrailer\n<</Root 1 0 R>>\n%%EOF")


def _make(state, actor, replace):
    with db.connect(state.database_url) as connection:
        connection.execute("select pg_advisory_xact_lock(1)")  # two clicks cannot make two samples
        old = connection.execute(
            "select id, created_at > now() - interval '1 minute' as recent from jobs"
            " where is_sample and not archived order by id desc limit 1").fetchone()
        if old and not replace:
            return old["id"]
        if old and old["recent"]:
            raise HTTPException(429, "The sample was made less than a minute ago. Wait a moment before resetting it.")
        connection.execute("update jobs set archived = true where is_sample")
        job_id = connection.execute(
            """insert into jobs (title, description, apply_token, is_sample)
               values (%s, %s, md5(random()::text) || md5(random()::text), true) returning id""",
            [sample.TITLE, sample.DESCRIPTION]).fetchone()["id"]
        events.write(connection, actor, "job added", job_id=job_id, details={"title": sample.TITLE, "sample": True})
        listed = [rule | {"ask": rule.get("ask", False)} for rule in sample.RULES]
        rules.approve(connection, job_id, listed, 0, actor)
        for kind, text in (("advert", sample.ADVERT), ("outreach", sample.OUTREACH)):
            connection.execute(
                """insert into drafts (job_id, kind, text, terms, approved_by, approved_at)
                   values (%s, %s, %s, %s, %s, now())""", [job_id, kind, text, Jsonb({"rules_version": 1}), actor])
    files = [(name, text.encode()) for name, text in sample.CVS.items()] + [(sample.SCAN, BLANK_PDF)]
    for name, data in files:
        add_cv(state, job_id, actor, UploadFile(io.BytesIO(data), filename=name))
    state.wake.set()
    return job_id


@router.post("", status_code=201)
def open_sample(name: Manager, request: Request):
    return {"id": _make(request.app.state, name, replace=False)}


@router.post("/reset", status_code=201)
def reset_sample(name: Manager, request: Request):
    return {"id": _make(request.app.state, name, replace=True)}
