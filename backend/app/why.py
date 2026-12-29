"""Ask why: the saved record of one candidate, numbered, and an answer that must point into it.

The AI only words the answer. Code gathers the entries, and an answer that cites none of them is not used."""

from app import chat, hide
from app.ai import prompts

NOT_RECORDED = "That is not recorded."
LINE = 700  # characters of one entry given to the AI
WARNING = "This record holds instructions aimed at an AI. Read the entries yourself."
SOURCES = {"cv": "CV check", "chat": "chat", "manager": "manager"}


def entries(connection, candidate_id, job_id):
    """Everything saved about the candidate, oldest first, one line each."""
    found = []

    def add(at, text):
        found.append((at, len(found), " ".join(str(text).split())))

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
            what = f"decided {details.get('choice')}"
        elif what == "rule refused":
            what = "had wording refused as unfair: " + "; ".join(item["text"] for item in details.get("refused", []))
        elif what == "conflict settled":
            what = f"settled a conflict: \"{details.get('rule')}\" is {details.get('outcome')}"
        why = f". Reason: {event['why']}" if event["why"] else ""
        add(event["created_at"], f"{event['actor']} {what}{why}")

    for result in connection.execute(
            """select res.*, r.text as rule, r.kind, v.number as version from results res
               join rules r on r.id = res.rule_id join rule_versions v on v.id = r.rule_version_id
               where res.candidate_id = %s order by res.id""", [candidate_id]):
        proof = f' Their words: "{result["quote"]}"' if result["quote"] else ""
        add(result["created_at"],
            f"Result from the {SOURCES[result['source']]}, rules version {result['version']}: "
            f"\"{result['rule']}\" ({'must have' if result['kind'] == 'must' else 'good to have'}) is "
            f"{result['outcome']}. {result['reason']}{proof}")

    for message in connection.execute(
            """select m.sender, m.text, m.follow_up_reason, m.created_at from messages m
               join interviews i on i.id = m.interview_id where i.candidate_id = %s order by m.id""", [candidate_id]):
        why = f" (follow-up because: {message['follow_up_reason']})" if message["follow_up_reason"] else ""
        add(message["created_at"], f"Chat, {'Scout' if message['sender'] == 'scout' else 'the candidate'} wrote: {message['text']}{why}")

    return [text for _, _, text in sorted(found)]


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
    listed = "\n".join(f"{number}. {text}" for number, text in enumerate(record, 1))
    hidden, markers = chat.mask(person, listed)
    # Shortened only after hiding, so that a cut can never leave half a name behind.
    hidden = "\n".join(line[:LINE] for line in hidden.split("\n"))
    hidden_question, _ = chat.mask(person, question)
    found = model.ask("ask why", prompts.ASK, prompts.ask_text(hidden_question, hidden.translate(prompts.SHOWN)),
                      prompts.ASK_SHAPE, prompts.ask_ok)
    used = sorted(set(found["used"]))
    if not (found["recorded"] and used and found["answer"].strip() and all(1 <= n <= len(record) for n in used)):
        return {"recorded": False, "answer": NOT_RECORDED, "entries": []}
    words = hide.restore(found["answer"].strip().translate(prompts.WRITTEN), markers)
    # The entries are shown as they are saved, so the answer can be checked against them.
    return {"recorded": True, "answer": words, "entries": [{"number": n, "text": record[n - 1]} for n in used]}
