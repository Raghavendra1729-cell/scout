"""Ask why: the saved record of one candidate, numbered, and an answer that must point into it.

The AI only words the answer. Code gathers the entries, and an answer that cites none of them is not used."""

import datetime

from app import chat, hide
from app.ai import prompts

NOT_RECORDED = "That is not recorded."
BETWEEN = "\n\u00a7\u00a7\u00a7\n"  # keeps one free text apart from the next while hiding
LINE = 700  # characters of one entry given to the AI
WARNING = "This record holds instructions aimed at an AI. Read the entries yourself."
SOURCES = {"cv": "CV check", "chat": "chat", "manager": "manager"}
QUOTED = {"cv": "CV", "chat": "chat", "manager": "record"}


class Free(str):
    """Words a person or the AI wrote freely. Only these may hold personal details."""


def line(pieces):
    """One entry on one line, as it is saved."""
    return " ".join(" ".join(piece.split()) for piece in pieces if piece.strip())


def entries(connection, candidate_id, job_id):
    """Everything saved about the candidate, oldest first. Each entry is a list of pieces."""
    found = []

    def add(at, *pieces):
        # Every entry says when, so "when was it decided?" can be answered.
        when = at.astimezone(datetime.timezone.utc).strftime("%d %b %Y, %H:%M UTC:")
        found.append((at, len(found), [when, *pieces]))

    for event in connection.execute(
            """select actor, action, why, details, created_at from events
               where action <> 'asked why' and (candidate_id = %s or
                     (job_id = %s and candidate_id is null and action in ('job added', 'rules approved', 'rule refused')))
               order by id""", [candidate_id, job_id]):
        details = event["details"] or {}
        what = event["action"]
        if what == "rules approved":
            what = f"approved rules version {details.get('version')}"
        elif what == "decided":
            what = f"decided {details.get('choice')} on rules version {details.get('rules_version')}"
        elif what == "rule refused":
            what = "had wording refused as unfair: " + "; ".join(item["text"] for item in details.get("refused", []))
        elif what == "conflict settled":
            what = f"settled a conflict: \"{details.get('rule')}\" is {details.get('outcome')}"
        reason = [".  Reason:", Free(event["why"])] if event["why"] else []
        add(event["created_at"], f"{event['actor']} {what}", *reason)

    for result in connection.execute(
            """select res.*, r.text as rule, r.kind, v.number as version from results res
               join rules r on r.id = res.rule_id join rule_versions v on v.id = r.rule_version_id
               where res.candidate_id = %s order by res.id""", [candidate_id]):
        proof = [f"Line quoted from the {QUOTED[result['source']]}:", Free(f'"{result["quote"]}"')] if result["quote"] else []
        add(result["created_at"],
            f"Result from the {SOURCES[result['source']]}, rules version {result['version']}: "
            f"\"{result['rule']}\" ({'must have' if result['kind'] == 'must' else 'good to have'}) is "
            f"{result['outcome']}.", Free(result["reason"] or ""), *proof)

    for message in connection.execute(
            """select m.sender, m.text, m.follow_up_reason, m.created_at from messages m
               join interviews i on i.id = m.interview_id where i.candidate_id = %s order by m.id""", [candidate_id]):
        why = ["(follow-up because:", Free(f"{message['follow_up_reason']})")] if message["follow_up_reason"] else []
        add(message["created_at"], f"Chat, {'Scout' if message['sender'] == 'scout' else 'the candidate'} wrote:",
            Free(message["text"]), *why)

    return [pieces for _, _, pieces in sorted(found, key=lambda entry: entry[:2])]


def warning(connection, candidate_id):
    """A warning if the CV or a chat was flagged for instructions aimed at an AI."""
    flagged = connection.execute(
        """select 1 from screenings where candidate_id = %s and warnings::text like '%%instructions aimed%%'
           union all
           select 1 from interviews where candidate_id = %s and warning is not null limit 1""",
        [candidate_id, candidate_id]).fetchone()
    return WARNING if flagged else None


def answer(model, person, question, record):
    """`person` has the candidate's name and markers, so both are hidden from the AI."""
    # All the free text is hidden in one go, so each marker means one thing. Hidden before shortening,
    # so that a cut can never leave half a name behind.
    free = [" ".join(piece.split()) for pieces in record for piece in pieces if isinstance(piece, Free)]
    hidden_free, markers = chat.mask(person, BETWEEN.join(free))
    hidden_free = hidden_free.split(BETWEEN)
    if len(hidden_free) != max(len(free), 1):  # hiding disturbed the separators: send nothing rather than guess
        return {"recorded": False, "answer": NOT_RECORDED, "entries": []}
    hidden_free = iter(hidden_free)
    shown = [line(next(hidden_free) if isinstance(piece, Free) else piece for piece in pieces)[:LINE] for pieces in record]
    hidden = "\n".join(f"{number}. {text}" for number, text in enumerate(shown, 1))
    hidden_question, _ = chat.mask(person, question)
    found = model.ask("ask why", prompts.ASK, prompts.ask_text(hidden_question, hidden.translate(prompts.SHOWN)),
                      prompts.ASK_SHAPE, prompts.ask_ok)
    used = sorted(set(found["used"]))
    if not (found["recorded"] and used and found["answer"].strip() and all(1 <= n <= len(record) for n in used)):
        return {"recorded": False, "answer": NOT_RECORDED, "entries": []}
    words = hide.restore(found["answer"].strip().translate(prompts.WRITTEN), markers)
    # The entries are shown as they are saved, so the answer can be checked against them.
    return {"recorded": True, "answer": words, "entries": [{"number": n, "text": line(record[n - 1])} for n in used]}
