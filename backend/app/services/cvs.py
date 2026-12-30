"""Adding a CV: read the file, keep it, and put the candidate in the queue to be checked."""

import uuid

from app.models import candidates, db, events, jobs, rules, screenings
from app.services import extract


def add(state, job_id, actor, file, applicant=(None, None)):
    """Saves one file as a candidate waiting to be checked. Raises extract.Refused if it is outside the limits."""
    file_name = (file.filename or "cv").replace("\x00", "")[-200:]
    data = file.file.read(extract.MAX_BYTES + 1)

    text, warning, unreadable = None, None, None
    try:
        found = extract.read(data, file_name)
        text, warning = found.text, found.warning
    except extract.Unreadable as error:
        unreadable = str(error)

    # The stored name is ours: the uploaded name is never used as a path.
    state.files_dir.mkdir(parents=True, exist_ok=True)
    path = state.files_dir / f"{uuid.uuid4().hex}{extract.kind(file_name)}"
    path.write_bytes(data)

    with db.connect(state.database_url) as connection:
        # Locked, so new rules cannot be approved between reading the version and adding the candidate.
        jobs.get(connection, job_id, lock=True)
        version = rules.latest_version(connection, job_id)
        candidate_id = candidates.add(connection, job_id, path.name, file_name, text, warning, applicant)
        screenings.add(connection, candidate_id, version["id"], "needs text" if unreadable else "waiting", unreadable)
        events.write(connection, actor, "applied" if applicant[0] else "cv uploaded", job_id=job_id, candidate_id=candidate_id,
                     details={"file_name": file_name})
        if unreadable:
            events.write(connection, "Scout", "cv unreadable", job_id=job_id, candidate_id=candidate_id, why=unreadable)
    return {"id": candidate_id, "file_name": file_name} | ({"unreadable": True} if unreadable else {})
