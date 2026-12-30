"""Ask why: the saved record of one candidate, numbered, and an answer that must point into it.

The AI only words the answer. Code gathers the entries, and an answer that cites none of them is not used."""

import datetime
import re

from app import hide, mask, results as grouping
from app.ai import prompts

NUMBERS = re.compile(r"\s*\(\d+(?:,\s*\d+)*\)")
NOT_RECORDED = "That is not recorded."
BETWEEN = "\n\u00a7\u00a7\u00a7\n"  # keeps one free text apart from the next while hiding
LINE = 700  # characters of one entry given to the AI
WARNING = "This record holds instructions aimed at an AI. Read the entries yourself."
SOURCES = {"cv": "CV check", "chat": "chat", "manager": "manager"}
QUOTED = {"cv": "CV", "chat": "chat", "manager": "record"}
# How far the chat came, by the last of these events. Without one, nobody was invited.
CHAT = {
    None: "No chat happened: the candidate was not invited to one.",
    "invited to chat": "No chat happened. The candidate was invited to chat and had not started, so nothing was asked.",
    "chat started": "The candidate started the chat and had not finished it.",
    "chat finished": "The chat was finished, and its answers were not assessed yet.",
    "chat assessed": "The chat was finished and its answers were assessed.",
    "asked for a person": "The candidate asked for a person instead, so the chat was closed.",
}

SUGGESTED = {"offer": "go ahead to an offer", "check": "check first", "no": "do not go ahead"}


class Free(str):
    """Words a person or the AI wrote freely. Only these may hold personal details."""


def line(pieces):
    """One entry on one line, as it is saved."""
    return " ".join(" ".join(piece.split()) for piece in pieces if piece.strip())


def entries(connection, candidate_id, job_id):
    """Everything saved about the candidate, oldest first. Each entry is a list of pieces."""
    now = connection.execute("select clock_timestamp() as now").fetchone()["now"]
    found = [*_events(connection, candidate_id, job_id), *_results(connection, candidate_id), *_messages(connection, candidate_id)]
    found.sort(key=lambda entry: entry[0])  # entries of the same moment keep their order
    found += [(now, pieces) for pieces in _now(connection, candidate_id, now)]
    # Every entry says when, so "when was it decided?" can be answered.
    return [[at.astimezone(datetime.timezone.utc).strftime("%d %b %Y, %H:%M UTC:"), *pieces] for at, pieces in found]


def _events(connection, candidate_id, job_id):
    """(when, pieces) for each thing somebody did, and after a decision what was known at that time."""
    for event in connection.execute(
            """select actor, action, why, details, created_at from events
               where action <> 'asked why' and (candidate_id = %s or
                     (job_id = %s and candidate_id is null and action in ('job added', 'rules approved', 'rule refused')))
               order by id""", [candidate_id, job_id]).fetchall():
        details = event["details"] or {}
        what = {
            "rules approved": f"approved rules version {details.get('version')}",
            "decided": f"decided {details.get('choice')} on rules version {details.get('rules_version')}",
            "rule refused": f"had wording refused as unfair: {details.get('text')}",
            "conflict settled": f"settled a conflict: \"{details.get('rule')}\" is {details.get('outcome')}",
        }.get(event["action"], event["action"])
        reason = [".  Reason:", Free(event["why"])] if event["why"] else []
        yield event["created_at"], [f"{event['actor']} {what}", *reason]
        if event["action"] == "decided":
            for pieces in _at_decision(connection, candidate_id, event, details):
                yield event["created_at"], pieces


def _at_decision(connection, candidate_id, event, details):
    check = _check(connection, candidate_id, details.get("screening_id"))
    check["status"] = details.get("check_status") or check["status"]
    lead = f"When {event['actor']} decided {details.get('choice')}, on rules version {check['version']}:"
    yield from _standing(connection, candidate_id, check, lead, "was", event["created_at"])
    if details.get("points"):  # as saved with the decision, never worked out again
        yield [_score(lead, "was", details["score"], details["points"])]
    if details.get("suggested_why"):
        yield [_suggested(f"{lead} Scout suggested", details["suggested"], details["suggested_why"])]


def _results(connection, candidate_id):
    for result in connection.execute(
            """select res.*, r.text as rule, r.kind, v.number as version, c.markers from results res
               join candidates c on c.id = res.candidate_id
               join rules r on r.id = res.rule_id join rule_versions v on v.id = r.rule_version_id
               where res.candidate_id = %s order by res.id""", [candidate_id]).fetchall():
        proof = []
        if result["quote"]:
            quote = hide.in_words(grouping.shown_quote(result, result["markers"]))
            proof = [f"Line quoted from the {QUOTED[result['source']]}:", Free(f'"{quote}"')]
        yield result["created_at"], [
            f"Result from the {SOURCES[result['source']]}, rules version {result['version']}: {_named(result)} is "
            f"{result['outcome']}.", Free(result["reason"] or ""), *proof]


def _messages(connection, candidate_id):
    for message in connection.execute(
            """select m.sender, m.text, m.follow_up_reason, m.created_at from messages m
               join interviews i on i.id = m.interview_id where i.candidate_id = %s order by m.id""",
            [candidate_id]).fetchall():
        why = ["(follow-up because:", Free(f"{message['follow_up_reason']})")] if message["follow_up_reason"] else []
        who = "Scout" if message["sender"] == "scout" else "the candidate"
        yield message["created_at"], [f"Chat, {who} wrote:", Free(message["text"]), *why]


def _now(connection, candidate_id, now):
    """How it stands today."""
    check = _check(connection, candidate_id)
    lead = f"As it stands now, on rules version {check['version']}:"
    yield from _standing(connection, candidate_id, check, lead, "is", now)
    results, to_ask = grouping.current(connection, candidate_id, check)
    if score := grouping.score(results, to_ask):
        yield [_score(lead, "is", score["now"], grouping.points(results, to_ask))]
    if results and _last_of_chat(connection, candidate_id, now) == "chat assessed":
        suggested = grouping.suggest(connection, candidate_id, results, to_ask)
        yield [_suggested(f"{lead} Scout suggests", suggested["choice"], suggested["why"])]


def _check(connection, candidate_id, screening_id=None):
    """One check of the CV, or the latest, with its rules version."""
    return connection.execute(
        """select s.id, s.status, s.rule_version_id, v.number as version from screenings s
           join rule_versions v on v.id = s.rule_version_id
           where s.candidate_id = %s and s.id = coalesce(%s, s.id) order by s.id desc limit 1""",
        [candidate_id, screening_id]).fetchone()


def _standing(connection, candidate_id, check, lead, was, at):
    """What was not proven at a moment, worked out by code: a rule nobody asked about has no result of its own,
    so without this the record would not show that anything is missing."""
    yield [f"{lead} {CHAT[_last_of_chat(connection, candidate_id, at)]}"]
    if check["status"] != "done":
        yield [f"{lead} the CV {was} not checked, so no rule {'has' if was == 'is' else 'had'} a result."]
        return
    results, to_ask = grouping.current(connection, candidate_id, check, until=at)
    asked = {row["text"] for row in connection.execute(
        """select r.text from messages m join interviews i on i.id = m.interview_id join rules r on r.id = m.rule_id
           where i.candidate_id = %s and m.created_at <= %s""", [candidate_id, at])}
    open_ = [result for result in results if result["outcome"] != "met"]
    for item in open_:
        yield [f"{lead} {_named(item)} {was} not proven: {item['outcome']}.", Free(item["reason"] or "")]
    for item in to_ask:
        why = ("asked in the chat, and the answer is not assessed" if item["rule"] in asked
               else "never asked. It is asked only in the chat, so the CV was not checked for it")
        yield [f"{lead} {_named(item)} {was} not proven: {why}."]
    if not open_ and not to_ask:
        yield [f"{lead} every rule {was} met."]


def _last_of_chat(connection, candidate_id, at):
    last = connection.execute(
        "select action from events where candidate_id = %s and action = any(%s) and created_at <= %s order by id desc limit 1",
        [candidate_id, [action for action in CHAT if action], at]).fetchone()
    return last and last["action"]


def _score(lead, was, score, points):
    now, _, _, total = points
    return (f"{lead} the match score {was} {score} of 100: {now} of {total} points. Each must-have met counts 2 points, "
            "each good-to-have met counts 1, and anything not met, unclear or not asked counts 0. Code counts it, not the AI.")


def _suggested(lead, choice, reason):
    return f"{lead}: {SUGGESTED[choice]}. {reason} It is worked out by fixed steps from the rules. A person decides."


def _named(item):
    return f"\"{item['rule']}\" ({'must have' if item['kind'] == 'must' else 'good to have'})"


def warning(connection, candidate_id):
    """A warning if the CV or a chat was flagged for instructions aimed at an AI."""
    return WARNING if grouping.flagged(connection, candidate_id) else None


def answer(model, person, question, record):
    """`person` has the candidate's name and markers, so both are hidden from the AI."""
    # All the free text is hidden in one go, so each marker means one thing. Hidden before shortening,
    # so that a cut can never leave half a name behind.
    free = [" ".join(piece.split()) for pieces in record for piece in pieces if isinstance(piece, Free)]
    hidden_free, markers = mask.mask(person, BETWEEN.join(free))
    hidden_free = hidden_free.split(BETWEEN)
    if len(hidden_free) != max(len(free), 1):  # hiding disturbed the separators: send nothing rather than guess
        return {"recorded": False, "answer": NOT_RECORDED, "entries": []}
    hidden_free = iter(hidden_free)
    shown = [line(next(hidden_free) if isinstance(piece, Free) else piece for piece in pieces)[:LINE] for pieces in record]
    hidden = "\n".join(f"{number}. {text}" for number, text in enumerate(shown, 1))
    hidden_question, _ = mask.mask(person, question)
    found = model.ask("ask why", prompts.ASK, prompts.ask_text(hidden_question, hidden.translate(prompts.SHOWN)),
                      prompts.ASK_SHAPE, prompts.ask_ok)
    used = sorted(set(found["used"]))
    if not (found["recorded"] and used and found["answer"].strip() and all(1 <= n <= len(record) for n in used)):
        return {"recorded": False, "answer": NOT_RECORDED, "entries": []}
    # "(14, 15)" in the answer points at our entries. They are listed below it, so the numbers only confuse.
    words = NUMBERS.sub(lambda m: "" if {int(n) for n in re.findall(r"\d+", m[0])} <= set(used) else m[0], found["answer"].strip())
    words = hide.restore(words.translate(prompts.WRITTEN), markers)
    # The entries are shown as they are saved, so the answer can be checked against them.
    return {"recorded": True, "answer": words, "entries": [{"number": n, "text": line(record[n - 1])} for n in used]}
