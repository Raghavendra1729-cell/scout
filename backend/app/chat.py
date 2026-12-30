"""The chat interview. Everyone gets the same main questions; the AI may only add up to two follow-ups
for one item. Every message is saved as it happens, so closing the page loses nothing."""

import datetime
import re

from app import db, events, fairness, hide, quotes
from app.ai import prompts
from app.ai.client import ModelError

MAX_FOLLOW_UPS = 2  # for one question
MAX_IN_ONE_CHAT = 8  # so that a chat with many vague answers still ends
LABELS = {"telegram", "insta", "instagram", "skype", "whatsapp", "phone", "mobile", "email", "mail", "gmail",
          "linkedin", "twitter", "signal", "contact", "number", "handle"}
CANDIDATE = "Candidate"
# Used instead of a follow-up that would give the answer away.
SAFE = ("Can you tell me a bit more about that?", "Is there an example you can give me?")
NOTE = "I can only ask the questions here. Your question is saved for the hiring team to answer."
PERSON_NOTE = ("You can have a person instead of me. Press \"Yes, ask for a person\" and I will close this chat, "
               "or press \"Keep chatting\" and answer the question.")
MAX_REPEATS = 2  # how often one question is asked again because the reply was only a question, and a person is offered in words

_NUMBER = re.compile(
    r"\d+|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|fifty|hundred|dozen)\b"
    r"|\b(?:at least|or more|minimum)\b|\b(?:a|an|one)\s+(?:year|month|week)\b")
_DIGITS = {word: str(number) for number, word in enumerate(
    "two three four five six seven eight nine ten eleven twelve".split(), 2)}
_PLAIN_WORDS = set(
    "a an the and or of in on at to for with from as is are was were be been being has have had having can could able "
    "any some not who what which that this these those their them they you your work worked working experience used "
    "use using holds hold done does did do more than least about into over under".split())


def _words(text):
    """Meaningful words, cut to their first five letters so that supervise and supervised match."""
    return {word[:5] for word in re.findall(r"[a-z]+", text.lower()) if len(word) > 2 and word not in _PLAIN_WORDS}


def _numbers(text):
    """Numbers and amounts, with "six" and "6" as the same."""
    return {_DIGITS.get(found, found) for found in _NUMBER.findall(text.lower())}


def gives_away(question, rule, main_question, answers):
    """Why this follow-up would tell the candidate what is wanted, or None.

    It may repeat what the candidate said, or what the approved main question already showed them."""
    seen = " ".join([main_question, *answers]).lower()
    if _numbers(question) - _numbers(seen):
        return "It named a number or an amount the candidate had not said."
    if (_words(question) & _words(rule)) - _words(seen):
        return "It used words from the rule that the candidate had not said."
    return None


INSTRUCTIONS = "The candidate wrote instructions aimed at an AI. They were not followed."


class Moved(Exception):
    """The chat is not where the caller thought it was."""


def messages(connection, interview_id):
    return connection.execute("select * from messages where interview_id = %s order by id", [interview_id]).fetchall()


def _lock(connection, interview_id):
    return connection.execute(
        """select i.*, c.job_id, c.name, c.markers, c.applicant_name, c.applicant_contact from interviews i join candidates c on c.id = i.candidate_id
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
            raise Moved("This chat is closed. A person from the hiring team can help you.")
        connection.execute("update interviews set status = 'started', consent_at = now() where id = %s", [interview_id])
        first = _questions(connection, interview)[0]
        _ask(connection, interview_id, first["id"], first["main_question"])
        _event(connection, interview, "chat started")


def ask_for_person(database_url, interview_id):
    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        if interview["status"] not in ("invited", "started"):
            raise Moved("This chat is closed. A person from the hiring team can help you.")
        connection.execute("update interviews set status = 'wants person' where id = %s", [interview_id])
        _event(connection, interview, "asked for a person")


def answer(database_url, interview_id, reply_to, text, model):
    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        said = messages(connection, interview_id)
        # reply_to stops a double click or a second tab saving an answer to the wrong question.
        if interview["status"] != "started" or said[-1]["sender"] != "scout" or said[-1]["id"] != reply_to:
            raise Moved("The chat had moved on. It is up to date now: read the last question and answer again.")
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

    asked = pairs(item)
    cv = hidden_cv(interview, cv)
    found = _read_reply(model, interview, rule["text"], cv, asked)
    reply = said[-1]["text"]
    if found is None:  # the AI did not answer: a candidate is never held up
        only_a_question, also_asked, person = reply.rstrip().endswith("?"), False, False
    else:
        person = found["wants_person"]
        only_a_question = found["candidate_asked"] and not found["candidate_answered"]
        also_asked = found["candidate_asked"] and found["candidate_answered"]
    # Someone who wants a person stays on this question until they choose, so the chat never ends and is judged against their wish.
    repeat = person or (only_a_question and sum(m["text"] == NOTE for m in item) < MAX_REPEATS)

    follow_up, dropped, replaced = None, None, None
    used = sum(1 for m in item if m["follow_up_reason"])
    in_all = sum(1 for m in said if m["follow_up_reason"])
    if found and found["follow_up"] and not only_a_question and not person and used < MAX_FOLLOW_UPS and in_all < MAX_IN_ONE_CHAT:
        follow_up, dropped, replaced = _follow_up(model, found, rule, asked, used, also_asked)

    with db.connect(database_url) as connection:
        interview = _lock(connection, interview_id)
        if interview["status"] != "started" or messages(connection, interview_id)[-1]["id"] != said[-1]["id"]:
            return  # another request got there first
        if person:
            _event(connection, interview, "asked about a person", why=reply[:500])
            if sum(m["text"] == PERSON_NOTE for m in said) >= MAX_REPEATS:  # they said it often enough
                connection.execute("update interviews set status = 'wants person' where id = %s", [interview_id])
                _event(connection, interview, "asked for a person")
                return
            _ask(connection, interview_id, rule_id, PERSON_NOTE)
        elif repeat or also_asked:
            _ask(connection, interview_id, rule_id, NOTE)
        if only_a_question or also_asked:
            _event(connection, interview, "candidate asked a question", why=reply[:500])
        if repeat:
            _ask(connection, interview_id, rule_id, rule["main_question"])
            return
        for action, note in (("follow-up not asked", dropped), ("follow-up replaced", replaced)):
            if note:
                _event(connection, interview, action, actor="Scout", why=note[1], details={"question": note[0]})
        later = [q for q in questions if q["id"] > rule_id]
        if follow_up:
            _ask(connection, interview_id, rule_id, *follow_up)
        elif later:
            _ask(connection, interview_id, later[0]["id"], later[0]["main_question"])
        else:
            connection.execute("update interviews set status = 'finished' where id = %s", [interview_id])
            _event(connection, interview, "chat finished")


def _read_reply(model, interview, rule, cv, asked):
    """What the AI makes of the latest answer, or None if it did not answer."""
    hidden = [(question, mask(interview, reply)[0]) for question, reply in asked]
    text = prompts.follow_up_text(datetime.date.today().isoformat(), rule, cv, hidden)
    try:
        return model.ask("follow up", prompts.FOLLOW_UP, text, prompts.FOLLOW_UP_SHAPE, prompts.follow_up_ok)
    except ModelError:
        return None


def _follow_up(model, found, rule, asked, used, also_asked):
    """(to ask, dropped, replaced): each is a (question, reason or why) pair or None."""
    question = " ".join(found["question"].translate(prompts.WRITTEN).split())[:500]
    reason = hide.neutral(found["reason"].strip())[:500]
    if hide.MARKER.search(question):
        return None, (question, "It contained a marker in place of a personal detail."), None
    # No person reads a follow-up before the candidate does, so code and the fairness check both do.
    why = fairness.code_check(question)
    if not why:
        leak = gives_away(question, rule["text"], rule["main_question"], [answer for _, answer in asked])
        if leak:
            # After their own question, "tell me more about that" would sound like it was about theirs.
            return (rule["main_question"] if also_asked else SAFE[used % len(SAFE)], reason), None, (question, leak)
        try:
            refused = fairness.refused_by_ai(model, [question])
        except ModelError:
            return None, (question, "The fairness check could not run."), None
        why = refused[0]["why"] if refused else None
    if why:
        return None, (question, why), None
    return (question, reason), None, None


def mask(person, text):
    """Hides what was hidden in the CV, and contact details, before an answer is sent to the AI."""
    # Everything that was hidden in the CV is hidden here too.
    # including what they typed when applying, which the CV may not say
    contact = person.get("applicant_contact") or ""
    # What they typed: the whole of it, and any part that looks like an address, handle or number.
    pieces = _identifiers(contact)
    typed = person.get("applicant_name")
    if not hide.safe_to_hide(typed):
        typed = None
    known = {"NAME": [value for value in (person["name"], typed) if value],
             "ADDRESS": pieces, "BIRTH": [], "GENDER": []}
    for marker, value in (person["markers"] or {}).items():
        kind = marker[1:].rsplit("_", 1)[0]
        if kind in known:
            known[kind].append(value)
    return hide.hide(text, {"names": known["NAME"], "addresses": known["ADDRESS"],
                            "birth_or_age": known["BIRTH"], "gender": known["GENDER"]})


def _identifiers(contact):
    """Parts of a typed contact that are safe to hide. An ordinary word is left alone, or an applicant could
    type "not" and remove it from the evidence."""
    found = []
    if re.search(r"[@_\d]", contact) and hide.safe_to_hide(contact):
        found.append(contact)
    words = contact.split()
    if len(words) == 1 and len(contact) >= 3 and contact.lower() not in hide.KEPT_WORDS | LABELS:
        found.append(contact)  # one word typed as a contact is a handle
    after_label = False
    for part in re.split(r"[\s,;/|:=()\[\]<>]+", contact):
        part = part.strip(".-'\"")
        if len(part) >= 3 and part.lower() not in hide.KEPT_WORDS | LABELS:
            if after_label or re.search(r"[@_\d]|\w\.\w", part):
                found += [part, part.lstrip("@")]
        after_label = part.lower() in LABELS
    return found


def hidden_cv(person, result):
    """The CV result given to the AI, with its line hidden again: it may have been kept from another upload."""
    if result and result["hidden_quote"]:
        return result | {"hidden_quote": mask(person, result["hidden_quote"])[0]}
    return result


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
        cv_text = connection.execute(
            "select hidden_text from screenings where candidate_id = %s and status = 'done' order by id desc limit 1",
            [interview["candidate_id"]]).fetchone()["hidden_text"]

    shown = [(rule["text"], hidden_cv(interview, cv), [(q, mask(interview, a)[0]) for q, a in pairs(item)])
             for rule, cv, item in items]
    found = model.ask("judge chat", prompts.JUDGE, prompts.judge_text(datetime.date.today().isoformat(), shown, cv_text),
                      prompts.JUDGE_SHAPE, prompts.judge_ok(len(items)))
    by_id = {result["rule_id"]: result for result in found["results"]}
    results = [_against_cv(_verify(by_id[f"R{number}"], interview, item), by_id[f"R{number}"], cv_text, interview)
               | {"rule_id": rule["id"]} for number, (rule, _, item) in enumerate(items, 1)]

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


def _against_cv(result, found, cv_text, interview):
    """Whether the answer contradicts the CV. The AI must copy the CV line, and code checks that the line is there."""
    if found["differs_from_cv"]:
        line = found["cv_line"].translate(prompts.WRITTEN).strip()
        line = line and quotes.find(line, cv_text.translate(prompts.WRITTEN))
        result["reason"] += (f' The CV says: "{hide.in_words(hide.readable(line, interview["markers"]))}"' if line
                             else " This may differ from the CV, but Scout could not point to the line. Compare them yourself.")
    return result | {"differs": found["differs_from_cv"]}


def _verify(found, interview, item):
    """The AI's answer, accepted only if its quote is something the candidate really wrote."""
    said = found["outcome"].replace("_", " ")
    checked = {"outcome": said, "quote": None, "message_id": None, "reason": hide.neutral(found["reason"].strip()), "flag": None}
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
