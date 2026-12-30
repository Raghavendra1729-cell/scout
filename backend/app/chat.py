"""The chat interview. Everyone gets the same main questions; the AI may only add up to two follow-ups
for one item. Every message is saved as it happens, so closing the page loses nothing."""

import datetime

from app import answers, db, follow_ups, mask
from app.ai import prompts
from app.ai.client import ModelError
from app.interviews import event, lock, messages, questions, say

NOTE = "I can only ask the questions here. Your question is saved for the hiring team to answer."
PERSON_NOTE = ("You can have a person instead of me. Press \"Yes, ask for a person\" and I will close this chat, "
               "or press \"Keep chatting\" and answer the question.")
MAX_REPEATS = 2  # how often one question is asked again because the reply was only a question, and a person is offered in words


class Moved(Exception):
    """The chat is not where the caller thought it was."""


def start(database_url, interview_id):
    """The candidate has read what happens and presses Start. Pressing it again does nothing."""
    with db.connect(database_url) as connection:
        interview = lock(connection, interview_id)
        if interview["status"] == "started":
            return
        if interview["status"] != "invited":
            raise Moved("This chat is closed. A person from the hiring team can help you.")
        connection.execute("update interviews set status = 'started', consent_at = now() where id = %s", [interview_id])
        first = questions(connection, interview)[0]
        say(connection, interview_id, first["id"], first["main_question"])
        event(connection, interview, "chat started")


def ask_for_person(database_url, interview_id):
    with db.connect(database_url) as connection:
        interview = lock(connection, interview_id)
        if interview["status"] not in ("invited", "started"):
            raise Moved("This chat is closed. A person from the hiring team can help you.")
        _close_for_person(connection, interview)


def _close_for_person(connection, interview):
    connection.execute("update interviews set status = 'wants person' where id = %s", [interview["id"]])
    event(connection, interview, "asked for a person")


def answer(database_url, interview_id, reply_to, text, model):
    with db.connect(database_url) as connection:
        interview = lock(connection, interview_id)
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
        interview = lock(connection, interview_id)
        said = messages(connection, interview_id)
        if interview["status"] != "started" or not said or said[-1]["sender"] != "candidate":
            return
        listed = questions(connection, interview)
        rule = next(question for question in listed if question["id"] == said[-1]["rule_id"])
        cv = answers.cv_result(connection, interview["candidate_id"], rule["text"])

    # The AI calls take seconds, so the chat is not locked meanwhile.
    item = [message for message in said if message["rule_id"] == rule["id"]]
    asked = answers.pairs(item)
    earlier = answers.pairs([message for message in said if message["rule_id"] != rule["id"]])
    found = _read_reply(model, interview, rule["text"], answers.hidden_cv(interview, cv), asked, earlier)
    reply = _Reply(found, said[-1]["text"])
    chosen = follow_ups.Choice()
    if found and not reply.only_a_question and not reply.wants_person and follow_ups.wanted(found, item, said):
        used = sum(1 for message in item if message["follow_up_reason"])
        chosen = follow_ups.choose(model, found, rule, asked, used, reply.also_asked)

    with db.connect(database_url) as connection:
        interview = lock(connection, interview_id)
        if interview["status"] != "started" or messages(connection, interview_id)[-1]["id"] != said[-1]["id"]:
            return  # another request got there first
        if reply.asked_something:
            event(connection, interview, "candidate asked a question", why=reply.text[:500])
        if reply.wants_person:
            _offer_person(connection, interview, rule, reply, said)
            return
        if reply.asked_something:
            repeat = reply.only_a_question and sum(m["text"] == NOTE for m in item) < MAX_REPEATS
            if repeat or reply.also_asked:
                say(connection, interview_id, rule["id"], NOTE)
            if repeat:
                say(connection, interview_id, rule["id"], rule["main_question"])
                return
        if chosen.action:
            event(connection, interview, chosen.action, actor="Scout", why=chosen.why, details={"question": chosen.not_used})
        _next(connection, interview, listed, rule, chosen)


class _Reply:
    """What the latest answer was. Without the AI's reading, only a question mark tells: a candidate is never held up."""

    def __init__(self, found, text):
        self.text = text
        answered = found["candidate_answered"] if found else False
        self.asked_something = found["candidate_asked"] if found else text.rstrip().endswith("?")
        self.only_a_question = self.asked_something and not answered
        self.also_asked = self.asked_something and answered
        self.wants_person = bool(found and found["wants_person"])


def _offer_person(connection, interview, rule, reply, said):
    """They stay on this question until they choose, so the chat never ends and is judged against their wish."""
    event(connection, interview, "asked about a person", why=reply.text[:500])
    if sum(message["text"] == PERSON_NOTE for message in said) >= MAX_REPEATS:  # they said it often enough
        _close_for_person(connection, interview)
        return
    say(connection, interview["id"], rule["id"], PERSON_NOTE)
    say(connection, interview["id"], rule["id"], rule["main_question"])


def _next(connection, interview, listed, rule, chosen):
    """The follow-up, or the next main question, or the end."""
    later = [question for question in listed if question["id"] > rule["id"]]
    if chosen.question:
        say(connection, interview["id"], rule["id"], chosen.question, chosen.reason)
    elif later:
        say(connection, interview["id"], later[0]["id"], later[0]["main_question"])
    else:
        connection.execute("update interviews set status = 'finished' where id = %s", [interview["id"]])
        event(connection, interview, "chat finished")


def _read_reply(model, interview, rule, cv, asked, earlier):
    """What the AI makes of the latest answer, or None if it did not answer."""
    def hidden(pairs):
        return [(question, mask.mask(interview, reply)[0]) for question, reply in pairs]

    text = prompts.follow_up_text(datetime.date.today().isoformat(), rule, cv, hidden(asked), hidden(earlier))
    try:
        return model.ask("follow up", prompts.FOLLOW_UP, text, prompts.FOLLOW_UP_SHAPE, prompts.follow_up_ok)
    except ModelError:
        return None
