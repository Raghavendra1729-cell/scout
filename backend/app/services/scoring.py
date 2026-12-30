"""What each rule currently says about a candidate, and which of the three groups that puts them in.

Code decides this from the saved results; nothing is overwritten. The match score only counts these results: the AI never gives one.
A rule can have a result from the CV, from the chat, and from the manager:
  the manager settling a conflict > one met and the other not met (unclear) > chat filling an unclear CV > CV.
Different details alone, such as another year, change no result and no score. They only make the suggestion "check first".
"""

from app.models import interviews, results as saved, rules as saved_rules, screenings
from app.services import fairness, hide
from app.services.screen import INSTRUCTIONS

ORDER = ["met", "check", "not_met"]
POINTS = {"must": 2, "good": 1}
CONFLICT = "The CV and the chat say different things about this. Both are shown: choose which is right."


def current(connection, candidate_id, screening, until=None):
    """(results, rules still to be asked) for the rules of this check's version. `until`: as it was at that time."""
    if screening["status"] != "done":
        return [], []
    rules = saved_rules.of_version(connection, screening["rule_version_id"])
    from_cv = {row["rule_id"]: row for row in cv_results(connection, screening["id"])}
    # Chat and manager results stay with the rule's wording, so they survive a change to other rules.
    later = {(row["rule"], row["source"]): row for row in saved.after_cv(connection, candidate_id, until)}

    results, to_ask = [], []
    for rule in rules:
        cv = from_cv.get(rule["id"])
        chat, manager = later.get((rule["text"], "chat")), later.get((rule["text"], "manager"))
        if not (cv or chat or manager):
            if rule["ask_only"]:
                to_ask.append({"kind": rule["kind"], "rule": rule["text"], "question": rule["main_question"]})
            continue
        conflict = bool(cv and chat and {cv["outcome"], chat["outcome"]} == {"met", "not met"})
        if manager and (not chat or manager["id"] > chat["id"]):
            shown, conflict = manager, False
        elif conflict:
            shown = chat | {"outcome": "unclear", "reason": CONFLICT, "quote": None, "flag": None}
        elif chat and (not cv or cv["outcome"] == "unclear"):
            shown = chat
        else:
            shown = cv or chat
        results.append({
            "rule_id": rule["id"], "kind": rule["kind"], "rule": rule["text"], "conflict": conflict,
            "differs": bool(cv and chat and chat["differs"]) and not conflict and shown is not manager,
            **{key: shown[key] for key in ("outcome", "reason", "quote", "flag", "source")},
            "kept_from": cv.get("kept_from") if cv and shown is cv else None,
            "cv": _part(cv), "chat": _part(chat),
        })
    return results, to_ask


def cv_results(connection, screening_id):
    """What one check of the CV found. The quote is shown as on the CV page: what was hidden from the AI is not
    given away by a proof line."""
    found = saved.of_check(connection, screening_id)
    for row in found:
        row["quote"] = shown_quote(row, row.pop("markers"))
    return found


def shown_quote(result, markers):
    return hide.readable(result["hidden_quote"], markers) or result["quote"]


def _part(result):
    return result and {key: result[key] for key in ("outcome", "reason", "quote", "flag", "message_id")}


def group(results):
    """`results` are dicts with kind and outcome."""
    must = {r["outcome"] for r in results if r["kind"] == "must"}
    # No must-have looked at at all is not the same as all of them met.
    name = "not_met" if "not met" in must else "check" if "unclear" in must or not must else "met"
    good = [r["outcome"] for r in results if r["kind"] == "good"]
    return {"group": name, "good_met": good.count("met"), "good_total": len(good)}


def group_of(screening, results):
    """The group, or none while the CV is not checked."""
    return group(results) if screening["status"] == "done" else {"group": None, "good_met": 0, "good_total": 0}


def points(results, to_ask):
    """(points now, points from the CV alone, points still open, all points). Only a rule that is met gives points."""
    now = sum(POINTS[r["kind"]] for r in results if r["outcome"] == "met")
    cv = sum(POINTS[r["kind"]] for r in results if r["cv"] and r["cv"]["outcome"] == "met")
    still_open = sum(POINTS[r["kind"]] for r in results if r["outcome"] == "unclear") + sum(POINTS[r["kind"]] for r in to_ask)
    return now, cv, still_open, sum(POINTS[r["kind"]] for r in [*results, *to_ask])


def score(results, to_ask):
    """The match score out of 100, or None if there is nothing to score."""
    now, cv, still_open, total = points(results, to_ask)
    if not total:
        return None
    return {"now": 100 * now // total, "cv": 100 * cv // total, "could_reach": 100 * (now + still_open) // total}


def flagged(connection, candidate_id):
    """Whether the CV or a chat was flagged for instructions aimed at an AI."""
    return (screenings.person_warned(connection, candidate_id, INSTRUCTIONS)
            or interviews.person_warned(connection, candidate_id))


def _never_asked(connection, candidate_id, results):
    """Must-haves whose wording is newer than the chat. What was said about the old wording does not count for them."""
    asked = interviews.rules_assessed(connection, candidate_id)
    with_question = saved_rules.with_question(connection, [r["rule_id"] for r in results])
    return [r for r in results if r["kind"] == "must" and r["outcome"] == "met" and r["source"] == "cv"
            and r["rule"] not in asked and r["rule_id"] in with_question]


def _protected(connection, candidate_id, failed):
    """Whether the candidate gave religion, health or family as the reason for not meeting one of these rules."""
    said = interviews.said_about(connection, candidate_id, [r["rule"] for r in failed])
    return any(fairness.protected_reason(text) for text in said)


def suggest(connection, candidate_id, results, to_ask):
    """What Scout suggests after the chat."""
    failed = [r for r in results if r["kind"] == "must" and r["outcome"] == "not met"]
    return by_fixed_steps(results, to_ask, tricked=flagged(connection, candidate_id),
                          protected=bool(failed) and _protected(connection, candidate_id, failed),
                          never_asked=_never_asked(connection, candidate_id, results))


def by_fixed_steps(results, to_ask, tricked=False, protected=False, never_asked=()):
    """The suggestion, from the rules alone: {choice: offer, check or no, why}. A person decides."""
    must = [r for r in results if r["kind"] == "must"]

    def named(found):
        return "; ".join(r["rule"].rstrip(".") for r in found)

    if failed := [r for r in must if r["outcome"] == "not met"]:
        why = f"Must-have not met: {named(failed)}."
        if protected:
            return {"choice": "check", "why": f"{why} They gave a reason to do with religion, health or family. Get advice "
                                              "before you say no: you may have to look for a way to make it work."}
        return {"choice": "no", "why": why}
    reasons = []
    if tricked:  # so its results are never enough for an offer
        reasons.append("The CV or the chat holds instructions aimed at an AI. Read it yourself.")
    if disagree := [r for r in results if r["conflict"]]:
        reasons.append(f"The CV and the chat disagree about: {named(disagree)}.")
    if differs := [r for r in must if r["differs"]]:
        reasons.append(f"Still met, but the chat gives different details from the CV: {named(differs)}.")
    unclear = [r for r in must if r["outcome"] == "unclear" and not r["conflict"]]
    if still_open := unclear + [r for r in to_ask if r["kind"] == "must"]:
        reasons.append(f"Still not clear: {named(still_open)}.")
    if never_asked:
        reasons.append("The rules changed after the chat, so this was not asked as it is written now: "
                       f"{named(never_asked)}. Invite them again.")
    if reasons:
        return {"choice": "check", "why": " ".join(reasons)}
    return {"choice": "offer", "why": "Every must-have is met. Check licences, certificates and references before you make the offer."}


def sort_key(candidate):
    """Groups first, then the highest score, then who arrived first. Unchecked candidates come last."""
    place = ORDER.index(candidate["group"]) if candidate["group"] else len(ORDER)
    return place, -(candidate["score"] or {"now": 0})["now"], candidate["id"]
