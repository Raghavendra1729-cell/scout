"""When rules may be approved, and saving them as the next version."""

import uuid

from app.models import events, rules


class NotAllowed(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _same(first, second):
    """Two lists of rules that say the same things in the same order."""
    def said(listed):
        return [(r["kind"], r["text"], r.get("question"), bool(r.get("ask"))) for r in listed]

    return said(first) == said(second)


def save_draft(connection, job_id, listed, actor):
    rules.save_draft(connection, job_id, listed)
    events.write(connection, actor, "rules draft saved", job_id=job_id, details={"rules": listed})


def has_unapproved_changes(draft_rules, approved):
    if not approved:
        return bool(draft_rules)
    return not _same(draft_rules, approved[0]["rules"])


def check_can_approve(connection, job_id, listed, base_version):
    """The plain checks. Returns the approved versions so far."""
    approved = rules.versions(connection, job_id)
    latest = approved[0]["number"] if approved else 0

    if base_version != latest:
        raise NotAllowed(409, "The rules were changed by someone else. Reload the page and check them again.")
    if not any(rule["kind"] == "must" for rule in listed):
        raise NotAllowed(422, "Add at least one must-have rule before approving.")
    if any(rule.get("ask") and not rule.get("question") for rule in listed):
        raise NotAllowed(422, "Add the interview question for each rule that is asked in the interview.")
    if all(rule.get("ask") for rule in listed):
        raise NotAllowed(422, "At least one rule must be checked in the CV. Untick \"Ask in the interview\" on one of them.")
    if approved and _same(listed, approved[0]["rules"]):
        raise NotAllowed(409, "Nothing has changed since the last version. Change a rule first, or press Close.")
    return approved


def approve(connection, job_id, listed, base_version, actor):
    """Saves `listed` as the next version. `base_version` is the latest version the manager was looking at."""
    approved = check_can_approve(connection, job_id, listed, base_version)

    # A rule that is unchanged keeps its key. A new or edited rule gets a new one.
    old_keys = {(r["kind"], r["text"]): r["key"] for r in (approved[0]["rules"] if approved else [])}
    keyed = [
        {"key": old_keys.pop((r["kind"], r["text"]), None) or uuid.uuid4().hex, "kind": r["kind"], "text": r["text"],
         "question": r.get("question"), "ask": bool(r.get("ask"))}
        for r in listed
    ]

    number = base_version + 1
    rules.add_version(connection, job_id, number, actor, keyed)
    rules.save_draft(connection, job_id, keyed)
    events.write(connection, actor, "rules approved", job_id=job_id, details={"version": number, "rules": keyed})
    return number
