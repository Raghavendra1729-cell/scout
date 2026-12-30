"""A job's rules: the draft being edited, and the approved versions that never change."""

import uuid

from psycopg.types.json import Jsonb

from app import events


class NotAllowed(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _same(first, second):
    """Two lists of rules that say the same things in the same order."""
    def said(rules):
        return [(r["kind"], r["text"], r.get("question"), bool(r.get("ask"))) for r in rules]

    return said(first) == said(second)


def versions(connection, job_id):
    """Newest first."""
    found = connection.execute(
        "select id, number, approved_by, approved_at from rule_versions where job_id = %s order by number desc",
        [job_id],
    ).fetchall()
    for version in found:
        version["rules"] = connection.execute(
            "select key, kind, text, main_question as question, ask_only as ask from rules"
            " where rule_version_id = %s order by id", [version.pop("id")]
        ).fetchall()
    return found


def draft(connection, job_id):
    row = connection.execute("select rules from drafts where job_id = %s and kind = 'rules'", [job_id]).fetchone()
    return row["rules"] if row else []


def _store_draft(connection, job_id, rules):
    connection.execute(
        """insert into drafts (job_id, kind, rules) values (%s, 'rules', %s)
           on conflict (job_id) where kind = 'rules' do update set rules = excluded.rules""",
        [job_id, Jsonb(rules)],
    )


def save_draft(connection, job_id, rules, actor):
    _store_draft(connection, job_id, rules)
    events.write(connection, actor, "rules draft saved", job_id=job_id, details={"rules": rules})


def has_unapproved_changes(draft_rules, approved):
    if not approved:
        return bool(draft_rules)
    return not _same(draft_rules, approved[0]["rules"])


def check_can_approve(connection, job_id, rules, base_version):
    """The plain checks. Returns the approved versions so far."""
    approved = versions(connection, job_id)
    latest = approved[0]["number"] if approved else 0

    if base_version != latest:
        raise NotAllowed(409, "The rules were changed by someone else. Reload the page and check them again.")
    if not any(rule["kind"] == "must" for rule in rules):
        raise NotAllowed(422, "Add at least one must-have rule before approving.")
    if any(rule.get("ask") and not rule.get("question") for rule in rules):
        raise NotAllowed(422, "Add the interview question for each rule that is asked in the interview.")
    if all(rule.get("ask") for rule in rules):
        raise NotAllowed(422, "At least one rule must be checked in the CV. Untick \"Ask in the interview\" on one of them.")
    if approved and _same(rules, approved[0]["rules"]):
        raise NotAllowed(409, "Nothing has changed since the last version. Change a rule first, or press Close.")
    return approved


def approve(connection, job_id, rules, base_version, actor):
    """Saves `rules` as the next version. `base_version` is the latest version the manager was looking at."""
    approved = check_can_approve(connection, job_id, rules, base_version)
    latest = base_version

    # A rule that is unchanged keeps its key. A new or edited rule gets a new one.
    old_keys = {(r["kind"], r["text"]): r["key"] for r in (approved[0]["rules"] if approved else [])}
    keyed = [
        {"key": old_keys.pop((r["kind"], r["text"]), None) or uuid.uuid4().hex, "kind": r["kind"], "text": r["text"],
         "question": r.get("question"), "ask": bool(r.get("ask"))}
        for r in rules
    ]

    number = latest + 1
    version_id = connection.execute(
        "insert into rule_versions (job_id, number, approved_by) values (%s, %s, %s) returning id",
        [job_id, number, actor],
    ).fetchone()["id"]
    for rule in keyed:
        connection.execute(
            "insert into rules (rule_version_id, key, kind, text, main_question, ask_only) values (%s, %s, %s, %s, %s, %s)",
            [version_id, rule["key"], rule["kind"], rule["text"], rule["question"], rule["ask"]],
        )

    _store_draft(connection, job_id, keyed)
    events.write(connection, actor, "rules approved", job_id=job_id, details={"version": number, "rules": keyed})
    return number
