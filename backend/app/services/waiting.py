"""What happens next for each person, and what is waiting for the manager. Worked out from the saved records each time."""

from app.models import candidates, decisions, interviews, jobs, rules, screenings
from app.services import approval, letters, scoring

DONE = ("offer sent", "rejection sent")


def items(connection):
    """(what waits for the manager, {job id: {"cvs": how many, "done": how many were told yes or no}})."""
    found, counts = [], {}
    for job in jobs.shown(connection):
        approved = rules.versions(connection, job["id"])
        count = counts[job["id"]] = {"cvs": 0, "done": 0}

        def add(what, who=None, candidate_id=None):
            found.append({"job_id": job["id"], "candidate_id": candidate_id, "title": job["title"], "who": who, "what": what})

        if not approved:
            add("Write and approve the rules")
            continue
        if approval.has_unapproved_changes(rules.draft(connection, job["id"]), approved):
            add("Approve the changed rules")
        for person in candidates.in_job(connection, job["id"]):
            what, yours = next_step(connection, person["id"])
            count["cvs"] += 1
            count["done"] += what in DONE
            if yours:
                add(what, person["name"] or person["file_name"], person["id"])
    return found, counts


def next_step(connection, candidate_id):
    """(what happens next for this person, whether it is the manager's turn).
    The pages choose their buttons by these words: change them in candidate/steps.js and home.js too."""
    decision = decisions.latest(connection, candidate_id)
    if decision:
        letter = letters.latest(connection, candidate_id)
        name = letters.kind_for(decision)
        # A sent offer is not "out of date", but after a change to no it is still the wrong letter.
        if letter is None or letter["out_of_date"] or letter["kind"] != name:
            return f"draft the {name}", True
        if letter["sent_by"]:
            return f"{name} sent", False
        return (f"send the {name} and mark it as sent" if letter["approved_by"] else f"approve and send the {name}"), True

    screening = screenings.latest(connection, candidate_id)
    if screening["status"] == "needs text":
        return "could not be read, paste its text", True
    if screening["status"] == "failed":
        return "the check failed, try again", True
    if screening["status"] != "done":
        return "Scout is checking the CV", False
    results, to_ask = scoring.current(connection, candidate_id, screening)
    if any(result["conflict"] for result in results):
        return "the CV and the chat differ", True
    chat = interviews.latest(connection, candidate_id)
    status = chat and chat["status"]
    if status == "wants person":
        return "asked for a person", True
    if status == "finished":
        return "assess the chat answers", True
    if status == "invited":
        return "waiting for them to chat", False
    if status == "started":
        return "answering the chat now", False
    something_open = to_ask or any(result["outcome"] == "unclear" for result in results)
    # Someone who already failed a must-have goes to the decision. The manager can still choose to invite them.
    failed = any(result["kind"] == "must" and result["outcome"] == "not met" for result in results)
    if not status and something_open and not failed and _has_questions(connection, screening["rule_version_id"]):
        return "invite to chat", True
    return "ready for your decision", True


def _has_questions(connection, version_id):
    """Without a main question in the rules there is nothing the chat could ask."""
    return any(rule["main_question"] is not None for rule in rules.of_version(connection, version_id))
