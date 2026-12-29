"""The chat interview. Everyone gets the same main questions; the AI may only add up to two follow-ups
for one item. Every message is saved as it happens, so closing the page loses nothing."""

from app import db, events, fairness, hide, quotes
from app.ai import prompts
from app.ai.client import ModelError

MAX_FOLLOW_UPS = 2
CANDIDATE = "Candidate"
INSTRUCTIONS = "The candidate wrote instructions aimed at an AI. They were not followed."


class Moved(Exception):
    """The chat is not where the caller thought it was."""


def messages(connection, interview_id):
    return connection.execute("select * from messages where interview_id = %s order by id", [interview_id]).fetchall()


def _lock(connection, interview_id):
    return connection.execute(
        """select i.*, c.job_id, c.name, c.markers from interviews i join candidates c on c.id = i.candidate_id
           where i.id = %s for update of i""", [interview_id]).fetchone()


def _questions(connection, interview):
    return connection.execute("select id, text, main_question from rules where id = any(%s) order by id",
                              [interview["rule_ids"]]).fetchall()


def _ask(connection, interview_id, rule_id, text, why=None):
    connection.execute(
        "insert into messages (interview_id, sender, text, rule_id, follow_up_reason) values (%s, 'scout', %s, %s, %s)",
        [interview_id, text, rule_id, why])


def _event(connection, interview, action, actor=CANDIDATE, **more):
    events.write(connection, actor, action, job_id=interview["job_id"], candidate_id=interview["candidate_id"], **more)


def start(database_url, interview_id):
    """The candidate has read what happens and presses Start. Pressing it again does nothing."""
    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        if interview["status"] == "started":
            return
        if interview["status"] != "invited":
            raise Moved("This chat is closed.")
        connection.execute("update interviews set status = 'started', consent_at = now() where id = %s", [interview_id])
        first = _questions(connection, interview)[0]
        _ask(connection, interview_id, first["id"], first["main_question"])
        _event(connection, interview, "chat started")


def ask_for_person(database_url, interview_id):
    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        if interview["status"] not in ("invited", "started"):
            raise Moved("This chat is closed.")
        connection.execute("update interviews set status = 'wants person' where id = %s", [interview_id])
        _event(connection, interview, "asked for a person")


def answer(database_url, interview_id, reply_to, text, model):
    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        said = messages(connection, interview_id)
        # reply_to stops a double click or a second tab saving an answer to the wrong question.
        if interview["status"] != "started" or said[-1]["sender"] != "scout" or said[-1]["id"] != reply_to:
            raise Moved("The chat has moved on. Reload the page.")
        connection.execute("insert into messages (interview_id, sender, text, rule_id) values (%s, 'candidate', %s, %s)",
                           [interview_id, text, said[-1]["rule_id"]])
    advance(database_url, interview_id, model)


def advance(database_url, interview_id, model):
    """After an answer: ask one follow-up, or the next main question, or finish. Safe to call again."""
    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        said = messages(connection, interview_id)
        if interview["status"] != "started" or not said or said[-1]["sender"] != "candidate":
            return
        questions = _questions(connection, interview)
        rule_id = said[-1]["rule_id"]
        item = [m for m in said if m["rule_id"] == rule_id]
        rule = next(q for q in questions if q["id"] == rule_id)
        cv = _cv_result(connection, interview["candidate_id"], rule["text"])

    follow_up, dropped = None, None
    if sum(1 for m in item if m["follow_up_reason"]) < MAX_FOLLOW_UPS:
        follow_up, dropped = _follow_up(model, interview, rule["text"], cv, pairs(item))

    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        if interview["status"] != "started" or messages(connection, interview_id)[-1]["id"] != said[-1]["id"]:
            return  # another request got there first
        if dropped:
            _event(connection, interview, "follow-up not asked", actor="Scout", why=dropped[1],
                   details={"question": dropped[0]})
        later = [q for q in questions if q["id"] > rule_id]
        if follow_up:
            _ask(connection, interview_id, rule_id, *follow_up)
        elif later:
            _ask(connection, interview_id, later[0]["id"], later[0]["main_question"])
        else:
            connection.execute("update interviews set status = 'finished' where id = %s", [interview_id])
            _event(connection, interview, "chat finished")


def _follow_up(model, interview, rule, cv, asked):
    """((question, reason) to ask or None, (question, why) if one was written but dropped, or None).
    A candidate is never held up because the AI did not answer."""
    hidden = [(question, mask(interview, reply)[0]) for question, reply in asked]
    try:
        found = model.ask("follow up", prompts.FOLLOW_UP, prompts.follow_up_text(rule, cv, hidden),
                          prompts.FOLLOW_UP_SHAPE, prompts.follow_up_ok)
    except ModelError:
        return None, None
    question = " ".join(found["question"].translate(prompts.WRITTEN).split())[:500]
    if not found["follow_up"]:
        return None, None
    if hide.MARKER.search(question):
        return None, (question, "It contained a marker in place of a personal detail.")
    # No person reads a follow-up before the candidate does, so it is checked like a rule.
    why = fairness.code_check(question)
    if not why:
        try:
            refused = fairness.refused_by_ai(model, [question])
        except ModelError:
            return None, (question, "The fairness check could not run.")
        why = refused[0]["why"] if refused else None
    if why:
        return None, (question, why)
    return (question, found["reason"].strip()[:500]), None


def mask(person, text):
    """Hides contact details and the candidate's name in an answer before it is sent to the AI."""
    # Everything that was hidden in the CV is hidden here too.
    known = {"NAME": [person["name"]] if person["name"] else [], "ADDRESS": [], "BIRTH": [], "GENDER": []}
    for marker, value in (person["markers"] or {}).items():
        kind = marker[1:].rsplit("_", 1)[0]
        if kind in known:
            known[kind].append(value)
    return hide.hide(text, {"names": known["NAME"], "addresses": known["ADDRESS"],
                            "birth_or_age": known["BIRTH"], "gender": known["GENDER"]})


def pairs(item):
    """[(question, answer)] from the messages about one rule."""
    asked, found = None, []
    for message in item:
        if message["sender"] == "scout":
            asked = message["text"]
        else:
            found.append((asked, message["text"]))
    return found


def _cv_result(connection, candidate_id, rule_text):
    return connection.execute(
        """select res.outcome, res.hidden_quote from results res join rules r on r.id = res.rule_id
           where res.candidate_id = %s and res.source = 'cv' and r.text = %s order by res.id desc limit 1""",
        [candidate_id, rule_text]).fetchone()


def assess(database_url, interview_id, model):
    """Turns a finished chat into results, one per rule asked. Raises ModelError; it can be tried again."""
    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        if interview["status"] != "finished":
            return False
        said = messages(connection, interview_id)
        items = []
        for rule in _questions(connection, interview):
            item = [m for m in said if m["rule_id"] == rule["id"]]
            if pairs(item):
                items.append((rule, _cv_result(connection, interview["candidate_id"], rule["text"]), item))

    shown = [(rule["text"], cv, [(q, mask(interview, a)[0]) for q, a in pairs(item)]) for rule, cv, item in items]
    found = model.ask("judge chat", prompts.JUDGE, prompts.judge_text(shown), prompts.JUDGE_SHAPE,
                      prompts.judge_ok(len(items)))
    by_id = {result["rule_id"]: result for result in found["results"]}
    results = [_verify(by_id[f"R{number}"], interview, item) | {
        "rule_id": rule["id"], "differs": bool(cv) and cv["outcome"] != "unclear" and by_id[f"R{number}"]["differs_from_cv"]}
        for number, (rule, cv, item) in enumerate(items, 1)]

    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        if interview["status"] != "finished":
            return False
        screening = connection.execute("select max(id) as id from screenings where candidate_id = %s",
                                       [interview["candidate_id"]]).fetchone()["id"]
        for result in results:
            connection.execute(
                """insert into results (candidate_id, rule_id, outcome, quote, reason, flag, source,
                                        screening_id, message_id, differs, set_by)
                   values (%s, %s, %s, %s, %s, %s, 'chat', %s, %s, %s, 'Scout')""",
                [interview["candidate_id"], result["rule_id"], result["outcome"], result["quote"], result["reason"],
                 result["flag"], screening, result["message_id"], result["differs"]])
        warning = INSTRUCTIONS if found["contains_instructions"] else None
        connection.execute("update interviews set status = 'assessed', warning = %s where id = %s",
                           [warning, interview_id])
        _event(connection, interview, "chat assessed", actor="Scout", why=warning,
               details={"interview_id": interview_id, "model": model.name})
    return True


def _verify(found, interview, item):
    """The AI's answer, accepted only if its quote is something the candidate really wrote."""
    said = found["outcome"].replace("_", " ")
    checked = {"outcome": said, "quote": None, "message_id": None, "reason": found["reason"].strip(), "flag": None}
    if said == "unclear":
        return checked

    quote = found["quote"].translate(prompts.WRITTEN).strip()
    for message in (m for m in item if m["sender"] == "candidate"):
        hidden, markers = mask(interview, message["text"])
        if quote and quote.strip(" .!") == hidden.strip(" .!"):  # a short answer quoted whole, such as "Yes."
            original = message["text"].strip()
        else:
            inside = quotes.find(quote, hidden)
            original = inside and quotes.find(hide.restore(inside, markers), message["text"])
        if original and not hide.MARKER.fullmatch(quote):
            return checked | {"quote": original, "message_id": message["id"]}

    claim = f' The quote it gave was: "{found["quote"][:300]}"' if found["quote"].strip() else " It gave no quote."
    return checked | {"outcome": "unclear",
                      "flag": f'The AI answered "{said}" but its proof is not in what they said, so this is unclear.{claim}'}
