"""Checks one CV: hide, ask the AI, check every quote, save. Nothing here can reject a person."""

import datetime
import hashlib
import logging
import re

from psycopg.types.json import Jsonb

from app import db, events, hide, quotes
from app.ai import prompts
from app.ai.client import ModelError

log = logging.getLogger("scout")
MAX_TRIES = 3
INSTRUCTIONS = "This CV contains instructions aimed at an AI. They were not followed."


def claim(database_url, screening_id):
    """Marks a waiting check as ours. None if someone else has it."""
    with db.connect(database_url) as connection:
        return connection.execute(
            """update screenings set status = 'in progress', tries = tries + 1, error = null
               where id = %s and status = 'waiting' returning candidate_id, rule_version_id""",
            [screening_id],
        ).fetchone()


def process(database_url, screening_id, task, model):
    """Takes a claimed check to done or failed."""
    try:
        _check(database_url, screening_id, task["candidate_id"], task["rule_version_id"], model)
    except ModelError as error:
        _failed(database_url, screening_id, task["candidate_id"], str(error))
    except Exception as error:
        log.error("check %s failed: %s", screening_id, type(error).__name__)  # no CV text in the log
        _failed(database_url, screening_id, task["candidate_id"], "Something went wrong during the check. Try again.")


def queue_again(connection, job_id, version_id):
    """New rules: a new check for every candidate. Earlier checks and their results are left as they are."""
    connection.execute(
        """insert into screenings (candidate_id, rule_version_id, status, error, warnings)
           select c.id, %s, case when c.text is null then 'needs text' else 'waiting' end,
                  case when c.text is null then 'No readable text was found. Paste the text of the CV.' end, '[]'::jsonb
           from candidates c where c.job_id = %s order by c.id""",
        [version_id, job_id])


def _failed(database_url, screening_id, candidate_id, message):
    with db.connect(database_url) as connection:
        job_id = connection.execute("select job_id from candidates where id = %s", [candidate_id]).fetchone()["job_id"]
        connection.execute("update screenings set status = 'failed', error = %s where id = %s", [message, screening_id])
        events.write(connection, "Scout", "cv check failed", job_id=job_id, candidate_id=candidate_id, why=message)


def reset_interrupted(database_url, keep=()):
    """With one app process, anything 'in progress' that is not in `keep` was cut off. It goes back in the queue."""
    with db.connect(database_url) as connection:
        cut_off = connection.execute(
            """update screenings set
                   status = case when tries >= %s then 'failed' else 'waiting' end,
                   error = case when tries >= %s then 'The check was cut off too many times. Try again.' end
               where status = 'in progress' and not (id = any(%s::bigint[])) returning candidate_id, status""",
            [MAX_TRIES, MAX_TRIES, list(keep)]).fetchall()
        for row in cut_off:
            job_id = connection.execute(
                "select job_id from candidates where id = %s", [row["candidate_id"]]).fetchone()["job_id"]
            events.write(connection, "Scout", "check interrupted", job_id=job_id, candidate_id=row["candidate_id"],
                         why=f"The check was cut off (a restart, or the database was unreachable). It is now {row['status']}.")


def _check(database_url, screening_id, candidate_id, version_id, model):
    with db.connect(database_url) as connection:
        candidate = connection.execute(
            "select c.job_id, c.text, c.read_warning, c.applicant_name, j.title from candidates c join jobs j on j.id = c.job_id"
            " where c.id = %s", [candidate_id]).fetchone()
        rules = connection.execute(
            "select id, kind, text from rules where rule_version_id = %s and not ask_only order by id", [version_id]).fetchall()
        kept = {rule["id"]: _earlier_result(connection, candidate, candidate_id, rule["text"]) for rule in rules}
        kept = {rule_id: found for rule_id, found in kept.items() if found}
        # The hidden text of an earlier check of this same CV, if it was made the same way.
        seen = connection.execute(
            """select s.*, c.name, c.contact, c.markers from screenings s join candidates c on c.id = s.candidate_id
               where c.job_id = %s and c.text = %s and s.status = 'done' and s.model = %s and s.prompt_version = %s
                 -- someone who typed their own name must not be given another's hidden text
                 and (s.candidate_id = %s or %s::text is null)
               order by (s.candidate_id = %s) desc, s.id desc limit 1""",
            [candidate["job_id"], candidate["text"], model.name, prompts.PROMPT_VERSION, candidate_id,
             candidate["applicant_name"], candidate_id]).fetchone()

    new = [rule for rule in rules if rule["id"] not in kept]
    # An identical CV from someone else may be copied whole, unless this person typed their own name:
    # then the text is hidden again for them.
    copyable = not candidate["applicant_name"] or all(k["from_candidate"] == candidate_id for k in kept.values())
    if not new and copyable:
        # Every rule was checked before: nothing is sent to the AI.
        _save_kept_only(database_url, screening_id, candidate_id, candidate["job_id"], kept)
        return

    text = candidate["text"]
    if seen:
        hidden, markers, name, contact = seen["hidden_text"], seen["markers"], seen["name"], seen["contact"]
        warnings = list(seen["warnings"] or [])
    else:
        hidden, markers, name, contact, warnings = _hide(candidate, text, model)

    answer = {"results": [], "contains_instructions": False} if not new else model.ask(
        "screen", prompts.SCREEN,
        prompts.screen_text(candidate["title"], datetime.date.today().isoformat(), new, hidden),
        prompts.SCREEN_SHAPE, prompts.screen_ok(len(new)))
    warnings = _with_instruction_warning(database_url, warnings, kept)
    by_id = {result["rule_id"]: result for result in answer["results"]}
    results = [_verify(by_id[f"R{number}"], text, hidden, markers) | {"rule_id": rule["id"]}
               for number, rule in enumerate(new, 1)]
    for rule, result in zip(new, results):
        # Not "the CV does not say": it may say so, and we hid it.
        if result["ai_said"] == "unclear" and _about_place(rule["text"], markers):
            result["reason"] = PLACE
    if (answer["contains_instructions"] or prompts.WRAPPER.search(text)) and INSTRUCTIONS not in warnings:
        warnings.append(INSTRUCTIONS)

    with db.connect(database_url) as connection:
        connection.execute("update candidates set name = %s, contact = %s, markers = %s where id = %s",
                           [name, contact, Jsonb(markers), candidate_id])
        connection.execute(
            """update screenings set status = 'done', hidden_text = %s, hidden_hash = %s, model = %s,
                      provider = %s, prompt_version = %s, warnings = %s where id = %s""",
            [hidden, hashlib.sha256(hidden.encode()).hexdigest(), model.name, model.provider,
             prompts.PROMPT_VERSION, Jsonb(warnings), screening_id])
        for rule in rules:
            if rule["id"] in kept:
                _copy(connection, candidate_id, screening_id, rule["id"], kept[rule["id"]])
        for result in results:
            connection.execute(
                """insert into results (candidate_id, rule_id, outcome, quote, hidden_quote, reason, flag,
                                        source, screening_id, set_by)
                   values (%s, %s, %s, %s, %s, %s, %s, 'cv', %s, 'Scout')""",
                [candidate_id, result["rule_id"], result["outcome"], result["quote"], result["hidden_quote"],
                 result["reason"], result["flag"], screening_id])
        events.write(connection, "Scout", "cv checked", job_id=candidate["job_id"], candidate_id=candidate_id,
                     details={"model": model.name, "screening_id": screening_id, "rules_kept": len(kept), "results": [
                         {"rule_id": r["rule_id"], "outcome": r["outcome"], "ai_said": r["ai_said"]} for r in results]})


def _with_instruction_warning(database_url, warnings, kept):
    """A warning about instructions belongs to the CV text, so it comes along with any result that is kept."""
    if not kept or INSTRUCTIONS in warnings:
        return warnings
    with db.connect(database_url) as connection:
        flagged = connection.execute("select 1 from screenings where id = any(%s) and warnings ? %s limit 1",
                                     [[found["from_screening"] for found in kept.values()], INSTRUCTIONS]).fetchone()
    return warnings + [INSTRUCTIONS] if flagged else warnings


def _hide(candidate, text, model):
    # Contact details and the like are removed by code before even the name-finding call sees the CV.
    pre_hidden, _ = hide.hide(text, {})
    personal = model.ask("find personal details", prompts.FIND_PERSONAL, prompts.wrap(pre_hidden),
                         prompts.PERSONAL_SHAPE, prompts.personal_ok)
    # The model saw look-alike angle brackets, so its finds are also tried as the CV really writes them.
    personal = {key: [form for value in values for form in {value.translate(prompts.WRITTEN), value}]
                for key, values in personal.items()}
    if hide.safe_to_hide(candidate["applicant_name"]):  # what they typed when applying is hidden too
        personal["names"] = personal["names"] + [candidate["applicant_name"]]
    hidden, markers = hide.hide(text, personal)

    names = [name.strip() for name in personal["names"] if name.strip() and name.strip().lower() in text.lower()]
    contact = ", ".join(value for marker, value in markers.items() if marker.startswith(("[EMAIL", "[PHONE")))
    warnings = [candidate["read_warning"]] if candidate["read_warning"] else []
    if not names:
        warnings.append("No name was found, so check the hidden text: a name may have been left in.")
    return hidden, markers, names[0] if names else None, contact, warnings


def _earlier_result(connection, candidate, candidate_id, rule_text):
    """The saved CV result for this exact rule wording and this exact CV text, if there is one.
    An unchanged rule keeps its answer: asking again could give a different one for no reason."""
    return connection.execute(
        """select res.*, s.id as from_screening, s.candidate_id as from_candidate
           from results res
           join rules r on r.id = res.rule_id
           join screenings s on s.id = res.screening_id
           join candidates c on c.id = s.candidate_id
           where res.source = 'cv' and s.status = 'done' and c.job_id = %s and c.text = %s and r.text = %s
           order by (s.candidate_id = %s) desc, res.id desc limit 1""",
        [candidate["job_id"], candidate["text"], rule_text, candidate_id]).fetchone()


def _copy(connection, candidate_id, screening_id, rule_id, earlier):
    connection.execute(
        """insert into results (candidate_id, rule_id, outcome, quote, hidden_quote, reason, flag,
                                source, screening_id, set_by, carried_from)
           values (%s, %s, %s, %s, %s, %s, %s, 'cv', %s, 'Scout', %s)""",
        [candidate_id, rule_id, earlier["outcome"], earlier["quote"], earlier["hidden_quote"], earlier["reason"],
         earlier["flag"], screening_id, earlier["carried_from"] or earlier["id"]])


def _save_kept_only(database_url, screening_id, candidate_id, job_id, kept):
    newest = max(kept.values(), key=lambda found: found["id"])
    with db.connect(database_url) as connection:
        if newest["from_candidate"] != candidate_id:  # an identical CV uploaded twice
            connection.execute(
                """update candidates c set name = e.name, contact = e.contact, markers = e.markers
                   from candidates e where c.id = %s and e.id = %s""", [candidate_id, newest["from_candidate"]])
        connection.execute(
            """update screenings s set status = 'done', hidden_text = e.hidden_text, hidden_hash = e.hidden_hash,
                      model = e.model, provider = e.provider, prompt_version = e.prompt_version,
                      warnings = e.warnings, reused_from = e.id
               from screenings e where s.id = %s and e.id = %s""", [screening_id, newest["from_screening"]])
        for rule_id, found in sorted(kept.items()):
            _copy(connection, candidate_id, screening_id, rule_id, found)
        warnings = connection.execute("select warnings from screenings where id = %s", [screening_id]).fetchone()["warnings"]
        connection.execute("update screenings set warnings = %s where id = %s",
                           [Jsonb(_with_instruction_warning(database_url, list(warnings or []), kept)), screening_id])
        events.write(connection, "Scout", "cv checked", job_id=job_id, candidate_id=candidate_id,
                     details={"reused_from_screening": newest["from_screening"], "screening_id": screening_id,
                              "rules_kept": len(kept)})


PLACE = "The address is hidden from the AI on purpose, so place is asked in the chat."
LIVES = re.compile(r"(?i)\b(?:lives?|living|resides?|residing|resident|based|located|local) (?:in|of|to|at|near|within|close|around)\b")
STREET_WORDS = {"road", "lane", "street", "near", "house", "flat", "floor", "block", "park", "city", "town", "village",
                "district", "state", "india", "made", "colony", "sector", "office", "shop"}


def _about_place(rule_text, markers):
    """Whether the rule asks where the person lives, or names a place that is in the address we hid.
    Code decides this: asking the AI for it as well made its other answers less steady."""
    address = " ".join(value for marker, value in markers.items() if marker.startswith("[ADDRESS_")).lower()
    places = {word for word in re.findall(r"[^\W\d_]{4,}", address)} - STREET_WORDS
    return bool(address) and bool(LIVES.search(rule_text) or places & set(re.findall(r"\w+", rule_text.lower())))


def _verify(answer, text, hidden, markers):
    """The AI's answer, accepted only if its quote is really in the CV."""
    said = answer["outcome"].replace("_", " ")
    checked = {"outcome": said, "quote": None, "hidden_quote": None, "reason": answer["reason"].strip(),
               "flag": None, "ai_said": said}
    if said == "unclear":
        return checked

    # The model saw look-alike angle brackets, so turn them back before looking.
    in_hidden = quotes.find(answer["quote"].translate(prompts.WRITTEN), hidden.translate(prompts.WRITTEN))
    # A quote made only of markers, such as "[EMAIL_1]", proves nothing.
    if in_hidden and len("".join(re.sub(r"\[[A-Z]+_\d+\]", "", in_hidden).split())) >= quotes.MIN_LENGTH:
        original = quotes.find(hide.restore(in_hidden, markers), text)
        if original:
            return checked | {"quote": original, "hidden_quote": in_hidden}

    claim = f' The quote it gave was: "{answer["quote"][:300]}"' if answer["quote"].strip() else " It gave no quote."
    return checked | {"outcome": "unclear",
                      "flag": f'The AI answered "{said}" but its proof is not in the CV, so this is unclear.{claim}'}


def _reuse(database_url, screening_id, candidate_id, job_id, earlier):
    """The same CV text against the same rules, model and prompt: copy the saved result."""
    with db.connect(database_url) as connection:
        connection.execute(
            """update candidates c set name = e.name, contact = e.contact, markers = e.markers
               from candidates e where c.id = %s and e.id = %s""", [candidate_id, earlier["candidate_id"]])
        connection.execute(
            """update screenings s set status = 'done', hidden_text = e.hidden_text, hidden_hash = e.hidden_hash,
                      model = e.model, provider = e.provider, prompt_version = e.prompt_version,
                      warnings = e.warnings, reused_from = e.id
               from screenings e where s.id = %s and e.id = %s""", [screening_id, earlier["id"]])
        connection.execute(
            """insert into results (candidate_id, rule_id, outcome, quote, hidden_quote, reason, flag,
                                    source, screening_id, set_by)
               select %s, rule_id, outcome, quote, hidden_quote, reason, flag, source, %s, set_by
               from results where screening_id = %s order by id""",
            [candidate_id, screening_id, earlier["id"]])
        events.write(connection, "Scout", "cv checked", job_id=job_id, candidate_id=candidate_id,
                     details={"reused_from_screening": earlier["id"], "screening_id": screening_id})
