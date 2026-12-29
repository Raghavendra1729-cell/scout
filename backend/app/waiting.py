"""What is waiting for the manager, worked out from the saved records each time."""

from app import results as grouping, rules
from app.routes.candidates import latest_screening
from app.routes.letters import latest as latest_letter


def items(connection):
    found = []
    for job in connection.execute("select id, title from jobs where not archived order by id desc").fetchall():
        approved = rules.versions(connection, job["id"])

        def add(what, candidate_id=None):
            found.append({"job_id": job["id"], "candidate_id": candidate_id, "title": job["title"], "what": what})

        if not approved:
            add("Write and approve the rules")
            continue
        if rules.has_unapproved_changes(rules.draft(connection, job["id"]), approved):
            add("Approve the changed rules")
        for candidate in connection.execute(
                "select id, coalesce(applicant_name, name, file_name) as name from candidates where job_id = %s order by id",
                [job["id"]]).fetchall():
            what = _next_step(connection, candidate["id"])
            if what:
                add(f"{candidate['name']}: {what}", candidate["id"])
    return found


def _next_step(connection, candidate_id):
    """The one thing the manager should do next for this person, or None."""
    decision = connection.execute(
        "select choice from decisions where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()
    if decision:
        letter = latest_letter(connection, candidate_id)
        name = "offer" if decision["choice"] == "yes" else "rejection"
        if letter is None or letter["out_of_date"]:
            return f"draft the {name}"
        return None if letter["sent_by"] else f"approve and send the {name}"

    screening = latest_screening(connection, candidate_id)
    if screening["status"] == "needs text":
        return "could not be read, paste its text"
    if screening["status"] == "failed":
        return "the check failed, try again"
    if screening["status"] != "done":
        return None  # Scout is still working
    results, _ = grouping.current(connection, candidate_id, screening)
    if any(result["conflict"] for result in results):
        return "the CV and the chat differ"
    chat = connection.execute(
        "select status from interviews where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()
    status = chat and chat["status"]
    if status == "wants person":
        return "asked for a person"
    if status == "finished":
        return "assess the chat answers"
    if status == "started":
        return None  # they are answering
    return "ready for your decision"
