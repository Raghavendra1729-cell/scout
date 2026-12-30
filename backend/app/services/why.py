"""Ask why: the saved record of one candidate, numbered, and an answer that must point into it.

The AI only words the answer. Code gathers the entries, and an answer that cites none of them is not used."""

import datetime
import re

from app.models import db, events, interviews, results as saved, screenings
from app.services import hide, mask, scoring
from app.services.ai import prompts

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

HIDDEN = {"NAME": "name", "BIRTH": "age or date of birth", "GENDER": "gender or marital status", "TITLE": "title such as Mr or Ms",
          "PRONOUN": "he or she", "ADDRESS": "address", "EMAIL": "email", "PHONE": "phone", "LINK": "links"}
SUGGESTED = {"offer": "go ahead to an offer", "check": "check first", "no": "do not go ahead"}


class Free(str):
    """Words a person or the AI wrote freely. Only these may hold personal details."""


def line(pieces):
    """One entry on one line, as it is saved."""
    return " ".join(" ".join(piece.split()) for piece in pieces if piece.strip())


def entries(connection, candidate_id, job_id):
    """Everything saved about the candidate, oldest first. Each entry is a list of pieces."""
    now = db.now(connection)
    found = [*_events(connection, candidate_id, job_id), *_results(connection, candidate_id), *_messages(connection, candidate_id)]
    found.sort(key=lambda entry: entry[0])  # entries of the same moment keep their order
    found += [(now, pieces) for pieces in _now(connection, candidate_id, now)]
    # Every entry says when, so "when was it decided?" can be answered.
    return [[at.astimezone(datetime.timezone.utc).strftime("%d %b %Y, %H:%M UTC:"), *pieces] for at, pieces in found]


def _events(connection, candidate_id, job_id):
    """(when, pieces) for each thing somebody did, and after a decision what was known at that time."""
    for event in events.of_candidate(connection, candidate_id, job_id):
        if event["action"] == "asked why":
            continue
        details = event["details"] or {}
        what = {
            "rules approved": f"approved rules version {details.get('version')}",
            "decided": f"decided {details.get('choice')} on rules version {details.get('rules_version')}",
            "rule refused": f"had wording refused as unfair: {details.get('text')}",
            "conflict settled": f"settled a conflict: \"{details.get('rule')}\" is {details.get('outcome')}",
        }.get(event["action"], event["action"])
        reason = [".  Reason:", Free(event["why"])] if event["why"] else []
        yield event["created_at"], [f"{event['actor']} {what}", *reason]
        if event["action"] == "cv checked" and details.get("screening_id"):
            yield event["created_at"], [_how_checked(screenings.latest(connection, candidate_id, details["screening_id"]), details)]
        if event["action"] == "chat assessed" and details.get("model"):
            yield event["created_at"], [f"The AI model that assessed the chat answers was {details['model']}."]
        if event["action"] == "decided":
            for pieces in _at_decision(connection, candidate_id, event, details):
                yield event["created_at"], pieces


def _how_checked(check, details):
    """Which AI judged the CV, and what it could not see. Only what was really found in this CV is named as hidden."""
    kinds = dict.fromkeys(HIDDEN[kind] for kind in re.findall(r"\[([A-Z]+)_\d+\]", check["hidden_text"] or "") if kind in HIDDEN)
    absent = [HIDDEN[kind] for kind in ("NAME", "BIRTH", "GENDER", "ADDRESS") if HIDDEN[kind] not in kinds]
    not_found = f" Not found in this CV, so there was nothing to hide: {', '.join(absent)}." if absent else ""
    kept = f" {details['rules_kept']} of the results were kept from an earlier check." if details.get("rules_kept") else ""
    return (f"The AI model that judged the CV was {check['model']}, on rules version {check['version']}.{kept} "
            f"Personal details found in this CV and hidden from that AI: {', '.join(kinds) or 'none'}.{not_found} Hiding lowers bias but does not prove there was none.")


def _at_decision(connection, candidate_id, event, details):
    check = screenings.latest(connection, candidate_id, details.get("screening_id"))
    check["status"] = details.get("check_status") or check["status"]
    lead = f"When {event['actor']} decided {details.get('choice')}, on rules version {check['version']}:"
    yield from _standing(connection, candidate_id, check, lead, "was", event["created_at"])
    if details.get("points"):  # as saved with the decision, never worked out again
        yield [_score(lead, "was", details["score"], details["points"])]
    if details.get("suggested_why"):
        yield [_suggested(f"{lead} Scout suggested", details["suggested"], details["suggested_why"])]


def _results(connection, candidate_id):
    for result in saved.of_candidate(connection, candidate_id):
        proof = []
        if result["quote"]:
            quote = hide.in_words(scoring.shown_quote(result, result["markers"]))
            proof = [f"Line quoted from the {QUOTED[result['source']]}:", Free(f'"{quote}"')]
        yield result["created_at"], [
            f"Result from the {SOURCES[result['source']]}, rules version {result['version']}: {_named(result)} is "
            f"{result['outcome']}.", Free(result["reason"] or ""), *proof]


def _messages(connection, candidate_id):
    for message in interviews.all_messages(connection, candidate_id):
        why = ["(follow-up because:", Free(f"{message['follow_up_reason']})")] if message["follow_up_reason"] else []
        who = "Scout" if message["sender"] == "scout" else "the candidate"
        yield message["created_at"], [f"Chat, {who} wrote:", Free(message["text"]), *why]


def _now(connection, candidate_id, now):
    """How it stands today."""
    check = screenings.latest(connection, candidate_id)
    lead = f"As it stands now, on rules version {check['version']}:"
    yield from _standing(connection, candidate_id, check, lead, "is", now)
    results, to_ask = scoring.current(connection, candidate_id, check)
    if score := scoring.score(results, to_ask):
        yield [_score(lead, "is", score["now"], scoring.points(results, to_ask))]
    if results and _last_of_chat(connection, candidate_id, now) == "chat assessed":
        suggested = scoring.suggest(connection, candidate_id, results, to_ask)
        yield [_suggested(f"{lead} Scout suggests", suggested["choice"], suggested["why"])]


def _standing(connection, candidate_id, check, lead, was, at):
    """What was not proven at a moment, worked out by code: a rule nobody asked about has no result of its own,
    so without this the record would not show that anything is missing."""
    yield [f"{lead} {CHAT[_last_of_chat(connection, candidate_id, at)]}"]
    if check["status"] != "done":
        yield [f"{lead} the CV {was} not checked, so no rule {'has' if was == 'is' else 'had'} a result."]
        return
    results, to_ask = scoring.current(connection, candidate_id, check, until=at)
    asked = interviews.rules_asked(connection, candidate_id, until=at)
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
    return events.last_action(connection, candidate_id, [action for action in CHAT if action], until=at)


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
    return WARNING if scoring.flagged(connection, candidate_id) else None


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
