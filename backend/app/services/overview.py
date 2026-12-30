"""What the manager sees: one candidate's page, and the list of a job. Only reads."""

from app.models import candidates, decisions, events, interviews, results as saved, rules, screenings
from app.services import hide, letters, scoring, waiting


def page(connection, candidate_id):
    """Everything on one candidate's page, or None if there is no such candidate."""
    candidate = candidates.get(connection, candidate_id)
    if candidate is None:
        return None
    markers = candidate.pop("markers")  # holds the real values: it must never be sent
    screening = screenings.latest(connection, candidate_id)
    # Taken before the results: if something is saved while we read, the stamp is old and a decision on this page is refused.
    seen = stamp(connection, candidate_id, screening)
    results, to_ask = scoring.current(connection, candidate_id, screening)
    chat = chat_so_far(connection, candidate_id)
    next_step, yours = waiting.next_step(connection, candidate_id)
    return candidate | scoring.group_of(screening, results) | {
        "status": screening["status"], "error": screening["error"], "warnings": screening["warnings"] or [],
        "version": screening["version"], "latest_version": rules.latest_version(connection, candidate["job_id"])["number"],
        "model": screening["model"], "hidden_text": screening["hidden_text"],
        "cv_text": hide.readable(screening["hidden_text"], markers),
        "results": results, "to_ask": to_ask, "score": scoring.score(results, to_ask),
        "suggestion": suggestion(connection, candidate_id, chat, results, to_ask),
        "chat": chat, "asked": questions_asked(connection, candidate_id),
        "decisions": decisions.of_candidate(connection, candidate_id), "letter": letters.latest(connection, candidate_id),
        "history": history(connection, candidate["job_id"], candidate_id),
        "seen": seen, "next": next_step, "next_is_yours": yours,
    }


def in_job(connection, job_id):
    """The job's list, and how far the checks are."""
    listed = [person | _row(connection, person["id"]) for person in candidates.in_job(connection, job_id)]
    statuses = [person["status"] for person in listed]
    return {
        "candidates": sorted(listed, key=scoring.sort_key),
        "progress": {"total": len(listed), "checked": statuses.count("done"),
                     "pending": statuses.count("waiting") + statuses.count("in progress"),
                     "needs_text": statuses.count("needs text"), "failed": statuses.count("failed")},
    }


def _row(connection, candidate_id):
    screening = screenings.latest(connection, candidate_id)
    results, to_ask = scoring.current(connection, candidate_id, screening)
    chat, decision = interviews.latest(connection, candidate_id), decisions.latest(connection, candidate_id)
    next_step, yours = waiting.next_step(connection, candidate_id)
    # Must-haves only: a missing extra must not look like a failure. Extras are counted by group().
    outcomes = [result["outcome"] for result in results if result["kind"] == "must"]
    return scoring.group_of(screening, results) | {
        "status": screening["status"], "version": screening["version"],
        "met": outcomes.count("met"), "not_met": outcomes.count("not met"), "unclear": outcomes.count("unclear"),
        "score": scoring.score(results, to_ask),
        "suggestion": suggestion(connection, candidate_id, chat, results, to_ask),
        "tricked": scoring.flagged(connection, candidate_id),
        "chat": chat["status"] if chat else None,
        "decision": decision["choice"] if decision else None, "next": next_step, "next_is_yours": yours,
    }


def chat_so_far(connection, candidate_id):
    """The latest invitation's state, with every message of every chat with this candidate."""
    latest = interviews.latest(connection, candidate_id)
    if latest is None:
        return None
    said = [{"id": m["id"], "from": m["sender"], "text": m["text"], "reason": m["follow_up_reason"], "at": m["created_at"]}
            for m in interviews.all_messages(connection, candidate_id)]
    return {"status": latest["status"], "warning": latest["warning"],
            "path": f"/chat/{latest['invite_token']}", "messages": said}


def questions_asked(connection, candidate_id):
    """What the candidate asked in the chat. Scout does not answer, so the manager must see it."""
    return list(dict.fromkeys(events.candidate_questions(connection, candidate_id)))  # the same words are shown once


def suggestion(connection, candidate_id, chat, results, to_ask):
    """Only after a chat whose answers were read. Before that there is nothing to suggest."""
    if not (results and chat and chat["status"] == "assessed"):
        return None
    return scoring.suggest(connection, candidate_id, results, to_ask)


def as_shown(connection, candidate_id, screening):
    """The score and the suggestion, kept with a decision so that a later change of the points or steps cannot rewrite them."""
    found = scoring.current(connection, candidate_id, screening)
    score = scoring.score(*found)
    suggested = suggestion(connection, candidate_id, interviews.latest(connection, candidate_id), *found)
    return {"score": score and score["now"], "points": score and scoring.points(*found),
            "suggested": suggested and suggested["choice"], "suggested_why": suggested and suggested["why"]}


def stamp(connection, candidate_id, screening):
    """Changes whenever the results or the decisions on the candidate's page change."""
    decision = decisions.latest(connection, candidate_id)
    return f"{screening['id']}-{saved.newest_id(connection, candidate_id)}-{decision['id'] if decision else 0}"


def history(connection, job_id, candidate_id):
    """Everything about one candidate, oldest first, with each check's own results."""
    versions = screenings.done(connection, candidate_id)
    entries = []
    for event in events.of_candidate(connection, candidate_id, job_id):
        if event["action"] == "rule refused":  # about the job, not this person
            continue
        details = event["details"] or {}
        entry = {
            "actor": event["actor"], "action": event["action"], "why": event["why"], "at": event["created_at"],
            "version": details.get("version") or details.get("rules_version"), "choice": details.get("choice"),
            "score": details.get("score"), "suggested": details.get("suggested"),
            "file_name": details.get("file_name"), "model": details.get("model"), "question": details.get("question"),
            "answer": details.get("answer") if event["action"] == "asked why" else None, "results": None,
        }
        if event["action"] == "cv checked":
            # Records made before the id was saved: a candidate had only one check then.
            screening_id = details.get("screening_id") or (next(iter(versions)) if len(versions) == 1 else None)
            if screening_id in versions:
                entry.update(version=versions[screening_id], results=_found(connection, screening_id))
        elif event["action"] == "chat assessed":
            entry["results"] = saved.of_chat(connection, details["interview_id"])
        entries.append(entry)
    return entries


def _found(connection, screening_id):
    """What one CV check found, as shown in the history."""
    return [{key: row[key] for key in ("kind", "rule", "outcome", "reason", "quote", "flag", "kept_from")}
            for row in scoring.cv_results(connection, screening_id)]
