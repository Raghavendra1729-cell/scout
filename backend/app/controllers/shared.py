"""What several controllers need: who is asking, clean text, and a job or candidate that must exist."""

from typing import Annotated

from fastapi import Depends, HTTPException
from pydantic import AfterValidator

from app.controllers import auth
from app.models import candidates, jobs

NO_CANDIDATE = "This candidate does not exist. Go back to the home page."
NO_JOB = "This job does not exist. Go back to the home page."
Manager = Annotated[str, Depends(auth.require_manager)]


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


def existing_job(connection, job_id, lock=False):
    job = jobs.get(connection, job_id, lock)
    if job is None:
        raise HTTPException(404, NO_JOB)
    return job


def locked(connection, candidate_id):
    """The candidate with their job locked, so rules cannot be approved while we look and save."""
    found = candidates.lock(connection, candidate_id)
    if found is None:
        raise HTTPException(404, NO_CANDIDATE)
    return found
