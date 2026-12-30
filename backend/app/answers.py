"""After the chat: the answers become results. The AI judges, and code checks that its proof is what they really wrote."""

import datetime

from app import db, hide, interviews, mask, quotes
from app.ai import prompts

INSTRUCTIONS = "The candidate wrote instructions aimed at an AI. They were not followed."


def assess(database_url, interview_id, model):
    """Turns a finished chat into results, one per rule asked. Raises ModelError; it can be tried again."""
    with db.connect(database_url) as connection:
        interview = interviews.lock(connection, interview_id)
        if interview["status"] != "finished":
            return False
        items, cv_text = _to_judge(connection, interview)

    found, results = _judge(model, interview, items, cv_text)

    with db.connect(database_url) as connection:
        interview = interviews.lock(connection, interview_id)
        if interview["status"] != "finished":
            return False
        _save(connection, interview, results, INSTRUCTIONS if found["contains_instructions"] else None, model.name)
    return True


def _to_judge(connection, interview):
    """([(rule, CV result, its messages)] for every rule they answered, the CV with personal details hidden)."""
    said, items = interviews.messages(connection, interview["id"]), []
    for rule in interviews.questions(connection, interview):
        item = [message for message in said if message["rule_id"] == rule["id"]]
        if pairs(item):
            items.append((rule, cv_result(connection, interview["candidate_id"], rule["text"]), item))
    cv_text = connection.execute(
        "select hidden_text from screenings where candidate_id = %s and status = 'done' order by id desc limit 1",
        [interview["candidate_id"]]).fetchone()["hidden_text"]
    return items, cv_text


def _judge(model, interview, items, cv_text):
    """(the AI's whole answer, [one checked result per rule])."""
    shown = [(rule["text"], hidden_cv(interview, cv), [(q, mask.mask(interview, a)[0]) for q, a in pairs(item)])
             for rule, cv, item in items]
    today = datetime.date.today().isoformat()
    found = model.ask("judge chat", prompts.JUDGE, prompts.judge_text(today, shown, cv_text),
                      prompts.JUDGE_SHAPE, prompts.judge_ok(len(items)))
    by_id = {result["rule_id"]: result for result in found["results"]}
    whole_chat = [message for _, _, item in items for message in item]
    results = []
    for number, (rule, _, item) in enumerate(items, 1):
        said = by_id[f"R{number}"]
        checked = _against_cv(_verify(said, interview, item, whole_chat), said, cv_text, interview)
        results.append(checked | {"rule_id": rule["id"]})
    return found, results


def _save(connection, interview, results, warning, model_name):
    screening = connection.execute("select max(id) as id from screenings where candidate_id = %s",
                                   [interview["candidate_id"]]).fetchone()["id"]
    for result in results:
        connection.execute(
            """insert into results (candidate_id, rule_id, outcome, quote, reason, flag, source,
                                    screening_id, message_id, differs, set_by)
               values (%s, %s, %s, %s, %s, %s, 'chat', %s, %s, %s, 'Scout')""",
            [interview["candidate_id"], result["rule_id"], result["outcome"], result["quote"], result["reason"],
             result["flag"], screening, result["message_id"], result["differs"]])
    connection.execute("update interviews set status = 'assessed', warning = %s where id = %s", [warning, interview["id"]])
    interviews.event(connection, interview, "chat assessed", actor="Scout", why=warning,
                     details={"interview_id": interview["id"], "model": model_name})


def _against_cv(result, found, cv_text, interview):
    """Whether the answer contradicts the CV. The AI must copy the CV line, and code checks that the line is there."""
    if found["differs_from_cv"]:
        line = found["cv_line"].translate(prompts.WRITTEN).strip()
        line = line and quotes.find(line, cv_text.translate(prompts.WRITTEN))
        result["reason"] += (f' The CV says: "{hide.in_words(hide.readable(line, interview["markers"]))}"' if line
                             else " This may differ from the CV, but Scout could not point to the line. Compare them yourself.")
    return result | {"differs": found["differs_from_cv"]}


def _verify(found, interview, item, whole_chat):
    """The AI's answer, accepted only if its quote is something the candidate really wrote. The message it is in is linked."""
    said = found["outcome"].replace("_", " ")
    checked = {"outcome": said, "quote": None, "message_id": None, "reason": hide.neutral(found["reason"].strip()), "flag": None}
    if said == "unclear":
        return checked

    quote = found["quote"].translate(prompts.WRITTEN).strip()
    for message in (m for m in item + whole_chat if m["sender"] == "candidate"):
        hidden, markers = mask.mask(interview, message["text"])
        # A short answer quoted whole, such as "Yes.", proves only the question it was given to.
        if quote and message in item and quote.strip(" .!") == hidden.strip(" .!"):
            original = message["text"].strip()
        else:
            inside = quotes.find(quote, hidden)
            original = inside and quotes.find(hide.restore(inside, markers), message["text"])
        if original and not hide.MARKER.fullmatch(quote):
            return checked | {"quote": original, "message_id": message["id"]}

    claim = f' The quote it gave was: "{found["quote"][:300]}"' if found["quote"].strip() else " It gave no quote."
    return checked | {"outcome": "unclear",
                      "flag": f'The AI answered "{said}" but its proof is not in what they said, so this is unclear.{claim}'}


def cv_result(connection, candidate_id, rule_text):
    """What the CV check said about a rule, by its wording."""
    return connection.execute(
        """select res.outcome, res.hidden_quote from results res join rules r on r.id = res.rule_id
           where res.candidate_id = %s and res.source = 'cv' and r.text = %s order by res.id desc limit 1""",
        [candidate_id, rule_text]).fetchone()


def hidden_cv(person, result):
    """The CV result given to the AI, with its line hidden again: it may have been kept from another upload."""
    if result and result["hidden_quote"]:
        return result | {"hidden_quote": mask.mask(person, result["hidden_quote"])[0]}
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
