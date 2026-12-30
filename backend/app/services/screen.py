"""Checks one CV: hide, ask the AI, check every quote, save. Nothing here can reject a person."""

import datetime
import hashlib
import logging
import re

from app.models import candidates, db, events, results as saved, rules as saved_rules, screenings
from app.services import hide, quotes
from app.services.ai import prompts
from app.services.ai.client import ModelError

log = logging.getLogger("scout")
MAX_TRIES = 3
INSTRUCTIONS = "This CV contains instructions aimed at an AI. They were not followed."


def process(database_url, screening_id, task, model):
    """Takes a claimed check to done or failed."""
    try:
        _check(database_url, screening_id, task["candidate_id"], task["rule_version_id"], model)
    except ModelError as error:
        _failed(database_url, screening_id, task["candidate_id"], str(error))
    except Exception as error:
        log.error("check %s failed: %s", screening_id, type(error).__name__)  # no CV text in the log
        _failed(database_url, screening_id, task["candidate_id"], "Something went wrong during the check. Try again.")


def _failed(database_url, screening_id, candidate_id, message):
    with db.connect(database_url) as connection:
        screenings.fail(connection, screening_id, message)
        events.write(connection, "Scout", "cv check failed", job_id=candidates.job_of(connection, candidate_id),
                     candidate_id=candidate_id, why=message)


def reset_interrupted(database_url, keep=()):
    """With one app process, anything 'in progress' that is not in `keep` was cut off. It goes back in the queue."""
    with db.connect(database_url) as connection:
        for row in screenings.give_back(connection, keep, MAX_TRIES):
            events.write(connection, "Scout", "check interrupted", job_id=candidates.job_of(connection, row["candidate_id"]),
                         candidate_id=row["candidate_id"],
                         why=f"The check was cut off (a restart, or the database was unreachable). It is now {row['status']}.")


def _check(database_url, screening_id, candidate_id, version_id, model):
    with db.connect(database_url) as connection:
        candidate = candidates.to_check(connection, candidate_id)
        rules = [rule for rule in saved_rules.of_version(connection, version_id) if not rule["ask_only"]]
        kept = {rule["id"]: saved.earlier(connection, candidate, candidate_id, rule["text"]) for rule in rules}
        kept = {rule_id: found for rule_id, found in kept.items() if found}
        seen = screenings.same_cv(connection, candidate, candidate_id, model.name, prompts.PROMPT_VERSION)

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
        candidates.set_personal(connection, candidate_id, name, contact, markers)
        screenings.finish(connection, screening_id, hidden, hashlib.sha256(hidden.encode()).hexdigest(), model,
                          prompts.PROMPT_VERSION, warnings)
        _save_kept(connection, candidate_id, screening_id, kept)
        for result in results:
            saved.add_from_cv(connection, candidate_id, screening_id, result["rule_id"], result)
        events.write(connection, "Scout", "cv checked", job_id=candidate["job_id"], candidate_id=candidate_id,
                     details={"model": model.name, "screening_id": screening_id, "rules_kept": len(kept), "results": [
                         {"rule_id": r["rule_id"], "outcome": r["outcome"], "ai_said": r["ai_said"]} for r in results]})


def _with_instruction_warning(database_url, warnings, kept):
    """A warning about instructions belongs to the CV text, so it comes along with any result that is kept."""
    if not kept or INSTRUCTIONS in warnings:
        return warnings
    with db.connect(database_url) as connection:
        flagged = screenings.any_warned(connection, [found["from_screening"] for found in kept.values()], INSTRUCTIONS)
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


def _save_kept(connection, candidate_id, screening_id, kept):
    for rule_id, found in sorted(kept.items()):
        saved.add_from_cv(connection, candidate_id, screening_id, rule_id, found, carried_from=found["carried_from"] or found["id"])


def _save_kept_only(database_url, screening_id, candidate_id, job_id, kept):
    newest = max(kept.values(), key=lambda found: found["id"])
    with db.connect(database_url) as connection:
        if newest["from_candidate"] != candidate_id:  # an identical CV uploaded twice
            candidates.copy_personal(connection, candidate_id, newest["from_candidate"])
        warnings = screenings.finish_like(connection, screening_id, newest["from_screening"])
        screenings.set_warnings(connection, screening_id, _with_instruction_warning(database_url, warnings, kept))
        _save_kept(connection, candidate_id, screening_id, kept)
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
    checked = {"outcome": said, "quote": None, "hidden_quote": None, "reason": hide.neutral(answer["reason"].strip()),
               "flag": None, "ai_said": said}
    if said == "unclear":
        return checked

    # The model saw look-alike angle brackets, so turn them back before looking.
    in_hidden = quotes.find_in_cv(answer["quote"].translate(prompts.WRITTEN), hidden.translate(prompts.WRITTEN))
    # A quote made only of markers, such as "[EMAIL_1]", proves nothing.
    besides_markers = in_hidden and "".join(hide.MARKER.sub("", in_hidden).split())
    if in_hidden and (besides_markers == "".join(in_hidden.split()) or len(besides_markers) >= quotes.MIN_LENGTH):
        original = quotes.find_in_cv(hide.restore(in_hidden, markers), text)
        if original:
            return checked | {"quote": original, "hidden_quote": in_hidden}

    claim = f' The quote it gave was: "{answer["quote"][:300]}"' if answer["quote"].strip() else " It gave no quote."
    return checked | {"outcome": "unclear",
                      "flag": f'The AI answered "{said}" but its proof is not in the CV, so this is unclear.{claim}'}
